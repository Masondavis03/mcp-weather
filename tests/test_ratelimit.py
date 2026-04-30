import asyncio
import time

import pytest

from mcp_weather.ratelimit import TokenBucket


@pytest.mark.asyncio
async def test_token_bucket_burst() -> None:
    bucket = TokenBucket(capacity=5, refill_per_sec=1000)
    start = time.monotonic()
    for _ in range(5):
        await bucket.acquire()
    elapsed = time.monotonic() - start
    assert elapsed < 0.1


@pytest.mark.asyncio
async def test_token_bucket_throttles() -> None:
    bucket = TokenBucket(capacity=2, refill_per_sec=20)
    start = time.monotonic()
    for _ in range(5):
        await bucket.acquire()
    elapsed = time.monotonic() - start
    # 2 free, 3 require waits at 20/sec ≈ 0.15s minimum
    assert elapsed >= 0.12
