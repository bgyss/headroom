# Policy Control Plane Tests

These tests cover the initial local policy control plane. They are intentionally
focused and Python-only: they validate the control-plane contracts without a
live upstream provider.

## Test Map

| File | Contract |
|------|----------|
| `test_events_store.py` | Redaction, deterministic hashes, SQLite schema initialization, insert/read behavior, and disabled-store fail-open behavior. |
| `test_features.py` | Deterministic CCR retrieval feature extraction and lexical overlap. |
| `test_artifact_scorer.py` | Artifact validation, malformed artifact skipping, deterministic scoring, and threshold behavior. |
| `test_cli.py` | `headroom policy train` baseline artifact emission and CLI argument path. |
| `test_runtime_and_skeletons.py` | Shadow no-act behavior, active-mode gates, blocked-context suppression, canonical cache key versioning, materialized view skeletons, and routine-turn classification. |

## Focused Commands

Policy-only:

```bash
python -m pytest tests/test_policy -q
```

Policy plus adjacent CCR regression surface:

```bash
python -m pytest \
  tests/test_policy \
  tests/test_ccr_response_handler.py \
  tests/test_ccr_response_handler_extra.py \
  tests/test_token_headroom_mode.py \
  -q
```

## What These Tests Must Preserve

- Default policy behavior is inert unless opt-in flags/config are enabled.
- Shadow mode writes decisions but does not act.
- Active CCR pre-expansion requires active mode, the active CCR flag, a resolved
  workspace key, non-streaming request state, threshold pass, and unblocked
  context.
- Event logging is best-effort and disabled stores do not create files.
- Policy artifacts are deterministic and malformed artifacts fail open.
- Future cache/view/routine-responder interfaces include policy/version scope
  and remain shadow-only unless tests are deliberately broadened.

## Adding Tests

Add regression coverage when policy behavior changes in any of these areas:

- new artifact target or model type
- new active policy action
- cache key fields that could affect serving behavior
- event schema changes
- redaction behavior
- active safety gates
- proxy shadow/no-mutation guarantees

Prefer small deterministic fixtures. Do not require network access or a live LLM
provider for policy unit tests.
