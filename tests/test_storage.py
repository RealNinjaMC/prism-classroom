import threading

from prism.storage import Store


def test_segments_round_trip_in_order(tmp_path):
    store = Store(tmp_path / "prism.db")
    session_id = store.create_session("Biology")
    store.add_segment(session_id, 0.0, 2.5, "Cells are the basic unit of life.")
    store.add_segment(session_id, 2.5, 5.0, "They contain organelles.")

    texts = [s.text for s in store.segments(session_id)]

    assert texts == ["Cells are the basic unit of life.", "They contain organelles."]


def test_latest_summary_wins(tmp_path):
    store = Store(tmp_path / "prism.db")
    session_id = store.create_session("Biology")
    store.save_summary(session_id, '{"v": 1}')
    store.save_summary(session_id, '{"v": 2}')

    assert store.latest_summary(session_id) == '{"v": 2}'


def test_latest_summary_is_none_for_new_session(tmp_path):
    store = Store(tmp_path / "prism.db")
    assert store.latest_summary(store.create_session("Empty")) is None


def test_delete_session_removes_everything(tmp_path):
    store = Store(tmp_path / "prism.db")
    session_id = store.create_session("Physics")
    store.add_segment(session_id, 0.0, 1.0, "Force equals mass times acceleration.")
    store.save_summary(session_id, "{}")

    store.delete_session(session_id)

    assert store.segments(session_id) == []
    assert store.latest_summary(session_id) is None
    assert session_id not in [s[0] for s in store.sessions()]


def test_concurrent_inserts_from_two_threads(tmp_path):
    store = Store(tmp_path / "prism.db")
    session_id = store.create_session("Load")

    def insert_many():
        for i in range(100):
            store.add_segment(session_id, float(i), float(i + 1), f"line {i}")

    threads = [threading.Thread(target=insert_many) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(store.segments(session_id)) == 200
