"""2-Stage Storytelling-Psychology Script Generator (Dynamic Delivery Emotions + Dynamic Character Framing, Zero Choppy Slop)."""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Any

from src.llm_router import call_llm_json
from src.utils import atomic_write_json, get_logger, safe_read_json

logger = get_logger("paint_script")

PILLARS = {
    "real_deadly_mistakes": "TRUE, verifiable historical stories of real people, explorers, emperors, or inventors who caused massive disasters with ONE absurdly simple mistake.",
    "real_deadliest_foods_animals": "TRUE scientific breakdowns (in 2nd-person 'You' POV, like Maybe Smart) of what actually happens to your body when you eat the world's deadliest foods or encounter bizarre venomous creatures.",
    "real_bizarre_survival": "TRUE documented survival stories (with real names, years, and places) where ordinary people survived impossible situations.",
    "real_weird_history_karma": "TRUE historical scams, arrogant rulers, or wild engineering failures that backfired in the funniest, most ironic ways.",
    "real_weird_science_experiments": "TRUE bizarre scientific experiments and extreme environments (deep sea, space, volcanoes) explained with witty everyday comparisons.",
}

FRAMING_CYCLE = ["left_third", "wide_chaos", "right_third", "closeup_reaction", "over_shoulder"]
DELIVERY_CYCLE = ["setup", "tension", "twist", "punchline", "setup"]


def load_used_topics(path: Path) -> list[str]:
    return list(safe_read_json(path, {"topics": []}).get("topics", []))


