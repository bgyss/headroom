"""Policy event data and privacy helpers."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any

_SECRET_VALUE_RE = re.compile(
    r"(?i)\b([A-Z0-9_-]*(?:API[_-]?KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL|AUTH)[A-Z0-9_-]*)"
    r"(\s*[:=]\s*)([\"']?)([^\"'\s,}]+)"
)
_AUTH_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{12,}")
_OPENAI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{12,}\b")


def now_ms() -> int:
    return int(time.time() * 1000)


def stable_hash(value: Any) -> str:
    """Return a deterministic SHA-256 hash for JSON-like values."""

    if isinstance(value, bytes):
        payload = value
    elif isinstance(value, str):
        payload = value.encode("utf-8", errors="replace")
    else:
        payload = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            default=str,
        ).encode("utf-8", errors="replace")
    return hashlib.sha256(payload).hexdigest()


def redact_text(text: str, *, max_chars: int = 240) -> str:
    """Return a short redacted snippet suitable for policy event rows."""

    redacted = _AUTH_RE.sub(r"\1 [REDACTED]", text)
    redacted = _SECRET_VALUE_RE.sub(r"\1\2\3[REDACTED]", redacted)
    redacted = _OPENAI_KEY_RE.sub("sk-[REDACTED]", redacted)
    redacted = " ".join(redacted.split())
    return redacted[:max_chars]


@dataclass(frozen=True)
class PolicyTurnEvent:
    workspace_key: str
    request_shape_hash: str
    system_tools_hash: str
    id: str = ""
    ts: int = 0
    session_id: str | None = None
    turn_id: str | None = None
    model_family: str | None = None
    provider: str | None = None
    client: str | None = None
    route: str | None = None
    policy_version: str | None = None
    latest_user_text_hash: str | None = None
    latest_user_text_redacted: str | None = None
    had_tool_outputs: bool = False
    upstream_called: bool = False
    output_tokens: int | None = None
    input_tokens_optimized: int | None = None
    cache_read_tokens: int | None = None
    total_latency_ms: float | None = None

    def row(self) -> dict[str, Any]:
        data = asdict(self)
        data["id"] = data["id"] or str(uuid.uuid4())
        data["ts"] = data["ts"] or now_ms()
        data["had_tool_outputs"] = int(self.had_tool_outputs)
        data["upstream_called"] = int(self.upstream_called)
        return data


@dataclass(frozen=True)
class PolicyToolOutputEvent:
    turn_id: str
    tool_output_hash: str
    id: str = ""
    tool_name: str | None = None
    schema_hash: str | None = None
    content_type: str | None = None
    original_tokens: int | None = None
    compressed_tokens: int | None = None
    compression_strategy: str | None = None
    ccr_hash: str | None = None
    ccr_original_item_count: int | None = None
    ccr_compressed_item_count: int | None = None

    def row(self) -> dict[str, Any]:
        data = asdict(self)
        data["id"] = data["id"] or str(uuid.uuid4())
        return data


@dataclass(frozen=True)
class PolicyLabelEvent:
    turn_id: str
    ccr_retrieved: bool = False
    ccr_retrieval_type: str | None = None
    ccr_retrieval_count: int = 0
    cache_response_safe: bool | None = None
    user_corrected_next_turn: bool | None = None
    tool_rerun_next_turn: bool | None = None
    routine_turn_class: str | None = None
    downstream_diverged: bool | None = None

    def row(self) -> dict[str, Any]:
        data = asdict(self)
        for key in (
            "ccr_retrieved",
            "cache_response_safe",
            "user_corrected_next_turn",
            "tool_rerun_next_turn",
            "downstream_diverged",
        ):
            if data[key] is not None:
                data[key] = int(bool(data[key]))
        return data


@dataclass(frozen=True)
class PolicyShadowDecisionEvent:
    turn_id: str
    policy_version: str
    decision_type: str
    action: str
    confidence: float
    would_act: bool
    acted: bool = False
    id: str = ""
    ts: int = 0
    reason: str | None = None
    metadata_json: str | None = None

    def row(self) -> dict[str, Any]:
        data = asdict(self)
        data["id"] = data["id"] or str(uuid.uuid4())
        data["ts"] = data["ts"] or now_ms()
        data["would_act"] = int(self.would_act)
        data["acted"] = int(self.acted)
        return data
