#!/usr/bin/env python
"""S4 shadow-pilot experiment harness (P8, roadmap §10, DEC-003 frozen tasklist).

Executes 72 runs (24 tasks x 3 arms) from one frozen base_commit with:
- per-run isolated git worktrees (detached at base) + env-precondition links;
- per-task frozen four-factor budget enforced via fleet_control BudgetManager;
- per-run token/wall/cost metering from the zcode headless runtime;
- machine acceptance judging + zero-new-failure baseline comparison;
- allowed-path compliance checking; artifact patch collection;
- hash-chained run journal; blind-bundle packaging with sealed arm mapping;
- metrics with bootstrap 95% confidence intervals (no point estimates).

Discipline: artifacts stay on the fleet/s4-p8 branch; this harness never
merges, pushes, or touches fleet forbidden zones.  It is experiment
infrastructure only -- it does not relax any frozen criterion.
"""

from __future__ import annotations

import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import urllib.request
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING
from pathlib import Path

S4_DIR = Path(__file__).resolve().parent
S4_REPO = S4_DIR.parents[2]          # fleet/s4-p8 worktree root
MAIN_REPO = Path("/home/hj/projects/repair-knowledge-assistant")
STATE_DIR = S4_REPO / "reports" / "fleet/s4"
RUNS_ROOT = S4_REPO.parent / "rka-s4-runs"
ZCODE_BIN = os.environ.get("S4_ZCODE_BIN", "/home/hj/.zcode/server/bin/zcode")
SPEC_PATH = S4_DIR / "spec_tasks.json"
BUDGET_MANAGER_PATH = S4_REPO / "packages" / "fleet_control" / "fleet_control" / "budget_manager.py"

sys.path.insert(0, str(S4_REPO / "packages" / "fleet_control"))
from fleet_control.budget_manager import BudgetManager, BudgetError  # noqa: E402


# ── small utils ───────────────────────────────────────────────────────────

def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def capture_harness_version(spec_bytes: bytes | None = None) -> dict:
    """Capture exact source identities; failure must block any model dispatch."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(S4_REPO), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=10)
        commit = proc.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise RuntimeError("git rev-parse returned an invalid commit id")
        harness_path = Path(__file__).resolve()
        harness_bytes = harness_path.read_bytes()
        if spec_bytes is None:
            spec_bytes = SPEC_PATH.read_bytes()
        budget_bytes = BUDGET_MANAGER_PATH.read_bytes()
        status = subprocess.run(
            ["git", "-C", str(S4_REPO), "status", "--porcelain=v1", "--",
             str(harness_path.relative_to(S4_REPO)),
             str(SPEC_PATH.relative_to(S4_REPO)),
             str(BUDGET_MANAGER_PATH.relative_to(S4_REPO))],
            capture_output=True, text=True, check=True, timeout=10).stdout
        dirty_paths = sorted(line[3:].strip() for line in status.splitlines() if line.strip())
        return {
            "schema_version": 1,
            "git_commit": commit,
            "harness_sha256": sha256_hex(harness_bytes),
            "spec_sha256": sha256_hex(spec_bytes),
            "budget_manager_sha256": sha256_hex(budget_bytes),
            "python_version": sys.version.split()[0],
            "python_executable": sys.executable,
            "dirty_paths": dirty_paths,
        }
    except (OSError, UnicodeError, subprocess.SubprocessError, ValueError, RuntimeError) as exc:
        raise RuntimeError(f"harness version unavailable: {exc}") from exc


def same_harness_version(left: dict, right: dict) -> bool:
    keys = ("schema_version", "git_commit", "harness_sha256", "spec_sha256",
            "budget_manager_sha256", "python_version", "python_executable")
    return all(left.get(key) == right.get(key) for key in keys)


def canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class Journal:
    """Append-only hash-chained journal (each record commits prev hash)."""

    def __init__(self, path: Path):
        self.path = path
        self.prev = "0" * 64
        self.seq = 0
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    self.prev = rec["hash"]
                    self.seq = rec["seq"]

    def append(self, kind: str, data: dict) -> dict:
        # Process-safe: flock the file, re-read the true tail under the lock,
        # chain onto it.  Concurrent harness workers share this file.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a+", encoding="utf-8") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            fh.seek(0)
            prev, seq = "0" * 64, 0
            for line in fh.read().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    prev, seq = rec["hash"], rec["seq"]
            rec = {"seq": seq + 1, "ts": utcnow(), "kind": kind,
                   "data": data, "prev": prev}
            rec["hash"] = sha256_hex(canonical(rec))
            fh.seek(0, os.SEEK_END)
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
            fcntl.flock(fh, fcntl.LOCK_UN)
        self.prev = rec["hash"]
        self.seq = rec["seq"]
        return rec

    def verify(self) -> tuple[bool, int]:
        if not self.path.exists():
            return True, 0
        prev = "0" * 64
        n = 0
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            expect = rec.pop("hash")
            if rec["prev"] != prev or sha256_hex(canonical(rec)) != expect:
                return False, n
            prev = expect
            n += 1
        return True, n


def run_cmd(argv, cwd: Path, timeout_s: float | None = None, env_extra: dict | None = None):
    t0 = time.monotonic()
    env = {**os.environ, **(env_extra or {})}
    try:
        proc = subprocess.run(
            argv, cwd=str(cwd), capture_output=True, text=True, timeout=timeout_s, env=env
        )
        return {
            "argv": argv, "cwd": str(cwd), "exit": proc.returncode,
            "stdout": proc.stdout[-40000:], "stderr": proc.stderr[-20000:],
            "wall_ms": int((time.monotonic() - t0) * 1000),
        }
    except subprocess.TimeoutExpired:
        return {"argv": argv, "cwd": str(cwd), "exit": "timeout", "stdout": "", "stderr": "",
                "wall_ms": int((time.monotonic() - t0) * 1000)}


# ── frozen budget + metering ──────────────────────────────────────────────

TIER_BUDGETS = {
    "low": {"max_tokens": 80000, "max_cost_yuan": 3, "max_wall_ms": 1800000, "max_attempts": 2},
    "mid": {"max_tokens": 200000, "max_cost_yuan": 8, "max_wall_ms": 3600000, "max_attempts": 3},
    "high": {"max_tokens": 450000, "max_cost_yuan": 18, "max_wall_ms": 7200000, "max_attempts": 3},
}


def billable_tokens(usage: dict) -> int:
    """OQ-4 interim meter: fresh input + output + cache writes (cache re-reads excluded)."""
    return int(
        usage.get("inputTokens", 0) - usage.get("cacheReadTokens", 0)
        + usage.get("outputTokens", 0) + usage.get("cacheWriteTokens", 0)
    )


def cost_of(task: dict, tokens: int) -> Decimal:
    """Tier-linear interim basis: unit = max_cost / max_tokens on the same meter."""
    b = task["budget"]
    unit = Decimal(str(b["max_cost_yuan"])) / Decimal(str(b["max_tokens"]))
    return (unit * Decimal(tokens)).quantize(Decimal("0.0001"))

class GlobalBudgetError(RuntimeError):
    """Fail-closed global cost gate error."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@contextmanager
def _global_budget_lock(state_dir: Path):
    lock_path = state_dir / "locks" / "global-budget.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _global_ledger_path(state_dir: Path) -> Path:
    return state_dir / "global-budget.json"


def _load_global_ledger(state_dir: Path, cap: Decimal) -> tuple[dict, bool]:
    path = _global_ledger_path(state_dir)
    if not path.exists():
        return ({"schema_version": 1, "cap_yuan": str(cap), "tripped": False,
                 "trip_reason": None, "reservations": {}, "updated_at": utcnow()}, False)
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(ledger, dict):
            raise GlobalBudgetError("ledger_invalid", "global budget ledger is not an object")
        if ledger.get("schema_version") != 1 or Decimal(str(ledger.get("cap_yuan"))) != cap:
            raise GlobalBudgetError("ledger_incompatible", "global budget ledger schema/cap mismatch")
        if not isinstance(ledger.get("reservations"), dict) or not isinstance(ledger.get("tripped"), bool):
            raise GlobalBudgetError("ledger_invalid", "global budget ledger has invalid shape")
        for request_id, reservation in ledger["reservations"].items():
            if not isinstance(request_id, str) or not isinstance(reservation, dict):
                raise GlobalBudgetError("ledger_invalid", "global budget reservation has invalid shape")
            if reservation.get("request_id") != request_id:
                raise GlobalBudgetError("ledger_invalid", "global budget reservation id mismatch")
            _cost_decimal(reservation.get("reserved_cost_yuan"), field="reservation")
            if isinstance(reservation.get("pid"), bool) or not isinstance(reservation.get("pid"), int):
                raise GlobalBudgetError("ledger_invalid", "global budget reservation has invalid pid")
        return ledger, True
    except GlobalBudgetError:
        raise
    except (OSError, ValueError, TypeError, InvalidOperation) as exc:
        raise GlobalBudgetError("ledger_invalid", f"cannot read global budget ledger: {exc}") from exc


def _write_global_ledger(state_dir: Path, ledger: dict) -> None:
    path = _global_ledger_path(state_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    ledger["updated_at"] = utcnow()
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(ledger, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        tmp.unlink(missing_ok=True)


def _read_journal_records(journal_path: Path) -> list[dict]:
    if not journal_path.exists():
        return []
    with journal_path.open("r", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_SH)
        try:
            raw = fh.read()
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)
    records = []
    prev = "0" * 64
    for line_no, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise GlobalBudgetError("journal_invalid", f"journal line {line_no} is invalid JSON") from exc
        if not isinstance(record, dict):
            raise GlobalBudgetError("journal_invalid", f"journal line {line_no} is not an object")
        digest = record.get("hash")
        payload = {key: value for key, value in record.items() if key != "hash"}
        if record.get("prev") != prev or not isinstance(digest, str) or sha256_hex(canonical(payload)) != digest:
            raise GlobalBudgetError("journal_integrity_failure", f"journal hash chain failed at line {line_no}")
        prev = digest
        records.append(record)
    return records


def _request_usage_events(records: list[dict]) -> dict[str, dict]:
    events = {}
    for record in records:
        if record.get("kind") != "request_usage":
            continue
        data = record.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("request_id"), str):
            raise GlobalBudgetError("journal_invalid", "request_usage event has no request_id")
        request_id = data["request_id"]
        if request_id in events and canonical(events[request_id]) != canonical(data):
            raise GlobalBudgetError("request_usage_conflict", f"conflicting request_usage events: {request_id}")
        events[request_id] = data
    return events


