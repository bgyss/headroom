"""Policy artifact validation and loading."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

VALID_TARGETS = {"ccr_retrieval"}
VALID_MODEL_TYPES = {"logistic_regression", "linear_rule", "baseline"}
VALID_MODES = {"shadow", "active"}


@dataclass(frozen=True)
class PolicyArtifact:
    policy_version: str
    target: str
    model_type: str
    threshold: float
    features: list[str]
    weights: dict[str, float]
    mode: str = "shadow"
    action: str = "pre_expand_ccr"


def validate_policy_artifact(data: dict[str, Any]) -> PolicyArtifact:
    version = str(data.get("policy_version") or "").strip()
    target = str(data.get("target") or "").strip()
    model_type = str(data.get("model_type") or "").strip()
    mode = str(data.get("mode") or "shadow").strip()
    action = str(data.get("action") or "pre_expand_ccr").strip()
    if not version:
        raise ValueError("policy_version is required")
    if target not in VALID_TARGETS:
        raise ValueError(f"unsupported policy target: {target}")
    if model_type not in VALID_MODEL_TYPES:
        raise ValueError(f"unsupported policy model_type: {model_type}")
    if mode not in VALID_MODES:
        raise ValueError(f"unsupported policy mode: {mode}")
    threshold = float(data.get("threshold"))
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("threshold must be between 0 and 1")
    features = data.get("features")
    if not isinstance(features, list) or not all(isinstance(f, str) and f for f in features):
        raise ValueError("features must be a non-empty string list")
    raw_weights = data.get("weights")
    if not isinstance(raw_weights, dict):
        raise ValueError("weights must be an object")
    weights = {str(k): float(v) for k, v in raw_weights.items()}
    missing = [feature for feature in features if feature not in weights]
    if missing:
        raise ValueError(f"weights missing feature(s): {', '.join(missing)}")
    return PolicyArtifact(
        policy_version=version,
        target=target,
        model_type=model_type,
        threshold=threshold,
        features=list(features),
        weights=weights,
        mode=mode,
        action=action,
    )


def load_policy_artifact(path: str | Path) -> PolicyArtifact:
    with Path(path).expanduser().open("r", encoding="utf-8") as fh:
        return validate_policy_artifact(json.load(fh))


def load_policy_artifacts(directory: str | Path | None) -> list[PolicyArtifact]:
    if not directory:
        return []
    root = Path(directory).expanduser()
    if not root.exists() or not root.is_dir():
        return []
    artifacts: list[PolicyArtifact] = []
    for path in sorted(root.glob("*.json")):
        try:
            artifacts.append(load_policy_artifact(path))
        except Exception:
            continue
    return artifacts
