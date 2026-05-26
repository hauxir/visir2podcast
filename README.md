# visir2podcast

Convert [Vísir.is](https://www.visir.is/utvarp) útvarp (radio) shows into self-hosted podcast RSS feeds.

Pulls episodes from Vísir's on-demand media API, transcodes the HLS streams to mp3 with ffmpeg, and serves them as a podcast feed you can subscribe to in any podcast app.

## Requirements

- Python 3.14+ with [uv](https://docs.astral.sh/uv/) or Docker
- `ffmpeg` (bundled in the Docker image; install it yourself for the non-Docker route)

## Configuration

Set `SHOW_IDS` to a comma-separated list of Vísir show (category) IDs you want to follow. For a single show you can use `SHOW_ID` instead.

Find the show ID in the Vísir útvarp URL:
```
https://www.visir.is/utvarp/s/144/fm95blo
                              ^^^
                              this is the show ID
```

Multiple shows example:
```
SHOW_IDS=144,123
```

Other settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `SHOW_IDS` / `SHOW_ID` | `144` | Show IDs to follow |
| `MAX_EPISODES` | `50` | How many of the most recent episodes to keep per show |
| `AUDIO_QUALITY` | `4` | ffmpeg libmp3lame VBR quality (`-q:a`, 0 = best/largest, 9 = smallest) |

Each show gets its own feed at `/{show_id}/feed.xml`. The first show is also exposed at the legacy `/feed.xml` URL.

Tested with:
- [FM95BLÖ](https://www.visir.is/utvarp/s/144/fm95blo) (`144`)

> **Note:** Some Vísir content may be geo-restricted to Iceland. If downloads fail with HTTP errors from outside Iceland, route the container through a VPN with an Icelandic exit (e.g. [gluetun](https://github.com/qdm12/gluetun-wiki)).

## Docker (Recommended)

### Quick Start

```bash
docker run -d \
  -p 5000:5000 \
  -e SHOW_IDS=144 \
  -v ./data:/app/data \
  ghcr.io/hauxir/visir2podcast:latest
```

### With the scheduler

Copy the example compose file:

```bash
cp docker-compose.yml.example docker-compose.yml
```

Then start the services:

```bash
docker compose up -d
```

The compose setup includes:
- **visir2podcast**: the podcast server
- **ofelia**: scheduler that updates episodes daily at 3 AM

### Manual Episode Update

```bash
docker compose exec visir2podcast uv run python -m visir2podcast.update
```

## Without Docker

### Install

```bash
git clone https://github.com/hauxir/visir2podcast.git
cd visir2podcast
uv sync
```

### Update Episodes

Download new episodes for your shows:

```bash
SHOW_IDS=144 uv run python -m visir2podcast.update
```

### Start Server

```bash
SHOW_IDS=144 uv run uvicorn visir2podcast.app:app --host 0.0.0.0 --port 5000
```

### Scheduled Updates

Add a cron job to update episodes automatically:

```bash
0 3 * * * cd /path/to/visir2podcast && SHOW_IDS=144 uv run python -m visir2podcast.update
```

## Usage

Once running, add the feed URL for each show to your podcast app:

```
http://localhost:5000/144/feed.xml
```

Or visit `http://localhost:5000/` to see all configured shows.

The legacy `/feed.xml` URL still works and serves the first show in `SHOW_IDS`.

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `/` | Status info — lists configured shows |
| `/{show_id}/feed.xml` | Podcast RSS feed for a show |
| `/{show_id}/audio/{filename}` | Audio file streaming |
| `/feed.xml` | Legacy alias for the first show's feed |
| `/audio/{filename}` | Legacy alias for the first show's audio |

## How it works

Vísir's site lists each show's episodes through a paginated JSON API:

```
https://www.visir.is/api/media/cat/{show_id}/{offset}/all/created/desc/categoryid/none/audio
```

Each item carries a relative `contenturl` HLS playlist, which is served from
`https://vod.visir.is/hls{contenturl}`. The updater downloads the most recent
`MAX_EPISODES` of these, transcodes them to mp3 with ffmpeg, and records the
metadata in `data/{show_id}/episodes.json` for the feed generator to serve.

## Development

```bash
# Install with dev dependencies
uv sync

# Run linting
uv run ruff check .
uv run ruff format --check .

# Run type checking
uv run basedpyright
```
