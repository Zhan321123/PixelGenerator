from fastapi import APIRouter

router = APIRouter()


@router.get("")
def list_datasets() -> list[str]:
    return []  # TODO: 扫描 DATASETS_DIR
