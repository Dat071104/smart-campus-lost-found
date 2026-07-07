from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services.usage_store import DBUsageStore

router = APIRouter(prefix="/access-codes")


class RedeemRequest(BaseModel):
    code: str = Field(min_length=1, max_length=128)


class RedeemResponse(BaseModel):
    ok: bool
    reason: str = ""


@router.post("/redeem", response_model=RedeemResponse)
def redeem_access_code(
    payload: RedeemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RedeemResponse:
    store = DBUsageStore()
    success = store.redeem_code(user_id=current_user.id, plaintext=payload.code, db=db)
    if success:
        return RedeemResponse(ok=True, reason="redeemed")
    return RedeemResponse(ok=False, reason="invalid_or_expired_code")
