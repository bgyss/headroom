"""Deterministic feature extraction for CCR retrieval prediction."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from .events import redact_text, stable_hash

_WORD_RE = re.compile(r"\b[a-z][a-z0-9]*\b", re.IGNORECASE)
_STOP = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "what",
    "where",
    "show",
    "list",
    "need",
    "into",
    "your",
    "have",
}


@dataclass(frozen=True)
class CCRFeatureInput:
    workspace_key: str
    provider: str
    model_family: str
    client: str
    route: str
    latest_user_text: str
    system_tools: Any = None
    tool_name: str | None = None
    tool_output: Any = None
    content_type: str | None = None
    original_tokens: int | None = None
    compressed_tokens: int | None = None
    original_item_count: int | None = None
    compressed_item_count: int | None = None
    ccr_hash: str | None = None
    ccr_created_at: float | None = None
    ccr_sample: str | None = None
    prior_retrieval_rate: float | None = None


@dataclass(frozen=True)
class CCRFeatures:
    values: dict[str, float | str | int | None]
    hashes: dict[str, str] = field(default_factory=dict)
    redacted: dict[str, str] = field(default_factory=dict)


def _keywords(text: str) -> set[str]:
    return {w.lower() for w in _WORD_RE.findall(text) if len(w) >= 2 and w.lower() not in _STOP}


def lexical_overlap(query: str, sample: str | None) -> float:
    q = _keywords(query)
    if not q or not sample:
        return 0.0
    s = _keywords(sample)
    if not s:
        return 0.0
    return len(q & s) / len(q)


def extract_ccr_features(data: CCRFeatureInput, *, now: float | None = None) -> CCRFeatures:
    """Extract pure, deterministic CCR retrieval features."""

    now_value = time.time() if now is None else now
    original = max(int(data.original_tokens or 0), 0)
    compressed = max(int(data.compressed_tokens or 0), 0)
    compression_ratio = (compressed / original) if original else 0.0
    original_items = max(int(data.original_item_count or 0), 0)
    compressed_items = max(int(data.compressed_item_count or 0), 0)
    item_ratio = (compressed_items / original_items) if original_items else 0.0
    ccr_age_seconds = (
        max(now_value - data.ccr_created_at, 0.0) if data.ccr_created_at is not None else None
    )
    query_overlap = lexical_overlap(data.latest_user_text, data.ccr_sample)

    values: dict[str, float | str | int | None] = {
        "bias": 1.0,
        "workspace_key": data.workspace_key,
        "provider": data.provider,
        "model_family": data.model_family,
        "client": data.client,
        "route": data.route,
        "tool_name": data.tool_name,
        "content_type": data.content_type,
        "original_tokens": original,
        "compressed_tokens": compressed,
        "compression_ratio": compression_ratio,
        "original_item_count": original_items,
        "compressed_item_count": compressed_items,
        "item_ratio": item_ratio,
        "ccr_age_seconds": ccr_age_seconds,
        "query_overlap": query_overlap,
        "prior_retrieval_rate": float(data.prior_retrieval_rate or 0.0),
        "has_workspace": 1.0 if bool(data.workspace_key) else 0.0,
        "has_ccr_hash": 1.0 if bool(data.ccr_hash) else 0.0,
    }
    hashes = {
        "latest_user_text_hash": stable_hash(data.latest_user_text),
        "system_tools_hash": stable_hash(data.system_tools or {}),
        "tool_output_hash": stable_hash(data.tool_output or ""),
        "ccr_hash": data.ccr_hash or "",
    }
    redacted = {"latest_user_text_redacted": redact_text(data.latest_user_text)}
    return CCRFeatures(values=values, hashes=hashes, redacted=redacted)
