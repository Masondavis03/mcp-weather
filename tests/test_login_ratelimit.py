import pytest

from mcp_weather.oauth.ratelimit import IPRateLimiter


@pytest.mark.asyncio
async def test_rate_limiter_allows_under_threshold() -> None:
    limiter = IPRateLimiter(max_attempts=5, window_seconds=60)
    for _ in range(5):
        assert await limiter.check("1.1.1.1") is True


@pytest.mark.asyncio
async def test_rate_limiter_blocks_over_threshold() -> None:
    limiter = IPRateLimiter(max_attempts=5, window_seconds=60)
    for _ in range(5):
        await limiter.check("1.1.1.1")
    assert await limiter.check("1.1.1.1") is False


@pytest.mark.asyncio
async def test_rate_limiter_isolates_ips() -> None:
    limiter = IPRateLimiter(max_attempts=2, window_seconds=60)
    await limiter.check("1.1.1.1")
    await limiter.check("1.1.1.1")
    assert await limiter.check("1.1.1.1") is False
    assert await limiter.check("2.2.2.2") is True


@pytest.mark.asyncio
async def test_rate_limiter_reset() -> None:
    limiter = IPRateLimiter(max_attempts=2, window_seconds=60)
    await limiter.check("1.1.1.1")
    await limiter.check("1.1.1.1")
    assert await limiter.check("1.1.1.1") is False
    await limiter.reset("1.1.1.1")
    assert await limiter.check("1.1.1.1") is True
