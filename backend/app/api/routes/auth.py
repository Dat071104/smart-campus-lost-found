from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps.auth import get_current_user
from app.core.rate_limit import limiter, login_rate_limit, rate_limit_exempt
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AuthSessionResponse,
    LoginRequest,
    UpdateLocaleRequest,
    UserProfile,
    UserRegisterRequest,
)
from app.services.auth import authenticate_user, build_auth_session, create_user, update_user_locale

router = APIRouter(prefix="/auth")


@router.post("/register", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> AuthSessionResponse:
    user = create_user(db, email=str(payload.email), password=payload.password, locale=payload.locale)
    return build_auth_session(user)


@router.post("/login", response_model=AuthSessionResponse)
@limiter.limit(login_rate_limit, exempt_when=rate_limit_exempt)
def login(request: Request, payload: LoginRequest, db: Session = Depends(get_db)) -> AuthSessionResponse:
    user = authenticate_user(db, email=str(payload.email), password=payload.password)
    return build_auth_session(user)


@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user)) -> UserProfile:
    return UserProfile.model_validate(current_user)


@router.patch("/me/locale", response_model=UserProfile)
def patch_my_locale(
    payload: UpdateLocaleRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserProfile:
    user = update_user_locale(db, user=current_user, locale=payload.locale)
    return UserProfile.model_validate(user)
