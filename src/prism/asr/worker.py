import logging
import queue
import threading
from collections.abc import Callable

import numpy as np

from prism.asr.streaming import CaptionEvent, StreamingTranscriber

log = logging.getLogger(__name__)

CHUNK_SAMPLES = 16_000
MAX_FEED_SAMPLES = 5 * CHUNK_SAMPLES
_FINISH = object()


def pcm_to_float(pcm: bytes) -> np.ndarray:
    usable = len(pcm) - len(pcm) % 2
    return np.frombuffer(pcm[:usable], dtype="<i2").astype(np.float32) / 32768.0


class AsrWorker:
    def __init__(
        self,
        streamer: StreamingTranscriber,
        on_event: Callable[[CaptionEvent], None],
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        self._streamer = streamer
        self._on_event = on_event
        self._on_finished = on_finished
        self._inbox: queue.Queue[object] = queue.Queue()
        self._cancelled = threading.Event()
        self._thread = threading.Thread(target=self._run, name="prism-asr", daemon=True)
        self._thread.start()

    def push(self, pcm: bytes) -> None:
        self._inbox.put(pcm_to_float(pcm))

    def push_array(self, audio: np.ndarray) -> None:
        for start in range(0, len(audio), CHUNK_SAMPLES):
            self._inbox.put(audio[start : start + CHUNK_SAMPLES])

    def finish(self) -> None:
        self._inbox.put(_FINISH)

    def cancel(self) -> None:
        self._cancelled.set()
        self._inbox.put(_FINISH)

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def _run(self) -> None:
        finishing = False
        while not finishing:
            pending = [self._inbox.get()]
            while not self._inbox.empty():
                pending.append(self._inbox.get_nowait())
            if self._cancelled.is_set():
                return
            finishing = pending[-1] is _FINISH
            audio = [item for item in pending if isinstance(item, np.ndarray)]
            for piece in _batches(audio):
                if self._cancelled.is_set():
                    return
                self._safely(lambda chunk=piece: self._streamer.feed(chunk))
        if self._cancelled.is_set():
            return
        self._safely(self._streamer.flush)
        if self._on_finished is not None and not self._cancelled.is_set():
            self._on_finished()

    def _safely(self, step: Callable[[], list[CaptionEvent]]) -> None:
        try:
            events = step()
        except Exception:
            log.exception("Speech recognition failed on an audio chunk")
            return
        for event in events:
            if self._cancelled.is_set():
                return
            self._on_event(event)


def _batches(chunks: list[np.ndarray]) -> list[np.ndarray]:
    batches: list[np.ndarray] = []
    current: list[np.ndarray] = []
    size = 0
    for chunk in chunks:
        if current and size + len(chunk) > MAX_FEED_SAMPLES:
            batches.append(np.concatenate(current))
            current, size = [], 0
        current.append(chunk)
        size += len(chunk)
    if current:
        batches.append(np.concatenate(current))
    return batches
