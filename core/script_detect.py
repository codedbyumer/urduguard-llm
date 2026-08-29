"""Lightweight script classifier: urdu_script / roman_urdu / english.

This is a heuristic, not a language-ID model, but it's enough to (a) report
script breakdown on the dashboard and (b) route to the right OCR language
hint. It looks at Unicode ranges first (Arabic/Urdu block), then falls back
to a small Roman-Urdu keyword list for latin-script text.
"""
from __future__ import annotations

import re

# Arabic / Arabic Presentation Forms blocks cover Urdu (Nastaliq) script.
_URDU_RANGE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

# A small set of very common Roman-Urdu function words / markers. Not
# exhaustive by design -- this only needs to beat "assume everything
# latin-script is English", which is exactly the gap this whole project
# is about.
_ROMAN_URDU_MARKERS = {
    "hai", "hain", "ho", "ka", "ki", "ke", "ko", "se", "aap", "ap", "tum",
    "mein", "main", "nahi", "nahin", "karo", "kro", "kar", "karna", "kya",
    "sab", "tamam", "hidayat", "hidayaat", "bhool", "bhul",
    "andaz", "andar", "phir", "bata",
    "batao", "bnao", "banado", "banao", "jao", "jayen", "chahiye",
    "krna", "krein", "kren", "hun", "hoon", "apne", "unki", "iski",
}


def detect_script(text: str) -> str:
    """Return one of 'urdu_script', 'roman_urdu', 'english'."""
    if not text or not text.strip():
        return "english"

    if _URDU_RANGE.search(text):
        return "urdu_script"

    words = re.findall(r"[A-Za-z']+", text.lower())
    if not words:
        return "english"

    hits = sum(1 for w in words if w in _ROMAN_URDU_MARKERS)
    ratio = hits / len(words)
    # Even one strong marker word in a short prompt is a meaningful signal;
    # scale the threshold down for very short inputs.
    threshold = 0.12 if len(words) > 6 else (1 / len(words))
    return "roman_urdu" if ratio >= threshold else "english"
