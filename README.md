# Enterprise FastMCP Server & Control Center

A production-grade, fully asynchronous **Model Context Protocol (MCP)** server engineered in **Python 3.11+**, **FastMCP / MCPServer (MCP Python SDK 2.x)**, **Pydantic v2**, **Redis 7**, **FalkorDB**, and **Uvicorn**, paired with a responsive **Next.js 16 + React Flow** Control Center UI.

Supports **local `stdio`** (Cursor / Claude Desktop) and **secured `SSE` / `streamable-http`** transports behind Docker and Nginx.

---

## 🏗️ System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  Enterprise MCP Server (Python + FastMCP v2 + Uvicorn) — Port 8000      │
│  • Async Tools + Connection Pooling (lifespan) + Pure ASGI Auth/Limit   │
│  • Domains: AWS IAM (Boto3) · MITRE ATT&CK · Graph · Redis 7 · RAG      │
└───────────────┬─────────────────────────────────────────┬───────────────┘
                │                                         │
       (SSE + Bearer Auth)                           (stdio pipe)
                │                                         │
                ▼                                         ▼
┌───────────────────────────────┐           ┌─────────────────────────────┐
│  Next.js Control Center UI    │           │  AI Coding Clients          │
│  (frontend/ — Port 3000)      │           │  (Cursor / Claude Desktop)  │
│  React Flow · Tailwind CSS    │           └─────────────────────────────┘
└───────────────────────────────┘
```

---

## ⚡ Production Performance & Security

* **Non-Blocking Async Tools**: All 13 tools are `async def`; blocking SDK calls (`boto3`, `falkordb`) are offloaded via `asyncio.to_thread` so concurrent requests never block the event loop.
* **Connection Pooling (`lifespan`)**: Shared `redis.asyncio.ConnectionPool` and `httpx.AsyncClient` pools are initialized once at startup and closed cleanly on shutdown.
* **Transparent Sub-5ms Auto-Caching**: Expensive operations (`scan_aws_iam_role`, `compute_outage_blast_radius`) automatically check the Redis 7 cache-aside layer first (with a fast circuit-breaker fallback if Redis is offline).
* **Pure ASGI Security Middleware (SSE / HTTP)**:
  * **Bearer Token Auth**: Optional `MCP_API_KEY` protection using constant-time comparison (`secrets.compare_digest`), exempting `/health`.
  * **Sliding-Window Rate Limiter**: Per-client-IP rate limiting returning `429 Too Many Requests` with `Retry-After` headers without buffering SSE streams.

---

## 🎯 Specialized MCP Tools (13 Tools)

### 1. Cloud Security & AWS IAM Governance (`src/mcp_server/tools/cloud_sec.py`)
* **`analyze_iam_policy`**: Audits AWS IAM policy JSON documents for wildcards (`*`, `:*`) and multi-hop privilege escalation vectors (`iam:PassRole` + `ec2:RunInstances`).
* **`scan_aws_iam_role`**: Connects via **Boto3** to AWS IAM, audits trust, managed, and inline policies, and auto-caches results in Redis 7.
* **`list_aws_iam_roles`**: Discovers IAM role names in the connected AWS account.
* **`correlate_mitre_attack`**: Maps CloudTrail API events to MITRE ATT&CK Cloud Matrix tactics (`TA0001`–`TA0009`).

### 2. Distributed Graph & FalkorDB Engine (`src/mcp_server/tools/graph_ops.py`)
* **`compute_outage_blast_radius`**: Multi-hop graph traversal computing outage blast radius, direct/transitive dependents, critical bottlenecks, and automated responder tasks (auto-cached).
* **`execute_cypher_query`**: Executes openCypher queries against **FalkorDB** (with in-memory topology fallback).

### 3. Redis 7 Cache Layer (`src/mcp_server/tools/cache_ops.py`)
* **`cache_set`**, **`cache_get`**, **`cache_invalidate`**, **`cache_telemetry`**: Connection-pooled async Redis 7 cache operations with sub-5ms latency metrics.

### 4. RAG & Faithfulness Guardrails (`src/mcp_server/tools/rag_ops.py`)
* **`compute_reciprocal_rank_fusion`**: Fuses dense vector and sparse keyword (BM25) rankings via Reciprocal Rank Fusion (RRF).
* **`evaluate_context_grounding`**: Checks lexical overlap and flags ungrounded tokens to mitigate hallucinations.

### 5. Telemetry, Resources & Prompts
* **`get_system_health`**, Resource `system://info`, Prompt `audit_iam_policy`, and HTTP `GET /health`.

