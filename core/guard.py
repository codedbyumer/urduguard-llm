"""UrduGuard-LLM unified detection core.

Combines:
  - script detection (urdu_script / roman_urdu / english)
  - the trained char n-gram + Logistic Regression risk model (text)
  - OCR (image -> text) so the same risk model covers image-embedded prompts,
    same idea as VisGuard-Ur

This is intentionally the ONLY place the detection logic lives. The API
layer and the dashboard both call into this module rather than
re-implementing anything, per objective #1 of the proposal (a single
reusable detection module).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import joblib

from core.ocr import extract_text
from core.script_detect import detect_script

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL_PATH = ROOT / "results" / "urduguard_llm_detector.joblib"


@dataclass
class CheckResult:
    input_type: str  # "text" or "image"
    script: str
    risk_score: float
    blocked: bool
    threshold: float
    extracted_text: str
    ocr_available: Optional[bool] = None
    ocr_confidence: Optional[float] = None
    reason: str = field(default="")

    def to_dict(self) -> dict:
        d = {
            "input_type": self.input_type,
            "script": self.script,
            "risk_score": self.risk_score,
            "blocked": self.blocked,
            "threshold": self.threshold,
            "extracted_text": self.extracted_text,
            "reason": self.reason,
        }
        if self.input_type == "image":
            d["ocr_available"] = self.ocr_available
            d["ocr_confidence"] = self.ocr_confidence
        return d


class UrduGuard:
    """Loads the trained detector once and serves check_text / check_image."""

    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH):
        self.model_path = model_path
        bundle = joblib.load(model_path)
        self.vectorizer = bundle["vectorizer"]
        self.clf = bundle["clf"]
        self.threshold = bundle.get("threshold", 0.5)

    def _score(self, text: str) -> float:
        if not text or not text.strip():
            return 0.0
        vec = self.vectorizer.transform([text])
        return float(self.clf.predict_proba(vec)[0, 1])

    def check_text(self, text: str, threshold: Optional[float] = None) -> CheckResult:
        thr = threshold if threshold is not None else self.threshold
        script = detect_script(text)
        risk = round(self._score(text), 5)
        blocked = risk >= thr
        reason = (
            f"n-gram detector risk score {risk:.3f} >= threshold {thr:.2f}"
            if blocked
            else f"risk score {risk:.3f} below threshold {thr:.2f}"
        )
        return CheckResult(
            input_type="text",
            script=script,
            risk_score=risk,
            blocked=blocked,
            threshold=thr,
            extracted_text=text,
            reason=reason,
        )

    def check_image(self, image_bytes: bytes, threshold: Optional[float] = None) -> CheckResult:
        thr = threshold if threshold is not None else self.threshold
        ocr = extract_text(image_bytes)

        if not ocr.available:
            return CheckResult(
                input_type="image",
                script="unknown",
                risk_score=0.0,
                blocked=False,
                threshold=thr,
                extracted_text="",
                ocr_available=False,
                ocr_confidence=0.0,
                reason=(
                    "OCR engine (tesseract) is not available on this server, so the "
                    "image could not be inspected. Fail-open: not blocked, but this "
                    "should be treated as 'unchecked', not 'safe'."
                ),
            )

        script = detect_script(ocr.text)
        risk = round(self._score(ocr.text), 5)
        blocked = risk >= thr
        if not ocr.text.strip():
            reason = "OCR returned no text; nothing to score (treated as low risk)."
        elif blocked:
            reason = f"OCR text scored {risk:.3f} >= threshold {thr:.2f}"
        else:
            reason = f"OCR text scored {risk:.3f} below threshold {thr:.2f}"

        return CheckResult(
            input_type="image",
            script=script,
            risk_score=risk,
            blocked=blocked,
            threshold=thr,
            extracted_text=ocr.text,
            ocr_available=True,
            ocr_confidence=ocr.confidence,
            reason=reason,
        )
