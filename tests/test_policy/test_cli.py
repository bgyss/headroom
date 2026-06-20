from __future__ import annotations

import json

from click.testing import CliRunner

from headroom.cli.main import main
from headroom.policy.events import PolicyTurnEvent
from headroom.policy.store import PolicyEventStore


def test_policy_train_emits_baseline_artifact(tmp_path) -> None:
    events = tmp_path / "events.db"
    output = tmp_path / "artifact.json"
    store = PolicyEventStore(events, enabled=True)
    store.insert_turn(
        PolicyTurnEvent(
            id="turn-1",
            workspace_key="ws",
            request_shape_hash="req",
            system_tools_hash="tools",
        )
    )

    result = CliRunner().invoke(
        main,
        ["policy", "train", "--events", str(events), "--output", str(output), "--baseline"],
    )

    assert result.exit_code == 0, result.output
    assert output.exists()
    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["target"] == "ccr_retrieval"
