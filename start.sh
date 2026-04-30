#!/usr/bin/env bash
# start.sh — boots the cloudflared tunnel + MCP HTTP server together
# and prints the URL you paste into Claude.ai.
#
# Usage:  ./start.sh
# Stop:   Ctrl+C  (cleans up both processes)
set -euo pipefail

cd "$(dirname "$0")"

# Load .env
if [[ -f .env ]]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi

: "${FRED_API_KEY:?FRED_API_KEY missing in .env}"
: "${MCP_LOGIN_PASSWORD:?MCP_LOGIN_PASSWORD missing in .env}"

PORT="${MCP_PORT:-8000}"

# 1. Start cloudflared in background
echo "Starting cloudflared quick tunnel..."
rm -f tunnel.log
./cloudflared.exe tunnel --url "http://localhost:${PORT}" --no-autoupdate > tunnel.log 2>&1 &
TUNNEL_PID=$!

cleanup() {
    echo ""
    echo "Stopping..."
    kill "$TUNNEL_PID" 2>/dev/null || true
    [[ -n "${SERVER_PID:-}" ]] && kill "$SERVER_PID" 2>/dev/null || true
    exit 0
}
trap cleanup INT TERM

# 2. Wait for the tunnel URL to appear in the log
echo "Waiting for tunnel URL..."
URL=""
for _ in $(seq 1 30); do
    if grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' tunnel.log > /dev/null 2>&1; then
        URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' tunnel.log | head -1)
        break
    fi
    sleep 1
done

if [[ -z "$URL" ]]; then
    echo "ERROR: cloudflared didn't print a URL after 30s. Check tunnel.log."
    tail tunnel.log
    kill "$TUNNEL_PID" 2>/dev/null || true
    exit 1
fi

# 3. Boot the MCP server with that URL as MCP_PUBLIC_URL
export MCP_PUBLIC_URL="$URL"

cat <<EOF

================================================================
  FRED + BLS MCP — Connector ready

  Connector URL (paste into Claude.ai):
      ${URL}/mcp

  Login password (when Claude redirects you to sign in):
      ${MCP_LOGIN_PASSWORD}

  Discovery (verify before adding to Claude):
      curl ${URL}/.well-known/oauth-authorization-server
      curl ${URL}/.well-known/oauth-protected-resource/mcp

  Press Ctrl+C to stop both the tunnel and the server.
================================================================

EOF

.venv/Scripts/python.exe -m uvicorn mcp_weather.http_server:app \
    --host 127.0.0.1 --port "${PORT}" --log-level info &
SERVER_PID=$!

wait "$SERVER_PID"
