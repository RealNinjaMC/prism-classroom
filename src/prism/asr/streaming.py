from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np

HALLUCINATIONS = frozenset({"thank you.", "thank you", "thanks for watching!", "you", "."})
PROMPT_CHARS = 200


class Transcriber(Protocol):
    def transcribe(self, audio: np.ndarray, prompt: str | None) -> str: ...


class VoiceDetector(Protocol):
    def speech_spans(self, audio: np.ndarray) -> list[tuple[int, int]]: ...


@dataclass(frozen=True)
class CaptionEvent:
    kind: Literal["partial", "final"]
    text: str
    start: float
    end: float


class StreamingTranscriber:
    def __init__(
        self,
        transcriber: Transcriber,
        vad: VoiceDetector,
        sample_rate: int = 16_000,
        partial_every_s: float = 1.0,
        silence_s: float = 0.6,
        max_utterance_s: float = 15.0,
        emit_partials: bool = True,
        start_s: float = 0.0,
    ) -> None:
        self._transcriber = transcriber
        self._vad = vad
        self._rate = sample_rate
        self._step = int(partial_every_s * sample_rate)
        self._silence = int(silence_s * sample_rate)
        self._max = int(max_utterance_s * sample_rate)
        self._pad = int(0.2 * sample_rate)
        self._buffer = np.zeros(0, dtype=np.float32)
        self._emit_partials = emit_partials
        self._offset = int(start_s * sample_rate)
        self._unchecked = 0
        self._prompt: str | None = None

    def feed(self, chunk: np.ndarray) -> list[CaptionEvent]:
        self._buffer = np.concatenate([self._buffer, chunk.astype(np.float32, copy=False)])
        self._unchecked += len(chunk)
        if self._unchecked < self._step:
            return []
        self._unchecked = 0
        return self._check()

    def flush(self) -> list[CaptionEvent]:
        spans = self._vad.speech_spans(self._buffer)
        events = self._finalise(len(self._buffer), spans) if spans else []
        self._drop(len(self._buffer))
        return events

    def _check(self) -> list[CaptionEvent]:
        events: list[CaptionEvent] = []
        while spans := self._vad.speech_spans(self._buffer):
            closing = self._next_cut(spans)
            if closing is None:
                break
            events += self._finalise(*closing)
        else:
            if len(self._buffer) > 2 * self._rate:
                self._drop(len(self._buffer) - self._rate // 2)
            return events

        if self._emit_partials:
            begin = max(0, spans[0][0] - self._pad)
            text = self._transcribe(self._buffer[begin:])
            if text is not None:
                start, end = self._seconds(spans[0][0]), self._seconds(spans[-1][1])
                events.append(CaptionEvent("partial", text, start, end))
        return events

    def _next_cut(self, spans: list[tuple[int, int]]) -> tuple[int, list[tuple[int, int]]] | None:
        """Where the oldest finished utterance in the buffer ends, if there is one."""
        for i in range(len(spans) - 1):
            if spans[i + 1][0] - spans[i][1] >= self._silence:
                return min(spans[i][1] + self._pad, spans[i + 1][0]), spans[: i + 1]
        if len(self._buffer) - spans[-1][1] >= self._silence:
            return min(len(self._buffer), spans[-1][1] + self._pad), spans
        limit = spans[0][0] + self._max
        if len(self._buffer) < limit:
            return None
        window = [span for span in spans if span[0] < limit]
        if len(window) > 1:
            gap = max(range(len(window) - 1), key=lambda i: window[i + 1][0] - window[i][1])
            return min(window[gap][1] + self._pad, window[gap + 1][0]), window[: gap + 1]
        return limit, window

    def _finalise(self, cut: int, spans: list[tuple[int, int]]) -> list[CaptionEvent]:
        begin = max(0, spans[0][0] - self._pad)
        start = self._seconds(spans[0][0])
        end = self._seconds(min(spans[-1][1], cut))
        text = self._transcribe(self._buffer[begin:cut])
        self._drop(cut)
        if text is None:
            return []
        self._prompt = text[-PROMPT_CHARS:]
        return [CaptionEvent("final", text, start, end)]

    def _transcribe(self, audio: np.ndarray) -> str | None:
        text = self._transcriber.transcribe(audio, self._prompt).strip()
        if not text or text.lower() in HALLUCINATIONS:
            return None
        return text

    def _drop(self, samples: int) -> None:
        self._buffer = self._buffer[samples:]
        self._offset += samples

    def _seconds(self, index: int) -> float:
        return (self._offset + index) / self._rate
