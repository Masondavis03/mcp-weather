"""Configuration loading from environment + .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from platformdirs import user_cache_dir

load_dotenv()


@dataclass(frozen=True)
class Config:
    """Config for the stdio server (local Claude Desktop / Claude Code)."""

    openweather_api_key: str
    units: str
    cache_path: Path


@dataclass(frozen=True)
class HttpConfig:
    """Config for the HTTP server (remote Claude.ai connector)."""

    openweather_api_key: str
    units: str
    cache_path: Path
    state_path: Path
    public_url: str
    port: int
    login_password: str


def _require(var: str, *, hint: str = "") -> str:
    val = os.environ.get(var)
    if not val:
        msg = f"{var} is required."
        if hint:
            msg += f" {hint}"
        raise RuntimeError(msg)
    return val


def _cache_dir() -> Path:
    d = Path(user_cache_dir("mcp-weather"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _units() -> str:
    raw = os.environ.get("OPENWEATHER_UNITS", "imperial").lower()
    if raw not in ("standard", "metric", "imperial"):
        raise RuntimeError(
            f"OPENWEATHER_UNITS={raw!r} invalid; use 'standard', 'metric', or 'imperial'"
        )
    return raw


def load_config() -> Config:
    api_key = _require(
        "OPENWEATHER_API_KEY",
        hint="Get one at https://openweathermap.org/api (free tier: 1000 calls/day).",
    )
    return Config(
        openweather_api_key=api_key,
        units=_units(),
        cache_path=_cache_dir() / "cache.sqlite",
    )


def load_http_config() -> HttpConfig:
    api_key = _require(
        "OPENWEATHER_API_KEY",
        hint="Get one at https://openweathermap.org/api.",
    )
    public_url = _require(
        "MCP_PUBLIC_URL",
        hint="Public HTTPS URL of this server (e.g. https://x.trycloudflare.com).",
    ).rstrip("/")
    password = _require(
        "MCP_LOGIN_PASSWORD",
        hint="The password users enter to authorize the connector.",
    )
    port = int(os.environ.get("MCP_PORT", "8000"))
    return HttpConfig(
        openweather_api_key=api_key,
        units=_units(),
        cache_path=_cache_dir() / "cache.sqlite",
        state_path=_cache_dir() / "oauth_state.sqlite",
        public_url=public_url,
        port=port,
        login_password=password,
    )
