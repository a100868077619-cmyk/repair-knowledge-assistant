#!/usr/bin/env python
"""Recover per-run model usage from the zcode CLI session database.

The harness's --json usage extraction failed for 42/72 runs (non-constant
output shape).  Token facts are recoverable from the CLI's own durable
accounting: session.directory == run worktree path, model_usage rows carry
per-request usage.  Requests with status='error' (rate_limited) carry zero
tokens and mean the agent never (or only partially) executed -- recorded
separately so infrastructure failures are not mistaken for capability
failures.  Append-only: writes runs/<id>/usage-recovered.json, never
mutates run.json.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

S4_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(S4_DIR))
STATE_DIR = S4_DIR.parents[2] / "reports" / "fleet/s4"
SPEC_PATH = S4_DIR / "spec_tasks.json"
DB = Path.home() / ".zcode/cli/db/db.sqlite"

con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
tasks = {t["id"]: t for t in spec["tasks"]}

summary = {"recovered": 0, "never_executed": [], "partial": 0, "full": 0}
for run_dir in sorted((STATE_DIR / "runs").iterdir()):
    run_id = run_dir.name
    rec_path = run_dir / "run.json"
    if not rec_path.is_file():
        continue
    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    task = tasks[rec["task"]]
    rows = con.execute(
        """
        select m.status, m.input_tokens, m.cache_read_input_tokens,
               m.output_tokens, m.cache_creation_input_tokens,
               m.duration_ms, m.model_id, m.provider_id
        from session s join model_usage m on m.session_id = s.id
        where s.directory = ?
        """,
        (f"/home/hj/projects/rka-s4-runs/{run_id}",),
    ).fetchall()
    completed = [r for r in rows if r[0] == "completed"]
    errored = [r for r in rows if r[0] != "completed"]
    agg = {
        "requests_completed": len(completed),
        "requests_errored": len(errored),
        "error_kinds": sorted({(r[0]) for r in errored}),
        "input_tokens": sum(r[1] for r in completed),
        "cache_read_tokens": sum(r[2] for r in completed),
        "output_tokens": sum(r[3] for r in completed),
        "cache_write_tokens": sum(r[4] for r in completed),
        "duration_ms": sum(r[5] for r in completed),
        "model": sorted({r[6] for r in completed if r[6]}),
        "provider": sorted({r[7] for r in completed if r[7]}),
    }
    billable = (agg["input_tokens"] - agg["cache_read_tokens"]
                + agg["output_tokens"] + agg["cache_write_tokens"])
    agg["billable_tokens"] = billable
    unit = (Decimal(str(task["budget"]["max_cost_yuan"]))
            / Decimal(str(task["budget"]["max_tokens"])))
    agg["cost_yuan_attempted"] = str((unit * Decimal(billable)).quantize(Decimal("0.0001")))
    if agg["requests_completed"] == 0:
        summary["never_executed"].append(run_id)
        agg["execution_class"] = "never_executed_provider_errors"
    elif errored:
        agg["execution_class"] = "partial_provider_errors"
        summary["partial"] += 1
    else:
        agg["execution_class"] = "full"
        summary["full"] += 1
    agg["note"] = ("recovered from zcode CLI db model_usage (session.directory match); "
                   "append-only correction of harness metering gaps; R-3/R-4 basis")
    (run_dir / "usage-recovered.json").write_text(
        json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    summary["recovered"] += 1

from s4_harness import Journal, STATE_DIR as SD  # noqa: E402

Journal(SD / "journal.jsonl").append(
    "usage_recovered",
    {"runs": summary["recovered"], "never_executed": len(summary["never_executed"]),
     "partial": summary["partial"], "full": summary["full"],
     "source": "zcode CLI db sqlite (read-only)"})
print(json.dumps(summary, ensure_ascii=False, indent=2))
