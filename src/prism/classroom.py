import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any, Literal

import numpy as np

from prism.asr.streaming import CaptionEvent, StreamingTranscriber
from prism.asr.worker import AsrWorker
from prism.config import Settings
from prism.engines import Engines
from prism.session import ClassSession
from prism.storage import Store

log = logging.getLogger(__name__)

AudioSource = Literal["mic", "upload"]
DEFAULT_TITLE = "Untitled lecture"
WORKER_STOP_TIMEOUT_S = 5.0


class ClassroomBusy(Exception):
    pass


class Classroom:
    def __init__(self, store: Store, engines: Engines, settings: Settings) -> None:
        self.store = store
        self.engines = engines
        self.settings = settings
        self.session = ClassSession(store, DEFAULT_TITLE)
        self.source: AudioSource | None = None
        self._lock = asyncio.Lock()
        self._idle = asyncio.Event()
        self._idle.set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._worker_running: AsrWorker | None = None
        self._closed = False

    async def new_session(self, title: str) -> ClassSession:
        if self.source is not None:
            raise ClassroomBusy("Stop the current lecture before starting a new one")
        successor = ClassSession(self.store, title.strip() or DEFAULT_TITLE)
        await successor.take_over(self.session)
        self.session = successor
        return successor

    async def start_mic(self) -> AsrWorker:
        self._claim("mic")
        await self.session.set_live(True)
        return self._worker(emit_partials=True)

    async def start_upload(self, audio: np.ndarray) -> None:
        self._claim("upload")
        await self.session.set_live(True)
        worker = self._worker(emit_partials=False)
        worker.push_array(audio)
        worker.finish()

    async def stop(self, worker: AsrWorker) -> None:
        worker.finish()
        await self._idle.wait()

    async def wait_idle(self) -> None:
        await self._idle.wait()

    def refresh_summary(self) -> None:
        if self.engines.summaries is not None:
            self._spawn(self.engines.summaries.refresh(self.session))

    async def close(self) -> None:
        self._closed = True
        worker = self._worker_running
        if worker is not None:
            worker.cancel()
            await asyncio.to_thread(worker.join, WORKER_STOP_TIMEOUT_S)
        if self.engines.summaries is not None:
            await self.engines.summaries.close()
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def ensure_free(self) -> None:
        if self.source is not None:
            raise ClassroomBusy(f"Already transcribing from the {self.source}")

    def _claim(self, source: AudioSource) -> None:
        self.ensure_free()
        self.source = source
        self._idle.clear()

    def _worker(self, emit_partials: bool) -> AsrWorker:
        loop = asyncio.get_running_loop()
        segments = self.store.segments(self.session.id)
        streamer = StreamingTranscriber(
            self.engines.transcriber,
            self.engines.vad,
            emit_partials=emit_partials,
            start_s=segments[-1].end if segments else 0.0,
        )
        self._worker_running = AsrWorker(
            streamer,
            on_event=lambda event: self._from_thread(loop, lambda: self._handle(event)),
            on_finished=lambda: self._from_thread(loop, self._finished),
        )
        return self._worker_running

    def _from_thread(
        self,
        loop: asyncio.AbstractEventLoop,
        make: Callable[[], Coroutine[Any, Any, None]],
    ) -> None:
        if self._closed or loop.is_closed():
            return
        try:
            loop.call_soon_threadsafe(lambda: self._spawn(make()))
        except RuntimeError:
            log.debug("Event loop closed before a caption could be delivered")

    def _spawn(self, coroutine: Coroutine[Any, Any, None]) -> None:
        if self._closed:
            coroutine.close()
            return
        task = asyncio.create_task(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)

    def _task_done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("Background task failed", exc_info=task.exception())

    async def _handle(self, event: CaptionEvent) -> None:
        async with self._lock:
            await self.session.handle_event(event)
            if (
                event.kind == "final"
                and self.session.words_since_summary >= self.settings.summary_every_words
            ):
                self.refresh_summary()

    async def _finished(self) -> None:
        async with self._lock:
            self.source = None
            self._worker_running = None
            await self.session.set_live(False)
            self._idle.set()
            self.refresh_summary()
