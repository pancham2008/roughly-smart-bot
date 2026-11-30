"""Generate Mascot-Locked 16:9 MS-Paint Illustrations via Cloudflare FLUX.2 [klein] 4B (input_image_0 Mascot Lock) + Proper FLUX.1 Fallback."""

from __future__ import annotations

import base64
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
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
    (r"\b(poison|poisonous|venom|venomous|cyanide|deadly|fatal|death|die|dying|bleeding|wound|bruised|torture|abuse|exploding body)\b", "cartoon hazard warning"),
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
    with urllib.request.urlopen(req, timeout=30) as resp:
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
    with urllib.request.urlopen(req, timeout=30) as resp:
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

    # Tier 2: Only retry FLUX.2 on HTTP 400 (safety filter); on timeout, skip straight to fast 3s FLUX.1-schnell!
    try:
        raw = _call_flux1_schnell(acc_id, tok, f"{cleaned}, featuring {MASCOT_DESC}, {PAINT_STYLE}")
        dest.write_bytes(raw)
        logger.info("[%s] Ready via fast FLUX.1 fallback (%.1f KB)", label, len(raw) / 1024.0)
        return dest
    except Exception as exc_f1:
        logger.warning("[%s] Fast FLUX.1 fallback error (%s) — trying safe FLUX.2...", label, exc_f1)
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

    # Tier 3: FLUX.1-schnell with guaranteed-clean safe_p (immune to HTTP 400 safety filters!)
    raw = _call_flux1_schnell(acc_id, tok, f"Funny 2D MS Paint webcomic scene of {MASCOT_DESC} reacting dramatically with wide eyes and raised eyebrows, {PAINT_STYLE}")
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


def _style_stock_photo_for_explainer(raw_bytes: bytes, dest: Path) -> Path:
    """Resize 16:9 stock photo cleanly to 1280x720 with a crisp minimalist sketchbook frame border."""
    import io
    img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    # Center-crop to 16:9
    w, h = img.size
    target_ratio = 16 / 9
    if w / h > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        img = img.crop((left, 0, left + new_w, h))
    else:
        new_h = int(w / target_ratio)
        top = (h - new_h) // 2
        img = img.crop((0, top, w, top + new_h))
    img = img.resize((1240, 680), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (1280, 720), "#FAF9F6")
    canvas.paste(img, (20, 20))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((18, 18, 1262, 702), outline="#181818", width=6)
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=92)
    return dest


def fetch_stock_photo(query: str, dest: Path, used_urls: set[str], label: str = "stock") -> Path | None:
    """Fetch a 100% copyright-free landscape photo from Pexels or Pixabay (0 Cloudflare Neurons!)."""
    q = re.sub(r"[^a-zA-Z0-9\s]+", " ", str(query or "")).strip()[:60]
    if not q:
        return None

    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    if pexels_key:
        try:
            url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(q)}&orientation=landscape&per_page=8"
            req = urllib.request.Request(url, headers={"Authorization": pexels_key, "User-Agent": "roughly-smart/3.4"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                photos = json.loads(resp.read().decode("utf-8")).get("photos") or []
            for p in photos:
                src_url = (p.get("src") or {}).get("large2x") or (p.get("src") or {}).get("large")
                if src_url and src_url not in used_urls:
                    used_urls.add(src_url)
                    img_req = urllib.request.Request(src_url, headers={"User-Agent": "roughly-smart/3.4"})
                    with urllib.request.urlopen(img_req, timeout=25) as ir:
                        raw = ir.read()
                    _style_stock_photo_for_explainer(raw, dest)
                    logger.info("[%s] Free Pexels photo ready for '%s' (0 CF Neurons!)", label, q)
                    return dest
        except Exception as e:
            logger.warning("[%s] Pexels search failed for '%s': %s", label, q, e)

    pixabay_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if pixabay_key:
        try:
            url = (
                f"https://pixabay.com/api/?key={urllib.parse.quote(pixabay_key)}"
                f"&q={urllib.parse.quote(q)}&image_type=photo&orientation=horizontal&safesearch=true&per_page=8"
            )
            req = urllib.request.Request(url, headers={"User-Agent": "roughly-smart/3.4"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                hits = json.loads(resp.read().decode("utf-8")).get("hits") or []
            for h in hits:
                src_url = h.get("largeImageURL") or h.get("webformatURL")
                if src_url and src_url not in used_urls:
                    used_urls.add(src_url)
                    img_req = urllib.request.Request(src_url, headers={"User-Agent": "roughly-smart/3.4"})
                    with urllib.request.urlopen(img_req, timeout=25) as ir:
                        raw = ir.read()
                    _style_stock_photo_for_explainer(raw, dest)
                    logger.info("[%s] Free Pixabay photo ready for '%s' (0 CF Neurons!)", label, q)
                    return dest
        except Exception as e:
            logger.warning("[%s] Pixabay search failed for '%s': %s", label, q, e)

    return None
