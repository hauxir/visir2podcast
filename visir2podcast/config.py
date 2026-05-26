"""Configuration from environment variables and Vísir.is show metadata."""

import json
import os
import urllib.request
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"

# Host serving the on-demand audio. Episode `contenturl` values are relative to
# the "/hls" path on this host.
MEDIA_HOST = "https://vod.visir.is"
# Host serving the site itself (used for the API and for resized images).
SITE_HOST = "https://www.visir.is"
# Size prefix used when building show/episode image URLs from `mainthumb`.
IMAGE_SIZE = "1280x576"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
)

# Page size used by Vísir's own paginated media API.
API_PAGE_SIZE = 24

# VBR quality passed to ffmpeg's libmp3lame (-q:a). 0 = best/largest, 9 = worst.
# 4 (~165 kbps) is plenty for talk radio while keeping files reasonably small.
AUDIO_QUALITY = os.environ.get("AUDIO_QUALITY", "4")


def _parse_show_ids() -> list[str]:
    """Parse SHOW_IDS (comma-separated) with SHOW_ID as single fallback."""
    raw = os.environ.get("SHOW_IDS") or os.environ.get("SHOW_ID", "144")
    ids = [sid.strip() for sid in raw.split(",") if sid.strip()]
    return ids or ["144"]


SHOW_IDS = _parse_show_ids()
# First show acts as the default for the legacy /feed.xml and /audio/ routes.
DEFAULT_SHOW_ID = SHOW_IDS[0]

# Maximum number of (most recent) episodes to keep per show. Vísir lists every
# episode ever aired — often hundreds — so we cap how many we download.
MAX_EPISODES = int(os.environ.get("MAX_EPISODES", "50"))


def show_dir(show_id: str) -> Path:
    """Directory holding episodes.json and audio/ for a show."""
    return DATA_DIR / show_id


def episodes_file(show_id: str) -> Path:
    return show_dir(show_id) / "episodes.json"


def audio_dir(show_id: str) -> Path:
    return show_dir(show_id) / "audio"


def media_api_url(show_id: str, offset: int) -> str:
    """Build the Vísir media-listing API URL for a show at a given item offset.

    Mirrors the request the site's MediaPager makes:
    /api/media/{type}/{categoryid}/{offset}/{range}/{sortby}/{order}/{idfield}/{tags}/{mediatype}
    """
    return f"{SITE_HOST}/api/media/cat/{show_id}/{offset}/all/created/desc/categoryid/none/audio"


def hls_url(content_url: str) -> str:
    """Build the absolute HLS master-playlist URL for an episode `contenturl`."""
    return f"{MEDIA_HOST}/hls{content_url}"


def image_url(main_thumb: str | None) -> str | None:
    """Build an absolute, resized image URL from an episode `mainthumb` path."""
    if not main_thumb:
        return None
    return f"{SITE_HOST}/mi/{IMAGE_SIZE}{main_thumb}"


@dataclass
class ShowInfo:
    """Show (category) metadata derived from the Vísir media API."""

    id: str
    title: str
    description: str
    image_url: str | None
    slug: str | None


def fetch_media_page(show_id: str, offset: int) -> dict:
    """Fetch one page of a show's audio listing from the Vísir API."""
    req = urllib.request.Request(media_api_url(show_id, offset), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


@cache
def get_show_info(show_id: str) -> ShowInfo:
    """Fetch show metadata from the Vísir API. Results are cached."""
    try:
        page = fetch_media_page(show_id, 0)
        items = page.get("items", [])
    except Exception:
        items = []

    if not items:
        return ShowInfo(
            id=show_id,
            title=f"Vísir útvarp {show_id}",
            description="",
            image_url=None,
            slug=None,
        )

    first = items[0]
    return ShowInfo(
        id=show_id,
        title=first.get("category") or first.get("title") or f"Vísir útvarp {show_id}",
        description=first.get("description", ""),
        image_url=image_url(first.get("mainthumb")),
        slug=first.get("categoryUrlFriendly"),
    )
