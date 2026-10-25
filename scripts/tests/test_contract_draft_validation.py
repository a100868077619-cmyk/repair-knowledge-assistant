from __future__ import annotations

import json
import tempfile
import copy
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from contract_draft_validation import (  # noqa: E402
    CLASSIFICATION_BASIS_TYPES,
    PROCESSING_SCOPE_FIELDS,
    RIGHTS_STATUSES,
    SOURCE_TYPE_PRIORITY,
    VEHICLE_POWERTRAIN_FIELDS,
    VEHICLE_REQUIRED_FIELDS,
    assess_source_authority,
    assess_source_rights_use,
    assess_vehicle_context,
    validate_draft_examples,
    validate_draft_schema_markers,
)


AS_OF = datetime(2026, 10, 22, 12, 0, tzinfo=timezone.utc)
VALID_UNTIL = "2027-01-01T00:00:00Z"


def vehicle_context() -> dict:
    return json.loads(
        (ROOT / "docs/contracts/vehicle-applicability-candidate.synthetic.test.json").read_text(
            encoding="utf-8"
        )
    )

def rights_record() -> dict:
    return json.loads(
        (ROOT / "docs/contracts/source-rights-candidate.synthetic.test.json").read_text(
            encoding="utf-8"
        )
    )

def authority_record() -> dict:
    return json.loads(
        (ROOT / "docs/contracts/source-authority-candidate.synthetic.test.json").read_text(
            encoding="utf-8"
        )
    )

CONTRACT_FILES = (
    "vehicle-applicability-contract-draft.example.json",
    "source-rights-contract-draft.example.json",
    "source-authority-contract-draft.example.json",
    "vehicle-applicability.schema.draft.json",
    "source-rights.schema.draft.json",
    "source-authority.schema.draft.json",
)


def copy_contracts(root: Path) -> Path:
    contract_dir = root / "docs/contracts"
    contract_dir.mkdir(parents=True)
    for name in CONTRACT_FILES:
        source = ROOT / "docs/contracts" / name
        (contract_dir / name).write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
    return contract_dir

