"""MCP server (stdio transport) — for Claude Desktop / Claude Code / Cursor."""

from __future__ import annotations

import logging

from mcp.server.fastmcp import FastMCP

from mcp_weather.config import load_config
from mcp_weather.openweather import OpenWeatherClient
from mcp_weather.tools import register_tools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("mcp-weather")

_config = load_config()
_client = OpenWeatherClient(
    api_key=_config.openweather_api_key,
    cache_path=_config.cache_path,
    units=_config.units,
)

mcp = FastMCP("mcp-weather")
register_tools(mcp, _client)


def main() -> None:
    log.info("Starting mcp-weather stdio server (units=%s)", _config.units)
    mcp.run()


if __name__ == "__main__":
    main()
