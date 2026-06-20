# Goal Prompt: Initial Local Policy Control Plane for Headroom

You are working in the `chopratejas/headroom` repository. Build an initial, safe version of the local policy control-plane recommendations from the prior Headroom analysis.

## Objective

Implement a first version of Headroom's **local learned control plane** that can eventually reduce upstream model/tool-call volume by:

1. logging policy-training events,
2. training or loading a tiny local policy artifact,
3. running policy decisions in shadow mode,
4. pre-expanding likely-needed CCR search slices when enabled,
5. preparing but not fully activating canonical/semantic response caching, materialized tool-result views, and routine-turn local responses.

This is an initial version. Bias toward narrow, observable, reversible infrastructure over broad behavior changes.

## Core Principle

Do **not** build a local assistant that writes general final answers. Build a local policy layer that answers control-plane questions:

- Will this request likely need CCR retrieval?
- Is a cached response candidate safe enough to serve?
- Which compression profile is appropriate?
- Is this tool result a deterministic routine turn?
- Which normalized/materialized tool-output view should be reused?

The first active target is **CCR retrieval prediction**. Everything else can land as instrumentation, shadow mode, or skeleton interfaces.

## Current Code Anchors

Start by reading and preserving the existing design constraints in these areas:

- `headroom/proxy/semantic_cache.py`: proxy response cache is exact-message hash based today.
- `headroom/cache/semantic.py`: library-level semantic response cache exists but is not the same as the proxy cache.
- `headroom/ccr/response_handler.py`: handles `headroom_retrieve` by appending local retrieval results and making upstream continuation calls.
- `headroom/ccr/context_tracker.py`: existing proactive CCR expansion heuristics.
- `headroom/cache/compression_store.py`: CCR store, retrieval metadata, and retrieval events.
- `headroom/transforms/content_router.py`: compression routing, result cache, net-cost gating, TOIN recording.
- `headroom/transforms/smart_crusher.py`: SmartCrusher and CCR marker/store bridge.
- `headroom/telemetry/toin.py`: observation-only TOIN contract. Do not reintroduce mutable request-time TOIN hints.
- `headroom/memory/traffic_learner.py`: background no-extra-LLM traffic learning pattern.
- `headroom/proxy/handlers/anthropic.py` and `headroom/proxy/handlers/openai.py`: request/response paths where cache checks, compression, CCR handling, and memory handling occur.

## Non-Negotiable Constraints

- Default behavior must remain unchanged unless a new opt-in flag/env var is enabled.
- Policy decisions must be deterministic for a loaded policy artifact.
- Do not mutate policy state mid-request.
- Do not mutate request-time compression decisions from TOIN directly.
- Include `policy_version` in any new cache key or shadow-decision metadata that could affect serving behavior.
- Fail open to existing Headroom behavior if policy loading, scoring, training, or feature extraction fails.
- Avoid cross-project or cross-user leakage. Policy features and cache/view keys must include workspace/project scoping when applicable.
- Do not log secrets. Redact or avoid raw values by default; raw text retention must be opt-in.
- Start with high-precision, low-recall behavior. Missing a savings opportunity is acceptable; serving stale/incorrect data is not.

## Deliverable 1: Policy Event Logging

Add a compact event store for policy training and shadow evaluation.

Suggested module:

- `headroom/policy/events.py`
- `headroom/policy/store.py`
- tests under `tests/test_policy/`

Suggested SQLite schema:

```sql
CREATE TABLE policy_turns (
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

CREATE TABLE policy_tool_outputs (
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

CREATE TABLE policy_labels (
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

CREATE TABLE policy_shadow_decisions (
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
```

Implementation requirements:

- Use a small, local SQLite backend.
- Add a `HEADROOM_POLICY_EVENTS_ENABLED` gate, default off.
- Add a configurable path, defaulting to Headroom's existing workspace storage convention.
- Provide redaction helpers and hash helpers.
- Keep event writes best-effort and non-blocking where practical.
- Add unit tests for schema initialization, insert/read, redaction, and failure-open behavior.

## Deliverable 2: Policy Feature Extraction

Add feature extraction for the first supported target: CCR retrieval prediction.

Suggested module:

- `headroom/policy/features.py`

Feature groups:

- request/provider/model/client route
- latest user text hash and optional redacted snippet
- latest user intent embedding placeholder hook, but do not require a heavy dependency initially
- tool name and tool output hash
- content type
- original/compressed tokens and ratio
- original/compressed item count
- CCR hash age
- BM25 or lexical overlap score between latest user query and CCR sample
- prior retrieval rate placeholders by tool signature, if available
- workspace key
- system/tools hash

