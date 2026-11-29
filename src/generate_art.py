"""Generate Mascot-Locked 16:9 MS-Paint Illustrations via Cloudflare FLUX.2 [klein] 4B (input_image_0 Mascot Lock) + Proper FLUX.1 Fallback."""

from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from src.utils import get_logger

logger = get_logger("paint_art")

PAINT_STYLE = (
    "funny hand-drawn 2D MS Paint webcomic illustration on a clean warm off-white sketchbook background (#FAF9F6), "
    "crisp bold black marker outlines, flat vibrant comic colors, expressive cartoon body language, "
    "widescreen 16:9 framing, strictly no text, no speech bubbles, no letters, no watermark"
)


FRAMING_DIRECTIVES = {
    "left_third": "Place the glasses stick-figure mascot on the LEFT third of the 16:9 frame leaning in or pointing toward the action/props on the right side.",
    "right_third": "Place the glasses stick-figure mascot on the RIGHT third of the 16:9 frame reacting dynamically to the scene/object on the left side.",
    "wide_chaos": "Wide dynamic action shot showing the glasses stick-figure mascot actively moving, running, or dodging across a detailed comedic environment.",
    "closeup_reaction": "Dramatic off-center close-up reaction shot of the glasses stick-figure mascot's hilarious shocked or skeptical face with exaggerated eyebrows.",
    "over_shoulder": "Dynamic over-the-shoulder perspective from behind the glasses stick-figure mascot looking out at the massive dramatic event unfolding ahead.",
}

MASCOT_DESC = (
    "a quirky minimalist black-ink MS Paint stick-figure character with a round white head, "
    "slightly crooked thick black rectangular glasses, expressive eyebrows, and a witty deadpan smirk"
)

_UNSAFE_MAP = [
    (r"\b(blood|bloody|gore|corpse|dead body|murder|kill|killed|suicide|gun|knife|weapon|naked|nude)\b", "dramatic cartoon shock"),
    (r"\b(poison|bleeding|wound|bruised|torture|abuse|exploding body)\b", "dizzy cartoon stars"),
]


