"""Enterprise MCP Server entrypoint, lifespan pooling, and ASGI security middleware."""

import argparse
import sys

import uvicorn
from starlette.responses import JSONResponse
from starlette.routing import Route

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_server.config import settings
from mcp_server.lifespan import app_lifespan
from mcp_server.middleware import BearerAuthMiddleware, RateLimitMiddleware
from mcp_server.tools import register_all_tools


def create_server() -> MCPServer:
    """Create and configure the MCP server instance with shared connection pool lifespan."""
    mcp = MCPServer(
        name=settings.server_name,
        version=settings.server_version,
        description="Production-grade async MCP Server with connection pooling, sub-5ms caching, Cloud Security, and RAG tools.",
        lifespan=app_lifespan,
    )

    @mcp.resource("system://info", name="System Info", description="Metadata and runtime specs for the MCP server")
    def get_system_info() -> str:
        return (
            f"Server: {settings.server_name} v{settings.server_version}\n"
            f"Configured Transport: {settings.transport}\n"
            f"Active Host: {settings.host}:{settings.port}\n"
            f"AWS Region: {settings.aws_region}\n"
            f"Auth Enabled: {bool(settings.api_key)}\n"
        )

    @mcp.prompt("audit_iam_policy", description="Generates a structured prompt to guide least-privilege IAM analysis")
    def prompt_audit_iam_policy(policy_json: str) -> str:
        return (
            f"Please conduct an in-depth security review of the following AWS IAM Policy.\n\n"
            f"Policy JSON:\n```json\n{policy_json}\n```\n\n"
            f"Focus on:\n"
            f"1. Overly permissive wildcards ('*', ':*')\n"
            f"2. Known privilege escalation vectors (e.g. iam:PassRole + ec2:RunInstances)\n"
            f"3. Compliance with least-privilege principles and concrete remediation steps."
        )

    register_all_tools(mcp)
    return mcp


def create_http_app(
    mcp: MCPServer,
    transport: str = "sse",
    host: str = "127.0.0.1",
    api_key: str | None = None,
    rate_limit_requests: int = 60,
    rate_limit_window_seconds: int = 60,
):
    """Build the Starlette ASGI app with health endpoint, rate limiting, and Bearer token auth."""
    if transport == "streamable-http":
        starlette_app = mcp.streamable_http_app()
    else:
        starlette_app = mcp.sse_app(host=host)

    async def health_check(_request):
        return JSONResponse({"status": "ok", "server": settings.server_name, "version": settings.server_version})

    starlette_app.routes.insert(0, Route("/health", endpoint=health_check, methods=["GET"]))

    # Wrap with pure ASGI middleware: RateLimit -> BearerAuth -> Starlette
    app = BearerAuthMiddleware(starlette_app, api_key=api_key, exempt_paths={"/health"})
    app = RateLimitMiddleware(
        app,
        max_requests=rate_limit_requests,
        window_seconds=rate_limit_window_seconds,
    )
    return app


def main() -> None:
    """Main CLI entrypoint supporting stdio, sse, and streamable-http transports."""
    parser = argparse.ArgumentParser(description=f"{settings.server_name} Runner")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=settings.transport,
        help="Transport type: 'stdio' for CLI/desktop agents, 'sse' for HTTP streaming",
    )
    parser.add_argument("--host", default=settings.host, help="Host address for SSE/HTTP transport")
    parser.add_argument("--port", type=int, default=settings.port, help="Port for SSE/HTTP transport")

    args = parser.parse_args()
    mcp = create_server()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        auth_status = "ENABLED" if settings.api_key else "DISABLED (set MCP_API_KEY in .env to enable)"
        print(
            f"Starting {args.transport.upper()} Server on http://{args.host}:{args.port} | "
            f"Auth: {auth_status} | RateLimit: {settings.rate_limit_requests}/{settings.rate_limit_window_seconds}s",
            file=sys.stderr,
        )
        app = create_http_app(
            mcp,
            transport=args.transport,
            host=args.host,
            api_key=settings.api_key,
            rate_limit_requests=settings.rate_limit_requests,
            rate_limit_window_seconds=settings.rate_limit_window_seconds,
        )
        uvicorn.run(app, host=args.host, port=args.port, log_level=settings.log_level.lower())


if __name__ == "__main__":
    main()
