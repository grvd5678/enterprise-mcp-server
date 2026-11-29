"""Core system diagnostics and telemetry tools."""

import os
import platform
import sys
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer


class SystemHealthOutput(BaseModel):
    """System health and runtime environment diagnostics."""

    status: str = Field(description="Operational status, e.g., 'healthy'")
    os: str = Field(description="Operating system details")
    platform: str = Field(description="Platform release details")
    python_version: str = Field(description="Active Python runtime version")
    process_id: int = Field(description="Current server process ID")
    working_directory: str = Field(description="Current working directory")


async def get_system_health() -> SystemHealthOutput:
    """Inspects the runtime environment, Python platform, OS metadata, and server health status."""
    return SystemHealthOutput(
        status="healthy",
        os=os.name,
        platform=f"{platform.system()} {platform.release()} ({platform.machine()})",
        python_version=sys.version.split()[0],
        process_id=os.getpid(),
        working_directory=os.getcwd(),
    )


def register_system_tools(mcp: MCPServer) -> None:
    """Register system and health monitoring tools."""
    mcp.tool(
        name="get_system_health",
        description="Inspects the runtime environment, Python platform, OS metadata, and server health status.",
    )(get_system_health)
