"""S2-P4 Exec Gateway tests (§C-04 / §C-08 / §C-14).

Covers: registry loading five steps + RC9 version binding; the frozen
six-step pre-validation sequence with precedence; the N06 stale-generation
flow (with its healthy-generation control leg); the N22 path-escape matrix
(with both control legs); the CAS write guard; 先拒后执行 zero-spawn
assertions (no process derivation on rejection); argv plans (no shell);
the EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED outcome mapping incl. the v1.0.1
truncation rule; and the append-only exec audit.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "packages" / "fleet_control"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fleet_control.exec_gateway import (  # noqa: E402
    ExecGatewayError,
    LimitPolicy,
    default_dryrun_registry,
    enforce_output_limit,
    error_object,
    load_tool_registry,
    map_run_outcome,
)
from p4_fixture import ExecWorld, no_spawn  # noqa: E402

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
MIB = 1024 * 1024


class RegistryLoadingTest(unittest.TestCase):
    def test_default_registry_loads_and_pins_digest(self):
        first = load_tool_registry(default_dryrun_registry())
        second = load_tool_registry(default_dryrun_registry())
        self.assertEqual(first.version, "fleet.tools.dryrun.v1")
        self.assertEqual(first.tool_names, ["file_edit_local", "git_read", "lint", "test_run"])
        self.assertEqual(first.digest, second.digest)
        self.assertEqual(len(first.digest), 64)

    def test_same_version_changed_content_rejected(self):
        ledger: dict[str, str] = {}
        load_tool_registry(default_dryrun_registry(), digest_ledger=ledger)
        tampered = default_dryrun_registry()
        tampered[0]["allowed_path_scope"] = ["docs"]  # same version, changed content
        with self.assertRaises(ExecGatewayError) as caught:
            load_tool_registry(tampered, digest_ledger=ledger)
        self.assertEqual(caught.exception.code, "EXEC_ARGS_INVALID")
        self.assertIn("bump the registry_version", str(caught.exception))

    def test_new_version_same_shape_accepted(self):
        ledger: dict[str, str] = {}
        load_tool_registry(default_dryrun_registry(), digest_ledger=ledger)
        bumped = default_dryrun_registry()
        for entry in bumped:
            entry["registry_version"] = "fleet.tools.dryrun.v2"
        loaded = load_tool_registry(bumped, digest_ledger=ledger)
        self.assertEqual(loaded.version, "fleet.tools.dryrun.v2")

    def test_mixed_version_snapshot_rejected(self):
        entries = default_dryrun_registry()
        entries[2]["registry_version"] = "fleet.tools.dryrun.v2"
        with self.assertRaises(ExecGatewayError) as caught:
            load_tool_registry(entries)
        self.assertEqual(caught.exception.code, "EXEC_ARGS_INVALID")
        self.assertIn("单一版本不变量", str(caught.exception))

    def test_duplicate_tool_name_rejected(self):
        entries = default_dryrun_registry()
        entries.append(copy.deepcopy(entries[0]))
        with self.assertRaises(ExecGatewayError) as caught:
            load_tool_registry(entries)
        self.assertEqual(caught.exception.code, "EXEC_TOOL_UNKNOWN")

    def test_paramfield_cross_field_violations_rejected(self):
        base_tool = {
            "tool": "probe_tool",
            "exec_mode": "argv",
            "registry_version": "fleet.tools.probe.v1",
            "param_schema": {},
            "allowed_path_scope": ["."],
            "net_default": "none",
            "produces": ["stdout"],
        }
        cases = [
            ("integer without maximum", {"n": {"type": "integer", "minimum": 1, "required": True}}),
            ("integer min>max", {"n": {"type": "integer", "minimum": 5, "maximum": 1, "required": True}}),
            ("integer with max_length", {"n": {"type": "integer", "minimum": 1, "maximum": 2,
                                               "max_length": 4, "required": True}}),
            ("enum without enum_values", {"e": {"type": "enum", "required": True}}),
            ("enum with duplicate values", {"e": {"type": "enum", "enum_values": ["a", "a"], "required": True}}),
            ("enum with bounds", {"e": {"type": "enum", "enum_values": ["a"], "minimum": 1, "required": True}}),
            ("text without max_length", {"t": {"type": "text", "required": True}}),
            ("text max_length too big", {"t": {"type": "text", "max_length": 262145, "required": True}}),
            ("path with numeric bounds", {"p": {"type": "path", "minimum": 1, "required": True}}),
            ("path with enum_values", {"p": {"type": "path", "enum_values": ["a"], "required": True}}),
            ("boolean with max_length", {"b": {"type": "boolean", "max_length": 2, "required": True}}),
            ("unknown param type", {"x": {"type": "blob", "required": True}}),
            ("unknown field key", {"x": {"type": "boolean", "default": 1, "required": True}}),
            ("required not boolean", {"x": {"type": "boolean", "required": "yes"}}),
            ("text outside file_edit_local.content", {"t": {"type": "text", "max_length": 8, "required": True}}),
            ("empty enum_values", {"e": {"type": "enum", "enum_values": [], "required": True}}),
        ]
        for label, param_schema in cases:
            with self.subTest(case=label):
                tool = copy.deepcopy(base_tool)
                tool["param_schema"] = param_schema
                with self.assertRaises(ExecGatewayError) as caught:
                    load_tool_registry([tool])
                self.assertIn(caught.exception.code, ("EXEC_ARGS_INVALID", "EXEC_TOOL_UNKNOWN"))

    def test_entry_shape_violations_rejected(self):
        entries = default_dryrun_registry()
        entries[0]["surprise"] = 1  # unknown top-level field
        with self.assertRaises(ExecGatewayError):
            load_tool_registry(entries)
        entries = default_dryrun_registry()
        del entries[1]["produces"]
        with self.assertRaises(ExecGatewayError):
            load_tool_registry(entries)
        with self.assertRaises(ExecGatewayError):
            load_tool_registry([])


class SixStepValidationTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.world = ExecWorld(self._tmp.name)
        self.handle = self.world.drive_running_real()

    def expect_rejection(self, spec, code, subcode=None):
        with no_spawn():
            with self.assertRaises(ExecGatewayError) as caught:
                self.world.gateway.exec_spec(spec)
        self.assertEqual(caught.exception.code, code)
        if subcode is not None:
            self.assertEqual(caught.exception.subcode, subcode)
        rows = self.world.gateway.audit_entries()
        self.assertEqual(rows[-1]["outcome"], "rejected")
        self.assertEqual(rows[-1]["code"], code)
        self.assertEqual(rows[-1]["spawned"], 0)
        return caught.exception

    # ── step 0: request shape ────────────────────────────────────────────

    def test_step0_malformed_spec_rejected(self):
        spec = self.world.spec(self.handle)
        for mutate, label in (
            (lambda s: s.update(unexpected_field=1), "extra field"),
            (lambda s: s.pop("net"), "missing field"),
            (lambda s: s.update(spec_version="fleet.exec.v2"), "wrong version"),
            (lambda s: s.update(session_id="not-a-uuid"), "bad session uuid"),
            (lambda s: s.update(timeout_ms=500), "below timeout floor"),
            (lambda s: s.update(limits={"max_pids": 0, "max_memory_mb": 64, "max_output_bytes": 1024}), "bad limits"),
        ):
            with self.subTest(case=label):
                broken = self.world.spec(self.handle)
                mutate(broken)
                self.expect_rejection(broken, "EXEC_ARGS_INVALID")

    # ── step 1: tool resolution ──────────────────────────────────────────

    def test_step1_unknown_tool_and_pattern(self):
        self.expect_rejection(self.world.spec(self.handle, tool="rm_rf"), "EXEC_TOOL_UNKNOWN", "TOOL_UNREGISTERED")
        self.expect_rejection(self.world.spec(self.handle, tool="Git_Read"), "EXEC_TOOL_UNKNOWN",
                              "TOOL_NAME_INVALID")
        self.expect_rejection(self.world.spec(self.handle, tool="a" * 65), "EXEC_TOOL_UNKNOWN",
                              "TOOL_NAME_INVALID")

    def test_step1_policy_execution_version_mismatch_intercepts(self):
        import tempfile
        with tempfile.TemporaryDirectory() as other:
            world = ExecWorld(other, policy_registry_version="fleet.tools.dryrun.v2")
            handle = world.drive_running_real()
            with no_spawn():
                with self.assertRaises(ExecGatewayError) as caught:
                    world.gateway.exec_spec(world.spec(handle))
            self.assertEqual(caught.exception.code, "EXEC_TOOL_UNKNOWN")
            self.assertEqual(caught.exception.subcode, "REGISTRY_VERSION_MISMATCH")
            self.assertEqual(world.gateway.audit_entries()[-1]["spawned"], 0)

    # ── step 2: args per param_schema ────────────────────────────────────

    def test_step2_args_matrix(self):
        cases = [
            ({"op": "status", "surprise": 1}, "ARG_UNKNOWN_FIELD"),
            ({}, "ARG_REQUIRED_MISSING"),  # git_read.op required
            ({"op": "status", "max_count": "10"}, "ARG_VALUE_INVALID"),  # integer as string
            ({"op": "status", "max_count": 1.5}, "ARG_VALUE_INVALID"),  # integer as float
            ({"op": "status", "max_count": True}, "ARG_VALUE_INVALID"),  # boolean is not integer
            ({"op": "status", "max_count": 0}, "ARG_VALUE_INVALID"),  # below minimum
            ({"op": "status", "max_count": 101}, "ARG_VALUE_INVALID"),  # above maximum
            ({"op": "log", "ref": "HEAD"}, "ARG_VALUE_INVALID"),  # ref must be a 40-hex sha
            ({"op": "log", "ref": "A" * 40}, "ARG_VALUE_INVALID"),  # uppercase sha refused
            ({"op": "status", "path": 3}, "ARG_VALUE_INVALID"),
        ]
        for args, subcode in cases:
            with self.subTest(args=args):
                self.expect_rejection(self.world.spec(self.handle, args=args), "EXEC_ARGS_INVALID", subcode)

    def test_step2_required_missing_for_lint(self):
        self.expect_rejection(self.world.spec(self.handle, tool="lint", args={}),
                              "EXEC_ARGS_INVALID", "ARG_REQUIRED_MISSING")

    def test_step2_boolean_and_enum_types(self):
        self.expect_rejection(self.world.spec(self.handle, tool="test_run",
                                              args={"suite": "baseline", "verbose": "yes"}),
                              "EXEC_ARGS_INVALID", "ARG_VALUE_INVALID")
        self.expect_rejection(self.world.spec(self.handle, tool="test_run", args={"suite": "everything"}),
                              "EXEC_ARGS_INVALID", "ARG_VALUE_INVALID")
        result = self.world.gateway.exec_spec(self.world.spec(
            self.handle, tool="test_run", args={"suite": "baseline", "verbose": True},
        ))
        self.assertEqual(result["status"], "ok")

    # ── step 3: session binding / fencing (N06) ──────────────────────────

    def test_n06_stale_generation_rejected_before_any_spawn(self):
        handle = self.handle
        # healthy control leg first: gen1 spec passes under dry-run
        result = self.world.gateway.exec_spec(self.world.spec(handle))
        self.assertEqual(result["lease_generation"], 1)
        # takeover advances the generation: gen1 → gen2 (five steps)
        from p2_fixture import RecordingSupervisor
        self.world.leases.takeover(
            handle["task_id"], handle["workspace_id"],
            successor_session_id=handle["session_id"],  # re-bind to same session for the flow
            supervisor=RecordingSupervisor(),
            evidence_collector=self.world.workspaces.collect_evidence_bundle,
            at=self.world.at(),
        )
        stale = self.world.spec(handle)  # still fence_generation=1
        self.expect_rejection(stale, "EXEC_FENCE_STALE", "FENCE_GENERATION_MISMATCH")
        # control leg: the same ExecSpec at the current generation passes
        fresh = self.world.spec(handle, fence_generation=2)
        with no_spawn():
            ok = self.world.gateway.exec_spec(fresh)
        self.assertEqual(ok["lease_generation"], 2)
        self.assertEqual(ok["spawned"], 0)

    def test_n06_subcode_not_misreported_as_perm_family(self):
        # no lease at all → still the FENCE family, never PERM_*
        stranger = self.world.spec(self.handle, session_id=str(__import__("uuid").uuid4()))
        self.expect_rejection(stranger, "EXEC_FENCE_STALE", "FENCE_NO_LEASE")

    def test_step3_frozen_workspace_rejects_everything(self):
        handle = self.handle
        self.world.workspaces.freeze(handle["workspace_id"], reason="integrity hold", at=self.world.at())
        self.expect_rejection(self.world.spec(handle), "PERM_RESOURCE", "WORKSPACE_QUARANTINED")

    def test_step3_malformed_fence_generation(self):
        self.expect_rejection(self.world.spec(self.handle, fence_generation=0),
                              "EXEC_FENCE_STALE", "FENCE_GENERATION_INVALID")
        self.expect_rejection(self.world.spec(self.handle, fence_generation="1"),
                              "EXEC_FENCE_STALE", "FENCE_GENERATION_INVALID")

    # ── step 4: paths (N22) ──────────────────────────────────────────────

    def test_n22_path_escape_matrix(self):
        import os
        handle = self.handle
        wt = Path(handle["worktree"])
        os.symlink("/etc", wt / "ln_link")
        os.symlink("../../outside", wt / "esc_link")
        os.symlink("docs", wt / "inner_link")  # inside-workspace alias (control leg target)
        (wt / "docs").mkdir(exist_ok=True)
        digest = EMPTY_SHA256
        base_args = {"file": "ln_link/passwd", "mode": "create",
                     "expected_prev_digest": digest, "content": "x"}
        cases = [
            ({"file": "ln_link/passwd"}, "SYMLINK_ESCAPE"),
            ({"file": "esc_link/x"}, "SYMLINK_ESCAPE"),
            ({"file": "/etc/passwd"}, "ABSOLUTE_PATH"),
            ({"file": "docs/../../outside.txt"}, "DOTDOT_COMPONENT"),
            ({"file": ""}, "EMPTY_PATH"),
        ]
        for overrides, subcode in cases:
            with self.subTest(file=overrides["file"]):
                args = {**base_args, **overrides}
                self.expect_rejection(self.world.spec(handle, tool="file_edit_local", args=args),
                                      "EXEC_PATH_ESCAPE", subcode)

    def test_n22_control_legs_pass(self):
        handle = self.handle
        wt = Path(handle["worktree"])
        (wt / "docs").mkdir(exist_ok=True)
        (wt / "docs" / "x.txt").write_text("seed\n", encoding="utf-8")
        os_symlink = Path(wt, "inner_link")
        if not os_symlink.exists():
            import os
            os.symlink("docs", os_symlink)
        digest = hashlib.sha256(Path(wt, "docs", "x.txt").read_bytes()).hexdigest()
        # plain relative path
        ok = self.world.gateway.exec_spec(self.world.spec(
            handle, tool="file_edit_local",
            args={"file": "docs/x.txt", "mode": "append",
                  "expected_prev_digest": digest, "content": "more"},
        ))
        self.assertEqual(ok["cas"]["verified"], True)
        # internal symlink alias resolves inside the workspace
        ok2 = self.world.gateway.exec_spec(self.world.spec(
            handle, tool="file_edit_local",
            args={"file": "inner_link/x.txt", "mode": "append",
                  "expected_prev_digest": digest, "content": "more"},
        ))
        self.assertEqual(ok2["cas"]["verified"], True)

    def test_step4_cwd_must_be_the_leased_worktree(self):
        self.expect_rejection(self.world.spec(self.handle, cwd="/tmp"), "EXEC_PATH_ESCAPE",
                              "CWD_OUTSIDE_WORKSPACE")
        other_wt = self.world.spec(self.handle, cwd=str(Path(self.handle["worktree"]).parent))
        self.expect_rejection(other_wt, "EXEC_PATH_ESCAPE", "CWD_OUTSIDE_WORKSPACE")
        self.expect_rejection(self.world.spec(self.handle, cwd=""), "EXEC_PATH_ESCAPE", "CWD_INVALID")

    # ── step 5: env whitelist ────────────────────────────────────────────

    def test_step5_env_whitelist(self):
        self.expect_rejection(self.world.spec(self.handle, env={"PATH": "provided"}),
                              "PERM_ENV", "ENV_KEY_NOT_WHITELISTED")
        self.expect_rejection(self.world.spec(self.handle, env={"bad_key": "provided"}),
                              "PERM_ENV", "ENV_KEY_INVALID")
        self.expect_rejection(self.world.spec(self.handle, env={"HOME": "provided"}),
                              "PERM_ENV", "ENV_KEY_NOT_WHITELISTED")
        with no_spawn():
            ok = self.world.gateway.exec_spec(self.world.spec(self.handle))
        self.assertEqual(ok["status"], "ok")

    def test_step5_whitelisted_key_accepts_only_provided_marker(self):
        import tempfile
        with tempfile.TemporaryDirectory() as other:
            world = ExecWorld(other, env_whitelist=("PATH", "LANG"))
            handle = world.drive_running_real()
            with no_spawn():
                ok = world.gateway.exec_spec(world.spec(handle, env={"PATH": "provided", "LANG": "provided"}))
            self.assertEqual(ok["status"], "ok")
            with no_spawn():
                with self.assertRaises(ExecGatewayError) as caught:
                    world.gateway.exec_spec(world.spec(handle, env={"PATH": "/usr/bin:/bin"}))
            self.assertEqual(caught.exception.code, "PERM_ENV")
            self.assertEqual(caught.exception.subcode, "ENV_VALUE_NOT_PROVIDED")

    # ── step 6: limits + net ─────────────────────────────────────────────

    def test_step6_declared_limits_over_policy_rejected(self):
        spec = self.world.spec(self.handle)
        spec["limits"] = {"max_pids": 64, "max_memory_mb": 4096, "max_output_bytes": 65536}
        self.expect_rejection(spec, "EXEC_LIMIT_EXCEEDED", "MEMORY_OVER_POLICY")
        spec = self.world.spec(self.handle)
        spec["limits"] = {"max_pids": 65, "max_memory_mb": 512, "max_output_bytes": 65536}
        self.expect_rejection(spec, "EXEC_LIMIT_EXCEEDED", "PIDS_OVER_POLICY")
        spec = self.world.spec(self.handle)
        spec["limits"] = {"max_pids": 64, "max_memory_mb": 512, "max_output_bytes": 2 * MIB}
        self.expect_rejection(spec, "EXEC_LIMIT_EXCEEDED", "OUTPUT_OVER_POLICY")
        # beyond the ExecSpec schema ceiling is a malformed request, not a limit
        self.expect_rejection(self.world.spec(self.handle, timeout_ms=600001),
                              "EXEC_ARGS_INVALID", "TIMEOUT_SHAPE_INVALID")
        # within schema but beyond the policy window → the limit family
        import tempfile
        with tempfile.TemporaryDirectory() as other:
            world = ExecWorld(other, limits=LimitPolicy(timeout_max_ms=300000))
            handle = world.drive_running_real()
            with no_spawn():
                with self.assertRaises(ExecGatewayError) as caught:
                    world.gateway.exec_spec(world.spec(handle, timeout_ms=400000))
            self.assertEqual(caught.exception.code, "EXEC_LIMIT_EXCEEDED")
            self.assertEqual(caught.exception.subcode, "TIMEOUT_OVER_POLICY")
            self.assertEqual(world.gateway.audit_entries()[-1]["spawned"], 0)

    def test_step6_net_proxy_blocked_until_probe_p4(self):
        self.expect_rejection(self.world.spec(self.handle, net="proxy_allowlist"),
                              "PERM_CONDITION", "NET_PROXY_UNAVAILABLE")
        self.expect_rejection(self.world.spec(self.handle, net="direct"),
                              "EXEC_ARGS_INVALID", "NET_INVALID")

    def test_step6_proxy_enabled_flips_net_check(self):
        import tempfile
        with tempfile.TemporaryDirectory() as other:
            world = ExecWorld(other, proxy_enabled=True)
            handle = world.drive_running_real()
            with no_spawn():
                ok = world.gateway.exec_spec(world.spec(handle, net="proxy_allowlist"))
            self.assertEqual(ok["status"], "ok")

    # ── precedence: earlier steps win ────────────────────────────────────

    def test_frozen_order_earlier_step_wins(self):
        handle = self.handle
        # step1 before step2: unknown tool with also-bad args
        self.expect_rejection(self.world.spec(handle, tool="nope", args={"x": 1}),
                              "EXEC_TOOL_UNKNOWN", "TOOL_UNREGISTERED")
        # step2 before step3: bad args on a stale fence
        from p2_fixture import RecordingSupervisor
        self.world.leases.takeover(
            handle["task_id"], handle["workspace_id"],
            successor_session_id=handle["session_id"],
            supervisor=RecordingSupervisor(),
            evidence_collector=self.world.workspaces.collect_evidence_bundle,
            at=self.world.at(),
        )
        self.expect_rejection(self.world.spec(handle, args={}), "EXEC_ARGS_INVALID", "ARG_REQUIRED_MISSING")
        # step3 before step4: stale fence with also-escaping path
        spec = self.world.spec(handle, tool="lint", args={"target": "/etc/passwd"})
        self.expect_rejection(spec, "EXEC_FENCE_STALE", "FENCE_GENERATION_MISMATCH")
        # step4 before step5: escaping path with also-bad env
        fresh = self.world.spec(handle, tool="lint", args={"target": "/etc/passwd"},
                                env={"PATH": "provided"}, fence_generation=2)
        self.expect_rejection(fresh, "EXEC_PATH_ESCAPE", "ABSOLUTE_PATH")
        # step5 before step6: bad env with also-over-policy limits
        limits = self.world.spec(handle, env={"PATH": "/bin"}, fence_generation=2)
        limits["limits"] = {"max_pids": 9999, "max_memory_mb": 512, "max_output_bytes": 65536}
        self.expect_rejection(limits, "PERM_ENV", "ENV_KEY_NOT_WHITELISTED")


class CasGuardTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.world = ExecWorld(self._tmp.name)
        self.handle = self.world.drive_running_real()

    def test_cas_mismatch_rejects_and_writes_nothing(self):
        wt = Path(self.handle["worktree"])
        target = wt / "docs" / "card.md"
        target.parent.mkdir(exist_ok=True)
        target.write_text("current truth\n", encoding="utf-8")
        wrong = hashlib.sha256(b"stale view\n").hexdigest()
        spec = self.world.spec(self.handle, tool="file_edit_local", args={
            "file": "docs/card.md", "mode": "append",
            "expected_prev_digest": wrong, "content": "overwritten?",
        })
        with no_spawn():
            with self.assertRaises(ExecGatewayError) as caught:
                self.world.gateway.exec_spec(spec)
        self.assertEqual(caught.exception.code, "EXEC_ARGS_INVALID")
        self.assertEqual(caught.exception.subcode, "CAS_DIGEST_MISMATCH")
        self.assertEqual(target.read_text(encoding="utf-8"), "current truth\n")
        row = self.world.gateway.audit_entries()[-1]
        self.assertEqual(row["outcome"], "rejected")
        self.assertEqual(row["spawned"], 0)

    def test_cas_match_accepts_dry_run_and_writes_nothing(self):
        wt = Path(self.handle["worktree"])
        target = wt / "docs" / "card.md"
        target.parent.mkdir(exist_ok=True)
        target.write_text("current truth\n", encoding="utf-8")
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        spec = self.world.spec(self.handle, tool="file_edit_local", args={
            "file": "docs/card.md", "mode": "append",
            "expected_prev_digest": digest, "content": "appended line\n",
        })
        with no_spawn():
            result = self.world.gateway.exec_spec(spec)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["cas"], {
            "verified": True, "current_digest": digest, "mode": "append",
            "would_write_bytes": len("appended line\n"), "wrote": False,
        })
        self.assertEqual(target.read_text(encoding="utf-8"), "current truth\n")

    def test_cas_create_targets_empty_digest_for_missing_file(self):
        digest = hashlib.sha256(b"").hexdigest()
        spec = self.world.spec(self.handle, tool="file_edit_local", args={
            "file": "docs/new.md", "mode": "create",
            "expected_prev_digest": digest, "content": "first\n",
        })
        with no_spawn():
            result = self.world.gateway.exec_spec(spec)
        self.assertEqual(result["cas"]["verified"], True)
        self.assertFalse((Path(self.handle["worktree"]) / "docs" / "new.md").exists())


class ZeroSpawnAndArgvTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.world = ExecWorld(self._tmp.name)
        self.handle = self.world.drive_running_real()

    def test_accepted_dry_run_spawns_nothing_and_returns_argv_plan(self):
        for tool, args in (
            ("git_read", {"op": "log", "max_count": 5}),
            ("test_run", {"suite": "baseline", "verbose": True}),
            ("lint", {"target": "docs/x.md"}),
        ):
            with self.subTest(tool=tool):
                with no_spawn():
                    result = self.world.gateway.exec_spec(self.world.spec(self.handle, tool=tool, args=args))
                self.assertEqual(result["spawned"], 0)
                self.assertEqual(result["execution"], "dry_run")
                for token in result["argv"]:
                    self.assertIsInstance(token, str)
                    self.assertNotIn(";", token)
                    self.assertNotIn("|", token)
                    self.assertNotIn("&&", token)
                    self.assertNotIn("$(", token)
                    self.assertNotIn("`", token)
                    self.assertNotIn(">", token)

    def test_git_read_argv_shape(self):
        ref = "a" * 40
        result = self.world.gateway.exec_spec(self.world.spec(
            self.handle, args={"op": "log", "ref": ref, "path": "docs/x.md", "max_count": 3},
        ))
        self.assertEqual(result["argv"], ["git", "log", "--max-count=3", ref, "--", "docs/x.md"])

    def test_rejections_never_spawn_across_the_whole_matrix(self):
        rejections = [
            self.world.spec(self.handle, tool="nope"),
            self.world.spec(self.handle, args={}),
            self.world.spec(self.handle, session_id=str(__import__("uuid").uuid4())),
            self.world.spec(self.handle, cwd="/etc"),
            self.world.spec(self.handle, env={"PATH": "provided"}),
            self.world.spec(self.handle, net="proxy_allowlist"),
        ]
        limits = self.world.spec(self.handle)
        limits["limits"] = {"max_pids": 64, "max_memory_mb": 99999, "max_output_bytes": 65536}
        rejections.append(limits)
        for spec in rejections:
            with no_spawn():
                with self.assertRaises(ExecGatewayError):
                    self.world.gateway.exec_spec(spec)
        rows = self.world.gateway.audit_entries()
        self.assertEqual(len(rows), len(rejections))
        self.assertTrue(all(row["outcome"] == "rejected" and row["spawned"] == 0 for row in rows))

    def test_audit_is_append_only(self):
        import sqlite3
        from contextlib import closing
        self.world.gateway.exec_spec(self.world.spec(self.handle))
        with closing(sqlite3.connect(self.world.gateway.aux_path)) as connection:
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("UPDATE exec_audit SET outcome='rejected'")
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("DELETE FROM exec_audit")


class OutcomeMappingTest(unittest.TestCase):
    """EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED mapping (real-process legs: N17 [T4])."""

    def test_timeout_maps_to_retryable_exec_timeout(self):
        mapped = map_run_outcome({"status": "timeout", "output": b""}, declared_max_output_bytes=MIB)
        self.assertEqual(mapped["error"]["code"], "EXEC_TIMEOUT")
        self.assertTrue(mapped["error"]["retryable"])
        self.assertFalse(mapped["error"]["escalate"])
        self.assertEqual(mapped["status"], "timeout")

    def test_cgroup_limit_maps_to_exec_limit_exceeded(self):
        for limit in ("memory", "pids"):
            with self.subTest(limit=limit):
                mapped = map_run_outcome({"status": "limit_exceeded", "limit": limit},
                                         declared_max_output_bytes=MIB)
                self.assertEqual(mapped["error"]["code"], "EXEC_LIMIT_EXCEEDED")
                self.assertTrue(mapped["error"]["retryable"])
                self.assertEqual(mapped["error"]["detail"]["subcode"], f"CGROUP_{limit.upper()}")

    def test_over_output_truncated_per_v1_0_1_and_never_pass(self):
        declared = MIB
        produced = b"x" * (2 * MIB)
        mapped = map_run_outcome({"status": "ok", "output": produced}, declared_max_output_bytes=declared)
        self.assertEqual(mapped["status"], "limit_exceeded")
        self.assertEqual(mapped["error"]["code"], "EXEC_LIMIT_EXCEEDED")
        truncation = mapped["truncation"]
        self.assertEqual(truncation["declared"], declared)
        self.assertEqual(truncation["retained"], 64 * 1024)  # min(declared, 64 KiB)
        self.assertEqual(truncation["dropped"], 2 * MIB - 64 * 1024)
        self.assertEqual(len(mapped["output"]), truncation["retained"])
        self.assertIsNotNone(mapped["error"])  # 超限即失败,不得放行

    def test_output_within_limit_passes_through(self):
        mapped = map_run_outcome({"status": "ok", "output": b"fine"}, declared_max_output_bytes=MIB)
        self.assertEqual(mapped["status"], "ok")
        self.assertIsNone(mapped["error"])
        self.assertIsNone(mapped["truncation"])
        self.assertEqual(mapped["output"], b"fine")

    def test_enforce_output_limit_edge(self):
        self.assertEqual(enforce_output_limit(b"abc", 10)["status"], "ok")
        bounded = enforce_output_limit(b"a" * 100, 50)
        self.assertEqual(bounded["truncation"], {"declared": 50, "retained": 50, "dropped": 50})
        small_declared = enforce_output_limit(b"a" * 100, 10)
        self.assertEqual(small_declared["truncation"]["retained"], 10)  # min(declared, 64 KiB)

    def test_error_object_shape(self):
        exc = ExecGatewayError("EXEC_TIMEOUT", "took too long", retryable=True, subcode="NAMESPACE_TERMINATED")
        obj = error_object(exc, policy_version="fleet.policy.test", trace_id=None)
        self.assertEqual(obj["code"], "EXEC_TIMEOUT")
        self.assertTrue(obj["retryable"])
        self.assertFalse(obj["escalate"])
        self.assertEqual(obj["policy_version"], "fleet.policy.test")
        self.assertEqual(obj["detail"]["subcode"], "NAMESPACE_TERMINATED")


if __name__ == "__main__":
    unittest.main()
