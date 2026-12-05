import numpy as np
import pytest

from prism.asr.streaming import StreamingTranscriber
from tests.fakes import EnergyVad, ScriptedTranscriber, chunks, silence, speech


def run(streamer: StreamingTranscriber, audio: np.ndarray):
    events = []
    for chunk in chunks(audio):
        events.extend(streamer.feed(chunk))
    return events


def test_silence_produces_no_events():
    transcriber = ScriptedTranscriber()
    streamer = StreamingTranscriber(transcriber, EnergyVad())

    assert run(streamer, silence(5.0)) == []
    assert transcriber.calls == []


def test_partial_emitted_each_second_while_speaking():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad())

    events = run(streamer, speech(3.0))

    assert [e.kind for e in events] == ["partial", "partial", "partial"]
    assert events[0].text == "hello class"


def test_final_after_pause():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad())

    events = run(streamer, np.concatenate([speech(2.0), silence(1.0)]))

    final = [e for e in events if e.kind == "final"]
    assert len(final) == 1
    assert final[0].start == pytest.approx(0.0, abs=0.05)
    assert final[0].end == pytest.approx(2.0, abs=0.05)


def test_forces_final_at_max_length():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), max_utterance_s=3.0)

    events = run(streamer, speech(4.0))

    final = [e for e in events if e.kind == "final"]
    assert len(final) == 1
    assert final[0].end == pytest.approx(3.0, abs=0.05)


def test_previous_final_used_as_prompt_and_times_are_absolute():
    transcriber = ScriptedTranscriber(
        "first partial", "first sentence.", "second partial", default="second sentence."
    )
    streamer = StreamingTranscriber(transcriber, EnergyVad())
    audio = np.concatenate([speech(1.0), silence(1.0), speech(1.0), silence(1.0)])

    finals = [e for e in run(streamer, audio) if e.kind == "final"]

    assert [f.text for f in finals] == ["first sentence.", "second sentence."]
    assert transcriber.calls[-1][1] == "first sentence."
    assert finals[1].start == pytest.approx(2.0, abs=0.05)


@pytest.mark.parametrize("hallucination", ["Thank you.", "thanks for watching!", " you "])
def test_drops_known_hallucinations(hallucination):
    streamer = StreamingTranscriber(ScriptedTranscriber(default=hallucination), EnergyVad())

    assert run(streamer, np.concatenate([speech(1.0), silence(1.0)])) == []


def test_flush_finalises_remaining_speech():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad())
    run(streamer, speech(1.5))

    events = streamer.flush()

    assert [e.kind for e in events] == ["final"]
    assert events[0].end == pytest.approx(1.5, abs=0.05)


def test_flush_with_no_speech_returns_nothing():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad())
    run(streamer, silence(0.5))

    assert streamer.flush() == []


def test_offline_mode_skips_partials():
    transcriber = ScriptedTranscriber()
    streamer = StreamingTranscriber(transcriber, EnergyVad(), emit_partials=False)

    events = run(streamer, np.concatenate([speech(3.0), silence(1.0)]))

    assert [e.kind for e in events] == ["final"]
    assert len(transcriber.calls) == 1


def test_timestamps_continue_from_start_offset():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), start_s=30.0)

    events = run(streamer, np.concatenate([speech(1.0), silence(1.0)]))

    final = [e for e in events if e.kind == "final"]
    assert final[0].start == pytest.approx(30.0, abs=0.05)


def test_forced_final_cuts_at_last_short_pause():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), max_utterance_s=3.0)
    audio = np.concatenate([speech(2.0), silence(0.3), speech(1.5)])

    events = run(streamer, audio)

    final = [e for e in events if e.kind == "final"]
    assert len(final) == 1
    assert final[0].end == pytest.approx(2.0, abs=0.05)


def test_forced_final_prefers_the_longest_pause():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), max_utterance_s=4.0)
    audio = np.concatenate([speech(1.0), silence(0.4), speech(1.0), silence(0.2), speech(1.5)])

    events = run(streamer, audio)

    final = [e for e in events if e.kind == "final"]
    assert final[0].end == pytest.approx(1.0, abs=0.05)


def test_one_large_chunk_is_split_at_every_pause():
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), emit_partials=False)
    audio = np.concatenate([speech(2.0), silence(1.0), speech(2.0), silence(1.0), speech(2.0)])

    events = streamer.feed(audio) + streamer.flush()

    assert [(e.start, e.end) for e in events] == [
        pytest.approx((0.0, 2.0), abs=0.05),
        pytest.approx((3.0, 5.0), abs=0.05),
        pytest.approx((6.0, 8.0), abs=0.05),
    ]


def test_one_large_chunk_of_unbroken_speech_is_cut_at_max_length():
    streamer = StreamingTranscriber(
        ScriptedTranscriber(), EnergyVad(), max_utterance_s=3.0, emit_partials=False
    )

    events = streamer.feed(speech(10.0)) + streamer.flush()

    assert all(e.end - e.start <= 3.05 for e in events)
    assert events[-1].end == pytest.approx(10.0, abs=0.05)


def test_one_large_chunk_ends_with_a_single_partial_for_the_unfinished_sentence():
    transcriber = ScriptedTranscriber()
    streamer = StreamingTranscriber(transcriber, EnergyVad())

    events = streamer.feed(np.concatenate([speech(2.0), silence(1.0), speech(1.5)]))

    assert [e.kind for e in events] == ["final", "partial"]
    assert events[1].start == pytest.approx(3.0, abs=0.05)
    assert len(transcriber.calls) == 2


def test_long_silence_before_unbroken_speech_does_not_stall_captions():
    streamer = StreamingTranscriber(
        ScriptedTranscriber(), EnergyVad(), max_utterance_s=3.0, emit_partials=False
    )

    events = streamer.feed(np.concatenate([silence(5.0), speech(8.0)]))

    assert [e.kind for e in events] == ["final", "final"]
    assert events[0].start == pytest.approx(5.0, abs=0.05)
    assert all(e.end - e.start <= 3.05 for e in events)
