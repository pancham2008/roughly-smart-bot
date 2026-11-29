"""Generate 16:9 MS-Paint Comic Drawings via Cloudflare FLUX.1-schnell (with Safe Sanitizer & 3-Tier Retry)."""

from __future__ import annotations

import base64
import json
import os
import re
import time
import requests
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from src.utils import get_logger

logger = get_logger("paint_art")

PAINT_STYLE = (
    "funny minimalist 2D MS Paint hand-drawn comic illustration on a clean solid off-white background, "
    "bold black marker outlines, simple expressive stick-figure cartoon characters, flat bright comic colors, "
    "clean widescreen 16:9 composition, strictly no text, no speech bubbles, no letters, no watermark"
)

_UNSAFE_MAP = [
    (r"\b(blood|bloody|gore|corpse|dead body|murder|kill|killed|suicide|gun|knife|weapon|naked|nude)\b", "dramatic cartoon shock"),
    (r"\b(poison|bleeding|wound|bruised|torture|abuse|exploding body)\b", "dizzy cartoon stars"),
]

SAFE_FALLBACK_PROMPT = (
    "funny minimalist 2D MS Paint cartoon stick-figure character looking shocked with hands on head "
    f"and question marks around, {PAINT_STYLE}"
)


def _clean_prompt(raw: str) -> str:
    txt = re.sub(r"[\r\n\t\"`]+", " ", str(raw or "")).strip()
    for pat, rep in _UNSAFE_MAP:
        txt = re.sub(pat, rep, txt, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", txt)[:650]


def _call_flux1(acc_id: str, token: str, prompt: str) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    r = requests.post(
        url,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json={"prompt": prompt[:1000], "steps": 4, "width": 1024, "height": 576},
        timeout=65,
    )
    if r.status_code != 200:
        raise RuntimeError(f"CF HTTP {r.status_code}: {r.text[:160]}")
    if "image/" in r.headers.get("Content-Type", ""):
        return r.content
    b64 = (r.json().get("result") or {}).get("image")
    if not b64:
        raise RuntimeError("No image returned from Cloudflare")
    return base64.b64decode(b64)


def generate_paint_image(prompt: str, dest: Path, label: str = "panel") -> Path:
    acc_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not acc_id or not token:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN missing.")

    dest.parent.mkdir(parents=True, exist_ok=True)
    primary = f"{_clean_prompt(prompt)}, {PAINT_STYLE}"

    for attempt, p in enumerate((primary, SAFE_FALLBACK_PROMPT), 1):
        try:
            raw = _call_flux1(acc_id, token, p)
            dest.write_bytes(raw)
            logger.info("[%s] Ready via FLUX.1 (attempt %d, %.1f KB)", label, attempt, len(raw) / 1024.0)
            return dest
        except Exception as e:
            logger.warning("[%s] Attempt %d failed: %s", label, attempt, e)
            if "HTTP 429" in str(e):
                raise
            time.sleep(1.2)

    # Last-resort clean comic placeholder card so a single panel never kills a 10-min video
    img = Image.new("RGB", (1280, 720), "#FAF9F6")
    draw = ImageDraw.Draw(img)
    draw.ellipse((540, 240, 740, 440), outline="#111111", width=10)
    draw.ellipse((595, 300, 620, 325), fill="#111111")
    draw.ellipse((660, 300, 685, 325), fill="#111111")
    draw.arc((590, 350, 690, 410), 180, 360, fill="#111111", width=8)
    img.save(dest, "JPEG", quality=92)
    logger.warning("[%s] Used clean comic fallback illustration.", label)
    return dest


def create_title_card(number: int, heading: str, dest: Path) -> Path:
    img = Image.new("RGB", (1920, 1080), "#FAF9F6")
    draw = ImageDraw.Draw(img)
    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 190)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 76)
    except Exception:
        font_big = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    # Subtle comic frame border
    draw.rectangle((60, 60, 1860, 1020), outline="#181818", width=10)
    num_txt = f"NUMBER {number}"
    nb = draw.textbbox((0, 0), num_txt, font=font_big)
    nw, nh = nb[2] - nb[0], nb[3] - nb[1]
    draw.text(((1920 - nw) // 2, 300), num_txt, fill="#E11D48", font=font_big)

    sub_txt = heading.upper()[:42]
    sb = draw.textbbox((0, 0), sub_txt, font=font_sub)
    sw = sb[2] - sb[0]
    draw.text(((1920 - sw) // 2, 560), sub_txt, fill="#111111", font=font_sub)

    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=92)
    return dest


def create_thumbnail(bg_image_path: Path, text: str, dest: Path) -> Path:
    img = Image.open(bg_image_path).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 104)
    except Exception:
        font = ImageFont.load_default()

    label = text.upper().strip()[:24]
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (1280 - tw) // 2
    y = 540
    # High-contrast banner bar + bold yellow text
    draw.rectangle((x - 36, y - 18, x + tw + 36, y + th + 24), fill="#111111")
    draw.text((x, y), label, fill="#FACC15", font=font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=95)
    return dest
