"""2-Stage Real-World 7-9 Min MS-Paint Countdown Script Generator (Outline -> Per-Entry Deep Beats = Zero Truncation, Zero Slop)."""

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
  "thumbnail_prompt": "Hilarious 2D MS-Paint comic scene with our glasses stick-figure mascot reacting in pure shock to the #1 subject, clean off-white background, NO text",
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
            user_prompt=prompt,
            temperature=0.80,
            max_tokens=1600,
        )
        outline = data.get("outline") or []
        if len(outline) >= 5:
            data["outline"] = outline[:5]
            return data
        logger.warning("Outline attempt %d returned %d items — retrying...", attempt + 1, len(outline))
        time.sleep(2.5)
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

    prompt = f"""Write the 5 spoken narration beats + 5 funny MS-Paint visual prompts for **Number {entry_num}: {heading}** in the YouTube video "{video_title}".

REAL FACT TO EXPLAIN: {fact_summary}
{extra_rule}

MANDATORY WRITING STYLE (NO CHOPPY AI SLOP!):
- Write smooth, natural, flowing conversational English sentences (12 to 22 words each) with contractions ("you'd", "doesn't", "here's") and witty dry sarcastic humor (Sam O'Nella / Maybe Smart style).
- NEVER write choppy 3-5 word robotic sentences!
- Each of the 5 beats MUST be 42 to 55 spoken words:
  * Beat 1 (Setup + Chekhov's Gun): Vivid setup planting 1 small real detail that pays off in Beat 5.
  * Beat 2 (Escalation + Ticking Clock): Add time pressure, biological/historical stakes, or rising chaos.
  * Beat 3 (Kallaway Rehook + "But" Twist): Hit a sharp "But..." twist ("But that wasn't even the wildest part...").
  * Beat 4 (Climax + Deadpan Joke): Peak moment + 1 genuinely funny, clean dark-humor joke.
  * Beat 5 (Payoff + Transition): Pay off Beat 1's detail cleanly.
- VISUAL PROMPTS: Every beat has ONE hilarious, unique `paint_prompt` featuring our quirky black-ink MS-Paint stick-figure mascot wearing thick black glasses interacting with the EXACT object/animal/scene in that beat. Strictly NO text or speech bubbles in the image!
- 100% Advertiser-Friendly: Zero profanity, zero gore, zero self-harm.

Return ONLY valid JSON with ALL 5 beats:
{{
  "beats": [
    {{"narration": "...", "paint_prompt": "..."}},
    {{"narration": "...", "paint_prompt": "..."}},
    {{"narration": "...", "paint_prompt": "..."}},
    {{"narration": "...", "paint_prompt": "..."}},
    {{"narration": "...", "paint_prompt": "..."}}
  ]
}}"""

    for attempt in range(2):
        res = call_llm_json(
            system_prompt="You are a witty YouTube comedy-explainer scriptwriter. Return ONLY valid JSON with exactly 5 flowing beats.",
            user_prompt=prompt,
            temperature=0.82,
            max_tokens=1800,
        )
        beats = res.get("beats") or []
        if len(beats) >= 3:
            return beats[:5]
        logger.warning("Entry #%d attempt %d returned %d beats — retrying...", entry_num, attempt + 1, len(beats))
        time.sleep(2.5)
    raise ValueError(f"Failed to generate beats for Entry #{entry_num}")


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
        time.sleep(2.5)  # Respect Groq free TPM smoothly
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
    logger.info("Full 2-Stage Script ready: '%s' [%s] (%d entries, %d beats)", plan.get("title"), pillar, len(entries), total_beats)
    return plan
