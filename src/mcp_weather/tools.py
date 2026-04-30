"""OpenWeather tools for MCP.

Five tools, all backed by the free OpenWeather 2.5 + Geocoding 1.0 APIs:

  * `get_current_weather`     — current conditions by city or coords
  * `get_forecast`            — 5-day / 3-hour forecast by city or coords
  * `search_locations`        — geocoding (city name → list of matching places)
  * `reverse_geocode`         — coords → place names
  * `weather_summary`         — convenience: current + brief forecast in one call
"""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_weather.openweather import OpenWeatherClient


def register_tools(mcp: FastMCP, client: OpenWeatherClient) -> None:
    """Register the OpenWeather tools on a FastMCP instance."""

    @mcp.tool()
    async def get_current_weather(
        location: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> dict[str, Any]:
        """Get current weather for a place.

        Provide EITHER `location` (e.g. 'Denver, CO, US') OR `lat` + `lon`.

        Args:
            location: City name. Format: 'City', 'City,Country', or 'City,State,Country'.
            lat: Latitude (use with lon).
            lon: Longitude (use with lat).
        """
        if location:
            return await client.current_by_city(location)
        if lat is not None and lon is not None:
            return await client.current_by_coords(lat, lon)
        raise ValueError("Provide either `location` or both `lat` and `lon`.")

    @mcp.tool()
    async def get_forecast(
        location: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        timesteps: int = 40,
    ) -> dict[str, Any]:
        """Get a 5-day / 3-hour forecast for a place.

        OpenWeather returns forecasts in 3-hour timesteps. Default 40 = full
        5 days. Pass smaller `timesteps` (e.g. 8 = next 24h) to trim.

        Provide EITHER `location` OR `lat` + `lon`.

        Args:
            location: City name (e.g. 'Denver, CO, US').
            lat: Latitude.
            lon: Longitude.
            timesteps: Number of 3-hour forecast points to return (max 40).
        """
        if location:
            return await client.forecast_by_city(location, count=timesteps)
        if lat is not None and lon is not None:
            return await client.forecast_by_coords(lat, lon, count=timesteps)
        raise ValueError("Provide either `location` or both `lat` and `lon`.")

    @mcp.tool()
    async def search_locations(
        query: str, limit: int = 5
    ) -> list[dict[str, Any]]:
        """Search for places matching a query (geocoding).

        Returns up to `limit` matching locations with lat/lon, country, state,
        and (where available) localized names. Useful when a city name is
        ambiguous (e.g. 'Springfield').

        Args:
            query: City or place name.
            limit: Max results (1-5).
        """
        return await client.geocode(query, limit=max(1, min(limit, 5)))

    @mcp.tool()
    async def reverse_geocode(
        lat: float, lon: float, limit: int = 5
    ) -> list[dict[str, Any]]:
        """Get place names for a lat/lon coordinate.

        Args:
            lat: Latitude.
            lon: Longitude.
            limit: Max results.
        """
        return await client.reverse_geocode(lat, lon, limit=max(1, min(limit, 5)))

    @mcp.tool()
    async def weather_summary(location: str) -> dict[str, Any]:
        """Get a compact 'right now + next 24 hours' summary for a place.

        Returns the current conditions plus a short next-24-hour forecast
        (8 timesteps × 3 hours). Designed for quick natural-language answers.

        Args:
            location: City name (e.g. 'Denver, CO, US').
        """
        current = await client.current_by_city(location)
        forecast = await client.forecast_by_city(location, count=8)

        return {
            "location": current.get("name"),
            "country": current.get("sys", {}).get("country"),
            "current": {
                "temp": current.get("main", {}).get("temp"),
                "feels_like": current.get("main", {}).get("feels_like"),
                "humidity": current.get("main", {}).get("humidity"),
                "conditions": [w.get("description") for w in current.get("weather", [])],
                "wind": current.get("wind", {}).get("speed"),
                "observed_at": current.get("dt"),
            },
            "next_24h": [
                {
                    "at": t.get("dt_txt"),
                    "temp": t.get("main", {}).get("temp"),
                    "conditions": [w.get("description") for w in t.get("weather", [])],
                    "pop": t.get("pop"),
                }
                for t in forecast.get("list", [])
            ],
            "units": client.units,
        }
