# mcp-weather

An **OAuth-protected MCP server** that gives Claude live weather tools via the free [OpenWeatherMap](https://openweathermap.org) API. Add it to Claude Desktop (stdio) or Claude.ai web (HTTPS + OAuth) and ask plain-English weather questions.

Built on [`mcp-oauth-starter`](https://github.com/Masondavis03/mcp-oauth-starter) — same OAuth/auth scaffolding, swapped tools.

## Tools

| Tool | What it does |
|---|---|
| `get_current_weather` | Current conditions for a city or `(lat, lon)`. |
| `get_forecast` | 5-day / 3-hour forecast for a city or `(lat, lon)`. `timesteps` trims the response (8 = next 24h). |
| `weather_summary` | Convenience: current + next-24h compact summary, designed for natural-language answers. |
| `search_locations` | Geocoding — turn an ambiguous city name into matching `(lat, lon, country, state)` candidates. |
| `reverse_geocode` | Coordinates → place names. |

All powered by OpenWeather's free 2.5 API (1,000 calls/day, 60/min) plus the 1.0 geocoding endpoint. No paid tier needed.

## Quick start (stdio in Claude Desktop, ~5 min)

1. **Get an API key.** Sign up at https://openweathermap.org/api → confirm email → grab the default key from your profile.
2. **Install:**

   ```bash
   git clone https://github.com/Masondavis03/mcp-weather.git
   cd mcp-weather
   python -m venv .venv

   # Windows:
   .venv\Scripts\activate
   # Mac/Linux:
   source .venv/bin/activate

   python -m pip install -e .
   ```

3. **Wire to Claude Desktop.** Edit `claude_desktop_config.json`:
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
   - Mac: `~/Library/Application Support/Claude/claude_desktop_config.json`

   ```json
   {
     "mcpServers": {
       "mcp-weather": {
         "command": "C:\\full\\path\\to\\mcp-weather\\.venv\\Scripts\\mcp-weather.exe",
         "env": {
           "OPENWEATHER_API_KEY": "your-key-here",
           "OPENWEATHER_UNITS": "imperial"
         }
       }
     }
   }
   ```

   (Mac/Linux: command path is `.venv/bin/mcp-weather`.)

4. **Restart Claude Desktop**, then in a new chat:
   > *"What's the weather in Denver, CO right now?"*

   Claude should call `get_current_weather` and report back.

## Quick start (Claude.ai web, ~10 min)

For remote access, this server speaks Streamable HTTP + OAuth 2.1 — exposed via Cloudflare's anonymous quick tunnel (no account required).

```bash
cp .env.example .env
# Edit .env: paste your OPENWEATHER_API_KEY + a strong MCP_LOGIN_PASSWORD

# Download cloudflared (one-time):
curl -L -o cloudflared.exe \
  https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe

# Boot it:
./start.sh                                              # Mac/Linux/Git Bash
powershell -ExecutionPolicy Bypass -File start.ps1      # Windows PowerShell
```

The launcher prints the public URL. Paste `<that-url>/mcp` into **Claude.ai → Settings → Connectors → Add custom connector**, leave OAuth Client ID/Secret blank, click **Add**, then enter your `MCP_LOGIN_PASSWORD` when the popup appears.

(See [mcp-oauth-starter's README](https://github.com/Masondavis03/mcp-oauth-starter#quickstart-b--remote-no-accounts-claudeai-web-10-minutes) for full details on the remote flow + OAuth architecture.)

## Units

Set `OPENWEATHER_UNITS` in `.env` (or in the Claude Desktop config's `env` block):

| Value | Temperature | Wind speed |
|---|---|---|
| `imperial` (default) | °F | mph |
| `metric` | °C | m/s |
| `standard` | Kelvin | m/s |

## Caching + rate limits

Responses cached in `<user_cache_dir>/mcp-weather/cache.sqlite`:

| Endpoint | TTL |
|---|---|
| Current weather | 10 min |
| 5-day forecast | 3 hours |
| Geocoding | 30 days (place coordinates rarely change) |

Outbound requests are rate-limited to 1/sec (well under OpenWeather's 60/min free-tier cap).

## Try these prompts

- *"What's the weather in Denver, CO right now?"*
- *"Will it rain in San Francisco tomorrow?"*
- *"Show me the 5-day forecast for Tokyo in metric units."*
- *"There are several cities called Springfield — find the one in Illinois and tell me the weather there."*
- *"Compare the temperature in NYC vs LA right now."*

## Tests

```bash
python -m pip install -e ".[dev]"
pytest
```

17 tests, all passing on a fresh clone.

## File map

```
src/mcp_weather/
├── server.py            stdio entry — for Claude Desktop / Code / Cursor
├── http_server.py       Streamable HTTP + OAuth entry — exposes ASGI `app`
├── tools.py             5 weather tool registrations
├── openweather.py       Async OpenWeather client (httpx + cache + ratelimit)
├── config.py            Env loading
├── cache.py             SQLite TTL cache
├── ratelimit.py         Async token bucket (outbound)
├── oauth/               OAuth 2.1 AS+RS implementation (from mcp-oauth-starter)
└── storage/             SQLite TTL store for OAuth state

start.sh / start.ps1     cloudflared + uvicorn launcher
.env.example             config template
```

## Built on

[`mcp-oauth-starter`](https://github.com/Masondavis03/mcp-oauth-starter) — the OAuth scaffolding (RFC 9728 / 8414 / 7591 / 8707, OAuth 2.1 + PKCE) is identical. This repo is what the starter looks like with a real third-party API plugged in.

## License

MIT.
