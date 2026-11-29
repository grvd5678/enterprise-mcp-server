"use client";

import React, { useState } from "react";
import {
  CloudUpload,
  Database,
  FileText,
  HardDrive,
  History,
  Sparkles,
  Terminal,
} from "lucide-react";

interface S3BucketsResult {
  buckets: string[];
  count: number;
  mode: string;
  message: string;
}

interface S3UploadResult {
  s3_uri: string;
  bytes_written: number;
  mode: string;
  message: string;
}

interface CloudWatchResult {
  log_group_name: string;
  errors_found: number;
  events: Array<{ timestamp: string; message: string }>;
  mode: string;
  message: string;
}

interface ScanHistoryResult {
  table_name: string;
  records: Array<{
    scan_id: string;
    timestamp: string;
    target: string;
    risk_level: string;
    summary: string;
  }>;
  mode: string;
  message: string;
}

interface BedrockResult {
  model_id: string;
  summary: string;
  mode: string;
  message: string;
}

function ModePill({ mode }: { mode: string }) {
  const isLive = mode === "AWS-Live";
  return (
    <span
      className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
        isLive
          ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
          : "bg-amber-500/15 text-amber-300 border-amber-500/30"
      }`}
    >
      {mode}
    </span>
  );
}

export default function AwsServicesView({
  onError,
}: {
  onError: (msg: string | null) => void;
}) {
  const [bucketsRes, setBucketsRes] = useState<S3BucketsResult | null>(null);
  const [bucketName, setBucketName] = useState("mcp-audit-reports-dev");
  const [reportKey, setReportKey] = useState("reports/iam-audit.json");
  const [reportContent, setReportContent] = useState(
    '{"role": "AdminInventoryLambdaRole-dev", "risk": "MEDIUM"}'
  );
  const [uploadRes, setUploadRes] = useState<S3UploadResult | null>(null);

  const [logGroup, setLogGroup] = useState("/aws/lambda/default");
  const [cwRes, setCwRes] = useState<CloudWatchResult | null>(null);

  const [historyRes, setHistoryRes] = useState<ScanHistoryResult | null>(null);
  const [bedrockInput, setBedrockInput] = useState(
    "payment-service outage caused P0 impact on api-gateway and order-service; AdminInventoryLambdaRole-dev has wildcard Resource *."
  );
  const [bedrockRes, setBedrockRes] = useState<BedrockResult | null>(null);

  async function callAwsTool<T>(tool: string, args: Record<string, unknown>): Promise<T | null> {
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool, args }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || `Tool ${tool} failed`);
      return json.data as T;
    } catch (err) {
      onError(err instanceof Error ? err.message : "AWS tool error");
      return null;
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
      {/* 1. Amazon S3 */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3.5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <HardDrive className="w-4 h-4 text-cyan-400" />
              Amazon S3 (Report Storage)
            </h2>
            <p className="text-xs text-slate-400">List buckets & upload audit reports</p>
          </div>
          <div className="flex items-center gap-2">
            {bucketsRes && <ModePill mode={bucketsRes.mode} />}
            <button
              onClick={async () => {
                const res = await callAwsTool<S3BucketsResult>("list_s3_buckets", {});
                if (res) {
                  setBucketsRes(res);
                  if (res.buckets.length > 0) setBucketName(res.buckets[0]);
                }
              }}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 cursor-pointer"
            >
              List Buckets
            </button>
          </div>
        </div>

        {bucketsRes && (
          <div className="flex flex-wrap gap-1.5">
            {bucketsRes.buckets.map((b) => (
              <button
                key={b}
                onClick={() => setBucketName(b)}
                className={`px-2.5 py-1 rounded-lg text-xs font-mono border cursor-pointer ${
                  bucketName === b
                    ? "bg-cyan-500/15 border-cyan-500/40 text-cyan-200"
                    : "bg-slate-900 border-slate-800 text-slate-300"
                }`}
              >
                {b}
              </button>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <input
            value={bucketName}
            onChange={(e) => setBucketName(e.target.value)}
            placeholder="Bucket name"
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200"
          />
          <input
            value={reportKey}
            onChange={(e) => setReportKey(e.target.value)}
            placeholder="Object key"
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200"
          />
        </div>
        <textarea
          value={reportContent}
          onChange={(e) => setReportContent(e.target.value)}
          rows={2}
          className="w-full bg-slate-950 border border-slate-800 rounded-xl p-2.5 text-xs font-mono text-slate-200"
        />
        <button
          onClick={async () => {
            const res = await callAwsTool<S3UploadResult>("save_report_to_s3", {
              bucket_name: bucketName,
              report_key: reportKey,
              content: reportContent,
            });
            if (res) setUploadRes(res);
          }}
          className="px-3.5 py-2 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <CloudUpload className="w-3.5 h-3.5" />
          Save Report to S3
        </button>

        {uploadRes && (
          <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3 text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-mono text-cyan-300">{uploadRes.s3_uri}</span>
              <ModePill mode={uploadRes.mode} />
            </div>
            <p className="text-slate-400">{uploadRes.message}</p>
          </div>
        )}
      </div>

      {/* 2. AWS CloudWatch Logs */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3.5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Terminal className="w-4 h-4 text-amber-400" />
              AWS CloudWatch Logs (Error Diary)
            </h2>
            <p className="text-xs text-slate-400">Fetch recent ERROR / Exception events</p>
          </div>
          {cwRes && <ModePill mode={cwRes.mode} />}
        </div>

        <div className="flex gap-2">
          <input
            value={logGroup}
            onChange={(e) => setLogGroup(e.target.value)}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-200"
          />
          <button
            onClick={async () => {
              const res = await callAwsTool<CloudWatchResult>("fetch_cloudwatch_errors", {
                log_group_name: logGroup,
                limit: 15,
              });
              if (res) setCwRes(res);
            }}
            className="px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold cursor-pointer shrink-0"
          >
            Fetch Errors
          </button>
        </div>

        {cwRes && (
          <div className="space-y-2 max-h-[220px] overflow-y-auto">
            <p className="text-[11px] text-slate-400">{cwRes.message}</p>
            {cwRes.events.map((ev, i) => (
              <div
                key={i}
                className="bg-slate-950 border border-slate-800 rounded-xl p-2.5 text-xs font-mono"
              >
                <span className="text-[10px] text-slate-500 block">{ev.timestamp}</span>
                <span className="text-rose-300">{ev.message}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3. AWS DynamoDB Scan History */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-emerald-400" />
              AWS DynamoDB (Audit History)
            </h2>
            <p className="text-xs text-slate-400">Save and query persistent scan logs</p>
          </div>
          <div className="flex items-center gap-2">
            {historyRes && <ModePill mode={historyRes.mode} />}
            <button
              onClick={async () => {
                await callAwsTool<ScanHistoryResult>("save_scan_history", {
                  target: "AdminInventoryLambdaRole-dev",
                  risk_level: "MEDIUM",
                  summary: "Logged from Next.js Control Center",
                });
                const list = await callAwsTool<ScanHistoryResult>("get_scan_history", { limit: 10 });
                if (list) setHistoryRes(list);
              }}
              className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-semibold flex items-center gap-1 cursor-pointer"
            >
              <History className="w-3.5 h-3.5" />
              Log Sample & Refresh
            </button>
          </div>
        </div>

        {historyRes && (
          <div className="space-y-1.5 max-h-[200px] overflow-y-auto">
            {historyRes.records.map((rec) => (
              <div
                key={rec.scan_id}
                className="bg-slate-900/70 border border-slate-800 rounded-xl px-3 py-2 text-xs flex items-center justify-between gap-2"
              >
                <div className="min-w-0">
                  <span className="font-mono text-white font-medium block truncate">
                    {rec.target}
                  </span>
                  <span className="text-[11px] text-slate-400 block truncate">{rec.summary}</span>
                </div>
                <span className="px-2 py-0.5 rounded bg-slate-800 text-[10px] font-mono text-amber-300 shrink-0">
                  {rec.risk_level}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 4. Amazon Bedrock */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3.5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-white flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-purple-400" />
              Amazon Bedrock (AWS AI Summary)
            </h2>
            <p className="text-xs text-slate-400">Summarize reports using Bedrock models</p>
          </div>
          {bedrockRes && <ModePill mode={bedrockRes.mode} />}
        </div>

        <textarea
          value={bedrockInput}
          onChange={(e) => setBedrockInput(e.target.value)}
          rows={3}
          className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs text-slate-200"
        />
        <button
          onClick={async () => {
            const res = await callAwsTool<BedrockResult>("summarize_with_bedrock", {
              text: bedrockInput,
            });
            if (res) setBedrockRes(res);
          }}
          className="px-3.5 py-2 rounded-lg bg-purple-500 hover:bg-purple-400 text-slate-950 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
        >
          <FileText className="w-3.5 h-3.5" />
          Summarize with Bedrock
        </button>

        {bedrockRes && (
          <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3 text-xs space-y-1">
            <p className="text-slate-200 whitespace-pre-wrap">{bedrockRes.summary}</p>
            <p className="text-[11px] text-slate-500">{bedrockRes.message}</p>
          </div>
        )}
      </div>
    </div>
  );
}
