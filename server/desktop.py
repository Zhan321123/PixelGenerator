"""pywebview 薄壳入口: python -m server.desktop(需先构建前端)"""
import json
import os
import socket
import sys
import threading
import time
from pathlib import Path

import uvicorn
import webview

from .config import HOST, PORT

WATCHDOG_TIMEOUT_S = 15  # WS 全断(窗口关闭/崩溃)超过该秒数,后端自动退出

_BOOT_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>PixelGenerator</title>
<style>
  body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;
       background:#141414;color:#ddd;font:14px/1.6 system-ui,sans-serif}
  #box{width:420px;text-align:center}
  h1{font-size:20px;font-weight:600;letter-spacing:.5px}
  #track{height:6px;background:#333;border-radius:3px;overflow:hidden;margin:24px 0 12px}
  #fill{height:100%;width:0;background:#4f8cff;border-radius:3px;transition:width .3s}
  #msg{color:#999;word-break:break-all}
</style></head>
<body><div id="box"><h1>PixelGenerator</h1>
  <div id="track"><div id="fill"></div></div><div id="msg">正在准备运行环境 ...</div>
</div>
<script>
window.pgProgress = function (pct, msg) {
  if (pct >= 0) document.getElementById('fill').style.width = pct + '%';
  if (msg) document.getElementById('msg').textContent = msg;
};
</script></body></html>"""


def _pick_port(preferred: int) -> int:
    """首选端口被占用时改用随机空闲端口,避免误连其他服务"""
    with socket.socket() as s:
        if s.connect_ex((HOST, preferred)) != 0:
            return preferred
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def _serve(port: int) -> None:
    from .main import app  # 延迟导入:首启动需先装好 torch

    uvicorn.run(app, host=HOST, port=port, log_level="warning")


def _wait_ready(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex((HOST, port)) == 0:
                return
        time.sleep(0.1)
    raise RuntimeError("后端启动超时")


def _report(window: webview.Window, pct: float, msg: str) -> None:
    try:
        window.evaluate_js(f"window.pgProgress({pct}, {json.dumps(msg, ensure_ascii=False)})")
    except Exception:  # 页面未就绪时丢弃,下一次进度会补上
        pass


def _startup(window: webview.Window, port: int) -> None:
    """GUI 就绪后执行:装 torch → 起服务 → 加载页面"""
    try:
        if getattr(sys, "frozen", False):
            from .bootstrap import ensure_torch

            runtime_dir = Path(sys.executable).resolve().parent / "runtime"
            ensure_torch(runtime_dir, on_progress=lambda pct, msg: _report(window, pct, msg))
        threading.Thread(target=_serve, args=(port,), daemon=True).start()
        _wait_ready(port)
        window.load_url(f"http://{HOST}:{port}")
    except Exception as e:
        _report(window, -1, f"启动失败: {e}")


def main() -> None:
    os.environ["PG_WATCHDOG_S"] = str(WATCHDOG_TIMEOUT_S)
    port = _pick_port(PORT)
    window = webview.create_window("PixelGenerator", html=_BOOT_HTML, width=1440, height=900)
    window.events.closed += lambda: os._exit(0)  # 关窗即退出,不等清理
    webview.start(_startup, (window, port))


if __name__ == "__main__":
    main()
