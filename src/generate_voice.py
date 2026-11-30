"""Storytelling-Psychology Voiceover Engine — Emotional Pitch/Rate Modulation + Natural Sentence-End Breath Pauses (No Mid-Word Gaps)."""

from __future__ import annotations

import asyncio
import re
import subprocess
from pathlib import Path
import edge_tts

from src.utils import get_logger

logger = get_logger("paint_voice")

FALLBACK_VOICES = [
    "en-US-GuyNeural",
    "en-US-BrianMultilingualNeural",
    "en-US-AndrewMultilingualNeural",
]
_SKIP_VOICES: set[str] = set()

# Storytelling Psychology Prosody Map:
# - setup: warm, direct, natural conversational flow (~145 WPM)
# - tension: brisker ticking-clock urgency
# - twist: deeper, slightly slower dramatic weight + 0.45s absorption pause at end
# - punchline: crisp comedic timing + 0.35s laugh beat at end
DELIVERY_PROSODY = {
    "setup":     {"rate": "+2%", "pitch": "+0Hz", "tail_pause": 0.20},
    "tension":   {"rate": "+8%", "pitch": "+1Hz", "tail_pause": 0.15},
    "twist":     {"rate": "-5%", "pitch": "-3Hz", "tail_pause": 0.45},
    "punchline": {"rate": "+3%", "pitch": "+2Hz", "tail_pause": 0.35},
    "card":      {"rate": "+0%", "pitch": "-2Hz", "tail_pause": 0.30},
}


def _clean_for_fluid_speech(text: str) -> str:
    """Remove choppy mid-sentence ellipses/dashes so Edge-TTS speaks complete, natural sentences without robotic word gaps."""
    t = str(text or "").strip()
    t = re.sub(r"\.{2,}", ",", t)
    t = re.sub(r"\s*[—–]+\s*", ", ", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t


def _fmt_ass_time(sec: float) -> str:
    sec = max(0.0, sec)
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int(round((sec - int(sec)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _write_ass_captions(word_timings: list[tuple[str, float, float]], ass_path: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,58,&H00FFFFFF,&H0000FFFF,&H00111111,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,80,80,58,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    chunk_size = 5
    for i in range(0, len(word_timings), chunk_size):
        chunk = word_timings[i : i + chunk_size]
        if not chunk:
            continue
        start = chunk[0][1]
        end = max(chunk[-1][2], start + 0.35)
        text = " ".join(w[0] for w in chunk).replace("\n", " ").replace("{", "").replace("}", "")
        lines.append(f"Dialogue: 0,{_fmt_ass_time(start)},{_fmt_ass_time(end)},Default,,0,0,0,,{text}")

    ass_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


async def _synth_with_timings(text: str, voice: str, rate: str, pitch: str, raw_mp3: Path) -> list[tuple[str, float, float]]:
    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    timings: list[tuple[str, float, float]] = []
    with open(raw_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                word = str(chunk.get("text", "")).strip()
                if word:
                    timings.append((word, start_s, start_s + dur_s))
    return timings


def get_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return max(1.0, float(out))


def _polish_voice_eq_and_pause(raw_mp3: Path, out_mp3: Path, tail_pause: float) -> None:
    """Apply warm studio broadcast EQ + natural sentence-end breath pause."""
    af = (
        "highpass=f=75,"
        "equalizer=f=210:t=q:w=1.2:g=2.2,"
        "equalizer=f=3100:t=q:w=1.5:g=1.4,"
        "dynaudnorm=f=150:g=11,"
        f"apad=pad_dur={tail_pause:.2f}"
    )
    res = subprocess.run(
        ["ffmpeg", "-y", "-i", str(raw_mp3), "-af", af, "-c:a", "libmp3lame", "-b:a", "160k", str(out_mp3)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if res.returncode != 0:
        raw_mp3.replace(out_mp3)


def synthesize_clip(
    text: str,
    out_mp3: Path,
    ass_path: Path | None = None,
    primary_voice: str = "en-US-AndrewMultilingualNeural",
    delivery: str = "setup",
) -> float:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    raw_mp3 = out_mp3.with_suffix(".raw.mp3")
    prosody = DELIVERY_PROSODY.get(delivery, DELIVERY_PROSODY["setup"])
    fluid_text = _clean_for_fluid_speech(text)
    voices = [v for v in ([primary_voice] + [x for x in FALLBACK_VOICES if x != primary_voice]) if v not in _SKIP_VOICES] or list(FALLBACK_VOICES)
    last_err = None

    for v in voices:
        try:
            timings = asyncio.run(_synth_with_timings(fluid_text, v, prosody["rate"], prosody["pitch"], raw_mp3))
            if raw_mp3.exists() and raw_mp3.stat().st_size > 1000:
                _polish_voice_eq_and_pause(raw_mp3, out_mp3, prosody["tail_pause"])
                if raw_mp3.exists():
                    raw_mp3.unlink()
                dur = get_audio_duration(out_mp3)
                if ass_path is not None:
                    if not timings:
                        words = fluid_text.split()
                        step = max(0.15, (dur - prosody["tail_pause"]) / max(1, len(words)))
                        timings = [(w, i * step, (i + 1) * step) for i, w in enumerate(words)]
                    _write_ass_captions(timings, ass_path)
                return dur
        except Exception as e:
            last_err = e
            logger.warning("Edge-TTS failed on %s: %s", v, e)
            if "1006" in str(e) or "NoAudioReceived" in str(e):
                _SKIP_VOICES.add(v)

    raise RuntimeError(f"Edge-TTS failed for clip: {last_err}")
