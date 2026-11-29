"""YouTube Data API v3 Long-Form Uploader + Custom Thumbnail + Unlisted->Public + First Comment."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from src.utils import get_logger

logger = get_logger("youtube_upload")


def get_youtube_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    cid = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not all([cid, csec, rtok]):
        raise RuntimeError("Missing YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN")

    creds = Credentials(
        token=None,
        refresh_token=rtok,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=cid,
        client_secret=csec,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds)


def upload_longform(
    video_path: Path,
    thumbnail_path: Path | None,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = "27",
    unlisted_wait_minutes: int = 10,
    pinned_comment: str = "",
) -> dict[str, Any]:
    from googleapiclient.http import MediaFileUpload

    yt = get_youtube_service()
    initial_privacy = "unlisted" if unlisted_wait_minutes > 0 else "public"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4800],
            "tags": tags[:15],
            "categoryId": str(category_id),
        },
        "status": {
            "privacyStatus": initial_privacy,
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()

    vid = resp["id"]
    url = f"https://www.youtube.com/watch?v={vid}"
    logger.info("Uploaded %s (%s) -> %s", vid, initial_privacy, url)

    if thumbnail_path and thumbnail_path.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg")).execute()
            logger.info("Custom thumbnail set on %s", vid)
        except Exception as e:
            logger.warning("Thumbnail upload skipped (verify phone in YouTube Studio if needed): %s", e)

    if unlisted_wait_minutes > 0:
        logger.info("Waiting %d min in Unlisted for HD processing before Public...", unlisted_wait_minutes)
        time.sleep(unlisted_wait_minutes * 60)
        yt.videos().update(part="status", body={"id": vid, "status": {"privacyStatus": "public"}}).execute()
        logger.info("Switched %s to PUBLIC!", vid)

    if pinned_comment.strip():
        try:
            yt.commentThreads().insert(
                part="snippet",
                body={"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": pinned_comment.strip()}}}},
            ).execute()
        except Exception as e:
            logger.warning("First comment skipped: %s", e)

    return {"video_id": vid, "url": url, "privacy_status": "public"}