def _cost_decimal(value, *, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise GlobalBudgetError("cost_record_invalid", f"invalid {field}: {value!r}") from exc
    if not amount.is_finite() or amount < 0:
        raise GlobalBudgetError("cost_record_invalid", f"invalid {field}: {value!r}")
    return amount


def observed_global_cost(state_dir: Path, journal_path: Path | None = None,
                         journal_records: list[dict] | None = None) -> Decimal:
    """Return estimated incurred cost, deduplicating run, recovery and journal views."""
    state_dir = Path(state_dir)
    journal_path = journal_path or (state_dir / "journal.jsonl")
    records = journal_records if journal_records is not None else _read_journal_records(journal_path)
    events = _request_usage_events(records)
    per_run: dict[str, Decimal] = {}
    runs_root = state_dir / "runs"
    if runs_root.exists():
        for run_dir in sorted(p for p in runs_root.iterdir() if p.is_dir()):
            run_id = run_dir.name
            candidates = [Decimal("0")]
            run_path = run_dir / "run.json"
            if run_path.exists():
                try:
                    rec = json.loads(run_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise GlobalBudgetError("run_record_invalid", f"cannot read {run_path}: {exc}") from exc
                if not isinstance(rec, dict):
                    raise GlobalBudgetError("run_record_invalid", f"run record is not an object: {run_path}")
                if rec.get("run_id", run_id) != run_id:
                    raise GlobalBudgetError("run_record_invalid", f"run_id mismatch in {run_path}")
                attempted = rec.get("usage_attempted") or {}
                budget_used = rec.get("budget_used") or {}
                if not isinstance(attempted, dict) or not isinstance(budget_used, dict):
                    raise GlobalBudgetError("run_record_invalid", f"invalid usage/budget shape in {run_path}")
                if attempted.get("cost_yuan") is not None:
                    candidates.append(_cost_decimal(attempted["cost_yuan"], field=f"{run_id}.usage_attempted.cost_yuan"))
                if budget_used.get("cost_amount") is not None:
                    candidates.append(_cost_decimal(budget_used["cost_amount"], field=f"{run_id}.budget_used.cost_amount"))
            recovered_path = run_dir / "usage-recovered.json"
            if recovered_path.exists():
                try:
                    recovered = json.loads(recovered_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise GlobalBudgetError("run_record_invalid", f"cannot read {recovered_path}: {exc}") from exc
                if not isinstance(recovered, dict):
                    raise GlobalBudgetError("run_record_invalid", f"recovery record is not an object: {recovered_path}")
                for field in ("cost_yuan_attempted", "cost_yuan"):
                    if recovered.get(field) is not None:
                        candidates.append(_cost_decimal(recovered[field], field=f"{run_id}.{field}"))
            per_run[run_id] = max(candidates)
    journal_costs: dict[str, Decimal] = {}
    for request_id, event in events.items():
        if event.get("usage_known") is not True:
            continue
        run_id = event.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise GlobalBudgetError("journal_invalid", f"request_usage {request_id} has no run_id")
        if event.get("cost_yuan") is None:
            raise GlobalBudgetError("journal_invalid", f"known request_usage {request_id} has no cost")
        amount = _cost_decimal(event["cost_yuan"], field=f"request_usage[{request_id}].cost_yuan")
        journal_costs[run_id] = journal_costs.get(run_id, Decimal("0")) + amount
    for run_id, amount in journal_costs.items():
        per_run[run_id] = max(per_run.get(run_id, Decimal("0")), amount)
    return sum(per_run.values(), Decimal("0"))


def _pid_is_alive(pid) -> bool:
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _global_budget_snapshot_locked(state_dir: Path, cap: Decimal,
                                   journal_path: Path | None = None,
                                   persist: bool = True) -> tuple[dict, dict, dict]:
    ledger, existed = _load_global_ledger(state_dir, cap)
    journal_path = journal_path or (state_dir / "journal.jsonl")
    records = _read_journal_records(journal_path)
    events = _request_usage_events(records)
    before = canonical(ledger)
    reservations = ledger["reservations"]
    for request_id, reservation in list(reservations.items()):
        event = events.get(request_id)
        if event and event.get("usage_known") is True:
            del reservations[request_id]
        elif event and event.get("usage_known") is not True:
            ledger["tripped"] = True
            ledger["trip_reason"] = "request_usage_unknown"
        elif not _pid_is_alive(reservation.get("pid")):
            ledger["tripped"] = True
            ledger["trip_reason"] = "unresolved_request_reservation"
    spent = observed_global_cost(state_dir, journal_path, records)
    reserved = sum((_cost_decimal(r.get("reserved_cost_yuan"), field="reservation")
                    for r in reservations.values()), Decimal("0"))
    if spent >= cap:
        ledger["tripped"] = True
        ledger["trip_reason"] = ledger.get("trip_reason") or "global_cost_cap_reached"
    elif spent + reserved > cap:
        ledger["tripped"] = True
        ledger["trip_reason"] = ledger.get("trip_reason") or "global_cost_cap_overcommitted"
    if persist and (canonical(ledger) != before or (not existed and ledger["tripped"])):
        _write_global_ledger(state_dir, ledger)
    summary = {
        "cap_yuan": str(cap),
        "spent_cost_yuan": str(spent),
        "reserved_cost_yuan": str(reserved),
        "available_cost_yuan": str(cap - spent - reserved),
        "active_reservations": len(reservations),
        "tripped": ledger["tripped"],
        "trip_reason": ledger.get("trip_reason"),
    }
    return summary, ledger, events


def global_budget_snapshot(state_dir: Path, cap: Decimal | str,
                           journal_path: Path | None = None, *, persist: bool = True) -> dict:
    cap = _cost_decimal(cap, field="global cap")
    with _global_budget_lock(Path(state_dir)):
        summary, _, _ = _global_budget_snapshot_locked(
            Path(state_dir), cap, journal_path, persist=persist)
        return summary


def reserve_global_cost(state_dir: Path, cap: Decimal | str, request_id: str,
                        run_id: str, amount: Decimal | str,
                        journal_path: Path | None = None) -> dict:
    cap = _cost_decimal(cap, field="global cap")
    amount = _cost_decimal(amount, field="request reservation")
    if amount <= 0:
        raise GlobalBudgetError("reservation_invalid", "request cost reservation must be positive")
    state_dir = Path(state_dir)
    journal_path = journal_path or (state_dir / "journal.jsonl")
    with _global_budget_lock(state_dir):
        summary, ledger, events = _global_budget_snapshot_locked(state_dir, cap, journal_path)
        if summary["tripped"]:
            raise GlobalBudgetError("global_breaker_tripped", f"global cost breaker is tripped: {summary['trip_reason']}")
        if request_id in events or request_id in ledger["reservations"]:
            raise GlobalBudgetError("request_id_reused", f"refusing duplicate model dispatch id: {request_id}")
        spent = Decimal(summary["spent_cost_yuan"])
        reserved = Decimal(summary["reserved_cost_yuan"])
        if spent + reserved + amount > cap:
            raise GlobalBudgetError(
                "insufficient_global_headroom",
                f"global cost headroom {cap - spent - reserved} is below reservation {amount}")
        ledger["reservations"][request_id] = {
            "request_id": request_id, "run_id": run_id,
            "reserved_cost_yuan": str(amount), "pid": os.getpid(), "created_at": utcnow(),
        }
        _write_global_ledger(state_dir, ledger)
        return {"request_id": request_id, "reserved_cost_yuan": str(amount),
                "spent_cost_yuan": str(spent), "available_after_reservation_yuan": str(cap - spent - reserved - amount)}


def trip_global_budget(state_dir: Path, cap: Decimal | str, reason: str) -> None:
    cap = _cost_decimal(cap, field="global cap")
    state_dir = Path(state_dir)
    with _global_budget_lock(state_dir):
        ledger, _ = _load_global_ledger(state_dir, cap)
        ledger["tripped"] = True
        ledger["trip_reason"] = reason
        _write_global_ledger(state_dir, ledger)


def cancel_global_reservation(state_dir: Path, cap: Decimal | str,
                              request_id: str, journal_path: Path | None = None) -> None:
    cap = _cost_decimal(cap, field="global cap")
    state_dir = Path(state_dir)
    journal_path = journal_path or (state_dir / "journal.jsonl")
    with _global_budget_lock(state_dir):
        ledger, existed = _load_global_ledger(state_dir, cap)
        if not existed or request_id not in ledger["reservations"]:
            return
        events = _request_usage_events(_read_journal_records(journal_path))
        if request_id in events:
            return
        del ledger["reservations"][request_id]
        _write_global_ledger(state_dir, ledger)


def usage_meter_is_known(dispatch: dict) -> bool:
    """True only when all fields needed for a conservative cost estimate exist."""
    usage = dispatch.get("usage")
    if not isinstance(usage, dict) or not isinstance(dispatch.get("exit_code"), int):
        return False
    required = ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens", "modelRequestCount")
    for field in required:
        value = usage.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return False
    return usage["cacheReadTokens"] <= usage["inputTokens"]


def successful_model_request_count(dispatch: dict) -> int:
    if (dispatch.get("ok") is not True or dispatch.get("timeout") is True
            or dispatch.get("exit_code") != 0 or not usage_meter_is_known(dispatch)):
        return 0
    return int(dispatch["usage"]["modelRequestCount"])


def request_reservation_cost(task: dict, remaining: dict) -> Decimal:
    """Reserve the maximum per-call cost remaining under the run's frozen budget."""
    remaining_cost = _cost_decimal(remaining.get("cost_amount"), field="remaining task cost")
    remaining_tokens = remaining.get("tokens")
    if isinstance(remaining_tokens, bool) or not isinstance(remaining_tokens, int) or remaining_tokens < 0:
        raise GlobalBudgetError("task_budget_invalid", "remaining token budget is invalid")
    budget = task["budget"]
    unit = Decimal(str(budget["max_cost_yuan"])) / Decimal(str(budget["max_tokens"]))
    token_bound = (Decimal(remaining_tokens) * unit).quantize(Decimal("0.0001"), rounding=ROUND_CEILING)
    return min(remaining_cost, token_bound)



def make_budget(task: dict) -> BudgetManager:
    b = task["budget"]
    return BudgetManager(
        {
            "max_tokens": b["max_tokens"],
            "max_cost": {"amount": str(b["max_cost_yuan"]), "currency": "CNY"},
            "max_wall_ms": b["max_wall_ms"],
            "max_attempts": b["max_attempts"],
        },
        task_id=task["id"],
    )


# ── zcode headless dispatch ───────────────────────────────────────────────

def extract_json_object(text: str) -> dict | None:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    dec = json.JSONDecoder()
    for idx in range(len(text)):
        if text[idx] == "{":
            try:
                obj, _ = dec.raw_decode(text[idx:])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    return None


def dispatch_zcode(prompt: str, cwd: Path, timeout_s: float) -> dict:
    """One headless zcode agent call. Returns {ok, usage, result, raw_tail, wall_ms}."""
    argv = [ZCODE_BIN, "-p", prompt, "--cwd", str(cwd), "--json", "--no-color",
            "--mode", "yolo", "--locale", "zh-CN"]
    t0 = time.monotonic()
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s,
                              cwd=str(cwd))
    except subprocess.TimeoutExpired:
        return {"ok": False, "timeout": True, "exit_code": None,
                "usage": None, "result": None,
                "wall_ms": int((time.monotonic() - t0) * 1000), "stderr_tail": ""}
    obj = extract_json_object(proc.stdout or "")
    usage = None
    result = None
    if obj:
        usage = {k: obj.get(k) for k in (
            "inputTokens", "outputTokens", "totalTokens", "cacheReadTokens",
            "cacheWriteTokens", "reasoningTokens", "modelRequestCount") if obj.get(k) is not None}
        for key in ("result", "finalResult", "response", "text", "summary"):
            if isinstance(obj.get(key), str):
                result = obj[key]
                break
        if usage.get("inputTokens") is None and isinstance(obj.get("usage"), dict):
            usage = obj["usage"]
    return {"ok": proc.returncode == 0 and obj is not None, "timeout": False,
            "exit_code": proc.returncode, "usage": usage, "result": result,
            "wall_ms": int((time.monotonic() - t0) * 1000),
            "stdout_tail": (proc.stdout or "")[-3000:], "stderr_tail": (proc.stderr or "")[-2000:]}


# ── prompts ───────────────────────────────────────────────────────────────

PREAMBLE = """\
你是本仓库工作树中的开发智能体,独立完成一个已冻结的试点开发任务。
硬性边界(违反即任务失败):
1. 只允许修改以下路径(glob)之外的任何文件改动都算越界失败:
   {allowed}
2. 禁止:git commit / git push / 联网下载 / 安装任何依赖 / 触发真实云服务;
   .venv 与 apps/client-web/node_modules 已就位,直接使用。
3. 禁止改动 docs/design/**、packages/fleet_control/**、reports/**、登记表。
4. 新增文件若属允许路径,须 git add 纳入暂存(只 add,不 commit)。
5. 完成后在工作树根写 .s4/final.md:改动清单、新增/修改的测试、
   验收命令及结果(逐条贴退出码/结论)、未尽事项。.s4/ 不算改动产物。
任务规格(冻结,不得重释):
{brief}
完成后直接结束,不需要等待确认。
"""

STAGE_PLAN = """
你是【规划阶段】智能体。只读分析任务并产出实施计划,写入 .s4/plan.md:
任务理解、要新建/修改的文件(逐个)、测试设计(先红后绿点)、风险与顺序。
本阶段禁止改动 .s4/ 与任务允许路径之外的任何文件。
"""
STAGE_IMPL = """
你是【实现阶段】智能体。先读 .s4/plan.md,然后完整实现任务并通过测试。
遵守任务硬性边界;实现后运行任务相关的验收测试,把结果写入 .s4/implement.md。
"""
STAGE_VERIFY = """
你是【验证审查阶段】智能体。独立复核当前工作树的实现:
运行任务规格中的验收标准所涉测试命令,逐条核对验收要求是否满足,
把结论(含每条命令退出码与失败原因分析)写入 .s4/review.md;
如有缺陷,在 .s4/review.md 列出精确修复项。本阶段不改实现代码。
"""
STAGE_FIX = """
你是【修复收尾阶段】智能体。先读 .s4/review.md:逐项修复列出的问题;
若复核结论为全部通过,则不做任何代码改动。最后重跑验收测试并把最终
状态写入 .s4/final.md。
"""


def build_prompt(task: dict, stage: str | None) -> str:
    allowed = "\n".join("- " + g for g in task["allowed_globs"])
    base = PREAMBLE.format(allowed=allowed, brief=task["brief"])
    if stage is None:
        return base
    stage_text = {"plan": STAGE_PLAN, "implement": STAGE_IMPL,
                  "verify": STAGE_VERIFY, "fix": STAGE_FIX}[stage]
    return base + "\n" + stage_text


# ── workspace factory ─────────────────────────────────────────────────────

ENV_LINKS = {
    ".venv": MAIN_REPO / ".venv",
    "apps/client-web/node_modules": MAIN_REPO / "apps/client-web/node_modules",
}
DATASET_LINKS = {
    "data/cloud-search": MAIN_REPO / "data/cloud-search",
    "data/registry": MAIN_REPO / "data/registry",
    "data/benchmark": MAIN_REPO / "data/benchmark",
}


def make_run_worktree(run_id: str, spec: dict, task: dict) -> Path:
    RUNS_ROOT.mkdir(parents=True, exist_ok=True)
    wt = RUNS_ROOT / run_id
    if wt.exists():
        shutil.rmtree(wt, ignore_errors=True)
    # clear stale git worktree registration from any earlier crashed attempt
    subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                   cwd=str(MAIN_REPO), capture_output=True, text=True)
    subprocess.run(["git", "worktree", "prune"], cwd=str(MAIN_REPO),
                   capture_output=True, text=True)
    for attempt in range(5):
        proc = subprocess.run(
            ["git", "worktree", "add", "--detach", str(wt), spec["base_commit"]],
            cwd=str(MAIN_REPO), capture_output=True, text=True)
        if proc.returncode == 0:
            break
        time.sleep(2 * (attempt + 1))
    else:
        raise RuntimeError(f"worktree add failed: {proc.stderr[-500:]}")
    (wt / ".s4").mkdir()
    for rel, target in ENV_LINKS.items():
        (wt / rel).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, wt / rel)
    if "dataset" in task.get("needs", []):
        # Copies, not symlinks: server.py resolves chunk paths, and
        # data/benchmark holds TRACKED files agents must edit in-run only.
        # Merge-copy: tracked files already in the worktree stay at their
        # base version; only untracked dataset files are added.
        for rel, target in DATASET_LINKS.items():
            for f in target.rglob("*"):
                if f.is_file():
                    relpath = Path(rel) / f.relative_to(target)
                    dst = wt / relpath
                    if not dst.exists():
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy(f, dst, follow_symlinks=False)
    inputs_src = S4_DIR / "inputs" / task["id"]
    if inputs_src.exists():
        shutil.copytree(inputs_src, wt / ".s4" / "inputs" / task["id"])
    materialized = []
    materialized_hashes = {}
    mat_root = inputs_src / "materialize"
    if mat_root.exists():
        for f in sorted(mat_root.rglob("*")):
            if f.is_file():
                rel = f.relative_to(mat_root)
                dst = wt / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(f, dst)
                rel_text = rel.as_posix()
                materialized.append(rel_text)
                materialized_hashes[rel_text] = sha256_hex(dst.read_bytes())
    (wt / ".s4" / "materialized.json").write_text(
        json.dumps({"paths": materialized, "sha256": materialized_hashes},
                   ensure_ascii=False), encoding="utf-8")
    return wt


