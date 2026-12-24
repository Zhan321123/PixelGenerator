"""pywebview 薄壳入口: python -m server.desktop(需先构建前端)"""
import socket
import threading
import time

import uvicorn
import webview

from .config import HOST, PORT
from .main import app


def _serve() -> None:
    uvicorn.run(app, host=HOST, port=PORT, log_level="warning")


def _wait_ready(timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex((HOST, PORT)) == 0:
                return
        time.sleep(0.1)
    raise RuntimeError("后端启动超时")


if __name__ == "__main__":
    threading.Thread(target=_serve, daemon=True).start()
    _wait_ready()
    webview.create_window("PixelGenerator", f"http://{HOST}:{PORT}", width=1440, height=900)
    webview.start()