Requirements:

- Feature extraction must be pure and deterministic for the same input.
- Heavy embedding support should be optional and off by default.
- Include tests for deterministic hashes and feature values.

## Deliverable 3: Policy Artifact Loader and Scorer

Add a tiny policy artifact format and runtime scorer.

Suggested modules:

- `headroom/policy/artifact.py`
- `headroom/policy/scorer.py`

Start with simple JSON logistic-regression-style artifacts:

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
  "mode": "shadow"
}
```

Requirements:

- Load zero or more policy artifacts from a directory.
- Validate target, model type, features, threshold, and mode.
- Score deterministically.
- Return structured decisions: action, confidence, would_act, acted, reason, metadata.
- Fail open when artifact loading/scoring fails.
- Add tests for artifact validation, scoring, thresholding, and malformed artifacts.

## Deliverable 4: Policy Trainer CLI Skeleton

Add a CLI command that can train an initial CCR retrieval predictor from logged events.

Suggested command:

```bash
headroom policy train --events <policy-events.db> --target ccr_retrieval --output <artifact.json>
```

Implementation requirements:

- If scikit-learn is available, train logistic regression with calibrated probabilities or a clear calibration placeholder.
- If scikit-learn is not available, fail with a clear message or emit a deterministic baseline artifact.
- Split by time, not random, to avoid leakage.
- Report precision, recall, false positives, false negatives, and suggested threshold.
- Do not require network access.
- Add tests around argument parsing and fallback behavior.

If adding a full trainer is too large for the first pass, implement:

- schema loader,
- feature matrix builder,
- baseline threshold/rule artifact emitter,
- TODO notes with tests covering the present behavior.

## Deliverable 5: CCR Retrieval Predictor Shadow Mode

Wire the policy scorer into the proxy path in shadow mode.

Suggested insertion points:

- before upstream request, where `ContextTracker.analyze_query()` recommendations are already calculated or could be calculated,
- after CCR response handling, where actual labels can be written.

Behavior:

- When policy mode is `shadow`, log `policy_shadow_decisions` but do not change the prompt.
- Log whether the policy would have pre-expanded a CCR slice.
- After the upstream response, label whether actual `headroom_retrieve` happened.
- Expose counters or stats for would-act, actual-retrieved, false positive, false negative if feasible.

Requirements:

- New env/config gates, all default off:
  - `HEADROOM_POLICY_ENABLED`
  - `HEADROOM_POLICY_EVENTS_ENABLED`
  - `HEADROOM_POLICY_DIR`
  - `HEADROOM_POLICY_MODE=shadow|active`
- Shadow mode must not change request bytes.
- Add unit tests or handler-level tests verifying shadow mode does not mutate outbound request bodies.

## Deliverable 6: Active CCR Search-Slice Pre-Expansion

Add the first active behavior, guarded behind opt-in flags and high confidence.

Behavior:

- If target is `ccr_retrieval`, decision action is `pre_expand_ccr`, confidence is above threshold, and mode is active:
  - retrieve a bounded search slice from CCR store, not the full original;
  - inject that slice into the live zone/latest user tail or equivalent cache-safe location;
  - cap injected size, e.g. 1,000-2,000 tokens;
  - record `acted=1` in `policy_shadow_decisions`.

Safety gates:

- workspace key must match;
- model/system/tools policy scope must match;
- no secrets/auth/payment/destructive context signals;
- not streaming initially unless the handler path is explicitly safe;
- if retrieval/search fails, continue without mutation.

Acceptance:

- A test shows active mode can inject a bounded search slice for a controlled CCR entry.
- A test shows active mode does nothing when confidence is below threshold.
- A test shows active mode does nothing on workspace mismatch or missing workspace.
- A test shows active mode does nothing when policy is disabled.

## Deliverable 7: Canonical Cache, Materialized Views, and Routine Responder Skeletons

Do not fully activate these in the initial pass. Add interfaces and shadow instrumentation.

### Canonical Response Cache

Add a canonical-key builder with tests:

- model family
- normalized system/tools hash
- workspace key
- policy version
- normalized latest user intent
- normalized tool output shape
- memory policy version

Use it only for shadow `would_hit` logging initially.

### Materialized Tool-Result Views

Add an interface for typed views:

- `tool_output_hash`
- `tool_name`
- `workspace_key`
- `view_type`
- `schema_hash`
- `source_fingerprint`
- `projection_json`

Implement one simple view if practical:

- grouped ripgrep/search result index, or
- test failure summary view.

Keep reuse in shadow mode initially.

### Routine-Turn Local Responder

Add a classifier/template registry skeleton:

- passing test output
- empty successful command
- file-not-found recovery instruction
- memory save ack

Do not serve local final answers by default. Shadow-log only.

## Deliverable 8: Documentation

Add concise docs:

- `wiki/local-policy-control-plane.md` or equivalent
- explain goals, flags, training loop, safety gates, shadow mode, and active CCR pre-expansion
- explicitly state that this does not train a general local assistant
- include an example train/shadow/active workflow

Avoid machine-specific paths in docs. Use repo-relative paths or placeholders.

## Self-Improvement Protocol

Make the goal self-improving through durable, reviewable feedback loops:

1. Inspect policy/test/log evidence produced by this run before finishing.
2. Identify repeated mistakes, unclear repo conventions, missing tests, unsafe assumptions, false positives, false negatives, and surprising shadow/active-policy behavior.
3. Propose durable updates only in the right layer:
   - `AGENTS.md` for always-on repository rules.
   - `.agents/skills/headroom-policy-control-plane/SKILL.md` for repeatable policy-control-plane workflow steps, if the skill exists or is added.
   - `wiki/local-policy-control-plane.md` for product/design documentation.
   - tests, fixtures, or metrics for behavior that must not regress.
4. Do not update durable guidance from one-off uncertainty. Require observed evidence, repeated failure, or a clearly missing safety gate.
5. Keep self-improvement changes reviewable and scoped. Do not silently broaden active policy behavior.
6. Use hooks only for mechanical enforcement, such as path-privacy scans, artifact shape validation, or requiring tests when policy active mode changes. Do not put fuzzy reasoning in hooks.
7. Add automations only after the manual shadow-decision, labeling, evaluation, and retrospective loop is stable and the automation prompt has been tested manually.

The intended loop is:

```text
shadow decisions -> labels -> evaluation report -> implementation retrospective -> durable instruction/test/doc update -> next implementation run
```

Concrete Headroom examples:

- If active CCR pre-expansion causes a false positive in a regression test, add or tighten a fixture/test before changing durable guidance.
- If multiple runs forget shadow-mode request-byte preservation, add an always-on `AGENTS.md` rule or a mechanical test gate.
- If a workflow step is useful but too detailed for always-on guidance, move it into `.agents/skills/headroom-policy-control-plane/SKILL.md`.
- If user-facing policy behavior or safety rationale changes, update `wiki/local-policy-control-plane.md`.

## Testing Expectations

Run targeted tests first:

```bash
python -m pytest tests/test_policy -q
python -m pytest tests/test_ccr_response_handler.py tests/test_ccr_response_handler_extra.py -q
python -m pytest tests/test_token_headroom_mode.py -q
```

If the repo uses a different standard test runner in current CI, follow that. Do not run broad formatting that creates unrelated churn.

## Definition of Done

Initial version is done when:

- policy event store exists and is tested;
- feature extraction for CCR retrieval prediction exists and is tested;
- policy artifact loading/scoring exists and is tested;
- CLI trainer or baseline artifact emitter exists and is documented;
- proxy can run policy in shadow mode without mutating outbound request bytes;
- actual CCR retrieval events create labels for later training;
- active CCR search-slice pre-expansion exists behind opt-in flags and strict gates;
- canonical cache/materialized view/routine responder interfaces exist in shadow or skeleton form;
- docs explain the training loop and safety model;
- end-of-run retrospective records evidence, surprises, ambiguous points, durable guidance changes or proposals, and remaining unknowns;
- targeted tests pass or any failures are clearly documented with next steps.

## Suggested Implementation Order

1. Add `headroom/policy/` package, event store, artifact loader, scorer, and tests.
2. Add feature extraction for CCR retrieval prediction.
3. Add CLI skeleton for `headroom policy train`.
4. Wire event logging and shadow decisions into proxy CCR paths.
5. Add actual-label recording after CCR response handling.
6. Add opt-in active pre-expansion for bounded CCR search slices.
7. Add canonical cache key/view/routine responder skeletons.
8. Write docs and run targeted tests.

## Expected Final Report

When complete, summarize:

- files changed;
- new flags/config;
- how to train a policy artifact;
- how to run shadow mode;
- how to enable active CCR pre-expansion;
- tests run and results;
- durable guidance proposed or changed, with the evidence that justified it;
- what surprised the run, what failed or was ambiguous, and which instruction would have prevented wasted work;
- known limitations and recommended next steps.
