"""Async Redis 7 Cache-Aside, connection-pooled caching, and invalidation tools."""

from collections.abc import Awaitable, Callable
import time
from typing import TypeVar
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_server.config import settings
from mcp_server.lifespan import (
    get_shared_context,
    is_redis_circuit_open,
    mark_redis_unavailable,
    reset_redis_circuit,
)

TModel = TypeVar("TModel", bound=BaseModel)

# In-memory high-speed cache fallback when local Redis 7 daemon is not running
_MEMORY_CACHE: dict[str, tuple[str, float | None]] = {}


class CacheSetResult(BaseModel):
    """Result of setting a key in Redis cache."""

    key: str = Field(description="Cached key.")
    status: str = Field(description="'OK' or status message.")
    ttl_seconds: int = Field(description="Configured Time-To-Live in seconds.")
    latency_ms: float = Field(description="Write latency in milliseconds.")
    backend: str = Field(description="'Redis-7-AsyncPool' or 'MemoryCache-Fallback'.")


class CacheGetResult(BaseModel):
    """Result of querying the cache layer."""

    key: str = Field(description="Queried key.")
    found: bool = Field(description="True if key was found and not expired.")
    value: str | None = Field(default=None, description="Cached payload or None.")
    latency_ms: float = Field(description="Read latency in milliseconds (typically sub-5ms).")
    backend: str = Field(description="'Redis-7-AsyncPool' or 'MemoryCache-Fallback'.")


class CacheInvalidateResult(BaseModel):
    """Result of invalidating cached keys."""

    pattern: str = Field(description="Invalidation pattern, e.g. 'iam:*'.")
    keys_deleted: int = Field(description="Count of removed keys.")
    latency_ms: float = Field(description="Operation latency in milliseconds.")


class CacheTelemetryResult(BaseModel):
    """Health, latency, and hit-rate telemetry for the cache layer."""

    status: str = Field(description="'ONLINE' or 'DEGRADED_FALLBACK'.")
    backend: str = Field(description="Active backend provider.")
    host: str = Field(description="Configured Redis host.")
    port: int = Field(description="Configured Redis port.")
    ping_latency_ms: float = Field(description="Round-trip ping time in milliseconds.")
    total_keys: int = Field(description="Estimated keys currently in cache.")


async def cache_set(key: str, value: str, ttl_seconds: int = 300) -> CacheSetResult:
    """Stores a key-value pair in Redis 7 using the shared async connection pool."""
    start = time.perf_counter()
    if not is_redis_circuit_open():
        try:
            r = get_shared_context().redis_client
            await r.set(key, value, ex=ttl_seconds)
            reset_redis_circuit()
            latency = (time.perf_counter() - start) * 1000.0
            return CacheSetResult(
                key=key,
                status="OK",
                ttl_seconds=ttl_seconds,
                latency_ms=round(latency, 3),
                backend="Redis-7-AsyncPool",
            )
        except Exception:
            mark_redis_unavailable()

    expire_at = time.time() + ttl_seconds if ttl_seconds > 0 else None
    _MEMORY_CACHE[key] = (value, expire_at)
    latency = (time.perf_counter() - start) * 1000.0
    return CacheSetResult(
        key=key,
        status="OK",
        ttl_seconds=ttl_seconds,
        latency_ms=round(latency, 3),
        backend="MemoryCache-Fallback",
    )


async def cache_get(key: str) -> CacheGetResult:
    """Retrieves a cached value asynchronously with sub-5ms read latency."""
    start = time.perf_counter()
    if not is_redis_circuit_open():
        try:
            r = get_shared_context().redis_client
            val = await r.get(key)
            reset_redis_circuit()
            latency = (time.perf_counter() - start) * 1000.0
            return CacheGetResult(
                key=key,
                found=val is not None,
                value=val,
                latency_ms=round(latency, 3),
                backend="Redis-7-AsyncPool",
            )
        except Exception:
            mark_redis_unavailable()

    latency = (time.perf_counter() - start) * 1000.0
    if key in _MEMORY_CACHE:
        val, exp = _MEMORY_CACHE[key]
        if exp is not None and time.time() > exp:
            del _MEMORY_CACHE[key]
            return CacheGetResult(
                key=key,
                found=False,
                value=None,
                latency_ms=round(latency, 3),
                backend="MemoryCache-Fallback",
            )
        return CacheGetResult(
            key=key,
            found=True,
            value=val,
            latency_ms=round(latency, 3),
            backend="MemoryCache-Fallback",
        )

    return CacheGetResult(
        key=key,
        found=False,
        value=None,
        latency_ms=round(latency, 3),
        backend="MemoryCache-Fallback",
    )


