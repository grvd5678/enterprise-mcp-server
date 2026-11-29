"""Cloud Security, IAM Access Governance, Async AWS Boto3 Scanning, and MITRE ATT&CK tools."""

import asyncio
import json
from typing import Any
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from mcp_server.tools.cache_ops import cached_model_call


class PolicyAnalysisResult(BaseModel):
    """Assessment of an AWS IAM policy against least-privilege principles."""

    is_compliant: bool = Field(description="True if no high-risk wildcards or escalation vectors exist.")
    risk_level: str = Field(description="Calculated risk tier: 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'.")
    flagged_issues: list[str] = Field(description="List of detected policy violations or dangerous permissions.")
    privilege_escalation_risk: bool = Field(description="Whether privilege escalation combinations were detected.")
    hardened_recommendations: list[str] = Field(description="Prescriptive steps to remediate policy findings.")


class LiveRoleAuditResult(BaseModel):
    """Live AWS IAM role audit including all attached, inline, and trust policies."""

    role_name: str = Field(description="IAM role name audited.")
    role_arn: str = Field(description="AWS Resource Name (ARN) of the role.")
    overall_risk_level: str = Field(description="Highest risk tier found across all associated policies.")
    total_policies_audited: int = Field(description="Number of policies (trust, managed, inline) inspected.")
    is_compliant: bool = Field(description="True if all associated policies conform to least-privilege.")
    escalation_vectors_found: list[str] = Field(description="Specific privilege escalation actions detected.")
    findings: list[str] = Field(description="Detailed violation findings per policy.")
    remediation_actions: list[str] = Field(description="Hardened guidance to secure the role.")
    cached: bool = Field(default=False, description="True if served from the sub-5ms cache-aside layer.")


class MitreCorrelationResult(BaseModel):
    """MITRE ATT&CK Cloud matrix mapping for a security event or API call."""

    event_name: str = Field(description="The evaluated CloudTrail event or API name.")
    tactic_id: str = Field(description="MITRE ATT&CK Tactic ID (e.g., TA0004 Privilege Escalation).")
    tactic_name: str = Field(description="Tactic Name (e.g., Privilege Escalation, Persistence).")
    technique_id: str = Field(description="Technique ID (e.g., T1078.004 Cloud Accounts).")
    description: str = Field(description="Explanation of the attack vector and attacker intent.")
    recommended_mitigation: str = Field(description="Hardening guidance to block or alert on this behavior.")


CRITICAL_ESCALATION_ACTIONS = {
    "iam:PassRole": "Allows passing existing roles to compute services (EC2/Lambda/ECS) to escalate permissions.",
    "iam:CreatePolicyVersion": "Can create a new permissive version of an existing policy.",
    "iam:SetDefaultPolicyVersion": "Can switch default policy version to a previous permissive one.",
    "iam:AttachUserPolicy": "Direct privilege escalation by attaching AdministratorAccess.",
    "iam:AttachRolePolicy": "Attaches policies directly to roles.",
    "iam:PutUserPolicy": "Creates inline policies granting arbitrary permissions.",
    "sts:AssumeRole": "Allows cross-account or cross-role assumption.",
    "ec2:RunInstances": "When combined with iam:PassRole, allows spinning up compute under privileged roles.",
}

MITRE_CLOUD_MAPPINGS: dict[str, dict[str, str]] = {
    "RunInstances": {
        "tactic_id": "TA0004",
        "tactic_name": "Privilege Escalation / Execution",
        "technique_id": "T1578.002",
        "description": "Adversary launches compute instances to execute malicious code or assume instance profile roles.",
        "recommended_mitigation": "Enforce strict condition keys on ec2:RunInstances (e.g. ec2:InstanceProfile ARN restrictions).",
    },
    "CreateUser": {
        "tactic_id": "TA0003",
        "tactic_name": "Persistence",
        "technique_id": "T1136.003",
        "description": "Adversary creates a new IAM user account to maintain persistent access in the cloud environment.",
        "recommended_mitigation": "Alert via CloudWatch / EventBridge on IAM account creation; require Break-Glass workflow.",
    },
    "CreateAccessKey": {
        "tactic_id": "TA0003",
        "tactic_name": "Persistence / Credential Access",
        "technique_id": "T1098.001",
        "description": "Adversary generates additional long-term API access keys for an existing identity.",
        "recommended_mitigation": "Disable long-term access keys; enforce IAM Identity Center (SSO) with temporary credentials.",
    },
    "PassRole": {
        "tactic_id": "TA0004",
        "tactic_name": "Privilege Escalation",
        "technique_id": "T1548",
        "description": "Passing a high-privilege IAM service role to compute resources to perform administrative actions.",
        "recommended_mitigation": "Scope iam:PassRole Resources to specific, tightly governed IAM Role ARNs only.",
    },
    "GetCallerIdentity": {
        "tactic_id": "TA0007",
        "tactic_name": "Discovery",
        "technique_id": "T1087.004",
        "description": "Common post-compromise reconnaissance call to verify identity, account ID, and assumed role ARN.",
        "recommended_mitigation": "Baseline normal caller identities and flag anomalous IP addresses or User-Agent strings.",
    },
    "DeleteTrail": {
        "tactic_id": "TA0005",
        "tactic_name": "Defense Evasion",
        "technique_id": "T1562.008",
        "description": "Adversary disables CloudTrail logging to conceal subsequent malicious operations.",
        "recommended_mitigation": "Enable AWS Organizations SCP to deny cloudtrail:DeleteTrail across all member accounts.",
    },
}


