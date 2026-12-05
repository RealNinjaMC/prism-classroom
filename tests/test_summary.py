import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from prism.asr.streaming import CaptionEvent
from prism.session import ClassSession
from prism.storage import Store
from prism.summary.extractive import TextRankSummarizer
from prism.summary.llm import OllamaSummarizer, SummaryError
from prism.summary.models import LectureSummary
from prism.summary.service import SummaryService

LECTURE = (
    "Photosynthesis is how plants make food. "
    "Plants absorb sunlight using chlorophyll in their leaves. "
    "Chlorophyll is a green pigment found in chloroplasts. "
    "Carbon dioxide enters the leaf through small pores called stomata. "
    "Water travels up from the roots through the xylem. "
    "The plant combines carbon dioxide and water to produce glucose. "
    "Oxygen is released as a by-product of photosynthesis. "
    "Animals depend on this oxygen to breathe."
)

VALID = {
    "key_points": ["Plants make food from light"],
    "simple": "Plants use sunlight to make food.",
    "standard": "Photosynthesis converts light energy into chemical energy.",
    "terms": [{"term": "chlorophyll", "meaning": "green pigment that absorbs light"}],
}


class FakeOllama:
    def __init__(self, content: str | Exception, delay: float = 0.0) -> None:
        self.content = content
        self.delay = delay
        self.calls: list[dict] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.delay:
            import time

            time.sleep(self.delay)
        if isinstance(self.content, Exception):
            raise self.content
        return SimpleNamespace(message=SimpleNamespace(content=self.content))

    def list(self):
        return SimpleNamespace(models=[SimpleNamespace(model="qwen2.5:3b")])


def summarizer(client: FakeOllama) -> OllamaSummarizer:
    return OllamaSummarizer(model="qwen2.5:3b", client=client)


def test_llm_summary_parses_structured_output():
    client = FakeOllama(json.dumps(VALID))

    result = summarizer(client).update(None, LECTURE)

    assert result.terms[0].term == "chlorophyll"
    assert client.calls[0]["format"] == LectureSummary.model_json_schema()
    assert LECTURE in client.calls[0]["messages"][-1]["content"]


def test_llm_update_sends_previous_summary():
    client = FakeOllama(json.dumps(VALID))
    previous = LectureSummary(key_points=["Earlier point"])

    summarizer(client).update(previous, "More text.")

    assert "Earlier point" in client.calls[0]["messages"][-1]["content"]


def test_invalid_json_raises_summary_error():
    with pytest.raises(SummaryError):
        summarizer(FakeOllama("not json")).update(None, LECTURE)


def test_unreachable_ollama_raises_summary_error():
    with pytest.raises(SummaryError):
        summarizer(FakeOllama(httpx.ConnectError("refused"))).update(None, LECTURE)


def test_available_checks_model_is_pulled():
    assert summarizer(FakeOllama("")).available()
    assert not OllamaSummarizer(model="llama3:70b", client=FakeOllama("")).available()


def test_textrank_returns_sentences_from_source():
    result = TextRankSummarizer().summarise(LECTURE, n_points=3)

    assert 0 < len(result.key_points) <= 3
    assert all(point in LECTURE for point in result.key_points)
    assert result.terms


def test_textrank_keeps_original_order():
    points = TextRankSummarizer().summarise(LECTURE, n_points=3).key_points
    assert points == sorted(points, key=LECTURE.index)


def test_textrank_empty_text_returns_empty_summary():
    assert TextRankSummarizer().summarise("   ").is_empty()


@pytest.fixture
async def session(tmp_path):
    lecture = ClassSession(Store(tmp_path / "prism.db"), "Biology")
    await lecture.handle_event(CaptionEvent("final", LECTURE, 0.0, 30.0))
    return lecture


async def test_service_uses_llm_when_available(session):
    service = SummaryService(summarizer(FakeOllama(json.dumps(VALID))), TextRankSummarizer())

    await service.refresh(session)

    assert session.summary["mode"] == "llm"
    assert session.summary["simple"] == VALID["simple"]


async def test_falls_back_on_invalid_json(session):
    service = SummaryService(summarizer(FakeOllama("{broken")), TextRankSummarizer())

    await service.refresh(session)

    assert session.summary["mode"] == "basic"
    assert session.summary["key_points"]


async def test_falls_back_when_ollama_unreachable(session):
    client = FakeOllama(httpx.ConnectError("refused"))
    service = SummaryService(summarizer(client), TextRankSummarizer())

    await service.refresh(session)

    assert session.summary["mode"] == "basic"


async def test_service_without_llm_uses_basic_mode(session):
    await SummaryService(None, TextRankSummarizer()).refresh(session)
    assert session.summary["mode"] == "basic"


async def test_concurrent_refreshes_make_one_llm_call(session):
    client = FakeOllama(json.dumps(VALID), delay=0.2)
    service = SummaryService(summarizer(client), TextRankSummarizer())

    await asyncio.gather(service.refresh(session), service.refresh(session))

    assert len(client.calls) == 1


async def test_refresh_requested_during_a_run_covers_the_new_text(session):
    client = FakeOllama(json.dumps(VALID), delay=0.2)
    service = SummaryService(summarizer(client), TextRankSummarizer())

    first = asyncio.create_task(service.refresh(session))
    await asyncio.sleep(0.05)
    await session.handle_event(CaptionEvent("final", "Leaves are green.", 30.0, 32.0))
    await asyncio.gather(first, service.refresh(session))

    assert len(client.calls) == 2
    assert "Leaves are green." in client.calls[1]["messages"][-1]["content"]


async def test_words_spoken_during_a_run_still_count_towards_the_next(session):
    client = FakeOllama(json.dumps(VALID), delay=0.2)
    service = SummaryService(summarizer(client), TextRankSummarizer())

    running = asyncio.create_task(service.refresh(session))
    await asyncio.sleep(0.05)
    await session.handle_event(CaptionEvent("final", "Leaves are green.", 30.0, 32.0))
    await running

    assert session.words_since_summary == 3


async def test_refresh_without_new_text_does_nothing(tmp_path):
    empty = ClassSession(Store(tmp_path / "prism.db"), "Empty")
    client = FakeOllama(json.dumps(VALID))

    await SummaryService(summarizer(client), TextRankSummarizer()).refresh(empty)

    assert client.calls == []
    assert empty.summary is None


async def test_closing_the_classroom_stops_a_summary_that_is_running(tmp_path):
    from prism.classroom import Classroom
    from prism.config import Settings
    from prism.engines import Engines
    from tests.fakes import EnergyVad, ScriptedTranscriber

    store = Store(tmp_path / "prism.db")
    service = SummaryService(
        summarizer(FakeOllama(json.dumps(VALID), delay=0.3)), TextRankSummarizer()
    )
    engines = Engines(ScriptedTranscriber(), EnergyVad(), service, None)
    classroom = Classroom(store, engines, Settings(data_dir=tmp_path))
    await classroom.session.handle_event(CaptionEvent("final", LECTURE, 0.0, 30.0))
    classroom.refresh_summary()
    await asyncio.sleep(0.05)

    await classroom.close()
    store.close()
    await asyncio.sleep(0.4)

    assert classroom.session.summary is None
