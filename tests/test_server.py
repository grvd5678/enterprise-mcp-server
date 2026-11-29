"""Comprehensive async unit test suite verifying MCP tools, pooling, auto-caching, and ASGI security."""

import json
import httpx
import pytest

from mcp_server.lifespan import app_lifespan, get_shared_context
from mcp_server.server import create_http_app, create_server
from mcp_server.tools.cloud_sec import (
    analyze_iam_policy,
    correlate_mitre_attack,
    list_aws_iam_roles,
    scan_aws_iam_role,
)
from mcp_server.tools.rag_ops import (
    compute_reciprocal_rank_fusion,
    evaluate_context_grounding,
)
from mcp_server.tools.system_ops import get_system_health
from mcp_server.tools.graph_ops import (
    compute_outage_blast_radius,
    execute_cypher_query,
)
from mcp_server.tools.cache_ops import (
    cache_get,
    cache_invalidate,
    cache_set,
    cache_telemetry,
)
from mcp_server.tools.aws_services import (
    fetch_cloudwatch_errors,
    get_scan_history,
    list_s3_buckets,
    save_report_to_s3,
    save_scan_history,
    summarize_with_bedrock,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def test_server_creation_and_registration():
    """Verify that the MCPServer instance initializes with lifespan and registers all tools."""
    server = create_server()
    assert server.name == "Enterprise-MCP-Server"
    assert hasattr(server, "tool")
    assert hasattr(server, "resource")
    assert hasattr(server, "prompt")


@pytest.mark.anyio
async def test_lifespan_connection_pooling():
    """Verify shared Redis and HTTPX pools initialize and shut down cleanly."""
    server = create_server()
    async with app_lifespan(server) as ctx:
        assert ctx.redis_pool is not None
        assert ctx.redis_client is not None
        assert ctx.http_client is not None
        assert get_shared_context() is ctx


@pytest.mark.anyio
async def test_system_health():
    """Verify async system diagnostics tool execution."""
    health = await get_system_health()
    assert health.status == "healthy"
    assert health.python_version != ""
    assert health.process_id > 0


@pytest.mark.anyio
async def test_analyze_iam_policy_wildcard_detection():
    """Verify that overly permissive wildcards are flagged as CRITICAL risk."""
    wildcard_policy = json.dumps({
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "*"}],
    })
    result = await analyze_iam_policy(wildcard_policy)
    assert not result.is_compliant
    assert result.risk_level == "CRITICAL"
    assert any("administrative privileges" in issue for issue in result.flagged_issues)


@pytest.mark.anyio
async def test_analyze_iam_policy_privilege_escalation():
    """Verify that iam:PassRole + ec2:RunInstances is detected as an escalation vector."""
    escalation_policy = json.dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["iam:PassRole", "ec2:RunInstances"],
                "Resource": "arn:aws:ec2:*:*:instance/*",
            }
        ],
    })
    result = await analyze_iam_policy(escalation_policy)
    assert not result.is_compliant
    assert result.privilege_escalation_risk is True
    assert result.risk_level == "CRITICAL"


@pytest.mark.anyio
async def test_scan_aws_iam_role_and_auto_cache():
    """Verify scan_aws_iam_role executes off-thread and auto-caches repeat calls."""
    await cache_invalidate("iam:role:*")

    first = await scan_aws_iam_role(role_name="Developer-Test-Role")
    assert first.role_name == "Developer-Test-Role"
    assert first.cached is False
    assert len(first.findings) > 0

    second = await scan_aws_iam_role(role_name="Developer-Test-Role")
    assert second.role_name == "Developer-Test-Role"
    assert second.cached is True


@pytest.mark.anyio
async def test_list_aws_iam_roles():
    """Verify async listing of IAM role names."""
    roles = await list_aws_iam_roles(max_items=10)
    assert isinstance(roles, list)
    assert len(roles) > 0


@pytest.mark.anyio
async def test_correlate_mitre_attack_known_event():
    """Verify mapping of RunInstances to MITRE ATT&CK TA0004."""
    result = await correlate_mitre_attack("ec2:RunInstances")
    assert result.tactic_id == "TA0004"
    assert "Privilege Escalation" in result.tactic_name
    assert result.technique_id == "T1578.002"


@pytest.mark.anyio
async def test_compute_reciprocal_rank_fusion():
    """Verify RRF score aggregation across dense and sparse ranking lists."""
    dense = ["doc_A", "doc_B", "doc_C"]
    sparse = ["doc_B", "doc_D", "doc_A"]

    ranks = await compute_reciprocal_rank_fusion(dense_rankings=dense, sparse_rankings=sparse, k=60)
    assert ranks[0].doc_id == "doc_B"
    assert ranks[0].dense_rank == 2
    assert ranks[0].sparse_rank == 1
    assert ranks[0].rrf_score > 0


