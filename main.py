"""Roughly Smart v3 — Mascot-Locked MS-Paint Long-Form Factory (Real Stories + Natural Voice + Captions + SFX + BGM)."""

from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from src.generate_art import create_thumbnail, create_title_card, fetch_stock_photo, generate_mascot_reference, generate_paint_panel
from src.generate_script import generate_longform_script, load_used_topics, save_used_topic
from src.generate_voice import synthesize_clip
from src.notify_telegram import send_telegram
from src.render_video import render_longform_video
from src.upload_youtube import get_youtube_service, upload_longform
from src.utils import atomic_write_json, get_logger, safe_read_json
from src.viral_growth_agent import audit_and_polish_longform

logger = get_logger("main")


def _refresh_history_views(history: list[dict]) -> None:
    ids = [str(h.get("video_id", "")).strip() for h in history[-20:] if h.get("video_id")]
    if not ids:
        return
    try:
        yt = get_youtube_service()
        resp = yt.videos().list(part="statistics", id=",".join(ids)).execute()
        stats = {item["id"]: int((item.get("statistics") or {}).get("viewCount", 0)) for item in resp.get("items", [])}
        for h in history:
            if h.get("video_id") in stats:
                h["views"] = stats[h["video_id"]]
    except Exception as exc:
        logger.warning("View stats sync skipped: %s", exc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Roughly Smart v3 Long-Form Factory")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    cfg = safe_read_json(root / "config.json", {})
    used_path = root / "used_topics.json"
    hist_path = root / "video_history.json"
    out_dir = root / "output"
    work_dir = out_dir / "work"
    out_dir.mkdir(parents=True, exist_ok=True)

    stage = "init"
    try:
        history = safe_read_json(hist_path, [])
        if not args.dry_run and history:
            _refresh_history_views(history)

        stage = "script"
        used = load_used_topics(used_path)
        script = generate_longform_script(used, history=history)

        stage = "viral_growth_audit"
        script = audit_and_polish_longform(script)

        stage = "mascot_lock"
        mascot_bytes = generate_mascot_reference(work_dir / "mascot_ref.jpg")
        base_seed = random.randint(1000, 90000)

        stage = "voice_and_paint_art"
        voice = str(cfg.get("voice", "en-US-AndrewMultilingualNeural"))
        segments: list[tuple[Path, Path, Path | None, float]] = []
        panel_idx = 0
        used_stock_urls: set[str] = set()
        stock_count = 0

        for entry in script["entries"]:
            num = int(entry.get("number", 1))
            heading = str(entry.get("heading", f"Entry {num}"))

            tc_img = create_title_card(num, heading, work_dir / f"card_{num}.jpg")
            tc_aud = work_dir / f"card_{num}.mp3"
            tc_dur = synthesize_clip(f"Number {num}. {heading}.", tc_aud, ass_path=None, primary_voice=voice, delivery="card")
            segments.append((tc_img, tc_aud, None, tc_dur))

            for beat in entry.get("beats") or []:
                panel_idx += 1
                narration = str(beat.get("narration", "")).strip()
                paint_p = str(beat.get("paint_prompt", "")).strip()
                if not narration:
                    continue
                aud_p = work_dir / f"beat_{panel_idx:03d}.mp3"
                ass_p = work_dir / f"beat_{panel_idx:03d}.ass"
                img_p = work_dir / f"beat_{panel_idx:03d}.jpg"
                delivery = str(beat.get("delivery", "setup"))
                framing = str(beat.get("framing", "left_third"))
                vtype = str(beat.get("visual_type", "paint_mascot"))
                squery = str(beat.get("stock_query", "")).strip()
                dur = synthesize_clip(narration, aud_p, ass_path=ass_p, primary_voice=voice, delivery=delivery)

                got_stock = None
                if vtype == "stock_photo" and squery:
                    got_stock = fetch_stock_photo(squery, img_p, used_stock_urls, label=f"panel_{panel_idx}")
                if got_stock:
                    stock_count += 1
                else:
                    generate_paint_panel(paint_p, img_p, mascot_bytes=mascot_bytes, seed=base_seed + panel_idx, label=f"panel_{panel_idx}", framing=framing)
                segments.append((img_p, aud_p, ass_p, dur))
                time.sleep(0.8)

        stage = "thumbnail"
        raw_thumb = generate_paint_panel(
            script.get("thumbnail_prompt", script["title"]),
            work_dir / "thumb_raw.jpg",
            mascot_bytes=mascot_bytes,
            seed=base_seed + 999,
            label="thumbnail",
        )
        thumb_path = out_dir / "thumbnail.jpg"
        create_thumbnail(raw_thumb, script.get("thumbnail_text", "BIG MISTAKE"), thumb_path)

        stage = "render"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        mp4_path = out_dir / f"roughly_smart_{stamp}.mp4"
        total_sec = render_longform_video(
            segments=segments,
            bgm_dir=root / "bgm",
            bgm_volume=float(cfg.get("bgm_volume", 0.11)),
            output_mp4=mp4_path,
            work_dir=work_dir / "ffmpeg",
        )

        if args.dry_run:
            send_telegram(
                f"🧪 Roughly Smart v3 DRY-RUN Ready!\n"
                f"Title: {script['title']}\n"
                f"Viral Score: {script.get('viral_score', 88)}/100 | Pillar: {script.get('pillar')}\n"
                f"Length: {total_sec/60:.1f} min ({panel_idx} Mascot-Locked MS-Paint panels + Captions + SFX)\n"
                f"Check GitHub Artifacts -> roughly-smart-preview"
            )
            logger.info("Dry-run complete -> %s (%.1f min)", mp4_path.name, total_sec / 60.0)
            return 0

        stage = "upload"
        tags = list(dict.fromkeys(list(script.get("tags") or []) + list(cfg.get("default_tags") or [])))[:15]
        res = upload_longform(
            video_path=mp4_path,
            thumbnail_path=thumb_path,
            title=script["title"],
            description=script.get("description", script["title"]),
            tags=tags,
            category_id=str(cfg.get("category_id", "27")),
            unlisted_wait_minutes=int(cfg.get("unlisted_wait_minutes", 10)),
            pinned_comment=str(script.get("pinned_comment", "")),
        )
        save_used_topic(used_path, script["topic"])
        history.append(
            {
                "video_id": res["video_id"],
                "url": res["url"],
                "title": script["title"],
                "topic": script["topic"],
                "pillar": script.get("pillar", ""),
                "views": 0,
                "duration_min": round(total_sec / 60.0, 2),
                "uploaded_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        atomic_write_json(hist_path, history)
        send_telegram(
            f"🎬 Roughly Smart v3 LIVE!\n"
            f"Title: {script['title']}\n"
            f"Viral Score: {script.get('viral_score', 88)}/100 | Length: {total_sec/60:.1f} min\n"
            f"Link: {res['url']}"
        )
        return 0
    except Exception as exc:
        logger.error("Failed at '%s': %s", stage, exc)
        send_telegram(f"⚠️ Roughly Smart v3 fail zala!\n📍 Stage: {stage}\n❌ Error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
