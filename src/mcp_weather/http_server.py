"""MCP server (Streamable HTTP transport, OAuth-protected).

Exposes a Starlette ASGI `app` ready for any ASGI server (uvicorn, etc.).
The OAuth Authorization Server and Resource Server are co-hosted on the same
process: `/mcp` is the protected MCP endpoint; `/authorize`, `/token`,
`/register`, and the well-known metadata endpoints handle the OAuth flow.
"""

from __future__ import annotations

import logging

from mcp.server.auth.settings import (
    AuthSettings,
    ClientRegistrationOptions,
    RevocationOptions,
)
from mcp.server.fastmcp import FastMCP
from pydantic import AnyHttpUrl
from starlette.applications import Starlette
from starlette.routing import Route

from mcp_weather.config import load_http_config
from mcp_weather.oauth.login import LoginBranding, make_login_handlers
from mcp_weather.oauth.provider import WeatherAuthProvider
from mcp_weather.openweather import OpenWeatherClient
from mcp_weather.storage.sqlite_store import SQLiteStorage
from mcp_weather.tools import register_tools

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("mcp-weather.http")


def build_app() -> Starlette:
    config = load_http_config()
    storage = SQLiteStorage(config.state_path)
    provider = WeatherAuthProvider(storage=storage, server_url=config.public_url)
    client = OpenWeatherClient(
        api_key=config.openweather_api_key,
        cache_path=config.cache_path,
        units=config.units,
    )

    mcp = FastMCP(
        "mcp-weather",
        host="0.0.0.0",
        port=config.port,
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        auth_server_provider=provider,
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(config.public_url),
            resource_server_url=AnyHttpUrl(f"{config.public_url}/mcp"),
            required_scopes=["mcp"],
            client_registration_options=ClientRegistrationOptions(
                enabled=True,
                valid_scopes=["mcp"],
                default_scopes=["mcp"],
            ),
            revocation_options=RevocationOptions(enabled=True),
        ),
    )
    register_tools(mcp, client)

    asgi_app = mcp.streamable_http_app()

    branding = LoginBranding(
        title="Weather MCP",
        subtitle="Sign in to authorize Claude to query weather data on your behalf.",
        footer="Powered by OpenWeather · OAuth 2.1",
    )
    get_login, post_login = make_login_handlers(
        provider, config.login_password, branding=branding
    )
    asgi_app.routes.append(Route("/login", get_login, methods=["GET"]))
    asgi_app.routes.append(Route("/login", post_login, methods=["POST"]))

    log.info(
        "Booted MCP HTTP server. public_url=%s mcp_endpoint=%s/mcp",
        config.public_url,
        config.public_url,
    )
    return asgi_app


app = build_app()


def main() -> None:
    import os

    import uvicorn

    port = int(os.environ.get("MCP_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")


if __name__ == "__main__":
    main()