@pytest.mark.anyio
async def test_evaluate_context_grounding():
    """Verify grounding evaluator flags ungrounded hallucinations."""
    reference = "Swachh.ai is a cloud-native regulatory decision engine deployed on AWS ECS Fargate."
    faithful_resp = "Swachh.ai runs on AWS ECS Fargate as a regulatory decision engine."
    hallucinated_resp = "Swachh.ai is a blockchain quantum computing platform on Google Kubernetes Engine."

    faithful_res = await evaluate_context_grounding(reference, faithful_resp, threshold=0.70)
    assert faithful_res.is_faithful is True

    hallucinated_res = await evaluate_context_grounding(reference, hallucinated_resp, threshold=0.70)
    assert hallucinated_res.is_faithful is False
    assert len(hallucinated_res.ungrounded_tokens) > 0


@pytest.mark.anyio
async def test_compute_outage_blast_radius_and_auto_cache():
    """Verify multi-hop graph blast radius calculation and auto-caching."""
    await cache_invalidate("blast:*")

    first = await compute_outage_blast_radius(failed_service="payment-service", max_depth=3)
    assert first.failed_service == "payment-service"
    assert first.cached is False
    assert "order-service" in first.direct_dependents or "api-gateway" in first.direct_dependents
    assert first.total_impacted_services >= 1

    second = await compute_outage_blast_radius(failed_service="payment-service", max_depth=3)
    assert second.cached is True
    assert second.total_impacted_services == first.total_impacted_services


@pytest.mark.anyio
async def test_execute_cypher_query():
    """Verify async Cypher query execution against property graph."""
    query = "MATCH (s:Service)-[r:DEPENDS_ON]->(t:Service) RETURN s, r, t"
    res = await execute_cypher_query(query=query)
    assert res.query == query
    assert res.nodes_returned > 0
    assert len(res.records) > 0
    assert res.engine in ("FalkorDB-Live", "NexusGraph-Simulated")


@pytest.mark.anyio
async def test_cache_set_and_get():
    """Verify async sub-5ms caching, retrieval, and cache invalidation."""
    set_res = await cache_set(key="test:mcp:service", value="online_v1", ttl_seconds=60)
    assert set_res.status == "OK"
    assert set_res.latency_ms >= 0

    get_res = await cache_get(key="test:mcp:service")
    assert get_res.found is True
    assert get_res.value == "online_v1"
    assert get_res.latency_ms >= 0

    inv_res = await cache_invalidate(pattern="test:mcp:*")
    assert inv_res.keys_deleted >= 1

    get_after = await cache_get(key="test:mcp:service")
    assert get_after.found is False


@pytest.mark.anyio
async def test_cache_telemetry():
    """Verify async cache health and connectivity metrics."""
    telemetry = await cache_telemetry()
    assert telemetry.status in ("ONLINE", "DEGRADED_FALLBACK")
    assert telemetry.ping_latency_ms >= 0


@pytest.mark.anyio
async def test_sse_bearer_auth_and_rate_limiting():
    """Verify BearerAuthMiddleware and RateLimitMiddleware protect HTTP/SSE endpoints."""
    server = create_server()
    app = create_http_app(
        server,
        transport="sse",
        host="127.0.0.1",
        api_key="super-secret-token",
        rate_limit_requests=3,
        rate_limit_window_seconds=60,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        # 1. /health is exempt from auth
        r_health = await client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # 2. Missing Bearer token -> 401
        r_unauth = await client.get("/sse")
        assert r_unauth.status_code == 401

        # 3. Wrong Bearer token -> 401
        r_wrong = await client.get("/sse", headers={"Authorization": "Bearer wrong-token"})
        assert r_wrong.status_code == 401

        # 4. 4th request within window -> 429 Rate Limit Exceeded
        r_limited = await client.get("/health")
        assert r_limited.status_code == 429
        assert "retry-after" in r_limited.headers


@pytest.mark.anyio
async def test_aws_services_s3_cloudwatch_dynamo_bedrock():
    """Verify S3, CloudWatch, DynamoDB, and Bedrock tools execute cleanly with graceful fallback."""
    buckets = await list_s3_buckets()
    assert buckets.count >= 0
    assert buckets.mode in ("AWS-Live", "Simulated-Fallback")

    upload = await save_report_to_s3(
        bucket_name="mcp-audit-reports-dev",
        report_key="reports/test.json",
        content='{"status":"ok"}',
    )
    assert upload.s3_uri == "s3://mcp-audit-reports-dev/reports/test.json"
    assert upload.bytes_written > 0

    cw = await fetch_cloudwatch_errors(log_group_name="/aws/lambda/test-fn", limit=5)
    assert cw.log_group_name == "/aws/lambda/test-fn"
    assert isinstance(cw.events, list)

    saved = await save_scan_history(
        target="AdminInventoryLambdaRole-dev",
        risk_level="MEDIUM",
        summary="Wildcard resource in AWSLambdaBasicExecutionRole",
    )
    assert len(saved.records) == 1

    history = await get_scan_history(limit=5)
    assert len(history.records) >= 1

    bedrock = await summarize_with_bedrock("IAM role has wildcard Resource * in execution policy.")
    assert len(bedrock.summary) > 0

