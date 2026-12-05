import asyncio
import logging

from prism.session import ClassSession
from prism.summary.extractive import TextRankSummarizer
from prism.summary.llm import OllamaSummarizer, SummaryError
from prism.summary.models import LectureSummary

log = logging.getLogger(__name__)


class SummaryService:
    def __init__(self, llm: OllamaSummarizer | None, fallback: TextRankSummarizer) -> None:
        self.llm = llm
        self._fallback = fallback
        self._summarised_upto: dict[str, int] = {}
        self._previous: dict[str, LectureSummary] = {}
        self._running: dict[str, asyncio.Task[None]] = {}
        self._requested_again: set[str] = set()

    @property
    def mode(self) -> str:
        return "llm" if self.llm else "basic"

    async def refresh(self, session: ClassSession) -> None:
        task = self._running.get(session.id)
        if task is None or task.done():
            task = asyncio.create_task(self._refresh_until_current(session))
            self._running[session.id] = task
        else:
            self._requested_again.add(session.id)
        await asyncio.shield(task)

    async def close(self) -> None:
        running = list(self._running.values())
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        self._running.clear()

    async def _refresh_until_current(self, session: ClassSession) -> None:
        while True:
            self._requested_again.discard(session.id)
            await self._refresh(session)
            if session.id not in self._requested_again:
                return

    async def _refresh(self, session: ClassSession) -> None:
        segments = await asyncio.to_thread(session.store.segments, session.id)
        done = self._summarised_upto.get(session.id, 0)
        new_segments = [s for s in segments if s.id > done]
        if not new_segments:
            return
        new_text = " ".join(s.text for s in new_segments)
        covered_words = len(new_text.split())

        if self.llm is not None:
            try:
                summary = await asyncio.to_thread(
                    self.llm.update, self._previous.get(session.id), new_text
                )
            except SummaryError as exc:
                log.warning("Falling back to extractive summary: %s", exc)
            else:
                self._commit(session, new_segments[-1].id, summary)
                await session.set_summary(summary, "llm", covered_words)
                return

        full_text = " ".join(s.text for s in segments)
        summary = await asyncio.to_thread(self._fallback.summarise, full_text)
        self._summarised_upto[session.id] = new_segments[-1].id
        await session.set_summary(summary, "basic", covered_words)

    def _commit(self, session: ClassSession, upto: int, summary: LectureSummary) -> None:
        self._summarised_upto[session.id] = upto
        self._previous[session.id] = summary
