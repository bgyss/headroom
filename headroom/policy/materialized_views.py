"""Skeleton materialized tool-result view interfaces."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from .events import stable_hash


@dataclass(frozen=True)
class MaterializedToolView:
    tool_output_hash: str
    tool_name: str
    workspace_key: str
    view_type: str
    schema_hash: str
    source_fingerprint: str
    projection_json: str


def build_search_result_index(
    *,
    tool_name: str,
    workspace_key: str,
    output: str,
) -> MaterializedToolView | None:
    rows = []
    for line in output.splitlines():
        match = re.match(r"^(?P<path>[^:\n]+):(?P<line>\d+):(?P<text>.*)$", line)
        if match:
            rows.append(
                {
                    "path": match.group("path"),
                    "line": int(match.group("line")),
                    "text_hash": stable_hash(match.group("text"))[:16],
                }
            )
    if not rows:
        return None
    projection: dict[str, Any] = {"kind": "search_result_index", "rows": rows[:200]}
    return MaterializedToolView(
        tool_output_hash=stable_hash(output),
        tool_name=tool_name,
        workspace_key=workspace_key,
        view_type="search_result_index",
        schema_hash=stable_hash({"path": "str", "line": "int", "text_hash": "str"}),
        source_fingerprint=stable_hash(rows),
        projection_json=json.dumps(projection, sort_keys=True, separators=(",", ":")),
    )
