"""Shared fixtures for the S2-P6 reconciler tests (F-TARGET and friends).

All data is synthetic. The target logs every contact to a JSONL file with
fsync so a SIGKILLed child process never loses the call record — the target
side count is the core N13/N14/N23 assertion and must survive the crash.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_control.effect_reconciler import TargetAdapter  # noqa: E402

WORKSPACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c30"
LEASE_GENERATION = 1
EFFECT_KEY = "EK1"
EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

QUERY_STATUSES = ("found_success", "not_found", "unknown")
EXECUTE_STATUSES = ("success", "definite_failure", "unknown")


class FileTarget(TargetAdapter):
    """F-TARGET: file-backed synthetic target with call-sequence logging.

    Parameters
    ----------
    log_path:
        JSONL call log, shared between crash-child and parent processes.
    force_query / force_execute:
        Pin the next domain outcome regardless of history (fixture switch).
    lost_response:
        execute() records the business call, then raises — the caller is
        left with an unknown outcome (the W3 shape).
    dedupe:
        When True (idempotent semantics), repeated execute() with the same
        key executes the business side effect once and echoes the first
        response; when False every call is a fresh business execution.
    """

    def __init__(
        self,
        log_path: str | Path,
        *,
        system: str = "svc_ledger",
        op: str = "post_entry",
        force_query: str | None = None,
        force_execute: str | None = None,
        lost_response: bool = False,
        dedupe: bool = False,
    ) -> None:
        self.log_path = Path(log_path)
        self.system = system
        self.op = op
        self.force_query = force_query
        self.force_execute = force_execute
        self.lost_response = lost_response
        self.dedupe = dedupe

    # ── adapter contract ────────────────────────────────────────────────

    def query(self, idempotency_key: str, request_digest: str) -> dict:
        self._log({"kind": "query", "key": idempotency_key, "digest": request_digest})
        if self.force_query is not None:
            return self._outcome(self.force_query)
        for entry in self._entries("execute"):
            if entry["key"] == idempotency_key and entry["outcome"] == "success":
                return {"status": "found_success", "target_ref": entry["target_ref"],
                        "detail": "success entry found under the idempotency key"}
        return {"status": "not_found", "target_ref": None, "detail": "no success entry under the key"}

    def execute(self, payload_json: str) -> dict:
        payload = json.loads(payload_json)
        key = payload["idempotency_key"]
        if self.dedupe:
            previous = [e for e in self._entries("execute")
                        if e["key"] == key and e["outcome"] == "success"]
            if previous:
                # Idempotent echo: no new business execution, same response.
                self._log({"kind": "execute", "key": key, "outcome": "echo",
                           "target_ref": previous[-1]["target_ref"], "business": False})
                return {"status": "success", "target_ref": previous[-1]["target_ref"],
                        "detail": "deduplicated echo of the first execution"}
        target_ref = f"txn-{len(self._entries('execute')) + 1:04d}"
        self._log({"kind": "execute", "key": key, "outcome": "success",
                   "target_ref": target_ref, "business": True})
        if self.lost_response:
            raise RuntimeError("simulated lost response: the call landed but the answer did not return")
        if self.force_execute is not None and self.force_execute != "success":
            return self._outcome(self.force_execute)
        return {"status": "success", "target_ref": target_ref,
                "detail": "entry posted"}

    # ── observation helpers (test assertions read these) ────────────────

    def business_executions(self, key: str | None = None) -> int:
        return sum(
            1 for entry in self._entries("execute")
            if entry.get("business") and (key is None or entry["key"] == key)
        )

    def all_contacts(self) -> list[dict]:
        return self._entries(None)

    # ── internals ───────────────────────────────────────────────────────

    def _outcome(self, status: str) -> dict:
        return {"status": status, "target_ref": None, "detail": f"forced {status}"}

    def _log(self, entry: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def _entries(self, kind: str | None) -> list[dict]:
        if not self.log_path.exists():
            return []
        entries = []
        with open(self.log_path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line and (kind is None or json.loads(line)["kind"] == kind):
                    entries.append(json.loads(line))
        return entries


class ScriptedTarget(TargetAdapter):
    """In-memory target with programmable per-call outcomes (unit tests)."""

    def __init__(self, *, system: str = "svc_ledger", op: str = "post_entry",
                 query_results: list[str] | None = None,
                 execute_results: list[str] | None = None) -> None:
        self.system = system
        self.op = op
        self._query_results = list(query_results or [])
        self._execute_results = list(execute_results or [])
        self.queries = 0
        self.executions = 0

    def _next(self, queue: list[str], default: str) -> str:
        return queue.pop(0) if queue else default

    def query(self, idempotency_key: str, request_digest: str) -> dict:
        self.queries += 1
        return {"status": self._next(self._query_results, "not_found"),
                "target_ref": None, "detail": "scripted"}

    def execute(self, payload_json: str) -> dict:
        self.executions += 1
        status = self._next(self._execute_results, "success")
        return {"status": status,
                "target_ref": f"txn-{self.executions:04d}" if status == "success" else None,
                "detail": "scripted"}


def authorization_for(effect_id: str, *, freeze_started_at: str, workspace_id: str = WORKSPACE_ID,
                      lease_generation: int = LEASE_GENERATION, approver: str = "human-duty-engineer",
                      basis: str = "DEC-003 pilot compensation recovery") -> dict:
    return {
        "approver": approver,
        "basis": basis,
        "freeze_started_at": freeze_started_at,
        "workspace_id": workspace_id,
        "lease_generation": lease_generation,
        "effect_ids": [effect_id],
    }
