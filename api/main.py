import os
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from agents.super_admin_agent import run_super_admin_agent

ENV_PATH = Path(__file__).resolve().parent.parent / "config" / ".env"
if ENV_PATH.exists():
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

app = FastAPI(
    title="Tenbit Super Admin Agent API",
    version="1.0.0",
)

EXPECTED_API_KEY = os.getenv("SUPER_ADMIN_API_KEY", "").strip()


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000, description="Super Admin / CEO question")
    chat_history: list[dict] = Field(
        default_factory=list,
        description="Previous conversation turns: [{'role': 'user'|'assistant', 'content': '...'}]",
    )


class QueryResponse(BaseModel):
    answer: str


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "super_admin_agent"}


@app.post("/api/super-admin/query", response_model=QueryResponse)
def super_admin_query(
    payload: QueryRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
):
    if not EXPECTED_API_KEY or x_api_key != EXPECTED_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized: invalid or missing API key")
    try:
        answer = run_super_admin_agent(
            payload.query,
            chat_history=payload.chat_history,
        )
        return QueryResponse(answer=answer)
    except Exception:
        raise HTTPException(status_code=500, detail="Internal agent error")