async def cache_invalidate(pattern: str) -> CacheInvalidateResult:
    """Invalidates keys matching a pattern (e.g., 'iam:*', 'blast:*')."""
    start = time.perf_counter()
    deleted = 0
    if not is_redis_circuit_open():
        try:
            r = get_shared_context().redis_client
            keys = await r.keys(pattern)
            if keys:
                deleted = await r.delete(*keys)
            reset_redis_circuit()
            latency = (time.perf_counter() - start) * 1000.0
            return CacheInvalidateResult(
                pattern=pattern, keys_deleted=deleted, latency_ms=round(latency, 3)
            )
        except Exception:
            mark_redis_unavailable()

    prefix = pattern.rstrip("*")
    to_del = [k for k in _MEMORY_CACHE if k.startswith(prefix)]
    for k in to_del:
        del _MEMORY_CACHE[k]
    latency = (time.perf_counter() - start) * 1000.0
    return CacheInvalidateResult(
        pattern=pattern, keys_deleted=len(to_del), latency_ms=round(latency, 3)
    )


async def cache_telemetry() -> CacheTelemetryResult:
    """Measures Redis async pool ping latency and cache statistics."""
    start = time.perf_counter()
    try:
        r = get_shared_context().redis_client
        await r.ping()
        reset_redis_circuit()
        latency = (time.perf_counter() - start) * 1000.0
        info = await r.info()
        total_keys = sum(info.get(f"db{i}", {}).get("keys", 0) for i in range(16))
        return CacheTelemetryResult(
            status="ONLINE",
            backend="Redis-7-AsyncPool",
            host=settings.redis_host,
            port=settings.redis_port,
            ping_latency_ms=round(latency, 3),
            total_keys=total_keys,
        )
    except Exception:
        mark_redis_unavailable()
        latency = (time.perf_counter() - start) * 1000.0
        return CacheTelemetryResult(
            status="DEGRADED_FALLBACK",
            backend="MemoryCache-Fallback",
            host=settings.redis_host,
            port=settings.redis_port,
            ping_latency_ms=round(latency, 3),
            total_keys=len(_MEMORY_CACHE),
        )


async def cached_model_call(
    cache_key: str,
    model_cls: type[TModel],
    compute_fn: Callable[[], Awaitable[TModel]],
    ttl_seconds: int | None = None,
) -> tuple[TModel, bool]:
    """Transparent cache-aside helper for Pydantic tool responses."""
    ttl = ttl_seconds if ttl_seconds is not None else settings.cache_ttl_seconds
    cached = await cache_get(cache_key)
    if cached.found and cached.value is not None:
        return model_cls.model_validate_json(cached.value), True

    result = await compute_fn()
    await cache_set(cache_key, result.model_dump_json(), ttl_seconds=ttl)
    return result, False


def register_cache_tools(mcp: MCPServer) -> None:
    """Register Redis 7 cache tools."""
    mcp.tool(
        name="cache_set",
        description="Stores an arbitrary payload in Redis 7 cache with a configurable TTL in seconds.",
    )(cache_set)

    mcp.tool(
        name="cache_get",
        description="Retrieves a cached value by key, returning sub-5ms read latency metrics.",
    )(cache_get)

    mcp.tool(
        name="cache_invalidate",
        description="Deletes cached keys matching a namespace or wildcard pattern (e.g., 'iam:*').",
    )(cache_invalidate)

    mcp.tool(
        name="cache_telemetry",
        description="Inspects cache connectivity, ping latency, and total key count.",
    )(cache_telemetry)
