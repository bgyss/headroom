"""Policy trainer and deterministic baseline artifact emitter."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


def emit_baseline_ccr_artifact(output: str | Path, *, policy_version: str = "baseline-ccr-001") -> dict[str, Any]:
    artifact = {
        "policy_version": policy_version,
        "target": "ccr_retrieval",
        "model_type": "logistic_regression",
        "threshold": 0.93,
        "features": ["bias", "query_overlap", "compression_ratio"],
        "weights": {
            "bias": -3.0,
            "query_overlap": 4.2,
            "compression_ratio": 1.1,
        },
        "mode": "shadow",
        "action": "pre_expand_ccr",
    }
    path = Path(output).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return artifact


def summarize_events(events_db: str | Path) -> dict[str, int]:
    path = Path(events_db).expanduser()
    with sqlite3.connect(path) as conn:
        turns = conn.execute("SELECT COUNT(*) FROM policy_turns").fetchone()[0]
        labels = conn.execute("SELECT COUNT(*) FROM policy_labels").fetchone()[0]
        positives = conn.execute(
            "SELECT COUNT(*) FROM policy_labels WHERE ccr_retrieved = 1"
        ).fetchone()[0]
    return {"turns": int(turns), "labels": int(labels), "positives": int(positives)}
