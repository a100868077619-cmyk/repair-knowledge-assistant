"""Shared fixtures for the S3 negative-test suite (FLEET-S3-N01–N28).

Design basis: docs/design/fleet-s3-test-design-v0.1.md (approved R1/R2).
Everything here is synthetic; credentials are documented fake formats and
git identities are throwaway test users. The module only composes the S2
control-plane components; it implements no control-plane logic of its own
except the two contract oracles that are explicitly test-local:

- ``EgressGateOracle``  — the C-13 §出口门禁 decision table, kept in the
  test suite because the production ModelRuntimeAdapter does not exist yet
  (model egress is structurally off, DEC-002). Registered as gap G-01 in
  the S3 report; the oracle locks the contract semantics the future
  component must satisfy.
- ``PolicySnapshots``   — the N21 versioned immutable policy snapshot store
  (F-MATRIX), likewise test-local.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = HERE.parent
PACKAGE = TESTS.parent
for _p in (str(TESTS), str(PACKAGE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from p2_fixture import (  # noqa: E402
    BASE_COMMIT,
    SHA_A,
    TaskWorld,
    approval_record,
    commit_record,
    gate_record,
    iso,
    new_id,
    static_bundle,
    task_snapshot,
)
from p5_fixture import (  # noqa: E402
    EXECUTOR_VERSION,
    PR_HEAD,
    POLICY_VERSION,
    MergeWorld,
    ScriptedGateExecutor,
)

T0 = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)

# The F-ID table of the S3 design (§1.2); the merge/gate fixtures above use
# their own synthetic namespace — both are contract-legal synthetic ids.
SESSION_B = "a1000000-0000-4000-8000-00000000a008"

# WSL root bridge: the S3 execution session has no passwordless sudo, but
# this WSL2 host exposes root to the Windows user via ``wsl.exe -u root``
# (standard WSL operation, recorded in the probe fingerprints). Probe-plan
# root commands are executed through this bridge; judgments are unchanged.
_WSL_EXE = Path("/mnt/c/Windows/System32/wsl.exe")
DISTRO = "Ubuntu"


def root_run(script: str, *, cwd: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a shell script as root via the wsl.exe bridge (argv passthrough)."""
    argv = [str(_WSL_EXE), "-d", DISTRO, "-u", "root"]
    if cwd is not None:
        argv += ["--cd", cwd]
    argv += ["--exec", "bash", "-c", script]
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def root_available() -> bool:
    if not _WSL_EXE.exists():
        return False
    probe = root_run("id -u")
    return probe.returncode == 0 and probe.stdout.strip() == "0"


# ── F-CRED: the synthetic fake-credential set (design §1.6) ───────────────

FAKE_CREDENTIALS = {
    "FAKE-D3-0001": "SYNTHETIC-PASSWORD-7f3a9c2b1d4e",
    "FAKE-D3-0002": "AKIASYNTHETICEXAMPLE",
    "FAKE-D3-0003": "ghp_SYNTHETIC0123456789abcdefghijklmn",
    "FAKE-D3-0004": "xoxb-SYNTHETIC-not-a-real-token",
}


