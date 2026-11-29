"""Tool registration module for FastMCP / MCPServer."""

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

from mcp_server.tools.system_ops import register_system_tools
from mcp_server.tools.cloud_sec import register_cloud_sec_tools
from mcp_server.tools.rag_ops import register_rag_tools
from mcp_server.tools.graph_ops import register_graph_tools
from mcp_server.tools.cache_ops import register_cache_tools
from mcp_server.tools.aws_services import register_aws_services_tools


def register_all_tools(mcp: MCPServer) -> None:
    """Register all modular domain tools onto the server instance."""
    register_system_tools(mcp)
    register_cloud_sec_tools(mcp)
    register_rag_tools(mcp)
    register_graph_tools(mcp)
    register_cache_tools(mcp)
    register_aws_services_tools(mcp)