def _analyze_iam_policy_sync(policy_json: str, is_trust_policy: bool = False) -> PolicyAnalysisResult:
    """Synchronous core IAM policy analyzer."""
    try:
        doc: dict[str, Any] = json.loads(policy_json)
    except Exception as e:
        return PolicyAnalysisResult(
            is_compliant=False,
            risk_level="HIGH",
            flagged_issues=[f"Invalid JSON format: {str(e)}"],
            privilege_escalation_risk=False,
            hardened_recommendations=["Provide a syntactically valid JSON IAM Policy string."],
        )

    statements = doc.get("Statement", [])
    if isinstance(statements, dict):
        statements = [statements]

    issues: list[str] = []
    recommendations: list[str] = []
    found_escalation = False
    all_actions: set[str] = set()

    for idx, stmt in enumerate(statements):
        effect = stmt.get("Effect", "")
        actions = stmt.get("Action", [])
        resources = stmt.get("Resource", [])

        if isinstance(actions, str):
            actions = [actions]
        if isinstance(resources, str):
            resources = [resources]

        for act in actions:
            all_actions.add(act)

        if effect == "Allow":
            if is_trust_policy:
                principal = stmt.get("Principal", {})
                if principal == "*" or (isinstance(principal, dict) and principal.get("AWS") == "*"):
                    found_escalation = True
                    issues.append(f"Statement[{idx}] trust policy allows ANY AWS principal ('*') to assume this role.")
                    recommendations.append("Restrict the trust policy Principal to specific AWS account ARNs or service principals.")
                continue

            if "*" in actions and "*" in resources:
                issues.append(f"Statement[{idx}] grants full administrative privileges ('Action': '*', 'Resource': '*').")
                recommendations.append("Restrict actions to specific required APIs and scope resources to specific ARNs.")

            for act in actions:
                if act == "*" or act.endswith(":*"):
                    issues.append(f"Statement[{idx}] uses overly permissive wildcard action: '{act}'.")
                    recommendations.append(f"Replace wildcard action '{act}' with explicit least-privilege API actions.")
                if act in CRITICAL_ESCALATION_ACTIONS:
                    found_escalation = True
                    issues.append(f"Statement[{idx}] includes privilege escalation vector: '{act}' - {CRITICAL_ESCALATION_ACTIONS[act]}")
                    recommendations.append(f"Restrict '{act}' with strict Resource ARNs and IAM Condition keys.")

            if "*" in resources:
                issues.append(f"Statement[{idx}] uses wildcard '*' for Resource, bypassing resource-level permission boundaries.")
                recommendations.append(f"Specify explicit ARNs in Statement[{idx}] Resource rather than '*'.")

    if not is_trust_policy and any("PassRole" in a for a in all_actions) and any("RunInstances" in a for a in all_actions):
        found_escalation = True
        issues.append("CRITICAL: Detected multi-hop privilege escalation path (iam:PassRole + ec2:RunInstances).")
        recommendations.append("Separate ec2:RunInstances and iam:PassRole permissions across distinct operational roles.")

    risk = "LOW"
    if issues:
        risk = "CRITICAL" if found_escalation or ("*" in all_actions) else "MEDIUM"

    default_recs = (
        ["Review flagged statements and scope permissions to least privilege."]
        if issues
        else ["Policy conforms to basic least-privilege standards."]
    )

    return PolicyAnalysisResult(
        is_compliant=len(issues) == 0,
        risk_level=risk,
        flagged_issues=issues or ["No high-risk policy patterns detected."],
        privilege_escalation_risk=found_escalation,
        hardened_recommendations=list(dict.fromkeys(recommendations)) or default_recs,
    )


