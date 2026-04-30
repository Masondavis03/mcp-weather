"""Login page for the OAuth flow.

Shown after Claude redirects the user to /authorize. Posts back a password,
which the provider verifies before issuing an authorization code.

Branding (title / footer / sub-headline) lives in `LoginBranding` so you can
override it per-deployment without modifying this file.
"""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from mcp_weather.oauth.provider import WeatherAuthProvider
from mcp_weather.oauth.ratelimit import IPRateLimiter, client_ip


@dataclass(frozen=True)
class LoginBranding:
    title: str = "MCP Connector"
    subtitle: str = "Sign in to authorize Claude to call this server's tools."
    footer: str = "OAuth 2.1 protected"


_LOGIN_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{title} — Sign in</title>
  <style>
    body {{ font-family: ui-sans-serif, system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; min-height: 100vh; display: grid; place-items: center; margin: 0; }}
    .card {{ background: #1e293b; padding: 2rem 2.25rem; border-radius: 14px; max-width: 26rem; width: 90%; box-shadow: 0 20px 50px rgba(0,0,0,0.4); border: 1px solid #334155; }}
    h1 {{ margin: 0 0 0.25rem; font-size: 1.35rem; font-weight: 600; letter-spacing: -0.01em; }}
    .sub {{ color: #94a3b8; margin: 0 0 1.5rem; font-size: 0.92rem; line-height: 1.5; }}
    .badge {{ display: inline-block; background: #0c4a6e; color: #7dd3fc; padding: 0.15rem 0.55rem; border-radius: 999px; font-size: 0.7rem; font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; margin-bottom: 0.75rem; }}
    label {{ display: block; margin-bottom: 0.5rem; font-size: 0.88rem; color: #cbd5e1; }}
    input[type=password] {{ width: 100%; padding: 0.65rem 0.8rem; box-sizing: border-box; background: #0f172a; border: 1px solid #334155; border-radius: 8px; color: #e2e8f0; font-size: 1rem; transition: border-color 0.15s; }}
    input[type=password]:focus {{ outline: none; border-color: #38bdf8; box-shadow: 0 0 0 3px rgba(56,189,248,0.15); }}
    button {{ width: 100%; padding: 0.7rem; margin-top: 1.25rem; background: #38bdf8; color: #0f172a; border: none; border-radius: 8px; font-weight: 600; font-size: 0.95rem; cursor: pointer; transition: background 0.15s; }}
    button:hover {{ background: #0ea5e9; }}
    .err {{ background: #7f1d1d; color: #fee2e2; padding: 0.55rem 0.8rem; border-radius: 8px; margin-bottom: 1rem; font-size: 0.88rem; border: 1px solid #991b1b; }}
    .footer {{ margin-top: 1.25rem; font-size: 0.78rem; color: #64748b; text-align: center; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="badge">MCP Connector</div>
    <h1>{title}</h1>
    <p class="sub">{subtitle}</p>
    {error_html}
    <form method="POST" action="/login">
      <input type="hidden" name="state" value="{state}">
      <label for="password">Password</label>
      <input type="password" id="password" name="password" autocomplete="current-password" autofocus required>
      <button type="submit">Sign in &rarr;</button>
    </form>
    <div class="footer">{footer}</div>
  </div>
</body>
</html>
"""


def _render(state: str, error_html: str, branding: LoginBranding) -> str:
    return _LOGIN_HTML.format(
        state=state,
        error_html=error_html,
        title=branding.title,
        subtitle=branding.subtitle,
        footer=branding.footer,
    )


def make_login_handlers(
    provider: WeatherAuthProvider,
    password: str,
    rate_limiter: IPRateLimiter | None = None,
    branding: LoginBranding | None = None,
) -> tuple[
    Callable[[Request], Awaitable[Response]],
    Callable[[Request], Awaitable[Response]],
]:
    """Return (get_handler, post_handler) for the login route."""
    limiter = rate_limiter or IPRateLimiter(max_attempts=5, window_seconds=60)
    brand = branding or LoginBranding()

    async def get_login(request: Request) -> Response:
        state = request.query_params.get("state")
        if not state:
            raise HTTPException(400, "Missing state parameter")
        return HTMLResponse(_render(state, "", brand))

    async def post_login(request: Request) -> Response:
        ip = client_ip(request)
        if not await limiter.check(ip):
            return HTMLResponse(
                _render(
                    request.query_params.get("state", ""),
                    '<div class="err">Too many attempts. Wait a minute and try again.</div>',
                    brand,
                ),
                status_code=429,
                headers={"Retry-After": "60"},
            )

        form = await request.form()
        state = form.get("state")
        submitted = form.get("password")
        if not isinstance(state, str) or not state:
            raise HTTPException(400, "Missing state")
        if not isinstance(submitted, str) or not secrets.compare_digest(
            submitted, password
        ):
            return HTMLResponse(
                _render(
                    state,
                    '<div class="err">Incorrect password.</div>',
                    brand,
                ),
                status_code=401,
            )

        # Successful login — reset that IP's counter so a typo earlier doesn't lock them out
        await limiter.reset(ip)

        result = await provider.issue_authorization_code(state)
        if result is None:
            raise HTTPException(
                400,
                "Login session expired or invalid. Restart the connect flow from Claude.",
            )
        _code, redirect_url = result
        return RedirectResponse(redirect_url, status_code=303)

    return get_login, post_login
