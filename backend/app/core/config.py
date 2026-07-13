from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SUPPORTED_STORE_BACKENDS = {"db", "redis"}

INSECURE_DEFAULT_JWT_SECRET_KEY = "change-me-in-local-env-please-use-32-plus"
PRODUCTION_APP_ENVS = {"production", "prod"}
SUPPORTED_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Campus Lost & Found API", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    debug: bool = Field(default=False, alias="APP_DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/campus_lost_found",
        alias="DATABASE_URL",
    )
    db_echo: bool = Field(default=False, alias="DB_ECHO")
    jwt_secret_key: str = Field(
        default=INSECURE_DEFAULT_JWT_SECRET_KEY,
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    allowed_origins: str = Field(default="", alias="ALLOWED_ORIGINS")

    # Phase P3 - rate limiting (env-gated, mirrors ALLOWED_ORIGINS: disabled by
    # default so dev/compose/test behavior is unchanged; opt in for production).
    rate_limit_enabled: bool = Field(default=False, alias="RATE_LIMIT_ENABLED")
    rate_limit_login: str = Field(default="5/minute", alias="RATE_LIMIT_LOGIN")
    rate_limit_write: str = Field(default="20/minute", alias="RATE_LIMIT_WRITE")

    # Phase P5 - structured logging (request logging remains disabled by default
    # so dev/compose/test behavior is unchanged until production opts in).
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_format: Literal["plain", "json"] = Field(default="plain", alias="LOG_FORMAT")
    log_requests_enabled: bool = Field(default=False, alias="LOG_REQUESTS_ENABLED")

    # Phase 09 – image upload
    upload_dir: str = Field(default="uploads", alias="UPLOAD_DIR")
    max_image_size_bytes: int = Field(default=5242880, alias="MAX_IMAGE_SIZE_BYTES")  # 5 MiB

    # Phase 10 - semantic matching
    enable_semantic_matching: bool = Field(default=True, alias="ENABLE_SEMANTIC_MATCHING")

    # Phase 11A - Local AI
    use_local_ai: bool = Field(default=False, alias="USE_LOCAL_AI")
    local_ai_mode: Literal["disabled", "local_demo", "internal_server"] = Field(
        default="disabled",
        alias="LOCAL_AI_MODE",
    )
    local_ai_provider: str = Field(default="ollama", alias="LOCAL_AI_PROVIDER")
    local_ai_model: str = Field(default="gemma3:4b", alias="LOCAL_AI_MODEL")
    local_ai_timeout: float = Field(default=12.0, alias="LOCAL_AI_TIMEOUT")
    # Local inference may need a cold-model window. Hosted calls use the
    # separate bounded AI_HOSTED_TIMEOUT_MS budget below.
    local_ai_timeout_ms: int = Field(default=60000, alias="LOCAL_AI_TIMEOUT_MS")
    local_ai_model_path: str | None = Field(default=None, alias="LOCAL_AI_MODEL_PATH")
    local_ai_url: str = Field(default="http://localhost:11434", alias="LOCAL_AI_URL")

    # Optional per-surface overrides. If unset, the existing LOCAL_AI_* values
    # remain the source of truth to preserve backward compatibility.
    ai_text_provider: str | None = Field(default=None, alias="AI_TEXT_PROVIDER")
    ai_text_model: str | None = Field(default=None, alias="AI_TEXT_MODEL")
    ai_text_model_path: str | None = Field(default=None, alias="AI_TEXT_MODEL_PATH")
    ai_text_url: str | None = Field(default=None, alias="AI_TEXT_URL")
    ai_hosted_timeout_ms: int = Field(default=20000, alias="AI_HOSTED_TIMEOUT_MS")
    ai_vision_provider: str | None = Field(default=None, alias="AI_VISION_PROVIDER")
    ai_vision_model: str | None = Field(default=None, alias="AI_VISION_MODEL")
    ai_vision_model_path: str | None = Field(default=None, alias="AI_VISION_MODEL_PATH")
    ai_vision_url: str | None = Field(default=None, alias="AI_VISION_URL")
    # Hosted vision fallback chain (optional). When set, vision may try:
    # primary AI_VISION_* → AI_VISION_FALLBACK_* → local LOCAL_AI_* (ollama/gemma).
    ai_vision_fallback_provider: str | None = Field(
        default=None, alias="AI_VISION_FALLBACK_PROVIDER"
    )
    ai_vision_fallback_model: str | None = Field(
        default=None, alias="AI_VISION_FALLBACK_MODEL"
    )
    ai_vision_fallback_url: str | None = Field(
        default=None, alias="AI_VISION_FALLBACK_URL"
    )

    # Phase M3.2 - DeepSeek provider (key is env/secret only; never given a default value)
    deepseek_api_key: str | None = Field(default=None, alias="DEEPSEEK_API_KEY")
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    # Stage F-prep: Z.AI / GLM vision key (env/secret only; never defaulted)
    zai_api_key: str | None = Field(default=None, alias="ZAI_API_KEY")
    # Optional operator-managed key pools. When one or more slots are configured,
    # they take precedence over the legacy singular key for that provider. Keeping
    # the singular variables preserves existing local/dev deployments.
    deepseek_api_key_slot_1: str | None = Field(default=None, alias="DEEPSEEK_API_KEY_SLOT_1")
    deepseek_api_key_slot_2: str | None = Field(default=None, alias="DEEPSEEK_API_KEY_SLOT_2")
    deepseek_api_key_slot_3: str | None = Field(default=None, alias="DEEPSEEK_API_KEY_SLOT_3")
    gemini_api_key_slot_1: str | None = Field(default=None, alias="GEMINI_API_KEY_SLOT_1")
    gemini_api_key_slot_2: str | None = Field(default=None, alias="GEMINI_API_KEY_SLOT_2")
    gemini_api_key_slot_3: str | None = Field(default=None, alias="GEMINI_API_KEY_SLOT_3")
    zai_api_key_slot_1: str | None = Field(default=None, alias="ZAI_API_KEY_SLOT_1")
    zai_api_key_slot_2: str | None = Field(default=None, alias="ZAI_API_KEY_SLOT_2")
    zai_api_key_slot_3: str | None = Field(default=None, alias="ZAI_API_KEY_SLOT_3")
    ai_key_cooldown_seconds: float = Field(default=65.0, alias="AI_KEY_COOLDOWN_SECONDS")
    ai_egress_allowed_hosts: str = Field(
        default="api.deepseek.com,api.z.ai,generativelanguage.googleapis.com",
        alias="AI_EGRESS_ALLOWED_HOSTS",
    )

    # Phase M3.3 - AI cost governance (default-OFF like RATE_LIMIT_ENABLED)
    ai_quota_enabled: bool = Field(default=False, alias="AI_QUOTA_ENABLED")
    ai_quota_per_user_daily: int = Field(default=20, alias="AI_QUOTA_PER_USER_DAILY")
    ai_budget_daily_ceiling: int = Field(default=1000, alias="AI_BUDGET_DAILY_CEILING")
    ai_ip_rate_limit: str = Field(default="30/minute", alias="AI_IP_RATE_LIMIT")
    ai_estimated_cost_per_call: float = Field(
        default=0.0001, alias="AI_ESTIMATED_COST_PER_CALL"
    )

    # Phase M3.5C — store backend selection for governance counters
    ai_store_backend: str = Field(default="db", alias="AI_STORE_BACKEND")
    redis_url: str = Field(default="redis://redis:6379/0", alias="REDIS_URL")
    redis_socket_timeout: float = Field(default=3.0, alias="REDIS_SOCKET_TIMEOUT")

    @model_validator(mode="after")
    def _fail_fast_on_insecure_production_secret(self) -> "Settings":
        if (
            self.app_env.strip().lower() in PRODUCTION_APP_ENVS
            and self.jwt_secret_key == INSECURE_DEFAULT_JWT_SECRET_KEY
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be set to a real secret when APP_ENV is "
                f"'{self.app_env}'; refusing to start with the insecure default."
            )
        return self

    @field_validator("ai_store_backend", mode="before")
    @classmethod
    def _validate_store_backend(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if normalized not in SUPPORTED_STORE_BACKENDS:
            allowed = ", ".join(sorted(SUPPORTED_STORE_BACKENDS))
            raise ValueError(f"AI_STORE_BACKEND must be one of: {allowed}")
        return normalized

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        normalized = str(value).strip().upper()
        if normalized not in SUPPORTED_LOG_LEVELS:
            allowed = ", ".join(sorted(SUPPORTED_LOG_LEVELS))
            raise ValueError(f"LOG_LEVEL must be one of: {allowed}")
        return normalized

    @field_validator(
        "deepseek_api_key",
        "gemini_api_key",
        "zai_api_key",
        "deepseek_api_key_slot_1",
        "deepseek_api_key_slot_2",
        "deepseek_api_key_slot_3",
        "gemini_api_key_slot_1",
        "gemini_api_key_slot_2",
        "gemini_api_key_slot_3",
        "zai_api_key_slot_1",
        "zai_api_key_slot_2",
        "zai_api_key_slot_3",
        mode="before",
    )
    @classmethod
    def _normalize_optional_api_key(cls, value: object) -> str | None:
        """Trim operator-pasted key whitespace before it reaches HTTP headers."""
        if value is None:
            return None
        normalized = str(value).strip()
        return normalized or None

    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
