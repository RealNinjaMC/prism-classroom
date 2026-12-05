import threading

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
