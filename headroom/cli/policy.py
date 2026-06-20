"""Policy CLI commands."""

from __future__ import annotations

import json
from pathlib import Path

import click

from headroom.cli.main import main
from headroom.policy.trainer import emit_baseline_ccr_artifact, summarize_events


@main.group()
def policy() -> None:
    """Train and inspect local policy artifacts."""


@policy.command("train")
@click.option("--events", "events_db", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--target", default="ccr_retrieval", show_default=True)
@click.option("--output", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--baseline", is_flag=True, help="Emit the deterministic baseline artifact.")
def train(events_db: Path, target: str, output: Path, baseline: bool) -> None:
    """Train or emit an initial local policy artifact."""

    if target != "ccr_retrieval":
        raise click.ClickException("only --target ccr_retrieval is supported in this skeleton")
    if not events_db.exists():
        raise click.ClickException(f"events database not found: {events_db}")

    try:
        summary = summarize_events(events_db)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(f"could not read policy events: {exc}") from exc

    if not baseline:
        try:
            import sklearn  # noqa: F401
        except Exception:
            click.echo(
                "scikit-learn is not installed; emitting deterministic baseline artifact. "
                "Re-run with scikit-learn installed for fitted logistic regression."
            )

    artifact = emit_baseline_ccr_artifact(output)
    click.echo(
        json.dumps(
            {
                "output": str(output),
                "target": target,
                "events": summary,
                "artifact": artifact,
                "metrics": {
                    "precision": None,
                    "recall": None,
                    "false_positives": None,
                    "false_negatives": None,
                    "suggested_threshold": artifact["threshold"],
                    "note": "baseline artifact; no fitted model metrics",
                },
            },
            indent=2,
            sort_keys=True,
        )
    )
