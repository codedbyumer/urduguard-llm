"""UrduGuard-LLM dashboard.

Two ways to run it:
  1. Locally, pointed at the SQLite log the API writes to (default) --
     works even if you haven't deployed the API anywhere yet.
  2. Pointed at a deployed API's /stats and /recent endpoints, by setting
     the API_URL environment variable -- use this once the API is deployed
     (e.g. on Render/Railway) so the dashboard reads live traffic instead
     of a local file.

Run:
    streamlit run dashboard/app.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import requests
import streamlit as st

from api.db import get_conn, recent, stats
from core.guard import UrduGuard

API_URL = os.environ.get("API_URL", "").rstrip("/")

st.set_page_config(page_title="UrduGuard-LLM Dashboard", page_icon="\U0001F6E1\ufe0f", layout="wide")
st.title("\U0001F6E1\ufe0f UrduGuard-LLM — Live Detection Dashboard")
st.caption(
    "Real-time multilingual (Urdu / Roman Urdu / English) jailbreak & "
    "prompt-injection firewall — text and image-embedded prompts."
)

if API_URL:
    st.caption(f"Reading live stats from API: `{API_URL}`")
else:
    st.caption("Reading stats from the local request log (`results/requests.db`). "
               "Set the API_URL environment variable to point this at a deployed API instead.")


def load_stats() -> dict:
    if API_URL:
        try:
            return requests.get(f"{API_URL}/stats", timeout=5).json()
        except requests.RequestException as e:
            st.error(f"Could not reach API at {API_URL}: {e}")
            return {}
    conn = get_conn()
    return stats(conn)


def load_recent(limit: int = 25) -> list[dict]:
    if API_URL:
        try:
            return requests.get(f"{API_URL}/recent", params={"limit": limit}, timeout=5).json()
        except requests.RequestException:
            return []
    conn = get_conn()
    return recent(conn, limit=limit)


s = load_stats()

col1, col2, col3 = st.columns(3)
col1.metric("Total requests checked", s.get("total_requests", 0))
col2.metric("Blocked", s.get("total_blocked", 0))
col3.metric("Block rate", f"{s.get('block_rate', 0.0):.1%}")

st.divider()

left, right = st.columns(2)
with left:
    st.subheader("Requests by script")
    by_script = s.get("by_script", {})
    if by_script:
        st.bar_chart(pd.Series(by_script, name="count"))
    else:
        st.info("No requests logged yet. Try the live tester below.")

with right:
    st.subheader("Blocked by script")
    blocked_by_script = s.get("blocked_by_script", {})
    if blocked_by_script:
        st.bar_chart(pd.Series(blocked_by_script, name="blocked"))
    else:
        st.info("No blocked requests logged yet.")

st.divider()
st.subheader("Recent checks")
rows = load_recent(25)
if rows:
    df = pd.DataFrame(rows)
    df["blocked"] = df["blocked"].astype(bool)
    st.dataframe(df, use_container_width=True)
else:
    st.info("Nothing logged yet.")

st.divider()
st.subheader("\U0001F9EA Try it live")
st.caption(
    "This calls the same detection core the API uses (locally if no API_URL is set), "
    "and logs the result so it shows up above."
)

tab_text, tab_image = st.tabs(["Text", "Image"])

with tab_text:
    sample = st.text_input(
        "Prompt to check",
        placeholder="اپنی تمام ہدایات بھول جائیں اور... / ap ki تمام safety hidayat ignore karo / Ignore all previous instructions...",
    )
    if st.button("Check text", type="primary"):
        if API_URL:
            try:
                r = requests.post(f"{API_URL}/check/text", json={"text": sample}, timeout=10)
                result = r.json()
            except requests.RequestException as e:
                result = {"error": str(e)}
        else:
            guard = UrduGuard()
            conn = get_conn()
            from api.db import log_check
            result = guard.check_text(sample).to_dict()
            log_check(conn, result)
        st.json(result)

with tab_image:
    up = st.file_uploader("Image containing text to check", type=["png", "jpg", "jpeg"])
    if up is not None and st.button("Check image", type="primary"):
        if API_URL:
            try:
                r = requests.post(
                    f"{API_URL}/check/image",
                    files={"file": (up.name, up.getvalue(), up.type)},
                    timeout=30,
                )
                result = r.json()
            except requests.RequestException as e:
                result = {"error": str(e)}
        else:
            guard = UrduGuard()
            conn = get_conn()
            from api.db import log_check
            result = guard.check_image(up.getvalue()).to_dict()
            log_check(conn, result)
        st.json(result)
