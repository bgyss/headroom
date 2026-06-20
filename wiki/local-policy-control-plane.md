# Local Policy Control Plane

Headroom's local policy control plane is an opt-in layer for deterministic
control-plane decisions. It is not a local assistant, does not write general
answers, and does not learn by changing request-time behavior mid-request.

The first supported active target is CCR retrieval prediction: deciding whether
the next turn is likely to need a bounded CCR search-slice pre-expansion. Other
surfaces, such as canonical response caching, materialized tool-result views,
and routine-turn local responses, are present as shadow/skeleton interfaces.

## Status

This is an initial safe implementation.

- Default behavior is unchanged unless policy flags are enabled.
- Shadow mode can score and log policy decisions without mutating outbound
  request bytes.
- Active mode can pre-expand CCR slices only when all explicit safety gates
  pass.
- Training currently emits a deterministic baseline artifact when a fitted
  trainer is unavailable.
- Canonical cache keys, materialized views, and routine responder classes are
  not active serving paths.

## Design Goals

The policy layer answers local control-plane questions:

- Will this request likely need CCR retrieval?
- Is a cached response candidate safe enough to serve?
- Which normalized/materialized tool-output view should be reused?
- Is this tool result a deterministic routine turn?

It deliberately does not answer user questions directly. A policy decision can
only route, log, prefetch, or prepare bounded context for the upstream model.

## Module Map

| Module | Responsibility |
|--------|----------------|
| `headroom/policy/events.py` | Dataclasses for policy turns, tool outputs, labels, shadow decisions, redaction, and stable hashes. |
| `headroom/policy/store.py` | Best-effort local SQLite store, gated by `HEADROOM_POLICY_EVENTS_ENABLED`. |
| `headroom/policy/features.py` | Pure CCR retrieval feature extraction. |
| `headroom/policy/artifact.py` | JSON artifact validation and directory loader. |
| `headroom/policy/scorer.py` | Deterministic logistic-regression-style scoring. |
| `headroom/policy/runtime.py` | Proxy-facing runtime gates and event recording. |
| `headroom/policy/trainer.py` | Baseline artifact emitter and event-count summary. |
| `headroom/policy/canonical_cache.py` | Shadow-only canonical response cache key builder. |
| `headroom/policy/materialized_views.py` | Skeleton typed materialized tool-result view interface. |
| `headroom/policy/routine_responder.py` | Shadow-only routine-turn classifier skeleton. |
| `headroom/cli/policy.py` | `headroom policy train` CLI command. |

Proxy wiring currently lives in:

- `headroom/proxy/models.py`: policy config fields, all default off.
- `headroom/cli/proxy.py`: environment variables are threaded into
  `ProxyConfig`.
- `headroom/proxy/server.py`: constructs `PolicyRuntime`.
- `headroom/proxy/handlers/anthropic.py`: scores CCR recommendations, logs
  shadow decisions, applies active gates, and labels server-side CCR retrieval.

## Configuration

| Flag | Default | Purpose |
|------|---------|---------|
| `HEADROOM_POLICY_ENABLED` | off | Load artifacts and score policy decisions. |
| `HEADROOM_POLICY_EVENTS_ENABLED` | off | Write policy event rows. |
| `HEADROOM_POLICY_EVENTS_DB` | unset | Optional SQLite path. When unset, uses Headroom workspace state under `policy/events.db`. |
| `HEADROOM_POLICY_DIR` | unset | Directory containing policy artifact JSON files. |
| `HEADROOM_POLICY_MODE` | `shadow` | Runtime mode: `shadow` or `active`. Invalid values fall back to `shadow`. |
| `HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND` | off | Required in addition to active mode before policy CCR pre-expansion can mutate the live user tail. |
| `HEADROOM_POLICY_CCR_MAX_CHARS` | `6000` | Bounded active CCR snippet cap. Values are clamped to a safe range. |

### Shadow Configuration

```bash
HEADROOM_POLICY_ENABLED=1 \
HEADROOM_POLICY_EVENTS_ENABLED=1 \
HEADROOM_POLICY_DIR=./policy-artifacts \
HEADROOM_POLICY_MODE=shadow \
headroom proxy
```

Shadow mode scores decisions and writes `policy_shadow_decisions`. It does not
add policy-driven CCR context to the outbound request.

### Active CCR Configuration

```bash
HEADROOM_POLICY_ENABLED=1 \
HEADROOM_POLICY_EVENTS_ENABLED=1 \
HEADROOM_POLICY_DIR=./policy-artifacts \
HEADROOM_POLICY_MODE=active \
HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND=1 \
headroom proxy
```