class DraftExampleGuardTest(unittest.TestCase):
    def test_checked_in_examples_remain_unapproved_and_non_runtime(self) -> None:
        self.assertEqual(validate_draft_examples(), [])

    def test_draft_schemas_remain_disabled_and_aligned_with_candidate_rules(self) -> None:
        self.assertEqual(validate_draft_schema_markers(), [])

    def test_schema_guard_detects_missing_rights_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                source = ROOT / "docs/contracts" / name
                target = contract_dir / name
                value = json.loads(source.read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    value["$defs"]["rightsStatus"]["enum"].remove("approved")
                target.write_text(json.dumps(value), encoding="utf-8")
            self.assertIn("rights_schema_status_enum_mismatch", validate_draft_schema_markers(root))

    def test_schema_guard_detects_missing_fail_closed_rights_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                source = ROOT / "docs/contracts" / name
                target = contract_dir / name
                value = json.loads(source.read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    value["allOf"].pop(1)
                target.write_text(json.dumps(value), encoding="utf-8")
            self.assertIn("rights_schema_cross_field_guard_count_mismatch", validate_draft_schema_markers(root))

    def test_schema_guard_rejects_unknown_allowed_use_enum(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    value["$defs"]["allowedUse"]["enum"].append("unreviewed_use")
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            self.assertIn(
                "rights_schema_allowed_uses_drift_from_candidate_checker",
                validate_draft_schema_markers(root),
            )

    def test_schema_guard_rejects_unknown_processing_scope_field(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    value["properties"]["processing_scope"]["properties"]["unreviewed_operation"] = {
                        "type": ["boolean", "null"]
                    }
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            self.assertIn(
                "rights_schema_processing_scope_field_drift_from_candidate_checker",
                validate_draft_schema_markers(root),
            )

    def test_schema_guard_rejects_broken_nonapproved_review_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    value["allOf"][1]["if"]["properties"]["review"]["properties"]["status"]["not"]["const"] = "pending_review"
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            self.assertIn(
                "rights_schema_nonapproved_review_gate_missing",
                validate_draft_schema_markers(root),
            )

    def test_schema_guard_rejects_weakened_approved_review_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                if name == "source-rights.schema.draft.json":
                    del value["allOf"][0]["then"]["properties"]["review"]["properties"]["reviewed_at"]["format"]
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            self.assertIn(
                "rights_schema_approved_review_evidence_invalid:reviewed_at",
                validate_draft_schema_markers(root),
            )

    def test_schema_guard_requires_explicit_scope_territory_and_use_for_approved_review(self) -> None:
        cases = (
            (
                "storage_regions",
                lambda schema: schema["allOf"][0]["then"]["properties"]["processing_scope"]["properties"]["storage_regions"].update(minItems=0),
                "rights_schema_approved_storage_regions_must_be_nonempty",
            ),
            (
                "territories",
                lambda schema: schema["allOf"][0]["then"]["properties"]["license_basis"]["properties"]["territories"].update(minItems=0),
                "rights_schema_approved_territories_must_be_nonempty",
            ),
            (
                "allowed_uses",
                lambda schema: schema["allOf"][0]["then"]["properties"]["allowed_uses"].update(minItems=0),
                "rights_schema_approved_allowed_uses_must_be_nonempty",
            ),
        )
        for label, mutate, expected_error in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                contract_dir = root / "docs/contracts"
                contract_dir.mkdir(parents=True)
                for name in (
                    "vehicle-applicability-contract-draft.example.json",
                    "source-rights-contract-draft.example.json",
                    "vehicle-applicability.schema.draft.json",
                    "source-rights.schema.draft.json",
                ):
                    value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                    if name == "source-rights.schema.draft.json":
                        mutate(value)
                    (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
                self.assertIn(expected_error, validate_draft_schema_markers(root))

    def test_vehicle_schema_guard_detects_evidence_status_enum_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                if name == "vehicle-applicability.schema.draft.json":
                    value["$defs"]["vehicleEvidenceStatus"]["enum"].remove("conflict")
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            self.assertIn(
                "vehicle_schema_evidence_status_enum_mismatch",
                validate_draft_schema_markers(root),
            )

    def test_vehicle_schema_guard_detects_source_metadata_and_timestamp_drift(self) -> None:
        cases = (
            (
                "source_metadata",
                lambda schema: schema["$defs"]["fieldEvidence"]["properties"]["source_version"].pop("pattern"),
                "vehicle_schema_source_metadata_must_be_nonempty_text",
            ),
            (
                "timestamp_format",
                lambda schema: schema["$defs"]["fieldEvidence"]["properties"]["observed_at"].update(format="date"),
                "vehicle_schema_evidence_timestamp_format_mismatch",
            ),
        )
        for label, mutate, expected_error in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                contract_dir = root / "docs/contracts"
                contract_dir.mkdir(parents=True)
                for name in (
                    "vehicle-applicability-contract-draft.example.json",
                    "source-rights-contract-draft.example.json",
                    "vehicle-applicability.schema.draft.json",
                    "source-rights.schema.draft.json",
                ):
                    value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                    if name == "vehicle-applicability.schema.draft.json":
                        mutate(value)
                    (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
                self.assertIn(expected_error, validate_draft_schema_markers(root))

    def test_vehicle_schema_guard_detects_vin_boundary_drift(self) -> None:
        cases = (
            (
                "raw_vin",
                lambda schema: schema["properties"]["vin_handling"]["properties"]["raw_vin_in_knowledge_service"].update(const=True),
                "vehicle_schema_raw_vin_must_remain_disabled",
            ),
            (
                "missing_guard",
                lambda schema: schema["allOf"].pop(),
                "vehicle_schema_vin_provenance_guard_count_mismatch",
            ),
            (
                "weakened_pair",
                lambda schema: schema["allOf"][0]["then"]["properties"]["vin_handling"]["required"].clear(),
                "vehicle_schema_vin_provenance_pair_mismatch",
            ),
        )
        for label, mutate, expected_error in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                contract_dir = root / "docs/contracts"
                contract_dir.mkdir(parents=True)
                for name in (
                    "vehicle-applicability-contract-draft.example.json",
                    "source-rights-contract-draft.example.json",
                    "vehicle-applicability.schema.draft.json",
                    "source-rights.schema.draft.json",
                ):
                    value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                    if name == "vehicle-applicability.schema.draft.json":
                        mutate(value)
                    (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
                self.assertIn(expected_error, validate_draft_schema_markers(root))

    def test_vehicle_schema_guard_detects_nested_object_and_array_shape_drift(self) -> None:
        cases = (
            (
                "catalog_required",
                lambda schema: schema["properties"]["catalog"]["required"].remove("market"),
                "vehicle_schema_catalog_shape_mismatch",
            ),
            (
                "options_item_type",
                lambda schema: schema["properties"]["vehicle"]["properties"]["options"]["items"].update(type="number"),
                "vehicle_schema_options_items_mismatch",
            ),
            (
                "evidence_item_reference",
                lambda schema: schema["properties"]["field_evidence"].update(items={"type": "string"}),
                "vehicle_schema_evidence_array_shape_mismatch",
            ),
            (
                "vehicle_required",
                lambda schema: schema["properties"]["vehicle"]["required"].remove("trim"),
                "vehicle_schema_nested_vehicle_shape_mismatch",
            ),
            (
                "evidence_required",
                lambda schema: schema["$defs"]["fieldEvidence"]["required"].remove("source_version"),
                "vehicle_schema_evidence_object_shape_mismatch",
            ),
            (
                "conflict_item_reference",
                lambda schema: schema["properties"]["conflicts"].update(items={"type": "string"}),
                "vehicle_schema_conflict_array_shape_mismatch",
            ),
        )
        for label, mutate, expected_error in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                contract_dir = root / "docs/contracts"
                contract_dir.mkdir(parents=True)
                for name in (
                    "vehicle-applicability-contract-draft.example.json",
                    "source-rights-contract-draft.example.json",
                    "vehicle-applicability.schema.draft.json",
                    "source-rights.schema.draft.json",
                ):
                    value = json.loads((ROOT / "docs/contracts" / name).read_text(encoding="utf-8"))
                    if name == "vehicle-applicability.schema.draft.json":
                        mutate(value)
                    (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
                self.assertIn(expected_error, validate_draft_schema_markers(root))

    def test_vehicle_schema_guard_detects_evidence_and_conflict_enum_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            for name in (
                "vehicle-applicability-contract-draft.example.json",
                "source-rights-contract-draft.example.json",
                "vehicle-applicability.schema.draft.json",
                "source-rights.schema.draft.json",
            ):
                source = ROOT / "docs/contracts" / name
                value = json.loads(source.read_text(encoding="utf-8"))
                if name == "vehicle-applicability.schema.draft.json":
                    value["$defs"]["fieldEvidence"]["properties"]["field"]["enum"].remove("trim")
                    value["$defs"]["fieldConflict"]["properties"]["field"]["enum"].remove("trim")
                (contract_dir / name).write_text(json.dumps(value), encoding="utf-8")
            errors = validate_draft_schema_markers(root)
            self.assertIn("vehicle_schema_evidence_enum_mismatch", errors)
            self.assertIn("vehicle_schema_conflict_enum_mismatch", errors)

    def test_guard_detects_a_fabricated_allowed_use_in_example(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = root / "docs/contracts"
            contract_dir.mkdir(parents=True)
            vehicle_source = ROOT / "docs/contracts/vehicle-applicability-contract-draft.example.json"
            rights_source = ROOT / "docs/contracts/source-rights-contract-draft.example.json"
            (contract_dir / vehicle_source.name).write_text(vehicle_source.read_text(encoding="utf-8"), encoding="utf-8")
            rights = json.loads(rights_source.read_text(encoding="utf-8"))
            rights["allowed_uses"] = ["resale"]
            (contract_dir / rights_source.name).write_text(json.dumps(rights), encoding="utf-8")
            self.assertIn("rights_example_allowed_uses_must_be_empty", validate_draft_examples(root))

    def test_guard_detects_a_fabricated_source_classification_in_authority_example(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            authority = json.loads(
                (contract_dir / "source-authority-contract-draft.example.json").read_text(encoding="utf-8")
            )
            authority["source_type"] = "oem_repair_manual"
            authority["source_priority"] = 1
            (contract_dir / "source-authority-contract-draft.example.json").write_text(
                json.dumps(authority), encoding="utf-8"
            )
            errors = validate_draft_examples(root)
            self.assertIn("authority_example_must_not_classify_source_type", errors)
            self.assertIn("authority_example_must_not_assign_priority", errors)

    def test_authority_schema_guard_detects_source_type_enum_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            schema["$defs"]["sourceTypeEnum"]["enum"].remove("community_unverified")
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_source_type_enum_mismatch",
                validate_draft_schema_markers(root),
            )

    def test_authority_schema_guard_detects_classification_basis_enum_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            schema["$defs"]["classificationBasisTypeEnum"]["enum"].append("guessed_from_filename")
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_classification_basis_enum_mismatch",
                validate_draft_schema_markers(root),
            )

    def test_authority_schema_guard_detects_missing_type_priority_guard(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            schema["allOf"].pop()
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_guard_count_mismatch",
                validate_draft_schema_markers(root),
            )

    def test_authority_schema_guard_detects_weakened_approved_review_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            approved_then_review = schema["allOf"][0]["then"]["properties"]["review"]
            del approved_then_review["properties"]["decision_reference"]
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_approved_review_evidence_missing:decision_reference",
                validate_draft_schema_markers(root),
            )

    def test_authority_schema_guard_detects_nonapproved_classification_gate_removal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            del schema["allOf"][1]["then"]["properties"]["source_type"]
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_nonapproved_classification_gate_missing",
                validate_draft_schema_markers(root),
            )

    def test_authority_schema_guard_detects_priority_direction_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            contract_dir = copy_contracts(root)
            schema = json.loads(
                (contract_dir / "source-authority.schema.draft.json").read_text(encoding="utf-8")
            )
            schema["allOf"][2]["then"]["properties"]["source_priority"]["const"] = 5
            (contract_dir / "source-authority.schema.draft.json").write_text(
                json.dumps(schema), encoding="utf-8"
            )
            self.assertIn(
                "authority_schema_type_priority_guard_mismatch",
                validate_draft_schema_markers(root),
            )


class VehicleContextOfflineAssessmentTest(unittest.TestCase):
    def test_semantic_completeness_does_not_imply_schema_validity(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["unreviewed_override"] = True

        result = assess_vehicle_context(sample, as_of=AS_OF)

        # This checker assesses candidate semantics, not the full JSON Schema.
        # Ajv must independently reject this exact nested unknown-property case.
        self.assertTrue(result["candidate_identity_complete"])
        self.assertEqual(result["blockers"], [])
        self.assertFalse(result["production_use_allowed"])
        self.assertEqual(result["production_blocker"], "contract_not_approved")

    def test_nested_shape_and_semantic_errors_fail_closed_with_stable_blockers(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_year"] = {"unexpected": "synthetic"}
        sample["field_evidence"][0]["source_system"] = 17
        sample["field_evidence"][0]["observed_at"] = "not-a-date"
        sample["field_evidence"][0]["valid_until"] = ["not", "a", "timestamp"]
        sample["field_evidence"].append(None)
        sample["conflicts"] = [{}]

        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_value_mismatch:model_year", result["blockers"])
        self.assertIn("field_evidence_source_invalid:brand_id:source_system", result["blockers"])
        self.assertIn("field_evidence_observed_at_invalid:brand_id", result["blockers"])
        self.assertIn("field_evidence_valid_until_invalid:brand_id", result["blockers"])
        self.assertIn("field_evidence_entry_must_be_object", result["blockers"])
        self.assertIn("vehicle_field_conflicts_present", result["blockers"])
        self.assertEqual(result["blockers"], sorted(set(result["blockers"])))
        self.assertFalse(result["candidate_identity_complete"])
        self.assertFalse(result["production_use_allowed"])

    def test_field_evidence_container_wrong_type_fails_closed(self) -> None:
        sample = vehicle_context()
        sample["field_evidence"] = {"field": "brand_id"}
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_must_be_list", result["blockers"])
        self.assertIn("field_evidence_missing:brand_id", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])
        self.assertFalse(result["production_use_allowed"])

    def test_source_metadata_requires_nonempty_text_not_truthiness(self) -> None:
        invalid_values = {
            "source_system": 123,
            "source_record_id": ["synthetic-record"],
            "source_version": True,
        }
        for metadata_field, value in invalid_values.items():
            with self.subTest(metadata_field=metadata_field):
                sample = vehicle_context()
                evidence = sample["field_evidence"][0]
                field = evidence["field"]
                evidence[metadata_field] = value
                result = assess_vehicle_context(sample, as_of=AS_OF)
                self.assertIn(
                    f"field_evidence_source_invalid:{field}:{metadata_field}",
                    result["blockers"],
                )
                self.assertFalse(result["candidate_identity_complete"])
                self.assertFalse(result["production_use_allowed"])

    def test_missing_null_or_blank_source_metadata_remains_blocked(self) -> None:
        missing_values = {
            "source_system": None,
            "source_record_id": "",
            "source_version": "  ",
        }
        for metadata_field, value in missing_values.items():
            with self.subTest(metadata_field=metadata_field):
                sample = vehicle_context()
                evidence = sample["field_evidence"][0]
                field = evidence["field"]
                evidence[metadata_field] = value
                result = assess_vehicle_context(sample, as_of=AS_OF)
                self.assertIn(
                    f"field_evidence_source_missing:{field}:{metadata_field}",
                    result["blockers"],
                )
                self.assertFalse(result["candidate_identity_complete"])

    def test_catalog_version_drift_blocks_but_source_version_policy_stays_unresolved(self) -> None:
        catalog_drift = vehicle_context()
        catalog_drift["catalog"]["version"] = "synthetic-catalog-v2"
        catalog_result = assess_vehicle_context(catalog_drift, as_of=AS_OF)
        self.assertIn("field_evidence_value_mismatch:catalog_version", catalog_result["blockers"])
        self.assertFalse(catalog_result["candidate_identity_complete"])
        self.assertFalse(catalog_result["production_use_allowed"])

        source_version_drift = vehicle_context()
        source_version_drift["field_evidence"][0]["source_version"] = "fixture-v2"
        source_result = assess_vehicle_context(source_version_drift, as_of=AS_OF)
        # No approved policy says source_version must equal catalog.version or every
        # other source record's version. Keep this a draft-only boundary, not a rule.
        self.assertTrue(source_result["candidate_identity_complete"])
        self.assertFalse(source_result["production_use_allowed"])
        self.assertEqual(source_result["production_blocker"], "contract_not_approved")

    def test_timestamp_boundaries_are_explicit(self) -> None:
        sample = vehicle_context()
        evidence = sample["field_evidence"][0]
        field = evidence["field"]
        evidence["observed_at"] = AS_OF.isoformat()
        evidence["valid_until"] = AS_OF.isoformat()
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertNotIn(f"field_evidence_observed_at_in_future:{field}", result["blockers"])
        self.assertIn(f"field_evidence_expired:{field}", result["blockers"])

    def test_timezone_less_timestamps_are_invalid_for_candidate_assessment(self) -> None:
        sample = vehicle_context()
        evidence = sample["field_evidence"][0]
        field = evidence["field"]
        evidence["observed_at"] = "2026-01-01T00:00:00"
        evidence["valid_until"] = "2027-01-01T00:00:00"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn(f"field_evidence_observed_at_invalid:{field}", result["blockers"])
        self.assertIn(f"field_evidence_valid_until_invalid:{field}", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_source_unavailable_fails_closed_without_fabricating_evidence(self) -> None:
        sample = vehicle_context()
        original_evidence_count = len(sample["field_evidence"])
        sample["field_evidence"] = [
            row for row in sample["field_evidence"] if row["field"] != "model_year"
        ]
        self.assertEqual(len(sample["field_evidence"]), original_evidence_count - 1)

        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_missing:model_year", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])
        self.assertFalse(result["production_use_allowed"])
        self.assertEqual(result["blockers"], assess_vehicle_context(sample, as_of=AS_OF)["blockers"])

    def test_blocker_identifiers_are_unique_and_stably_ordered(self) -> None:
        sample = vehicle_context()
        sample["unreviewed_override"] = True
        sample["conflicts"] = [{"field": "model_year", "source_values": ["2024", "2025"]}]
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["valid_until"] = "not-a-date"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertEqual(result["blockers"], sorted(set(result["blockers"])))
        self.assertIn("unknown_context_field:unreviewed_override", result["blockers"])
        self.assertIn("vehicle_field_conflicts_present", result["blockers"])
        self.assertIn("field_evidence_valid_until_invalid:model_year", result["blockers"])

    def test_complete_synthetic_context_passes_candidate_check_but_not_production(self) -> None:
        result = assess_vehicle_context(vehicle_context(), as_of=AS_OF)
        self.assertTrue(result["sample_only"])
        self.assertTrue(result["candidate_identity_complete"], result["blockers"])
        self.assertFalse(result["production_use_allowed"])
        self.assertEqual(result["production_blocker"], "contract_not_approved")

    def test_malformed_catalog_and_vehicle_shapes_fail_closed(self) -> None:
        sample = vehicle_context()
        sample["catalog"] = ["not", "an", "object"]
        sample["vehicle"] = "not-an-object"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("catalog_must_be_object", result["blockers"])
        self.assertIn("vehicle_must_be_object", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_missing_vehicle_year_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_year"] = None
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("required_field_missing:model_year", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_missing_field_evidence_blocks(self) -> None:
        sample = vehicle_context()
        sample["field_evidence"] = [
            row for row in sample["field_evidence"] if row["field"] != "series_id"
        ]
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_missing:series_id", result["blockers"])

    def test_unknown_evidence_status_has_specific_candidate_blocker(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["status"] = "model_guessed"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_status_unknown:model_year", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_field_evidence_conflict_status_has_specific_candidate_blocker(self) -> None:
        sample = vehicle_context()
        sample["conflicts"] = []
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["status"] = "conflict"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_conflict:model_year", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_candidate_or_unknown_evidence_does_not_count_as_verified(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["status"] = "candidate"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_not_verified:model_year", result["blockers"])

    def test_expired_field_evidence_blocks(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["valid_until"] = "2026-01-01T00:00:00Z"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_expired:model_year", result["blockers"])

    def test_mismatched_evidence_value_blocks(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["value"] = "2024"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_value_mismatch:model_year", result["blockers"])

    def test_explicit_conflict_blocks_even_if_fields_look_complete(self) -> None:
        sample = vehicle_context()
        sample["conflicts"] = [{"field": "model_year", "source_values": ["2024", "2025"]}]
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("vehicle_field_conflicts_present", result["blockers"])

    def test_missing_both_engine_and_powertrain_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"].pop("powertrain_code")
        sample["field_evidence"] = [
            row for row in sample["field_evidence"] if row["field"] != "powertrain_code"
        ]
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("required_field_missing:engine_code_or_powertrain_code", result["blockers"])

    def test_duplicate_evidence_blocks(self) -> None:
        sample = vehicle_context()
        row = copy.deepcopy(next(row for row in sample["field_evidence"] if row["field"] == "series_id"))
        row["value"] = "other-series"
        sample["field_evidence"].append(row)
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_duplicate:series_id", result["blockers"])

    def test_invalid_evidence_timestamp_blocks(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["valid_until"] = "not-a-date"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_valid_until_invalid:model_year", result["blockers"])

    def test_future_evidence_timestamp_blocks(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year")["observed_at"] = "2027-01-01T00:00:00Z"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_observed_at_in_future:model_year", result["blockers"])

    def test_missing_evidence_source_metadata_blocks(self) -> None:
        sample = vehicle_context()
        next(row for row in sample["field_evidence"] if row["field"] == "model_year").pop("source_version")
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_source_missing:model_year:source_version", result["blockers"])


    def test_optional_field_evidence_with_unverified_status_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_id"] = "synthetic-model"
        sample["field_evidence"].append({
            "field": "model_id", "value": "synthetic-model", "status": "candidate",
            "source_system": "synthetic-fixture-only", "source_record_id": "synthetic-model-record",
            "source_version": "fixture-v1", "observed_at": "2026-01-01T00:00:00Z",
            "valid_until": VALID_UNTIL,
        })
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_not_verified:model_id", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_optional_field_evidence_value_mismatch_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_id"] = "synthetic-model"
        sample["field_evidence"].append({
            "field": "model_id", "value": "different-model", "status": "verified",
            "source_system": "synthetic-fixture-only", "source_record_id": "synthetic-model-record",
            "source_version": "fixture-v1", "observed_at": "2026-01-01T00:00:00Z",
            "valid_until": VALID_UNTIL,
        })
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_value_mismatch:model_id", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_optional_field_evidence_with_expired_validity_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_id"] = "synthetic-model"
        sample["field_evidence"].append({
            "field": "model_id", "value": "synthetic-model", "status": "verified",
            "source_system": "synthetic-fixture-only", "source_record_id": "synthetic-model-record",
            "source_version": "fixture-v1", "observed_at": "2026-01-01T00:00:00Z",
            "valid_until": "2026-01-02T00:00:00Z",
        })
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_expired:model_id", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_unknown_field_evidence_blocks(self) -> None:
        sample = vehicle_context()
        sample["field_evidence"].append({
            "field": "unregistered_vehicle_field", "value": "synthetic-value", "status": "verified",
            "source_system": "synthetic-fixture-only", "source_record_id": "synthetic-unknown-record",
            "source_version": "fixture-v1", "observed_at": "2026-01-01T00:00:00Z",
            "valid_until": VALID_UNTIL,
        })
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_field_unknown:unregistered_vehicle_field", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_duplicate_optional_field_evidence_blocks(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["model_id"] = "synthetic-model"
        row = {
            "field": "model_id", "value": "synthetic-model", "status": "verified",
            "source_system": "synthetic-fixture-only", "source_record_id": "synthetic-model-record",
            "source_version": "fixture-v1", "observed_at": "2026-01-01T00:00:00Z",
            "valid_until": VALID_UNTIL,
        }
        sample["field_evidence"].extend([copy.deepcopy(row), copy.deepcopy(row)])
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_duplicate:model_id", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_each_present_engine_and_powertrain_code_requires_evidence(self) -> None:
        sample = vehicle_context()
        sample["vehicle"]["engine_code"] = "synthetic-engine"
        engine_evidence = copy.deepcopy(next(
            row for row in sample["field_evidence"] if row["field"] == "powertrain_code"
        ))
        engine_evidence.update({
            "field": "engine_code", "value": "synthetic-engine",
            "source_record_id": "synthetic-record-engine_code",
        })
        sample["field_evidence"].append(engine_evidence)
        sample["field_evidence"] = [
            row for row in sample["field_evidence"] if row["field"] != "powertrain_code"
        ]
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("field_evidence_missing:powertrain_code", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])

    def test_contract_identity_and_draft_version_must_match_schema(self) -> None:
        sample = vehicle_context()
        sample["contract_id"] = "unreviewed-contract"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("contract_id_invalid", result["blockers"])

        sample = vehicle_context()
        sample["contract_version"] = "latest"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("contract_version_invalid", result["blockers"])

    def test_vehicle_candidate_must_remain_draft_and_runtime_disabled(self) -> None:
        sample = vehicle_context()
        sample["approval_status"] = "approved"
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("approval_status_must_remain_draft", result["blockers"])

        sample = vehicle_context()
        sample["runtime_enabled"] = True
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("runtime_must_remain_disabled", result["blockers"])

    def test_raw_vin_must_not_enter_knowledge_service(self) -> None:
        sample = vehicle_context()
        sample["vin_handling"] = {
            "raw_vin_in_knowledge_service": True,
            "decoder_system": None,
            "decode_reference": None,
        }
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("raw_vin_must_not_enter_knowledge_service", result["blockers"])
        self.assertFalse(result["candidate_identity_complete"])
        self.assertFalse(result["production_use_allowed"])

    def test_partial_vin_decoder_provenance_blocks(self) -> None:
        sample = vehicle_context()
        sample["vin_handling"] = {
            "raw_vin_in_knowledge_service": False,
            "decoder_system": "synthetic-decoder-only",
            "decode_reference": None,
        }
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("vin_decoder_provenance_incomplete", result["blockers"])

    def test_missing_vin_handling_and_unknown_top_level_fields_block(self) -> None:
        sample = vehicle_context()
        sample.pop("vin_handling")
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("vin_handling_must_be_object", result["blockers"])

        sample = vehicle_context()
        sample["unreviewed_override"] = True
        result = assess_vehicle_context(sample, as_of=AS_OF)
        self.assertIn("unknown_context_field:unreviewed_override", result["blockers"])

class SourceRightsOfflineAssessmentTest(unittest.TestCase):
    def test_hypothetically_approved_explicit_use_passes_candidate_check_only(self) -> None:
        result = assess_source_rights_use(
            rights_record(), requested_use="original_page_display",
            requested_territory="CN", as_of=AS_OF,
        )
        self.assertTrue(result["sample_only"])
        self.assertTrue(result["candidate_use_allowed"], result["blockers"])
        self.assertFalse(result["production_use_allowed"])
        self.assertEqual(result["production_blocker"], "contract_not_approved")

    def test_unrecorded_pending_restricted_expired_revoked_and_rejected_all_block(self) -> None:
        for status in ("not_recorded", "pending_review", "restricted", "expired", "revoked", "rejected"):
            with self.subTest(status=status):
                sample = rights_record()
                sample["review"]["status"] = status
                result = assess_source_rights_use(
                    sample, requested_use="internal_read",
                    requested_territory="CN", as_of=AS_OF,
                )
                self.assertFalse(result["candidate_use_allowed"])
                self.assertTrue(any(item.startswith("rights_status_blocks_use:") for item in result["blockers"]))

    def test_expired_license_blocks_even_when_status_says_approved(self) -> None:
        sample = rights_record()
        sample["license_basis"]["effective_until"] = "2026-01-01T00:00:00Z"
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_expired", result["blockers"])

    def test_future_license_blocks(self) -> None:
        sample = rights_record()
        sample["license_basis"]["effective_from"] = "2027-01-01T00:00:00Z"
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_not_yet_effective", result["blockers"])

    def test_unlisted_use_blocks(self) -> None:
        result = assess_source_rights_use(
            rights_record(), requested_use="resale",
            requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("requested_use_not_explicitly_allowed", result["blockers"])

    def test_unlisted_territory_blocks(self) -> None:
        result = assess_source_rights_use(
            rights_record(), requested_use="internal_read",
            requested_territory="US", as_of=AS_OF,
        )
        self.assertIn("requested_territory_not_explicitly_allowed", result["blockers"])

    def test_processing_scope_must_explicitly_allow_requested_operation(self) -> None:
        sample = rights_record()
        sample["processing_scope"]["original_page_display"] = False
        result = assess_source_rights_use(
            sample, requested_use="original_page_display",
            requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("processing_scope_does_not_allow:original_page_display", result["blockers"])

    def test_free_text_restrictions_require_manual_review(self) -> None:
        sample = rights_record()
        sample["restrictions"] = ["Synthetic restriction; needs human interpretation"]
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("restrictions_require_manual_review", result["blockers"])

    def test_missing_authority_or_review_reference_blocks(self) -> None:
        sample = rights_record()
        sample["license_basis"]["reference_id"] = None
        sample["review"]["decision_reference"] = None
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_basis_reference_missing", result["blockers"])
        self.assertIn("review_decision_reference_missing", result["blockers"])

    def test_missing_scope_and_allowed_uses_block(self) -> None:
        sample = rights_record()
        sample["asset_scope"] = {"asset_id": None, "content_version": None, "source_collection_id": None}
        sample["allowed_uses"] = []
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("asset_or_collection_scope_missing", result["blockers"])
        self.assertIn("content_version_missing", result["blockers"])
        self.assertIn("allowed_uses_missing", result["blockers"])


    def test_unknown_requested_use_cannot_pass_even_if_present_in_record(self) -> None:
        sample = rights_record()
        sample["allowed_uses"].append("unreviewed_use")
        result = assess_source_rights_use(
            sample, requested_use="unreviewed_use", requested_territory="CN", as_of=AS_OF,
        )
        self.assertFalse(result["candidate_use_allowed"])
        self.assertIn("requested_use_unknown", result["blockers"])

    def test_every_declared_use_must_match_processing_scope(self) -> None:
        sample = rights_record()
        sample["allowed_uses"].append("download")
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertFalse(result["candidate_use_allowed"])
        self.assertIn("allowed_use_processing_scope_mismatch:download", result["blockers"])

        sample = rights_record()
        sample["processing_scope"]["download"] = True
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertFalse(result["candidate_use_allowed"])
        self.assertIn("processing_scope_requires_matching_allowed_use:download", result["blockers"])

    def test_allowed_uses_and_territories_must_be_unique(self) -> None:
        sample = rights_record()
        sample["allowed_uses"].append("internal_read")
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("allowed_uses_duplicate", result["blockers"])

        sample = rights_record()
        sample["license_basis"]["territories"].append("CN")
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_territories_duplicate", result["blockers"])

    def test_processing_scope_requires_storage_region_and_valid_boolean_values(self) -> None:
        sample = rights_record()
        sample["processing_scope"]["storage_regions"] = []
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("processing_storage_regions_missing", result["blockers"])

        sample = rights_record()
        sample["processing_scope"]["download"] = "yes"
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("processing_scope_value_invalid:download", result["blockers"])

    def test_candidate_record_must_remain_draft_and_runtime_disabled(self) -> None:
        sample = rights_record()
        sample["approval_status"] = "approved"
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("approval_status_must_remain_draft", result["blockers"])

        sample = rights_record()
        sample["runtime_enabled"] = True
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("runtime_must_remain_disabled", result["blockers"])

    def test_license_period_with_end_before_start_is_rejected(self) -> None:
        sample = rights_record()
        sample["license_basis"]["effective_from"] = "2026-12-01T00:00:00Z"
        sample["license_basis"]["effective_until"] = "2026-11-01T00:00:00Z"
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_period_invalid", result["blockers"])

    def test_license_basis_type_is_required_for_candidate_assessment(self) -> None:
        sample = rights_record()
        sample["license_basis"]["basis_type"] = None
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("license_basis_type_missing", result["blockers"])

    def test_unhashable_request_and_review_status_fail_closed(self) -> None:
        sample = rights_record()
        result = assess_source_rights_use(
            sample, requested_use={"operation": "internal_read"}, requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("requested_use_unknown", result["blockers"])

        sample = rights_record()
        sample["review"]["status"] = {"status": "approved"}
        result = assess_source_rights_use(
            sample, requested_use="internal_read", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("rights_status_invalid", result["blockers"])

    def test_rights_identity_fields_reject_nonstring_values(self) -> None:
        sample = rights_record()
        sample["rightsholder"] = 123
        sample["asset_scope"]["asset_id"] = {"id": "synthetic-asset"}
        result = assess_source_rights_use(
            sample, requested_use="original_page_display", requested_territory="CN", as_of=AS_OF,
        )
        self.assertIn("rightsholder_invalid", result["blockers"])
        self.assertIn("asset_scope_asset_id_invalid", result["blockers"])


class SourceAuthorityOfflineAssessmentTest(unittest.TestCase):
    def test_complete_synthetic_record_passes_candidate_check_but_never_production(self) -> None:
        result = assess_source_authority(authority_record(), as_of=AS_OF)

        self.assertTrue(result["sample_only"])
        self.assertTrue(result["candidate_authority_complete"])
        self.assertEqual(result["blockers"], [])
        self.assertFalse(result["production_use_allowed"])
        self.assertEqual(result["production_blocker"], "contract_not_approved")

    def test_non_dict_record_fails_closed(self) -> None:
        for sample in (None, [], "oem_repair_manual", 7):
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertEqual(result["blockers"], ["record_must_be_object"])
            self.assertFalse(result["candidate_authority_complete"])

    def test_all_non_approved_review_statuses_block_classification(self) -> None:
        for status in sorted(RIGHTS_STATUSES - {"approved"}):
            sample = authority_record()
            sample["review"]["status"] = status
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn(
                f"authority_review_blocks_classification:{status}",
                result["blockers"],
                msg=status,
            )
            self.assertFalse(result["candidate_authority_complete"], msg=status)

    def test_unknown_review_status_fails_closed(self) -> None:
        sample = authority_record()
        sample["review"]["status"] = "auto_accepted"
        result = assess_source_authority(sample, as_of=AS_OF)
        self.assertIn("authority_review_status_invalid", result["blockers"])

    def test_approved_review_requires_complete_review_evidence(self) -> None:
        for field in ("reviewer_role", "reviewed_at", "decision_reference"):
            sample = authority_record()
            sample["review"][field] = None
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn(f"review_{field}_missing" if field != "reviewed_at" else "reviewed_at_invalid",
                          result["blockers"], msg=field)

    def test_future_reviewed_at_blocks(self) -> None:
        sample = authority_record()
        sample["review"]["reviewed_at"] = "2030-01-01T00:00:00Z"
        result = assess_source_authority(sample, as_of=AS_OF)
        self.assertIn("reviewed_at_in_future", result["blockers"])

    def test_missing_or_unknown_source_type_fails_closed(self) -> None:
        missing = authority_record()
        missing["source_type"] = None
        result = assess_source_authority(missing, as_of=AS_OF)
        self.assertIn("source_type_missing", result["blockers"])

        unknown = authority_record()
        unknown["source_type"] = "forum_guess"
        result = assess_source_authority(unknown, as_of=AS_OF)
        self.assertIn("source_type_invalid", result["blockers"])

    def test_priority_type_and_range_fail_closed(self) -> None:
        for bad_priority in (None, "1", 1.0, True, 0, 6):
            sample = authority_record()
            sample["source_priority"] = bad_priority
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn(
                "source_priority_missing" if bad_priority is None else "source_priority_invalid",
                result["blockers"],
                msg=repr(bad_priority),
            )

    def test_priority_direction_is_locked_to_source_type(self) -> None:
        for source_type, priority in SOURCE_TYPE_PRIORITY.items():
            aligned = authority_record()
            aligned["source_type"] = source_type
            aligned["source_priority"] = priority
            result = assess_source_authority(aligned, as_of=AS_OF)
            self.assertNotIn("source_priority_direction_invalid", result["blockers"], msg=source_type)

        for inverted in (
            ("oem_repair_manual", 5),
            ("community_unverified", 1),
            ("parts_catalog_provider", 2),
        ):
            sample = authority_record()
            sample["source_type"], sample["source_priority"] = inverted
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn("source_priority_direction_invalid", result["blockers"], msg=str(inverted))

    def test_classification_basis_is_required_and_controlled(self) -> None:
        missing = authority_record()
        missing["classification_basis"] = None
        result = assess_source_authority(missing, as_of=AS_OF)
        self.assertIn("classification_basis_must_be_object", result["blockers"])

        for field, blocker in (
            ("basis_type", "classification_basis_type_missing"),
            ("reference_id", "classification_basis_reference_missing"),
        ):
            sample = authority_record()
            sample["classification_basis"][field] = None
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn(blocker, result["blockers"], msg=field)

        unknown = authority_record()
        unknown["classification_basis"]["basis_type"] = "guessed_from_filename"
        result = assess_source_authority(unknown, as_of=AS_OF)
        self.assertIn("classification_basis_type_invalid", result["blockers"])

    def test_classification_basis_vocabulary_matches_schema_guard_sets(self) -> None:
        # Guard alignment is enforced in validate_draft_schema_markers; here we pin
        # the controlled vocabularies so silent enum edits cannot pass unnoticed.
        self.assertEqual(
            CLASSIFICATION_BASIS_TYPES,
            {
                "oem_official_channel",
                "supplier_or_publisher_contract",
                "authorized_distributor_record",
                "documented_field_case_record",
                "known_public_origin",
            },
        )
        self.assertEqual(
            set(SOURCE_TYPE_PRIORITY),
            {
                "oem_repair_manual",
                "oem_service_bulletin",
                "validated_field_case",
                "parts_catalog_provider",
                "community_unverified",
            },
        )
        self.assertEqual(
            sorted(SOURCE_TYPE_PRIORITY.values()),
            [1, 2, 3, 4, 5],
        )

    def test_unapproved_review_must_not_preclassify(self) -> None:
        sample = authority_record()
        sample["review"]["status"] = "pending_review"
        result = assess_source_authority(sample, as_of=AS_OF)
        self.assertIn("unapproved_review_must_not_classify_source_type", result["blockers"])
        self.assertIn("unapproved_review_must_not_assign_priority", result["blockers"])
        self.assertIn("unapproved_review_must_not_record_basis_type", result["blockers"])
        self.assertIn("unapproved_review_must_not_record_basis_reference", result["blockers"])

    def test_demo_style_source_without_traceable_review_stays_unclassified(self) -> None:
        # Local demo materials (e.g. the BMW smoke sample) must never be
        # auto-upgraded: without an approved traceable review the record stays
        # blocked and source_type/source_priority stay unset.
        demo = authority_record()
        demo["source_ref"] = {
            "source_system": "document_registry",
            "source_record_id": "local-demo-bmw-b48-oil-service",
            "source_version": None,
        }
        demo["source_type"] = None
        demo["source_priority"] = None
        demo["classification_basis"] = {"basis_type": None, "reference_id": None}
        demo["review"] = {
            "status": "not_recorded",
            "reviewer_role": None,
            "reviewed_at": None,
            "decision_reference": None,
        }
        result = assess_source_authority(demo, as_of=AS_OF)
        self.assertFalse(result["candidate_authority_complete"])
        self.assertIn("authority_review_blocks_classification:not_recorded", result["blockers"])
        self.assertIn("source_type_missing", result["blockers"])
        self.assertIn("source_priority_missing", result["blockers"])

    def test_record_identity_and_draft_gates_fail_closed(self) -> None:
        for mutation, blocker in (
            ({"contract_id": "source-rights-review"}, "contract_id_invalid"),
            ({"contract_version": "0.1"}, "contract_version_invalid"),
            ({"approval_status": "approved"}, "approval_status_must_remain_draft"),
            ({"runtime_enabled": True}, "runtime_must_remain_disabled"),
        ):
            sample = authority_record()
            sample.update(mutation)
            result = assess_source_authority(sample, as_of=AS_OF)
            self.assertIn(blocker, result["blockers"], msg=str(mutation))

    def test_source_ref_shapes_fail_closed(self) -> None:
        not_object = authority_record()
        not_object["source_ref"] = ["synthetic-registry"]
        result = assess_source_authority(not_object, as_of=AS_OF)
        self.assertIn("source_ref_must_be_object", result["blockers"])

        nonstring = authority_record()
        nonstring["source_ref"]["source_system"] = 123
        result = assess_source_authority(nonstring, as_of=AS_OF)
        self.assertIn("source_ref_field_invalid:source_system", result["blockers"])

        unknown_field = authority_record()
        unknown_field["source_ref"]["source_uri"] = "oss://bucket/demo.pdf"
        result = assess_source_authority(unknown_field, as_of=AS_OF)
        self.assertIn("source_ref_field_unknown:source_uri", result["blockers"])

        missing_field = authority_record()
        del missing_field["source_ref"]["source_version"]
        result = assess_source_authority(missing_field, as_of=AS_OF)
        self.assertIn("source_ref_field_missing:source_version", result["blockers"])

    def test_unknown_and_missing_top_level_fields_block(self) -> None:
        unknown = authority_record()
        unknown["auto_inferred_from_doc_type"] = True
        result = assess_source_authority(unknown, as_of=AS_OF)
        self.assertIn("unknown_record_field:auto_inferred_from_doc_type", result["blockers"])

        missing = authority_record()
        del missing["notes"]
        result = assess_source_authority(missing, as_of=AS_OF)
        self.assertIn("contract_field_missing:notes", result["blockers"])
        self.assertIn("notes_must_be_nonempty_string_list", result["blockers"])

    def test_blockers_are_unique_and_stably_ordered(self) -> None:
        sample = authority_record()
        sample["source_type"] = "forum_guess"
        sample["source_priority"] = 9
        sample["review"]["status"] = "pending_review"
        first = assess_source_authority(sample, as_of=AS_OF)["blockers"]
        second = assess_source_authority(sample, as_of=AS_OF)["blockers"]
        self.assertEqual(first, second)
        self.assertEqual(len(first), len(set(first)))
        self.assertEqual(first, sorted(first))


if __name__ == "__main__":
    unittest.main()
