# S4 Harness Hardening Review — 2026-10-29

## Status

- Scope: S4 harness acceptance authenticity, global cost circuit breaker, and per-run source-version provenance.
- Result: implementation and targeted offline verification complete.
- Repository: `/home/hj/projects/repair-knowledge-assistant`
- Branch / HEAD: `main` / `1a2a1fe81f7a4d7f2d8b134606e5da74fc42def1`
- No commit or push was performed.

## Files changed by this task

1. `scripts/fleet/s4/s4_harness.py`
2. `scripts/fleet/s4/test_s4_harness.py`
3. This new review report.

The previously created `s4-historical-audit-erratum-2026-10-29.md` and all earlier worktree differences remain untouched.

## Implemented controls

### 1. Machine acceptance authenticity

A run cannot become `passed` solely because acceptance commands or pre-existing tests happen to pass. The successful attempt must have:

- at least one successful model request, determined from a zero exit code and a complete usage meter with a positive `modelRequestCount`;
- a non-empty effective target change within the task's allowed globs;
- no path violations or commits made outside the task's expected workflow;
- passing task acceptance and regression suites;
- no task-budget trip or global-budget stop.

When the prerequisites are absent, acceptance/suite execution is skipped and explicitly recorded as skipped; the run cannot pass. This avoids repeating the historical failure mode where seeded files or an empty dispatch could be reported as successful delivery.

### 2. Materialized inputs and fixtures

The worktree's `.s4/materialized.json` now records the SHA-256 of every file injected before dispatch. The harness captures this manifest before the model can modify the worktree.

- An injected file unchanged from its captured baseline is not counted as task output.
- If an injected file is actually changed, that diff is evaluated against the task's allowed paths.
- Empty, non-materialized untracked files do not count as effective delivery.
- Missing or malformed materialization metadata fails closed.

This is a content-baseline check, not a blanket exemption that an agent could rewrite after dispatch.

### 3. Global cost accounting and reservation gate

The harness now distinguishes:

- `usage_attempted.cost_yuan`: estimated cost incurred by requests, including requests whose local budget charge is rejected;
- `budget_used.cost_amount`: cost deductions accepted by the per-run budget manager;
- `global_budget` accounting: observed incurred cost, active reservations, available headroom, and breaker state.

Before dispatch, the harness atomically reserves the request's maximum remaining cost exposure under a cross-process file lock. After a response, it appends a `request_usage` journal event **before** attempting the local budget charge. The global ledger then reconciles the reservation against the durable usage event.

The global cost total is reconstructed from run records, recovered usage records, and request journal events without adding duplicate views of the same run. The ledger is fail-closed when:

- estimated incurred cost reaches the cap;
- observed cost plus reservations would overcommit the cap;
- request usage is not safely meterable;
- a reservation remains unresolved after its owning process exits;
- the ledger schema/cap, run records, or journal integrity cannot be verified.

If concurrent reservations temporarily leave insufficient headroom for a run's maximum exposure, the run is deferred and returned to `queued` without issuing a model request. It is not marked as a task failure merely because another active run temporarily holds the headroom.

### 4. Per-run harness provenance

Each new run record uses `run_schema_version: 2` and records:

- Git commit at run start;
- SHA-256 of the exact harness file;
- SHA-256 of the frozen task specification;
- SHA-256 of the budget-manager source;
- Python version and executable;
- relevant dirty source paths.

The same identity is written to the `run_start` journal event. The harness checks that the source identity is still the same before each model dispatch and verifies it again at run completion. Version lookup failure or mid-run drift prevents further dispatch and prevents the run from being accepted.

### 5. Status and report semantics

Status/report output now separates estimated incurred cost from accepted budget deductions and includes unknown-usage stages and global-breaker state. Read-only report/status snapshots do not persist a breaker trip merely as a side effect of inspection.

## Targeted verification

Command:

```bash
.venv/bin/python -B -m unittest -v scripts/fleet/s4/test_s4_harness.py
```

Result: **36 tests passed**.

Coverage includes:

- existing frozen S4 spec, queue, budget arithmetic, journal, JSON extraction, path-compliance, and PT-01 fixture checks;
- successful-model-request and effective-target-change gates;
- injected-file baseline hashes and empty untracked-file handling;
- concurrent global-cost reservations, settlement, recovered-cost deduplication, unresolved reservations, and unknown-usage breaker behavior;
- preservation of incurred cost when the per-run budget charge rejects it;
- fail-closed version acquisition and version drift;
- deferral and queue re-queueing when global headroom is temporarily insufficient.

Additional checks:

- In-memory Python compilation passed for both changed Python files.
- `git diff --check` passed.
- No application integration suite, S4 experiment, or model request was run during this task.

## Integrity and scope verification

- The original worktree state had 55 status entries after the prior audit erratum. The current worktree has 57 before this report; removing the two S4 code/test modifications reproduces the previous status hash exactly: `504ef2c3282d57b06d8542c6b5aea4ebb6709a61d2a7643a77002d7e5127e992`.
- Protected evidence hashes remained unchanged for `metrics.json`, `queue.json`, `journal.jsonl`, `EXECUTION-RECORD.md`, the original S4 report, the prior audit erratum, blind-review verdicts, the frozen task specification, and sampled run/recovery records.
- No `global-budget.json` was created in the real S4 state directory; tests used temporary directories.
- The historical run records, metrics, queue, journal, blind-review material, task specification, and prior reports were not rewritten.
- No files were staged, committed, or pushed.

Source hashes at verification time:

- `scripts/fleet/s4/s4_harness.py`: `9d10d411a02895866a53f0fa8c1a68bfe75be81b75018b3ccfa2bdb23b2985a8`
- `scripts/fleet/s4/test_s4_harness.py`: `56843b99d64ce9ebe5078ba351fa831a290f50750fc8853482cc605a1559274c`

## Limits and next gate

The global cost meter remains a **temporary linear estimate**, not a verified provider invoice. A request already issued to the provider cannot be cancelled retroactively. If actual usage exceeds its reservation and pushes incurred cost plus other active reservations beyond the cap, the breaker latches and blocks subsequent dispatch; if the total remains within the cap, the observed estimate is retained and the next reservation uses the updated headroom. Unknown usage deliberately leaves the breaker latched and requires audited reconciliation; there is no automatic reset.

The prior audit estimated historical incurred cost at **¥198.076** against the existing **¥189.20** cap. Therefore, the current S4 state must refuse further model dispatch. Do not reset or bypass that breaker. A future small pilot requires a separately approved, isolated experiment state/budget or an explicit audited reset decision. This task does not authorize a new experiment.