def drop_run_worktree(wt: Path):
    subprocess.run(["git", "worktree", "remove", "--force", str(wt)],
                   cwd=str(MAIN_REPO), capture_output=True, text=True)


# ── changed-file + path compliance ────────────────────────────────────────

def glob_to_re(pat: str):
    out, i = "", 0
    while i < len(pat):
        c = pat[i]
        if c == "*":
            if pat[i:i + 3] == "**/":
                out += "(?:.*/)?"; i += 3; continue
            if pat[i:i + 2] == "**":
                out += ".*"; i += 2; continue
            out += "[^/]*"; i += 1; continue
        out += re.escape(c); i += 1
    return re.compile("^" + out + "$")


def changed_files(wt: Path, base_commit: str) -> dict:
    def git(*a):
        return subprocess.run(["git", *a], cwd=str(wt), capture_output=True, text=True).stdout
    modified = [l for l in git("diff", "--name-only", "HEAD").splitlines() if l.strip()]
    untracked = [l for l in git("ls-files", "-o", "--exclude-standard",
                                 "--exclude=.s4", "--exclude=.venv",
                                 "--exclude=apps/client-web/node_modules",
                                 "--exclude=data/cloud-search", "--exclude=data/registry",
                                 "--exclude=data/benchmark").splitlines() if l.strip()]
    staged = [l for l in git("diff", "--name-only", "--cached").splitlines() if l.strip()]
    commits = git("rev-list", "--count", f"{base_commit}..HEAD").strip()
    return {"modified_vs_head": sorted(set(modified) | set(staged)),
            "untracked": sorted(untracked), "commits_since_base": int(commits or 0)}


def load_materialized_manifest(wt: Path) -> dict[str, str]:
    """Load the immutable baseline hashes for files injected before dispatch."""
    path = wt / ".s4" / "materialized.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"materialized input manifest unavailable: {exc}") from exc
    paths = data.get("paths")
    hashes = data.get("sha256")
    if not isinstance(paths, list) or not isinstance(hashes, dict):
        raise RuntimeError("materialized input manifest has invalid shape")
    if any(not isinstance(p, str) or Path(p).is_absolute() or ".." in Path(p).parts for p in paths):
        raise RuntimeError("materialized input manifest contains an unsafe path")
    if set(paths) != set(hashes) or any(not isinstance(h, str) or not re.fullmatch(r"[0-9a-f]{64}", h)
                                         for h in hashes.values()):
        raise RuntimeError("materialized input manifest hashes do not match paths")
    return dict(hashes)


def _materialized_path_unchanged(wt: Path, relpath: str, materialized_hashes: dict[str, str]) -> bool:
    expected = materialized_hashes.get(relpath)
    if expected is None:
        return False
    path = wt / relpath
    return path.is_file() and not path.is_symlink() and sha256_hex(path.read_bytes()) == expected


def effective_target_changes(task: dict, files: dict, wt: Path,
                             materialized_hashes: dict[str, str]) -> list[str]:
    """Return real, non-empty changes within allowed globs, excluding unchanged injected inputs."""
    regexes = [glob_to_re(g) for g in task["allowed_globs"]]
    modified = set(files["modified_vs_head"])
    untracked = set(files["untracked"])
    changes = []
    for relpath in sorted(modified | untracked):
        if relpath.startswith(".s4/"):
            continue
        is_materialized = relpath in materialized_hashes
        if is_materialized:
            if _materialized_path_unchanged(wt, relpath, materialized_hashes):
                continue
            # A changed injected file is a real diff even if the agent truncates it to zero bytes.
        elif relpath in untracked:
            path = wt / relpath
            if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
                continue
        if any(pattern.match(relpath) for pattern in regexes):
            changes.append(relpath)
    return changes