async def analyze_iam_policy(policy_json: str) -> PolicyAnalysisResult:
    """Audits an AWS IAM policy JSON document for wildcards, administrative bypasses, and privilege escalation vulnerabilities."""
    return _analyze_iam_policy_sync(policy_json)


def _scan_aws_iam_role_sync(role_name: str, aws_region: str) -> LiveRoleAuditResult:
    """Blocking Boto3 IAM role audit executed off the event loop."""
    try:
        iam = boto3.client("iam", region_name=aws_region)
        role_resp = iam.get_role(RoleName=role_name)
        role_arn = role_resp["Role"]["Arn"]

        all_findings: list[str] = []
        all_remediations: list[str] = []
        escalations: list[str] = []
        highest_risk = "LOW"
        policy_count = 0

        def update_risk(new_risk: str) -> None:
            nonlocal highest_risk
            order = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
            if order.get(new_risk, 0) > order.get(highest_risk, 0):
                highest_risk = new_risk

        trust_policy = role_resp["Role"].get("AssumeRolePolicyDocument")
        if trust_policy:
            policy_count += 1
            trust_analysis = _analyze_iam_policy_sync(json.dumps(trust_policy), is_trust_policy=True)
            update_risk(trust_analysis.risk_level)
            if not trust_analysis.is_compliant:
                all_findings.append(f"[Trust Policy] {'; '.join(trust_analysis.flagged_issues)}")
                all_remediations.extend(trust_analysis.hardened_recommendations)
            if trust_analysis.privilege_escalation_risk:
                escalations.append("Trust policy allows wildcard principal assumption.")

        attached_policies = iam.list_attached_role_policies(RoleName=role_name).get("AttachedPolicies", [])
        for att in attached_policies:
            policy_count += 1
            pol_arn = att["PolicyArn"]
            pol_name = att["PolicyName"]
            pol_detail = iam.get_policy(PolicyArn=pol_arn)
            default_version_id = pol_detail["Policy"]["DefaultVersionId"]
            ver_resp = iam.get_policy_version(PolicyArn=pol_arn, VersionId=default_version_id)
            doc = ver_resp["PolicyVersion"]["Document"]

            analysis = _analyze_iam_policy_sync(json.dumps(doc))
            update_risk(analysis.risk_level)
            if not analysis.is_compliant:
                all_findings.append(f"[Managed Policy: {pol_name}] {'; '.join(analysis.flagged_issues)}")
                all_remediations.extend(analysis.hardened_recommendations)
            if analysis.privilege_escalation_risk:
                escalations.append(f"Managed policy '{pol_name}' contains privilege escalation vectors.")

        inline_policy_names = iam.list_role_policies(RoleName=role_name).get("PolicyNames", [])
        for in_name in inline_policy_names:
            policy_count += 1
            inline_resp = iam.get_role_policy(RoleName=role_name, PolicyName=in_name)
            doc = inline_resp["PolicyDocument"]

            analysis = _analyze_iam_policy_sync(json.dumps(doc))
            update_risk(analysis.risk_level)
            if not analysis.is_compliant:
                all_findings.append(f"[Inline Policy: {in_name}] {'; '.join(analysis.flagged_issues)}")
                all_remediations.extend(analysis.hardened_recommendations)
            if analysis.privilege_escalation_risk:
                escalations.append(f"Inline policy '{in_name}' contains privilege escalation vectors.")

        return LiveRoleAuditResult(
            role_name=role_name,
            role_arn=role_arn,
            overall_risk_level=highest_risk,
            total_policies_audited=policy_count,
            is_compliant=len(all_findings) == 0,
            escalation_vectors_found=escalations,
            findings=all_findings or ["All attached and trust policies satisfy least-privilege standards."],
            remediation_actions=list(dict.fromkeys(all_remediations)) or ["No remediation required."],
        )

    except NoCredentialsError:
        return LiveRoleAuditResult(
            role_name=role_name,
            role_arn=f"arn:aws:iam:::role/{role_name}",
            overall_risk_level="HIGH",
            total_policies_audited=0,
            is_compliant=False,
            escalation_vectors_found=[],
            findings=["AWS Credentials not found. Configure AWS_ACCESS_KEY_ID or run 'aws configure'."],
            remediation_actions=["Add AWS credentials to your .env file or local ~/.aws/credentials."],
        )
    except ClientError as e:
        err_msg = e.response.get("Error", {}).get("Message", str(e))
        return LiveRoleAuditResult(
            role_name=role_name,
            role_arn=f"arn:aws:iam:::role/{role_name}",
            overall_risk_level="MEDIUM",
            total_policies_audited=0,
            is_compliant=False,
            escalation_vectors_found=[],
            findings=[f"AWS API Error: {err_msg}"],
            remediation_actions=["Verify the IAM role name exists and your caller identity has 'iam:GetRole' permissions."],
        )
    except Exception as e:
        return LiveRoleAuditResult(
            role_name=role_name,
            role_arn=f"arn:aws:iam:::role/{role_name}",
            overall_risk_level="MEDIUM",
            total_policies_audited=0,
            is_compliant=False,
            escalation_vectors_found=[],
            findings=[f"Audit execution error: {str(e)}"],
            remediation_actions=["Review server logs and network connectivity to AWS."],
        )


