import numpy as np

SAMPLE_RATE = 16_000
FRAME = SAMPLE_RATE // 10


def speech(seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)


def chunks(audio: np.ndarray, seconds: float = 0.1):
    size = int(seconds * SAMPLE_RATE)
    for i in range(0, len(audio), size):
        yield audio[i : i + size]


class EnergyVad:
    def speech_spans(self, audio: np.ndarray) -> list[tuple[int, int]]:
        spans: list[tuple[int, int]] = []
        for start in range(0, len(audio), FRAME):
            frame = audio[start : start + FRAME]
            if len(frame) and float(np.abs(frame).mean()) > 0.05:
                end = start + len(frame)
                if spans and spans[-1][1] == start:
                    spans[-1] = (spans[-1][0], end)
                else:
                    spans.append((start, end))
        return spans


class ScriptedTranscriber:
    def __init__(self, *texts: str, default: str = "hello class") -> None:
        self._texts = list(texts)
        self._default = default
        self.calls: list[tuple[int, str | None]] = []

    def transcribe(self, audio: np.ndarray, prompt: str | None) -> str:
        self.calls.append((len(audio), prompt))
        return self._texts.pop(0) if self._texts else self._default
