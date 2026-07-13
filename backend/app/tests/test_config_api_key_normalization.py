from app.core.config import Settings


def test_optional_ai_keys_are_trimmed_before_provider_header_use() -> None:
    settings = Settings(
        DEEPSEEK_API_KEY="  deepseek-test  ",
        GEMINI_API_KEY="\tgemini-test\n",
        ZAI_API_KEY=" zai-test ",
    )

    assert settings.deepseek_api_key == "deepseek-test"
    assert settings.gemini_api_key == "gemini-test"
    assert settings.zai_api_key == "zai-test"


def test_blank_optional_ai_key_normalizes_to_none() -> None:
    settings = Settings(GEMINI_API_KEY=" \t ")

    assert settings.gemini_api_key is None


def test_numbered_pool_slots_are_trimmed_and_available() -> None:
    settings = Settings(
        ZAI_API_KEY_SLOT_1=" zai-slot-1 ",
        ZAI_API_KEY_SLOT_2="\tzai-slot-2\n",
    )

    assert settings.zai_api_key_slot_1 == "zai-slot-1"
    assert settings.zai_api_key_slot_2 == "zai-slot-2"
