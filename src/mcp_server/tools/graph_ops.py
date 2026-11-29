"""Async Graph Operations, FalkorDB Cypher execution, and Cached Blast-Radius Analysis tools."""

import asyncio
import time
from typing import Any
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_server.config import settings
from mcp_server.lifespan import is_redis_circuit_open, mark_redis_unavailable, reset_redis_circuit
from mcp_server.tools.cache_ops import cached_model_call

DEFAULT_TOPOLOGY: dict[str, list[dict[str, str]]] = {
    "api-gateway": [
        {"target": "auth-service", "type": "SYNC_REST"},
        {"target": "order-service", "type": "SYNC_REST"},
        {"target": "payment-service", "type": "SYNC_REST"},
    ],
    "auth-service": [
        {"target": "postgres-users-db", "type": "DATABASE_READ_WRITE"},
        {"target": "redis-session-cache", "type": "CACHE_READ"},
    ],
    "order-service": [
        {"target": "postgres-orders-db", "type": "DATABASE_READ_WRITE"},
        {"target": "payment-service", "type": "SYNC_REST"},
        {"target": "inventory-service", "type": "SYNC_REST"},
        {"target": "kafka-events", "type": "ASYNC_PRODUCE"},
    ],
    "payment-service": [
        {"target": "stripe-external-api", "type": "EXTERNAL_API"},
        {"target": "postgres-orders-db", "type": "DATABASE_READ_WRITE"},
        {"target": "redis-session-cache", "type": "CACHE_WRITE"},
    ],
    "inventory-service": [
        {"target": "postgres-inventory-db", "type": "DATABASE_READ_WRITE"},
        {"target": "redis-session-cache", "type": "CACHE_READ"},
    ],
    "notification-worker": [
        {"target": "kafka-events", "type": "ASYNC_CONSUME"},
        {"target": "email-smtp", "type": "EXTERNAL_API"},
    ],
}


class BlastRadiusResult(BaseModel):
    """Outage blast radius calculation for a degraded or failed service."""

    failed_service: str = Field(description="The primary degraded or failed microservice.")
    severity_tier: str = Field(description="Outage severity tier: 'P0 - CRITICAL', 'P1 - HIGH', 'P2 - MEDIUM'.")
    direct_dependents: list[str] = Field(description="Services directly calling or relying on the failed component.")
    transitive_dependents: list[str] = Field(description="Services indirectly impacted across multi-hop paths.")
    total_impacted_services: int = Field(description="Total count of impacted systems.")
    critical_path_bottlenecks: list[str] = Field(description="Shared dependencies that amplify the failure.")
    autonomous_tasks: list[str] = Field(description="Automated mitigation steps generated for responders.")
    execution_time_ms: float = Field(description="Graph traversal calculation time in milliseconds.")
    cached: bool = Field(default=False, description="True if served from the sub-5ms cache-aside layer.")


class CypherQueryResult(BaseModel):
    """Result of a Cypher query execution against the property graph."""

    query: str = Field(description="Executed Cypher query string.")
    graph_name: str = Field(description="Target graph name.")
    nodes_returned: int = Field(description="Number of nodes returned or matched.")
    records: list[dict[str, Any]] = Field(description="Tabular query result records.")
    execution_time_ms: float = Field(description="Query runtime latency in milliseconds.")
    engine: str = Field(description="'FalkorDB-Live' if connected or 'NexusGraph-Simulated' fallback.")