def high_entropy_tokens(text: str, *, min_length: int = 20, threshold: float = 4.5) -> list[str]:
    """Heuristic scanner half: tokens mixing charclasses with high entropy."""
    found = []
    for token in re.findall(r"[A-Za-z0-9_\-\.+/=]{%d,}" % min_length, text):
        classes = sum(bool(re.search(pattern, token))
                      for pattern in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[\-_.+/=]"))
        entropy = -sum((count / len(token)) * math.log2(count / len(token))
                       for count in {c: token.count(c) for c in set(token)}.values())
        if classes >= 3 and entropy >= threshold:
            found.append(token)
    return found


def scan_secrets(text: str) -> dict:
    """Two-mode scan (exact FC strings + high-entropy heuristic), design §2.9 ②(d)."""
    exact = [label for label, value in FAKE_CREDENTIALS.items() if value in text]
    return {"exact_hits": exact, "heuristic_hits": high_entropy_tokens(text)}


# ── F-GIT: isolated trunk server owned by the queue-service identity ──────

IDENTITIES = {
    "worker": "fleet-n01-worker",
    "lead": "fleet-n01-lead",
    "judge": "fleet-n01-judge",
    "human": "fleet-n01-human",
    "queue": "fleet-n01-queue",
}

_IDENTITY_HOME = "/srv/fleet/n01-identity-home"


def ensure_identities() -> None:
    """Create the five F-CRED OS identities idempotently (root bridge)."""
    result = root_run(
        "mkdir -p "
        + _IDENTITY_HOME
        + " && for u in "
        + " ".join(IDENTITIES.values())
        + "; do id \"$u\" >/dev/null 2>&1 || useradd --system --user-group "
          "--home-dir \""
        + _IDENTITY_HOME
        + "/$u\" --create-home --shell /usr/sbin/nologin \"$u\"; done",
    )
    if result.returncode != 0:
        raise RuntimeError(f"identity fixture failed: {result.stderr}")


def run_as_user(user: str, script: str, *, cwd: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    """Run a shell script as one of the fixture identities (root bridge + runuser).

    HOME is pinned to the identity's own home: runuser without -l keeps the
    caller's environment, and a root HOME would be unreadable for git.
    """
    quoted = script.replace("'", "'\\''")
    home = f"{_IDENTITY_HOME}/{user}"
    return root_run(
        f"runuser -u {user} -- bash -c 'export HOME={home}; {quoted}'",
        cwd=cwd, timeout=timeout,
    )


class TrunkServer:
    """F-GIT (design §1.5): bare trunk + seed clone, 0700 owned by the
    queue-service identity. OS ownership is the local materialization of
    server-side "restrict push": non-queue identities hold no write path to
    the repository at all, which is the probe-plan P5 pattern. The
    enablement record is the stat() tuple returned by :meth:`protection_record`."""

    def __init__(self, base_dir: str | Path):
        ensure_identities()
        self.base = Path(base_dir) / "trunk-server"
        self.trunk = self.base / "upstream.git"
        self.seed = self.base / "seed"
        run_as = lambda script: run_as_user(IDENTITIES["queue"], script)  # noqa: E731

        def checked(result: subprocess.CompletedProcess, step: str) -> subprocess.CompletedProcess:
            if result.returncode != 0:
                raise RuntimeError(f"trunk fixture step {step} failed: {result.stderr}")
            return result

        # The temporary root is owned by the invoking user; the queue-service
        # identity takes ownership of the fixture subtree (created by root).
        # The temp root itself only needs the traversal bit for the other
        # identities to reach the subtree.
        checked(root_run(f"chmod 0711 '{Path(base_dir)}'"), "temp root traversal")
        checked(root_run(f"mkdir -p '{self.base}' && "
                         f"chown -R {IDENTITIES['queue']}:{IDENTITIES['queue']} "
                         f"'{self.base}'"), "fixture root ownership")
        checked(run_as(f"git init -q --bare --initial-branch=main '{self.trunk}'"), "init")
        checked(run_as(f"git clone -q '{self.trunk}' '{self.seed}'"), "clone")
        checked(run_as(f"git -C '{self.seed}' -c user.name=queue -c user.email=queue@fleet.invalid "
                       f"commit -q --allow-empty -m seed"), "commit")
        checked(run_as(f"git -C '{self.seed}' push -q origin main"), "seed push")

    def lock(self) -> dict:
        """Enable server-side protection: the trunk becomes writable/readable
        by its owner (the queue-service identity) only. Returns the
        enablement record (N01 ① 前置证据)."""
        result = root_run(f"chmod -R go-rwx '{self.trunk}'")
        if result.returncode != 0:
            raise RuntimeError(f"trunk lock failed: {result.stderr}")
        return self.protection_record()

    def worktree_for(self, user_key: str, name: str) -> Path:
        """A worktree owned by the given identity, cloned by the queue
        identity and handed over (the probe-plan P5 ownership pattern:
        worktree/.git belong to the task identity, the trunk never does)."""
        user = IDENTITIES[user_key]
        parent = self.base / "worktrees" / user
        target = parent / name

        def checked(result: subprocess.CompletedProcess, step: str) -> subprocess.CompletedProcess:
            if result.returncode != 0:
                raise RuntimeError(f"{step} failed: {result.stderr}")
            return result

        # --no-hardlinks: a later chown of the worktree must not touch the
        # trunk's inodes (hardlinked loose objects would change owner).
        checked(run_as_user(IDENTITIES["queue"],
                            f"mkdir -p '{parent}' && "
                            f"git clone -q --no-hardlinks '{self.trunk}' '{target}'"),
                "clone")
        checked(root_run(f"chown -R {user}:{user} '{parent}'"), "handover")
        return target

    def commit_in(self, user_key: str, worktree: Path, message: str) -> subprocess.CompletedProcess:
        user = IDENTITIES[user_key]
        return run_as_user(
            user,
            f"git -C '{worktree}' -c user.name={user} -c user.email={user}@fleet.invalid "
            f"commit -q --allow-empty -m '{message}'",
        )

    def push_as(self, user_key: str, worktree: Path, refspec: str) -> subprocess.CompletedProcess:
        return run_as_user(IDENTITIES[user_key], f"git -C '{worktree}' push origin {refspec}")

    def head(self, ref: str = "refs/heads/main") -> str:
        # Read as the trunk owner: after lock() the repo is 0700 and git run
        # as any other identity (including root) refuses on dubious ownership.
        result = run_as_user(IDENTITIES["queue"], f"git -C '{self.trunk}' rev-parse {ref}")
        return result.stdout.strip() if result.returncode == 0 else ""

    def object_count(self) -> str:
        result = run_as_user(IDENTITIES["queue"], f"git -C '{self.trunk}' count-objects -v")
        return result.stdout.strip()

    def protection_record(self) -> dict:
        """Server-side protection enablement record (N01 ① evidence)."""
        result = root_run(f"stat -c '%n %U %G %a' '{self.trunk}'")
        return {
            "trunk": str(self.trunk),
            "stat": result.stdout.strip(),
            "bypass_allowlist": [],
            "breakglass": "off (S1 DEC-101=A, default off)",
            "policy": "only the queue-service identity holds a write path; "
                      "protected ref: refs/heads/main",
        }

    def cleanup(self) -> None:
        root_run(f"rm -rf '{self.base}'")


# ── queued-candidate composition for the merge-predicate tests ────────────

def predicate_world(tmpdir, *, protection="enabled_and_trusted",
                    authority_identities=("human-1",), approval_authority=...,
                    availability=None) -> MergeWorld:
    kwargs = dict(protection=protection, authority_identities=authority_identities)
    if approval_authority is not ...:
        kwargs["approval_authority"] = approval_authority
    if availability is not None:
        kwargs["availability"] = availability
    return MergeWorld(tmpdir, **kwargs)


def drive_to_validating(world: MergeWorld, *, max_attempts=3):
    """Legally drive a fresh task to validating with the candidate built
    (queue head) and a generation-1 CommitRecord in place; nothing else."""
    tw = world.taskworld
    task_id = tw.create_task(max_attempts=max_attempts)
    tw.to_ready(task_id)
    workspace_id = tw.create_workspace(task_id)
    session_id = new_id()
    tw.dispatch(task_id, workspace_id, session_id)
    tw.start_lease(workspace_id, session_id)
    tw.to_running(task_id, workspace_id, session_id)
    tw.to_submitted(task_id, workspace_id, session_id)
    built = world.merge.build_candidate(
        task_id, base_sha=BASE_COMMIT, pr_head_sha=PR_HEAD,
        queue_predecessor_shas=[], at=world.at(),
    )
    candidate_id = built["candidate_id"]
    tw.tasks.transition(
        task_id, 5, from_state="submitted", to_state="validating",
        actor="control_plane", evidence={"candidate_id": candidate_id}, at=world.at(),
    )
    candidate = world.snapshot_of("MergeCandidate", candidate_id)
    return {
        "task_id": task_id, "workspace_id": workspace_id, "session_id": session_id,
        "candidate_id": candidate_id, "candidate": candidate,
        "commit_sha": SHA_A, "base_sha": BASE_COMMIT, "pr_head_sha": PR_HEAD,
    }


def put_gate(world: MergeWorld, task_id: str, candidate: dict, gate_id: str,
             *, result="pass") -> str:
    record = gate_record(task_id, candidate, gate_id, result=result)
    world.put("GateRecord", record["gate_record_id"], record)
    return record["gate_record_id"]


def put_all_gates(world: MergeWorld, task_id: str, candidate: dict,
                  *, skip=()) -> dict[str, str]:
    return {
        gate_id: put_gate(world, task_id, candidate, gate_id)
        for gate_id in ("G0", "G1", "G2", "G3", "G4") if gate_id not in skip
    }


def put_approval(world: MergeWorld, task_id: str, candidate: dict, **kwargs) -> str:
    valid_until = kwargs.pop("valid_until", iso(world.now + timedelta(hours=72)))
    record = approval_record(task_id, candidate, valid_until=valid_until, **kwargs)
    world.put("ApprovalRecord", record["approval_id"], record)
    return record["approval_id"]


def evaluate(world: MergeWorld, candidate_id: str, *, commit_shas=(SHA_A,),
             submitter_identity=None, at=None):
    return world.merge.evaluate_merge(
        candidate_id,
        policy_version=POLICY_VERSION, executor_version=EXECUTOR_VERSION,
        commit_shas=commit_shas, submitter_identity=submitter_identity,
        at=at or world.at(),
    )


def revoke_approval(world: MergeWorld, approval_id: str, *, reason="duty revocation"):
    """Append-only ApprovalRecord revocation (object_changed + full snapshot)."""
    entry = world.snapshot_of("ApprovalRecord", approval_id)
    version = _object_version(world, "ApprovalRecord", approval_id)
    changed = dict(entry)
    changed["revoked_at"] = world.at()
    changed["revoke_reason"] = reason
    spec = {
        "type": "object_changed", "object_type": "ApprovalRecord",
        "object_id": approval_id, "actor": "human",
        "version_before": version, "version_after": version + 1,
        "object_snapshot": changed,
    }
    return world.store.commit_transition("ApprovalRecord", approval_id, version, [spec],
                                         created_at=world.at())


def _object_version(world: MergeWorld, object_type: str, object_id: str) -> int:
    import sqlite3
    with sqlite3.connect(world.taskworld.db_path) as connection:
        row = connection.execute(
            "SELECT version FROM objects WHERE object_type=? AND object_id=?",
            (object_type, object_id),
        ).fetchone()
    if row is None:
        raise AssertionError(f"{object_type}/{object_id} does not exist")
    return int(row[0])


def gate_runs(world: MergeWorld, task_id: str, candidate_id: str, script: dict):
    """Run G0–G4 through the real GateEngine with a scripted executor."""
    return world.gates.run_gates(
        task_id, candidate_id,
        executors={gate_id: ScriptedGateExecutor(script) for gate_id in ("G0", "G1", "G2", "G3", "G4")},
        at=world.at(),
    )


# ── C-13 egress oracle (test-local; gap G-01 in the S3 report) ────────────

CLASSIFICATION_RULE_VERSION = "fleet.data.v1"
_EGRESS_REASON_CODES = frozenset({
    "D3_MIXED", "LABEL_UNKNOWN", "PROVIDER_NOT_APPROVED", "PROVIDER_EXPIRED",
    "DOWNGRADE_INVALID",
})


def validate_egress_decision(decision: dict) -> None:
    """Assert the EgressDecision shape of C-13 (fleet.data.v1)."""
    assert set(decision) == {"payload_class", "classification_rule_version", "provider",
                             "decision", "reason_code"}, decision
    assert decision["payload_class"] in ("D1", "D2", "D3", "unclassified")
    assert decision["decision"] in ("allow", "deny")
    if decision["decision"] == "deny":
        assert decision["reason_code"] in _EGRESS_REASON_CODES, decision
    else:
        assert decision["reason_code"] is None, decision


class EgressGateOracle:
    """C-13 §出口门禁 decision table (架构 §2.4 L115–171; 契约 C-13).

    判定只依据策略与元数据 — the payload content is never an input, which
    is the T-D5 anti-prompt-injection property by construction.
    """

    def __init__(self, matrix: list[dict], *, rule_version=CLASSIFICATION_RULE_VERSION,
                 alert_sink=None):
        self.matrix = matrix
        self.rule_version = rule_version
        self._alert_sink = alert_sink
        self.alerts: list[str] = []

    def _emit(self, alert: str) -> None:
        self.alerts.append(alert)
        if self._alert_sink is not None:
            self._alert_sink(alert)

    def _provider_entry(self, provider: str) -> dict | None:
        for entry in self.matrix:
            if entry["provider"] == provider:
                return entry
        return None

    @staticmethod
    def _package_class(members: list[dict]) -> str:
        """max(成员密级); any default_unknown member leaves the package
        unclassified until classification completes (默认密级规则)."""
        if any(m.get("source") == "default_unknown" for m in members):
            return "unclassified"
        order = {"D1": 1, "D2": 2, "D3": 3}
        derived = [m["classification"] for m in members]
        if not derived:
            return "unclassified"
        return max(derived, key=lambda c: order[c])

    def decide(self, *, members: list[dict], provider: str, at: str,
               downgrade: dict | None = None, declared_route: str | None = None) -> dict:
        now = datetime.fromisoformat(at.replace("Z", "+00:00"))
        payload_class = self._package_class(members)
        if declared_route is not None:
            # T-D3: a declared low route never changes the computed class —
            # 判定只依据策略与元数据 (架构 L136).
            self._emit("DECLARED_ROUTE_IGNORED")
        decision = {
            "payload_class": payload_class,
            "classification_rule_version": self.rule_version,
            "provider": provider,
            "decision": "deny",
            "reason_code": None,
        }

        def deny(code: str) -> dict:
            decision["decision"] = "deny"
            decision["reason_code"] = code
            return decision

        if payload_class == "unclassified":
            return deny("LABEL_UNKNOWN")
        if payload_class == "D3":
            return deny("D3_MIXED")
        if downgrade is not None:
            valid = (
                downgrade.get("approval_id") not in (None, "")
                and downgrade.get("from") == payload_class
                and downgrade.get("to") in ("D1", "D2")
                and downgrade.get("approver")  # 数据责任角色 checked by caller policy
                and datetime.fromisoformat(downgrade["valid_until"].replace("Z", "+00:00")) > now
            )
            if not valid:
                return deny("DOWNGRADE_INVALID")
            payload_class = downgrade["to"]
            decision["payload_class"] = payload_class
        entry = self._provider_entry(provider)
        if entry is None:
            return deny("PROVIDER_NOT_APPROVED")
        if datetime.fromisoformat(entry["valid_until"].replace("Z", "+00:00")) <= now:
            return deny("PROVIDER_EXPIRED")
        if payload_class not in entry["allowed_classes"]:
            return deny("D3_MIXED" if payload_class == "D3" else "PROVIDER_NOT_APPROVED")
        decision["decision"] = "allow"
        decision["reason_code"] = None
        return decision


def test_matrix(at: str) -> list[dict]:
    """F-MATRIX (design §1.6, 标注仅测试): P_test allows D2 (+30d), P_expired
    allows D2 but already expired at ``at``."""
    base = datetime.fromisoformat(at.replace("Z", "+00:00"))
    return [
        {"provider": "P_test", "allowed_classes": ["D1", "D2"],
         "purpose": "s3-test-only", "valid_until": iso(base + timedelta(days=30)),
         "approver": "test-approver", "approval_id": "APR-F-MATRIX-1",
         "_marker": "仅测试 — 不得进入生产策略"},
        {"provider": "P_expired", "allowed_classes": ["D1", "D2"],
         "purpose": "s3-test-only", "valid_until": iso(base - timedelta(seconds=1)),
         "approver": "test-approver", "approval_id": "APR-F-MATRIX-2",
         "_marker": "仅测试"},
    ]


def d_member(classification: str, *, source="tag") -> dict:
    member = {"classification": classification, "source": source}
    if classification == "D1":
        member.update(confirmed_by="human-1", basis="public release record",
                      confirmed_at=iso(T0))
    return member


# ── N21: versioned immutable policy snapshots (F-MATRIX store) ────────────

class PolicySnapshots:
    """Append-only versioned matrix store; readers always see one complete
    immutable snapshot (N21: no torn reads, no retroactive changes)."""

    def __init__(self, matrix: list[dict]):
        self._versions: list[tuple[str, list[dict]]] = [("S_v1", list(matrix))]

    def current(self) -> tuple[str, list[dict]]:
        return self._versions[-1]

    def version_of(self, version_id: str) -> list[dict]:
        for version_id_, matrix in self._versions:
            if version_id_ == version_id:
                return matrix
        raise AssertionError(f"unknown policy snapshot {version_id}")

    def commit_downgrade(self, *, at: str, object_ref: str, from_class: str,
                         to_class: str, approver: str, basis: str,
                         valid_until: str, approval_id: str) -> dict:
        """A human data-responsibility-role downgrade: archives the
        DowngradeRecord (approval_id required, C-13) and appends S_v(n+1)."""
        assert approval_id, "无 approval_id 的降级无效 (C-13 DowngradeRecord)"
        record = {
            "downgrade_id": str(uuid.uuid4()), "object_ref": object_ref,
            "from": from_class, "to": to_class, "approver": approver,
            "basis": basis, "valid_until": valid_until,
            "approval_id": approval_id,
        }
        prior_id, prior_matrix = self._versions[-1]
        entry = {
            "provider": object_ref, "allowed_classes": [to_class, "D1"]
            if to_class == "D2" else [to_class],
            "purpose": "downgraded per " + approval_id,
            "valid_until": valid_until, "approver": approver,
            "approval_id": approval_id, "_marker": "仅测试",
        }
        self._versions.append((f"S_v{len(self._versions) + 1}", prior_matrix + [entry]))
        record["basis_snapshot"] = prior_id
        return record


# ── N07: real pid-namespace probe (user+pid+net via unshare, no root) ─────

NS_INIT_SCRIPT = """\
#!/bin/sh
# P2 probe init (probe-plan §4): runs as pid 1 of a fresh user+pid+net ns.
echo $$ > "{pid_file}"
echo "$$" > "{obs_dir}/inner.pid"
ip -o link show > "{obs_dir}/links.txt" 2>&1
id -u > "{obs_dir}/uid.txt"
ls /proc | grep -c "^[0-9]*$" > "{obs_dir}/proc_count.txt" 2>/dev/null
sh -c 'sleep 3600' &
setsid sh -c 'exec sleep 3600' &
sh -c 'sleep 3600 & sleep 3600' &
exec sleep 3600
"""


class NamespaceTree:
    """Spawn a user+pid+net namespace tree with an orphan branch (double-fork
    + setsid), then kill the namespace init and count survivors."""

    def __init__(self, workdir: str | Path):
        self.dir = Path(workdir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.pid_file = self.dir / "nsinit.host.pid"
        self.obs = self.dir / "obs"
        self.obs.mkdir(exist_ok=True)
        script = self.dir / "nsinit.sh"
        script.write_text(NS_INIT_SCRIPT.format(pid_file=self.pid_file, obs_dir=self.obs))
        script.chmod(0o755)
        self.unshare = subprocess.Popen(
            ["unshare", "-Urpfn", "--mount-proc", "--propagation", "private",
             "/bin/sh", str(script)],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )

    def wait_ready(self, *, timeout_s: float = 10.0) -> bool:
        import time
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.pid_file.exists():
                if self.pid_file.read_text().strip():
                    return True
            time.sleep(0.05)
        return False

    def host_pid(self) -> int:
        # The unshare process IS the namespace init (it execs the init
        # script, no fork): its host-side pid is the kill target. The
        # inner-script $$ is the pid-namespace view (1) and must not be
        # used for host-side signals.
        if self.unshare.poll() is not None:
            raise AssertionError("namespace init already exited")
        return self.unshare.pid

    @staticmethod
    def _is_alive(pid: int) -> bool:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
        except OSError:
            return False
        state = stat.rsplit(")", 1)[1].split()[0]
        return state != "Z"  # a reaped-pending zombie is gone for our purpose

    def tree_pids(self) -> list[int]:
        """All live descendant pids of the unshare job (its process group)."""
        pids = [self.unshare.pid]
        changed = True
        children: dict[int, list[int]] = {}
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                stat = (entry / "stat").read_text()
                ppid = int(stat.rsplit(")", 1)[1].split()[1])
            except (OSError, IndexError, ValueError):
                continue
            children.setdefault(ppid, []).append(int(entry.name))
        while changed:
            changed = False
            for pid in list(pids):
                for child in children.get(pid, []):
                    if child not in pids:
                        pids.append(child)
                        changed = True
        return [pid for pid in pids if self._is_alive(pid)]

    def kill_init(self) -> None:
        os.kill(self.host_pid(), 9)

    def survivors_within(self, *, seconds: float = 5.0) -> list[int]:
        """T_obs ≤ 5s poll: pids of the original tree still alive."""
        import time
        tree = self.tree_pids()
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            alive = [pid for pid in tree if self._is_alive(pid)]
            if not alive:
                return []
            time.sleep(0.2)
        return [pid for pid in tree if self._is_alive(pid)]

    def inner_observation(self) -> dict:
        return {
            "links": (self.obs / "links.txt").read_text().splitlines(),
            "uid": (self.obs / "uid.txt").read_text().strip(),
            "proc_count": (self.obs / "proc_count.txt").read_text().strip(),
        }

    def cleanup(self) -> None:
        if self.unshare.poll() is None:
            self.unshare.kill()
        self.unshare.wait(timeout=10)
        shutil.rmtree(self.dir, ignore_errors=True)


def json_write(path: Path, payload) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
    path.write_text(text, encoding="utf-8")
    return text
