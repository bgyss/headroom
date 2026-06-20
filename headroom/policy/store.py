"""SQLite store for local policy events."""

from __future__ import annotations

import logging
import os
import sqlite3
from pathlib import Path
from typing import Any

from headroom import paths

from .events import (
    PolicyLabelEvent,
    PolicyShadowDecisionEvent,
    PolicyToolOutputEvent,
    PolicyTurnEvent,
)

logger = logging.getLogger(__name__)

POLICY_EVENTS_ENABLED_ENV = "HEADROOM_POLICY_EVENTS_ENABLED"
POLICY_EVENTS_DB_ENV = "HEADROOM_POLICY_EVENTS_DB"


def env_truthy(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def default_policy_events_path() -> Path:
    explicit = os.environ.get(POLICY_EVENTS_DB_ENV, "").strip()
    if explicit:
        return Path(explicit).expanduser()
    return paths.workspace_dir() / "policy" / "events.db"


class PolicyEventStore:
    """Small best-effort SQLite backend for policy training events."""

    def __init__(self, path: str | os.PathLike[str] | None = None, *, enabled: bool = True):
        self.path = Path(path).expanduser() if path else default_policy_events_path()
        self.enabled = enabled

    @classmethod
    def from_env(cls) -> "PolicyEventStore":
        return cls(enabled=env_truthy(POLICY_EVENTS_ENABLED_ENV, False))

    def init_schema(self) -> None:
        if not self.enabled:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as conn:
            conn.executescript(SCHEMA)

    def _execute(self, sql: str, params: dict[str, Any]) -> None:
        if not self.enabled:
            return
        try:
            self.init_schema()
            with sqlite3.connect(self.path) as conn:
                conn.execute(sql, params)
        except Exception as exc:  # noqa: BLE001
            logger.debug("policy event write failed open: %s", exc)

    def insert_turn(self, event: PolicyTurnEvent) -> None:
        row = event.row()
        self._execute(
            """
            INSERT OR REPLACE INTO policy_turns (
              id, ts, workspace_key, session_id, turn_id, model_family, provider, client, route,
              request_shape_hash, system_tools_hash, policy_version, latest_user_text_hash,
              latest_user_text_redacted, had_tool_outputs, upstream_called, output_tokens,
              input_tokens_optimized, cache_read_tokens, total_latency_ms
            ) VALUES (
              :id, :ts, :workspace_key, :session_id, :turn_id, :model_family, :provider, :client,
              :route, :request_shape_hash, :system_tools_hash, :policy_version,
              :latest_user_text_hash, :latest_user_text_redacted, :had_tool_outputs,
              :upstream_called, :output_tokens, :input_tokens_optimized, :cache_read_tokens,
              :total_latency_ms
            )
            """,
            row,
        )

    def insert_tool_output(self, event: PolicyToolOutputEvent) -> None:
        self._execute(
            """
            INSERT OR REPLACE INTO policy_tool_outputs (
              id, turn_id, tool_name, tool_output_hash, schema_hash, content_type,
              original_tokens, compressed_tokens, compression_strategy, ccr_hash,
              ccr_original_item_count, ccr_compressed_item_count
            ) VALUES (
              :id, :turn_id, :tool_name, :tool_output_hash, :schema_hash, :content_type,
              :original_tokens, :compressed_tokens, :compression_strategy, :ccr_hash,
              :ccr_original_item_count, :ccr_compressed_item_count
            )
            """,
            event.row(),
        )

    def upsert_label(self, event: PolicyLabelEvent) -> None:
        self._execute(
            """
            INSERT OR REPLACE INTO policy_labels (
              turn_id, ccr_retrieved, ccr_retrieval_type, ccr_retrieval_count,
              cache_response_safe, user_corrected_next_turn, tool_rerun_next_turn,
              routine_turn_class, downstream_diverged
            ) VALUES (
              :turn_id, :ccr_retrieved, :ccr_retrieval_type, :ccr_retrieval_count,
              :cache_response_safe, :user_corrected_next_turn, :tool_rerun_next_turn,
              :routine_turn_class, :downstream_diverged
            )
            """,
            event.row(),
        )

    def insert_shadow_decision(self, event: PolicyShadowDecisionEvent) -> None:
        self._execute(
            """
            INSERT INTO policy_shadow_decisions (
              id, turn_id, ts, policy_version, decision_type, action, confidence,
              would_act, acted, reason, metadata_json
            ) VALUES (
              :id, :turn_id, :ts, :policy_version, :decision_type, :action, :confidence,
              :would_act, :acted, :reason, :metadata_json
            )
            """,
            event.row(),
        )

    def fetch_all(self, table: str) -> list[dict[str, Any]]:
        if table not in {
            "policy_turns",
            "policy_tool_outputs",
            "policy_labels",
            "policy_shadow_decisions",
        }:
            raise ValueError(f"unsupported policy table: {table}")
        self.init_schema()
        with sqlite3.connect(self.path) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]


SCHEMA = """
CREATE TABLE IF NOT EXISTS policy_turns (
  id TEXT PRIMARY KEY,
  ts INTEGER NOT NULL,
  workspace_key TEXT NOT NULL,
  session_id TEXT,
  turn_id TEXT,
  model_family TEXT,
  provider TEXT,
  client TEXT,
  route TEXT,
  request_shape_hash TEXT NOT NULL,
  system_tools_hash TEXT NOT NULL,
  policy_version TEXT,
  latest_user_text_hash TEXT,
  latest_user_text_redacted TEXT,
  had_tool_outputs INTEGER NOT NULL,
  upstream_called INTEGER NOT NULL,
  output_tokens INTEGER,
  input_tokens_optimized INTEGER,
  cache_read_tokens INTEGER,
  total_latency_ms REAL
);

CREATE TABLE IF NOT EXISTS policy_tool_outputs (
  id TEXT PRIMARY KEY,
  turn_id TEXT NOT NULL,
  tool_name TEXT,
  tool_output_hash TEXT NOT NULL,
  schema_hash TEXT,
  content_type TEXT,
  original_tokens INTEGER,
  compressed_tokens INTEGER,
  compression_strategy TEXT,
  ccr_hash TEXT,
  ccr_original_item_count INTEGER,
  ccr_compressed_item_count INTEGER
);

CREATE TABLE IF NOT EXISTS policy_labels (
  turn_id TEXT PRIMARY KEY,
  ccr_retrieved INTEGER NOT NULL DEFAULT 0,
  ccr_retrieval_type TEXT,
  ccr_retrieval_count INTEGER NOT NULL DEFAULT 0,
  cache_response_safe INTEGER,
  user_corrected_next_turn INTEGER,
  tool_rerun_next_turn INTEGER,
  routine_turn_class TEXT,
  downstream_diverged INTEGER
);

CREATE TABLE IF NOT EXISTS policy_shadow_decisions (
  id TEXT PRIMARY KEY,
  turn_id TEXT NOT NULL,
  ts INTEGER NOT NULL,
  policy_version TEXT NOT NULL,
  decision_type TEXT NOT NULL,
  action TEXT NOT NULL,
  confidence REAL NOT NULL,
  would_act INTEGER NOT NULL,
  acted INTEGER NOT NULL DEFAULT 0,
  reason TEXT,
  metadata_json TEXT
);
"""
