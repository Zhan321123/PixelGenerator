"""后台任务运行器:分泳道(io/train)各自单 worker 串行,支持协作式取消。

泳道分离:训练一跑数小时,不能阻塞清洗/导入等 IO 任务;同泳道串行避免资源争抢。
任务状态仅内存持有(开发期),重启即清;训练指标等需持久化的数据由各域自行落库。
"""
import threading
import traceback
import uuid
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field


@dataclass
class Task:
    id: str
    kind: str
    label: str
    lane: str = "io"
    status: str = "running"  # running | done | error | canceled
    progress: int = 0
    total: int = 0
    message: str = ""
    meta: dict = field(default_factory=dict)  # 业务定位键(如 model_id),供查找/取消
    result: dict | None = None
    error: str | None = None


UpdateFn = Callable[[int, int, str], None]  # (progress, total, message)
TaskFn = Callable[[UpdateFn, threading.Event], dict]  # (update, cancel_event)


class TaskRunner:
    def __init__(self, lanes: tuple[str, ...] = ("io", "train")) -> None:
        self._pools = {
            lane: ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"task-{lane}")
            for lane in lanes
        }
        self._tasks: dict[str, Task] = {}
        self._cancels: dict[str, threading.Event] = {}
        self._order: deque[str] = deque(maxlen=200)
        self._lock = threading.Lock()
        self.on_update: Callable[[dict], None] | None = None  # main 注入 WS 广播

    def _emit(self, task: Task) -> None:
        if self.on_update:
            try:
                self.on_update(asdict(task))
            except Exception:
                pass  # 广播失败不影响任务本身

    def submit(self, kind: str, label: str, fn: TaskFn, *, lane: str = "io",
               meta: dict | None = None) -> Task:
        task = Task(id=uuid.uuid4().hex[:12], kind=kind, label=label, lane=lane,
                    meta=meta or {})
        cancel = threading.Event()
        with self._lock:
            self._tasks[task.id] = task
            self._cancels[task.id] = cancel
            self._order.append(task.id)

        def update(progress: int, total: int, message: str = "") -> None:
            task.progress, task.total, task.message = progress, total, message
            self._emit(task)

        def run() -> None:
            self._emit(task)
            if cancel.is_set():  # 排队期间即被取消,不再进入业务函数
                task.status = "canceled"
                self._emit(task)
                return
            try:
                task.result = fn(update, cancel)
                task.status = "canceled" if cancel.is_set() else "done"
            except Exception:
                if cancel.is_set():
                    task.status = "canceled"
                else:
                    task.status = "error"
                    task.error = traceback.format_exc(limit=3)
            self._emit(task)

        self._pools[lane].submit(run)
        return task

    def cancel(self, task_id: str) -> bool:
        """置取消标记;业务函数须在循环内检查 cancel_event 协作退出。"""
        with self._lock:
            ev = self._cancels.get(task_id)
            task = self._tasks.get(task_id)
            if ev is None or task is None or task.status != "running":
                return False
            ev.set()
            return True

    def find_running(self, kind: str, **meta) -> Task | None:
        with self._lock:
            for t in self._tasks.values():
                if t.status == "running" and t.kind == kind and \
                        all(t.meta.get(k) == v for k, v in meta.items()):
                    return t
            return None

    def list(self) -> list[dict]:
        with self._lock:
            ids = list(self._order)
            return [asdict(self._tasks[i]) for i in ids]

    def get(self, task_id: str) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
            return asdict(task) if task else None
