"""Server settings, read once from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    key: str
    host: str
    port: int
    data_dir: str
    weather_ttl: int
    log_level: str


def load() -> Settings:
    key = os.environ.get("SDASH_KEY", "").strip()
    if len(key) < 12:
        raise SystemExit("SDASH_KEY must be set to a secret of at least 12 characters")
    return Settings(
        key=key,
        host=os.environ.get("SDASH_HOST", "0.0.0.0"),
        port=int(os.environ.get("SDASH_PORT", "8787")),
        data_dir=os.environ.get("SDASH_DATA", "/data"),
        weather_ttl=max(600, int(os.environ.get("SDASH_WEATHER_TTL", "1800"))),
        log_level=os.environ.get("SDASH_LOG", "INFO").upper(),
    )
