import asyncio
import dataclasses

import numpy as np
from fastapi.testclient import TestClient

from prism.app import create_app
from tests.conftest import LOCAL, REMOTE, wav_bytes
from tests.fakes import silence, speech
from tests.test_sockets import read_until


def test_session_status_starts_idle(client):
    body = client.get("/api/session").json()

    assert body["live"] is False
    assert body["students"] == 0


def test_new_session_requires_local_teacher(remote_client):
    response = remote_client.post("/api/session", json={"title": "Biology"})

    assert response.status_code == 403


def test_new_session_rejects_requests_from_another_website(client):
    response = client.post(
        "/api/session", json={"title": "Biology"}, headers={"Origin": "http://evil.example"}
    )

    assert response.status_code == 403


def test_new_session_accepts_requests_from_the_teacher_console(client):
    response = client.post(
        "/api/session", json={"title": "Biology"}, headers={"Origin": "http://testserver"}
    )

    assert response.status_code == 201


def test_new_session_sets_title(client):
    response = client.post("/api/session", json={"title": "Biology"})

    assert response.status_code == 201
    assert client.get("/api/session").json()["title"] == "Biology"


def test_new_session_moves_students_and_sends_history(client):
    with client.websocket_connect("/ws/student") as student:
        read_until(student, "history")

        client.post("/api/session", json={"title": "Physics"})

        history = read_until(student, "history")
        assert history["status"]["title"] == "Physics"
        assert history["status"]["students"] == 1


def test_upload_rejects_non_audio(client):
    response = client.post(
        "/api/upload", files={"file": ("notes.txt", b"not audio at all", "text/plain")}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Could not read audio file"


def test_upload_is_refused_before_decoding_while_captions_are_running(client):
    with client.websocket_connect("/ws/teacher") as teacher:
        teacher.send_json({"type": "start"})
        assert teacher.receive_json() == {"type": "state", "recording": True}

        response = client.post(
            "/api/upload", files={"file": ("notes.txt", b"not audio at all", "text/plain")}
        )
        teacher.send_json({"type": "stop"})
        teacher.receive_json()

    assert response.status_code == 409


def test_upload_rejects_oversize(settings, engines):
    app = create_app(dataclasses.replace(settings, max_upload_mb=0), engines)
    with TestClient(app, client=LOCAL) as client:
        response = client.post(
            "/api/upload", files={"file": ("lecture.wav", wav_bytes(speech(1.0)), "audio/wav")}
        )

    assert response.status_code == 413


def test_upload_produces_captions_and_export(client):
    audio = np.concatenate([speech(1.0), silence(1.0)])
    with client.websocket_connect("/ws/student") as student:
        read_until(student, "history")
        response = client.post(
            "/api/upload", files={"file": ("lecture.wav", wav_bytes(audio), "audio/wav")}
        )
        assert response.status_code == 202
        caption = read_until(student, "caption")
        read_until(student, "summary")

    assert caption["text"] == "hello class"
    export = client.get("/api/export.md")
    assert export.status_code == 200
    assert "hello class" in export.text
    assert "[00:0" in export.text


def test_join_returns_student_url_and_qr(client):
    body = client.get("/api/join").json()

    assert body["url"].endswith(":8000/s")
    assert body["qr_svg"].startswith("<svg")


def test_join_qr_scales_without_cropping(client):
    svg = client.get("/api/join").json()["qr_svg"]
    opening_tag = svg[: svg.index(">")]

    assert "viewBox=" in opening_tag
    assert "width=" not in opening_tag


def test_translate_unavailable_without_model(client):
    response = client.post("/api/translate", json={"text": "Hello", "target": "hin_Deva"})

    assert response.status_code == 503


def test_summary_refresh_is_accepted(client):
    assert client.post("/api/summary/refresh").status_code == 202


def test_summary_refresh_requires_local_teacher(remote_client):
    assert remote_client.post("/api/summary/refresh").status_code == 403


def post_upload_without_body(app, client, headers):
    """Call /api/upload directly and report how many body chunks the app pulled."""
    pulled = []
    sent = []

    async def receive():
        pulled.append(1)
        return {"type": "http.request", "body": b"x" * 65536, "more_body": True}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/upload",
        "raw_path": b"/api/upload",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"127.0.0.1:8765"), *headers],
        "client": client,
        "server": ("127.0.0.1", 8765),
        "app": app,
    }
    asyncio.run(app(scope, receive, send))
    return sent[0]["status"], len(pulled)


MULTIPART = (b"content-type", b"multipart/form-data; boundary=x")


def test_upload_from_another_device_is_refused_before_the_body_is_read(client, app):
    headers = [MULTIPART, (b"content-length", b"10485760")]

    assert post_upload_without_body(app, REMOTE, headers) == (403, 0)


def test_upload_declaring_a_size_over_the_limit_is_refused_before_the_body_is_read(client, app):
    headers = [MULTIPART, (b"content-length", str(600 * 1024 * 1024).encode())]

    assert post_upload_without_body(app, LOCAL, headers) == (413, 0)


def test_upload_without_a_declared_size_is_refused(client, app):
    assert post_upload_without_body(app, LOCAL, [MULTIPART]) == (411, 0)


def test_upload_without_a_file_field_is_rejected(client):
    response = client.post("/api/upload", data={"title": "x"})

    assert response.status_code == 400


def test_export_filename_keeps_a_non_latin_title(client):
    client.post("/api/session", json={"title": "गणित: भिन्न"})

    response = client.get("/api/export.md")

    assert response.status_code == 200
    disposition = response.headers["content-disposition"]
    assert 'filename="lecture.md"' in disposition
    assert "filename*=UTF-8''%E0%A4%97%E0%A4%A3%E0%A4%BF%E0%A4%A4" in disposition


def test_export_filename_is_ascii_safe_for_a_plain_title(client):
    client.post("/api/session", json={"title": "Class 7: Light & Shadow"})

    disposition = client.get("/api/export.md").headers["content-disposition"]

    assert 'filename="Class-7-Light-Shadow.md"' in disposition
