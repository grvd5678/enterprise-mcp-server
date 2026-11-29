"use client";

import React, { useState } from "react";
import { CheckCircle2, Layers, ShieldCheck, Sparkles, XCircle } from "lucide-react";

interface RRFItem {
  doc_id: string;
  rrf_score: number;
  dense_rank: number | null;
  sparse_rank: number | null;
}

interface GroundingResult {
  faithfulness_score: number;
  grounded_tokens_ratio: number;
  ungrounded_tokens: string[];
  is_faithful: boolean;
  recommendation: string;
}

export default function RagGuardrailView({
  onError,
}: {
  onError: (msg: string | null) => void;
}) {
  const [denseInput, setDenseInput] = useState("doc_A, doc_B, doc_C");
  const [sparseInput, setSparseInput] = useState("doc_B, doc_D, doc_A");
  const [rrfResults, setRrfResults] = useState<RRFItem[]>([]);
  const [loadingRrf, setLoadingRrf] = useState(false);

  const [referenceCtx, setReferenceCtx] = useState(
    "Swachh.ai is a cloud-native regulatory decision engine deployed on AWS ECS Fargate with ChromaDB fallback."
  );
  const [generatedResp, setGeneratedResp] = useState(
    "Swachh.ai runs on AWS ECS Fargate as a regulatory decision engine."
  );
  const [groundingResult, setGroundingResult] = useState<GroundingResult | null>(null);
  const [loadingGrounding, setLoadingGrounding] = useState(false);

  const runRrf = async () => {
    setLoadingRrf(true);
    onError(null);
    try {
      const dense = denseInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const sparse = sparseInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "compute_reciprocal_rank_fusion",
          args: { dense_rankings: dense, sparse_rankings: sparse, k: 60 },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "RRF failed");
      // Handle array or wrapped result depending on MCP structuredContent
      const items = Array.isArray(json.data) ? json.data : json.data?.result || [];
      setRrfResults(items);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error computing RRF");
    } finally {
      setLoadingRrf(false);
    }
  };

  const runGrounding = async () => {
    setLoadingGrounding(true);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "evaluate_context_grounding",
          args: {
            reference_context: referenceCtx,
            generated_response: generatedResp,
            threshold: 0.7,
          },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Grounding check failed");
      setGroundingResult(json.data as GroundingResult);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error evaluating grounding");
    } finally {
      setLoadingGrounding(false);
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* Hybrid Retrieval RRF */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              Hybrid RAG Reciprocal Rank Fusion (RRF)
            </h2>
            <p className="text-xs text-slate-400">
              Combines Dense Vector + BM25 Sparse rankings
            </p>
          </div>
          <button
            onClick={runRrf}
            disabled={loadingRrf}
            className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-semibold cursor-pointer disabled:opacity-50"
          >
            {loadingRrf ? "Fusing..." : "Compute RRF"}
          </button>
        </div>

        <div className="space-y-3">
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">
              Dense Vector Rankings (comma-separated)
            </label>
            <input
              value={denseInput}
              onChange={(e) => setDenseInput(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200 focus:outline-none focus:border-cyan-500"
            />
          </div>
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">
              Sparse BM25 Rankings (comma-separated)
            </label>
            <input
              value={sparseInput}
              onChange={(e) => setSparseInput(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200 focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        {rrfResults.length > 0 && (
          <div className="space-y-2 pt-2">
            {rrfResults.map((item, idx) => (
              <div
                key={item.doc_id}
                className="bg-slate-900/70 border border-slate-800 rounded-xl px-3.5 py-2.5 flex items-center justify-between"
              >
                <div className="flex items-center gap-3">
                  <span className="text-xs font-bold text-cyan-400 font-mono">#{idx + 1}</span>
                  <span className="text-xs font-mono text-white">{item.doc_id}</span>
                </div>
                <div className="flex items-center gap-3 text-[11px] font-mono text-slate-400">
                  <span>D:{item.dense_rank ?? "-"}</span>
                  <span>S:{item.sparse_rank ?? "-"}</span>
                  <span className="text-emerald-300 font-bold">{item.rrf_score}</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Faithfulness Guardrail */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              Faithfulness & Hallucination Guardrail
            </h2>
            <p className="text-xs text-slate-400">
              Verifies response entailment against retrieved context
            </p>
          </div>
          <button
            onClick={runGrounding}
            disabled={loadingGrounding}
            className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-semibold flex items-center gap-1 cursor-pointer disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {loadingGrounding ? "Checking..." : "Evaluate"}
          </button>
        </div>

        <div className="space-y-3">
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">
              Retrieved Reference Context
            </label>
            <textarea
              value={referenceCtx}
              onChange={(e) => setReferenceCtx(e.target.value)}
              rows={3}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-200 focus:outline-none focus:border-emerald-500"
            />
          </div>
          <div>
            <label className="text-[11px] font-mono text-slate-400 block mb-1">
              Generated LLM Response
            </label>
            <textarea
              value={generatedResp}
              onChange={(e) => setGeneratedResp(e.target.value)}
              rows={3}
              className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-200 focus:outline-none focus:border-emerald-500"
            />
          </div>
        </div>

        {groundingResult && (
          <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                {groundingResult.is_faithful ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                ) : (
                  <XCircle className="w-4 h-4 text-rose-400" />
                )}
                <span className="text-xs font-semibold text-white">
                  {groundingResult.is_faithful ? "Faithful & Grounded" : "Potential Hallucination"}
                </span>
              </div>
              <span className="text-sm font-bold font-mono text-cyan-300">
                {Math.round(groundingResult.faithfulness_score * 100)}%
              </span>
            </div>
            <p className="text-xs text-slate-300">{groundingResult.recommendation}</p>
            {groundingResult.ungrounded_tokens.length > 0 && (
              <div className="flex flex-wrap gap-1 pt-1">
                {groundingResult.ungrounded_tokens.map((tok) => (
                  <span
                    key={tok}
                    className="px-2 py-0.5 rounded bg-rose-500/15 border border-rose-500/30 text-rose-300 text-[11px] font-mono"
                  >
                    {tok}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
