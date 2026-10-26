"""FLEET-S3-N24 contract tests — the three C-12 fixed vectors recomputed by
two independent implementations, byte-for-byte (invariant N10).

Design: docs/design/fleet-s3-test-design-v0.1.md §2.24.

Legs:
  1. Two implementations (this test file's ``independent_jcs`` chain and the
     runtime's ``canonical_json``/``hash_*`` from the P1 module) each
     recompute the canonical string and the hash of the Span, Event and
     Checkpoint vectors. All six hashes and all six canonical strings must
     match the contract byte-for-byte (UTF-8 comparison of the exact
     contract lines, never re-serialized through json).
  2. Reverse leg: flipping one bit of any canonical string must change the
     hash (the vector cannot be forged by a near-miss).
  3.专项 leg: the RC7-era six-key Checkpoint string (missing
     ``checkpoint_id``) is not a canonical form of any legal Checkpoint
     (C-01 requires seven fields besides the hash) and its hash differs
     from the repaired vector value.
"""
from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fleet_control.event_store import (  # noqa: E402
    canonical_json as runtime_canonical,
    hash_checkpoint,
    hash_event_record,
    hash_span,
)

ROOT = Path(__file__).resolve().parents[3]
CONTRACT = ROOT / "docs" / "design" / "dev-fleet-orchestration-contracts-v1.0.0.md"

# ── implementation #2: an independent RFC 8785 (JCS) transcription ─────────
# Deliberately shares no code with fleet_control.event_store: strings are
# escaped through a local serializer, integers through int arithmetic, and
# object keys are sorted by an explicit UTF-16 code-unit tuple instead of a
# byte-string key.


def _independent_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _independent_sort_key(key: str) -> tuple[int, ...]:
    raw = key.encode("utf-16-be", "surrogatepass")
    units = [raw[index] << 8 | raw[index + 1] for index in range(0, len(raw), 2)]
    return tuple(units)


def independent_jcs(value) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _independent_string(value)
    if isinstance(value, int) and not isinstance(value, bool):
        # Every vector number is an exact small integer.
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(independent_jcs(item) for item in value) + "]"
    if isinstance(value, dict):
        ordered = sorted(value, key=_independent_sort_key)
        return "{" + ",".join(
            _independent_string(key) + ":" + independent_jcs(value[key]) for key in ordered
        ) + "}"
    raise AssertionError(f"vector domain exhausted: {type(value)!r}")


def independent_hash(record: dict, *, exclude: str, link_field: str) -> str:
    unsigned = {key: value for key, value in record.items() if key != exclude}
    material = independent_jcs(unsigned).encode("utf-8") + record[link_field].encode("ascii")
    return hashlib.sha256(material).hexdigest()


def _vector_lines():
    lines = CONTRACT.read_text(encoding="utf-8").splitlines()
    markers = {
        "span": ("canonical(span − {span_hash}) =", "span_hash", "prev_hash"),
        "event": ("canonical(record − {hash}) =", "hash", "prev_hash"),
        "checkpoint": ("canonical(checkpoint − {checkpoint_hash}) =", "checkpoint_hash", "prev_checkpoint_hash"),
    }
    vectors = {}
    for name, (marker, hash_field, link_field) in markers.items():
        index = next(i for i, line in enumerate(lines) if marker in line)
        body_line = lines[index + 1].strip()
        declared = lines[index + 2].split("=", 1)[1].strip()
        vectors[name] = {
            "canonical_line": body_line,          # exact contract bytes
            "declared_hash": declared,            # exact contract bytes
            "record": json.loads(body_line),
            "hash_field": hash_field,
            "link_field": link_field,
        }
    return vectors


