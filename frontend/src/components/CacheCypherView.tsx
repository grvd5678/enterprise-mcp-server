"use client";

import React, { useState } from "react";
import { Database, GitBranch, Play, Trash2, Zap } from "lucide-react";

interface CypherResult {
  query: string;
  graph_name: string;
  nodes_returned: number;
  records: Array<Record<string, unknown>>;
  execution_time_ms: number;
  engine: string;
}

export default function CacheCypherView({
  onError,
}: {
  onError: (msg: string | null) => void;
}) {
  const [cacheKey, setCacheKey] = useState("demo:service:status");
  const [cacheVal, setCacheVal] = useState('{"healthy": true, "tier": "P0"}');
  const [cacheOutput, setCacheOutput] = useState<Record<string, unknown> | null>(null);

  const [cypherQuery, setCypherQuery] = useState(
    "MATCH (s:Service)-[r:DEPENDS_ON]->(t:Service) RETURN s, r, t"
  );
  const [cypherResult, setCypherResult] = useState<CypherResult | null>(null);
  const [runningCypher, setRunningCypher] = useState(false);

  const callCacheTool = async (tool: string, args: Record<string, unknown>) => {
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool, args }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Cache operation failed");
      setCacheOutput({ ...json.data, mcp_roundtrip_ms: json.latencyMs });
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error calling cache tool");
    }
  };

  const runCypher = async () => {
    setRunningCypher(true);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "execute_cypher_query",
          args: { query: cypherQuery, graph_name: "nexus_graph" },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Cypher execution failed");
      setCypherResult(json.data as CypherResult);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error executing Cypher");
    } finally {
      setRunningCypher(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Redis 7 Cache-Aside Console */}
      <div className="lg:col-span-5 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-white flex items-center gap-2">
            <Zap className="w-4 h-4 text-emerald-400" />
            Redis 7 Async Pool Console
          </h2>
          <p className="text-xs text-slate-400">
            Test sub-5ms cache-aside reads, writes, and pattern invalidation
          </p>
        </div>

        <div className="space-y-3">
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">Key</label>
            <input
              value={cacheKey}
              onChange={(e) => setCacheKey(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200 focus:outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">Value / Payload</label>
            <textarea
              value={cacheVal}
              onChange={(e) => setCacheVal(e.target.value)}
              rows={2}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs font-mono text-slate-200 focus:outline-none focus:border-emerald-500"
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() =>
                callCacheTool("cache_set", { key: cacheKey, value: cacheVal, ttl_seconds: 300 })
              }
              className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-semibold cursor-pointer"
            >
              SET (TTL 300s)
            </button>
            <button
              onClick={() => callCacheTool("cache_get", { key: cacheKey })}
              className="px-3 py-1.5 rounded-lg bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/30 text-cyan-200 text-xs font-semibold cursor-pointer"
            >
              GET
            </button>
            <button
              onClick={() => callCacheTool("cache_invalidate", { pattern: `${cacheKey.split(":")[0]}:*` })}
              className="px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-xs font-semibold flex items-center gap-1 cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Purge Namespace
            </button>
          </div>
        </div>

        {cacheOutput && (
          <pre className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-[11px] font-mono text-emerald-300 overflow-x-auto">
            {JSON.stringify(cacheOutput, null, 2)}
          </pre>
        )}
      </div>

      {/* FalkorDB Cypher Explorer */}
      <div className="lg:col-span-7 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <GitBranch className="w-4 h-4 text-cyan-400" />
              FalkorDB / NexusGraph Cypher Explorer
            </h2>
            <p className="text-xs text-slate-400">
              Query microservice dependencies directly via openCypher
            </p>
          </div>
          <button
            onClick={runCypher}
            disabled={runningCypher}
            className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            {runningCypher ? "Running..." : "Run Cypher"}
          </button>
        </div>

        <input
          value={cypherQuery}
          onChange={(e) => setCypherQuery(e.target.value)}
          className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2.5 text-xs font-mono text-cyan-200 focus:outline-none focus:border-cyan-500"
        />

        {cypherResult && (
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
              <span className="flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-cyan-400" />
                Engine: <strong className="text-slate-200">{cypherResult.engine}</strong>
              </span>
              <span className="font-mono">
                {cypherResult.nodes_returned} records · {cypherResult.execution_time_ms} ms
              </span>
            </div>

            <div className="max-h-[280px] overflow-auto border border-slate-800 rounded-xl">
              <table className="w-full text-left text-xs font-mono">
                <thead className="bg-slate-900 text-slate-400 sticky top-0">
                  <tr>
                    <th className="px-3 py-2">Source</th>
                    <th className="px-3 py-2">Relationship</th>
                    <th className="px-3 py-2">Target</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {cypherResult.records.map((rec, i) => (
                    <tr key={i} className="hover:bg-slate-900/40">
                      <td className="px-3 py-2 text-slate-200">{String(rec.source ?? "-")}</td>
                      <td className="px-3 py-2 text-cyan-400">{String(rec.relationship ?? "-")}</td>
                      <td className="px-3 py-2 text-amber-300">{String(rec.target ?? "-")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
