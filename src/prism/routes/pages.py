from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from prism.network import is_local

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

router = APIRouter(include_in_schema=False)


@router.get("/")
def teacher_console(request: Request) -> Response:
    if not is_local(request.client.host if request.client else None):
        return RedirectResponse("/s")
    return FileResponse(WEB_DIR / "teacher.html")


@router.get("/s")
def student_view() -> FileResponse:
    return FileResponse(WEB_DIR / "student.html")


class RevalidatedStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
