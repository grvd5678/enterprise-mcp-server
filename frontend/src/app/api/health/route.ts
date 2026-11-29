import { NextResponse } from "next/server";
import { callMcpTool, checkMcpHealth } from "@/lib/mcp-client";

export async function GET() {
  try {
    const serverHealth = await checkMcpHealth();
    const [cacheTelemetry, systemHealth] = await Promise.all([
      callMcpTool("cache_telemetry"),
      callMcpTool("get_system_health"),
    ]);

    return NextResponse.json({
      online: true,
      server: serverHealth,
      cache: cacheTelemetry.data,
      system: systemHealth.data,
    });
  } catch (error) {
    return NextResponse.json(
      {
        online: false,
        error: error instanceof Error ? error.message : "Failed to reach MCP SSE server",
      },
      { status: 503 }
    );
  }
}
