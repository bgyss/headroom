"""Shadow-only routine turn classifier skeleton."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RoutineTurnMatch:
    routine_turn_class: str
    confidence: float
    template_id: str


def classify_routine_turn(text: str) -> RoutineTurnMatch | None:
    stripped = text.strip()
    lowered = stripped.lower()
    if not stripped:
        return RoutineTurnMatch("empty_successful_command", 0.99, "empty_success_ack_v1")
    if "no such file or directory" in lowered or "file not found" in lowered:
        return RoutineTurnMatch("file_not_found_recovery", 0.9, "file_not_found_recovery_v1")
    if "passed" in lowered and "failed" not in lowered:
        return RoutineTurnMatch("passing_test_output", 0.85, "passing_tests_summary_v1")
    if "memory saved" in lowered or "saved memory" in lowered:
        return RoutineTurnMatch("memory_save_ack", 0.9, "memory_save_ack_v1")
    return None
