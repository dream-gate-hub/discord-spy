FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /app

# Create data directory for SQLite
RUN mkdir -p /data

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Install dependencies
RUN uv sync --frozen --no-dev

# Copy source code
COPY src/ ./src/

# Mount /data as volume for persistence
VOLUME ["/data"]

# Run the application
CMD ["uv", "run", "python", "-m", "discord_spy.main"]
