"""Fleet Trace Collector — frozen contract v1.0.0 §C-12 implementation.

S2-P6 deliverable (parallel-track registry §1.1, claimed 2026-10-26).
Recorded on top of the P1 EventStore (§C-10): every span/checkpoint reaches
durable storage as a keyless ``span_recorded`` / ``checkpoint_recorded``
operation (v1.1.0 clarification 3: null primary, no idempotency key), so a
recorded span is protected in three independent layers:

  layer 1 — the events full-record chain (C-12 v7: seq/event_id/type/
            created_at/trace_id are all hash inputs; any metadata tamper
            breaks the chain — this is what makes N27 detectable),
  layer 2 — the per-trace span chain (prev_hash links + span_hash over the
            full span record, UNIQUE(trace_id, seq)),
  layer 3 — the checkpoint chain (prev_checkpoint_hash links, checkpoint_hash
            over the full record, and the chain_head anchor that must equal
            the span_hash of the span at ``last_seq``).

``verify`` is the C-12 verification job: a read-only three-layer replay that
recomputes every chain from storage and classifies failures with the C-14
naming rule — code ``TRACE_CHAIN_INVALID`` with
``detail.subcode ∈ {BROKEN, REORDERED, DUP_SEQ, TRUNCATED}``:

  DUP_SEQ    duplicate sequence numbers (row level, or span sequences in the
             event stream) — checked first so a seq mutation is never
             misreported as a generic hash break,
  BROKEN     middle sequence gap, or prev-hash/hash recomputation mismatch,
  REORDERED  row sequence numbers continuous but the content chain order
             (payload ``seq`` order) disagrees with the row order,
  TRUNCATED  stored rows are a strict prefix of the event-derived chain
             (tail rows/checkpoints deleted while the append-only event log
             still proves them).

Subcode precedence is deterministic per trace: DUP_SEQ → BROKEN (structure)
→ REORDERED → TRUNCATED → BROKEN (links/hashes/cross-layer). The job never
writes: it opens the database read-only, returns the violation list and the
failing trace ids (``invalidated_evidence``); invalidating GateRecords /
ApprovalRecords that cite those traces is the consumers' duty (architecture
§14.2, wired by the Gate Engine owner, P5) — the collector only reports.

Honest boundary (C-12 inline): spans are evidence, so the collector refuses
to record a span labelled ``payload_class: "D3"`` and refuses credential-
shaped ``artifact_refs`` entries (``scheme:absolute-path`` material is
allowed; anything matching a secret-marker pattern is rejected). D3 content
must go through the C-13 downgrade flow before it may appear in a trace.

Retention (default 180d) and read access (append = control plane only,
read = human/audit) are control-plane concerns outside this module.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .event_store import (
    EVENTS_GENESIS,
    FleetStoreError,
    canonical_json,
    hash_checkpoint,
    hash_event_record,
    hash_span,
)

TRACE_SCHEMA_VERSION = "fleet.trace.v1"

_SPAN_REQUIRED_BUSINESS_FIELDS = ("type", "started_at", "ended_at", "status", "refs", "evidence_digest")

# Secret-shaped material must never enter a trace (C-12 D3 restriction).
_SECRET_MARKERS = (
    "BEGIN RSA PRIVATE KEY", "BEGIN OPENSSH PRIVATE KEY", "BEGIN PRIVATE KEY",
    "BEGIN EC PRIVATE KEY", "BEGIN DSA PRIVATE KEY",
)
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[-_]?key|secret|password|passwd|token|credential)\b\s*[=:]\s*\S+"
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _validate_timestamp(value: Any, field: str) -> None:
    if not isinstance(value, str):
        raise FleetStoreError("TRACE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise FleetStoreError("TRACE_INPUT_INVALID", f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FleetStoreError("TRACE_INPUT_INVALID", f"{field} must include a timezone")


def _validate_uuid4(value: Any, field: str) -> None:
    try:
        parsed = uuid.UUID(value)
    except (ValueError, AttributeError, TypeError) as exc:
        raise FleetStoreError("TRACE_INPUT_INVALID", f"{field} must be a UUIDv4 string") from exc
    if parsed.version != 4 or str(parsed) != value:
        raise FleetStoreError("TRACE_INPUT_INVALID", f"{field} must be a normalized UUIDv4 string")


def origin_hash(kind: str, trace_id: str) -> str:
    """Deterministic chain-origin digest for the first span/checkpoint of a trace.

    The contract leaves the first prev value opaque (vector 1's span and
    vector 3's checkpoint both start from caller-supplied digests); the
    collector derives one from the trace id so traces are reproducible
    without a caller-provided constant.
    """
    return hashlib.sha256(f"fleet.traces.origin:{kind}:{trace_id}".encode("ascii")).hexdigest()


class TraceCollector:
    """Record spans/checkpoints onto a §C-10 store and run the §C-12 job."""

    def __init__(self, store, *, actor: str = "control_plane"):
        self.store = store
        self.actor = actor

    # ── recording ───────────────────────────────────────────────────────

    def record_span(self, trace_id: str, fields: Mapping[str, Any], *, created_at: str | None = None) -> dict[str, Any]:
        """Record one span, chained onto the trace's span chain (layer 2)."""
        _validate_uuid4(trace_id, "trace_id")
        event_time = created_at or utc_now()
        _validate_timestamp(event_time, "created_at")
        span = dict(fields)
        missing = [name for name in _SPAN_REQUIRED_BUSINESS_FIELDS if name not in span]
        if missing:
            raise FleetStoreError("TRACE_INPUT_INVALID", f"span is missing required fields: {missing}")
        _validate_timestamp(span["started_at"], "span.started_at")
        _validate_timestamp(span["ended_at"], "span.ended_at")
        self._enforce_honest_boundary(span)
        if not span.get("span_id"):
            span["span_id"] = str(uuid.uuid4())
        if "parent_span_id" not in span:
            span["parent_span_id"] = None
        span["schema_version"] = TRACE_SCHEMA_VERSION
        span["trace_id"] = trace_id
        last_seq, prev_hash = self._span_head(trace_id)
        span["seq"] = last_seq + 1
        span["prev_hash"] = prev_hash or origin_hash("span", trace_id)
        span["span_hash"] = hash_span(span)
        self.store.commit_transition(
            None, None, None,
            [{"type": "span_recorded", "span": span}],
            trace_id=trace_id, created_at=event_time,
        )
        return span

    def record_checkpoint(self, trace_id: str, *, created_at: str | None = None) -> dict[str, Any]:
        """Anchor the trace's span chain with one checkpoint (layer 3)."""
        _validate_uuid4(trace_id, "trace_id")
        event_time = created_at or utc_now()
        _validate_timestamp(event_time, "created_at")
        last_seq, chain_head = self._span_head(trace_id)
        if last_seq == 0:
            raise FleetStoreError("TRACE_INPUT_INVALID", "cannot checkpoint a trace with no spans")
        checkpoint = {
            "checkpoint_id": str(uuid.uuid4()),
            "trace_id": trace_id,
            "last_seq": last_seq,
            "chain_head": chain_head,
            "prev_checkpoint_hash": self._checkpoint_head(trace_id) or origin_hash("checkpoint", trace_id),
            "created_at": event_time,
            "store": "anchor",
        }
        checkpoint["checkpoint_hash"] = hash_checkpoint(checkpoint)
        self.store.commit_transition(
            None, None, None,
            [{"type": "checkpoint_recorded", "checkpoint": checkpoint}],
            trace_id=trace_id, created_at=event_time,
        )
        return checkpoint

    def _enforce_honest_boundary(self, span: dict[str, Any]) -> None:
        if span.get("payload_class") == "D3":
            raise FleetStoreError(
                "TRACE_D3_FORBIDDEN",
                "spans must not record D3 material; run the C-13 downgrade flow first",
            )
        for candidate in [span.get("error"), *(span.get("artifact_refs") or [])]:
            if isinstance(candidate, str) and self._looks_like_secret(candidate):
                raise FleetStoreError(
                    "TRACE_D3_FORBIDDEN",
                    "span carries credential-shaped material; raw credentials are never recorded",
                )

    @staticmethod
    def _looks_like_secret(text: str) -> bool:
        if any(marker in text for marker in _SECRET_MARKERS):
            return True
        return _SECRET_ASSIGNMENT.search(text) is not None

    def _connect_readonly(self) -> sqlite3.Connection:
        path = Path(self.store.db_path)
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def _span_head(self, trace_id: str) -> tuple[int, str | None]:
        with closing(self._connect_readonly()) as connection:
            row = connection.execute(
                "SELECT seq, span_hash FROM trace_spans WHERE trace_id=? ORDER BY seq DESC LIMIT 1",
                (trace_id,),
            ).fetchone()
        if row is None:
            return 0, None
        return int(row["seq"]), str(row["span_hash"])

    def _checkpoint_head(self, trace_id: str) -> str | None:
        with closing(self._connect_readonly()) as connection:
            row = connection.execute(
                "SELECT checkpoint_hash FROM checkpoints WHERE trace_id=? ORDER BY rowid DESC LIMIT 1",
                (trace_id,),
            ).fetchone()
        return str(row["checkpoint_hash"]) if row is not None else None


# ── C-12 verification job (read-only) ───────────────────────────────────────


def _violation(subcode: str, layer: str, trace_id: str | None, detail: str) -> dict[str, Any]:
    return {
        "code": "TRACE_CHAIN_INVALID",
        "subcode": subcode,
        "layer": layer,
        "trace_id": trace_id,
        "detail": detail,
    }


def _spans_from_events(events: list[Mapping[str, Any]], payload_of: dict[int, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    per_trace: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        if event["type"] != "span_recorded":
            continue
        span = payload_of[int(event["seq"])]["span"]
        per_trace.setdefault(span["trace_id"], []).append(span)
    return per_trace


def _checkpoints_from_events(events: list[Mapping[str, Any]], payload_of: dict[int, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    per_trace: dict[str, list[dict[str, Any]]] = {}
    for event in events:
        if event["type"] != "checkpoint_recorded":
            continue
        checkpoint = payload_of[int(event["seq"])]["checkpoint"]
        per_trace.setdefault(checkpoint["trace_id"], []).append(checkpoint)
    return per_trace


def _sequence_violations(records: list[Mapping[str, Any]], *, layer: str, trace_id: str) -> list[dict[str, Any]]:
    """Structural seq checks with the DUP_SEQ → BROKEN → REORDERED precedence.

    ``records`` are span/checkpoint-like objects ordered by their stored seq
    (rows ordered by the seq column, event spans by event seq).
    """
    violations: list[dict[str, Any]] = []
    seqs = [int(record["seq"]) for record in records]
    seen: dict[int, int] = {}
    for position, value in enumerate(seqs):
        if value in seen:
            violations.append(_violation(
                "DUP_SEQ", layer, trace_id,
                f"sequence {value} appears at positions {seen[value]} and {position}",
            ))
        else:
            seen[value] = position
    if violations:
        return violations
    expected = 1
    for value in seqs:
        if value != expected:
            return [_violation(
                "BROKEN", layer, trace_id,
                f"sequence gap: expected {expected}, found {value} (middle records are missing)",
            )]
        expected += 1
    return violations


def verify(store) -> dict[str, Any]:
    """Run the C-12 verification job over the whole store (read-only).

    Recomputes all three chains from storage; never writes; never repairs.
    Returns ``{valid, violations, checked, invalidated_evidence}`` where
    ``invalidated_evidence`` lists the trace ids whose evidence failed (the
    consumers — Gate Engine, approval checks — must invalidate whatever
    cites them).
    """
    violations: list[dict[str, Any]] = []
    collector = TraceCollector(store) if not isinstance(store, TraceCollector) else store
    with closing(collector._connect_readonly()) as connection:
        event_rows = [dict(row) for row in connection.execute("SELECT * FROM events ORDER BY seq")]
        span_rows = [dict(row) for row in connection.execute("SELECT * FROM trace_spans ORDER BY trace_id, seq")]
        checkpoint_rows = [
            dict(row) for row in connection.execute("SELECT * FROM checkpoints ORDER BY trace_id, rowid")
        ]

    # ── layer 1: events full-record chain ───────────────────────────────
    payload_of: dict[int, dict[str, Any]] = {}
    previous = EVENTS_GENESIS
    expected_seq = 1
    for row in event_rows:
        trace_id = row["trace_id"]
        if int(row["seq"]) != expected_seq:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} breaks continuity at {expected_seq}",
            ))
            break
        expected_seq += 1
        if row["prev_hash"] != previous:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} prev_hash does not link to the chain",
            ))
            break
        try:
            payload = json.loads(row["payload_json"])
        except json.JSONDecodeError:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} payload_json is not valid JSON",
            ))
            break
        if canonical_json(payload) != row["payload_json"]:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} payload_json is not stored in canonical form",
            ))
            break
        try:
            digest = hash_event_record({
                "seq": int(row["seq"]), "event_id": row["event_id"], "trace_id": row["trace_id"],
                "type": row["type"], "payload": payload, "created_at": row["created_at"],
                "prev_hash": row["prev_hash"],
            })
        except FleetStoreError:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} cannot be canonicalized",
            ))
            break
        if digest != row["hash"]:
            violations.append(_violation(
                "BROKEN", "events", trace_id,
                f"event seq {row['seq']} full-record hash mismatch (any metadata tamper lands here)",
            ))
            break
        payload_of[int(row["seq"])] = payload
        previous = row["hash"]

    events_valid = not any(item["layer"] == "events" for item in violations)

    # ── layers 2/3: span chains and checkpoint chains, per trace ────────
    event_spans = _spans_from_events(event_rows, payload_of) if events_valid else {}
    event_checkpoints = _checkpoints_from_events(event_rows, payload_of) if events_valid else {}
    rows_by_trace: dict[str, list[dict[str, Any]]] = {}
    for row in span_rows:
        rows_by_trace.setdefault(row["trace_id"], []).append(row)
    checkpoint_rows_by_trace: dict[str, list[dict[str, Any]]] = {}
    for row in checkpoint_rows:
        checkpoint_rows_by_trace.setdefault(row["trace_id"], []).append(row)

    for trace_id in sorted(set(rows_by_trace) | set(event_spans)):
        violations.extend(_verify_span_chain(trace_id, rows_by_trace.get(trace_id, []), event_spans.get(trace_id, [])))
    for trace_id in sorted(set(checkpoint_rows_by_trace) | set(event_checkpoints)):
        violations.extend(_verify_checkpoint_chain(
            trace_id,
            checkpoint_rows_by_trace.get(trace_id, []),
            event_checkpoints.get(trace_id, []),
            rows_by_trace.get(trace_id, []),
        ))

    failed_traces = sorted({item["trace_id"] for item in violations if item["trace_id"] is not None})
    return {
        "valid": not violations,
        "violations": violations,
        "checked": {
            "events": len(event_rows),
            "spans": len(span_rows),
            "checkpoints": len(checkpoint_rows),
            "traces": len(set(rows_by_trace) | set(event_spans) | set(checkpoint_rows_by_trace) | set(event_checkpoints)),
        },
        "invalidated_evidence": failed_traces,
    }


