"""Download and update Vísir.is útvarp episodes, converting HLS streams to mp3."""

import json
import subprocess
import sys
from datetime import UTC, datetime

from visir2podcast.config import (
    API_PAGE_SIZE,
    AUDIO_QUALITY,
    DATA_DIR,
    MAX_EPISODES,
    SHOW_IDS,
    audio_dir,
    episodes_file,
    fetch_media_page,
    hls_url,
    image_url,
    show_dir,
)


def load_episodes(show_id: str) -> list[dict]:
    """Load existing episode metadata for a show, deduplicating by ID."""
    path = episodes_file(show_id)
    if not path.exists():
        return []
    with open(path) as f:
        episodes = json.load(f)
    return _dedupe(episodes)


def save_episodes(show_id: str, episodes: list[dict]) -> None:
    """Save episode metadata to JSON, deduplicating by ID."""
    with open(episodes_file(show_id), "w") as f:
        json.dump(_dedupe(episodes), f, ensure_ascii=False, indent=2)


def _dedupe(episodes: list[dict]) -> list[dict]:
    seen: set[str] = set()
    unique: list[dict] = []
    for ep in episodes:
        if ep["id"] not in seen:
            seen.add(ep["id"])
            unique.append(ep)
    return unique


def get_available_episodes(show_id: str, limit: int) -> list[dict]:
    """Fetch up to `limit` of the most recent episode items from the Vísir API."""
    items: list[dict] = []
    offset = 0
    while len(items) < limit:
        try:
            page = fetch_media_page(show_id, offset)
        except Exception as e:
            print(f"[{show_id}] Error fetching listing at offset {offset}: {e}", file=sys.stderr)
            break

        page_items = page.get("items", [])
        if not page_items:
            break
        items.extend(page_items)

        hitcount = page.get("hitcount", 0)
        offset += API_PAGE_SIZE
        if offset >= hitcount:
            break

    return items[:limit]


def _published_iso(item: dict) -> str:
    """Best-effort publish timestamp for an episode, as an ISO 8601 string."""
    raw = item.get("publishstartdate") or item.get("created") or ""
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=UTC).isoformat()
        except ValueError:
            continue
    return datetime.now(UTC).isoformat()


def download_episode(show_id: str, item: dict) -> dict | None:
    """Download a single episode's HLS stream and transcode it to mp3."""
    content_url = item.get("contenturl")
    reference = item.get("reference")
    if not content_url or not reference:
        return None

    out_dir = audio_dir(show_id)
    audio_file = out_dir / f"{reference}.mp3"
    source = hls_url(content_url)

    result = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-loglevel",
            "error",
            "-i",
            source,
            "-vn",
            "-c:a",
            "libmp3lame",
            "-q:a",
            AUDIO_QUALITY,
            "-y",
            str(audio_file),
        ],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0 or not audio_file.exists():
        print(f"[{show_id}] Error downloading {reference}: {result.stderr}", file=sys.stderr)
        audio_file.unlink(missing_ok=True)
        return None

    return {
        "id": reference,
        "title": item.get("title", "Unknown"),
        "description": item.get("description", ""),
        "duration": item.get("duration", 0),
        "published": _published_iso(item),
        "filename": audio_file.name,
        "filesize": audio_file.stat().st_size,
        "image": image_url(item.get("mainthumb")),
    }


def update_show(show_id: str) -> None:
    """Update the episode library for a single show."""
    show_dir(show_id).mkdir(parents=True, exist_ok=True)
    audio_dir(show_id).mkdir(parents=True, exist_ok=True)

    existing = load_episodes(show_id)
    existing_ids = {ep["id"] for ep in existing}

    print(f"[{show_id}] Fetching available episodes...")
    available = get_available_episodes(show_id, MAX_EPISODES)
    print(f"[{show_id}] Considering {len(available)} most recent episodes")

    new_count = 0
    for item in available:
        reference = item.get("reference")
        if not reference or reference in existing_ids:
            continue

        print(f"[{show_id}] Downloading: {reference}")
        metadata = download_episode(show_id, item)
        if metadata:
            existing.append(metadata)
            existing_ids.add(reference)
            new_count += 1
            save_episodes(show_id, existing)
            print(f"[{show_id}]   -> {metadata['title']} ({metadata['published'][:10]})")

    print(f"[{show_id}] Downloaded {new_count} new episodes")
    print(f"[{show_id}] Total episodes: {len(existing)}")


def update_episodes() -> None:
    """Update episode libraries for all configured shows."""
    DATA_DIR.mkdir(exist_ok=True)
    for show_id in SHOW_IDS:
        update_show(show_id)


def main() -> None:
    """Entry point for the update script."""
    update_episodes()


if __name__ == "__main__":
    main()