async def _compute_blast_radius_uncached(failed_service: str, max_depth: int) -> BlastRadiusResult:
    """Compute multi-hop upstream dependency blast radius."""
    start_time = time.perf_counter()

    reverse_deps: dict[str, list[str]] = {}
    for src, targets in DEFAULT_TOPOLOGY.items():
        for t in targets:
            dest = t["target"]
            reverse_deps.setdefault(dest, []).append(src)

    visited: set[str] = set()
    queue: list[tuple[str, int]] = [(failed_service, 0)]
    direct_deps: list[str] = []
    transitive_deps: list[str] = []

    while queue:
        curr, depth = queue.pop(0)
        if depth >= max_depth:
            continue

        for upstream in reverse_deps.get(curr, []):
            if upstream not in visited and upstream != failed_service:
                visited.add(upstream)
                if depth == 0:
                    direct_deps.append(upstream)
                else:
                    transitive_deps.append(upstream)
                queue.append((upstream, depth + 1))

    total_impacted = len(direct_deps) + len(transitive_deps)
    severity = "P2 - MEDIUM"
    if "api-gateway" in direct_deps or "api-gateway" in transitive_deps:
        severity = "P0 - CRITICAL (Customer Facing Outage)"
    elif total_impacted >= 3:
        severity = "P1 - HIGH"

    bottlenecks: list[str] = []
    if failed_service in ("auth-service", "postgres-users-db", "payment-service", "redis-session-cache"):
        bottlenecks.append(f"Single point of failure: '{failed_service}' is on the critical transaction path.")

    tasks = [
        f"Activate circuit breaker on upstream callers of '{failed_service}' (e.g. {direct_deps[:2]}).",
        f"Route degraded fallback responses around '{failed_service}' to protect API Gateway SLA.",
        f"Trigger automated health check on {len(visited)} affected downstream/upstream nodes.",
    ]

    elapsed = (time.perf_counter() - start_time) * 1000.0

    return BlastRadiusResult(
        failed_service=failed_service,
        severity_tier=severity,
        direct_dependents=direct_deps,
        transitive_dependents=transitive_deps,
        total_impacted_services=total_impacted,
        critical_path_bottlenecks=bottlenecks or ["Standard redundant path."],
        autonomous_tasks=tasks,
        execution_time_ms=round(elapsed, 3),
    )


async def compute_outage_blast_radius(failed_service: str, max_depth: int = 4) -> BlastRadiusResult:
    """Calculates multi-hop outage blast radius with transparent sub-5ms cache-aside."""
    cache_key = f"blast:{failed_service}:{max_depth}"
    result, is_cached = await cached_model_call(
        cache_key=cache_key,
        model_cls=BlastRadiusResult,
        compute_fn=lambda: _compute_blast_radius_uncached(failed_service, max_depth),
    )
    result.cached = is_cached
    return result


def _execute_falkordb_sync(query: str, graph_name: str) -> CypherQueryResult:
    """Execute Cypher query against live FalkorDB."""
    from falkordb import FalkorDB

    start_time = time.perf_counter()
    db = FalkorDB(
        host=settings.redis_host,
        port=settings.redis_port,
        password=settings.redis_password,
    )
    graph = db.select_graph(graph_name)
    res = graph.query(query)
    elapsed = (time.perf_counter() - start_time) * 1000.0
    records = [dict(zip(res.header, row)) for row in res.result_set] if res.header else []
    return CypherQueryResult(
        query=query,
        graph_name=graph_name,
        nodes_returned=len(records),
        records=records,
        execution_time_ms=round(elapsed, 3),
        engine="FalkorDB-Live",
    )


async def execute_cypher_query(query: str, graph_name: str = "nexus_graph") -> CypherQueryResult:
    """Executes a Cypher query against FalkorDB asynchronously or falls back to the in-memory architecture graph."""
    start_time = time.perf_counter()

    if not is_redis_circuit_open():
        try:
            res = await asyncio.to_thread(_execute_falkordb_sync, query, graph_name)
            reset_redis_circuit()
            return res
        except Exception:
            mark_redis_unavailable()

    elapsed = (time.perf_counter() - start_time) * 1000.0
    records: list[dict[str, Any]] = []
    q_lower = query.lower()
    if "service" in q_lower or "depends_on" in q_lower or "match" in q_lower:
        for src, targets in DEFAULT_TOPOLOGY.items():
            for t in targets:
                records.append({
                    "source": src,
                    "relationship": t["type"],
                    "target": t["target"],
                })

    return CypherQueryResult(
        query=query,
        graph_name=graph_name,
        nodes_returned=len(records),
        records=records[:25],
        execution_time_ms=round(elapsed, 3),
        engine="NexusGraph-Simulated",
    )


def register_graph_tools(mcp: MCPServer) -> None:
    """Register FalkorDB and graph traversal tools."""
    mcp.tool(
        name="compute_outage_blast_radius",
        description="Calculates multi-hop outage blast radius, direct/transitive dependent microservices, and auto-generated mitigation tasks (with sub-5ms caching).",
    )(compute_outage_blast_radius)

    mcp.tool(
        name="execute_cypher_query",
        description="Executes Cypher queries against FalkorDB / NexusGraph to inspect dependency relationships and topology bottlenecks.",
    )(execute_cypher_query)
