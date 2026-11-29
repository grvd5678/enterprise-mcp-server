"""Shared async connection pooling and server lifespan management."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
import time
from typing import Any

import httpx
import redis.asyncio as aioredis

from mcp_server.config import settings


@dataclass
class AppContext:
    """Shared connection pools initialized once at server startup."""

    redis_pool: aioredis.ConnectionPool
    redis_client: aioredis.Redis
    http_client: httpx.AsyncClient


_shared_context: AppContext | None = None
_redis_retry_after: float = 0.0
_REDIS_BACKOFF_SECONDS: float = 15.0


def _build_context() -> AppContext:
    """Create shared async Redis connection pool and HTTPX client."""
    pool = aioredis.ConnectionPool(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password,
        decode_responses=True,
        max_connections=50,
        socket_connect_timeout=0.2,
        socket_timeout=0.5,
    )
    redis_client = aioredis.Redis(connection_pool=pool)
    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(10.0, connect=2.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
    )
    return AppContext(
        redis_pool=pool,
        redis_client=redis_client,
        http_client=http_client,
    )


def get_shared_context() -> AppContext:
    """Return the active pooled AppContext, initializing lazily if called outside lifespan."""
    global _shared_context
    if _shared_context is None:
        _shared_context = _build_context()
    return _shared_context


def is_redis_circuit_open() -> bool:
    """Return True if Redis recently failed and is in short backoff to preserve sub-5ms fallback."""
    return time.monotonic() < _redis_retry_after


def mark_redis_unavailable() -> None:
    """Open the short circuit-breaker after a Redis connection failure."""
    global _redis_retry_after
    _redis_retry_after = time.monotonic() + _REDIS_BACKOFF_SECONDS


def reset_redis_circuit() -> None:
    """Reset the Redis circuit-breaker on a successful operation."""
    global _redis_retry_after
    _redis_retry_after = 0.0


async def close_shared_context() -> None:
    """Gracefully close all pooled connections."""
    global _shared_context
    if _shared_context is not None:
        await _shared_context.redis_client.aclose()
        await _shared_context.redis_pool.disconnect()
        await _shared_context.http_client.aclose()
        _shared_context = None


@asynccontextmanager
async def app_lifespan(_server: Any) -> AsyncIterator[AppContext]:
    """FastMCP / MCPServer lifespan hook to manage startup and shutdown of shared pools."""
    global _shared_context
    _shared_context = _build_context()
    try:
        yield _shared_context
    finally:
        await close_shared_context()
