"""Async AWS Service Integrations: S3, CloudWatch Logs, DynamoDB, and Amazon Bedrock."""

import asyncio
from datetime import datetime, timezone
import json
from typing import Any
import uuid
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from mcp_server.config import settings

# In-memory fallback history when DynamoDB table or AWS credentials aren't configured yet
_LOCAL_SCAN_HISTORY: list[dict[str, str]] = []


class S3BucketsResult(BaseModel):
    """List of S3 buckets in the connected AWS account."""

    buckets: list[str] = Field(description="Bucket names discovered.")
    count: int = Field(description="Number of buckets.")
    mode: str = Field(description="'AWS-Live' or 'Simulated-Fallback'.")
    message: str = Field(description="Status or guidance message.")


class S3UploadResult(BaseModel):
    """Result of saving a report to Amazon S3."""

    bucket_name: str = Field(description="Target S3 bucket.")
    object_key: str = Field(description="S3 object key path.")
    s3_uri: str = Field(description="Full s3:// URI.")
    bytes_written: int = Field(description="Payload size in bytes.")
    mode: str = Field(description="'AWS-Live' or 'Simulated-Fallback'.")
    message: str = Field(description="Upload status message.")


class CloudWatchErrorsResult(BaseModel):
    """Recent error log events fetched from AWS CloudWatch Logs."""

    log_group_name: str = Field(description="CloudWatch Log Group inspected.")
    errors_found: int = Field(description="Count of matching ERROR/Exception events.")
    events: list[dict[str, str]] = Field(description="Timestamped error log entries.")
    mode: str = Field(description="'AWS-Live' or 'Simulated-Fallback'.")
    message: str = Field(description="Status or guidance message.")


class ScanHistoryEntry(BaseModel):
    """Audit or incident record stored in DynamoDB."""

    scan_id: str = Field(description="Unique scan ID.")
    timestamp: str = Field(description="ISO-8601 UTC timestamp.")
    target: str = Field(description="Audited role, service, or resource.")
    risk_level: str = Field(description="Severity or risk tier.")
    summary: str = Field(description="Short summary of findings.")


class ScanHistoryResult(BaseModel):
    """Response from saving or querying DynamoDB scan history."""

    table_name: str = Field(description="DynamoDB table name.")
    records: list[ScanHistoryEntry] = Field(description="Stored scan records.")
    mode: str = Field(description="'AWS-Live' or 'Simulated-Fallback'.")
    message: str = Field(description="Status message.")


class BedrockSummaryResult(BaseModel):
    """AI-generated summary from Amazon Bedrock."""

    model_id: str = Field(description="Amazon Bedrock model ID used.")
    summary: str = Field(description="Concise summary or remediation advice.")
    mode: str = Field(description="'AWS-Live' or 'Simulated-Fallback'.")
    message: str = Field(description="Status message.")


def _list_s3_buckets_sync(region: str) -> S3BucketsResult:
    try:
        s3 = boto3.client("s3", region_name=region)
        resp = s3.list_buckets()
        names = [b["Name"] for b in resp.get("Buckets", [])]
        return S3BucketsResult(
            buckets=names,
            count=len(names),
            mode="AWS-Live",
            message=f"Found {len(names)} S3 bucket(s) in connected AWS account.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        return S3BucketsResult(
            buckets=["mcp-audit-reports-dev", "documind-artifacts-bucket"],
            count=2,
            mode="Simulated-Fallback",
            message=f"AWS S3 unavailable ({type(e).__name__}); returning sample buckets.",
        )


