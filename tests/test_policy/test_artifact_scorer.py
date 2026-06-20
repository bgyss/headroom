from __future__ import annotations

import json

import pytest

from headroom.policy.artifact import load_policy_artifacts, validate_policy_artifact
from headroom.policy.scorer import PolicyScorer


def _artifact(threshold: float = 0.5) -> dict:
    return {
        "policy_version": "dev-001",
        "target": "ccr_retrieval",
        "model_type": "logistic_regression",
        "threshold": threshold,
        "features": ["bias", "query_overlap", "compression_ratio"],
        "weights": {"bias": -3.0, "query_overlap": 4.2, "compression_ratio": 1.1},
        "mode": "shadow",
    }


def test_validate_policy_artifact_rejects_bad_mode() -> None:
    data = _artifact()
    data["mode"] = "serve"
    with pytest.raises(ValueError):
        validate_policy_artifact(data)


def test_load_policy_artifacts_skips_malformed(tmp_path) -> None:
    (tmp_path / "good.json").write_text(json.dumps(_artifact()), encoding="utf-8")
    (tmp_path / "bad.json").write_text("{}", encoding="utf-8")
    loaded = load_policy_artifacts(tmp_path)
    assert [artifact.policy_version for artifact in loaded] == ["dev-001"]


def test_policy_scorer_thresholds_deterministically() -> None:
    scorer = PolicyScorer([validate_policy_artifact(_artifact(threshold=0.75))])
    decision = scorer.score(
        "ccr_retrieval",
        {"bias": 1.0, "query_overlap": 1.0, "compression_ratio": 0.1},
    )
    assert decision is not None
    assert decision.confidence > 0.75
    assert decision.would_act is True

    low = scorer.score(
        "ccr_retrieval",
        {"bias": 1.0, "query_overlap": 0.0, "compression_ratio": 0.0},
    )
    assert low is not None
    assert low.would_act is False