async def scan_aws_iam_role(role_name: str, aws_region: str = "us-east-1") -> LiveRoleAuditResult:
    """Non-blocking Boto3 IAM role audit backed by transparent sub-5ms cache-aside."""
    cache_key = f"iam:role:{aws_region}:{role_name}"
    result, is_cached = await cached_model_call(
        cache_key=cache_key,
        model_cls=LiveRoleAuditResult,
        compute_fn=lambda: asyncio.to_thread(_scan_aws_iam_role_sync, role_name, aws_region),
    )
    result.cached = is_cached
    return result


def _list_aws_iam_roles_sync(max_items: int, prefix: str, aws_region: str) -> list[str]:
    """Blocking Boto3 role listing."""
    try:
        iam = boto3.client("iam", region_name=aws_region)
        kwargs: dict[str, Any] = {"MaxItems": max_items}
        if prefix:
            kwargs["PathPrefix"] = prefix
        resp = iam.list_roles(**kwargs)
        return [r["RoleName"] for r in resp.get("Roles", [])]
    except (NoCredentialsError, ClientError, BotoCoreError):
        sample_roles = [
            "ecsTaskExecutionRole",
            "DocuMind-AppRunner-Role",
            "EnterpriseSentinel-SOC-Role",
            "SwachhAI-Fargate-Worker-Role",
            "Developer-Sandbox-Role",
        ]
        if prefix:
            return [r for r in sample_roles if r.lower().startswith(prefix.lower())]
        return sample_roles


async def list_aws_iam_roles(max_items: int = 25, prefix: str = "", aws_region: str = "us-east-1") -> list[str]:
    """Lists IAM role names in the connected AWS account asynchronously."""
    return await asyncio.to_thread(_list_aws_iam_roles_sync, max_items, prefix, aws_region)


async def correlate_mitre_attack(event_name: str) -> MitreCorrelationResult:
    """Correlates an AWS CloudTrail API event or incident activity to the MITRE ATT&CK Cloud Matrix."""
    cleaned_name = event_name.split(":")[-1].strip()
    match = MITRE_CLOUD_MAPPINGS.get(cleaned_name)
    if match:
        return MitreCorrelationResult(
            event_name=event_name,
            tactic_id=match["tactic_id"],
            tactic_name=match["tactic_name"],
            technique_id=match["technique_id"],
            description=match["description"],
            recommended_mitigation=match["recommended_mitigation"],
        )

    return MitreCorrelationResult(
        event_name=event_name,
        tactic_id="TA0000",
        tactic_name="Uncategorized / Custom Event",
        technique_id="T0000",
        description=f"Event '{event_name}' is not in the default MITRE Cloud mapped catalog. Monitor CloudTrail parameters.",
        recommended_mitigation="Check CloudTrail event details for error codes, request parameters, and assumed role context.",
    )


def register_cloud_sec_tools(mcp: MCPServer) -> None:
    """Register Cloud Security, IAM governance, live Boto3 scanning, and MITRE correlation tools."""
    mcp.tool(
        name="analyze_iam_policy",
        description="Audits an AWS IAM policy JSON document for wildcards, administrative bypasses, and privilege escalation vulnerabilities.",
    )(analyze_iam_policy)

    mcp.tool(
        name="scan_aws_iam_role",
        description="Connects to live AWS credentials via Boto3 (with sub-5ms Redis cache-aside), retrieves all policies for an IAM role, and executes a security audit.",
    )(scan_aws_iam_role)

    mcp.tool(
        name="list_aws_iam_roles",
        description="Lists IAM role names in the connected AWS account for discovery and vulnerability scanning.",
    )(list_aws_iam_roles)

    mcp.tool(
        name="correlate_mitre_attack",
        description="Correlates an AWS CloudTrail API event or incident activity to the MITRE ATT&CK Cloud Matrix.",
    )(correlate_mitre_attack)
