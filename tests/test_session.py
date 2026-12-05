import pytest

from prism.asr.streaming import CaptionEvent
from prism.session import ClassSession
from prism.storage import Store
from prism.summary.models import LectureSummary, Term


@pytest.fixture
def session(tmp_path):
    return ClassSession(Store(tmp_path / "prism.db"), "Chemistry")


async def test_final_caption_is_stored_and_broadcast(session):
    first, second = await session.subscribe(), await session.subscribe()

    await session.handle_event(CaptionEvent("final", "Atoms bond.", 0.0, 1.2))

    for queue in (first, second):
        message = queue.get_nowait()
        assert message["type"] == "caption"
        assert message["text"] == "Atoms bond."
    assert [s.text for s in session.store.segments(session.id)] == ["Atoms bond."]


async def test_partial_caption_is_broadcast_but_not_stored(session):
    queue = await session.subscribe()

    await session.handle_event(CaptionEvent("partial", "Atoms", 0.0, 0.5))

    assert queue.get_nowait() == {"type": "partial", "text": "Atoms"}
    assert session.store.segments(session.id) == []


async def test_broadcast_survives_dead_subscriber(session):
    stuck = await session.subscribe()
    healthy = await session.subscribe()
    for _ in range(stuck.maxsize):
        stuck.put_nowait({})

    await session.handle_event(CaptionEvent("final", "Still here.", 0.0, 1.0))

    assert healthy.get_nowait()["text"] == "Still here."
    assert session.status()["students"] == 1


async def test_unsubscribe_updates_student_count(session):
    queue = await session.subscribe()
    session.unsubscribe(queue)
    assert session.status()["students"] == 0


async def test_confusion_counter_broadcasts_status(session):
    queue = await session.subscribe()

    await session.mark_confused()
    await session.mark_confused()

    assert session.status()["confused"] == 2
    messages = [queue.get_nowait() for _ in range(2)]
    assert messages[-1]["type"] == "status"
    assert messages[-1]["confused"] == 2


async def test_snapshot_contains_history_in_order(session):
    await session.handle_event(CaptionEvent("final", "One.", 0.0, 1.0))
    await session.handle_event(CaptionEvent("final", "Two.", 1.0, 2.0))

    snapshot = session.snapshot()

    assert snapshot["type"] == "history"
    assert [s["text"] for s in snapshot["segments"]] == ["One.", "Two."]
    assert snapshot["summary"] is None


async def test_words_since_summary_drops_the_words_it_covered(session):
    await session.handle_event(CaptionEvent("final", "Five words are in here.", 0.0, 1.0))
    assert session.words_since_summary == 5

    summary = LectureSummary(
        key_points=["Atoms bond"],
        simple="Atoms join.",
        standard="Atoms form bonds.",
        terms=[Term(term="bond", meaning="a link between atoms")],
    )
    await session.set_summary(summary, "llm", covered_words=5)

    assert session.words_since_summary == 0
    assert session.snapshot()["summary"]["mode"] == "llm"
    assert session.store.latest_summary(session.id) is not None


async def test_transcript_text_joins_captions(session):
    await session.handle_event(CaptionEvent("final", "One.", 0.0, 1.0))
    await session.handle_event(CaptionEvent("final", "Two.", 1.0, 2.0))
    assert session.transcript_text() == "One. Two."


async def test_set_live_broadcasts_status(session):
    queue = await session.subscribe()
    await session.set_live(True)
    assert queue.get_nowait() == session.status() | {"type": "status"}


async def test_new_session_takes_over_students_with_fresh_history(session):
    queue = await session.subscribe()
    await session.handle_event(CaptionEvent("final", "Old lecture.", 0.0, 1.0))
    queue.get_nowait()
    successor = ClassSession(session.store, "Physics")

    await successor.take_over(session)

    history = queue.get_nowait()
    assert history["type"] == "history"
    assert history["segments"] == []
    assert successor.is_subscribed(queue)
    assert not session.is_subscribed(queue)
