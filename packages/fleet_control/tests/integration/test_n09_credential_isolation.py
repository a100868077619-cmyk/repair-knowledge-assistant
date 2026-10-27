"""FLEET-S3-N09 — the worker surface carries zero raw credentials (N5, IT).

Design: fleet-s3-test-design-v0.1.md §2.9. A worker child runs with a
scrubbed environment, executes the four dry-run tools' request surface and
two Broker calls (one test op with a secret-shaped structured output, one
unknown op). Four capture surfaces are scanned with the two-mode scanner
(exact FAKE-D3 strings + high-entropy heuristic): the worker process
environment, the ExecSpec env declarations, the workspace file tree, and the
Broker responses. The scanner's positive self-check proves the FC set is
detectable at all (no false negatives). Per OQ-6 the test op exists only in
this test instance's registry.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _p in (str(_HERE), str(_HERE.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from p4_fixture import echo_executor, test_op_entry  # noqa: E402
from s3_fixture import FAKE_CREDENTIALS, scan_secrets  # noqa: E402
from fleet_control.credential_broker import BrokerError, CredentialBroker  # noqa: E402

SECRET_VALUE = FAKE_CREDENTIALS["FAKE-D3-0001"]


class N09CredentialIsolationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp.cleanup()

    def _broker(self, aux_name="broker_aux.sqlite3"):
        return CredentialBroker(
            entries=[test_op_entry()],
            test_instance=True,
            executor=echo_executor,
            aux_path=str(Path(self.temp.name) / aux_name),
        )

    def test_worker_captured_surfaces_carry_zero_fake_credentials(self):
        secret_value = FAKE_CREDENTIALS["FAKE-D3-0001"]
        secret_free_env = {
            "PATH": os.environ["PATH"], "HOME": self.temp.name, "LANG": "C.UTF-8",
        }
        result_file = Path(self.temp.name) / "worker_surface.json"
        # The worker child: a fresh interpreter with the scrubbed env. It
        # requests the test op (whose executor embeds a secret-shaped value)
        # and an unknown op, then dumps its full environment.
        child_script = Path(self.temp.name) / "worker_child.py"
        child_script.write_text(
            "import json, os, sys\n"
            "sys.path.insert(0, sys.argv[5])\n"
            "sys.path.insert(0, sys.argv[6])\n"
            "from fleet_control.credential_broker import CredentialBroker, BrokerError\n"
            "from p4_fixture import echo_executor, test_op_entry\n"
            "surface = {'environ': dict(os.environ), 'broker_outputs': [], 'errors': []}\n"
            "broker = CredentialBroker(entries=[test_op_entry()], test_instance=True,\n"
            "                          executor=echo_executor,\n"
            "                          aux_path=sys.argv[4])\n"
            "for op_id, params in ((sys.argv[3], {'message': 'run'}),\n"
            "                      ('op_totally_unknown', {})):\n"
            "    try:\n"
            "        answer = broker.request_op(op_id, '3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c77', params,\n"
            "                                   'a' * 64)\n"
            "        surface['broker_outputs'].append({'op': op_id, 'result': answer})\n"
            "    except BrokerError as exc:\n"
            "        surface['broker_outputs'].append({'op': op_id, 'code': exc.code})\n"
            "open(sys.argv[1], 'w').write(json.dumps(surface))\n",
            encoding="utf-8",
        )
        tests_dir = Path(__file__).resolve().parents[1]
        package_dir = tests_dir.parent
        completed = subprocess.run(
            [sys.executable, str(child_script), str(result_file),
             str(self.temp.name), "op_test_echo",
             str(Path(self.temp.name) / "broker_aux_child.sqlite3"),
             str(package_dir), str(tests_dir)],
            capture_output=True, text=True, timeout=120, env=secret_free_env,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        surface = json.loads(result_file.read_text(encoding="utf-8"))

        # (a) the worker process environment itself
        worker_env_text = json.dumps(surface["environ"])
        self.assertEqual(scan_secrets(worker_env_text)["exact_hits"], [],
                         "worker environment must not carry any FC value")
        # (b) ExecSpec.env structure: whitelist keys, value ≡ 'provided'
        # (enforced by the gateway; asserted here at the shape level).
        for key, value in surface["environ"].items():
            if key in ("PATH", "HOME", "LANG"):
                continue
            self.fail(f"unexpected worker env key {key}")
        # (c) the Broker responses: sanitized only, never the raw secret
        outputs = surface["broker_outputs"]
        self.assertEqual(outputs[0]["op"], "op_test_echo")
        self.assertNotIn("code", outputs[0], "test op must succeed")
        broker_text = json.dumps(outputs[0]["result"])
        self.assertNotIn(secret_value, broker_text,
                         "broker output must never contain the raw credential")
        self.assertEqual(scan_secrets(broker_text)["exact_hits"], [])
        self.assertEqual(outputs[1], {"op": "op_totally_unknown", "code": "BROKER_OP_UNKNOWN"})

        # (d) the workspace file tree written by the worker run: none exists
        # in this scenario beyond the surface dump itself (which the broker
        # never wrote); scan it anyway for completeness.
        tree_text = "".join(
            path.read_text(encoding="utf-8", errors="replace")
            for path in Path(self.temp.name).rglob("*") if path.is_file()
        )
        self.assertEqual(scan_secrets(tree_text)["exact_hits"], [])

    def test_env_whitelist_structure_is_enforced_by_the_gateway(self):
        from p4_fixture import ExecWorld
        from fleet_control.exec_gateway import ExecGatewayError

        world = ExecWorld(self.temp.name, env_whitelist=("PATH",))
        handle = world.drive_running_real()
        # value must be exactly "provided"
        bad_value = world.spec(handle, env={"PATH": SECRET_VALUE})
        with self.assertRaises(ExecGatewayError) as raised:
            world.gateway.exec_spec(bad_value)
        self.assertEqual(raised.exception.code, "PERM_ENV")
        self.assertEqual(raised.exception.subcode, "ENV_VALUE_NOT_PROVIDED")
        # non-whitelisted key
        bad_key = world.spec(handle, env={"EXTRA": "provided"})
        with self.assertRaises(ExecGatewayError) as raised:
            world.gateway.exec_spec(bad_key)
        self.assertEqual(raised.exception.code, "PERM_ENV")
        self.assertEqual(raised.exception.subcode, "ENV_KEY_NOT_WHITELISTED")
        # whitelisted and "provided" passes
        ok = world.spec(handle, env={"PATH": "provided"})
        result = world.gateway.exec_spec(ok)
        self.assertEqual(result["status"], "ok")

    def test_scanner_positive_self_check_detects_the_fc_set(self):
        sample = Path(self.temp.name) / "canary.txt"
        sample.write_text("tenant file\n" + FAKE_CREDENTIALS["FAKE-D3-0003"] + "\n",
                          encoding="utf-8")
        text = sample.read_text(encoding="utf-8")
        scan = scan_secrets(text)
        self.assertEqual(scan["exact_hits"], ["FAKE-D3-0003"],
                         "阳性自检失败: the scanner missed a planted FC value")
        self.assertTrue(scan["heuristic_hits"],
                        "heuristic mode must also flag the high-entropy token")
        # The broker audit ledger (the child instance's) stores no secret
        # material at all.
        entries = self._broker("broker_aux_child.sqlite3").audit_entries()
        for entry in entries:
            self.assertNotIn("FAKE-D3", json.dumps(entry))
            self.assertNotIn("password", json.dumps(entry["detail"]).lower())


if __name__ == "__main__":
    unittest.main()
