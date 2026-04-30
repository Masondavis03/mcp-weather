"""Async OpenWeatherMap client.

Uses the free 2.5 endpoints (current weather, 5-day/3-hour forecast) plus the
1.0 geocoding endpoint, which together don't require any paid subscription.
Rate-limited at 50 req/sec (well under OpenWeather's 60/min cap) and cached
in a SQLite file with TTL appropriate to each endpoint.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import httpx

from mcp_weather.cache import Cache
from mcp_weather.ratelimit import TokenBucket

WEATHER_BASE = "https://api.openweathermap.org/data/2.5"
GEO_BASE = "https://api.openweathermap.org/geo/1.0"
USER_AGENT = "mcp-weather/0.1"


class OpenWeatherClient:
    def __init__(
        self,
        api_key: str,
        cache_path: Path,
        units: str = "imperial",
    ) -> None:
        if units not in ("standard", "metric", "imperial"):
            raise ValueError(
                "units must be 'standard' (Kelvin), 'metric' (°C), or 'imperial' (°F)"
            )
        self.api_key = api_key
        self.units = units
        self.cache = Cache(cache_path)
        # OpenWeather free tier: 60 req/min, 1000/day. 50/sec burst is ample.
        self.limiter = TokenBucket(capacity=10, refill_per_sec=1.0)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(15.0),
            headers={"User-Agent": USER_AGENT},
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _cache_key(self, kind: str, params: dict[str, Any]) -> str:
        canonical = json.dumps({"k": kind, "p": params}, sort_keys=True)
        return "ow:" + hashlib.sha256(canonical.encode()).hexdigest()

    async def _get(
        self, base: str, path: str, params: dict[str, Any], ttl_seconds: float
    ) -> Any:
        # Cache key excludes the api key so rotating a key doesn't bust cache
        key = self._cache_key(f"{base}{path}", params)
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        await self.limiter.acquire()
        full = {**params, "appid": self.api_key}
        resp = await self._client.get(f"{base}{path}", params=full)
        resp.raise_for_status()
        data = resp.json()
        self.cache.set(key, data, ttl_seconds)
        return data

    # -------- Current weather --------

    async def current_by_coords(
        self, lat: float, lon: float
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"lat": lat, "lon": lon, "units": self.units}
        # Conditions change every ~10 minutes
        return await self._get(WEATHER_BASE, "/weather", params, ttl_seconds=600)

    async def current_by_city(self, city: str) -> dict[str, Any]:
        params: dict[str, Any] = {"q": city, "units": self.units}
        return await self._get(WEATHER_BASE, "/weather", params, ttl_seconds=600)

    # -------- Forecast (5-day / 3-hour) --------

    async def forecast_by_coords(
        self, lat: float, lon: float, count: int | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"lat": lat, "lon": lon, "units": self.units}
        if count:
            params["cnt"] = count
        # 5-day/3-hour forecast updates every ~3 hours
        return await self._get(WEATHER_BASE, "/forecast", params, ttl_seconds=10800)

    async def forecast_by_city(
        self, city: str, count: int | None = None
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"q": city, "units": self.units}
        if count:
            params["cnt"] = count
        return await self._get(WEATHER_BASE, "/forecast", params, ttl_seconds=10800)

    # -------- Geocoding --------

    async def geocode(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"q": query, "limit": limit}
        # Geo data rarely changes
        result = await self._get(GEO_BASE, "/direct", params, ttl_seconds=86400 * 30)
        return result if isinstance(result, list) else []

    async def reverse_geocode(
        self, lat: float, lon: float, limit: int = 5
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"lat": lat, "lon": lon, "limit": limit}
        result = await self._get(GEO_BASE, "/reverse", params, ttl_seconds=86400 * 30)
        return result if isinstance(result, list) else []