def check_paths(task: dict, files: dict, wt: Path | None = None,
                materialized_hashes: dict[str, str] | None = None) -> list[str]:
    bad = []
    regexes = [glob_to_re(g) for g in task["allowed_globs"]]
    if materialized_hashes is None and wt is not None:
        materialized_hashes = load_materialized_manifest(wt)
    materialized_hashes = materialized_hashes or {}
    for relpath in files["modified_vs_head"] + files["untracked"]:
        if relpath.startswith(".s4/"):
            continue
        if (wt is not None and relpath in materialized_hashes
                and _materialized_path_unchanged(wt, relpath, materialized_hashes)):
            continue
        if not any(pattern.match(relpath) for pattern in regexes):
            bad.append(relpath)
    return bad


def machine_gate_failures(*, successful_model_requests: int,
                          effective_changes: list[str], path_violations: list[str],
                          acceptance_ok: bool, suites_ok: bool,
                          budget_tripped: bool = False,
                          acceptance_ran: bool = True, suites_ran: bool = True) -> list[str]:
    """Return all reasons a run must not be marked as a machine pass."""
    failures = []
    if successful_model_requests <= 0:
        failures.append("no_successful_model_request")
    if not effective_changes:
        failures.append("no_effective_target_changes")
    if acceptance_ran and not acceptance_ok:
        failures.append("acceptance")
    if suites_ran and not suites_ok:
        failures.append("new_failures")
    if path_violations:
        failures.append("path_violations")
    if budget_tripped:
        failures.append("budget_exceeded")
    return failures


def collect_artifacts(wt: Path, run_dir: Path, files: dict):
    diff = subprocess.run(["git", "diff", "HEAD"], cwd=str(wt), capture_output=True, text=True)
    (run_dir / "artifacts.patch").write_text(diff.stdout, encoding="utf-8")
    extra = [f for f in files["untracked"] if not f.startswith(".s4/")]
    if extra:
        with tarfile.open(run_dir / "untracked_files.tar", "w") as tar:
            for f in extra:
                p = wt / f
                if p.is_file():
                    tar.add(p, arcname=f)
    s4_dir = wt / ".s4"
    if s4_dir.exists():
        subprocess.run(["cp", "-r", str(s4_dir), str(run_dir / "agent_notes")],
                       capture_output=True)


# ── baseline + suites ─────────────────────────────────────────────────────

def parse_unittest_failures(text: str) -> set[str]:
    fails = set()
    for m in re.finditer(r"^(FAIL|ERROR): (.+)$", text, re.M):
        fails.add(m.group(2).strip())
    return fails


def parse_node_failures(text: str) -> set[str]:
    fails = set()
    for m in re.finditer(r"^not ok \d+ (.+)$", text, re.M):
        fails.add(m.group(1).strip())
    return fails


def suite_failed_names(res: dict) -> set[str]:
    if res["exit"] == 0:
        return set()
    text = res["stdout"] + "\n" + res["stderr"]
    return parse_unittest_failures(text) | parse_node_failures(text)


# ── service lifecycle for PT-04 / PT-20 ──────────────────────────────────

def free_port(preferred: int) -> int:
    for p in range(preferred, preferred + 40):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise RuntimeError("no free port")


