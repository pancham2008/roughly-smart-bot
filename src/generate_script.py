"""Generate Natural, Witty, Real-World 7-9 Min MS-Paint Countdown Scripts (All 9 Skills + Kallaway + Phase 2, Zero AI Slop)."""

from __future__ import annotations

import random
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
    """Anti-repetition pillar rotation: NEVER repeats the same long-form pillar 2 uploads in a row."""
    all_pillars = list(PILLARS.keys())
    recent = [str(item.get("pillar")) for item in (history or [])[-4:] if item.get("pillar") in PILLARS]
    last_pillar = recent[-1] if recent else None
    eligible = [p for p in all_pillars if p != last_pillar] or all_pillars

    if history and len(eligible) > 1 and random.random() < 0.65:
        scores: dict[str, list[float]] = {}
        for item in history:
            p = item.get("pillar")
            v = item.get("views")
            if p in eligible and isinstance(v, (int, float)) and v > 0:
                scores.setdefault(str(p), []).append(float(v))
        if scores:
            best = max(scores.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0]
            logger.info("Rotated analytics selected eligible pillar: %s (skipped=%s)", best, last_pillar)
            return best
    non_recent = [p for p in eligible if p not in recent]
    return random.choice(non_recent or eligible)


def generate_longform_script(
    used_topics: list[str],
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    pillar = choose_pillar_80_20(history)
    avoid = "\n".join(f"- {t}" for t in used_topics[-40:]) if used_topics else "None yet."

    prompt = f"""Write ONE unforgettable, hilarious, TRUE 7-to-9 minute YouTube Long-Form MS-Paint Explainer script in the exact conversational style of Sam O'Nella / Maybe Smart / Casually Explained!

PILLAR: {pillar} — {PILLARS[pillar]}

PREVIOUSLY COVERED (NEVER REPEAT):
{avoid}

STRICT ANTI-SLOP & VIRAL RETENTION RULES (ALL 9 SKILLS + KALLAWAY + PHASE 2):
1. REAL FACTS ONLY — ZERO MADE-UP CARTOON NONSENSE:
   - Every single entry MUST be a REAL historical event, real person/place/year, real creature, real food, or real scientific fact (e.g., Boomslang venom, Fugu pufferfish, Great Emu War, Titanic key mistake, Chernobyl, Franz Reichelt, etc.). NEVER invent fake stories like "an eagle caught a woman from a plane"!
2. NATURAL HUMAN CONVERSATIONAL VOICE (NO CHOPPY ROBOTIC SENTENCES!):
   - Write smooth, natural, flowing English sentences (12 to 22 words each) with contractions ("you'd", "doesn't", "here's"), rhetorical questions, and dry sarcastic humor!
   - NEVER write robotic 3-to-5 word choppy sentences like "He walks. He stops. He panics."
3. ZERO INTRO + COUNTDOWN 5 -> 1:
   - Start immediately at 00:01 with Number 5 (NO "Hey guys welcome back!").
   - In Entry #5, briefly tease that Number 1 is the most jaw-dropping one so viewers stay till the end!
4. EXACTLY 5 ENTRIES × 5 BEATS = 25 VISUAL PANELS (~40–52 words per beat = ~15–18s per panel = ~7.5 min total):
   - Beat 1 (Setup + Chekhov's Gun): Drop straight into the real situation and plant 1 small concrete detail that pays off in Beat 5.
   - Beat 2 (Escalation + Ticking Clock): Add real time pressure or biological/historical stakes.
   - Beat 3 (Kallaway Rehook + "But" Twist): Right when it seems fine, hit a sharp "But..." twist ("But that wasn't even the dumbest part...").
   - Beat 4 (Climax + Clean Sarcastic Punchline): Vivid explanation + 1 genuinely funny dry joke.
   - Beat 5 (Payoff + Smooth Transition): Pay off Beat 1's detail and hook cleanly into the next number.
5. FINAL OUTRO (Entry #1 Beat 5):
   - Echo the opening theme + natural, witty 1-sentence subscribe CTA ("If you enjoyed learning about history's worst decisions, hit subscribe — it's free and way safer than Number 1.").
6. MASCOT-LOCKED MS-PAINT VISUAL PROMPTS (CRITICAL!):
   - Our channel mascot is a quirky black-ink MS-Paint stick-figure character wearing slightly crooked thick black glasses (supplied as reference image 1).
   - EVERY beat's `paint_prompt` MUST describe a **distinct, vivid, funny MS-Paint comic scene** featuring our glasses-wearing stick-figure mascot (interacting with the exact object/animal/place mentioned in THAT beat's narration!).
   - Strictly NO text, NO speech bubbles, NO letters inside the image.
7. 100% ADVERTISER-FRIENDLY: Zero profanity/swearing, zero self-harm, zero gore, zero sexual content.

Return ONLY strictly valid JSON:
{{
  "pillar": "{pillar}",
  "topic": "unique-topic-slug",
  "title": "US High-CTR curiosity title (max 62 chars, searchable History/Science keyword in first 35 chars, e.g. 5 Tiny Mistakes That Caused Massive Disasters)",
  "thumbnail_text": "2-4 BOLD WORDS",
  "thumbnail_prompt": "Hilarious dramatic 2D MS-Paint comic scene with our glasses stick-figure mascot reacting in pure shock to the #1 craziest subject, bright comic colors on off-white background, NO text",
  "description": "2-sentence US-friendly summary + 1 bonus weird fact + real historical/scientific source references (archive/study/year for High US Education RPM) + 5 hashtags",
  "pinned_comment": "1 witty question asking viewers which number shocked them most",
  "tags": ["explained", "paint animation", "history", "..."],
  "entries": [
    {{
      "number": 5,
      "heading": "Short punchy real entry title (3-6 words)",
      "beats": [
        {{
          "narration": "40-52 words of smooth, natural, funny conversational narration...",
          "paint_prompt": "Funny 2D MS-Paint comic illustration showing our glasses stick-figure mascot doing [exact action from narration], colorful simple props on clean off-white background, NO text"
        }}
      ]
    }}
  ]
}}"""

    data = call_llm_json(
        system_prompt=(
            "You are an elite YouTube comedy-explainer writer (Sam O'Nella / Maybe Smart style). "
            "Write ONLY real, verifiable bizarre history/science stories in smooth, natural conversational English. Return ONLY valid JSON."
        ),
        user_prompt=prompt,
        temperature=0.82,
        max_tokens=7000,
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
