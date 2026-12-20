r"""Minimal, production-grade FastAPI chat backed by a local Ollama instance.

Endpoints:
    GET    /          - Serve the single-page HTML chat UI
    GET    /health    - Probe Ollama reachability
    POST   /chat      - Forward a user prompt to Ollama and return its answer

Run:
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    ollama serve            # separate terminal, if not already running
    uvicorn main:app --reload --host 127.0.0.1 --port 8000

Environment variables:
    OLLAMA_BASE_URL   Ollama host (default: http://localhost:11434)
    OLLAMA_MODEL      Model name (default: qwen3.5:4b)
    HEALTH_TIMEOUT    Health-check timeout in seconds (default: 3)
    CHAT_TIMEOUT      Chat-request timeout in seconds (default: 120)
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Configuration (env-over-default, no external settings library required)
# ---------------------------------------------------------------------------
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:4b")
HEALTH_TIMEOUT = float(os.getenv("HEALTH_TIMEOUT", "3"))
CHAT_TIMEOUT = float(os.getenv("CHAT_TIMEOUT", "120"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("ollama-chat")

# ---------------------------------------------------------------------------
# Shared, reused HTTP client (created once in lifespan, closed on shutdown)
# ---------------------------------------------------------------------------
_http_client: httpx.AsyncClient | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: spin up a shared httpx client, tear it down on exit."""
    global _http_client
    _http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(connect=5.0, read=10.0, write=10.0, pool=10.0),
    )
    logger.info("Ollama chat API starting (model=%s, base=%s)", OLLAMA_MODEL, OLLAMA_BASE_URL)
    try:
        yield
    finally:
        await _http_client.aclose()
        logger.info("Ollama chat API shutting down")


app = FastAPI(lifespan=lifespan)


# ---------------------------------------------------------------------------
# Request / response schemas
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    """Incoming chat payload from the frontend."""
    prompt: str


class ChatResponse(BaseModel):
    """Response returned to the frontend after Ollama generates an answer."""
    response: str


class HealthResponse(BaseModel):
    """Health-check payload describing Ollama reachability."""
    status: str
    ollama: str


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/health", response_model=HealthResponse, tags=["system"])
async def health() -> HealthResponse:
    """Return 200 if Ollama is reachable, otherwise 503.

    We hit Ollama's ``/api/tags`` endpoint because a successful response proves
    the daemon is actually up and answering, not merely that the port is open.
    """
    assert _http_client is not None
    try:
        resp = await _http_client.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=HEALTH_TIMEOUT)
        resp.raise_for_status()
        return HealthResponse(status="ok", ollama="reachable")
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        logger.warning("Ollama health check failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=HealthResponse(status="degraded", ollama="unreachable"),
        )
    except httpx.HTTPStatusError as exc:
        logger.warning("Ollama returned non-2xx status: %s", exc.response.status_code)
        raise HTTPException(
            status_code=503,
            detail=HealthResponse(status="degraded", ollama="unreachable"),
        )


@app.post("/chat", response_model=ChatResponse, tags=["chat"])
async def chat(req: ChatRequest) -> ChatResponse:
    """Forward ``prompt`` to Ollama's ``/api/generate`` and return the text."""
    assert _http_client is not None
    payload: dict[str, Any] = {
        "model": OLLAMA_MODEL,
        "prompt": req.prompt,
        "stream": False,  # keep the frontend simple: one request, one response
    }

    try:
        resp = await _http_client.post(
            f"{OLLAMA_BASE_URL}/api/generate",
            json=payload,
            timeout=CHAT_TIMEOUT,
        )
        resp.raise_for_status()
    except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
        logger.error("Cannot connect to Ollama: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Ollama is not reachable. Is `ollama serve` running?",
        )
    except httpx.ReadTimeout as exc:
        logger.error("Ollama request timed out: %s", exc)
        raise HTTPException(
            status_code=504,
            detail="Ollama request timed out. Try a smaller model or shorter prompt.",
        )
    except httpx.HTTPStatusError as exc:
        logger.error("Ollama returned error %s: %s", exc.response.status_code, exc.response.text)
        raise HTTPException(
            status_code=502,
            detail=f"Ollama error: {exc.response.status_code}",
        )

    data = resp.json()
    return ChatResponse(response=data.get("response", ""))


@app.get("/", tags=["ui"])
async def index() -> FileResponse:
    """Serve the single-page HTML chat interface."""
    return FileResponse("index.html")