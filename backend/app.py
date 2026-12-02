from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.chat_service import answer_chat
from backend.schemas import ChatRequest, ChatResponse

app = FastAPI(title="Course Teaching Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    response = answer_chat(request.message, request.history)
    if response.error:
        return JSONResponse(status_code=500, content=response.model_dump())
    return response
