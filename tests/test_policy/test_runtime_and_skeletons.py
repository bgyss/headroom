from __future__ import annotations

import json

from headroom.policy.artifact import validate_policy_artifact
from headroom.policy.canonical_cache import CanonicalCacheKeyInput, build_canonical_cache_key
from headroom.policy.features import CCRFeatureInput
from headroom.policy.materialized_views import build_search_result_index
from headroom.policy.routine_responder import classify_routine_turn
from headroom.policy.runtime import PolicyRuntime, bounded_policy_slice, contains_policy_blocked_context
from headroom.policy.scorer import PolicyScorer
from headroom.policy.store import PolicyEventStore


def _runtime(tmp_path, *, mode: str = "shadow", active: bool = False) -> PolicyRuntime:
    artifact = validate_policy_artifact(
        {
            "policy_version": "dev-001",
            "target": "ccr_retrieval",
            "model_type": "logistic_regression",
            "threshold": 0.5,
            "features": ["bias", "query_overlap", "compression_ratio"],
            "weights": {"bias": -1.0, "query_overlap": 5.0, "compression_ratio": 0.0},
            "mode": mode,
        }
    )
    runtime = PolicyRuntime(
        enabled=True,
        mode=mode,
        active_ccr_preexpand=active,
        event_store=PolicyEventStore(tmp_path / "events.db", enabled=True),
    )
    runtime.scorer = PolicyScorer([artifact])
    return runtime


def test_shadow_runtime_logs_but_does_not_act(tmp_path) -> None:
    runtime = _runtime(tmp_path, mode="shadow", active=False)
    decision = runtime.evaluate_ccr_retrieval(
        CCRFeatureInput(
            workspace_key="ws",
            provider="anthropic",
            model_family="claude",
            client="test",
            route="/v1/messages",
            latest_user_text="auth middleware",
            ccr_sample="auth middleware",
        ),
        turn_id="turn-1",
    )
    assert decision is not None
    assert decision.would_act is True
    assert runtime.should_act_on_ccr(decision, workspace_key="ws", streaming=False) is False
    rows = runtime.event_store.fetch_all("policy_shadow_decisions")
    assert rows[0]["acted"] == 0


def test_active_runtime_requires_workspace_and_non_streaming(tmp_path) -> None:
    runtime = _runtime(tmp_path, mode="active", active=True)
    decision = runtime.evaluate_ccr_retrieval(
        CCRFeatureInput(
            workspace_key="ws",
            provider="anthropic",
            model_family="claude",
            client="test",
            route="/v1/messages",
            latest_user_text="auth middleware",
            ccr_sample="auth middleware",
        ),
        turn_id="turn-1",
    )
    assert runtime.should_act_on_ccr(decision, workspace_key="ws", streaming=False) is True
    assert runtime.should_act_on_ccr(decision, workspace_key="", streaming=False) is False
    assert runtime.should_act_on_ccr(decision, workspace_key="ws", streaming=True) is False


def test_runtime_blocks_secret_context_from_would_act(tmp_path) -> None:
    runtime = _runtime(tmp_path, mode="active", active=True)
    decision = runtime.evaluate_ccr_retrieval(
        CCRFeatureInput(
            workspace_key="ws",
            provider="anthropic",
            model_family="claude",
            client="test",
            route="/v1/messages",
            latest_user_text="auth middleware",
            ccr_sample="Authorization: Bearer token auth middleware",
        ),
        turn_id="turn-1",
    )
    assert decision is not None
    assert decision.would_act is False
    assert runtime.should_act_on_ccr(decision, workspace_key="ws", streaming=False) is False


def test_blocked_context_and_bounded_slice() -> None:
    assert contains_policy_blocked_context("Authorization: Bearer token")
    assert bounded_policy_slice("abcdef", max_chars=3) == "abc"


def test_canonical_cache_key_includes_policy_version() -> None:
    base = CanonicalCacheKeyInput(
        model_family="claude",
        normalized_system_tools_hash="tools",
        workspace_key="ws",
        policy_version="v1",
        normalized_latest_user_intent="run tests",
        normalized_tool_output_shape={"kind": "pytest"},
        memory_policy_version="mem-v1",
    )
    changed = CanonicalCacheKeyInput(**{**base.__dict__, "policy_version": "v2"})
    assert build_canonical_cache_key(base) != build_canonical_cache_key(changed)


def test_materialized_search_view_and_routine_classifier() -> None:
    view = build_search_result_index(
        tool_name="rg",
        workspace_key="ws",
        output="src/app.py:12:def handler():\nREADME.md:3:handler docs",
    )
    assert view is not None
    assert json.loads(view.projection_json)["kind"] == "search_result_index"
    assert classify_routine_turn("12 passed in 0.2s").routine_turn_class == "passing_test_output"
