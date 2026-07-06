from app.core.config import Settings


def ai_features_enabled(settings: Settings) -> bool:
    return settings.use_local_ai and settings.local_ai_mode != "disabled"
