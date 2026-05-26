"""FastAPI app serving podcast RSS feeds and audio files for Vísir.is shows."""

import json
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response
from feedgen.feed import FeedGenerator

from visir2podcast.config import (
    DATA_DIR,
    DEFAULT_SHOW_ID,
    SHOW_IDS,
    audio_dir,
    episodes_file,
    get_show_info,
    show_dir,
)

app = FastAPI()


@app.on_event("startup")
def _startup() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    for sid in SHOW_IDS:
        show_dir(sid).mkdir(parents=True, exist_ok=True)
        audio_dir(sid).mkdir(parents=True, exist_ok=True)


def _require_show(show_id: str) -> None:
    if show_id not in SHOW_IDS:
        raise HTTPException(status_code=404, detail="Unknown show")


def load_episodes(show_id: str) -> list[dict]:
    """Load episode metadata for a show, deduplicating by ID, newest first."""
    path = episodes_file(show_id)
    if not path.exists():
        return []
    with open(path) as f:
        episodes = json.load(f)
    seen: set[str] = set()
    unique: list[dict] = []
    for ep in episodes:
        if ep["id"] not in seen:
            seen.add(ep["id"])
            unique.append(ep)
    unique.sort(key=lambda ep: ep.get("published", ""), reverse=True)
    return unique


def generate_feed(show_id: str, base_url: str) -> str:
    """Generate podcast RSS feed XML for a show."""
    episodes = load_episodes(show_id)
    info = get_show_info(show_id)

    feed_url = f"{base_url}/{show_id}/feed.xml"

    fg = FeedGenerator()
    fg.load_extension("podcast")
    podcast: Any = getattr(fg, "podcast")

    fg.id(feed_url)
    fg.title(info.title)
    fg.description(info.description or info.title)
    fg.link(href=base_url, rel="alternate")
    fg.link(href=feed_url, rel="self")
    fg.language("is")
    podcast.itunes_category("Society & Culture")
    podcast.itunes_author("Vísir")
    podcast.itunes_explicit("no")
    if info.image_url:
        podcast.itunes_image(info.image_url)

    for ep in episodes:
        fe = fg.add_entry()
        fe.id(ep["id"])
        fe.title(ep["title"])
        fe.description(ep.get("description", ""))
        fe.published(ep["published"])

        audio_url = f"{base_url}/{show_id}/audio/{ep['filename']}"
        fe.enclosure(audio_url, str(ep.get("filesize", 0)), "audio/mpeg")
        entry_podcast: Any = getattr(fe, "podcast")
        entry_podcast.itunes_duration(ep.get("duration", 0))
        if ep.get("image"):
            entry_podcast.itunes_image(ep["image"])

    return fg.rss_str(pretty=True).decode("utf-8")


@app.get("/")
def index() -> dict:
    """Status info listing all configured shows."""
    shows = []
    for sid in SHOW_IDS:
        info = get_show_info(sid)
        shows.append(
            {
                "id": sid,
                "title": info.title,
                "episodes": len(load_episodes(sid)),
                "feed_url": f"/{sid}/feed.xml",
            }
        )
    return {"shows": shows}


@app.get("/feed.xml")
def legacy_feed(request: Request) -> Response:
    """Legacy feed URL: serves the default (first-configured) show."""
    base_url = str(request.base_url).rstrip("/")
    xml = generate_feed(DEFAULT_SHOW_ID, base_url)
    return Response(content=xml, media_type="application/rss+xml")


@app.get("/audio/{filename}")
def legacy_audio(filename: str) -> FileResponse:
    """Legacy audio URL: looks in the default show's audio dir."""
    file_path = audio_dir(DEFAULT_SHOW_ID) / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path=file_path, media_type="audio/mpeg", filename=filename)


@app.get("/{show_id}/feed.xml")
def feed(show_id: str, request: Request) -> Response:
    """Serve the podcast RSS feed for a show."""
    _require_show(show_id)
    base_url = str(request.base_url).rstrip("/")
    xml = generate_feed(show_id, base_url)
    return Response(content=xml, media_type="application/rss+xml")


@app.get("/{show_id}/audio/{filename}")
def audio(show_id: str, filename: str) -> FileResponse:
    """Serve audio files with range request support."""
    _require_show(show_id)
    file_path = audio_dir(show_id) / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path=file_path, media_type="audio/mpeg", filename=filename)


def main() -> None:
    """Run the uvicorn server."""
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=5000)


if __name__ == "__main__":
    main()
