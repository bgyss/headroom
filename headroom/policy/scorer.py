"""Deterministic runtime policy scoring."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .artifact import PolicyArtifact


@dataclass(frozen=True)
class PolicyDecision:
    policy_version: str
    decision_type: str
    action: str
    confidence: float
    would_act: bool
    acted: bool = False
    reason: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class PolicyScorer:
    def __init__(self, artifacts: list[PolicyArtifact]):
        self.artifacts = artifacts

    def artifact_for(self, target: str) -> PolicyArtifact | None:
        for artifact in self.artifacts:
            if artifact.target == target:
                return artifact
        return None

    def score(self, target: str, features: dict[str, Any], *, runtime_mode: str = "shadow") -> PolicyDecision | None:
        artifact = self.artifact_for(target)
        if artifact is None:
            return None
        try:
            z = 0.0
            used: dict[str, float] = {}
            for name in artifact.features:
                raw = features.get(name, 0.0)
                value = float(raw or 0.0)
                used[name] = value
                z += artifact.weights[name] * value
            confidence = 1.0 / (1.0 + math.exp(-z))
            would_act = confidence >= artifact.threshold
            return PolicyDecision(
                policy_version=artifact.policy_version,
                decision_type=target,
                action=artifact.action,
                confidence=confidence,
                would_act=would_act,
                acted=False,
                reason=(
                    f"confidence {confidence:.3f} "
                    f"{'>=' if would_act else '<'} threshold {artifact.threshold:.3f}"
                ),
                metadata={
                    "artifact_mode": artifact.mode,
                    "runtime_mode": runtime_mode,
                    "threshold": artifact.threshold,
                    "features": used,
                },
            )
        except Exception:
            return None
