from fastapi import APIRouter, WebSocket

router = APIRouter()


@router.websocket("/ws/training")
async def training_progress(ws: WebSocket) -> None:
    await ws.accept()
    # TODO: 推送训练进度与日志
    await ws.close()
