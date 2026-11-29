"use client";

import React, { useCallback, useMemo, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  type Node,
  type Edge,
  MarkerType,
} from "@xyflow/react";
import {
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Flame,
  Loader2,
  Zap,
} from "lucide-react";

interface BlastRadiusResult {
  failed_service: string;
  severity_tier: string;
  direct_dependents: string[];
  transitive_dependents: string[];
  total_impacted_services: number;
  critical_path_bottlenecks: string[];
  autonomous_tasks: string[];
  execution_time_ms: number;
  cached: boolean;
}

const INITIAL_SERVICES: Array<{ id: string; label: string; x: number; y: number; kind: string }> = [
  { id: "api-gateway", label: "api-gateway", x: 300, y: 20, kind: "Edge" },
  { id: "auth-service", label: "auth-service", x: 70, y: 140, kind: "Core" },
  { id: "order-service", label: "order-service", x: 300, y: 140, kind: "Core" },
  { id: "payment-service", label: "payment-service", x: 530, y: 140, kind: "Core" },
  { id: "inventory-service", label: "inventory-service", x: 300, y: 265, kind: "Core" },
  { id: "notification-worker", label: "notification-worker", x: 55, y: 385, kind: "Worker" },
  { id: "postgres-users-db", label: "postgres-users-db", x: 40, y: 265, kind: "DB" },
  { id: "postgres-orders-db", label: "postgres-orders-db", x: 540, y: 265, kind: "DB" },
  { id: "redis-session-cache", label: "redis-session-cache", x: 430, y: 385, kind: "Cache" },
  { id: "kafka-events", label: "kafka-events", x: 225, y: 385, kind: "Stream" },
];

const INITIAL_EDGES: Edge[] = [
  ["api-gateway", "auth-service"],
  ["api-gateway", "order-service"],
  ["api-gateway", "payment-service"],
  ["auth-service", "postgres-users-db"],
  ["auth-service", "redis-session-cache"],
  ["order-service", "postgres-orders-db"],
  ["order-service", "payment-service"],
  ["order-service", "inventory-service"],
  ["order-service", "kafka-events"],
  ["payment-service", "postgres-orders-db"],
  ["payment-service", "redis-session-cache"],
  ["inventory-service", "redis-session-cache"],
  ["notification-worker", "kafka-events"],
].map(([source, target], idx) => ({
  id: `e-${idx}`,
  source,
  target,
  animated: true,
  markerEnd: { type: MarkerType.ArrowClosed, color: "#475569" },
  style: { stroke: "#334155", strokeWidth: 1.5 },
}));

