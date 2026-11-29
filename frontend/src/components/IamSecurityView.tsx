"use client";

import React, { useEffect, useState } from "react";
import {
  AlertOctagon,
  CheckCircle,
  Loader2,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Terminal,
} from "lucide-react";

interface RoleAuditResult {
  role_name: string;
  role_arn: string;
  overall_risk_level: string;
  total_policies_audited: number;
  is_compliant: boolean;
  escalation_vectors_found: string[];
  findings: string[];
  remediation_actions: string[];
  cached: boolean;
}

interface PolicyAuditResult {
  is_compliant: boolean;
  risk_level: string;
  flagged_issues: string[];
  privilege_escalation_risk: boolean;
  hardened_recommendations: string[];
}

interface MitreResult {
  event_name: string;
  tactic_id: string;
  tactic_name: string;
  technique_id: string;
  description: string;
  recommended_mitigation: string;
}

const SAMPLE_VULNERABLE_POLICY = JSON.stringify(
  {
    Version: "2012-10-17",
    Statement: [
      {
        Effect: "Allow",
        Action: ["iam:PassRole", "ec2:RunInstances"],
        Resource: "*",
      },
    ],
  },
  null,
  2
);

function RiskBadge({ level }: { level: string }) {
  const styles: Record<string, string> = {
    CRITICAL: "bg-rose-500/15 text-rose-300 border-rose-500/40",
    HIGH: "bg-orange-500/15 text-orange-300 border-orange-500/40",
    MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/40",
    LOW: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  };
  return (
    <span
      className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${
        styles[level] || styles.MEDIUM
      }`}
    >
      {level}
    </span>
  );
}

export default function IamSecurityView({
  onError,
}: {
  onError: (msg: string | null) => void;
}) {
  const [roles, setRoles] = useState<string[]>([]);
  const [loadingRoles, setLoadingRoles] = useState(false);
  const [selectedRole, setSelectedRole] = useState<string | null>(null);
  const [roleAudit, setRoleAudit] = useState<RoleAuditResult | null>(null);
  const [auditingRole, setAuditingRole] = useState(false);
  const [auditLatency, setAuditLatency] = useState<number | null>(null);

  const [policyText, setPolicyText] = useState(SAMPLE_VULNERABLE_POLICY);
  const [policyAudit, setPolicyAudit] = useState<PolicyAuditResult | null>(null);
  const [auditingPolicy, setAuditingPolicy] = useState(false);

  const [mitreEvent, setMitreEvent] = useState("RunInstances");
  const [mitreResult, setMitreResult] = useState<MitreResult | null>(null);

  const fetchRoles = async () => {
    setLoadingRoles(true);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: "list_aws_iam_roles", args: { max_items: 25 } }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Failed to list IAM roles");
      setRoles(Array.isArray(json.data) ? json.data : []);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to list roles");
    } finally {
      setLoadingRoles(false);
    }
  };

  useEffect(() => {
    fetchRoles();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleAuditRole = async (roleName: string) => {
    setSelectedRole(roleName);
    setAuditingRole(true);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "scan_aws_iam_role",
          args: { role_name: roleName, aws_region: "us-east-1" },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Role scan failed");
      setRoleAudit(json.data as RoleAuditResult);
      setAuditLatency(json.latencyMs);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error auditing IAM role");
    } finally {
      setAuditingRole(false);
    }
  };

  const handleAuditPolicy = async () => {
    setAuditingPolicy(true);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "analyze_iam_policy",
          args: { policy_json: policyText },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "Policy analysis failed");
      setPolicyAudit(json.data as PolicyAuditResult);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error analyzing policy");
    } finally {
      setAuditingPolicy(false);
    }
  };

  const handleCorrelateMitre = async (evtName: string) => {
    setMitreEvent(evtName);
    onError(null);
    try {
      const res = await fetch("/api/mcp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "correlate_mitre_attack",
          args: { event_name: evtName },
        }),
      });
      const json = await res.json();
      if (!res.ok || !json.ok) throw new Error(json.error || "MITRE correlation failed");
      setMitreResult(json.data as MitreResult);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Error correlating event");
    }
  };

  return (
    <div className="space-y-5">
      {/* Row 1: Live AWS IAM Role Scanner */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-white flex items-center gap-2">
                <ShieldAlert className="w-4 h-4 text-cyan-400" />
                AWS IAM Roles ({roles.length})
              </h2>
              <p className="text-xs text-slate-400">Click any role to run a live Boto3 audit</p>
            </div>
            <button
              onClick={fetchRoles}
              disabled={loadingRoles}
              className="p-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer"
              title="Refresh IAM roles"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loadingRoles ? "animate-spin" : ""}`} />
            </button>
          </div>

          <div className="space-y-1.5 max-h-[340px] overflow-y-auto pr-1">
            {roles.map((role) => (
              <button
                key={role}
                onClick={() => handleAuditRole(role)}
                className={`w-full text-left px-3 py-2.5 rounded-xl border text-xs font-mono transition flex items-center justify-between cursor-pointer ${
                  selectedRole === role
                    ? "bg-cyan-500/15 border-cyan-500/40 text-cyan-200"
                    : "bg-slate-900/60 border-slate-800/80 text-slate-300 hover:border-slate-700"
                }`}
              >
                <span className="truncate">{role}</span>
                <span className="text-[10px] text-slate-400 shrink-0 ml-2">Audit →</span>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5">
          {auditingRole ? (
            <div className="h-full min-h-[280px] flex flex-col items-center justify-center gap-2 text-slate-400">
              <Loader2 className="w-6 h-6 animate-spin text-cyan-400" />
              <span className="text-xs">Auditing `{selectedRole}` via Boto3...</span>
            </div>
          ) : !roleAudit ? (
            <div className="h-full min-h-[280px] flex flex-col items-center justify-center text-center border border-dashed border-slate-800 rounded-xl p-6">
              <ShieldCheck className="w-8 h-8 text-cyan-400/70 mb-2" />
              <p className="text-sm font-medium text-slate-200">Select an IAM Role to Audit</p>
              <p className="text-xs text-slate-500 mt-1">
                Inspects Trust, Attached Managed, and Inline policies with automatic Redis 7 caching.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h3 className="text-base font-bold font-mono text-white">{roleAudit.role_name}</h3>
                  <p className="text-[11px] font-mono text-slate-400 break-all">{roleAudit.role_arn}</p>
                </div>
                <div className="flex items-center gap-2">
                  <RiskBadge level={roleAudit.overall_risk_level} />
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                      roleAudit.cached
                        ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                        : "bg-cyan-500/15 text-cyan-300 border-cyan-500/30"
                    }`}
                  >
                    {roleAudit.cached ? "⚡ CACHED" : "LIVE AWS"} ({auditLatency} ms)
                  </span>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <span className="text-[11px] text-slate-400 block">Policies Audited</span>
                  <span className="text-sm font-bold font-mono text-white">
                    {roleAudit.total_policies_audited}
                  </span>
                </div>
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5">
                  <span className="text-[11px] text-slate-400 block">Compliant</span>
                  <span
                    className={`text-sm font-bold ${
                      roleAudit.is_compliant ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {roleAudit.is_compliant ? "YES" : "NO"}
                  </span>
                </div>
                <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-2.5 col-span-2 sm:col-span-1">
                  <span className="text-[11px] text-slate-400 block">Escalations</span>
                  <span className="text-sm font-bold font-mono text-amber-300">
                    {roleAudit.escalation_vectors_found.length}
                  </span>
                </div>
              </div>

              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1.5">
                  Findings
                </h4>
                <ul className="space-y-1.5">
                  {roleAudit.findings.map((f, i) => (
                    <li
                      key={i}
                      className="text-xs text-slate-200 bg-slate-900/60 border border-slate-800 rounded-lg px-3 py-2 flex items-start gap-2"
                    >
                      {roleAudit.is_compliant ? (
                        <CheckCircle className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      ) : (
                        <AlertOctagon className="w-3.5 h-3.5 text-amber-400 shrink-0 mt-0.5" />
                      )}
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div>
                <h4 className="text-xs font-semibold uppercase tracking-wider text-emerald-400 mb-1.5">
                  Remediation Actions
                </h4>
                <ul className="space-y-1 text-xs text-slate-300 list-disc list-inside">
                  {roleAudit.remediation_actions.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Row 2: Custom Policy JSON + MITRE ATT&CK Correlator */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-white">Custom IAM Policy JSON Auditor</h3>
            <button
              onClick={handleAuditPolicy}
              disabled={auditingPolicy}
              className="px-3 py-1.5 rounded-lg bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              {auditingPolicy ? "Analyzing..." : "Analyze Policy"}
            </button>
          </div>
          <textarea
            value={policyText}
            onChange={(e) => setPolicyText(e.target.value)}
            rows={7}
            className="w-full bg-slate-950 border border-slate-800 rounded-xl p-3 text-xs font-mono text-slate-200 focus:outline-none focus:border-cyan-500"
          />
          {policyAudit && (
            <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-300">Audit Result</span>
                <RiskBadge level={policyAudit.risk_level} />
              </div>
              <ul className="text-xs text-slate-300 space-y-1 list-disc list-inside">
                {policyAudit.flagged_issues.map((issue, i) => (
                  <li key={i}>{issue}</li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 bg-[#0b1220] border border-slate-800/80 rounded-2xl p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white flex items-center gap-2">
            <Terminal className="w-4 h-4 text-amber-400" />
            MITRE ATT&CK Cloud Correlator
          </h3>
          <div className="flex flex-wrap gap-1.5">
            {["RunInstances", "CreateAccessKey", "DeleteTrail", "PassRole", "GetCallerIdentity"].map(
              (ev) => (
                <button
                  key={ev}
                  onClick={() => handleCorrelateMitre(ev)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-mono border cursor-pointer transition ${
                    mitreEvent === ev && mitreResult
                      ? "bg-amber-500/20 border-amber-500/40 text-amber-200"
                      : "bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-700"
                  }`}
                >
                  {ev}
                </button>
              )
            )}
          </div>
          {mitreResult && (
            <div className="bg-slate-900/70 border border-slate-800 rounded-xl p-3.5 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono font-bold text-amber-300">
                  {mitreResult.tactic_id} · {mitreResult.technique_id}
                </span>
                <span className="text-[11px] text-slate-400">{mitreResult.tactic_name}</span>
              </div>
              <p className="text-xs text-slate-300">{mitreResult.description}</p>
              <p className="text-xs text-emerald-300/90 border-t border-slate-800 pt-2">
                <strong className="text-emerald-400">Mitigation:</strong>{" "}
                {mitreResult.recommended_mitigation}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
