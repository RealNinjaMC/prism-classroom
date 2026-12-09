import asyncio
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

import segno
from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from prism import __version__
from prism.classroom import Classroom, ClassroomBusy
from prism.export import notes_markdown
from prism.network import is_teacher, lan_addresses
from prism.translate import SUPPORTED

READ_CHUNK = 1024 * 1024
MULTIPART_OVERHEAD = 64 * 1024
NOT_FILENAME_SAFE = re.compile(r"[^A-Za-z0-9]+")

router = APIRouter(prefix="/api")


class NewSession(BaseModel):
    title: str = Field(default="", max_length=120)


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    target: str


def classroom_of(request: Request) -> Classroom:
    return request.app.state.classroom


def require_teacher(request: Request) -> None:
    client_host = request.client.host if request.client else None
    if not is_teacher(client_host, request.headers.get("origin"), request.headers.get("host")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the teacher's computer can do this")


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    classroom = classroom_of(request)
    summaries = classroom.engines.summaries
    return {
        "status": "ok",
        "version": __version__,
        "asr_model": classroom.settings.asr_model,
        "summary_mode": summaries.mode if summaries else "off",
        "translation": classroom.engines.translator is not None,
    }


@router.get("/session")
def session_status(request: Request) -> dict[str, Any]:
    return classroom_of(request).session.status()


@router.post("/session", status_code=status.HTTP_201_CREATED)
async def new_session(body: NewSession, request: Request) -> dict[str, Any]:
    require_teacher(request)
    try:
        session = await classroom_of(request).new_session(body.title)
    except ClassroomBusy as busy:
        raise HTTPException(status.HTTP_409_CONFLICT, str(busy)) from busy
    return session.status()


@router.post("/summary/refresh", status_code=status.HTTP_202_ACCEPTED)
async def refresh_summary(request: Request) -> dict[str, str]:
    require_teacher(request)
    classroom = classroom_of(request)
    if classroom.engines.summaries is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Summaries are turned off")
    classroom.refresh_summary()
    return {"status": "accepted"}


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload(request: Request) -> dict[str, Any]:
    require_teacher(request)
    classroom = classroom_of(request)
    limit = classroom.settings.max_upload_mb * 1024 * 1024
    _check_declared_size(request, limit)
    try:
        classroom.ensure_free()
        async with request.form(max_files=1, max_fields=0) as form:
            file = form.get("file")
            if not isinstance(file, UploadFile):
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST, "Send the recording in a form field named file"
                )
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "upload"
                await _save_limited(file, path, limit)
                audio = await asyncio.to_thread(_decode, path)
        await classroom.start_upload(audio)
    except ClassroomBusy as busy:
        raise HTTPException(status.HTTP_409_CONFLICT, str(busy)) from busy
    return {"status": "processing", "duration_s": round(len(audio) / 16_000, 1)}


@router.get("/export.md")
def export_notes(request: Request) -> Response:
    session = classroom_of(request).session
    body = notes_markdown(
        session.title, session.store.segments(session.id), session.summary, datetime.now()
    )
    fallback = NOT_FILENAME_SAFE.sub("-", session.title).strip("-") or "lecture"
    disposition = f'attachment; filename="{fallback}.md"'
    if session.title.strip() and not session.title.isascii():
        disposition += f"; filename*=UTF-8''{quote(session.title.strip())}.md"
    return Response(
        body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": disposition},
    )


@router.get("/join")
def join(request: Request) -> dict[str, str]:
    port = classroom_of(request).settings.port
    url = f"http://{lan_addresses()[0]}:{port}/s"
    return {"url": url, "qr_svg": segno.make(url, error="m").svg_inline(scale=6, omitsize=True)}


@router.post("/translate")
async def translate(body: TranslateRequest, request: Request) -> dict[str, str]:
    translator = classroom_of(request).engines.translator
    if translator is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Translation is not installed")
    if body.target not in SUPPORTED:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unsupported language {body.target}")
    translated = await asyncio.to_thread(translator.translate, [body.text], body.target)
    return {"text": translated[0]}


def _check_declared_size(request: Request, limit: int) -> None:
    declared = request.headers.get("content-length")
    if declared is None or not declared.isdigit():
        raise HTTPException(status.HTTP_411_LENGTH_REQUIRED, "The upload must declare its size")
    if int(declared) > limit + MULTIPART_OVERHEAD:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"File is larger than {limit // (1024 * 1024)} MB"
        )


async def _save_limited(file: UploadFile, path: Path, limit: int) -> None:
    written = 0
    with path.open("wb") as out:
        while chunk := await file.read(READ_CHUNK):
            written += len(chunk)
            if written > limit:
                raise HTTPException(
                    status.HTTP_413_CONTENT_TOO_LARGE,
                    f"File is larger than {limit // (1024 * 1024)} MB",
                )
            out.write(chunk)


def _decode(path: Path):
    from prism.asr.whisper import decode_audio_file

    try:
        audio = decode_audio_file(path)
    except Exception as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Could not read audio file") from error
    if len(audio) == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Could not read audio file")
    return audio
