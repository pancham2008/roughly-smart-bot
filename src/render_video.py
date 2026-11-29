"""16:9 1080p FFmpeg Renderer — Gentle Natural Motion + Synced ASS Captions + Comic Pop/Whoosh SFX + Auto Soft BGM."""

from __future__ import annotations

import random
import subprocess
from pathlib import Path

from src.utils import get_logger

logger = get_logger("paint_render")


def _run(cmd: list[str]) -> None:
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg error: {res.stderr[-450:]}")


def _generate_pop_sfx(dest_wav: Path) -> Path:
    dest_wav.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "aevalsrc=0.22*sin(2*PI*(340+950*t)*t)*exp(-24*t):s=44100:d=0.14",
            "-ac", "2", str(dest_wav),
        ]
    )
    return dest_wav


def _generate_soft_ambient_bgm(dest_wav: Path, duration_sec: float) -> Path:
    """Fallback ultra-soft warm ambient pad if bgm/ folder has no MP3s yet."""
    dest_wav.parent.mkdir(parents=True, exist_ok=True)
    dur = max(10.0, duration_sec + 2.0)
    _run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i",
            f"aevalsrc=0.05*sin(2*PI*130.81*t)+0.04*sin(2*PI*196.00*t)+0.03*sin(2*PI*246.94*t)*sin(2*PI*0.18*t):s=44100:d={dur:.1f}",
            "-af", "lowpass=f=600",
            "-ac", "2", str(dest_wav),
        ]
    )
    return dest_wav


def render_longform_video(
    segments: list[tuple[Path, Path, Path | None, float]],
    bgm_dir: Path,
    bgm_volume: float,
    output_mp4: Path,
    work_dir: Path,
) -> float:
    """Render each (image, audio, ass_caption_or_None, duration) with smooth natural motion + captions + pop SFX."""
    work_dir.mkdir(parents=True, exist_ok=True)
    pop_sfx = _generate_pop_sfx(work_dir / "pop_sfx.wav")
    seg_files: list[Path] = []
    total_sec = 0.0

    for idx, (img_path, aud_path, ass_path, dur) in enumerate(segments, 1):
        seg_out = work_dir / f"seg_{idx:03d}.mp4"
        frames = max(30, int(round(dur * 25)))

        # Gentle, natural varied camera motion (slow zoom-in, slow zoom-out, subtle drift — never dizzy!)
        mode = idx % 3
        if mode == 1:
            zp = f"zoompan=z='min(1.0+0.00028*on,1.09)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=25"
        elif mode == 2:
            zp = f"zoompan=z='max(1.08-0.00024*on,1.0)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=25"
        else:
            zp = f"zoompan=z='1.06':d={frames}:x='iw/2-(iw/zoom/2)+18*sin(on/45)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=25"

        vf_parts = [
            "scale=1920:1080:force_original_aspect_ratio=decrease",
            "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=#FAF9F6",
            zp,
        ]
        if ass_path and ass_path.exists():
            escaped_ass = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
            vf_parts.append(f"ass='{escaped_ass}'")

        vf = ",".join(vf_parts)

        _run(
            [
                "ffmpeg", "-y",
                "-loop", "1", "-i", str(img_path),
                "-i", str(aud_path),
                "-i", str(pop_sfx),
                "-vf", vf,
                "-filter_complex", "[1:a][2:a]amix=inputs=2:duration=first:weights=1 0.30[aout]",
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
        bgm_path = random.choice(bgm_files)
        vol = bgm_volume
        logger.info("Mixing YouTube Audio Library BGM: %s (vol=%.2f)", bgm_path.name, vol)
    else:
        bgm_path = _generate_soft_ambient_bgm(work_dir / "soft_ambient.wav", total_sec)
        vol = 0.25
        logger.info("No MP3 in bgm/ — mixing gentle built-in ambient bed.")

    _run(
        [
            "ffmpeg", "-y",
            "-i", str(raw_video),
            "-stream_loop", "-1", "-i", str(bgm_path),
            "-filter_complex",
            f"[1:a]volume={vol:.2f}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
            str(output_mp4),
        ]
    )

    logger.info("Rendered Roughly Smart v3 HD video: %s (%.1f min)", output_mp4.name, total_sec / 60.0)
    return total_sec
