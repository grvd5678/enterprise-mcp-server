"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  Cloud,
  Database,
  Flame,
  Layers,
  RefreshCw,
  Server,
  ShieldAlert,
} from "lucide-react";
import BlastRadiusView from "@/components/BlastRadiusView";
import IamSecurityView from "@/components/IamSecurityView";
import RagGuardrailView from "@/components/RagGuardrailView";
import CacheCypherView from "@/components/CacheCypherView";
import AwsServicesView from "@/components/AwsServicesView";

type TabId = "blast" | "iam" | "aws" | "rag" | "cache";

interface HealthState {
  online: boolean;
  server?: { status: string; server: string; version: string };
  cache?: {
    status: string;
    backend: string;
    ping_latency_ms: number;
    total_keys: number;
  };
  error?: string;
}

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<TabId>("blast");
  const [health, setHealth] = useState<HealthState | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [bannerError, setBannerError] = useState<string | null>(null);

  const refreshHealth = useCallback(async () => {
    setCheckingHealth(true);
    try {
      const res = await fetch("/api/health", { cache: "no-store" });
      const data = await res.json();
      setHealth(data);
    } catch {
      setHealth({ online: false, error: "Could not reach Next.js API health endpoint" });
    } finally {
      setCheckingHealth(false);
    }
  }, []);

  useEffect(() => {
    refreshHealth();
  }, [refreshHealth]);

  const tabs: Array<{ id: TabId; label: string; icon: React.ReactNode }> = [
    { id: "blast", label: "Blast Radius Graph", icon: <Flame className="w-4 h-4" /> },
    { id: "iam", label: "AWS IAM & MITRE", icon: <ShieldAlert className="w-4 h-4" /> },
    { id: "aws", label: "AWS Cloud (S3/CW/DDB)", icon: <Cloud className="w-4 h-4" /> },
    { id: "rag", label: "RAG & Guardrails", icon: <Layers className="w-4 h-4" /> },
    { id: "cache", label: "Redis 7 & Cypher", icon: <Database className="w-4 h-4" /> },
  ];

  return (
    <div className="min-h-screen flex flex-col bg-[#070b14] text-slate-100">
      {/* Top Control Header */}
      <header className="sticky top-0 z-30 backdrop-blur-md bg-[#070b14]/85 border-b border-slate-800/80">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-cyan-500 to-blue-600 flex items-center justify-center shadow-lg shadow-cyan-500/20 shrink-0">
              <Server className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-base sm:text-lg font-bold tracking-tight text-white">
                Enterprise MCP Control Center
              </h1>
              <p className="text-xs text-slate-400">
                SSE Client · FastMCP v2 · Redis 7 · FalkorDB · Boto3
              </p>
            </div>
          </div>

          {/* Live Status Pills */}
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`px-2.5 py-1 rounded-full text-xs font-medium border flex items-center gap-1.5 ${
                health?.online
                  ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                  : "bg-rose-500/10 text-rose-300 border-rose-500/30"
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  health?.online ? "bg-emerald-400 animate-pulse" : "bg-rose-400"
                }`}
              />
              {health?.online ? "MCP SSE Online" : "MCP SSE Offline"}
            </span>

            {health?.cache && (
              <span className="px-2.5 py-1 rounded-full text-xs font-mono bg-slate-900 border border-slate-800 text-cyan-300 flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5" />
                {health.cache.backend} · {health.cache.ping_latency_ms} ms
              </span>
            )}

            <button
              onClick={refreshHealth}
              disabled={checkingHealth}
              className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer"
              title="Refresh MCP server telemetry"
            >
              <RefreshCw className={`w-4 h-4 ${checkingHealth ? "animate-spin" : ""}`} />
            </button>
          </div>
        </div>

        {/* Responsive Tab Bar */}
        <div className="max-w-7xl mx-auto px-4 sm:px-6 pb-2.5 flex gap-2 overflow-x-auto no-scrollbar">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => {
                setActiveTab(tab.id);
                setBannerError(null);
              }}
              className={`px-3.5 py-2 rounded-xl text-xs font-semibold whitespace-nowrap flex items-center gap-2 transition cursor-pointer border ${
                activeTab === tab.id
                  ? "bg-cyan-500/15 text-cyan-200 border-cyan-500/40 shadow-sm"
                  : "bg-slate-900/50 text-slate-400 border-slate-800/80 hover:text-slate-200 hover:border-slate-700"
              }`}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-5 space-y-4">
        {health && !health.online && (
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl px-4 py-3 text-xs text-amber-200 flex items-start gap-2.5">
            <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">MCP SSE Server is not reachable at `http://127.0.0.1:8000`</p>
              <p className="text-amber-200/80 mt-0.5">
                Start it via <code className="font-mono bg-black/30 px-1.5 py-0.5 rounded">docker compose up -d</code> or{" "}
                <code className="font-mono bg-black/30 px-1.5 py-0.5 rounded">
                  uv run python -m mcp_server.server --transport sse --port 8000
                </code>
                , then click Refresh.
              </p>
            </div>
          </div>
        )}

        {bannerError && (
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-xl px-4 py-3 text-xs text-rose-200 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
            <span>{bannerError}</span>
          </div>
        )}

        {activeTab === "blast" && <BlastRadiusView onError={setBannerError} />}
        {activeTab === "iam" && <IamSecurityView onError={setBannerError} />}
        {activeTab === "aws" && <AwsServicesView onError={setBannerError} />}
        {activeTab === "rag" && <RagGuardrailView onError={setBannerError} />}
        {activeTab === "cache" && <CacheCypherView onError={setBannerError} />}
      </main>
    </div>
  );
}