export default function BlastRadiusView({
  onError,
}: {
  onError: (msg: string | null) => void;
}) {
  const [selectedService, setSelectedService] = useState<string>("payment-service");
  const [result, setResult] = useState<BlastRadiusResult | null>(null);
  const [roundTripMs, setRoundTripMs] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  const runBlastRadius = useCallback(
    async (serviceId: string) => {
      setSelectedService(serviceId);
      setLoading(true);
      onError(null);
      try {
        const res = await fetch("/api/mcp", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            tool: "compute_outage_blast_radius",
            args: { failed_service: serviceId, max_depth: 4 },
          }),
        });
        const json = await res.json();
        if (!res.ok || !json.ok) {
          throw new Error(json.error || "Failed to compute blast radius");
        }
        setResult(json.data as BlastRadiusResult);
        setRoundTripMs(json.latencyMs);
      } catch (err) {
        onError(err instanceof Error ? err.message : "Error calling MCP tool");
      } finally {
        setLoading(false);
      }
    },
    [onError]
  );

  const nodes: Node[] = useMemo(() => {
    const direct = new Set(result?.direct_dependents || []);
    const transitive = new Set(result?.transitive_dependents || []);
    const failed = result?.failed_service;

    return INITIAL_SERVICES.map((svc) => {
      let border = "#334155";
      let bg = "#0f172a";
      let badge = svc.kind;

      if (svc.id === failed) {
        border = "#f43f5e";
        bg = "#2b0b16";
        badge = "FAILED";
      } else if (direct.has(svc.id)) {
        border = "#f59e0b";
        bg = "#271a07";
        badge = "DIRECT";
      } else if (transitive.has(svc.id)) {
        border = "#eab308";
        bg = "#231e08";
        badge = "TRANSITIVE";
      } else if (svc.id === selectedService) {
        border = "#06b6d4";
      }

      return {
        id: svc.id,
        position: { x: svc.x, y: svc.y },
        data: {
          label: (
            <div className="flex flex-col items-start gap-0.5 text-left">
              <span className="text-[10px] font-semibold tracking-wider uppercase text-slate-400">
                {badge}
              </span>
              <span className="text-xs font-mono font-medium text-slate-100">
                {svc.label}
              </span>
            </div>
          ),
        },
        style: {
          background: bg,
          border: `2px solid ${border}`,
          borderRadius: "10px",
          padding: "8px 12px",
          minWidth: "148px",
          cursor: "pointer",
          boxShadow:
            svc.id === failed
              ? "0 0 20px rgba(244, 63, 94, 0.35)"
              : "0 4px 12px rgba(0,0,0,0.3)",
        },
      };
    });
  }, [result, selectedService]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
      {/* Interactive Topology Canvas */}
      <div className="lg:col-span-7 bg-[#0b1220] border border-slate-800/80 rounded-2xl overflow-hidden flex flex-col">
        <div className="px-4 py-3 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <Cpu className="w-4 h-4 text-cyan-400" />
              NexusGraph Service Topology
            </h2>
            <p className="text-xs text-slate-400">
              Click any node to simulate an outage and trace multi-hop blast radius
            </p>
          </div>
          <button
            onClick={() => runBlastRadius(selectedService)}
            disabled={loading}
            className="px-3 py-1.5 rounded-lg bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/30 text-cyan-300 text-xs font-medium flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Flame className="w-3.5 h-3.5" />
            )}
            Simulate `{selectedService}`
          </button>
        </div>

        <div className="h-[380px] sm:h-[460px] w-full">
          <ReactFlow
            nodes={nodes}
            edges={INITIAL_EDGES}
            fitView
            onNodeClick={(_evt, node) => runBlastRadius(node.id)}
          >
            <Background color="#1e293b" gap={20} />
            <Controls />
          </ReactFlow>
        </div>
      </div>

      {/* Blast Radius Analysis Panel */}
      <div className="lg:col-span-5 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 flex flex-col gap-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="text-[11px] font-mono uppercase tracking-wider text-slate-400">
              Blast Radius Report
            </span>
            <h3 className="text-lg font-semibold text-white font-mono mt-0.5">
              {result?.failed_service || selectedService}
            </h3>
          </div>
          {result && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`px-2.5 py-1 rounded-full text-[11px] font-semibold border ${
                  result.cached
                    ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                    : "bg-cyan-500/15 text-cyan-300 border-cyan-500/30"
                }`}
              >
                {result.cached ? "⚡ CACHED (<5ms)" : "LIVE GRAPH"}
              </span>
            </div>
          )}
        </div>

        {!result ? (
          <div className="flex-1 flex flex-col items-center justify-center text-center py-12 px-4 border border-dashed border-slate-800 rounded-xl">
            <Flame className="w-8 h-8 text-cyan-400/70 mb-2" />
            <p className="text-sm text-slate-300 font-medium">
              Click a service node on the graph
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Runs `compute_outage_blast_radius` over MCP SSE in real time.
            </p>
          </div>
        ) : (
          <>
            {/* Severity & Metrics */}
            <div className="grid grid-cols-3 gap-2.5">
              <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                <span className="text-[11px] text-slate-400 block">Severity</span>
                <span className="text-xs font-bold text-rose-400 mt-0.5 block">
                  {result.severity_tier.split(" ")[0]}
                </span>
              </div>
              <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                <span className="text-[11px] text-slate-400 block">Impacted</span>
                <span className="text-sm font-bold text-amber-300 font-mono mt-0.5 block">
                  {result.total_impacted_services} services
                </span>
              </div>
              <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3">
                <span className="text-[11px] text-slate-400 block">MCP Latency</span>
                <span className="text-sm font-bold text-emerald-300 font-mono mt-0.5 block">
                  {roundTripMs ?? result.execution_time_ms} ms
                </span>
              </div>
            </div>

            {/* Direct & Transitive Dependents */}
            <div className="space-y-2.5">
              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-amber-400 mb-1.5">
                  Direct Dependents ({result.direct_dependents.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {result.direct_dependents.length > 0 ? (
                    result.direct_dependents.map((d) => (
                      <span
                        key={d}
                        className="px-2.5 py-1 rounded-md bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs font-mono"
                      >
                        {d}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">None</span>
                  )}
                </div>
              </div>

              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-yellow-400 mb-1.5">
                  Transitive Dependents ({result.transitive_dependents.length})
                </h4>
                <div className="flex flex-wrap gap-1.5">
                  {result.transitive_dependents.length > 0 ? (
                    result.transitive_dependents.map((t) => (
                      <span
                        key={t}
                        className="px-2.5 py-1 rounded-md bg-yellow-500/10 border border-yellow-500/30 text-yellow-200 text-xs font-mono"
                      >
                        {t}
                      </span>
                    ))
                  ) : (
                    <span className="text-xs text-slate-500">None</span>
                  )}
                </div>
              </div>
            </div>

            {/* Bottlenecks */}
            <div className="bg-rose-950/20 border border-rose-500/20 rounded-xl p-3">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-300 mb-1">
                <AlertTriangle className="w-3.5 h-3.5" />
                Critical Path Bottlenecks
              </div>
              <ul className="text-xs text-slate-300 space-y-1 list-disc list-inside">
                {result.critical_path_bottlenecks.map((b, i) => (
                  <li key={i}>{b}</li>
                ))}
              </ul>
            </div>

            {/* Autonomous Tasks */}
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wider text-cyan-400 mb-1.5 flex items-center gap-1.5">
                <Zap className="w-3.5 h-3.5" />
                Autonomous Mitigation Tasks
              </h4>
              <ul className="space-y-1.5">
                {result.autonomous_tasks.map((task, i) => (
                  <li
                    key={i}
                    className="text-xs text-slate-300 bg-slate-900/60 border border-slate-800 rounded-lg px-3 py-2 flex items-start gap-2"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                    <span>{task}</span>
                  </li>
                ))}
              </ul>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
