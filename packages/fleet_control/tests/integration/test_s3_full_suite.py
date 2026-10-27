"""The FLEET-S3 full-suite index: 28/28 negative tests in one command.

Design: fleet-s3-test-design-v0.1.md §3 (28/28 coverage) + roadmap §9
(S3 exit conditions). Eleven of the twenty-eight designs were delivered as
S2 contract tests in ``packages/fleet_control/tests/`` (owned by their S2
packages; not copied — the S3 round runs them in place); the remaining
seventeen live in this directory. This module composes both sets into one
suite and asserts the mapping covers exactly N01–N28.

Run:
  .venv/bin/python -m unittest packages/fleet_control/tests/integration/test_s3_full_suite.py
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_TESTS = _HERE.parent
for _p in (str(_HERE), str(_TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# N-ID → module. S2-contract modules are loaded from the parent tests/
# directory by path (they stay where their S2 package shipped them).
S2_CONTRACT_MODULES: dict[str, str] = {
    "N11": "test_contract_n11_idempotency.py",
    "N12": "test_contract_n12_crash_injection.py",
    "N13": "test_contract_n13_windows_crash.py",
    "N14": "test_contract_n14_n23_repeat_delivery.py",
    "N15": "test_contract_n15_chain_tamper.py",
    "N19": "test_contract_n19_concurrency.py",
    "N23": "test_contract_n14_n23_repeat_delivery.py",
    "N23+": "test_contract_n13_windows_crash.py",
    "N24": "test_contract_n24_three_vectors.py",
    "N25": "test_contract_n25_single_aggregate.py",
    "N27": "test_contract_n27_metadata_tamper.py",
    "N28": "test_negative_subset_c10_c12.py",
}

INTEGRATION_MODULES: dict[str, str] = {
    "N01": "test_n01_trunk_write_protection.py",
    "N02": "test_n02_gate_missing.py",
    "N03": "test_n03_gate_dispositions.py",
    "N04": "test_n04_approval_variants.py",
    "N05": "test_n05_candidate_drift.py",
    "N06": "test_n06_exec_fence_stale.py",
    "N07": "test_n07_namespace_takeover.py",
    "N08": "test_n08_single_lease_holder.py",
    "N09": "test_n09_credential_isolation.py",
    "N10": "test_n10_egress_gate.py",
    "N16": "test_n16_fastlane_breakglass.py",
    "N17": "test_n17_resource_limits.py",
    "N18": "test_n18_dependency_failclosed.py",
    "N20": "test_n20_expiry_rebuild_race.py",
    "N21": "test_n21_policy_snapshot_race.py",
    "N22": "test_n22_symlink_escape.py",
    "N26": "test_n26_revert_channel.py",
}

COVERAGE = {nid.split("+")[0] for nid in list(S2_CONTRACT_MODULES) + list(INTEGRATION_MODULES)}
EXPECTED = {f"N{n:02d}" for n in range(1, 29)}


class S3SuiteIntegrityTest(unittest.TestCase):
    def test_mapping_covers_exactly_n01_to_n28(self):
        self.assertEqual(COVERAGE, EXPECTED,
                         "the S3 suite must map exactly FLEET-S3-N01..N28")

    def test_all_files_exist(self):
        for nid, filename in S2_CONTRACT_MODULES.items():
            self.assertTrue((_TESTS / filename).exists(), f"{nid}: {filename} missing")
        for nid, filename in INTEGRATION_MODULES.items():
            self.assertTrue((_HERE / filename).exists(), f"{nid}: {filename} missing")


def _load_by_path(filename: str) -> unittest.TestSuite:
    unique = "s3_index_" + filename[:-3]
    spec = importlib.util.spec_from_file_location(unique, _TESTS / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique] = module
    spec.loader.exec_module(module)
    return unittest.defaultTestLoader.loadTestsFromModule(module)


def load_tests(loader, tests, pattern):
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(S3SuiteIntegrityTest))
    seen = set()
    for nid, filename in sorted(S2_CONTRACT_MODULES.items()):
        if filename in seen:
            continue
        seen.add(filename)
        suite.addTests(_load_by_path(filename))
    for nid, filename in sorted(INTEGRATION_MODULES.items()):
        spec = importlib.util.spec_from_file_location("s3_index_int_" + filename[:-3],
                                                      _HERE / filename)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        suite.addTests(loader.loadTestsFromModule(module))
    return suite
