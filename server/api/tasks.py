"""任务快照路由(增量更新走 /ws/tasks)。挂载于 /api/tasks。"""
from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


@router.get("")
def list_tasks(request: Request) -> list[dict]:
    return request.app.state.task_runner.list()


@router.get("/{task_id}")
def get_task(task_id: str, request: Request) -> dict:
    task = request.app.state.task_runner.get(task_id)
    if task is None:
        raise HTTPException(404, "任务不存在")
    return task


@router.post("/{task_id}/cancel", status_code=202)
def cancel_task(task_id: str, request: Request) -> dict:
    """协作式取消:置标记,任务在下一检查点退出并落断点。"""
    if not request.app.state.task_runner.cancel(task_id):
        raise HTTPException(409, "任务不存在或已结束")
    return {"task_id": task_id}
