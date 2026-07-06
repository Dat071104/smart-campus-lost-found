from pydantic import BaseModel


class CapabilitiesResponse(BaseModel):
    text_ai_suggest: bool
    vision_suggest: bool
