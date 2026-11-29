"""Ultra-Fast 16:9 1080p FFmpeg Renderer with Mid-Beat Visual Punch-In Cuts (0 Extra Neurons) + Pop/Whoosh Cut SFX."""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

from src.utils import get_logger

logger = get_logger("paint_render")


def _run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {res.stderr[-400:]}")


def _generate_pop_sfx(dest_wav: Path) -> Path:
    """Synthesize a crisp, subtle 0.14s comic pop/whoosh SFX using FFmpeg (₹0, zero external files)."""
    dest_wav.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi",
            "-i", "aevalsrc=0.22*sin(2*PI*(320+900*t)*t)*exp(-22*t):s=44100:d=0.14",
            "-ac", "2",
            str(dest_wav),
        ]
    )
    return dest_wav


def render_longform_video(
    segments: list[tuple[Path, Path, float]],
    bgm_dir: Path,
    bgm_volume: float,
    output_mp4: Path,
    work_dir: Path,
) -> float:
    """Render each (image, audio, duration) segment with dynamic mid-beat punch-in cuts + subtle pop SFX on every cut."""
    work_dir.mkdir(parents=True, exist_ok=True)
    pop_sfx = _generate_pop_sfx(work_dir / "pop_sfx.wav")
    seg_files: list[Path] = []
    total_sec = 0.0

    for idx, (img_path, aud_path, dur) in enumerate(segments, 1):
        seg_out = work_dir / f"seg_{idx:03d}.mp4"
        frames = max(30, int(round(dur * 25)))
        # Phase 2 Visual Rule: Mid-beat dynamic punch-in zoom every ~5 seconds (0 extra Cloudflare Neurons!)
        if idx % 2 == 1:
            z_expr = "if(lt(mod(on,125),62), min(zoom+0.0007,1.10), max(zoom-0.0005,1.02))"
        else:
            z_expr = "if(gt(on,100), 1.12, min(zoom+0.0006,1.07))"

        vf = (
            "scale=1920:1080:force_original_aspect_ratio=decrease,"
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#FAF9F6,"
            f"zoompan=z='{z_expr}':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=25"
        )
        # Mix crisp subtle pop SFX at 0.0s of every cut alongside the narration audio
        _run(
            [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(img_path),
                "-i", str(aud_path),
                "-i", str(pop_sfx),
                "-vf", vf,
                "-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:weights=1 0.35[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
                "-shortest", "-t", f"{dur + 0.15:.2f}",
                str(seg_out),
            ]
        )
        seg_files.append(seg_out)
        total_sec += dur

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("\n".join(f"file '{p.resolve()}'" for p in seg_files), encoding="utf-8")

    raw_video = work_dir / "raw_concat.mp4"
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(raw_video)])

    bgm_files = sorted(bgm_dir.glob("*.mp3")) if bgm_dir.exists() else []
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    if bgm_files:
        bgm = random.choice(bgm_files)
        logger.info("Mixing soft BGM: %s (vol=%.2f)", bgm.name, bgm_volume)
        _run(
            [
                "ffmpeg", "-y",
                "-i", str(raw_video),
                "-stream_loop", "-1", "-i", str(bgm),
                "-filter_complex",
                f"[1:a]volume={bgm_volume:.2f}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                str(output_mp4),
            ]
        )
    else:
        raw_video.replace(output_mp4)

    logger.info("Rendered 16:9 Long-Form video with cut SFX + punch-ins: %s (%.1f min)", output_mp4.name, total_sec / 60.0)
    return total_sec