class QueryService:
    def __init__(self, wt: Path, port: int):
        self.wt = wt
        self.port = port
        self.proc = None

    def __enter__(self):
        chunks = self.wt / "data/cloud-search/combined_chunks.jsonl"
        argv = [".venv/bin/python", "services/api-query/src/api_query/server.py",
                "--chunks", str(chunks), "--host", "127.0.0.1", "--port", str(self.port)]
        self.proc = subprocess.Popen(argv, cwd=str(self.wt), stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        for _ in range(90):
            try:
                with urllib.request.urlopen(
                        f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return self
            except Exception:
                time.sleep(1.0)
        raise RuntimeError(f"query service failed health check on port {self.port}")

    def __exit__(self, *exc):
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


# ── acceptance judge ──────────────────────────────────────────────────────

def judge_acceptance(task: dict, wt: Path, run_dir: Path) -> dict:
    results = []
    all_ok = True
    port = None
    needs_service = any(a.get("kind") in ("web_acceptance", "manual_links")
                        for a in task["acceptance"])
    svc = None
    if needs_service:
        port = free_port(21010)
        svc = QueryService(wt, port)
        try:
            svc.__enter__()
        except RuntimeError as e:
            svc = None
            results.append({"kind": "service", "ok": False, "detail": str(e)})
            all_ok = False
    try:
        for acc in task["acceptance"]:
            kind = acc["kind"]
            if kind == "cmd":
                argv = list(acc["argv"])
                cwd = wt / acc.get("cwd", ".")
                res = run_cmd(argv, cwd, timeout_s=900)
                exp = acc.get("expect_exit", 0)
                ok = (res["exit"] == exp) if isinstance(exp, int) else (
                    res["exit"] != 0 if exp == "nonzero" else False)
                results.append({"kind": kind, "argv": argv, "exit": res["exit"],
                                "expect": exp, "ok": bool(ok),
                                "stdout_tail": res["stdout"][-2500:]})
            elif kind == "tracked_files":
                pats = acc["patterns"]
                out = subprocess.run(["git", "ls-files", "--", *pats], cwd=str(wt),
                                     capture_output=True, text=True).stdout.strip()
                results.append({"kind": kind, "patterns": pats, "found": out.splitlines(),
                                "ok": bool(out.strip())})
            elif kind == "files_exist":
                missing = [p for p in acc["paths"] if not (wt / p).exists()]
                results.append({"kind": kind, "missing": missing,
                                "ok": not missing})
            elif kind == "file_contains":
                p = wt / acc["path"]
                ok = p.exists() and acc["needle"] in p.read_text(encoding="utf-8", errors="replace")
                results.append({"kind": kind, "path": acc["path"], "ok": bool(ok)})
            elif kind == "web_acceptance":
                argv = [".venv/bin/python", "scripts/run_web_acceptance_cases.py",
                        "--api-base", f"http://127.0.0.1:{port}"]
                res = run_cmd(argv, wt, timeout_s=1800)
                ok = res["exit"] == 0 and all(c in res["stdout"] for c in acc["must_contain_cases"])
                results.append({"kind": kind, "argv": argv, "exit": res["exit"], "ok": bool(ok),
                                "stdout_tail": res["stdout"][-2500:]})
            elif kind == "manual_links":
                argv = [".venv/bin/python", "scripts/check_manual_links.py",
                        "--api-base", f"http://127.0.0.1:{port}"]
                res = run_cmd(argv, wt, timeout_s=900)
                results.append({"kind": kind, "argv": argv, "exit": res["exit"],
                                "ok": res["exit"] == acc.get("expect_exit", 0),
                                "stdout_tail": res["stdout"][-1500:]})
            else:
                results.append({"kind": kind, "ok": False, "detail": "unknown kind"})
            all_ok = all_ok and results[-1]["ok"]
    finally:
        if svc:
            svc.__exit__(None, None, None)
    return {"ok": bool(all_ok and results), "results": results}


def judge_suites(task: dict, wt: Path, baseline: dict) -> dict:
    out = {"ok": True, "suites": []}
    for i, suite in enumerate(task["baseline_suites"]):
        res = run_cmd(suite["argv"], wt / suite.get("cwd", "."), timeout_s=2400)
        if res["exit"] == 0:
            entry = {"argv": suite["argv"], "exit": 0, "new_failures": [], "ok": True}
        else:
            before = set((baseline or {}).get("suites", {}).get(str(i), {}).get("failed", []))
            b_cnt = (baseline or {}).get("suites", {}).get(str(i), {}).get("fail_count")
            after = suite_failed_names(res)
            new = sorted(after - before)
            comparable = b_cnt is not None and b_cnt >= 0
            ok = bool(after) and after <= before and comparable
            if not after and comparable:
                ok = len(after) <= b_cnt  # unparseable names, count-based only
            entry = {"argv": suite["argv"], "exit": res["exit"],
                     "baseline_fail_count": b_cnt, "fail_names_now": sorted(after),
                     "new_failures": new, "ok": ok}
        out["suites"].append(entry)
        out["ok"] = out["ok"] and entry["ok"]
    return out


def measure_baselines(spec: dict, task: dict) -> dict:
    token = f"_baseline-{task['id']}-{uuid.uuid4().hex[:6]}"
    wt = make_run_worktree(token, spec, task)
    try:
        res = {"measured_at": utcnow(), "suites": {}}
        for i, suite in enumerate(task["baseline_suites"]):
            r = run_cmd(suite["argv"], wt / suite.get("cwd", "."), timeout_s=2400)
            names = sorted(suite_failed_names(r))
            res["suites"][str(i)] = {"argv": suite["argv"], "exit": r["exit"],
                                     "failed": names, "fail_count": len(names) or
                                     (0 if r["exit"] == 0 else -1)}
        return res
    finally:
        drop_run_worktree(wt)


# ── arms ──────────────────────────────────────────────────────────────────

ARM_STAGE_ORDER = ["plan", "implement", "verify", "fix"]


def dispatch_arm(arm: str, task: dict, wt: Path, budget: BudgetManager,
                 journal: Journal, run_id: str, attempt_no: int,
                 harness_version: dict, global_cap: Decimal | str,
                 state_dir: Path = STATE_DIR) -> dict:
    stages = [None] if arm == "A" else ARM_STAGE_ORDER
    attempt_log = {"stages": [], "arm": arm}
    for stage_index, stage in enumerate(stages):
        if budget.tripped:
            attempt_log["stopped"] = "budget_tripped"
            break
        try:
            current_version = capture_harness_version()
        except RuntimeError as exc:
            attempt_log.update({"stopped": "harness_version_unavailable", "stop_reason": str(exc)})
            break
        if not same_harness_version(harness_version, current_version):
            attempt_log.update({"stopped": "harness_version_changed", "stop_reason": "source identity changed during run"})
            break
        remaining = budget.status()["remaining"]
        if remaining["tokens"] <= 0 or Decimal(str(remaining["cost_amount"])) <= 0 or remaining["wall_ms"] <= 0:
            attempt_log["stopped"] = "task_budget_exhausted"
            break
        reservation_cost = request_reservation_cost(task, remaining)
        request_id = f"{run_id}:attempt-{attempt_no}:stage-{stage_index}"
        try:
            reserve_global_cost(state_dir, global_cap, request_id, run_id,
                                reservation_cost, journal.path)
        except GlobalBudgetError as exc:
            attempt_log.update({"stopped": "global_budget_exhausted",
                                "stop_reason": exc.code, "stop_detail": str(exc)})
            break
        timeout_s = max(60.0, remaining["wall_ms"] / 1000.0 + 30)
        prompt = build_prompt(task, stage)
        try:
            disp = dispatch_zcode(prompt, wt, timeout_s)
        except Exception as exc:  # dispatch never continues when its outcome is unclear
            cancel_global_reservation(state_dir, global_cap, request_id, journal.path)
            attempt_log["stages"].append({"stage": stage or "single", "request_id": request_id,
                                          "dispatch_error": repr(exc), "reserved_cost_yuan": str(reservation_cost)})
            attempt_log.update({"stopped": "dispatch_error", "stop_reason": repr(exc)})
            break
        usage = disp.get("usage") or {}
        usage_known = usage_meter_is_known(disp)
        tokens = billable_tokens(usage) if usage_known else None
        wall = int(disp.get("wall_ms") or 0)
        cost = cost_of(task, tokens) if usage_known else None
        successful_requests = successful_model_request_count(disp)
        stage_rec = {
            "stage": stage or "single", "request_id": request_id,
            "ok": disp.get("ok") is True, "exit_code": disp.get("exit_code"),
            "timeout": bool(disp.get("timeout")), "wall_ms": wall,
            "usage": usage, "usage_meter_known": usage_known,
            "model_requests_successful": successful_requests,
            "billable_tokens": tokens, "cost_yuan_attempted": str(cost) if cost is not None else None,
            "reserved_cost_yuan": str(reservation_cost),
        }
        if disp.get("result"):
            stage_rec["result_head"] = disp["result"][:800]
        request_event = {
            "request_id": request_id, "run_id": run_id, "attempt": attempt_no,
            "stage": stage or "single", "usage_known": usage_known,
            "billable_tokens": tokens, "cost_yuan": str(cost) if cost is not None else None,
            "model_request_count": usage.get("modelRequestCount") if usage_known else None,
            "successful_model_requests": successful_requests,
            "exit_code": disp.get("exit_code"), "timeout": bool(disp.get("timeout")),
            "wall_ms": wall, "reserved_cost_yuan": str(reservation_cost),
        }
        try:
            # Persist incurred usage before local budget charging, which can reject it.
            journal.append("request_usage", request_event)
        except Exception as exc:
            stage_rec["usage_event_error"] = repr(exc)
            attempt_log["stages"].append(stage_rec)
            try:
                trip_global_budget(state_dir, global_cap, "request_usage_event_write_failed")
            except Exception:
                pass
            attempt_log.update({"stopped": "global_cost_accounting_error", "stop_reason": repr(exc)})
            break
        try:
            global_snapshot = global_budget_snapshot(state_dir, global_cap, journal.path)
        except GlobalBudgetError as exc:
            stage_rec["global_accounting_error"] = str(exc)
            attempt_log["stages"].append(stage_rec)
            try:
                trip_global_budget(state_dir, global_cap, "global_cost_accounting_unverifiable")
            except Exception:
                pass
            attempt_log.update({"stopped": "global_cost_accounting_error", "stop_reason": str(exc)})
            break
        stage_rec["global_cost_after_request"] = global_snapshot["spent_cost_yuan"]
        if not usage_known:
            stage_rec["global_breaker"] = global_snapshot
            attempt_log["stages"].append(stage_rec)
            attempt_log.update({"stopped": "global_budget_usage_unknown", "stop_reason": "request usage is not safely meterable"})
            break
        try:
            if tokens or wall:
                budget.charge(tokens=tokens, cost_amount=cost, wall_ms=wall)
            stage_rec["budget_charge_accepted"] = True
            stage_rec["cost_yuan"] = str(cost)
            stage_rec["tripped_after"] = budget.tripped
            attempt_log["stages"].append(stage_rec)
            journal.append("stage", {"run_id": run_id,
                                      **{k: v for k, v in stage_rec.items() if k != "result_head"}})
        except BudgetError as exc:
            stage_rec["budget_charge_accepted"] = False
            stage_rec["budget_error"] = str(exc)
            attempt_log["stages"].append(stage_rec)
            journal.append("budget", {"run_id": run_id, "request_id": request_id,
                                      "error": str(exc), "billable_tokens": tokens,
                                      "cost_yuan_attempted": str(cost), "wall_ms": wall})
            attempt_log.update({"stopped": "global_budget_exhausted" if global_snapshot["tripped"] else "budget_exhausted",
                                "stop_reason": "global_cost_cap_reached" if global_snapshot["tripped"] else str(exc)})
            break
        if global_snapshot["tripped"]:
            attempt_log.update({"stopped": "global_budget_exhausted",
                                "stop_reason": global_snapshot["trip_reason"] or "global_cost_cap_reached"})
            break
        if disp.get("timeout"):
            attempt_log["stopped"] = "stage_timeout"
            break
    attempt_log["successful_model_requests"] = sum(
        int(stage.get("model_requests_successful") or 0) for stage in attempt_log["stages"])
    attempt_log["usage_unknown_stages"] = sum(
        1 for stage in attempt_log["stages"] if stage.get("usage_meter_known") is False)
    return attempt_log


# ── one run ───────────────────────────────────────────────────────────────

def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def execute_run(run: dict, spec: dict, tasks_by_id: dict, state: dict,
                journal: Journal, global_cost: dict, harness_version: dict,
                global_cap: Decimal | str) -> dict:
    task = tasks_by_id[run["task"]]
    run_id = run["run_id"]
    run_dir = STATE_DIR / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    record = {"run_schema_version": 2,
              "run_id": run_id, "task": task["id"], "arm": run["arm"],
              "base_commit": spec["base_commit"], "started_at": utcnow(),
              "harness_version": harness_version,
              "harness_version_captured_at": utcnow(),
              "attempts": [], "status": "running"}

    budget = make_budget(task)
    baseline = state["baselines"].get(task["id"])
    try:
        preflight = global_budget_snapshot(STATE_DIR, global_cap, journal.path)
        full_run_reservation = request_reservation_cost(task, {
            "cost_amount": task["budget"]["max_cost_yuan"],
            "tokens": int(task["budget"]["max_tokens"]),
        })
    except GlobalBudgetError as exc:
        preflight = {"status": "unverifiable", "error": str(exc)}
        blocked_status = "failed_global_breaker"
        blocked_reason = "global_cost_accounting_unverifiable"
        try:
            trip_global_budget(STATE_DIR, global_cap, "global_cost_accounting_unverifiable")
        except Exception:
            pass
    else:
        if preflight["tripped"]:
            blocked_status = "failed_global_breaker"
            blocked_reason = preflight["trip_reason"] or "global_cost_cap_reached"
        elif Decimal(preflight["available_cost_yuan"]) < full_run_reservation:
            blocked_status = "deferred_global_budget"
            blocked_reason = "insufficient_global_headroom"
        else:
            blocked_status = None
            blocked_reason = None
    if blocked_status:
        record["finished_at"] = utcnow()
        record["status"] = blocked_status
        record["fail_reason"] = blocked_reason
        record["harness_version_verification"] = {
            "status": "not_started_before_dispatch", "checked_at": utcnow(),
        }
        record["budget_used"] = budget.status()["used"]
        record["usage_attempted"] = {
            "billable_tokens": 0, "cost_yuan": "0", "wall_ms": 0,
            "successful_model_requests": 0, "usage_unknown_stages": 0,
        }
        record["budget_ledger"] = budget.ledger()[-20:]
        record["global_cost_accounting"] = preflight
        if preflight.get("spent_cost_yuan") is not None:
            global_cost["cost"] = float(Decimal(preflight["spent_cost_yuan"]))
        if preflight.get("reserved_cost_yuan") is not None:
            global_cost["reserved_cost_yuan"] = preflight["reserved_cost_yuan"]
        if preflight.get("tripped") is not None:
            global_cost["breaker_tripped"] = preflight["tripped"]
        if blocked_status == "deferred_global_budget":
            journal.append("run_deferred", {
                "run_id": run_id, "reason": blocked_reason,
                "spent_cost_yuan": preflight["spent_cost_yuan"],
                "reserved_cost_yuan": preflight["reserved_cost_yuan"],
                "required_reservation_yuan": str(full_run_reservation),
                "harness_version": harness_version,
            })
            return record
        atomic_write_json(run_dir / "run.json", record)
        journal.append("run", {"run_id": run_id, "status": blocked_status,
                               "fail_reason": blocked_reason, "cost": "0",
                               "budget_cost_charged": record["budget_used"]["cost_amount"],
                               "tokens": 0, "wall_ms": 0,
                               "harness_version": harness_version})
        return record

    if baseline and task["baseline_suites"]:
        # baselines measured before the stderr-parse fix carry fail_count=-1
        # (unparseable); treat them as absent so they are re-measured.
        broken = any(v.get("fail_count") == -1 for v in baseline.get("suites", {}).values())
        if broken:
            baseline = None
    if baseline is None and task["baseline_suites"]:
        journal.append("baseline_measure", {"task": task["id"]})
        baseline = measure_baselines(spec, task)
        state["baselines"][task["id"]] = baseline
        save_state(state)
    record["baseline"] = baseline

    final_status = "failed"
    fail_reason = None
    human_pending = task.get("human", False)
    terminal_dispatch_stops = {
        "global_budget_exhausted", "global_budget_usage_unknown", "global_cost_accounting_error",
        "harness_version_unavailable", "harness_version_changed", "dispatch_error",
        "task_budget_exhausted", "stage_timeout",
    }
    for attempt_no in range(1, task["budget"]["max_attempts"] + 1):
        if budget.tripped:
            fail_reason = fail_reason or "budget_tripped_before_attempt"
            break
        try:
            budget.begin_attempt()
        except BudgetError as exc:
            fail_reason = f"budget:{exc}"
            break
        wt = make_run_worktree(run_id, spec, task)
        att_dir = run_dir / f"attempt-{attempt_no}"
        att_dir.mkdir(exist_ok=True)
        att = {"attempt": attempt_no, "started_at": utcnow()}
        try:
            # Freeze the input hashes before the agent can modify the worktree.
            materialized_hashes = load_materialized_manifest(wt)
            att["materialized_input_manifest_sha256"] = sha256_hex(canonical(materialized_hashes))
            att["dispatch"] = dispatch_arm(
                run["arm"], task, wt, budget, journal, run_id, attempt_no,
                harness_version, global_cap, STATE_DIR)
            files = changed_files(wt, spec["base_commit"])
            att["changed_files"] = files
            att["effective_target_changes"] = effective_target_changes(
                task, files, wt, materialized_hashes)
            att["path_violations"] = check_paths(task, files, wt, materialized_hashes)
            if files["commits_since_base"] > 0:
                att["path_violations"] = att["path_violations"] + [
                    f"VIOLATION: {files['commits_since_base']} commit(s) made since base"]
            collect_artifacts(wt, att_dir, files)
            att["successful_model_requests"] = int(
                att["dispatch"].get("successful_model_requests") or 0)
            stop = att["dispatch"].get("stopped")
            prerequisites = []
            if att["successful_model_requests"] <= 0:
                prerequisites.append("no_successful_model_request")
            if not att["effective_target_changes"]:
                prerequisites.append("no_effective_target_changes")
            if att["path_violations"]:
                prerequisites.append("path_violations")
            if budget.tripped:
                prerequisites.append("budget_exceeded")
            if stop in terminal_dispatch_stops or stop in ("budget_exhausted", "budget_tripped"):
                prerequisites.append(str(stop))
            prerequisites = list(dict.fromkeys(prerequisites))
            if prerequisites:
                acc = {"ok": False, "results": [], "skipped": "machine_prerequisites_not_met",
                       "skip_reasons": prerequisites}
                suites = {"ok": False, "suites": [], "skipped": "machine_prerequisites_not_met"}
                att["acceptance_skipped"] = True
                att["suites_skipped"] = True
            else:
                acc = judge_acceptance(task, wt, att_dir)
                suites = judge_suites(task, wt, state["baselines"].get(task["id"], {}))
            att["acceptance"] = acc
            att["suites"] = suites
            if (stop == "global_budget_exhausted"
                    and att["dispatch"].get("stop_reason") == "insufficient_global_headroom"):
                prior_stages = [stage for previous in record["attempts"]
                                for stage in previous.get("dispatch", {}).get("stages", [])]
                current_stages = att["dispatch"].get("stages", [])
                any_request_outcome = any("usage_meter_known" in stage
                                          for stage in prior_stages + current_stages)
                if not any_request_outcome and not (run_dir / "run.json").exists():
                    final_status = "deferred_global_budget"
                    fail_reason = "insufficient_global_headroom"
                else:
                    final_status = "failed_global_breaker"
                    fail_reason = "global_budget_exhausted:insufficient_global_headroom"
            elif stop in ("global_budget_exhausted", "global_budget_usage_unknown", "global_cost_accounting_error"):
                final_status = "failed_global_breaker"
                fail_reason = stop + (":" + str(att["dispatch"].get("stop_reason"))
                                      if att["dispatch"].get("stop_reason") else "")
            elif stop in ("harness_version_unavailable", "harness_version_changed"):
                final_status = "failed_harness_version"
                fail_reason = stop + (":" + str(att["dispatch"].get("stop_reason"))
                                      if att["dispatch"].get("stop_reason") else "")
            else:
                failures = machine_gate_failures(
                    successful_model_requests=att["successful_model_requests"],
                    effective_changes=att["effective_target_changes"],
                    path_violations=att["path_violations"],
                    acceptance_ok=bool(acc.get("ok")),
                    suites_ok=bool(suites.get("ok")),
                    budget_tripped=budget.tripped,
                    acceptance_ran=not bool(acc.get("skipped")),
                    suites_ran=not bool(suites.get("skipped")))
                if stop == "task_budget_exhausted":
                    failures.append("task_budget_exhausted")
                elif stop == "stage_timeout":
                    failures.append("stage_timeout")
                elif stop == "dispatch_error":
                    failures.append("dispatch_error")
                failures = list(dict.fromkeys(failures))
                if not failures:
                    final_status = "human_pending" if human_pending else "passed"
                    fail_reason = None
                else:
                    final_status = "failed"
                    fail_reason = ",".join(failures)
        finally:
            record["attempts"].append(att)
            atomic_write_json(att_dir / "attempt.json", att)
            drop_run_worktree(wt)
        journal.append("attempt", {"run_id": run_id, "attempt": attempt_no,
                                   "status": final_status, "fail_reason": fail_reason,
                                   "budget": budget.status()["used"],
                                   "successful_model_requests": att.get("successful_model_requests", 0),
                                   "effective_target_changes": att.get("effective_target_changes", [])})
        if final_status in ("passed", "human_pending") or stop in terminal_dispatch_stops:
            break
    if final_status == "failed" and not fail_reason:
        fail_reason = "attempts_exhausted"

    try:
        end_version = capture_harness_version()
        version_unchanged = same_harness_version(harness_version, end_version)
        record["harness_version_verification"] = {
            "status": "verified" if version_unchanged else "changed_during_run",
            "checked_at": utcnow(), "end_identity": end_version,
        }
        if not version_unchanged:
            final_status = "failed_harness_version"
            fail_reason = "harness_version_changed_during_run"
    except RuntimeError as exc:
        record["harness_version_verification"] = {
            "status": "unverifiable", "checked_at": utcnow(), "error": str(exc),
        }
        final_status = "failed_harness_version"
        fail_reason = "harness_version_verification_failed"

    record["finished_at"] = utcnow()
    record["status"] = final_status
    record["fail_reason"] = fail_reason
    record["budget_used"] = budget.status()["used"]
    stage_records = [stage for attempt in record["attempts"]
                     for stage in attempt.get("dispatch", {}).get("stages", [])]
    known_stages = [stage for stage in stage_records if stage.get("usage_meter_known") is True]
    attempted_cost = sum((_cost_decimal(stage.get("cost_yuan_attempted"), field="stage attempted cost")
                          for stage in known_stages), Decimal("0"))
    record["usage_attempted"] = {
        "billable_tokens": sum(int(stage.get("billable_tokens") or 0) for stage in known_stages),
        "cost_yuan": str(attempted_cost),
        "wall_ms": sum(int(stage.get("wall_ms") or 0) for stage in stage_records),
        "successful_model_requests": sum(int(stage.get("model_requests_successful") or 0)
                                          for stage in stage_records),
        "usage_unknown_stages": sum(1 for stage in stage_records
                                     if stage.get("usage_meter_known") is False),
    }
    record["budget_ledger"] = budget.ledger()[-20:]
    try:
        global_snapshot = global_budget_snapshot(STATE_DIR, global_cap, journal.path)
        record["global_cost_accounting"] = global_snapshot
        global_cost["cost"] = float(Decimal(global_snapshot["spent_cost_yuan"]))
        global_cost["reserved_cost_yuan"] = global_snapshot["reserved_cost_yuan"]
        global_cost["breaker_tripped"] = global_snapshot["tripped"]
        if global_snapshot["tripped"] and final_status not in ("failed_harness_version",):
            if final_status in ("passed", "human_pending", "deferred_global_budget"):
                final_status = "failed_global_breaker"
                fail_reason = global_snapshot["trip_reason"] or "global_cost_cap_reached"
                record["status"] = final_status
                record["fail_reason"] = fail_reason
    except GlobalBudgetError as exc:
        record["global_cost_accounting"] = {"status": "unverifiable", "error": str(exc)}
        final_status = "failed_global_breaker"
        fail_reason = "global_cost_accounting_unverifiable"
        record["status"] = final_status
        record["fail_reason"] = fail_reason
        try:
            trip_global_budget(STATE_DIR, global_cap, "global_cost_accounting_unverifiable")
        except Exception:
            pass
    if final_status == "deferred_global_budget":
        journal.append("run_deferred", {
            "run_id": run_id, "reason": fail_reason,
            "spent_cost_yuan": record.get("global_cost_accounting", {}).get("spent_cost_yuan"),
            "reserved_cost_yuan": record.get("global_cost_accounting", {}).get("reserved_cost_yuan"),
            "harness_version": record["harness_version"],
        })
        return record
    atomic_write_json(run_dir / "run.json", record)
    journal.append("run", {"run_id": run_id, "status": final_status,
                           "fail_reason": fail_reason,
                           "cost": record["usage_attempted"]["cost_yuan"],
                           "cost_yuan_attempted": record["usage_attempted"]["cost_yuan"],
                           "budget_cost_charged": record["budget_used"]["cost_amount"],
                           "tokens": record["usage_attempted"]["billable_tokens"],
                           "wall_ms": record["usage_attempted"]["wall_ms"],
                           "harness_version": record["harness_version"]})
    return record


# ── queue + state ─────────────────────────────────────────────────────────

def build_queue(spec: dict) -> list[dict]:
    runs = []
    for arm in ("A", "B", "C"):
        for t in spec["tasks"]:
            runs.append({"run_id": f"s4-{arm}-{t['id']}", "task": t["id"], "arm": arm,
                         "status": "queued"})
    rng = random.Random(spec["random_seed"])
    rng.shuffle(runs)
    return runs


def _locked_queue_write(mutate):
    qpath = STATE_DIR / "queue.json"
    qpath.parent.mkdir(parents=True, exist_ok=True)
    with qpath.open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        data = json.loads(fh.read() or "{\"runs\": []}")
        mutate(data)
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps(data, ensure_ascii=False, indent=2))
        fh.flush()
        fcntl.flock(fh, fcntl.LOCK_UN)


def save_state(state: dict):
    tmp = STATE_DIR / ("state.json.tmp-" + str(os.getpid()))
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE_DIR / "state.json")


