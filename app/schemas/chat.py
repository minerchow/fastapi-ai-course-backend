from typing import Literal
from pydantic import BaseModel, Field

class ChatMessage(BaseModel):
    """历史消息：用户消息或者助手的消息"""

    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    """一次提问的请求"""

    question: str = Field(min_length=1, description="用户问题")
    turn_id: str = Field(min_length=1, description="本轮对话唯一标识，用于识别同一轮的重复工具调用")
    history: list[ChatMessage] = Field(default_factory=list)