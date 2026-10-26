"""FLEET-S3-N27 contract tests — legal event chain, metadata-only tampering
(invariant N10).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.27. A legal chain of at
least two operation groups (object_created + state_transition) built from an
empty store passes the verification job (positive baseline). Four mutation
sub-examples then change exactly ONE metadata field each — event_id, type,
created_at, trace_id — with the payload held bit-identical (asserted by
SHA-256 digests taken before and after the mutation). Because C-12's v7
full-record rule feeds seq/event_id/type/created_at/trace_id into the event
hash, every metadata tamper must surface as TRACE_CHAIN_INVALID with
subcode BROKEN. The verification job must stay read-only (no silent
rebuild, no chain extension) and report the trace in invalidated_evidence.
"""
from __future__ import annotations

import hashlib
import shutil
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_fixture import SQLiteEventStore, build_task_chain  # noqa: E402
from fleet_control.trace_collector import verify  # noqa: E402

TRACE_ID = "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"


def _payload_digests(db_path: Path) -> dict[int, str]:
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute("SELECT seq, payload_json FROM events ORDER BY seq").fetchall()
    return {seq: hashlib.sha256(payload.encode("utf-8")).hexdigest() for seq, payload in rows}


class N27MetadataTamperContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.baseline_dir = Path(self.temp.name) / "baseline"
        self.baseline_dir.mkdir()
        # Two operation groups on one trace: draft creation (G1) then one
        # transition (G2) — the design's minimal legal multi-group chain.
        store = SQLiteEventStore(self.baseline_dir / "fleet.db")
        build_task_chain(store, upto_version=2, created_at="2026-10-24T00:00:00Z")
        self.baseline = self.baseline_dir / "fleet.db"
        report = verify(store)
        self.assertTrue(report["valid"], report["violations"])
        self.baseline_digests = _payload_digests(self.baseline)

    def tearDown(self):
        self.temp.cleanup()

    def _mutated_store(self, column: str, value) -> Path:
        work = Path(self.temp.name) / f"work-{uuid.uuid4().hex}.db"
        shutil.copy2(self.baseline, work)
        for suffix in ("-wal", "-shm"):
            extra = Path(str(self.baseline) + suffix)
            if extra.exists():
                shutil.copy2(extra, str(work) + suffix)
        connection = sqlite3.connect(work, isolation_level=None)
        try:
            connection.execute("DROP TRIGGER events_append_only_update")
            connection.execute(f"UPDATE events SET {column}=? WHERE seq=1", (value,))
        finally:
            connection.close()
        return work

    def _assert_broken(self, work: Path, column: str, expected_trace: str = TRACE_ID):
        store = SQLiteEventStore(work)
        # Payload bit-level invariance: the mutation touched only metadata.
        self.assertEqual(_payload_digests(work), self.baseline_digests,
                         f"payload changed during {column} mutation")
        report = verify(store)
        self.assertFalse(report["valid"])
        self.assertTrue(
            all(item["code"] == "TRACE_CHAIN_INVALID" for item in report["violations"]),
            report["violations"],
        )
        self.assertTrue(
            all(item["subcode"] == "BROKEN" for item in report["violations"]),
            f"{column}: expected BROKEN, got {report['violations']}",
        )
        # Evidence invalidation: for the trace_id leg the original trace id
        # is unrecoverable from the tampered row (it lives inside the hash),
        # so the violation reports under the observed id — evidence is
        # invalidated either way.
        self.assertIn(expected_trace, report["invalidated_evidence"])
        # Evidence preserved: rows unchanged by verification (read-only job).
        self.assertEqual(_payload_digests(work), self.baseline_digests)

    def test_broken_chain_is_the_positive_control(self):
        # Sanity: the harness really can produce a chain-invalid store.
        work = self._mutated_store("created_at", "2026-10-24T09:09:09Z")
        self._assert_broken(work, "created_at")

    def test_event_id_tamper_is_broken(self):
        self._assert_broken(self._mutated_store("event_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3cfe"),
                            "event_id")

    def test_type_tamper_is_broken(self):
        self._assert_broken(self._mutated_store("type", "object_changed"), "type")

    def test_created_at_tamper_is_broken(self):
        self._assert_broken(self._mutated_store("created_at", "2026-10-24T00:00:01Z"), "created_at")

    def test_trace_id_tamper_is_broken(self):
        work = self._mutated_store("trace_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02")
        self._assert_broken(work, "trace_id",
                            expected_trace="3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02")

    def test_each_metadata_field_is_tampered_alone(self):
        # §2.27 ⑤: the four fields are independent sub-examples — running
        # them in sequence against fresh copies keeps the attribution clean.
        legs = (
            ("event_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3cfe", TRACE_ID),
            ("type", "object_changed", TRACE_ID),
            ("created_at", "2026-10-24T00:00:01Z", TRACE_ID),
            ("trace_id", "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02",
             "3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"),
        )
        for column, value, expected_trace in legs:
            with self.subTest(field=column):
                self._assert_broken(self._mutated_store(column, value), column,
                                    expected_trace=expected_trace)


if __name__ == "__main__":
    unittest.main()
