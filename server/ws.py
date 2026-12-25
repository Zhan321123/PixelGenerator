"""WebSocket 集线器:/ws/tasks 推送任务进度。连接即收全量快照,之后收增量。"""
import asyncio
import json
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()

_conns: set[WebSocket] = set()
_loop: asyncio.AbstractEventLoop | None = None
_idle_since: float | None = None  # 有过连接后首次全断的时刻(供桌面壳看门狗)


def set_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _loop
    _loop = loop


def idle_seconds() -> float | None:
    """窗口全断至今的秒数;有连接或从未连接时为 None"""
    return _idle_since and (time.time() - _idle_since)


def broadcast_sync(payload: dict) -> None:
    """从任意线程广播(任务运行器在线程池里)。"""
    if _loop and _conns:
        asyncio.run_coroutine_threadsafe(_broadcast(payload), _loop)


async def _broadcast(payload: dict) -> None:
    msg = json.dumps(payload, ensure_ascii=False)
    dead = []
    for ws in list(_conns):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _conns.discard(ws)


@router.websocket("/ws/tasks")
async def tasks_ws(ws: WebSocket) -> None:
    global _idle_since
    await ws.accept()
    _conns.add(ws)
    _idle_since = None
    try:
        snapshot = {"type": "snapshot", "tasks": ws.app.state.task_runner.list()}
        await ws.send_text(json.dumps(snapshot, ensure_ascii=False))
        while True:  # 客户端只收不发;receive 用于检测断开
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _conns.discard(ws)
        if not _conns:
            _idle_since = time.time()