async def list_s3_buckets(aws_region: str | None = None) -> S3BucketsResult:
    """Lists S3 buckets in the connected AWS account asynchronously."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(_list_s3_buckets_sync, region)


def _save_report_to_s3_sync(
    bucket_name: str, report_key: str, content: str, region: str
) -> S3UploadResult:
    payload = content.encode("utf-8")
    s3_uri = f"s3://{bucket_name}/{report_key}"
    try:
        s3 = boto3.client("s3", region_name=region)
        content_type = "application/json" if report_key.endswith(".json") else "text/markdown"
        s3.put_object(
            Bucket=bucket_name,
            Key=report_key,
            Body=payload,
            ContentType=content_type,
        )
        return S3UploadResult(
            bucket_name=bucket_name,
            object_key=report_key,
            s3_uri=s3_uri,
            bytes_written=len(payload),
            mode="AWS-Live",
            message=f"Uploaded report successfully to {s3_uri}.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        return S3UploadResult(
            bucket_name=bucket_name,
            object_key=report_key,
            s3_uri=s3_uri,
            bytes_written=len(payload),
            mode="Simulated-Fallback",
            message=f"Simulated S3 upload ({type(e).__name__}: check AWS keys & bucket permissions).",
        )


async def save_report_to_s3(
    bucket_name: str,
    report_key: str,
    content: str,
    aws_region: str | None = None,
) -> S3UploadResult:
    """Saves a security or blast-radius report to an Amazon S3 bucket."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(_save_report_to_s3_sync, bucket_name, report_key, content, region)


def _fetch_cloudwatch_errors_sync(
    log_group_name: str, limit: int, region: str
) -> CloudWatchErrorsResult:
    try:
        logs = boto3.client("logs", region_name=region)
        resp = logs.filter_log_events(
            logGroupName=log_group_name,
            filterPattern="?ERROR ?Exception ?CRITICAL",
            limit=limit,
        )
        events = [
            {
                "timestamp": datetime.fromtimestamp(
                    e["timestamp"] / 1000.0, tz=timezone.utc
                ).isoformat(),
                "message": e.get("message", "").strip(),
            }
            for e in resp.get("events", [])
        ]
        return CloudWatchErrorsResult(
            log_group_name=log_group_name,
            errors_found=len(events),
            events=events,
            mode="AWS-Live",
            message=f"Fetched {len(events)} error event(s) from {log_group_name}.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        sample = [
            {
                "timestamp": datetime.now(tz=timezone.utc).isoformat(),
                "message": f"[SAMPLE] ERROR Timeout connecting to downstream payment-service ({type(e).__name__})",
            }
        ]
        return CloudWatchErrorsResult(
            log_group_name=log_group_name,
            errors_found=len(sample),
            events=sample,
            mode="Simulated-Fallback",
            message=f"CloudWatch unavailable ({type(e).__name__}); returning sample log entry.",
        )


async def fetch_cloudwatch_errors(
    log_group_name: str = "/aws/lambda/default",
    limit: int = 20,
    aws_region: str | None = None,
) -> CloudWatchErrorsResult:
    """Pulls recent ERROR / Exception log events from an AWS CloudWatch Log Group."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(_fetch_cloudwatch_errors_sync, log_group_name, limit, region)


def _save_scan_history_sync(
    table_name: str, target: str, risk_level: str, summary: str, region: str
) -> ScanHistoryResult:
    entry = {
        "scan_id": str(uuid.uuid4())[:8],
        "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        "target": target,
        "risk_level": risk_level,
        "summary": summary,
    }
    try:
        ddb = boto3.resource("dynamodb", region_name=region)
        table = ddb.Table(table_name)
        table.put_item(Item=entry)
        return ScanHistoryResult(
            table_name=table_name,
            records=[ScanHistoryEntry(**entry)],
            mode="AWS-Live",
            message=f"Saved scan record {entry['scan_id']} to DynamoDB table '{table_name}'.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        _LOCAL_SCAN_HISTORY.insert(0, entry)
        return ScanHistoryResult(
            table_name=table_name,
            records=[ScanHistoryEntry(**entry)],
            mode="Simulated-Fallback",
            message=f"Saved to local history fallback ({type(e).__name__}).",
        )


async def save_scan_history(
    target: str,
    risk_level: str,
    summary: str,
    table_name: str = "mcp_scan_history",
    aws_region: str | None = None,
) -> ScanHistoryResult:
    """Persists an IAM audit or outage scan record into AWS DynamoDB."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(
        _save_scan_history_sync, table_name, target, risk_level, summary, region
    )


