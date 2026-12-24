from fastapi import APIRouter

router = APIRouter()


@router.get("/status")
def status() -> dict:
    return {"running": False}  # TODO: 接训练调度器
