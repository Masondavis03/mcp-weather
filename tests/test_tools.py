"""Tests for the OpenWeather tools (with respx mocking the API)."""

from pathlib import Path

import httpx
import pytest
import respx
from mcp.server.fastmcp import FastMCP

from mcp_weather.openweather import OpenWeatherClient
from mcp_weather.tools import register_tools


def _build_mcp(tmp_path: Path) -> tuple[FastMCP, OpenWeatherClient]:
    client = OpenWeatherClient(
        api_key="fake-key",
        cache_path=tmp_path / "cache.sqlite",
        units="imperial",
    )
    mcp = FastMCP("test")
    register_tools(mcp, client)
    return mcp, client


def test_register_tools_registers_five(tmp_path: Path) -> None:
    mcp, _ = _build_mcp(tmp_path)
    names = sorted(t.name for t in mcp._tool_manager.list_tools())
    assert names == [
        "get_current_weather",
        "get_forecast",
        "reverse_geocode",
        "search_locations",
        "weather_summary",
    ]


@pytest.mark.asyncio
@respx.mock
async def test_current_weather_by_city(tmp_path: Path) -> None:
    respx.get("https://api.openweathermap.org/data/2.5/weather").mock(
        return_value=httpx.Response(
            200,
            json={
                "name": "Denver",
                "sys": {"country": "US"},
                "main": {"temp": 64.0, "humidity": 32},
                "weather": [{"description": "clear sky"}],
                "wind": {"speed": 6.5},
            },
        )
    )
    mcp, client = _build_mcp(tmp_path)
    try:
        tool = mcp._tool_manager.get_tool("get_current_weather")
        assert tool is not None
        payload = await tool.run({"location": "Denver,CO,US"})
        assert payload["name"] == "Denver"
        assert payload["main"]["temp"] == 64.0
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_current_weather_requires_location_or_coords(tmp_path: Path) -> None:
    mcp, client = _build_mcp(tmp_path)
    try:
        tool = mcp._tool_manager.get_tool("get_current_weather")
        assert tool is not None
        with pytest.raises(Exception, match="location"):
            await tool.run({})
    finally:
        await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_search_locations(tmp_path: Path) -> None:
    respx.get("https://api.openweathermap.org/geo/1.0/direct").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"name": "Denver", "lat": 39.74, "lon": -104.99, "country": "US", "state": "Colorado"},
                {"name": "Denver", "lat": 35.87, "lon": -87.83, "country": "US", "state": "Tennessee"},
            ],
        )
    )
    mcp, client = _build_mcp(tmp_path)
    try:
        tool = mcp._tool_manager.get_tool("search_locations")
        assert tool is not None
        results = await tool.run({"query": "Denver", "limit": 5})
        assert isinstance(results, list)
        assert len(results) == 2
        assert results[0]["state"] == "Colorado"
    finally:
        await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_forecast_by_coords(tmp_path: Path) -> None:
    respx.get("https://api.openweathermap.org/data/2.5/forecast").mock(
        return_value=httpx.Response(
            200,
            json={"list": [{"dt_txt": "2026-01-01 00:00:00", "main": {"temp": 32.0}}]},
        )
    )
    mcp, client = _build_mcp(tmp_path)
    try:
        tool = mcp._tool_manager.get_tool("get_forecast")
        assert tool is not None
        payload = await tool.run({"lat": 39.74, "lon": -104.99, "timesteps": 8})
        assert "list" in payload
    finally:
        await client.aclose()


@pytest.mark.asyncio
@respx.mock
async def test_weather_summary_combines_current_and_forecast(tmp_path: Path) -> None:
    respx.get("https://api.openweathermap.org/data/2.5/weather").mock(
        return_value=httpx.Response(
            200,
            json={
                "name": "Denver",
                "sys": {"country": "US"},
                "main": {"temp": 64.0, "feels_like": 60.0, "humidity": 32},
                "weather": [{"description": "clear sky"}],
                "wind": {"speed": 6.5},
                "dt": 1704067200,
            },
        )
    )
    respx.get("https://api.openweathermap.org/data/2.5/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": [
                    {
                        "dt_txt": "2026-01-01 03:00:00",
                        "main": {"temp": 60.0},
                        "weather": [{"description": "few clouds"}],
                        "pop": 0.1,
                    }
                ]
            },
        )
    )
    mcp, client = _build_mcp(tmp_path)
    try:
        tool = mcp._tool_manager.get_tool("weather_summary")
        assert tool is not None
        payload = await tool.run({"location": "Denver"})
        assert payload["location"] == "Denver"
        assert payload["current"]["temp"] == 64.0
        assert len(payload["next_24h"]) == 1
    finally:
        await client.aclose()


def test_invalid_units_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="units"):
        OpenWeatherClient(api_key="x", cache_path=tmp_path / "c.sqlite", units="bogus")