def _get_scan_history_sync(table_name: str, limit: int, region: str) -> ScanHistoryResult:
    try:
        ddb = boto3.resource("dynamodb", region_name=region)
        table = ddb.Table(table_name)
        resp = table.scan(Limit=limit)
        items = [
            ScanHistoryEntry(
                scan_id=str(i.get("scan_id", "")),
                timestamp=str(i.get("timestamp", "")),
                target=str(i.get("target", "")),
                risk_level=str(i.get("risk_level", "UNKNOWN")),
                summary=str(i.get("summary", "")),
            )
            for i in resp.get("Items", [])
        ]
        return ScanHistoryResult(
            table_name=table_name,
            records=items,
            mode="AWS-Live",
            message=f"Loaded {len(items)} record(s) from DynamoDB '{table_name}'.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        items = [ScanHistoryEntry(**i) for i in _LOCAL_SCAN_HISTORY[:limit]]
        return ScanHistoryResult(
            table_name=table_name,
            records=items,
            mode="Simulated-Fallback",
            message=f"Loaded {len(items)} record(s) from local history fallback ({type(e).__name__}).",
        )


async def get_scan_history(
    table_name: str = "mcp_scan_history",
    limit: int = 20,
    aws_region: str | None = None,
) -> ScanHistoryResult:
    """Retrieves recent audit and outage scan history from AWS DynamoDB."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(_get_scan_history_sync, table_name, limit, region)


def _summarize_with_bedrock_sync(text: str, model_id: str, region: str) -> BedrockSummaryResult:
    try:
        client = boto3.client("bedrock-runtime", region_name=region)
        body = json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 300,
            "messages": [
                {
                    "role": "user",
                    "content": f"Summarize this cloud security / incident report in 3 concise bullet points:\n\n{text}",
                }
            ],
        })
        resp = client.invoke_model(modelId=model_id, body=body)
        payload = json.loads(resp["body"].read().decode("utf-8"))
        summary_text = payload.get("content", [{}])[0].get("text", "").strip()
        return BedrockSummaryResult(
            model_id=model_id,
            summary=summary_text or "Bedrock returned an empty response.",
            mode="AWS-Live",
            message="Generated summary via Amazon Bedrock.",
        )
    except (NoCredentialsError, ClientError, BotoCoreError) as e:
        preview = text.strip().replace("\n", " ")[:180]
        return BedrockSummaryResult(
            model_id=model_id,
            summary=f"[Simulated Bedrock Summary] Reviewed payload ({len(text)} chars): {preview}...",
            mode="Simulated-Fallback",
            message=f"Bedrock unavailable ({type(e).__name__}: enable model access in AWS Bedrock console).",
        )


async def summarize_with_bedrock(
    text: str,
    model_id: str = "anthropic.claude-3-haiku-20240307-v1:0",
    aws_region: str | None = None,
) -> BedrockSummaryResult:
    """Summarizes an audit or incident report using Amazon Bedrock."""
    region = aws_region or settings.aws_region
    return await asyncio.to_thread(_summarize_with_bedrock_sync, text, model_id, region)


def register_aws_services_tools(mcp: MCPServer) -> None:
    """Register AWS S3, CloudWatch Logs, DynamoDB, and Bedrock tools."""
    mcp.tool(
        name="list_s3_buckets",
        description="Lists Amazon S3 buckets in the connected AWS account.",
    )(list_s3_buckets)

    mcp.tool(
        name="save_report_to_s3",
        description="Uploads an IAM audit or blast-radius report to an Amazon S3 bucket.",
    )(save_report_to_s3)

    mcp.tool(
        name="fetch_cloudwatch_errors",
        description="Fetches recent ERROR/Exception log events from an AWS CloudWatch Log Group.",
    )(fetch_cloudwatch_errors)

    mcp.tool(
        name="save_scan_history",
        description="Saves an IAM audit or outage scan record to AWS DynamoDB.",
    )(save_scan_history)

    mcp.tool(
        name="get_scan_history",
        description="Retrieves past scan history records from AWS DynamoDB.",
    )(get_scan_history)

    mcp.tool(
        name="summarize_with_bedrock",
        description="Summarizes security or incident reports using Amazon Bedrock.",
    )(summarize_with_bedrock)
