from fastapi import APIRouter, Depends

from app.api.deps.auth import require_admin
from app.models.user import User

router = APIRouter(prefix="/admin")


@router.get("/health")
def admin_health(_: User = Depends(require_admin)) -> dict[str, str]:
    return {
        "status": "ok",
        "scope": "admin",
    }
