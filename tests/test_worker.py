import threading
import time

import numpy as np

from prism.asr.streaming import StreamingTranscriber
from prism.asr.worker import AsrWorker
from tests.fakes import EnergyVad, ScriptedTranscriber, silence, speech


def pcm(audio: np.ndarray) -> bytes:
    return (audio * 32767).astype("<i2").tobytes()


def test_worker_transcribes_pcm_and_flushes_on_finish():
    events = []
    finished = threading.Event()
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad())
    worker = AsrWorker(streamer, events.append, on_finished=finished.set)

    worker.push(pcm(speech(1.5)))
    worker.finish()

    assert finished.wait(5)
    assert [e.kind for e in events][-1] == "final"
    assert events[-1].text == "hello class"


def test_worker_survives_transcriber_error():
    class Flaky:
        def __init__(self):
            self.calls = 0

        def transcribe(self, audio, prompt):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("model crashed")
            return "second try"

    events = []
    finished = threading.Event()
    worker = AsrWorker(
        StreamingTranscriber(Flaky(), EnergyVad(), emit_partials=False),
        events.append,
        on_finished=finished.set,
    )

    worker.push_array(np.concatenate([speech(1.0), silence(1.0), speech(1.0), silence(1.0)]))
    worker.finish()

    assert finished.wait(5)
    assert [e.text for e in events] == ["second try"]


def test_worker_catches_up_on_audio_that_queued_while_it_was_busy():
    release = threading.Event()

    class Slow:
        def __init__(self):
            self.calls = 0

        def transcribe(self, audio, prompt):
            self.calls += 1
            release.wait(5)
            return "hello class"

    transcriber = Slow()
    finished = threading.Event()
    worker = AsrWorker(
        StreamingTranscriber(transcriber, EnergyVad()), lambda event: None, finished.set
    )

    worker.push_array(speech(9.0))
    worker.finish()
    release.set()

    assert finished.wait(5)
    assert transcriber.calls <= 3


def test_uploaded_recording_gets_one_caption_per_sentence():
    events = []
    finished = threading.Event()
    streamer = StreamingTranscriber(ScriptedTranscriber(), EnergyVad(), emit_partials=False)
    worker = AsrWorker(streamer, events.append, on_finished=finished.set)
    sentence = np.concatenate([speech(3.0), silence(1.0)])

    worker.push_array(np.tile(sentence, 6))
    worker.finish()

    assert finished.wait(5)
    assert len(events) == 6


def test_cancelled_worker_stops_without_reporting():
    started = threading.Event()

    class SlowTranscriber(ScriptedTranscriber):
        def transcribe(self, audio, prompt):
            started.set()
            time.sleep(0.2)
            return super().transcribe(audio, prompt)

    events, finished = [], []
    streamer = StreamingTranscriber(SlowTranscriber(), EnergyVad())
    worker = AsrWorker(streamer, events.append, lambda: finished.append(True))
    lecture = np.concatenate([speech(1.0), silence(1.0)])
    worker.push_array(lecture)
    started.wait(1)
    for _ in range(20):
        worker.push_array(lecture)
    worker.finish()

    worker.cancel()
    worker.join(1)

    assert not worker.is_alive()
    assert finished == []
    assert len(events) <= 1


def test_long_upload_is_checked_for_speech_in_bounded_pieces():
    class CountingVad(EnergyVad):
        def __init__(self):
            self.samples = 0

        def speech_spans(self, audio):
            self.samples += len(audio)
            return super().speech_spans(audio)

    vad = CountingVad()
    finished = threading.Event()
    events = []
    streamer = StreamingTranscriber(ScriptedTranscriber(), vad, emit_partials=False)
    worker = AsrWorker(streamer, events.append, on_finished=finished.set)
    recording = np.tile(np.concatenate([speech(3.0), silence(1.0)]), 75)

    worker.push_array(recording)
    worker.finish()

    assert finished.wait(30)
    assert len(events) == 75
    assert vad.samples < 5 * len(recording)
