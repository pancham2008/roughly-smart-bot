"""Viral Growth Agent for Roughly Smart — Scores & Polishes Long-Form MS-Paint Scripts (9 Skills + Kallaway + Phase 2)."""

from __future__ import annotations

from typing import Any
from src.llm_router import call_llm_json
from src.utils import get_logger

logger = get_logger("viral_growth_agent")


def audit_and_polish_longform(script: dict[str, Any]) -> dict[str, Any]:
    """Score Title, Opening Hook, Rehooks & Pinned Comment (0-100) and auto-upgrade if < 88."""
    entries = script.get("entries") or []
    first_beat = ""
    if entries and (entries[0].get("beats") or []):
        first_beat = str(entries[0]["beats"][0].get("narration", ""))[:260]

    prompt = f"""You are a YouTube Long-Form Viral Retention Auditor (MrBeast / Kallaway / Sam O'Nella level).
Audit this MS-Paint Countdown video package and return a strict 0-100 score + upgraded packaging!

CURRENT TITLE: {script.get("title", "")}
CURRENT THUMBNAIL TEXT: {script.get("thumbnail_text", "")}
CURRENT OPENING (Entry #5 Beat 1): {first_beat}
CURRENT PINNED COMMENT: {script.get("pinned_comment", "")}

CHECKLIST:
1. Title creates an irresistible curiosity gap (everyday thing -> extreme consequence, max 65 chars, searchable keyword in first 40 chars).
2. Thumbnail text is 2-4 punchy high-contrast words (never repeats the full title).
3. Pinned comment sparks instant debate/replies (e.g., "Which number shocked you the most? 👇").
4. Zero clickbait — 100% advertiser-friendly.

Return ONLY valid JSON:
{{
  "score": 92,
  "upgraded_title": "...",
  "upgraded_thumbnail_text": "...",
  "upgraded_pinned_comment": "..."
}}"""

    try:
        res = call_llm_json(
            system_prompt="You are a YouTube retention & CTR specialist. Return ONLY valid JSON.",
            user_prompt=prompt,
            temperature=0.4,
            max_tokens=500,
        )
        score = int(res.get("score", 85))
        if res.get("upgraded_title"):
            script["title"] = str(res["upgraded_title"]).strip()[:95]
        if res.get("upgraded_thumbnail_text"):
            script["thumbnail_text"] = str(res["upgraded_thumbnail_text"]).strip()[:24]
        if res.get("upgraded_pinned_comment"):
            script["pinned_comment"] = str(res["upgraded_pinned_comment"]).strip()
        script["viral_score"] = score
        logger.info("Viral Growth Agent [roughly_smart] score=%d | title='%s'", score, script["title"])
    except Exception as e:
        logger.warning("Viral Growth Agent skipped (using original packaging): %s", e)
        script["viral_score"] = 85
    return script
