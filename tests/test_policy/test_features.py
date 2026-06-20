from __future__ import annotations

from headroom.policy.features import CCRFeatureInput, extract_ccr_features, lexical_overlap


def test_lexical_overlap_is_query_denominator() -> None:
    assert lexical_overlap("auth middleware token", "auth.py middleware.py") == 2 / 3


def test_extract_ccr_features_is_deterministic() -> None:
    data = CCRFeatureInput(
        workspace_key="ws",
        provider="anthropic",
        model_family="claude",
        client="codex",
        route="/v1/messages",
        latest_user_text="What about auth middleware?",
        system_tools=[{"name": "Read"}],
        tool_name="rg",
        tool_output="src/auth.py:10:def middleware()",
        content_type="text",
        original_tokens=1000,
        compressed_tokens=100,
        original_item_count=50,
        compressed_item_count=5,
        ccr_hash="abc123",
        ccr_created_at=100.0,
        ccr_sample="src/auth.py middleware",
    )
    first = extract_ccr_features(data, now=130.0)
    second = extract_ccr_features(data, now=130.0)
    assert first == second
    assert first.values["compression_ratio"] == 0.1
    assert first.values["item_ratio"] == 0.1
    assert first.values["ccr_age_seconds"] == 30.0
    assert first.values["query_overlap"] > 0
    assert first.hashes["system_tools_hash"]
