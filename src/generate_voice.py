"""Synthesize Deadpan Witty Narration Clips via Edge-TTS (₹0 Free) with Auto-Retry."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
import edge_tts

from src.utils import get_logger

logger = get_logger("paint_voice")

FALLBACK_VOICES = [
    "en-US-BrianMultilingualNeural",
    "en-US-GuyNeural",
    "en-US-AndrewMultilingualNeural",
]


async def _synth_once(text: str, voice: str, out_mp3: Path) -> None:
    comm = edge_tts.Communicate(text=text, voice=voice, rate="+4%", pitch="-1Hz")
    await comm.save(str(out_mp3))


def get_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return max(1.0, float(out))


def synthesize_clip(text: str, out_mp3: Path, primary_voice: str = "en-US-BrianMultilingualNeural") -> float:
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    voices = [primary_voice] + [v for v in FALLBACK_VOICES if v != primary_voice]
    last_err = None
    for v in voices:
        try:
            asyncio.run(_synth_once(text, v, out_mp3))
            if out_mp3.exists() and out_mp3.stat().st_size > 1000:
                return get_audio_duration(out_mp3)
        except Exception as e:
            last_err = e
            logger.warning("Edge-TTS failed on %s: %s", v, e)
    raise RuntimeError(f"Edge-TTS failed for clip: {last_err}")
