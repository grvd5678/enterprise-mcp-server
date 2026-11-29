import { NextRequest, NextResponse } from "next/server";
import { callMcpTool } from "@/lib/mcp-client";

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const { tool, args } = body as { tool?: string; args?: Record<string, unknown> };

    if (!tool || typeof tool !== "string") {
      return NextResponse.json({ error: "Missing 'tool' name." }, { status: 400 });
    }

    const { data, latencyMs } = await callMcpTool(tool, args || {});
    return NextResponse.json({ ok: true, tool, data, latencyMs });
  } catch (error) {
    const message = error instanceof Error ? error.message : "MCP tool call failed";
    return NextResponse.json({ ok: false, error: message }, { status: 502 });
  }
}
