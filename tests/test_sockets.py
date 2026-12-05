import numpy as np
import pytest
from starlette.websockets import WebSocketDisconnect

from tests.fakes import silence, speech

MAX_MESSAGES = 50


def read_until(socket, kind: str, **expected) -> dict:
    for _ in range(MAX_MESSAGES):
        message = socket.receive_json()
        if message["type"] == kind and all(message.get(k) == v for k, v in expected.items()):
            return message
    raise AssertionError(f"no {kind!r} message received")


def pcm(audio: np.ndarray) -> bytes:
    return (audio * 32767).astype("<i2").tobytes()


def test_student_receives_history_on_connect(client):
    with client.websocket_connect("/ws/student") as student:
        history = student.receive_json()

    assert history["type"] == "history"
    assert history["segments"] == []
    assert history["status"]["live"] is False


def test_teacher_audio_reaches_student_as_caption(client):
    with (
        client.websocket_connect("/ws/student") as student,
        client.websocket_connect("/ws/teacher") as teacher,
    ):
        read_until(student, "history")
        teacher.send_json({"type": "start"})
        read_until(student, "status", live=True)

        teacher.send_bytes(pcm(np.concatenate([speech(1.0), silence(1.0)])))
        caption = read_until(student, "caption")
        teacher.send_json({"type": "stop"})
        read_until(student, "status", live=False)

    assert caption["text"] == "hello class"


def test_late_student_gets_earlier_captions(client):
    with client.websocket_connect("/ws/teacher") as teacher:
        teacher.send_json({"type": "start"})
        teacher.send_bytes(pcm(np.concatenate([speech(1.0), silence(1.0)])))
        teacher.send_json({"type": "stop"})
        assert teacher.receive_json() == {"type": "state", "recording": True}
        assert teacher.receive_json() == {"type": "state", "recording": False}

    with client.websocket_connect("/ws/student") as student:
        history = student.receive_json()

    assert [s["text"] for s in history["segments"]] == ["hello class"]


def test_teacher_socket_rejects_remote_client(remote_client):
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        remote_client.websocket_connect("/ws/teacher") as teacher,
    ):
        teacher.receive_json()

    assert closed.value.code == 1008


def test_teacher_socket_rejects_other_websites(client):
    with (
        pytest.raises(WebSocketDisconnect) as closed,
        client.websocket_connect(
            "/ws/teacher", headers={"Origin": "http://evil.example"}
        ) as teacher,
    ):
        teacher.receive_json()

    assert closed.value.code == 1008


def test_confused_is_rate_limited_per_student(client):
    with client.websocket_connect("/ws/student") as student:
        read_until(student, "history")
        student.send_json({"type": "confused"})
        student.send_json({"type": "confused"})
        student.send_json({"type": "ping"})
        read_until(student, "pong")

    assert client.get("/api/session").json()["confused"] == 1


def test_student_socket_ignores_binary_frames(client):
    with client.websocket_connect("/ws/student") as student:
        read_until(student, "history")
        student.send_bytes(b"\x00\x01")
        student.send_json({"type": "ping"})

        assert read_until(student, "pong") == {"type": "pong"}


def test_unfinished_caption_line_is_cleared_when_captioning_stops(client):
    with (
        client.websocket_connect("/ws/student") as student,
        client.websocket_connect("/ws/teacher") as teacher,
    ):
        read_until(student, "history")
        teacher.send_json({"type": "start"})
        read_until(student, "status", live=True)
        teacher.send_bytes(pcm(speech(1.0)))
        teacher.send_json({"type": "stop"})

        before_end = []
        for _ in range(MAX_MESSAGES):
            message = student.receive_json()
            if message["type"] == "status" and message.get("live") is False:
                break
            before_end.append(message)

    assert {"type": "partial", "text": ""} in before_end