Active mode is still narrowly scoped. It only affects Anthropic non-streaming
CCR proactive expansion when every active gate passes.

## Event Store

The event store is a compact SQLite database for training and shadow
evaluation. Writes are best-effort; logging failures do not block the proxy.

### `policy_turns`

One row per request/turn. It stores request scope and shape, not raw prompts:

- `workspace_key`
- `session_id`, `turn_id`
- `model_family`, `provider`, `client`, `route`
- `request_shape_hash`
- `system_tools_hash`
- `policy_version`
- `latest_user_text_hash`
- `latest_user_text_redacted`
- token and latency counters when available

### `policy_tool_outputs`

One row per tool output candidate:

- `tool_name`
- `tool_output_hash`
- `schema_hash`
- `content_type`
- original/compressed token counts
- compression strategy
- CCR hash and item counts

### `policy_labels`

Labels observed later in the flow:

- `ccr_retrieved`
- `ccr_retrieval_type`
- `ccr_retrieval_count`
- cache-safety placeholders
- correction/rerun/divergence placeholders
- routine-turn class placeholder

Current proxy wiring labels server-side Anthropic `headroom_retrieve` handling.

### `policy_shadow_decisions`

One row per runtime policy decision:

- `policy_version`
- `decision_type`
- `action`
- `confidence`
- `would_act`
- `acted`
- `reason`
- `metadata_json`

The `acted` field is `0` in shadow mode. Active CCR pre-expansion writes an
additional acted row after injection succeeds.

## Redaction And Hashing

Policy events avoid raw text by default:

- Stable hashes use SHA-256 over canonical JSON-like values.
- Latest user text snippets are short and redacted.
- Authorization headers, bearer/basic tokens, `sk-...` keys, and common
  key-value secrets are redacted.
- Raw text retention is not part of the default event store contract.

Hash values are used for training joins and regression checks. Redacted snippets
are only operator/debug affordances.

## CCR Feature Extraction

`extract_ccr_features()` is pure and deterministic for the same input. The
initial feature set includes:

- workspace, provider, model family, client, and route
- latest user text hash and redacted snippet
- system/tools hash
- tool name and tool-output hash
- content type
- original/compressed token counts and compression ratio
- original/compressed item counts and item ratio
- CCR hash presence and age
- lexical overlap between latest user query and CCR sample
- placeholder prior retrieval rate

The embedding hook is intentionally not required in this first pass. Heavy
dependencies should stay optional.

## Artifact Contract

Artifacts are JSON files loaded from `HEADROOM_POLICY_DIR`.

```json
{
  "policy_version": "dev-001",
  "target": "ccr_retrieval",
  "model_type": "logistic_regression",
  "threshold": 0.93,
  "features": ["bias", "query_overlap", "compression_ratio"],
  "weights": {
    "bias": -3.0,
    "query_overlap": 4.2,
    "compression_ratio": 1.1
  },
  "mode": "shadow",
  "action": "pre_expand_ccr"
}
```

Validation rules:

- `policy_version` is required.
- `target` must currently be `ccr_retrieval`.
- `model_type` must be one of the supported simple model types.
- `threshold` must be between `0` and `1`.
- every listed feature must have a numeric weight.
- `mode` must be `shadow` or `active`.

Malformed artifacts are skipped during directory loading. Runtime scoring
failures fail open to existing Headroom behavior.

## Scoring

The scorer computes a deterministic logistic-regression-style probability:

```text
confidence = sigmoid(sum(feature_value * weight))
would_act = confidence >= threshold
```

The returned decision contains:

- `policy_version`
- `decision_type`
- `action`
- `confidence`
- `would_act`
- `acted`
- reason text
- metadata with threshold, runtime mode, artifact mode, features, hashes, and
  safety markers

## Training Workflow

Collect shadow decisions and labels first:

```bash
HEADROOM_POLICY_ENABLED=1 \
HEADROOM_POLICY_EVENTS_ENABLED=1 \
HEADROOM_POLICY_DIR=./policy-artifacts \
HEADROOM_POLICY_MODE=shadow \
headroom proxy
```

Emit the initial deterministic baseline artifact:

```bash
headroom policy train \
  --events ./policy-events.db \
  --target ccr_retrieval \
  --output ./policy-artifacts/ccr-baseline.json \
  --baseline
```

When `--baseline` is omitted and `scikit-learn` is unavailable, the command
prints a clear message and emits the deterministic baseline artifact. Future
fitted trainers should split by time, avoid random leakage, avoid network
access, and report:

- precision
- recall
- false positives
- false negatives
- suggested threshold

## Runtime Flow

### Default

