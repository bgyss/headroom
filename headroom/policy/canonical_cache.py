"""Shadow-only canonical cache key builder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .events import stable_hash


@dataclass(frozen=True)
class CanonicalCacheKeyInput:
    model_family: str
    normalized_system_tools_hash: str
    workspace_key: str
    policy_version: str
    normalized_latest_user_intent: str
    normalized_tool_output_shape: Any
    memory_policy_version: str


def build_canonical_cache_key(data: CanonicalCacheKeyInput) -> str:
    return stable_hash(
        {
            "v": "canonical_response_cache_v1",
            "model_family": data.model_family,
            "normalized_system_tools_hash": data.normalized_system_tools_hash,
            "workspace_key": data.workspace_key,
            "policy_version": data.policy_version,
            "normalized_latest_user_intent": data.normalized_latest_user_intent,
            "normalized_tool_output_shape": data.normalized_tool_output_shape,
            "memory_policy_version": data.memory_policy_version,
        }
    )
