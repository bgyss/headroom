from __future__ import annotations

from headroom.policy.events import PolicyShadowDecisionEvent, PolicyTurnEvent, redact_text, stable_hash
from headroom.policy.store import PolicyEventStore


def test_redaction_removes_secret_values() -> None:
    text = "Authorization: Bearer abcdefghijklmnop API_KEY=secret-value sk-1234567890abcdef"
    redacted = redact_text(text)
    assert "abcdefghijklmnop" not in redacted
    assert "secret-value" not in redacted
    assert "sk-1234567890abcdef" not in redacted
    assert "[REDACTED]" in redacted


def test_stable_hash_is_deterministic_for_json_objects() -> None:
    assert stable_hash({"b": 2, "a": 1}) == stable_hash({"a": 1, "b": 2})


def test_policy_store_initializes_and_inserts_rows(tmp_path) -> None:
    store = PolicyEventStore(tmp_path / "policy.db", enabled=True)
    store.insert_turn(
        PolicyTurnEvent(
            id="turn-1",
            workspace_key="workspace-a",
            request_shape_hash="req",
            system_tools_hash="tools",
            provider="anthropic",
        )
    )
    store.insert_shadow_decision(
        PolicyShadowDecisionEvent(
            id="decision-1",
            turn_id="turn-1",
            policy_version="dev-001",
            decision_type="ccr_retrieval",
            action="pre_expand_ccr",
            confidence=0.95,
            would_act=True,
        )
    )

    assert store.fetch_all("policy_turns")[0]["workspace_key"] == "workspace-a"
    assert store.fetch_all("policy_shadow_decisions")[0]["would_act"] == 1


def test_policy_store_disabled_fails_open(tmp_path) -> None:
    store = PolicyEventStore(tmp_path / "missing" / "policy.db", enabled=False)
    store.insert_turn(
        PolicyTurnEvent(
            workspace_key="workspace-a",
            request_shape_hash="req",
            system_tools_hash="tools",
        )
    )
    assert not (tmp_path / "missing" / "policy.db").exists()
