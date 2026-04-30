# start.ps1 - boots the cloudflared tunnel + MCP HTTP server together
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File start.ps1
# Stop:
#   Ctrl+C  (cleans up both processes)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# --- Load .env ---
if (Test-Path .env) {
    Get-Content .env | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            $name = $matches[1].Trim()
            $value = $matches[2].Trim().Trim('"').Trim("'")
            Set-Item -Path "Env:$name" -Value $value
        }
    }
}

if (-not $env:FRED_API_KEY) {
    Write-Host "ERROR: FRED_API_KEY is missing in .env" -ForegroundColor Red
    exit 1
}
if (-not $env:MCP_LOGIN_PASSWORD) {
    Write-Host "ERROR: MCP_LOGIN_PASSWORD is missing in .env" -ForegroundColor Red
    exit 1
}

$port = if ($env:MCP_PORT) { $env:MCP_PORT } else { "8000" }

# --- Clean previous logs ---
Remove-Item -Path "tunnel.log","tunnel.err.log" -ErrorAction SilentlyContinue

# --- 1. Start cloudflared in the background ---
Write-Host "Starting cloudflared quick tunnel..." -ForegroundColor Cyan
$tunnel = Start-Process `
    -FilePath "$PSScriptRoot\cloudflared.exe" `
    -ArgumentList "tunnel","--url","http://localhost:$port","--no-autoupdate" `
    -RedirectStandardOutput "$PSScriptRoot\tunnel.log" `
    -RedirectStandardError "$PSScriptRoot\tunnel.err.log" `
    -WindowStyle Hidden `
    -PassThru

# --- 2. Wait for the tunnel URL to appear in either log ---
Write-Host "Waiting for tunnel URL..." -ForegroundColor Cyan
$url = $null
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    foreach ($file in @("tunnel.log","tunnel.err.log")) {
        if (Test-Path $file) {
            $content = Get-Content $file -Raw -ErrorAction SilentlyContinue
            if ($content -and $content -match 'https://[a-z0-9-]+\.trycloudflare\.com') {
                $url = $matches[0]
                break
            }
        }
    }
    if ($url) { break }
}

if (-not $url) {
    Write-Host "ERROR: cloudflared did not print a URL after 30s." -ForegroundColor Red
    Write-Host "Tail of tunnel.err.log:" -ForegroundColor Yellow
    if (Test-Path "tunnel.err.log") { Get-Content "tunnel.err.log" -Tail 20 }
    Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
    exit 1
}

# --- 3. Boot the MCP server with that URL as MCP_PUBLIC_URL ---
$env:MCP_PUBLIC_URL = $url

Write-Host ""
Write-Host "================================================================" -ForegroundColor Green
Write-Host "  FRED + BLS MCP - Connector ready" -ForegroundColor Green
Write-Host ""
Write-Host "  Connector URL (paste into Claude.ai):" -ForegroundColor White
Write-Host "      $url/mcp" -ForegroundColor Yellow
Write-Host ""
Write-Host "  Login password (when Claude redirects you to sign in):" -ForegroundColor White
Write-Host "      $($env:MCP_LOGIN_PASSWORD)" -ForegroundColor Yellow
Write-Host ""
Write-Host "  Press Ctrl+C to stop both the tunnel and the server." -ForegroundColor White
Write-Host "================================================================" -ForegroundColor Green
Write-Host ""

# Cleanup whether uvicorn exits cleanly or via Ctrl+C
try {
    & "$PSScriptRoot\.venv\Scripts\python.exe" -m uvicorn mcp_weather.http_server:app `
        --host 127.0.0.1 --port $port --log-level info
} finally {
    Write-Host "`nStopping cloudflared tunnel..." -ForegroundColor Cyan
    Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
}