def _clean_prompt(raw: str) -> str:
    txt = re.sub(r"[\r\n\t\"`]+", " ", str(raw or "")).strip()
    for pat, rep in _UNSAFE_MAP:
        txt = re.sub(pat, rep, txt, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", txt)[:680]


def _build_multipart(fields: dict[str, str], files: list[tuple[str, str, bytes, str]]) -> tuple[bytes, str]:
    boundary = f"----RoughlySmart{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for k, v in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(v).encode("utf-8") + b"\r\n")
    for field_name, filename, data, ctype in files:
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(f'Content-Disposition: form-data; name="{field_name}"; filename="{filename}"\r\n'.encode("utf-8"))
        chunks.append(f"Content-Type: {ctype}\r\n\r\n".encode("utf-8"))
        chunks.append(data + b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _decode_cf_bytes(raw: bytes, content_type: str) -> bytes:
    if "image/" in content_type:
        return raw
    b64 = (json.loads(raw.decode("utf-8")).get("result") or {}).get("image")
    if not b64:
        raise RuntimeError("Cloudflare returned no image payload")
    return base64.b64decode(b64)


def _call_flux2_klein(
    acc_id: str,
    tok: str,
    prompt: str,
    width: int = 1024,
    height: int = 576,
    seed: int | None = None,
    mascot_bytes: bytes | None = None,
) -> bytes:
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    fields = {"prompt": prompt[:950], "width": str(width), "height": str(height)}
    if seed is not None:
        fields["seed"] = str(seed)
    files = [("input_image_0", "mascot.jpg", mascot_bytes, "image/jpeg")] if mascot_bytes else []
    body, ctype = _build_multipart(fields, files)
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {tok}", "Content-Type": ctype, "User-Agent": "roughly-smart/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=75) as resp:
        return _decode_cf_bytes(resp.read(), resp.headers.get("Content-Type", ""))


def _call_flux1_schnell(acc_id: str, tok: str, prompt: str) -> bytes:
    """Proper FLUX.1-schnell call — ONLY prompt & steps (never invalid width/height!)."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    req = urllib.request.Request(
        url,
        data=json.dumps({"prompt": prompt[:950], "steps": 5}).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "User-Agent": "roughly-smart/3.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=65) as resp:
        return _decode_cf_bytes(resp.read(), resp.headers.get("Content-Type", ""))


def generate_mascot_reference(dest: Path) -> bytes:
    """Generate the locked Roughly Smart glasses stick-figure mascot (input_image_0) used across the entire video."""
    acc_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not acc_id or not tok:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN missing.")

    prompt = f"Clean centered character sheet of {MASCOT_DESC}, holding a tiny yellow doodle lightbulb, {PAINT_STYLE}"
    seed = random.randint(1000, 99999)
    try:
        raw = _call_flux2_klein(acc_id, tok, prompt, width=768, height=768, seed=seed)
    except Exception as e:
        logger.warning("FLUX.2 mascot ref failed (%s) — generating via FLUX.1-schnell", e)
        raw = _call_flux1_schnell(acc_id, tok, prompt)

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    logger.info("Locked Roughly Smart Mascot Reference ready (%.1f KB)", len(raw) / 1024.0)
    return raw


def generate_paint_panel(
    prompt: str,
    dest: Path,
    mascot_bytes: bytes,
    seed: int,
    label: str = "panel",
    framing: str = "left_third",
) -> Path:
    """Generate a unique, mascot-locked 16:9 MS-Paint comic panel (NEVER falls back to a blank sad face!)."""
    acc_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    tok = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    if not acc_id or not tok:
        raise RuntimeError("CLOUDFLARE_ACCOUNT_ID or CLOUDFLARE_API_TOKEN missing.")

    dest.parent.mkdir(parents=True, exist_ok=True)
    cleaned = _clean_prompt(prompt)
    frame_rule = FRAMING_DIRECTIVES.get(framing, FRAMING_DIRECTIVES["left_third"])
    primary = (
        f"{cleaned}. {frame_rule} Keep the EXACT same glasses-wearing stick-figure mascot character from reference image 1. "
        f"{PAINT_STYLE}"
    )
    safe_p = (
        f"Funny 2D MS Paint scene of {MASCOT_DESC} looking surprised and pointing at a crazy comedic diagram, "
        f"Keep the EXACT same mascot from reference image 1. {PAINT_STYLE}"
    )

    # Tier 1: FLUX.2-klein with Mascot Face-Lock (1024x576 16:9)
    try:
        raw = _call_flux2_klein(acc_id, tok, primary, width=1024, height=576, seed=seed, mascot_bytes=mascot_bytes)
        dest.write_bytes(raw)
        logger.info("[%s] Ready via FLUX.2 Mascot-Lock (%.1f KB)", label, len(raw) / 1024.0)
        return dest
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise RuntimeError("Cloudflare 429 quota exhausted!") from err
        logger.warning("[%s] Tier-1 FLUX.2 HTTP %s — retrying Tier-2 safe mascot prompt...", label, err.code)
        time.sleep(1.0)
    except Exception as exc:
        logger.warning("[%s] Tier-1 FLUX.2 error (%s) — retrying Tier-2...", label, exc)
        time.sleep(1.0)

    # Tier 2: FLUX.2-klein safe prompt (still mascot-locked!)
    try:
        raw = _call_flux2_klein(acc_id, tok, safe_p, width=1024, height=576, seed=seed + 50, mascot_bytes=mascot_bytes)
        dest.write_bytes(raw)
        logger.info("[%s] Ready via FLUX.2 Tier-2 Safe (%.1f KB)", label, len(raw) / 1024.0)
        return dest
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise RuntimeError("Cloudflare 429 quota exhausted!") from err
        logger.warning("[%s] Tier-2 FLUX.2 HTTP %s — falling back to FLUX.1-schnell...", label, err.code)
        time.sleep(1.0)
    except Exception as exc:
        logger.warning("[%s] Tier-2 error (%s) — falling back to FLUX.1-schnell...", label, exc)
        time.sleep(1.0)

    # Tier 3: FLUX.1-schnell (proper schema without invalid width/height)
    raw = _call_flux1_schnell(acc_id, tok, f"{cleaned}, featuring {MASCOT_DESC}, {PAINT_STYLE}")
    dest.write_bytes(raw)
    logger.info("[%s] Ready via FLUX.1-schnell fallback (%.1f KB)", label, len(raw) / 1024.0)
    return dest


def create_title_card(number: int, heading: str, dest: Path) -> Path:
    img = Image.new("RGB", (1920, 1080), "#FAF9F6")
    draw = ImageDraw.Draw(img)
    try:
        font_big = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 210)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 80)
    except Exception:
        font_big = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    # Hand-drawn style double border + yellow accent bar
    draw.rectangle((55, 55, 1865, 1025), outline="#111111", width=12)
    draw.rectangle((75, 75, 1845, 1005), outline="#FACC15", width=6)

    num_txt = f"NUMBER {number}"
    nb = draw.textbbox((0, 0), num_txt, font=font_big)
    nw = nb[2] - nb[0]
    draw.text(((1920 - nw) // 2 + 6, 276), num_txt, fill="#111111", font=font_big)
    draw.text(((1920 - nw) // 2, 270), num_txt, fill="#E11D48", font=font_big)

    sub_txt = heading.upper()[:40]
    sb = draw.textbbox((0, 0), sub_txt, font=font_sub)
    sw = sb[2] - sb[0]
    draw.text(((1920 - sw) // 2, 560), sub_txt, fill="#111111", font=font_sub)

    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=94)
    return dest


def create_thumbnail(bg_image_path: Path, text: str, dest: Path) -> Path:
    """High-CTR Maybe-Smart-style YouTube Thumbnail with bold outlined yellow text & comic frame."""
    img = Image.open(bg_image_path).convert("RGB").resize((1280, 720), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 112)
    except Exception:
        font = ImageFont.load_default()

    # Bold comic border
    draw.rectangle((8, 8, 1272, 712), outline="#111111", width=14)

    label = text.upper().strip()[:22]
    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    x = (1280 - tw) // 2
    y = 545

    # Strong dark ribbon behind text + thick black stroke + bright yellow fill
    draw.rectangle((0, y - 22, 1280, y + th + 30), fill="#111111")
    for dx in (-4, 0, 4):
        for dy in (-4, 0, 4):
            draw.text((x + dx, y + dy), label, fill="#000000", font=font)
    draw.text((x, y), label, fill="#FACC15", font=font)

    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=95)
    return dest
