import asyncio
import contextlib
import json
import time
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from prism.asr.worker import AsrWorker
from prism.classroom import Classroom, ClassroomBusy
from prism.network import is_teacher

CONFUSED_COOLDOWN_S = 10.0
LIVENESS_CHECK_S = 5.0

router = APIRouter()


def classroom_of(socket: WebSocket) -> Classroom:
    return socket.app.state.classroom


@router.websocket("/ws/teacher")
async def teacher_socket(socket: WebSocket) -> None:
    client_host = socket.client.host if socket.client else None
    if not is_teacher(client_host, socket.headers.get("origin"), socket.headers.get("host")):
        await socket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await socket.accept()
    classroom = classroom_of(socket)
    worker: AsrWorker | None = None
    try:
        while True:
            message = await socket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if message.get("bytes") is not None:
                if worker is not None:
                    worker.push(message["bytes"])
                continue
            command = _parse(message.get("text"))
            if command == "start" and worker is None:
                try:
                    worker = await classroom.start_mic()
                except ClassroomBusy as busy:
                    await socket.send_json({"type": "error", "message": str(busy)})
                    continue
                await socket.send_json({"type": "state", "recording": True})
            elif command == "stop" and worker is not None:
                await classroom.stop(worker)
                worker = None
                await socket.send_json({"type": "state", "recording": False})
    except WebSocketDisconnect:
        pass
    finally:
        if worker is not None:
            await classroom.stop(worker)


@router.websocket("/ws/student")
async def student_socket(socket: WebSocket) -> None:
    await socket.accept()
    classroom = classroom_of(socket)
    queue = await classroom.session.subscribe()
    try:
        await socket.send_json(classroom.session.snapshot())
        await classroom.session.broadcast_status()
        sender = asyncio.create_task(_forward(socket, classroom, queue))
        receiver = asyncio.create_task(_listen(socket, classroom))
        done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in pending:
            with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect):
                await task
        for task in done:
            with contextlib.suppress(WebSocketDisconnect):
                task.result()
    finally:
        classroom.session.unsubscribe(queue)
        await classroom.session.broadcast_status()


async def _forward(
    socket: WebSocket, classroom: Classroom, queue: asyncio.Queue[dict[str, Any]]
) -> None:
    while True:
        try:
            message = await asyncio.wait_for(queue.get(), LIVENESS_CHECK_S)
        except TimeoutError:
            if not classroom.session.is_subscribed(queue):
                await socket.close(code=status.WS_1013_TRY_AGAIN_LATER)
                return
            continue
        await socket.send_json(message)


async def _listen(socket: WebSocket, classroom: Classroom) -> None:
    last_confused = -CONFUSED_COOLDOWN_S
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", status.WS_1000_NORMAL_CLOSURE))
        command = _parse(message.get("text"))
        if command == "ping":
            await socket.send_json({"type": "pong"})
        elif command == "confused":
            now = time.monotonic()
            if now - last_confused >= CONFUSED_COOLDOWN_S:
                last_confused = now
                await classroom.session.mark_confused()


def _parse(text: str | None) -> str | None:
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    return payload.get("type") if isinstance(payload, dict) else None
