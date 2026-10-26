"""S2-P4 Credential Broker tests (§C-05).

Covers: the DEC-002 empty production registry and the OQ-6 test-op split;
the §C-05 validation order (op 存在 → 任务授权 → params 合 Schema → 宿主
执行 → 脱敏 → 返回); zero-leak scanning of every response (structured +
pattern modes) with a positive self-check of the scanner; per-op audit
with no secret content; the RC9 rate limiter; and the digest-confirmation
binding.
"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "fleet_control"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fleet_control.credential_broker import (  # noqa: E402
    BrokerError,
    CredentialBroker,
    apply_sanitizers,
)
from p4_fixture import SYNTHETIC_SECRETS, echo_executor, test_op_entry  # noqa: E402

def _aux() -> str:
    return str(Path(tempfile.mkdtemp()) / "broker_aux.sqlite3")


T0 = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)
TASK = "0f0e1d2c-3b4a-4958-8776-655443322111"
REQUEST_DIGEST = "c" * 64


def secret_haystack(value) -> int:
    """Count occurrences of any synthetic secret anywhere in a structure."""
    import json
    text = json.dumps(value, default=str, ensure_ascii=False)
    return sum(text.count(secret) for secret in SYNTHETIC_SECRETS.values())


class BrokerRegistryTest(unittest.TestCase):
    def test_production_default_registry_is_empty_dec002(self):
        broker = CredentialBroker(aux_path=_aux())
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_OP_UNKNOWN")
        rows = broker.audit_entries()
        self.assertEqual(rows[-1]["outcome"], "rejected")
        self.assertEqual(rows[-1]["code"], "BROKER_OP_UNKNOWN")

    def test_oq6_test_op_cannot_enter_production_registry(self):
        with self.assertRaises(BrokerError):
            CredentialBroker(entries=[test_op_entry()], aux_path=_aux())

    def test_oq6_test_instance_takes_only_test_ops(self):
        with self.assertRaises(BrokerError):
            CredentialBroker(
                entries=[test_op_entry(op_id="op_real_thing")],
                test_instance=True, aux_path=_aux(),
            )
        broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True,
            executor=echo_executor, aux_path=_aux(),
        )
        response = broker.request_op("op_test_echo", TASK, {"message": "hello"}, REQUEST_DIGEST)
        self.assertEqual(response["result"]["lines"], 1)

    def test_registry_entry_shape_enforced(self):
        bad = test_op_entry()
        del bad["sanitizers"]
        with self.assertRaises(BrokerError):
            CredentialBroker(entries=[bad], test_instance=True, aux_path=_aux())
        bad = test_op_entry(sanitizers=["made_up_sanitizer"])
        with self.assertRaises(BrokerError):
            CredentialBroker(entries=[bad], test_instance=True, aux_path=_aux())
        bad = test_op_entry(audit="optional")
        with self.assertRaises(BrokerError):
            CredentialBroker(entries=[bad], test_instance=True, aux_path=_aux())


class BrokerValidationOrderTest(unittest.TestCase):
    def setUp(self):
        self.broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True,
            executor=echo_executor, aux_path=_aux(),
        )

    def test_unknown_op(self):
        with self.assertRaises(BrokerError) as caught:
            self.broker.request_op("op_test_missing", TASK, {}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_OP_UNKNOWN")

    def test_not_authorized_outside_scope(self):
        scoped = test_op_entry(scope={"tasks": ["11111111-2222-4333-8444-555555555555"]})
        broker = CredentialBroker(entries=[scoped], test_instance=True,
                                  executor=echo_executor, aux_path=_aux())
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_NOT_AUTHORIZED")

    def test_params_matrix(self):
        cases = [
            ({}, "PARAM_REQUIRED_MISSING"),  # message required
            ({"message": "hi", "junk": 1}, "PARAM_UNKNOWN_FIELD"),
            ({"message": 7}, "PARAM_TYPE_INVALID"),
            ({"message": "x" * 1025}, "PARAM_TYPE_INVALID"),  # over max_length
            ({"message": "hi", "repeat": "3"}, "PARAM_TYPE_INVALID"),
            ({"message": "hi", "repeat": 0}, "PARAM_TYPE_INVALID"),  # below minimum
            ({"message": "hi", "repeat": 9}, "PARAM_TYPE_INVALID"),  # above maximum
        ]
        for params, subcode in cases:
            with self.subTest(params=params):
                with self.assertRaises(BrokerError) as caught:
                    self.broker.request_op("op_test_echo", TASK, params, REQUEST_DIGEST)
                self.assertEqual(caught.exception.code, "BROKER_PARAMS_INVALID")
                self.assertEqual(caught.exception.subcode, subcode)

    def test_request_digest_must_be_hex64(self):
        with self.assertRaises(BrokerError) as caught:
            self.broker.request_op("op_test_echo", TASK, {"message": "hi"}, "not-a-digest")
        self.assertEqual(caught.exception.code, "BROKER_PARAMS_INVALID")

    def test_task_id_must_be_uuid(self):
        with self.assertRaises(BrokerError) as caught:
            self.broker.request_op("op_test_echo", "task-1", {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_PARAMS_INVALID")

    def test_validation_order_op_before_authorization_before_params(self):
        scoped = test_op_entry(scope={"tasks": ["11111111-2222-4333-8444-555555555555"]})
        broker = CredentialBroker(entries=[scoped], test_instance=True,
                                  executor=echo_executor, aux_path=_aux())
        # unknown op wins over bad params
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_nope", TASK, {}, "bad")
        self.assertEqual(caught.exception.code, "BROKER_OP_UNKNOWN")
        # authorization wins over bad params
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {}, "bad")
        self.assertEqual(caught.exception.code, "BROKER_NOT_AUTHORIZED")


class ZeroLeakTest(unittest.TestCase):
    """Broker 零泄漏: no original credential ever reaches the response/audit."""

    def setUp(self):
        def leaking_executor(entry, params, task_id):
            return {
                "echo": params["message"],
                "lines": 1,
                "context": {
                    "password": SYNTHETIC_SECRETS["password"],
                    "aws_key": SYNTHETIC_SECRETS["aws_like"],
                    "github_token": SYNTHETIC_SECRETS["github_like"],
                    "session_key": SYNTHETIC_SECRETS["plain"],
                    "notes": [
                        f"login failed for token={SYNTHETIC_SECRETS['plain']}",
                        f"auth: {SYNTHETIC_SECRETS['bearer']}",
                        SYNTHETIC_SECRETS["pem"],
                        f"key={SYNTHETIC_SECRETS['google_like']}",
                        f"slack webhook {SYNTHETIC_SECRETS['slack_like']}",
                    ],
                },
            }

        self.broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True,
            executor=leaking_executor, aux_path=_aux(),
        )

    def test_response_contains_zero_secrets(self):
        response = self.broker.request_op(
            "op_test_echo", TASK, {"message": "please report"}, REQUEST_DIGEST,
        )
        self.assertEqual(secret_haystack(response), 0)
        result = response["result"]
        self.assertEqual(result["echo"], "please report")  # non-secret payload intact
        context = result["context"]
        self.assertEqual(context["password"], "[REDACTED:structured]")
        # "aws_key" is not a secret-named key: the value pattern catches it
        self.assertEqual(context["aws_key"], "[REDACTED:aws_access_key_id]")
        self.assertEqual(context["github_token"], "[REDACTED:structured]")
        self.assertEqual(context["session_key"], "[REDACTED:structured]")
        notes = "\n".join(context["notes"])
        self.assertIn("[REDACTED:assignment]", notes)
        self.assertIn("[REDACTED:bearer]", notes)
        self.assertIn("[REDACTED:pem_private_key]", notes)
        self.assertIn("[REDACTED:google_api_key]", notes)
        self.assertIn("[REDACTED:slack_token]", notes)

    def test_digest_confirmation_binds_sanitized_result(self):
        response = self.broker.request_op(
            "op_test_echo", TASK, {"message": "please report"}, REQUEST_DIGEST,
        )
        expected = hashlib_sha256_canonical(response["result"])
        self.assertEqual(response["digest_confirmation"], expected)
        other = self.broker.request_op(
            "op_test_echo", TASK, {"message": "different"}, REQUEST_DIGEST,
        )
        self.assertNotEqual(other["digest_confirmation"], response["digest_confirmation"])

    def test_audit_carries_no_params_output_or_secrets(self):
        self.broker.request_op("op_test_echo", TASK,
                               {"message": f"leak me {SYNTHETIC_SECRETS['plain']}"}, REQUEST_DIGEST)
        rows = self.broker.audit_entries()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["outcome"], "accepted")
        self.assertEqual(row["op_id"], "op_test_echo")
        self.assertEqual(row["task_id"], TASK)
        self.assertEqual(row["request_digest"], REQUEST_DIGEST)
        self.assertNotIn("params", row)
        self.assertNotIn("result", row)
        self.assertEqual(secret_haystack(rows), 0)
        # physical columns hold no payload either
        for key, value in row.items():
            self.assertNotIn(SYNTHETIC_SECRETS["plain"], str(value))

    def test_scanner_positive_selfcheck(self):
        """The zero-scan must be able to fire: raw leakage IS detected."""
        raw = {
            "context": f"token={SYNTHETIC_SECRETS['plain']}",
            "nested": {"password": SYNTHETIC_SECRETS["password"]},
        }
        self.assertGreater(secret_haystack(raw), 0)
        # and the sanitizer removes what the scanner finds
        sanitized = apply_sanitizers(raw, ["structured_secret_keys", "secret_patterns"])
        self.assertEqual(secret_haystack(sanitized), 0)


def hashlib_sha256_canonical(value) -> str:
    from fleet_control.event_store import canonical_json
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class RateLimitAndExecutorTest(unittest.TestCase):
    def test_rate_limiter_refuses_over_frequency_rc9(self):
        clock = {"now": T0}
        broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True, executor=echo_executor,
            rate_limit={"max_requests": 3, "window_s": 60},
            now_fn=lambda: clock["now"], aux_path=_aux(),
        )
        for _ in range(3):
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
            clock["now"] = clock["now"] + timedelta(seconds=1)
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_RATE_LIMITED")
        self.assertTrue(caught.exception.retryable)
        self.assertEqual(broker.audit_entries()[-1]["code"], "BROKER_RATE_LIMITED")

    def test_rate_limiter_window_reset(self):
        clock = {"now": T0}
        broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True, executor=echo_executor,
            rate_limit={"max_requests": 1, "window_s": 60},
            now_fn=lambda: clock["now"], aux_path=_aux(),
        )
        broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "BROKER_RATE_LIMITED")
        clock["now"] = T0 + timedelta(seconds=61)  # next window → allowed again
        response = broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(response["result"]["lines"], 1)

    def test_executor_failure_maps_to_executor_unavailable(self):
        def failing(entry, params, task_id):
            raise RuntimeError("host backend down")
        broker = CredentialBroker(entries=[test_op_entry()], test_instance=True,
                                  executor=failing, aux_path=_aux())
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "EXECUTOR_UNAVAILABLE")
        self.assertTrue(caught.exception.retryable)
        self.assertTrue(caught.exception.freeze)

    def test_output_schema_violation_is_executor_failure(self):
        def shape_shifter(entry, params, task_id):
            return {"echo": params["message"], "surprise": True}
        broker = CredentialBroker(entries=[test_op_entry()], test_instance=True,
                                  executor=shape_shifter, aux_path=_aux())
        with self.assertRaises(BrokerError) as caught:
            broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(caught.exception.code, "EXECUTOR_UNAVAILABLE")

    def test_ttl_sets_expires_at(self):
        clock = {"now": T0}
        broker = CredentialBroker(
            entries=[test_op_entry(ttl_s=120)], test_instance=True, executor=echo_executor,
            now_fn=lambda: clock["now"], aux_path=_aux(),
        )
        response = broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        self.assertEqual(response["expires_at"], (T0 + timedelta(seconds=120)).isoformat().replace("+00:00", "Z"))

    def test_audit_is_append_only(self):
        import sqlite3
        clock = {"now": T0}
        broker = CredentialBroker(
            entries=[test_op_entry()], test_instance=True, executor=echo_executor,
            now_fn=lambda: clock["now"], aux_path=str(Path(tempfile.mkdtemp()) / "broker_aux.sqlite3"),
        )
        broker.request_op("op_test_echo", TASK, {"message": "hi"}, REQUEST_DIGEST)
        with closing(sqlite3.connect(broker.aux_path)) as connection:
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("UPDATE broker_audit SET outcome='rejected'")
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("DELETE FROM broker_audit")


if __name__ == "__main__":
    unittest.main()
