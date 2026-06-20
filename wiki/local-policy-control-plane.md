# Local Policy Control Plane

Headroom's local policy control plane is an opt-in layer for deterministic
control-plane decisions. It is not a local assistant and it does not generate
general final answers. Its first active target is deciding whether a turn is
likely to need a bounded CCR search-slice pre-expansion.

## Safety Model

Default behavior is unchanged. Policy loading, event logging, shadow decisions,
and active CCR pre-expansion are disabled unless explicit flags are enabled.
Failures in loading, feature extraction, scoring, logging, or retrieval fail open
to the existing Headroom path.

Policy features avoid raw request text by default. Training rows store hashes
and short redacted snippets. Workspace scope is required for active CCR
pre-expansion, and active mode skips unresolved workspaces, streaming requests,
cache mode, low-confidence decisions, and contexts with obvious secret,
authorization, payment, or destructive-operation signals.

Any policy artifact that could affect serving behavior includes a
`policy_version`. Shadow-decision metadata records the policy version and
scoring inputs used for evaluation.

## Flags

- `HEADROOM_POLICY_ENABLED=1`: load policy artifacts and score decisions.
- `HEADROOM_POLICY_EVENTS_ENABLED=1`: write local policy event rows.
- `HEADROOM_POLICY_EVENTS_DB=...`: optional policy event SQLite path.
- `HEADROOM_POLICY_DIR=...`: directory containing policy artifact JSON files.
- `HEADROOM_POLICY_MODE=shadow|active`: runtime policy mode. Default is
  `shadow`.
- `HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND=1`: required in addition to active mode
  before policy CCR pre-expansion can mutate the live user tail.
- `HEADROOM_POLICY_CCR_MAX_CHARS=6000`: cap for bounded active CCR snippets.

## Event And Label Loop

The policy store contains four local SQLite tables:

- `policy_turns`: request shape, scope, provider, model, hashes, and usage.
- `policy_tool_outputs`: tool output hashes, CCR metadata, compression metadata.
- `policy_labels`: later labels such as whether `headroom_retrieve` happened.
- `policy_shadow_decisions`: policy version, action, confidence, would-act, and
  acted state.

The intended feedback loop is:

```text
shadow decisions -> labels -> evaluation report -> retrospective -> tests/docs update
```

Do not mutate policy state mid-request. TOIN remains observation-only and must
not directly rewrite request-time compression decisions.

## Training Workflow

Start by collecting events in shadow mode:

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

The first implementation emits a baseline logistic-regression-style artifact
when a fitted trainer is not available. Future fitted trainers should split by
time, report precision, recall, false positives, false negatives, and a
suggested threshold, and avoid network access.

## Shadow Mode

Shadow mode scores CCR retrieval prediction and writes
`policy_shadow_decisions`, but it does not add CCR slices to the outbound
request. Use this mode to compare would-act decisions against later
`headroom_retrieve` labels before enabling active mode.

## Active CCR Pre-Expansion

Active CCR pre-expansion requires all of the following:

- `HEADROOM_POLICY_ENABLED=1`
- `HEADROOM_POLICY_MODE=active`
- `HEADROOM_POLICY_ACTIVE_CCR_PREEXPAND=1`
- a valid `ccr_retrieval` artifact whose score meets its threshold
- a resolved workspace key
- non-streaming request path
- non-cache mode
- no blocked secret/auth/payment/destructive context signal

When all gates pass, Headroom retrieves a bounded CCR search slice and appends it
only to the latest non-frozen user turn. The system prompt and frozen cache
prefix are not changed.

## Skeleton Interfaces

The initial control plane also includes shadow-ready interfaces for future
work:

- canonical response cache key construction, including `policy_version`
- materialized tool-result views such as grouped search-result indexes
- routine-turn classification templates for deterministic outcomes

These interfaces are not active response-serving paths in the initial version.
