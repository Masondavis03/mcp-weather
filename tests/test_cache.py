import time
from pathlib import Path

from mcp_weather.cache import Cache


def test_cache_roundtrip(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "c.sqlite")
    cache.set("k", {"x": 1}, ttl_seconds=60)
    assert cache.get("k") == {"x": 1}


def test_cache_expiry(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "c.sqlite")
    cache.set("k", "v", ttl_seconds=0.01)
    time.sleep(0.05)
    assert cache.get("k") is None


def test_cache_missing(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "c.sqlite")
    assert cache.get("nope") is None


def test_cache_overwrite(tmp_path: Path) -> None:
    cache = Cache(tmp_path / "c.sqlite")
    cache.set("k", 1, ttl_seconds=60)
    cache.set("k", 2, ttl_seconds=60)
    assert cache.get("k") == 2