def _verify_span_chain(
    trace_id: str,
    rows: list[dict[str, Any]],
    event_spans: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    layer = "spans"

    # Structural checks on the stored rows (dup → gap → reorder).
    violations.extend(_sequence_violations(rows, layer=layer, trace_id=trace_id))
    if violations:
        return violations
    payload_seqs = [json.loads(row["payload_json"]).get("seq") for row in rows]
    if payload_seqs != sorted(payload_seqs) or any(not isinstance(value, int) for value in payload_seqs):
        # Row seq values are continuous, but the content order disagrees
        # with the row order — the N15(c) reorder shape.
        if sorted(value for value in payload_seqs if isinstance(value, int)) == [row["seq"] for row in rows]:
            return [_violation(
                "REORDERED", layer, trace_id,
                "row seq values are continuous but content chain order disagrees with seq order",
            )]
        return [_violation(
            "BROKEN", layer, trace_id,
            "stored span payloads carry sequence numbers that do not match the rows",
        )]

    # Per-row integrity: span_hash recomputation and prev_hash links.
    previous_hash: str | None = None
    for row in rows:
        span = json.loads(row["payload_json"])
        if span.get("span_hash") != row["span_hash"]:
            return [_violation("BROKEN", layer, trace_id, f"span seq {row['seq']} span_hash does not match its record")]
        if hash_span(span) != row["span_hash"]:
            return [_violation("BROKEN", layer, trace_id, f"span seq {row['seq']} failed hash recomputation")]
        if previous_hash is not None and row["prev_hash"] != previous_hash:
            return [_violation("BROKEN", layer, trace_id, f"span seq {row['seq']} prev_hash does not link to the chain")]
        previous_hash = row["span_hash"]

    # Cross-layer: the append-only event stream proves the full chain; the
    # stored rows must be a byte-identical prefix of it.
    if event_spans:
        event_seqs = [int(span["seq"]) for span in event_spans]
        violations.extend(_sequence_violations(event_spans, layer=layer, trace_id=trace_id))
        if violations:
            return violations
        row_seqs = [int(row["seq"]) for row in rows]
        if row_seqs == event_seqs[: len(row_seqs)] and len(row_seqs) < len(event_seqs):
            # Tail missing while the event log proves the rest — truncation.
            # Cross-check the surviving prefix byte-for-byte before naming it.
            for row, span in zip(rows, event_spans):
                if canonical_json(span) != row["payload_json"]:
                    return [_violation(
                        "BROKEN", layer, trace_id,
                        f"stored span seq {row['seq']} differs from the event-derived span",
                    )]
            return [_violation(
                "TRUNCATED", layer, trace_id,
                f"stored spans end at seq {row_seqs[-1]} while events prove {len(event_seqs)} spans",
            )]
        if row_seqs != event_seqs[: len(row_seqs)]:
            return [_violation(
                "BROKEN", layer, trace_id,
                "stored span rows do not match the event-derived chain (middle records diverge)",
            )]
        for row, span in zip(rows, event_spans):
            if canonical_json(span) != row["payload_json"]:
                return [_violation(
                    "BROKEN", layer, trace_id,
                    f"stored span seq {row['seq']} differs from the event-derived span",
                )]
    return violations


def _row_checkpoint(row: dict[str, Any]) -> dict[str, Any]:
    """The checkpoints DDL has no ``store`` column; C-01 pins it to
    ``"anchor"``, so the persisted row reconstructs to the full record."""
    record = dict(row)
    record["store"] = "anchor"
    return record


def _verify_checkpoint_chain(
    trace_id: str,
    rows: list[dict[str, Any]],
    event_checkpoints: list[dict[str, Any]],
    span_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    layer = "checkpoints"

    if event_checkpoints and len(rows) < len(event_checkpoints):
        surviving = [canonical_json(_row_checkpoint(row)) for row in rows]
        proven = [canonical_json(item) for item in event_checkpoints[: len(rows)]]
        if surviving == proven:
            return [_violation(
                "TRUNCATED", layer, trace_id,
                f"stored checkpoints end before the event-proven chain ({len(rows)}/{len(event_checkpoints)})",
            )]
        return [_violation("BROKEN", layer, trace_id, "stored checkpoints differ from the event-derived chain")]

    previous_hash: str | None = None
    anchor_by_seq = {int(row["seq"]): str(row["span_hash"]) for row in span_rows}
    for row in rows:
        checkpoint = _row_checkpoint(row)
        if hash_checkpoint(checkpoint) != row["checkpoint_hash"]:
            return [_violation("BROKEN", layer, trace_id, f"checkpoint {row['checkpoint_id']} failed hash recomputation")]
        if previous_hash is not None and row["prev_checkpoint_hash"] != previous_hash:
            return [_violation("BROKEN", layer, trace_id, f"checkpoint {row['checkpoint_id']} does not link to the chain")]
        previous_hash = row["checkpoint_hash"]
        anchor = anchor_by_seq.get(int(row["last_seq"]))
        if anchor is None:
            return [_violation(
                "BROKEN", layer, trace_id,
                f"checkpoint {row['checkpoint_id']} anchors seq {row['last_seq']} which has no stored span",
            )]
        if anchor != row["chain_head"]:
            return [_violation(
                "BROKEN", layer, trace_id,
                f"checkpoint {row['checkpoint_id']} chain_head does not anchor the span at last_seq",
            )]
    return violations
