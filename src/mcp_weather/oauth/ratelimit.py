"""Sliding-window rate limiter for the login endpoint.

Tracks attempts per source IP with cf-connecting-ip / x-forwarded-for awareness
so it works correctly behind Cloudflare Tunnel.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque

from starlette.requests import Request


class IPRateLimiter:
    def __init__(self, max_attempts: int, window_seconds: float) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check(self, ip: str) -> bool:
        """Returns True if the request is allowed; False if rate-limited."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        async with self._lock:
            hits = self._hits[ip]
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= self.max_attempts:
                return False
            hits.append(now)
            return True

    async def reset(self, ip: str) -> None:
        async with self._lock:
            self._hits.pop(ip, None)


def client_ip(request: Request) -> str:
    """Best-effort source IP. Honors Cloudflare + standard XFF headers."""
    # Cloudflare Tunnel sets cf-connecting-ip with the real client IP
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"
