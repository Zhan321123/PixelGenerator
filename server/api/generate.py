from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.post("")
def generate() -> None:
    raise HTTPException(status_code=501, detail="推理链路未实现")
