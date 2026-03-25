from pydantic import BaseModel
from typing import Optional, Literal
from datetime import datetime


class AnalyzeRequest(BaseModel):
    chat_id: int
    text: Optional[str] = None
    file_content: Optional[str] = None   # base64
    file_type: Optional[Literal["pdf", "docx", "txt"]] = None


class AnalyzeResponse(BaseModel):
    session_id: str
    status: Literal["queued", "processing", "done", "error"]


class ClarifyRequest(BaseModel):
    chat_id: int
    answer: str


class StatusResponse(BaseModel):
    session_id: str
    status: Literal["queued", "processing", "waiting_clarification", "done", "error"]
    questions: Optional[list[str]] = None
    result: Optional[dict] = None
    error: Optional[str] = None


class SessionMetadata(BaseModel):
    session_id: str
    chat_id: int
    started_at: datetime
    finished_at: Optional[datetime] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    llm_calls: Optional[int] = None
    status: str
    feedback: Optional[Literal["like", "dislike"]] = None