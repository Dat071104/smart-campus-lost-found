import pytest
from pydantic import ValidationError

from app.core.config import INSECURE_DEFAULT_JWT_SECRET_KEY, Settings


def test_production_env_with_default_secret_fails_fast() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY must be set"):
        Settings(APP_ENV="production", JWT_SECRET_KEY=INSECURE_DEFAULT_JWT_SECRET_KEY)


def test_production_env_with_real_secret_boots() -> None:
    settings = Settings(APP_ENV="production", JWT_SECRET_KEY="a-real-32-plus-character-secret-value")

    assert settings.app_env == "production"
    assert settings.jwt_secret_key == "a-real-32-plus-character-secret-value"


def test_dev_env_with_default_secret_still_boots() -> None:
    settings = Settings(APP_ENV="development", JWT_SECRET_KEY=INSECURE_DEFAULT_JWT_SECRET_KEY)

    assert settings.app_env == "development"
    assert settings.jwt_secret_key == INSECURE_DEFAULT_JWT_SECRET_KEY


def test_default_env_with_default_secret_still_boots() -> None:
    settings = Settings(JWT_SECRET_KEY=INSECURE_DEFAULT_JWT_SECRET_KEY)

    assert settings.app_env == "development"
    assert settings.jwt_secret_key == INSECURE_DEFAULT_JWT_SECRET_KEY