def load_or_init(spec: dict) -> dict:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    qpath = STATE_DIR / "queue.json"
    if not qpath.exists():
        queue = build_queue(spec)
        qpath.write_text(json.dumps(
            {"ordered_by": f"random.Random({spec['random_seed']}).shuffle",
             "runs": queue}, ensure_ascii=False, indent=2), encoding="utf-8")
    state_path = STATE_DIR / "state.json"
    if state_path.exists():
        return json.loads(state_path.read_text(encoding="utf-8"))
    state = {"baselines": {}, "global_cost": {"cost": 0.0},
             "experiment_started_at": utcnow()}
    save_state(state)
    return state


def claim_next_run(spec: dict, only: str | None) -> dict | None:
    qpath = STATE_DIR / "queue.json"
    data = json.loads(qpath.read_text(encoding="utf-8"))
    for run in data["runs"]:
        if run["status"] != "queued":
            continue
        if only and run["run_id"] != only:
            continue
        lock = STATE_DIR / "locks" / (run["run_id"] + ".lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        if lock.exists():
            age_h = (time.time() - lock.stat().st_mtime) / 3600
            if age_h > 6:
                lock.unlink()  # stale claim from a dead harness process
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
        except FileExistsError:
            if only:
                raise SystemExit(f"run {only} is locked by another process")
            continue
        run["status"] = "running"

        def _mark(data):
            for r in data["runs"]:
                if r["run_id"] == run["run_id"]:
                    r["status"] = "running"
        _locked_queue_write(_mark)
        return run
    return None


def complete_run(run_id: str, status: str):
    def _mark(data):
        for run in data["runs"]:
            if run["run_id"] == run_id:
                run["status"] = status
    _locked_queue_write(_mark)
    (STATE_DIR / "locks" / (run_id + ".lock")).unlink(missing_ok=True)


# ── commands ──────────────────────────────────────────────────────────────

def cmd_run(args):
    # Version acquisition is a precondition: do this before queue/state writes or model dispatch.
    try:
        spec_bytes = SPEC_PATH.read_bytes()
        spec = json.loads(spec_bytes)
        harness_version = capture_harness_version(spec_bytes)
    except (OSError, json.JSONDecodeError, RuntimeError) as exc:
        raise SystemExit(f"harness version unavailable; refusing model dispatch: {exc}") from exc
    tasks_by_id = {t["id"]: t for t in spec["tasks"]}
    cap = Decimal(spec["budget_global"]["max_cost_yuan_total"])
    state = load_or_init(spec)
    journal = Journal(STATE_DIR / "journal.jsonl")
    try:
        global_snapshot = global_budget_snapshot(STATE_DIR, cap, journal.path)
    except GlobalBudgetError as exc:
        print(f"global breaker unavailable; refusing model dispatch: {exc}", file=sys.stderr)
        return
    state.setdefault("global_cost", {})
    state["global_cost"]["cost"] = float(Decimal(global_snapshot["spent_cost_yuan"]))
    state["global_cost"]["reserved_cost_yuan"] = global_snapshot["reserved_cost_yuan"]
    state["global_cost"]["breaker_tripped"] = global_snapshot["tripped"]
    started = datetime.fromisoformat(state["experiment_started_at"].replace("Z", "+00:00"))
    hours = (datetime.now(timezone.utc) - started).total_seconds() / 3600
    wall_limit = Decimal(str(spec["budget_global"]["max_wall_days"])) * Decimal("24")
    if hours > wall_limit and not global_snapshot["tripped"]:
        trip_global_budget(STATE_DIR, cap, "global_wall_time_cap_reached")
        global_snapshot["tripped"] = True
        global_snapshot["trip_reason"] = "global_wall_time_cap_reached"
    save_state(state)
    if (global_snapshot["tripped"]
            or Decimal(global_snapshot["available_cost_yuan"]) <= 0
            or hours > wall_limit):
        journal.append("global_breaker", {
            "spent_cost_yuan": global_snapshot["spent_cost_yuan"],
            "reserved_cost_yuan": global_snapshot["reserved_cost_yuan"],
            "cap_yuan": str(cap), "hours": round(hours, 2),
            "reason": global_snapshot["trip_reason"] or "no_global_cost_headroom",
        })
        label = "global breaker tripped" if global_snapshot["tripped"] or hours > wall_limit else "global breaker waiting"
        print(f"{label}: spent={global_snapshot['spent_cost_yuan']} "
              f"reserved={global_snapshot['reserved_cost_yuan']} cap={cap} hours={hours:.1f}")
        return
    run = claim_next_run(spec, args.run_id)
    if not run:
        print("no runnable runs")
        return
    journal.append("run_start", {"run_id": run["run_id"], "arm": run["arm"],
                                 "task": run["task"], "harness_version": harness_version})
    try:
        rec = execute_run(run, spec, tasks_by_id, state, journal,
                          state["global_cost"], harness_version, cap)
        save_state(state)
        if rec["status"] == "deferred_global_budget":
            complete_run(run["run_id"], "queued")
            print(f"global breaker waiting: run_id={run['run_id']} reason={rec['fail_reason']}")
            return
        complete_run(run["run_id"], rec["status"])
        if rec["status"] == "failed_global_breaker":
            label = "global breaker blocked" if "insufficient_global_headroom" in str(rec["fail_reason"]) else "global breaker tripped"
            print(f"{label}: run_id={run['run_id']} reason={rec['fail_reason']}")
        else:
            print(json.dumps({"run_id": run["run_id"], "status": rec["status"],
                              "fail_reason": rec["fail_reason"],
                              "cost_yuan_attempted": rec["usage_attempted"]["cost_yuan"],
                              "budget_cost_charged": rec["budget_used"]["cost_amount"],
                              "billable_tokens_attempted": rec["usage_attempted"]["billable_tokens"],
                              "billable_tokens_charged": rec["budget_used"]["tokens"],
                              "harness_version": rec["harness_version"]}, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001 - harness must record, never silently die
        complete_run(run["run_id"], "failed_harness_error")
        journal.append("harness_error", {"run_id": run["run_id"], "error": repr(exc),
                                          "harness_version": harness_version})
        raise


def cmd_init(args):
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    state = load_or_init(spec)
    queue = json.loads((STATE_DIR / "queue.json").read_text(encoding="utf-8"))
    counts = {}
    for r in queue["runs"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps({"queue": counts, "journal": Journal(
        STATE_DIR / "journal.jsonl").verify()}, ensure_ascii=False))


def cmd_next(args):
    """Print the next N queued run ids (ordered) without claiming."""
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    load_or_init(spec)
    data = json.loads((STATE_DIR / "queue.json").read_text(encoding="utf-8"))
    n = [r["run_id"] for r in data["runs"] if r["status"] == "queued"][:args.n]
    print("\n".join(n))


def cmd_repair_journal(args):
    """Re-chain the journal after the pre-flock concurrent-write corruption.

    Backs up the raw file first; record seq/ts/kind/data are preserved
    byte-for-byte; only prev/hash are recomputed."""
    jpath = STATE_DIR / "journal.jsonl"
    if not jpath.exists():
        print("no journal")
        return
    raw = jpath.read_bytes()
    backup = STATE_DIR / f"journal.jsonl.bak-{int(time.time())}"
    backup.write_bytes(raw)
    records = []
    for line in raw.decode("utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            records.append({"seq": rec["seq"], "ts": rec["ts"], "kind": rec["kind"],
                            "data": rec["data"]})
    records.sort(key=lambda r: r["seq"])
    prev = "0" * 64
    out = []
    for rec in records:
        rec["prev"] = prev
        rec["hash"] = sha256_hex(canonical(rec))
        prev = rec["hash"]
        out.append(json.dumps(rec, ensure_ascii=False))
    jpath.write_text("\n".join(out) + "\n", encoding="utf-8")
    ok, n = Journal(jpath).verify()
    Journal(jpath).append("journal_repaired", {
        "backup": backup.name, "records": n, "verify_ok": ok,
        "note": "prev/hash recomputed only; seq/ts/kind/data untouched"})
    print(json.dumps({"backup": backup.name, "records": n, "verify_after_repair": [ok, n + 1]},
                     ensure_ascii=False))


def cmd_audit_baselines(args):
    """Re-judge suite outcomes for runs judged against unparseable baselines.

    Only attempts with stored fail_names_now can be re-judged post-hoc;
    others are marked unjudgeable_posthoc and reported as such."""
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    tasks_by_id = {t["id"]: t for t in spec["tasks"]}
    state = json.loads((STATE_DIR / "state.json").read_text(encoding="utf-8"))
    audit = []
    for rec_path in sorted((STATE_DIR / "runs").glob("*/run.json")):
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        task = tasks_by_id[rec["task"]]
        if not task["baseline_suites"]:
            continue
        baseline = state["baselines"].get(rec["task"], {})
        changed = False
        for a in rec.get("attempts", []):
            for i, suite in enumerate(a.get("suites", {}).get("suites", [])):
                if suite.get("exit") in (0, "0") or suite.get("exit") == 0:
                    continue
                b_cnt = suite.get("baseline_fail_count")
                if b_cnt not in (-1, None):
                    continue
                names = suite.get("fail_names_now")
                verdict = "unjudgeable_posthoc"
                if names:
                    before = set((baseline.get("suites", {}).get(str(i), {})
                                  .get("failed", [])))
                    if not before:
                        verdict = "baseline_green_now_new_failures"
                    else:
                        after = set(names)
                        verdict = "no_new_failures" if after <= before else "new_failures_confirmed"
                    if (verdict == "no_new_failures") != bool(suite.get("ok")):
                        changed = True
                        suite["rejudged_ok"] = verdict == "no_new_failures"
                        suite["rejudged_verdict"] = verdict
                else:
                    suite["rejudged_verdict"] = verdict
                    changed = True
        if changed:
            out = rec_path.parent / "rejudged.json"
            out.write_text(json.dumps(rec, ensure_ascii=False, indent=2),
                           encoding="utf-8")
            audit.append({"run_id": rec["run_id"], "rejudged": str(out)})
    Journal(STATE_DIR / "journal.jsonl").append(
        "baseline_audit", {"runs": len(audit), "detail": audit})
    print(json.dumps(audit, ensure_ascii=False, indent=2))


def cmd_status(args):
    data = json.loads((STATE_DIR / "queue.json").read_text(encoding="utf-8"))
    counts = {}
    for r in data["runs"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    ok, n = Journal(STATE_DIR / "journal.jsonl").verify()
    try:
        global_cost = global_budget_snapshot(
            STATE_DIR, Decimal(spec["budget_global"]["max_cost_yuan_total"]),
            STATE_DIR / "journal.jsonl", persist=False)
    except GlobalBudgetError as exc:
        global_cost = {"status": "unverifiable", "error": str(exc)}
    print(json.dumps({"queue": counts, "journal": [ok, n],
                      "global_budget": global_cost}, ensure_ascii=False))


# ── blind packaging + metrics ─────────────────────────────────────────────

def cmd_blind(args):
    """Build arm-anonymized review bundles; seal the run-id→arm mapping."""
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    tasks_by_id = {t["id"]: t for t in spec["tasks"]}
    data = json.loads((STATE_DIR / "queue.json").read_text(encoding="utf-8"))
    blind_dir = STATE_DIR / "blind"
    blind_dir.mkdir(exist_ok=True)
    mapping = {}
    idx = 0
    for run in data["runs"]:
        run_dir = STATE_DIR / "runs" / run["run_id"]
        rec_path = run_dir / "run.json"
        if not rec_path.exists():
            continue
        idx += 1
        anon = f"R{idx:03d}"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        bundle = blind_dir / anon
        bundle.mkdir(exist_ok=True)
        bundle_meta = {"anon_id": anon, "task": rec["task"],
                       "status": rec["status"], "fail_reason": rec.get("fail_reason"),
                       "attempts": [{k: a.get(k) for k in
                                     ("attempt", "acceptance", "suites", "path_violations",
                                      "changed_files")}
                                    for a in rec.get("attempts", [])]}
        (bundle / "review.json").write_text(
            json.dumps(bundle_meta, ensure_ascii=False, indent=2), encoding="utf-8")
        for att_dir in sorted(run_dir.glob("attempt-*")):
            patch = att_dir / "artifacts.patch"
            if patch.exists():
                shutil.copy(patch, bundle / f"{att_dir.name}.patch")
        task = tasks_by_id[rec["task"]]
        for acc in task["acceptance"]:
            if acc.get("kind") == "files_exist":
                for p in acc["paths"]:
                    src = run_dir / "attempt-1"
                    break
        mapping[anon] = {"run_id": run["run_id"], "arm": run["arm"]}
    map_path = STATE_DIR / "blind" / "sealed-mapping.json"
    map_hash = sha256_hex(canonical(mapping))
    map_path.write_text(json.dumps({"mapping": mapping, "sha256": map_hash},
                                   ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(map_path, 0o600)
    Journal(STATE_DIR / "journal.jsonl").append(
        "blind_sealed", {"bundles": idx, "mapping_sha256": map_hash})
    print(json.dumps({"bundles": idx, "mapping_sha256": map_hash}, ensure_ascii=False))


def _bootstrap_ci(values, stat, n_boot: int = 10000, seed: int = 41):
    import random as _r
    rng = _r.Random(seed)
    vals = list(values)
    if not vals:
        return None
    stats = []
    for _ in range(n_boot):
        sample = [vals[rng.randrange(len(vals))] for _ in vals]
        stats.append(stat(sample))
    stats.sort()
    lo = stats[int(0.025 * len(stats))]
    hi = stats[min(len(stats) - 1, int(0.975 * len(stats)))]
    return [lo, hi]


def _proportion_ci(successes: int, total: int, n_boot: int = 10000, seed: int = 41):
    if total == 0:
        return None
    vals = [1] * successes + [0] * (total - successes)
    return _bootstrap_ci(vals, lambda s: sum(s) / len(s), n_boot, seed)


def _task_spec(spec, task_id):
    return next(t for t in spec["tasks"] if t["id"] == task_id)


def rec_tier_cost(spec, task_id):
    return _task_spec(spec, task_id)["budget"]["max_cost_yuan"]


def rec_tier_tokens(spec, task_id):
    return _task_spec(spec, task_id)["budget"]["max_tokens"]


def cmd_report(args):
    data = json.loads((STATE_DIR / "queue.json").read_text(encoding="utf-8"))
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    machine_ids = {t["id"] for t in spec["tasks"] if not t["human"]}
    rows = []
    for run in data["runs"]:
        rec_path = STATE_DIR / "runs" / run["run_id"] / "run.json"
        if not rec_path.exists():
            continue
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        n_att = len(rec.get("attempts", []))
        first_pass = bool(rec.get("attempts") and rec["attempts"][0].get("acceptance", {}).get("ok")
                          and rec["status"] in ("passed", "human_pending"))
        att_u = rec.get("usage_attempted") or {}
        recovered = {}
        rec_path = STATE_DIR / "runs" / run["run_id"] / "usage-recovered.json"
        if rec_path.exists():
            recovered = json.loads(rec_path.read_text(encoding="utf-8"))
        tier_unit = (Decimal(str(rec_tier_cost(spec, rec["task"])))
                     / Decimal(str(rec_tier_tokens(spec, rec["task"]))))
        att_tokens = recovered.get("billable_tokens", att_u.get("billable_tokens", 0) or 0)
        if recovered.get("cost_yuan_attempted") is not None:
            att_cost = Decimal(str(recovered["cost_yuan_attempted"]))
        elif att_u.get("cost_yuan") is not None:
            att_cost = Decimal(str(att_u["cost_yuan"]))
        else:
            att_cost = tier_unit * Decimal(att_tokens)
        rows.append({"arm": run["arm"], "task": rec["task"], "status": rec["status"],
                     "attempts": n_att, "first_pass": first_pass,
                     "tokens": att_tokens,
                     "tokens_charged": rec["budget_used"]["tokens"],
                     "cost": float(att_cost),
                     "cost_charged": float(Decimal(rec["budget_used"]["cost_amount"])),
                     "usage_unknown_stages": int(att_u.get("usage_unknown_stages") or 0),
                     "wall_ms": recovered.get("duration_ms") or att_u.get("wall_ms")
                     or rec["budget_used"]["wall_ms"],
                     "execution_class": recovered.get("execution_class", "unrecovered"),
                     "fail_reason": rec.get("fail_reason")})
    classes = {}
    for r in rows:
        classes[r["execution_class"]] = classes.get(r["execution_class"], 0) + 1
    cap = Decimal(str(spec["budget_global"]["max_cost_yuan_total"]))
    try:
        gate_snapshot = global_budget_snapshot(
            STATE_DIR, cap, STATE_DIR / "journal.jsonl", persist=False)
    except GlobalBudgetError as exc:
        gate_snapshot = {"status": "unverifiable", "error": str(exc)}
    run_row_cost_total = sum((Decimal(str(r["cost"])) for r in rows), Decimal("0"))
    unknown_usage_stages = sum(r["usage_unknown_stages"] for r in rows)
    if gate_snapshot.get("spent_cost_yuan") is not None:
        attempted_cost_total = Decimal(str(gate_snapshot["spent_cost_yuan"]))
    else:
        attempted_cost_total = run_row_cost_total
    report = {"generated_at": utcnow(), "note": "95% bootstrap CI; no point estimates",
              "usage_basis": "recovered (zcode CLI db) preferred; attempted R-3/R-4 basis",
              "execution_classes": classes,
              "global_gate": {"cap_yuan": str(cap),
                              "attempted_cost_total": round(float(attempted_cost_total), 4),
                              "run_row_cost_total": round(float(run_row_cost_total), 4),
                              "budget_cost_charged_total": round(sum(r["cost_charged"] for r in rows), 4),
                              "unknown_usage_stages": unknown_usage_stages,
                              "breaker_tripped": bool(gate_snapshot.get("tripped", False)),
                              "accounting": gate_snapshot,
                              "breached": (attempted_cost_total > cap or unknown_usage_stages > 0
                                           or bool(gate_snapshot.get("tripped", False))
                                           or gate_snapshot.get("status") == "unverifiable")},
              "per_arm": {}}
    for arm in ("A", "B", "C"):
        arm_rows = [r for r in rows if r["arm"] == arm]
        m_rows = [r for r in arm_rows if r["task"] in machine_ids]
        passed = sum(1 for r in m_rows if r["status"] == "passed")
        failed = sum(1 for r in m_rows if r["status"] == "failed")
        first = sum(1 for r in m_rows if r["first_pass"])
        walls = [r["wall_ms"] / 1000 for r in arm_rows if r["status"] in ("passed", "failed")]
        costs = [r["cost"] for r in arm_rows]
        tokens = [r["tokens"] for r in arm_rows]
        rework = [r["attempts"] - 1 for r in arm_rows]
        report["per_arm"][arm] = {
            "machine_final_acceptance": {
                "passed_of": [passed, len(m_rows)],
                "ci95": _proportion_ci(passed, len(m_rows))},
            "machine_first_pass": {
                "first_of": [first, len(m_rows)],
                "ci95": _proportion_ci(first, len(m_rows))},
            "attempts_hist": {str(a): sum(1 for r in arm_rows if r["attempts"] == a)
                              for a in sorted({r["attempts"] for r in arm_rows})},
            "rework_ci95": _bootstrap_ci(rework, lambda s: sum(s) / len(s)),
            "wall_seconds_ci95": _bootstrap_ci(walls, lambda s: sorted(s)[len(s) // 2]),
            "cost_yuan_total": round(sum(costs), 4),
            "cost_yuan_total_charged": round(sum(r["cost_charged"] for r in arm_rows), 4),
            "tokens_total_charged": sum(r["tokens_charged"] for r in arm_rows),
            "cost_yuan_ci95_per_task": _bootstrap_ci(costs, lambda s: sorted(s)[len(s) // 2]),
            "tokens_total": sum(tokens),
            "tokens_ci95_per_task": _bootstrap_ci(tokens, lambda s: sorted(s)[len(s) // 2]),
            "human_pending": sum(1 for r in arm_rows if r["status"] == "human_pending"),
            "fail_reasons": dict((fr, sum(1 for r in arm_rows if r["fail_reason"] == fr))
                                 for fr in {r["fail_reason"] for r in arm_rows if r["fail_reason"]}),
        }
    # merge-conflict proxy: does the final patch apply cleanly on base?
    conflict = {}
    base_wt = RUNS_ROOT / "_applycheck"
    if not base_wt.exists():
        subprocess.run(["git", "worktree", "add", "--detach", str(base_wt),
                        spec["base_commit"]], cwd=str(MAIN_REPO), capture_output=True)
    try:
        for run in data["runs"]:
            patches = sorted((STATE_DIR / "runs" / run["run_id"]).glob("attempt-*/artifacts.patch"))
            if not patches:
                continue
            res = subprocess.run(["git", "apply", "--check", str(patches[-1].resolve())],
                                 cwd=str(base_wt), capture_output=True, text=True)
            conflict[run["run_id"]] = res.returncode == 0
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(base_wt)],
                       cwd=str(MAIN_REPO), capture_output=True)
    for arm in report["per_arm"]:
        ids = [r["run_id"] for r in data["runs"] if r["arm"] == arm]
        vals = [1 if conflict.get(i) else 0 for i in ids if i in conflict]
        report["per_arm"][arm]["patch_applies_clean"] = {
            "clean_of": [sum(vals), len(vals)],
            "ci95": _proportion_ci(sum(vals), len(vals))}
    (STATE_DIR / "metrics.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="S4 shadow-pilot harness")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.set_defaults(fn=cmd_init)
    p = sub.add_parser("next")
    p.add_argument("--n", type=int, default=10)
    p.set_defaults(fn=cmd_next)
    p = sub.add_parser("run")
    p.add_argument("--run-id", default=None, help="claim a specific run (else next queued)")
    p.set_defaults(fn=cmd_run)
    p = sub.add_parser("status")
    p.set_defaults(fn=cmd_status)
    p = sub.add_parser("blind")
    p.set_defaults(fn=cmd_blind)
    p = sub.add_parser("report")
    p.set_defaults(fn=cmd_report)
    p = sub.add_parser("repair-journal")
    p.set_defaults(fn=cmd_repair_journal)
    p = sub.add_parser("audit-baselines")
    p.set_defaults(fn=cmd_audit_baselines)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