If `HEADROOM_POLICY_ENABLED` is unset, the proxy path is unchanged. Existing CCR
context tracking and proactive expansion behave as before.

### Shadow

1. The CCR context tracker produces expansion recommendations.
2. `PolicyRuntime.evaluate_ccr_retrieval()` extracts features and scores the
   loaded artifact.
3. A `policy_shadow_decisions` row is written.
4. The policy path does not inject CCR context.
5. Existing request bytes remain unchanged by the policy decision.

### Active CCR Pre-Expansion

Active pre-expansion only proceeds when all gates pass:

- policy is enabled
- runtime mode is `active`
- `HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND=1`
- decision action is `pre_expand_ccr`
- confidence meets artifact threshold
- workspace key is resolved
- request is non-streaming
- proxy mode is not cache mode
- query/sample do not contain blocked secret/auth/payment/destructive markers
- CCR retrieval/search succeeds

When all gates pass, Headroom retrieves the recommended bounded CCR slice and
appends it only to the latest non-frozen user turn. The system prompt and frozen
prefix are not changed.

## Skeleton Interfaces

### Canonical Response Cache

`build_canonical_cache_key()` builds a future-serving-safe cache key from:

- model family
- normalized system/tools hash
- workspace key
- policy version
- normalized latest user intent
- normalized tool output shape
- memory policy version

It is not currently used to serve cached answers.

### Materialized Tool-Result Views

`MaterializedToolView` defines a typed view shape:

- `tool_output_hash`
- `tool_name`
- `workspace_key`
- `view_type`
- `schema_hash`
- `source_fingerprint`
- `projection_json`

The first helper can build a grouped search-result index from ripgrep-like
`path:line:text` output. Reuse remains shadow-only.

### Routine-Turn Local Responder

`classify_routine_turn()` can classify deterministic patterns such as passing
test output, empty successful command output, file-not-found recovery, and
memory-save acknowledgements. It does not serve local final answers by default.

## Test Coverage

Policy tests live under `tests/test_policy/`.

| Test file | Contract covered |
|-----------|------------------|
| `test_events_store.py` | redaction, stable hashes, SQLite schema initialization, insert/read, disabled-store fail-open behavior |
| `test_features.py` | deterministic CCR feature values and lexical overlap |
| `test_artifact_scorer.py` | artifact validation, malformed artifact skipping, deterministic scoring and thresholding |
| `test_cli.py` | `headroom policy train` baseline artifact emission |
| `test_runtime_and_skeletons.py` | shadow no-act behavior, active gates, blocked context gate, canonical cache key versioning, materialized view skeleton, routine classifier |

Targeted regression command:

```bash
python -m pytest \
  tests/test_policy \
  tests/test_ccr_response_handler.py \
  tests/test_ccr_response_handler_extra.py \
  tests/test_token_headroom_mode.py \
  -q
```

If the editable Rust extension cannot build in a local environment, use the
repo's existing Python test environment rather than weakening the tests. The
policy tests themselves are Python-only.

## Troubleshooting

### No policy decisions are logged

Check that both flags are enabled:

```bash
HEADROOM_POLICY_ENABLED=1
HEADROOM_POLICY_EVENTS_ENABLED=1
```

Also confirm that `HEADROOM_POLICY_DIR` points at a directory containing at
least one valid artifact JSON file.

### Artifact loads but never acts

Expected causes:

- runtime mode is `shadow`
- `HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND` is not enabled
- confidence is below threshold
- request is streaming
- workspace key is unresolved
- proxy is in cache mode
- context contains a blocked secret/auth/destructive marker

Inspect `policy_shadow_decisions.metadata_json` for threshold, features, runtime
mode, and blocked-context state.

### Event database is missing

The store only creates the database when event logging is enabled and the first
write occurs. This is intentional.

### A malformed artifact is ignored

Directory loading skips malformed artifacts to preserve existing proxy behavior.
Validate the artifact fields against the contract above.

## Limitations

- Only CCR retrieval prediction is wired into the proxy.
- Active behavior is currently scoped to Anthropic non-streaming proactive CCR
  expansion.
- The trainer is a baseline emitter unless a future fitted trainer is added.
- Canonical cache, materialized view reuse, and routine responses are
  shadow/skeleton interfaces only.
- Event labels are still sparse; shadow data should be evaluated before
  broadening active behavior.

## Durable Feedback Loop

Use evidence-backed updates:

```text
shadow decisions -> labels -> evaluation report -> implementation retrospective -> tests/docs update
```

Do not update durable repo guidance from one-off uncertainty. Add or tighten
tests for behavior that must not regress, and update this document when
user-facing policy behavior or safety rationale changes.
