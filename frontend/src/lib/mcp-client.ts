import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { SSEClientTransport } from "@modelcontextprotocol/sdk/client/sse.js";

const MCP_SERVER_URL = (process.env.MCP_SERVER_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");
const MCP_API_KEY = process.env.MCP_API_KEY || "";

function buildAuthHeaders(): Record<string, string> {
  if (!MCP_API_KEY) return {};
  return { Authorization: `Bearer ${MCP_API_KEY}` };
}

export async function callMcpTool<T = unknown>(
  toolName: string,
  args: Record<string, unknown> = {}
): Promise<{ data: T; latencyMs: number }> {
  const start = performance.now();
  const sseUrl = new URL("/sse", MCP_SERVER_URL);
  const headers = buildAuthHeaders();

  const transport = new SSEClientTransport(sseUrl, {
    requestInit: { headers },
    eventSourceInit: {
      // Custom fetch for EventSource auth headers in Node.js
      fetch: (input, init) =>
        fetch(input, {
          ...init,
          headers: {
            ...(init?.headers as Record<string, string> | undefined),
            ...headers,
          },
        }),
    },
  });

  const client = new Client(
    { name: "enterprise-mcp-nextjs-ui", version: "0.2.0" },
    { capabilities: {} }
  );

  try {
    await client.connect(transport);
    const response = await client.callTool({
      name: toolName,
      arguments: args,
    });

    const latencyMs = Math.round((performance.now() - start) * 100) / 100;

    // FastMCP / MCPServer returns structuredContent or JSON inside content[0].text
    if (response.structuredContent) {
      return { data: response.structuredContent as T, latencyMs };
    }

    const textItem = Array.isArray(response.content)
      ? response.content.find((c) => c.type === "text")
      : undefined;

    if (textItem && "text" in textItem && typeof textItem.text === "string") {
      try {
        return { data: JSON.parse(textItem.text) as T, latencyMs };
      } catch {
        return { data: textItem.text as unknown as T, latencyMs };
      }
    }

    return { data: response as unknown as T, latencyMs };
  } finally {
    await client.close().catch(() => {});
  }
}

export async function checkMcpHealth() {
  const healthRes = await fetch(`${MCP_SERVER_URL}/health`, {
    headers: buildAuthHeaders(),
    cache: "no-store",
    signal: AbortSignal.timeout(15000),
  });
  if (!healthRes.ok) {
    throw new Error(`MCP health returned ${healthRes.status}`);
  }
  return healthRes.json();
}
