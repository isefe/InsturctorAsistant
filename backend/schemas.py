from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    history: Optional[List[ChatMessage]] = None


class ChunkSource(BaseModel):
    citation_id: str
    course_code: Optional[str] = None
    course_id: Optional[str] = None
    chunk_id: Optional[str] = None
    chunk_index: Optional[int] = None
    score: float
    text: str


class ChatResponse(BaseModel):
    answer: str
    chosen_courses: List[str]
    chunks: List[ChunkSource]
    error: Optional[str] = None
