"""RAG Operations, Hybrid Retrieval (RRF), and Guardrail Evaluation tools."""

import re
from typing import Any
from pydantic import BaseModel, Field

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer


class RRFDocumentRank(BaseModel):
    """Result item scored and ranked via Reciprocal Rank Fusion."""

    doc_id: str = Field(description="Unique identifier of the document chunk.")
    rrf_score: float = Field(description="Combined reciprocal rank fusion score (higher is better).")
    dense_rank: int | None = Field(description="Rank position in dense vector retrieval (1-indexed).")
    sparse_rank: int | None = Field(description="Rank position in sparse/BM25 retrieval (1-indexed).")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Associated document metadata.")


class GroundingEvaluationResult(BaseModel):
    """Evaluation of response grounding against source context to flag hallucination."""

    faithfulness_score: float = Field(description="Faithfulness/grounding score from 0.0 to 1.0.")
    grounded_tokens_ratio: float = Field(description="Ratio of generated key tokens present in the source.")
    ungrounded_tokens: list[str] = Field(description="Key nouns or terms in the response not found in the source context.")
    is_faithful: bool = Field(description="True if faithfulness exceeds the safety threshold (default 0.75).")
    recommendation: str = Field(description="Action recommendation for the agent.")


async def compute_reciprocal_rank_fusion(
    dense_rankings: list[str],
    sparse_rankings: list[str],
    k: int = 60,
) -> list[RRFDocumentRank]:
    """Compute Reciprocal Rank Fusion over ordered lists of document IDs."""
    scores: dict[str, float] = {}
    dense_map: dict[str, int] = {doc_id: rank + 1 for rank, doc_id in enumerate(dense_rankings)}
    sparse_map: dict[str, int] = {doc_id: rank + 1 for rank, doc_id in enumerate(sparse_rankings)}

    all_doc_ids = set(dense_map.keys()) | set(sparse_map.keys())

    for doc_id in all_doc_ids:
        score = 0.0
        if doc_id in dense_map:
            score += 1.0 / (k + dense_map[doc_id])
        if doc_id in sparse_map:
            score += 1.0 / (k + sparse_map[doc_id])
        scores[doc_id] = score

    sorted_docs = sorted(scores.items(), key=lambda item: item[1], reverse=True)

    return [
        RRFDocumentRank(
            doc_id=doc_id,
            rrf_score=round(score, 6),
            dense_rank=dense_map.get(doc_id),
            sparse_rank=sparse_map.get(doc_id),
            metadata={},
        )
        for doc_id, score in sorted_docs
    ]


async def evaluate_context_grounding(
    reference_context: str,
    generated_response: str,
    threshold: float = 0.70,
) -> GroundingEvaluationResult:
    """Verifies that generated responses are strictly grounded in retrieved reference context."""
    def tokenize(text: str) -> set[str]:
        words = re.findall(r"\b[A-Za-z0-9_-]{3,}\b", text.lower())
        stop_words = {
            "the", "and", "for", "that", "this", "with", "from", "are", "was",
            "were", "have", "has", "had", "which", "about", "into", "been", "their",
        }
        return {w for w in words if w not in stop_words}

    source_tokens = tokenize(reference_context)
    resp_tokens = tokenize(generated_response)

    if not resp_tokens:
        return GroundingEvaluationResult(
            faithfulness_score=1.0,
            grounded_tokens_ratio=1.0,
            ungrounded_tokens=[],
            is_faithful=True,
            recommendation="Response is empty or contains no content words.",
        )

    grounded = resp_tokens.intersection(source_tokens)
    ungrounded = resp_tokens - source_tokens
    ratio = len(grounded) / len(resp_tokens)

    is_faithful = ratio >= threshold

    rec = (
        "Response is sufficiently grounded in retrieved context."
        if is_faithful
        else f"Low grounding ratio ({ratio:.1%}). Flag potential hallucination. Cross-check ungrounded terms."
    )

    return GroundingEvaluationResult(
        faithfulness_score=round(ratio, 4),
        grounded_tokens_ratio=round(ratio, 4),
        ungrounded_tokens=sorted(list(ungrounded))[:15],
        is_faithful=is_faithful,
        recommendation=rec,
    )


def register_rag_tools(mcp: MCPServer) -> None:
    """Register RAG and Guardrail tools."""
    mcp.tool(
        name="compute_reciprocal_rank_fusion",
        description="Fuses dense semantic vector ranks and sparse keyword (BM25) ranks using Reciprocal Rank Fusion (RRF: score = sum(1 / (k + rank))).",
    )(compute_reciprocal_rank_fusion)

    mcp.tool(
        name="evaluate_context_grounding",
        description="Verifies that generated responses are strictly grounded in retrieved reference context, preventing hallucinations.",
    )(evaluate_context_grounding)
