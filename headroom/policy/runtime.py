"""Proxy-facing policy runtime helpers."""

from __future__ import annotations

import json
import os
from dataclasses import replace
from typing import Any

from .artifact import load_policy_artifacts
from .events import PolicyLabelEvent, PolicyShadowDecisionEvent
from .features import CCRFeatureInput, extract_ccr_features
from .scorer import PolicyDecision, PolicyScorer
from .store import PolicyEventStore, env_truthy

POLICY_ENABLED_ENV = "HEADROOM_POLICY_ENABLED"
POLICY_DIR_ENV = "HEADROOM_POLICY_DIR"
POLICY_MODE_ENV = "HEADROOM_POLICY_MODE"
POLICY_ACTIVE_CCR_ENV = "HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND"
POLICY_MAX_CHARS_ENV = "HEADROOM_POLICY_CCR_MAX_CHARS"

_SECRET_CONTEXT_MARKERS = (
    "api_key",
    "apikey",
    "secret",
    "token",
    "password",
    "authorization",
    "credential",
    "private_key",
    "payment",
    "credit card",
    "delete ",
    "destroy ",
    "drop table",
)


def policy_mode_from_env() -> str:
    raw = os.environ.get(POLICY_MODE_ENV, "shadow").strip().lower()
    return raw if raw in {"shadow", "active"} else "shadow"


def policy_enabled_from_env() -> bool:
    return env_truthy(POLICY_ENABLED_ENV, False)


def policy_dir_from_env() -> str | None:
    return os.environ.get(POLICY_DIR_ENV, "").strip() or None


def active_ccr_enabled_from_env() -> bool:
    return env_truthy(POLICY_ACTIVE_CCR_ENV, False)


def max_injected_chars_from_env() -> int:
    raw = os.environ.get(POLICY_MAX_CHARS_ENV, "").strip()
    try:
        value = int(raw)
    except ValueError:
        value = 6000
    return max(500, min(value, 12000))


class PolicyRuntime:
    """Best-effort policy runtime; all failures fall open."""

    def __init__(
        self,
        *,
        enabled: bool | None = None,
        mode: str | None = None,
        policy_dir: str | None = None,
        active_ccr_preexpand: bool | None = None,
        event_store: PolicyEventStore | None = None,
    ):
        self.enabled = policy_enabled_from_env() if enabled is None else enabled
        self.mode = mode or policy_mode_from_env()
        self.policy_dir = policy_dir if policy_dir is not None else policy_dir_from_env()
        self.active_ccr_preexpand = (
            active_ccr_enabled_from_env()
            if active_ccr_preexpand is None
            else active_ccr_preexpand
        )
        self.event_store = event_store or PolicyEventStore.from_env()
        self.scorer = PolicyScorer(load_policy_artifacts(self.policy_dir)) if self.enabled else None

    @classmethod
    def from_env(cls) -> "PolicyRuntime":
        return cls()

    def evaluate_ccr_retrieval(
        self,
        feature_input: CCRFeatureInput,
        *,
        turn_id: str,
        recommendations: list[Any] | None = None,
    ) -> PolicyDecision | None:
        if not self.enabled or self.scorer is None:
            return None
        try:
            features = extract_ccr_features(feature_input)
            decision = self.scorer.score(
                "ccr_retrieval",
                features.values,
                runtime_mode=self.mode,
            )
            if decision is None:
                return None
            blocked_context = contains_policy_blocked_context(
                f"{feature_input.latest_user_text}\n{feature_input.ccr_sample or ''}"
            )
            if blocked_context:
                decision = replace(
                    decision,
                    would_act=False,
                    reason=f"{decision.reason}; blocked by policy context safety marker",
                )
            metadata = {
                **decision.metadata,
                "workspace_key_hash": features.hashes.get("latest_user_text_hash", ""),
                "system_tools_hash": features.hashes.get("system_tools_hash", ""),
                "ccr_hash": feature_input.ccr_hash,
                "recommendation_count": len(recommendations or []),
                "blocked_context": blocked_context,
            }
            decision = replace(decision, metadata=metadata)
            self.event_store.insert_shadow_decision(
                PolicyShadowDecisionEvent(
                    turn_id=turn_id,
                    policy_version=decision.policy_version,
                    decision_type=decision.decision_type,
                    action=decision.action,
                    confidence=decision.confidence,
                    would_act=decision.would_act,
                    acted=False,
                    reason=decision.reason,
                    metadata_json=json.dumps(metadata, sort_keys=True, default=str),
                )
            )
            return decision
        except Exception:
            return None

    def should_act_on_ccr(self, decision: PolicyDecision | None, *, workspace_key: str, streaming: bool) -> bool:
        if decision is None:
            return False
        if self.mode != "active" or not self.active_ccr_preexpand:
            return False
        if streaming or not workspace_key:
            return False
        if decision.action != "pre_expand_ccr" or not decision.would_act:
            return False
        return True

    def record_ccr_label(
        self,
        *,
        turn_id: str,
        retrieved: bool,
        retrieval_type: str | None = None,
        retrieval_count: int = 0,
    ) -> None:
        self.event_store.upsert_label(
            PolicyLabelEvent(
                turn_id=turn_id,
                ccr_retrieved=retrieved,
                ccr_retrieval_type=retrieval_type,
                ccr_retrieval_count=retrieval_count,
            )
        )


def contains_policy_blocked_context(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _SECRET_CONTEXT_MARKERS)


def bounded_policy_slice(text: str, *, max_chars: int | None = None) -> str:
    limit = max_injected_chars_from_env() if max_chars is None else max_chars
    return text[:limit]