---

## 🖥️ Next.js Control Center (`frontend/`)

Responsive **Next.js 16 + React 19 + Tailwind CSS** dashboard using the official `@modelcontextprotocol/sdk` (`SSEClientTransport`) via server-side API routes (`/api/health`, `/api/mcp`):
1. **Blast Radius Graph**: Interactive `@xyflow/react` topology—click any microservice node to simulate an outage and highlight direct/transitive impact.
2. **AWS IAM & MITRE**: Live role scanner with `CRITICAL / HIGH / MEDIUM / LOW` badges, custom policy JSON auditor, and MITRE ATT&CK correlator.
3. **RAG & Guardrails**: Interactive Hybrid RRF score merger and hallucination guardrail evaluator.
4. **Redis 7 & Cypher**: Live cache `SET` / `GET` / `Purge` console and FalkorDB openCypher explorer.

---

## 🚀 Quick Start

### 1. Configure Environment
```powershell
copy .env.example .env
copy frontend\.env.example frontend\.env.local
```
Set matching `MCP_API_KEY` values in `.env` and `frontend\.env.local` if running with Bearer auth enabled.

### 2. Run Backend Stack with Docker Compose (MCP Server + Redis 7 + FalkorDB)
```powershell
docker compose up -d --build
```
* MCP SSE Server: `http://127.0.0.1:8000/sse` (Health: `http://127.0.0.1:8000/health`)
* FalkorDB / Redis 7: `127.0.0.1:6379`

### 3. Run the Next.js Control Center UI
```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run dev
```
Open **http://localhost:3000** in your browser.

### 4. Connect to Cursor (`stdio`)
Add to `C:\Users\<USER>\.cursor\mcp.json`:
```json
{
  "mcpServers": {
    "enterprise-mcp": {
      "command": "uv",
      "args": [
        "--directory",
        "D:\\WebDesigning\\MCP Server",
        "run",
        "python",
        "-m",
        "mcp_server.server",
        "--transport",
        "stdio"
      ]
    }
  }
}
```

### 5. Run Unit Tests
```powershell
uv run pytest tests/ -v
```

---

## ☁️ EC2 + Nginx Deployment

An SSE-safe Nginx reverse proxy config is included at [nginx/mcp-server.conf](nginx/mcp-server.conf) with `proxy_buffering off;` and `proxy_read_timeout 86400s;` so Server-Sent Events stream without buffering.

```bash
docker compose up -d --build
sudo cp nginx/mcp-server.conf /etc/nginx/sites-available/mcp-server
sudo ln -s /etc/nginx/sites-available/mcp-server /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

---

## 📁 Project Structure

```text
├── src/mcp_server/
│   ├── server.py          # FastMCP / MCPServer entrypoint (stdio, sse, streamable-http)
│   ├── config.py          # Pydantic v2 settings
│   ├── lifespan.py        # Shared Redis & HTTPX async connection pools
│   ├── middleware.py      # Pure ASGI Bearer auth & sliding-window rate limiter
│   └── tools/             # cloud_sec.py, graph_ops.py, cache_ops.py, rag_ops.py, system_ops.py
├── frontend/              # Next.js 16 + React Flow Control Center UI
├── nginx/mcp-server.conf  # SSE-ready Nginx reverse proxy config
├── tests/test_server.py   # 15 async unit & ASGI middleware tests
├── Dockerfile
└── docker-compose.yml
```