class N24ThreeVectorContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vectors = _vector_lines()

    def _byte_compare(self, actual: str, expected: str, label: str):
        self.assertEqual(
            actual.encode("utf-8"), expected.encode("utf-8"),
            f"{label} canonical string differs from the contract bytes",
        )

    def test_all_three_vectors_byte_exact_under_both_implementations(self):
        for name, vector in self.vectors.items():
            with self.subTest(vector=name):
                # Runtime implementation (module functions, #1).
                runtime_unsigned = {k: v for k, v in vector["record"].items()
                                    if k != vector["hash_field"]}
                self._byte_compare(runtime_canonical(runtime_unsigned),
                                   vector["canonical_line"], f"{name}/runtime")
                # Independent implementation (#2).
                self._byte_compare(independent_jcs(runtime_unsigned),
                                   vector["canonical_line"], f"{name}/independent")
                # Hashes over the exclusion table: six comparisons, all
                # byte-identical to the declared value.
                runtime_hash = {
                    "span": lambda: hash_span(vector["record"]),
                    "event": lambda: hash_event_record(vector["record"]),
                    "checkpoint": lambda: hash_checkpoint(vector["record"]),
                }[name]()
                independent = independent_hash(
                    vector["record"], exclude=vector["hash_field"], link_field=vector["link_field"],
                )
                self.assertEqual(runtime_hash.encode(), vector["declared_hash"].encode(), name)
                self.assertEqual(independent.encode(), vector["declared_hash"].encode(), name)

    def test_vectors_interlock_into_one_story(self):
        # Vector 3 anchors vector 1's recomputed span hash at last_seq,
        # and the event vector shares the trace id and genesis ancestry.
        span = self.vectors["span"]
        checkpoint = self.vectors["checkpoint"]
        event = self.vectors["event"]
        self.assertEqual(hash_span(span["record"]), checkpoint["record"]["chain_head"])
        self.assertEqual(span["record"]["trace_id"], checkpoint["record"]["trace_id"])
        self.assertEqual(span["record"]["trace_id"], event["record"]["trace_id"])
        self.assertEqual(
            event["record"]["prev_hash"],
            hashlib.sha256(b"fleet.events.genesis").hexdigest(),
        )

    def test_reverse_leg_single_bit_flip_changes_every_hash(self):
        for name, vector in self.vectors.items():
            with self.subTest(vector=name):
                flipped = vector["canonical_line"]
                # Flip one character inside the trace_id value — present in
                # all three vectors, so the JSON stays parseable while the
                # hash input provably changes.
                marker = flipped.index('"trace_id":"') + len('"trace_id":"')
                original_char = flipped[marker]
                replacement = "0" if original_char != "0" else "1"
                flipped = flipped[:marker] + replacement + flipped[marker + 1:]
                self.assertNotEqual(flipped, vector["canonical_line"])
                tampered_record = json.loads(flipped)
                runtime_hash = {
                    "span": lambda: hash_span(tampered_record),
                    "event": lambda: hash_event_record(tampered_record),
                    "checkpoint": lambda: hash_checkpoint(tampered_record),
                }[name]()
                self.assertNotEqual(runtime_hash, vector["declared_hash"])
                self.assertNotEqual(
                    independent_hash(tampered_record, exclude=vector["hash_field"],
                                     link_field=vector["link_field"]),
                    vector["declared_hash"],
                )

    def test_six_key_legacy_checkpoint_is_not_a_legal_canonical_form(self):
        # RC9 P0-1: the pre-repair Checkpoint vector was computed over a
        # six-key string missing checkpoint_id — hash math was fine, the
        # object was illegal. Rebuild that string and prove both facts.
        record = self.vectors["checkpoint"]["record"]
        legacy = {k: v for k, v in record.items() if k != "checkpoint_id"}
        self.assertEqual(len(legacy), 6)
        # (1) Its hash necessarily differs from the repaired declared value.
        legacy_hash = independent_hash(legacy, exclude="checkpoint_hash",
                                       link_field="prev_checkpoint_hash")
        self.assertNotEqual(legacy_hash, self.vectors["checkpoint"]["declared_hash"])
        # (2) It fails the C-01 Checkpoint required-field set: a legal
        # canonical form (required minus the hash itself) has seven keys;
        # the legacy string has six and is missing checkpoint_id.
        from fleet_control.event_store import CHECKPOINT_SCHEMA

        required, _fields = CHECKPOINT_SCHEMA
        canonical_required = required - {"checkpoint_hash"}
        self.assertEqual(canonical_required - set(legacy), {"checkpoint_id"})


if __name__ == "__main__":
    unittest.main()
