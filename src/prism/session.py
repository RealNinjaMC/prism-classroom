import asyncio
import json
from typing import Any

from prism.asr.streaming import CaptionEvent
from prism.storage import Segment, Store
from prism.summary.models import LectureSummary, SummaryMode

QUEUE_SIZE = 256


def segment_message(segment: Segment) -> dict[str, Any]:
    return {
        "type": "caption",
        "id": segment.id,
        "start": round(segment.start, 2),
        "end": round(segment.end, 2),
        "text": segment.text,
    }


class ClassSession:
    def __init__(self, store: Store, title: str) -> None:
        self.store = store
        self.title = title
        self.id = store.create_session(title)
        self.live = False
        self.words_since_summary = 0
        self._confused = 0
        self._summary: dict[str, Any] | None = None
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    async def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def is_subscribed(self, queue: asyncio.Queue[dict[str, Any]]) -> bool:
        return queue in self._subscribers

    async def take_over(self, previous: "ClassSession") -> None:
        self._subscribers |= previous._subscribers
        previous._subscribers.clear()
        await self._broadcast(self.snapshot())

    async def handle_event(self, event: CaptionEvent) -> None:
        if event.kind == "partial":
            await self._broadcast({"type": "partial", "text": event.text})
            return
        segment = await asyncio.to_thread(
            self.store.add_segment, self.id, event.start, event.end, event.text
        )
        self.words_since_summary += len(event.text.split())
        await self._broadcast(segment_message(segment))

    async def set_summary(
        self, summary: LectureSummary, mode: SummaryMode, covered_words: int
    ) -> None:
        self._summary = {"mode": mode, **summary.model_dump()}
        self.words_since_summary = max(0, self.words_since_summary - covered_words)
        await asyncio.to_thread(self.store.save_summary, self.id, json.dumps(self._summary))
        await self._broadcast({"type": "summary", **self._summary})

    async def set_live(self, live: bool) -> None:
        self.live = live
        if not live:
            await self._broadcast({"type": "partial", "text": ""})
        await self.broadcast_status()

    async def mark_confused(self) -> None:
        self._confused += 1
        await self.broadcast_status()

    def status(self) -> dict[str, Any]:
        return {
            "live": self.live,
            "title": self.title,
            "students": len(self._subscribers),
            "confused": self._confused,
        }

    @property
    def summary(self) -> dict[str, Any] | None:
        return self._summary

    def snapshot(self) -> dict[str, Any]:
        return {
            "type": "history",
            "segments": [segment_message(s) for s in self.store.segments(self.id)],
            "summary": self._summary,
            "status": self.status(),
        }

    def transcript_text(self) -> str:
        return " ".join(s.text for s in self.store.segments(self.id))

    async def broadcast_status(self) -> None:
        await self._broadcast({"type": "status", **self.status()})

    async def _broadcast(self, message: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                self._subscribers.discard(queue)