def save_used_topic(path: Path, topic: str) -> None:
    topics = load_used_topics(path)
    if topic and topic not in topics:
        topics.append(topic)
    atomic_write_json(path, {"topics": topics})


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None) -> str:
    if history and random.random() < 0.80:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in PILLARS and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(p, []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("80/20 Analytics selected winning pillar: %s", best)
            return best
    return random.choice(list(PILLARS.keys()))


def _generate_outline(pillar: str, used_topics: list[str]) -> dict[str, Any]:
    avoid = "\n".join(f"- {t}" for t in used_topics[-40:]) if used_topics else "None yet."
    prompt = f"""Plan ONE viral YouTube Long-Form MS-Paint Countdown video (Sam O'Nella / Maybe Smart style).

PILLAR: {pillar} — {PILLARS[pillar]}
AVOID REPEATING:
{avoid}

RULES:
1. Pick 5 REAL, 100% verifiable historical events, real people/years/places, real creatures, or real foods (NEVER invent fake cartoon stories!).
2. Count DOWN from 5 to 1 — save the craziest, most unforgettable real story for Number 1!
3. 100% YouTube Advertiser-Friendly (no profanity, no self-harm, no gore, no sexual content).

Return ONLY strictly valid JSON with ALL 5 items in "outline":
{{
  "topic": "short-unique-slug",
  "title": "Curiosity-gap title with searchable keyword in first 40 chars (max 65 chars)",
  "thumbnail_text": "2-4 BOLD WORDS",
  "thumbnail_prompt": "Hilarious 2D MS-Paint comic scene with our glasses stick-figure mascot on the left third reacting in pure shock while the #1 subject fills the right side, clean off-white background, NO text",
  "description": "1 bonus weird fact + 2-sentence summary + 5 hashtags",
  "pinned_comment": "1 witty question asking viewers which number shocked them most",
  "tags": ["explained", "paint animation", "history", "facts", "storytime"],
  "outline": [
    {{"number": 5, "heading": "Real Case 5 (3-6 words)", "fact_summary": "1-sentence real historical/scientific summary with real name/year/place"}},
    {{"number": 4, "heading": "Real Case 4 (3-6 words)", "fact_summary": "..."}},
    {{"number": 3, "heading": "Real Case 3 (3-6 words)", "fact_summary": "..."}},
    {{"number": 2, "heading": "Real Case 2 (3-6 words)", "fact_summary": "..."}},
    {{"number": 1, "heading": "Real Case 1 — Craziest One (3-6 words)", "fact_summary": "..."}}
  ]
}}"""

    for attempt in range(2):
        data = call_llm_json(
            system_prompt="You are a viral YouTube comedy-explainer planner. Return ONLY valid JSON with all 5 real countdown items.",
            user_prompt=prompt + get_ceo_radar_hint(),
            temperature=0.80,
            max_tokens=1600,
        )
        outline = data.get("outline") or []
        if len(outline) >= 5:
            data["outline"] = outline[:5]
            return data
        logger.warning("Outline attempt %d returned %d items — retrying...", attempt + 1, len(outline))
        time.sleep(3.0)
    raise ValueError("LLM failed to return 5 outline items.")


def _generate_entry_beats(
    video_title: str,
    entry_num: int,
    heading: str,
    fact_summary: str,
    next_tease: str,
    is_first: bool,
    is_last: bool,
) -> list[dict[str, str]]:
    extra_rule = ""
    if is_first:
        extra_rule = f"ZERO INTRO: Drop straight into the story at word 1. At the end of Beat 5, briefly tease that Number 1 ({next_tease}) is even wilder!"
    elif is_last:
        extra_rule = (
            "FINALE: Make Beat 5 echo the video's opening theme and end with a witty, natural 1-sentence subscribe CTA "
            "(e.g., 'If you enjoyed learning about history's wildest mistakes, hit subscribe — it's free and way safer than Number 1.')."
        )
    else:
        extra_rule = f"At the end of Beat 5, add a punchy 1-line transition teasing the next number ({next_tease})."

    prompt = f"""Write the 5 spoken narration beats + 5 dynamic MS-Paint visual prompts for **Number {entry_num}: {heading}** in the YouTube video "{video_title}".

REAL FACT TO EXPLAIN: {fact_summary}
{extra_rule}

VOICEOVER STORYTELLING PSYCHOLOGY RULES (CRITICAL!):
- Speak in COMPLETE, NATURAL, FLOWING sentences (14 to 24 words each) as if telling ONE friend a crazy story — NEVER choppy 3-5 word fragments, NEVER ellipses "..." between every word!
- Use natural contractions ("you'd", "doesn't", "here's", "wasn't") and smooth punctuation (commas and periods ONLY at natural sentence boundaries).
- Assign each beat its exact emotional `delivery`:
  * Beat 1 -> "setup" (direct, warm conversational setup + plant 1 tiny Chekhov's Gun detail)
  * Beat 2 -> "tension" (faster ticking-clock urgency and rising stakes)
  * Beat 3 -> "twist" (deep, slower dramatic "But..." Kallaway rehook reveal)
  * Beat 4 -> "punchline" (crisp, dry sarcastic comedy punchline)
  * Beat 5 -> "setup" (satisfying payoff of Beat 1's detail + smooth transition)
- DYNAMIC CHARACTER FRAMING (NEVER stuck in the center!):
  * Vary `framing` across the 5 beats: "left_third", "wide_chaos", "right_third", "closeup_reaction", "over_shoulder".
  * Describe our glasses stick-figure mascot moving, leaning, running, pointing, or reacting from that exact side of the frame — NEVER standing stiffly in the middle!
  * Strictly NO text or speech bubbles in the image!
- 100% Advertiser-Friendly: Zero profanity, zero gore, zero self-harm.

HYBRID VISUAL MIX (SAVES 45% AI QUOTA & LOOKS MORE REAL!):
- Beat 1 & Beat 2 -> "visual_type": "stock_photo" with a clean 2-4 word `stock_query` for a real-world landscape photo (e.g. "empty highway road", "green tree snake", "stormy ocean waves", "ancient stone ruins") PLUS a backup `paint_prompt`.
- Beat 3, Beat 4 & Beat 5 -> "visual_type": "paint_mascot" for funny Mascot-Locked MS-Paint reactions, twists, and comedy punchlines!

Return ONLY valid JSON with ALL 5 beats (42-55 spoken words each):
{{
  "beats": [
    {{"delivery": "setup", "visual_type": "stock_photo", "stock_query": "2-4 word real photo search", "framing": "left_third", "narration": "...", "paint_prompt": "..."}},
    {{"delivery": "tension", "visual_type": "stock_photo", "stock_query": "2-4 word real photo search", "framing": "wide_chaos", "narration": "...", "paint_prompt": "..."}},
    {{"delivery": "twist", "visual_type": "paint_mascot", "stock_query": "", "framing": "closeup_reaction", "narration": "...", "paint_prompt": "..."}},
    {{"delivery": "punchline", "visual_type": "paint_mascot", "stock_query": "", "framing": "right_third", "narration": "...", "paint_prompt": "..."}},
    {{"delivery": "setup", "visual_type": "paint_mascot", "stock_query": "", "framing": "over_shoulder", "narration": "...", "paint_prompt": "..."}}
  ]
}}"""

    for attempt in range(2):
        res = call_llm_json(
            system_prompt="You are a master YouTube storytelling narrator and MS-Paint storyboarder. Return ONLY valid JSON with 5 flowing beats.",
            user_prompt=prompt,
            temperature=0.80,
            max_tokens=1900,
        )
        beats = res.get("beats") or []
        if len(beats) >= 3:
            cleaned = []
            for i, b in enumerate(beats[:5]):
                default_vt = "stock_photo" if i in (0, 1) else "paint_mascot"
                cleaned.append(
                    {
                        "delivery": str(b.get("delivery") or DELIVERY_CYCLE[i % 5]).strip().lower(),
                        "visual_type": str(b.get("visual_type") or default_vt).strip().lower(),
                        "stock_query": str(b.get("stock_query") or "").strip(),
                        "framing": str(b.get("framing") or FRAMING_CYCLE[i % 5]).strip().lower(),
                        "narration": str(b.get("narration") or "").strip(),
                        "paint_prompt": str(b.get("paint_prompt") or "").strip(),
                    }
                )
            return cleaned
        logger.warning("Entry #%d attempt %d returned %d beats — retrying...", entry_num, attempt + 1, len(beats))
        time.sleep(3.0)
    raise ValueError(f"Failed to generate beats for Entry #{entry_num}")



def get_ceo_radar_hint() -> str:
    """Reads Master Empire CEO v6.0 directives & 8-Niche Competitor Radar angle (crash-safe)."""
    try:
        import json as _json
        from pathlib import Path as _Path
        p = _Path("config/ceo_directives.json")
        if not p.exists():
            return ""
        d = _json.loads(p.read_text(encoding="utf-8"))
        parts: list[str] = []
        angle = str((d.get("radar_opportunity") or {}).get("recommended_angle") or "").strip()
        if angle:
            parts.append(f"TRENDING NICHE DEMAND (100% original long-form smart explainer, NEVER copy): {angle}")
        winners = [str(w) for w in (d.get("winner_hooks") or [])[-3:] if w]
        if winners:
            parts.append("PROVEN WINNER HOOKS TO EMULATE: " + " | ".join(winners))
        avoids = [str(a) for a in (d.get("avoid_lessons") or [])[-3:] if a]
        if avoids:
            parts.append("AVOID: " + " | ".join(avoids))
        return ("\n" + "\n".join(parts)) if parts else ""
    except Exception:
        return ""


def generate_longform_script(
    used_topics: list[str],
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_80_20(history)
    plan = _generate_outline(pillar, used_topics)
    outline = plan["outline"]

    entries: list[dict[str, Any]] = []
    for idx, item in enumerate(outline):
        num = int(item.get("number", 5 - idx))
        heading = str(item.get("heading", f"Case {num}")).strip()
        summary = str(item.get("fact_summary", heading)).strip()
        next_tease = (
            str(outline[-1].get("heading", "Number 1"))
            if idx == 0
            else (str(outline[idx + 1].get("heading", "")) if idx + 1 < len(outline) else "")
        )
        time.sleep(4.0)
        beats = _generate_entry_beats(
            video_title=str(plan.get("title", "")),
            entry_num=num,
            heading=heading,
            fact_summary=summary,
            next_tease=next_tease,
            is_first=(idx == 0),
            is_last=(idx == len(outline) - 1),
        )
        entries.append({"number": num, "heading": heading, "beats": beats})
        logger.info("Entry #%d ('%s') ready with %d beats", num, heading, len(beats))

    plan["pillar"] = pillar
    plan["entries"] = entries
    total_beats = sum(len(e["beats"]) for e in entries)
    logger.info("Full Storytelling-Psychology Script ready: '%s' [%s] (%d entries, %d beats)", plan.get("title"), pillar, len(entries), total_beats)
    return plan
