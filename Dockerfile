FROM python:3.14-slim

WORKDIR /app

# Install ffmpeg for HLS -> mp3 conversion
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy project files
COPY pyproject.toml uv.lock ./
COPY visir2podcast ./visir2podcast

# Install dependencies
RUN uv sync --frozen --no-dev

# Create data directory
RUN mkdir -p /app/data

ENV SHOW_IDS=144

EXPOSE 5000

# Default: run uvicorn server
# Manual update: docker compose exec visir2podcast uv run python -m visir2podcast.update
CMD ["uv", "run", "uvicorn", "visir2podcast.app:app", "--host", "0.0.0.0", "--port", "5000"]
