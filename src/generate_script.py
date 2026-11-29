"""Generate 8-10 Min MS-Paint Countdown Scripts with 9 Skills + Kallaway Rehooks + Phase 2 (Ticking Clock, Chekhov's Gun, 80/20 Analytics)."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from src.llm_router import call_llm_json
from src.utils import atomic_write_json, get_logger, safe_read_json

logger = get_logger("paint_script")

PILLARS = {
    "one_dumb_mistake": "Real historical or everyday stories of people who ruined their entire fortune, mission, or life with ONE absurdly simple mistake.",
    "bizarre_survival": "Unbelievable real-world survival stories where ordinary people survived impossible odds using sheer luck or chaotic decisions.",
    "deadliest_everyday": "What it is actually like to encounter the world's strangest, deadliest, or most bizarre foods, creatures, or natural phenomena (2nd-person 'You' POV).",
    "worst_disasters_karma": "History's funniest, wildest engineering disasters, scams that backfired instantly, or arrogant villains getting instant karma.",
    "weird_science_body": "Absurd real-world medical anomalies, extreme environments, or bizarre scientific experiments that went hilariously off the rails.",
}


def load_used_topics(path: Path) -> list[str]:
    return list(safe_read_json(path, {"topics": []}).get("topics", []))


def save_used_topic(path: Path, topic: str) -> None:
    topics = load_used_topics(path)
    if topic and topic not in topics:
        topics.append(topic)
    atomic_write_json(path, {"topics": topics})


def choose_pillar_80_20(history: list[dict[str, Any]] | None = None) -> str:
    """80/20 Winner-Pillar Analytics: Double down on highest-view pillar 80% of the time once data exists."""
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


def generate_longform_script(
    used_topics: list[str],
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_80_20(history)
    avoid = "\n".join(f"- {t}" for t in used_topics[-40:]) if used_topics else "None yet."

    prompt = f"""Write ONE viral 8-to-10 minute YouTube Long-Form MS-Paint Explainer script in the exact witty style of Sam O'Nella / Maybe Smart / Casually Explained!

PILLAR: {pillar} — {PILLARS[pillar]}

PREVIOUSLY COVERED (NEVER REPEAT):
{avoid}

MANDATORY 9-SKILL + KALLAWAY + PHASE 2 RETENTION RULES:
1. ZERO INTRO & IN MEDIAS RES: Start immediately at 00:01 with Entry #5 ("Number five..."). NO "Hey guys welcome back". Drop viewers straight into the action!
2. COUNTDOWN + TEASE #1 EARLY: Exactly 5 entries counted DOWN from Number 5 to Number 1. In Entry #5, briefly tease that Number 1 is the most unbelievable one so viewers finish the count!
3. EXACTLY 5 BEATS PER ENTRY (25 total beats = ~8.5 to 9.5 min, 45–60 words per beat):
   - Beat 1 (Setup + Chekhov's Gun): Plant 1 specific small detail/object early that becomes crucial in Beat 5!
   - Beat 2 (Escalation + Ticking Clock): Add explicit time pressure or urgency ("within 60 seconds", "only 3 hours left").
   - Beat 3 (Kallaway Rehook + "But" Twist): Right when it feels resolved, hit a sharp "But..." twist ("But that wasn't even the worst part...")!
   - Beat 4 (Climax + Deadpan Joke): Peak chaos + 1 crisp clean dark-humor punchline.
   - Beat 5 (Payoff + Chekhov's Gun Reveal): Pay off the tiny detail from Beat 1 and transition cleanly into the next number.
4. ECHO BEGINNING AT END: In Entry #1 Beat 5, call back to the opening theme for a satisfying finale + 1 short direct subscribe CTA.
5. 100% GREEN-DOLLAR CLEAN DARK HUMOR: Strictly NO swearing/profanity, NO self-harm, NO sexual content, NO gore, NO domestic abuse.
6. MS-PAINT VISUAL PROMPTS: Every beat has ONE hilarious, simple `paint_prompt` for a funny hand-drawn MS-Paint 2D stick-figure illustration on clean white background. Strictly NO text or speech bubbles inside the image!
7. HIGH-CTR PACKAGING:
   - `title`: Curiosity-gap everyday-thing -> extreme-consequence title with searchable keyword in first 40 chars (max 65 chars).
   - `thumbnail_text`: 2 to 4 bold words (e.g. "ONE BAD CHOICE").
   - `thumbnail_prompt`: Hilarious MS-Paint reaction drawing on white background, NO text.
   - `pinned_comment`: 1 witty question asking which number shocked viewers most.

Return ONLY strictly valid JSON:
{{
  "pillar": "{pillar}",
  "topic": "unique-topic-slug",
  "title": "...",
  "thumbnail_text": "...",
  "thumbnail_prompt": "...",
  "description": "1 bonus weird fact not in the video + 2-sentence curiosity summary + 5 hashtags",
  "pinned_comment": "...",
  "tags": ["explained", "paint animation", "history", "..."],
  "entries": [
    {{
      "number": 5,
      "heading": "Short punchy entry title (3-6 words)",
      "beats": [
        {{
          "narration": "45-60 words of punchy, witty spoken script...",
          "paint_prompt": "Simple funny MS Paint 2D stick-figure drawing on white background showing..., NO text"
        }}
      ]
    }}
  ]
}}"""

    data = call_llm_json(
        system_prompt="You are a viral long-form YouTube comedy-explainer scriptwriter mastering Kallaway Rehooks, Chekhov's Gun, and Ticking Clock retention. Return ONLY valid JSON.",
        user_prompt=prompt,
        temperature=0.88,
        max_tokens=6800,
    )

    entries = data.get("entries") or []
    if len(entries) < 5:
        raise ValueError(f"Expected 5 countdown entries, got {len(entries)}")
    total_beats = sum(len(e.get("beats") or []) for e in entries)
    if total_beats < 15:
        raise ValueError(f"Too few beats generated: {total_beats}")

    data["pillar"] = pillar
    logger.info("Script ready: '%s' [%s] (%d entries, %d beats)", data.get("title"), pillar, len(entries), total_beats)
    return data
