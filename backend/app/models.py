from typing import Literal

from pydantic import BaseModel, Field

from .config import settings


class ClientEvent(BaseModel):
    type: Literal["chat_message", "code_update", "end_interview", "ping"]
    client_seq: int | None = Field(default=None, ge=0)
    payload: dict = Field(default_factory=dict)


class ChatPayload(BaseModel):
    text: str = Field(min_length=1, max_length=settings.max_chat_chars)


class CodePayload(BaseModel):
    code: str = Field(max_length=settings.max_code_chars)
