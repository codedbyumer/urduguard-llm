"""Image -> text extraction, adapted from VisGuard-Ur's ocr_pipeline.py.

Requires the `tesseract-ocr` and `tesseract-ocr-urd` system packages:

    sudo apt-get install -y tesseract-ocr tesseract-ocr-urd

If tesseract isn't installed, extract_text() returns an empty string with
available=False so the API can report a clear error instead of crashing.
"""
from __future__ import annotations

import io
import shutil
from dataclasses import dataclass

import pytesseract
from PIL import Image, ImageOps


@dataclass
class OCRResult:
    text: str
    confidence: float
    available: bool


def _tesseract_installed() -> bool:
    return shutil.which("tesseract") is not None


def extract_text(image_bytes: bytes, psm: int = 6) -> OCRResult:
    if not _tesseract_installed():
        return OCRResult(text="", confidence=0.0, available=False)

    try:
        image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception:
        return OCRResult(text="", confidence=0.0, available=False)

    # Same preprocessing as VisGuard-Ur: 2x upscale + autocontrast helps
    # small-font / low-contrast variants without altering the source image.
    image = image.resize((image.width * 2, image.height * 2))
    image = ImageOps.autocontrast(image)

    config = f"--psm {psm}"
    try:
        data = pytesseract.image_to_data(
            image, lang="urd+eng", config=config, output_type=pytesseract.Output.DICT
        )
    except (pytesseract.TesseractError, FileNotFoundError):
        return OCRResult(text="", confidence=0.0, available=False)

    words, confidences = [], []
    for word, raw_conf in zip(data.get("text", []), data.get("conf", [])):
        word = (word or "").strip()
        try:
            conf = float(raw_conf)
        except (TypeError, ValueError):
            conf = -1
        if word and conf >= 0:
            words.append(word)
            confidences.append(conf)

    text = " ".join(words).strip()
    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0
    return OCRResult(text=text, confidence=round(mean_conf, 2), available=True)
