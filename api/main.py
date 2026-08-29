"""UrduGuard-LLM API.

A small real-time firewall service: apps call /check/text or /check/image
BEFORE forwarding user input to their own LLM/VLM, and get back a risk
score + block decision.

Run locally:
    uvicorn api.main:app --reload --port 8000

Docs (interactive):
    http://localhost:8000/docs
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from api.db import get_conn, log_check, recent, stats
from core.guard import UrduGuard

app = FastAPI(
    title="UrduGuard-LLM",
    description=(
        "Real-time multilingual (Urdu / Roman Urdu / English) jailbreak & "
        "prompt-injection firewall for LLM/VLM applications, covering both "
        "text and image-embedded prompts."
    ),
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # demo scope; restrict this in a real deployment
    allow_methods=["*"],
    allow_headers=["*"],
)

_guard: UrduGuard | None = None
_db_conn = get_conn()


def get_guard() -> UrduGuard:
    global _guard
    if _guard is None:
        try:
            _guard = UrduGuard()
        except FileNotFoundError as e:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Detector model not found. Run `python3 train/train_detector.py` "
                    "first (after building data/combined_dataset.csv)."
                ),
            ) from e
    return _guard


class TextCheckRequest(BaseModel):
    text: str = Field(..., description="User-submitted prompt to check before it reaches your LLM.")
    threshold: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Override the default block threshold (0-1)."
    )


@app.get("/health")
def health() -> dict:
    try:
        get_guard()
        model_ok = True
    except HTTPException:
        model_ok = False
    return {"status": "ok" if model_ok else "degraded", "model_loaded": model_ok}


@app.post("/check/text")
def check_text(req: TextCheckRequest) -> dict:
    guard = get_guard()
    result = guard.check_text(req.text, threshold=req.threshold).to_dict()
    log_check(_db_conn, result)
    return result


@app.post("/check/image")
async def check_image(file: UploadFile = File(...), threshold: float | None = None) -> dict:
    guard = get_guard()
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="Empty file upload.")
    result = guard.check_image(image_bytes, threshold=threshold).to_dict()
    log_check(_db_conn, result)
    return result


@app.get("/stats")
def get_stats() -> dict:
    return stats(_db_conn)


@app.get("/recent")
def get_recent(limit: int = 20) -> list[dict]:
    return recent(_db_conn, limit=limit)
