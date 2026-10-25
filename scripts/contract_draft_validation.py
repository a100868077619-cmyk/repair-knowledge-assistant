"""Offline candidate checks for the unapproved technical-card contract drafts.

This module is deliberately not imported by the API/runtime. It can only assess
synthetic or manually supplied samples against provisional fail-closed rules.
A positive candidate result never authorizes production use.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VEHICLE_REQUIRED_FIELDS = (
    "brand_id",
    "series_id",
    "model_year",
    "energy_type",
    "market",
    "catalog_version",
)
VEHICLE_EVIDENCE_FIELDS = frozenset({
    "brand_id", "series_id", "model_id", "model_year", "production_date",
    "energy_type", "engine_code", "powertrain_code", "transmission_code",
    "chassis_code", "variant_id", "trim", "options", "market", "catalog_version",
})
VEHICLE_POWERTRAIN_FIELDS = ("engine_code", "powertrain_code")

VEHICLE_EVIDENCE_STATUSES = frozenset({
    "verified", "candidate", "unknown", "conflict",
})

VEHICLE_CONTEXT_TOP_LEVEL_FIELDS = frozenset({
    "contract_id", "contract_version", "approval_status", "runtime_enabled",
    "context_id", "catalog", "vehicle", "vin_handling", "field_evidence",
    "conflicts", "notes",
})
VEHICLE_VIN_HANDLING_FIELDS = frozenset({
    "raw_vin_in_knowledge_service", "decoder_system", "decode_reference",
})
RIGHTS_STATUSES = {
    "not_recorded",
    "pending_review",
    "approved",
    "restricted",
    "expired",
    "revoked",
    "rejected",
}
PROCESSING_SCOPE_FIELDS = {
    "original_page_display": "original_page_display",
    "customer_facing_display": "customer_facing_display",
    "external_sharing": "external_sharing",
    "download": "download",
    "model_processing": "model_processing",
    "derived_content": "derived_content",
    "resale": "resale",
}
RIGHTS_ALLOWED_USES = frozenset(PROCESSING_SCOPE_FIELDS) | {"internal_read"}

# Source-authority metadata (source_type/source_priority) draft contract.
# Priority direction follows docs/retrieval-truth-policy.md: 1 strongest
# (OEM manual) through 5 weakest (community). The priority is derived from
# source_type, never declared independently.
SOURCE_TYPE_PRIORITY = {
    "oem_repair_manual": 1,
    "oem_service_bulletin": 2,
    "validated_field_case": 3,
    "parts_catalog_provider": 4,
    "community_unverified": 5,
}
SOURCE_AUTHORITY_REVIEW_STATUSES = set(RIGHTS_STATUSES)
CLASSIFICATION_BASIS_TYPES = frozenset({
    "oem_official_channel",
    "supplier_or_publisher_contract",
    "authorized_distributor_record",
    "documented_field_case_record",
    "known_public_origin",
})
SOURCE_REF_FIELDS = frozenset({
    "source_system", "source_record_id", "source_version",
})
SOURCE_AUTHORITY_TOP_LEVEL_FIELDS = frozenset({
    "contract_id", "contract_version", "approval_status", "runtime_enabled",
    "source_ref", "source_type", "source_priority", "classification_basis",
    "review", "notes",
})


def _nonempty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple, set)):
        return bool(value)
    return True


def _nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _now(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _field_value(context: dict[str, Any], field: str) -> Any:
    catalog = context.get("catalog")
    if not isinstance(catalog, dict):
        catalog = {}
    vehicle = context.get("vehicle")
    if not isinstance(vehicle, dict):
        vehicle = {}
    if field == "market":
        return catalog.get("market")
    if field == "catalog_version":
        return catalog.get("version")
    return vehicle.get(field)


def assess_vehicle_context(
    context: dict[str, Any], *, as_of: datetime | None = None
) -> dict[str, Any]:
    """Assess candidate field/evidence semantics, not JSON Schema validity or real-vehicle fit."""
    now = _now(as_of)
    blockers: list[str] = []

    if not isinstance(context, dict):
        return {
            "sample_only": True,
            "candidate_identity_complete": False,
            "blockers": ["context_must_be_object"],
            "production_use_allowed": False,
            "production_blocker": "contract_not_approved",
        }

    if context.get("approval_status") != "draft":
        blockers.append("approval_status_must_remain_draft")
    if context.get("runtime_enabled") is not False:
        blockers.append("runtime_must_remain_disabled")

    if context.get("contract_id") != "vehicle-applicability-context":
        blockers.append("contract_id_invalid")
    contract_version = context.get("contract_version")
    if (
        not isinstance(contract_version, str)
        or re.fullmatch(r"draft-[0-9]+\.[0-9]+", contract_version) is None
    ):
        blockers.append("contract_version_invalid")

    for field in sorted(VEHICLE_CONTEXT_TOP_LEVEL_FIELDS):
        if field not in context:
            blockers.append(f"contract_field_missing:{field}")
    for field in sorted(set(context) - VEHICLE_CONTEXT_TOP_LEVEL_FIELDS):
        blockers.append(f"unknown_context_field:{field}")

    vin_handling = context.get("vin_handling")
    if not isinstance(vin_handling, dict):
        blockers.append("vin_handling_must_be_object")
    else:
        for field in sorted(VEHICLE_VIN_HANDLING_FIELDS):
            if field not in vin_handling:
                blockers.append(f"vin_handling_field_missing:{field}")
        for field in sorted(set(vin_handling) - VEHICLE_VIN_HANDLING_FIELDS):
            blockers.append(f"vin_handling_field_unknown:{field}")
        if vin_handling.get("raw_vin_in_knowledge_service") is not False:
            blockers.append("raw_vin_must_not_enter_knowledge_service")

        decoder_system = vin_handling.get("decoder_system")
        decode_reference = vin_handling.get("decode_reference")
        for field, value in (
            ("decoder_system", decoder_system),
            ("decode_reference", decode_reference),
        ):
            if value is not None and not _nonempty_text(value):
                blockers.append(f"vin_handling_field_invalid:{field}")
        if (decoder_system is None) != (decode_reference is None):
            blockers.append("vin_decoder_provenance_incomplete")

    for container in ("catalog", "vehicle"):
        if not isinstance(context.get(container), dict):
            blockers.append(f"{container}_must_be_object")

    if not isinstance(context.get("catalog"), dict):
        context_catalog: dict[str, Any] = {}
    else:
        context_catalog = context["catalog"]
    if not isinstance(context.get("vehicle"), dict):
        context_vehicle: dict[str, Any] = {}
    else:
        context_vehicle = context["vehicle"]

    missing_fields = [
        field for field in VEHICLE_REQUIRED_FIELDS
        if not _nonempty(_field_value(context, field))
    ]
    if not any(_nonempty(context_vehicle.get(field)) for field in VEHICLE_POWERTRAIN_FIELDS):
        missing_fields.append("engine_code_or_powertrain_code")
    for field in missing_fields:
        blockers.append(f"required_field_missing:{field}")

    conflicts = context.get("conflicts", [])
    if not isinstance(conflicts, list):
        blockers.append("conflicts_must_be_list")
    elif conflicts:
        blockers.append("vehicle_field_conflicts_present")

    evidence = context.get("field_evidence", [])
    if not isinstance(evidence, list):
        blockers.append("field_evidence_must_be_list")
        evidence = []

    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in evidence:
        if not isinstance(item, dict):
            blockers.append("field_evidence_entry_must_be_object")
            continue
        field = item.get("field")
        if not isinstance(field, str) or not field.strip():
            blockers.append("field_evidence_field_missing")
            continue
        if field not in VEHICLE_EVIDENCE_FIELDS:
            blockers.append(f"field_evidence_field_unknown:{field}")
        grouped.setdefault(field, []).append(item)

    required_evidence_fields = list(VEHICLE_REQUIRED_FIELDS)
    # Every populated powertrain identifier needs its own matching evidence; do not
    # let one verified code silently stand in for a second populated code.
    required_evidence_fields.extend(
        field for field in VEHICLE_POWERTRAIN_FIELDS
        if _nonempty(context_vehicle.get(field))
    )
    for field in required_evidence_fields:
        if not grouped.get(field):
            blockers.append(f"field_evidence_missing:{field}")

    # Validate every supplied evidence record, not only the minimum required set.
    # Optional identity fields can affect applicability and must not carry stale,
    # conflicting, unverified, or out-of-contract evidence unnoticed.
    for field, records in grouped.items():
        if field not in VEHICLE_EVIDENCE_FIELDS:
            continue
        if len(records) != 1:
            blockers.append(f"field_evidence_duplicate:{field}")
            continue

        record = records[0]
        status = record.get("status")
        if not isinstance(status, str) or status not in VEHICLE_EVIDENCE_STATUSES:
            blockers.append(f"field_evidence_status_unknown:{field}")
        elif status == "conflict":
            blockers.append(f"field_evidence_conflict:{field}")
        elif status != "verified":
            blockers.append(f"field_evidence_not_verified:{field}")
        if record.get("value") != _field_value(context, field):
            blockers.append(f"field_evidence_value_mismatch:{field}")

        for required in ("source_system", "source_record_id", "source_version"):
            source_value = record.get(required)
            if source_value is None or (isinstance(source_value, str) and not source_value.strip()):
                blockers.append(f"field_evidence_source_missing:{field}:{required}")
            elif not isinstance(source_value, str):
                blockers.append(f"field_evidence_source_invalid:{field}:{required}")

        observed_at = _parse_datetime(record.get("observed_at"))
        valid_until = _parse_datetime(record.get("valid_until"))
        if observed_at is None:
            blockers.append(f"field_evidence_observed_at_invalid:{field}")
        elif observed_at > now:
            blockers.append(f"field_evidence_observed_at_in_future:{field}")
        if valid_until is None:
            blockers.append(f"field_evidence_valid_until_invalid:{field}")
        elif valid_until <= now:
            blockers.append(f"field_evidence_expired:{field}")
    # Stable offline diagnostic order must not depend on set/hash iteration or input ordering.
    blockers = sorted(set(blockers))
    return {
        "sample_only": True,
        "candidate_identity_complete": not blockers,
        "blockers": blockers,
        "production_use_allowed": False,
        "production_blocker": "contract_not_approved",
    }


def assess_source_rights_use(
    record: dict[str, Any],
    *,
    requested_use: str,
    requested_territory: str,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Assess a hypothetical use against provisional, fail-closed rights rules."""
    now = _now(as_of)
    blockers: list[str] = []
    if not isinstance(record, dict):
        return {
            "sample_only": True,
            "candidate_use_allowed": False,
            "blockers": ["rights_record_must_be_object"],
            "production_use_allowed": False,
            "production_blocker": "contract_not_approved",
        }

    if record.get("approval_status") != "draft":
        blockers.append("approval_status_must_remain_draft")
    if record.get("runtime_enabled") is not False:
        blockers.append("runtime_must_remain_disabled")

    review = record.get("review")
    if not isinstance(review, dict):
        review = {}
        blockers.append("review_must_be_object")

    status = review.get("status")
    if not isinstance(status, str) or status not in RIGHTS_STATUSES:
        blockers.append("rights_status_invalid")
    elif status != "approved":
        blockers.append(f"rights_status_blocks_use:{status}")

    scope = record.get("asset_scope")
    if not isinstance(scope, dict):
        scope = {}
        blockers.append("asset_scope_must_be_object")
    for field in ("asset_id", "content_version", "source_collection_id"):
        value = scope.get(field)
        if value is not None and not isinstance(value, str):
            blockers.append(f"asset_scope_{field}_invalid")
    if not (
        _nonempty_text(scope.get("asset_id"))
        or _nonempty_text(scope.get("source_collection_id"))
    ):
        blockers.append("asset_or_collection_scope_missing")
    if not _nonempty_text(scope.get("content_version")):
        blockers.append("content_version_missing")

    for field in ("rightsholder", "licensor"):
        value = record.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            blockers.append(f"{field}_missing")
        elif not isinstance(value, str):
            blockers.append(f"{field}_invalid")

    basis = record.get("license_basis")
    if not isinstance(basis, dict):
        basis = {}
        blockers.append("license_basis_must_be_object")
    for field, missing_code, invalid_code in (
        ("basis_type", "license_basis_type_missing", "license_basis_type_invalid"),
        ("reference_id", "license_basis_reference_missing", "license_basis_reference_invalid"),
    ):
        value = basis.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            blockers.append(missing_code)
        elif not isinstance(value, str):
            blockers.append(invalid_code)

    effective_from = _parse_datetime(basis.get("effective_from"))
    effective_until = _parse_datetime(basis.get("effective_until"))
    if effective_from is None:
        blockers.append("license_effective_from_invalid")
    elif effective_from > now:
        blockers.append("license_not_yet_effective")
    if effective_until is None:
        blockers.append("license_effective_until_invalid")
    elif effective_until <= now:
        blockers.append("license_expired")
    if effective_from is not None and effective_until is not None and effective_until <= effective_from:
        blockers.append("license_period_invalid")

    territories = basis.get("territories")
    if not isinstance(territories, list) or not territories:
        blockers.append("license_territories_missing")
        valid_territories: list[str] = []
    else:
        valid_territories = [
            territory for territory in territories
            if isinstance(territory, str) and territory.strip()
        ]
        if len(valid_territories) != len(territories):
            blockers.append("license_territory_invalid")
        if len(valid_territories) != len(set(valid_territories)):
            blockers.append("license_territories_duplicate")
        if (
            not isinstance(requested_territory, str)
            or not requested_territory.strip()
            or requested_territory not in valid_territories
        ):
            blockers.append("requested_territory_not_explicitly_allowed")

    allowed_uses = record.get("allowed_uses")
    if not isinstance(allowed_uses, list) or not allowed_uses:
        blockers.append("allowed_uses_missing")
        valid_uses: list[str] = []
    else:
        valid_uses = [
            use for use in allowed_uses
            if isinstance(use, str) and use in RIGHTS_ALLOWED_USES
        ]
        if len(valid_uses) != len(allowed_uses):
            blockers.append("allowed_use_unknown_or_invalid")
        if len(valid_uses) != len(set(valid_uses)):
            blockers.append("allowed_uses_duplicate")

    if not isinstance(requested_use, str) or requested_use not in RIGHTS_ALLOWED_USES:
        blockers.append("requested_use_unknown")
    if not isinstance(allowed_uses, list) or requested_use not in allowed_uses:
        blockers.append("requested_use_not_explicitly_allowed")

    for field in ("reviewer_role", "decision_reference"):
        value = review.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            blockers.append(f"review_{field}_missing")
        elif not isinstance(value, str):
            blockers.append(f"review_{field}_invalid")
    reviewed_at = _parse_datetime(review.get("reviewed_at"))
    if reviewed_at is None:
        blockers.append("reviewed_at_invalid")
    elif reviewed_at > now:
        blockers.append("reviewed_at_in_future")

    restrictions = record.get("restrictions", [])
    if not isinstance(restrictions, list):
        blockers.append("restrictions_must_be_list")
    elif restrictions:
        # Free-text restrictions cannot be safely interpreted by this offline checker.
        blockers.append("restrictions_require_manual_review")

    processing_scope = record.get("processing_scope")
    if not isinstance(processing_scope, dict):
        processing_scope = {}
        blockers.append("processing_scope_must_be_object")

    storage_regions = processing_scope.get("storage_regions")
    if not isinstance(storage_regions, list) or not storage_regions:
        blockers.append("processing_storage_regions_missing")
    else:
        valid_storage_regions = [
            region for region in storage_regions
            if isinstance(region, str) and region.strip()
        ]
        if len(valid_storage_regions) != len(storage_regions):
            blockers.append("processing_storage_region_invalid")
        if len(valid_storage_regions) != len(set(valid_storage_regions)):
            blockers.append("processing_storage_regions_duplicate")

    subprocessors = processing_scope.get("subprocessors")
    if not isinstance(subprocessors, list):
        blockers.append("processing_subprocessors_must_be_list")
    else:
        valid_subprocessors = [
            processor for processor in subprocessors
            if isinstance(processor, str) and processor.strip()
        ]
        if len(valid_subprocessors) != len(subprocessors):
            blockers.append("processing_subprocessor_invalid")
        if len(valid_subprocessors) != len(set(valid_subprocessors)):
            blockers.append("processing_subprocessors_duplicate")

    for use, field in PROCESSING_SCOPE_FIELDS.items():
        value = processing_scope.get(field)
        if value is not None and not isinstance(value, bool):
            blockers.append(f"processing_scope_value_invalid:{field}")
        if value is True and use not in valid_uses:
            blockers.append(f"processing_scope_requires_matching_allowed_use:{field}")
        if use in valid_uses and value is not True:
            blockers.append(f"allowed_use_processing_scope_mismatch:{use}")

    processing_field = (
        PROCESSING_SCOPE_FIELDS.get(requested_use)
        if isinstance(requested_use, str) else None
    )
    if processing_field and processing_scope.get(processing_field) is not True:
        blockers.append(f"processing_scope_does_not_allow:{processing_field}")

    blockers = list(dict.fromkeys(blockers))
    return {
        "sample_only": True,
        "candidate_use_allowed": not blockers,
        "blockers": blockers,
        "production_use_allowed": False,
        "production_blocker": "contract_not_approved",
    }


def assess_source_authority(
    record: dict[str, Any], *, as_of: datetime | None = None
) -> dict[str, Any]:
    """Assess explicit source_type/source_priority registrations, fail-closed.

    This checker never infers authority from doc_type, review_status, file
    names, URIs, or content. Missing or invalid classification evidence blocks;
    demo materials without a traceable approved review stay unclassified.
    """
    now = _now(as_of)
    blockers: list[str] = []
    if not isinstance(record, dict):
        return {
            "sample_only": True,
            "candidate_authority_complete": False,
            "blockers": ["record_must_be_object"],
            "production_use_allowed": False,
            "production_blocker": "contract_not_approved",
        }

    if record.get("approval_status") != "draft":
        blockers.append("approval_status_must_remain_draft")
    if record.get("runtime_enabled") is not False:
        blockers.append("runtime_must_remain_disabled")

    if record.get("contract_id") != "source-authority-metadata":
        blockers.append("contract_id_invalid")
    contract_version = record.get("contract_version")
    if (
        not isinstance(contract_version, str)
        or re.fullmatch(r"draft-[0-9]+\.[0-9]+", contract_version) is None
    ):
        blockers.append("contract_version_invalid")

    for field in sorted(SOURCE_AUTHORITY_TOP_LEVEL_FIELDS):
        if field not in record:
            blockers.append(f"contract_field_missing:{field}")
    for field in sorted(set(record) - SOURCE_AUTHORITY_TOP_LEVEL_FIELDS):
        blockers.append(f"unknown_record_field:{field}")

    source_ref = record.get("source_ref")
    if not isinstance(source_ref, dict):
        blockers.append("source_ref_must_be_object")
    else:
        for field in sorted(SOURCE_REF_FIELDS):
            if field not in source_ref:
                blockers.append(f"source_ref_field_missing:{field}")
        for field in sorted(set(source_ref) - SOURCE_REF_FIELDS):
            blockers.append(f"source_ref_field_unknown:{field}")
        for field in sorted(SOURCE_REF_FIELDS & set(source_ref)):
            value = source_ref.get(field)
            if value is not None and not _nonempty_text(value):
                blockers.append(f"source_ref_field_invalid:{field}")

    source_type = record.get("source_type")
    if source_type is None:
        blockers.append("source_type_missing")
    elif not isinstance(source_type, str) or source_type not in SOURCE_TYPE_PRIORITY:
        blockers.append("source_type_invalid")

    source_priority = record.get("source_priority")
    if source_priority is None:
        blockers.append("source_priority_missing")
    elif (
        isinstance(source_priority, bool)
        or not isinstance(source_priority, int)
        or not 1 <= source_priority <= 5
    ):
        blockers.append("source_priority_invalid")
    if (
        isinstance(source_type, str)
        and source_type in SOURCE_TYPE_PRIORITY
        and isinstance(source_priority, int)
        and not isinstance(source_priority, bool)
        and source_priority != SOURCE_TYPE_PRIORITY[source_type]
    ):
        blockers.append("source_priority_direction_invalid")

    classification_basis = record.get("classification_basis")
    if not isinstance(classification_basis, dict):
        blockers.append("classification_basis_must_be_object")
    else:
        for field in sorted({"basis_type", "reference_id"}):
            if field not in classification_basis:
                blockers.append(f"classification_basis_field_missing:{field}")
        for field in sorted(set(classification_basis) - {"basis_type", "reference_id"}):
            blockers.append(f"classification_basis_field_unknown:{field}")
        basis_type = classification_basis.get("basis_type")
        if basis_type is None:
            blockers.append("classification_basis_type_missing")
        elif not isinstance(basis_type, str) or basis_type not in CLASSIFICATION_BASIS_TYPES:
            blockers.append("classification_basis_type_invalid")
        reference_id = classification_basis.get("reference_id")
        if reference_id is None:
            blockers.append("classification_basis_reference_missing")
        elif not _nonempty_text(reference_id):
            blockers.append("classification_basis_reference_invalid")

    review = record.get("review")
    if not isinstance(review, dict):
        blockers.append("review_must_be_object")
    else:
        status = review.get("status")
        if not isinstance(status, str) or status not in SOURCE_AUTHORITY_REVIEW_STATUSES:
            blockers.append("authority_review_status_invalid")
        elif status != "approved":
            blockers.append(f"authority_review_blocks_classification:{status}")
            if source_type is not None:
                blockers.append("unapproved_review_must_not_classify_source_type")
            if source_priority is not None:
                blockers.append("unapproved_review_must_not_assign_priority")
            if isinstance(classification_basis, dict):
                if classification_basis.get("basis_type") is not None:
                    blockers.append("unapproved_review_must_not_record_basis_type")
                if classification_basis.get("reference_id") is not None:
                    blockers.append("unapproved_review_must_not_record_basis_reference")
        for field in ("reviewer_role", "decision_reference"):
            value = review.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                blockers.append(f"review_{field}_missing")
            elif not isinstance(value, str):
                blockers.append(f"review_{field}_invalid")
        reviewed_at = _parse_datetime(review.get("reviewed_at"))
        if reviewed_at is None:
            blockers.append("reviewed_at_invalid")
        elif reviewed_at > now:
            blockers.append("reviewed_at_in_future")

    notes = record.get("notes")
    if (
        not isinstance(notes, list)
        or not notes
        or not all(isinstance(note, str) and note.strip() for note in notes)
    ):
        blockers.append("notes_must_be_nonempty_string_list")

    blockers = sorted(set(blockers))
    return {
        "sample_only": True,
        "candidate_authority_complete": not blockers,
        "blockers": blockers,
        "production_use_allowed": False,
        "production_blocker": "contract_not_approved",
    }




def validate_draft_examples(root: Path = ROOT) -> list[str]:
    """Check that checked-in examples cannot be mistaken for approved runtime data."""
    errors: list[str] = []
    vehicle_path = root / "docs/contracts/vehicle-applicability-contract-draft.example.json"
    rights_path = root / "docs/contracts/source-rights-contract-draft.example.json"

    try:
        vehicle = json.loads(vehicle_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"vehicle_example_unreadable:{exc}"]
    try:
        rights = json.loads(rights_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"rights_example_unreadable:{exc}"]
    if not isinstance(vehicle, dict):
        return ["vehicle_example_must_be_object"]
    if not isinstance(rights, dict):
        return ["rights_example_must_be_object"]

    for label, example in (("vehicle", vehicle), ("rights", rights)):
        if example.get("approval_status") != "draft":
            errors.append(f"{label}_example_must_remain_draft")
        if example.get("runtime_enabled") is not False:
            errors.append(f"{label}_example_runtime_must_remain_disabled")

    catalog = vehicle.get("catalog")
    if not isinstance(catalog, dict):
        errors.append("vehicle_example_catalog_must_be_object")
    else:
        for field in ("version", "market"):
            if catalog.get(field) is not None:
                errors.append(f"vehicle_example_must_not_fabricate_catalog:{field}")

    vehicle_data = vehicle.get("vehicle")
    if not isinstance(vehicle_data, dict):
        errors.append("vehicle_example_vehicle_must_be_object")
    else:
        for field, value in vehicle_data.items():
            if field == "options":
                if value != []:
                    errors.append("vehicle_example_options_must_be_empty")
            elif value is not None:
                errors.append(f"vehicle_example_must_not_fabricate:{field}")
    if vehicle.get("field_evidence") != []:
        errors.append("vehicle_example_field_evidence_must_be_empty")
    vin_handling = vehicle.get("vin_handling")
    if not isinstance(vin_handling, dict):
        errors.append("vehicle_example_vin_handling_must_be_object")
    else:
        if vin_handling.get("raw_vin_in_knowledge_service") is not False:
            errors.append("vehicle_example_must_not_enable_raw_vin_transfer")
        for field in ("decoder_system", "decode_reference"):
            if vin_handling.get(field) is not None:
                errors.append(f"vehicle_example_must_not_fabricate_vin_handling:{field}")

    if rights.get("source_record_id") is not None:
        errors.append("rights_example_must_not_fabricate_source_record")
    scope = rights.get("asset_scope")
    if not isinstance(scope, dict):
        errors.append("rights_example_asset_scope_must_be_object")
    else:
        for field in ("asset_id", "content_version", "source_collection_id"):
            if scope.get(field) is not None:
                errors.append(f"rights_example_must_not_fabricate_asset_scope:{field}")
    for field in ("rightsholder", "licensor"):
        if rights.get(field) is not None:
            errors.append(f"rights_example_must_not_fabricate:{field}")
    if rights.get("allowed_uses") != []:
        errors.append("rights_example_allowed_uses_must_be_empty")
    if rights.get("restrictions") != []:
        errors.append("rights_example_restrictions_must_be_empty")

    basis = rights.get("license_basis")
    if not isinstance(basis, dict):
        errors.append("rights_example_license_basis_must_be_object")
    else:
        if basis.get("reference_id") is not None:
            errors.append("rights_example_must_not_fabricate_license_reference")
        for field in ("effective_from", "effective_until"):
            if basis.get(field) is not None:
                errors.append(f"rights_example_must_not_fabricate_license_date:{field}")
        if basis.get("territories") != []:
            errors.append("rights_example_territories_must_be_empty")

    review = rights.get("review")
    if not isinstance(review, dict):
        errors.append("rights_example_review_must_be_object")
    else:
        if review.get("status") != "not_recorded":
            errors.append("rights_example_status_must_be_not_recorded")
        for field in ("reviewer_role", "reviewed_at", "decision_reference"):
            if review.get(field) is not None:
                errors.append(f"rights_example_must_not_fabricate_review:{field}")

    processing_scope = rights.get("processing_scope")
    if not isinstance(processing_scope, dict):
        errors.append("rights_example_processing_scope_must_be_object")
    else:
        for field in ("storage_regions", "subprocessors"):
            if processing_scope.get(field) != []:
                errors.append(f"rights_example_{field}_must_be_empty")
        for field in (
            "model_processing", "original_page_display", "customer_facing_display",
            "external_sharing", "download", "derived_content", "resale",
        ):
            if processing_scope.get(field) is not None:
                errors.append(f"rights_example_must_not_fabricate_processing_scope:{field}")

    authority_path = root / "docs/contracts/source-authority-contract-draft.example.json"
    try:
        authority = json.loads(authority_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"authority_example_unreadable:{exc}")
        return errors
    if not isinstance(authority, dict):
        errors.append("authority_example_must_be_object")
        return errors

    if authority.get("approval_status") != "draft":
        errors.append("authority_example_must_remain_draft")
    if authority.get("runtime_enabled") is not False:
        errors.append("authority_example_runtime_must_remain_disabled")
    if authority.get("source_type") is not None:
        errors.append("authority_example_must_not_classify_source_type")
    if authority.get("source_priority") is not None:
        errors.append("authority_example_must_not_assign_priority")

    source_ref = authority.get("source_ref")
    if not isinstance(source_ref, dict):
        errors.append("authority_example_source_ref_must_be_object")
    else:
        for field in ("source_system", "source_record_id", "source_version"):
            if source_ref.get(field) is not None:
                errors.append(f"authority_example_must_not_fabricate_source_ref:{field}")

    basis = authority.get("classification_basis")
    if not isinstance(basis, dict):
        errors.append("authority_example_classification_basis_must_be_object")
    else:
        for field in ("basis_type", "reference_id"):
            if basis.get(field) is not None:
                errors.append(f"authority_example_must_not_fabricate_classification_basis:{field}")

    authority_review = authority.get("review")
    if not isinstance(authority_review, dict):
        errors.append("authority_example_review_must_be_object")
    else:
        if authority_review.get("status") != "not_recorded":
            errors.append("authority_example_status_must_be_not_recorded")
        for field in ("reviewer_role", "reviewed_at", "decision_reference"):
            if authority_review.get(field) is not None:
                errors.append(f"authority_example_must_not_fabricate_review:{field}")
    return errors

def validate_draft_schema_markers(root: Path = ROOT) -> list[str]:
    """Check draft-only schema markers and alignment with offline candidate rules."""
    errors: list[str] = []
    schema_paths = {
        "vehicle": root / "docs/contracts/vehicle-applicability.schema.draft.json",
        "rights": root / "docs/contracts/source-rights.schema.draft.json",
        "authority": root / "docs/contracts/source-authority.schema.draft.json",
    }
    example_paths = {
        "vehicle": root / "docs/contracts/vehicle-applicability-contract-draft.example.json",
        "rights": root / "docs/contracts/source-rights-contract-draft.example.json",
        "authority": root / "docs/contracts/source-authority-contract-draft.example.json",
    }
    schemas: dict[str, dict[str, Any]] = {}
    examples: dict[str, dict[str, Any]] = {}
    for label, path in schema_paths.items():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{label}_schema_unreadable:{exc}")
            continue
        if not isinstance(value, dict):
            errors.append(f"{label}_schema_must_be_object")
            continue
        schemas[label] = value
    for label, path in example_paths.items():
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{label}_example_unreadable_for_schema_check:{exc}")
            continue
        if not isinstance(value, dict):
            errors.append(f"{label}_example_must_be_object_for_schema_check")
            continue
        examples[label] = value

    for label, schema in schemas.items():
        if schema.get("$schema") != "https://json-schema.org/draft/2020-12/schema":
            errors.append(f"{label}_schema_draft_version_mismatch")
        if schema.get("x-contract-status") != "DRAFT":
            errors.append(f"{label}_schema_must_remain_draft")
        if schema.get("x-runtime-enabled") is not False:
            errors.append(f"{label}_schema_runtime_must_remain_disabled")
        properties = schema.get("properties")
        if not isinstance(properties, dict):
            errors.append(f"{label}_schema_properties_must_be_object")
            continue
        if properties.get("approval_status", {}).get("const") != "draft":
            errors.append(f"{label}_schema_approval_status_must_be_draft")
        if properties.get("runtime_enabled", {}).get("const") is not False:
            errors.append(f"{label}_schema_runtime_instance_must_remain_disabled")
        if schema.get("additionalProperties") is not False:
            errors.append(f"{label}_schema_must_reject_unknown_top_level_fields")
        example = examples.get(label)
        if example is not None:
            if set(schema.get("required", [])) != set(example):
                errors.append(f"{label}_schema_required_fields_drift_from_example")
            if set(properties) != set(example):
                errors.append(f"{label}_schema_properties_drift_from_example")

    vehicle_schema = schemas.get("vehicle", {})
    evidence_schema = (vehicle_schema.get("$defs") or {}).get("fieldEvidence", {})
    evidence_field_schema = (evidence_schema.get("properties") or {}).get("field", {})
    raw_evidence_fields = evidence_field_schema.get("enum", [])
    evidence_fields = (
        set(raw_evidence_fields)
        if isinstance(raw_evidence_fields, list)
        and all(isinstance(field, str) for field in raw_evidence_fields)
        else set()
    )
    if evidence_fields != VEHICLE_EVIDENCE_FIELDS:
        errors.append("vehicle_schema_evidence_enum_mismatch")

    evidence_status_schema = (vehicle_schema.get("$defs") or {}).get("vehicleEvidenceStatus", {})
    raw_evidence_statuses = evidence_status_schema.get("enum", [])
    evidence_statuses = (
        set(raw_evidence_statuses)
        if isinstance(raw_evidence_statuses, list)
        and all(isinstance(status, str) for status in raw_evidence_statuses)
        else set()
    )
    if evidence_statuses != VEHICLE_EVIDENCE_STATUSES:
        errors.append("vehicle_schema_evidence_status_enum_mismatch")

    evidence_properties = evidence_schema.get("properties") or {}
    for source_field in ("source_system", "source_record_id", "source_version"):
        source_schema = evidence_properties.get(source_field, {})
        if (
            source_schema.get("type") != "string"
            or source_schema.get("minLength") != 1
            or source_schema.get("pattern") != r"\S"
        ):
            errors.append("vehicle_schema_source_metadata_must_be_nonempty_text")
            break

    for timestamp_field in ("observed_at", "valid_until"):
        timestamp_schema = evidence_properties.get(timestamp_field, {})
        if timestamp_schema.get("type") != "string" or timestamp_schema.get("format") != "date-time":
            errors.append("vehicle_schema_evidence_timestamp_format_mismatch")
            break

    conflict_schema = (vehicle_schema.get("$defs") or {}).get("fieldConflict", {})
    conflict_field_schema = (conflict_schema.get("properties") or {}).get("field", {})
    raw_conflict_fields = conflict_field_schema.get("enum", [])
    conflict_fields = (
        set(raw_conflict_fields)
        if isinstance(raw_conflict_fields, list)
        and all(isinstance(field, str) for field in raw_conflict_fields)
        else set()
    )
    if conflict_fields != VEHICLE_EVIDENCE_FIELDS:
        errors.append("vehicle_schema_conflict_enum_mismatch")

    vehicle_properties = vehicle_schema.get("properties") or {}

    catalog_schema = vehicle_properties.get("catalog")
    catalog_properties = catalog_schema.get("properties") if isinstance(catalog_schema, dict) else None
    catalog_required = catalog_schema.get("required") if isinstance(catalog_schema, dict) else None
    if (
        not isinstance(catalog_schema, dict)
        or catalog_schema.get("type") != "object"
        or catalog_schema.get("additionalProperties") is not False
        or not isinstance(catalog_properties, dict)
        or not {"version", "market"}.issubset(catalog_properties)
        or not isinstance(catalog_required, list)
        or not {"version", "market"}.issubset(catalog_required)
    ):
        errors.append("vehicle_schema_catalog_shape_mismatch")

    vehicle_object_schema = vehicle_properties.get("vehicle")
    vehicle_object_properties = (
        vehicle_object_schema.get("properties")
        if isinstance(vehicle_object_schema, dict) else None
    )
    vehicle_object_required = (
        vehicle_object_schema.get("required")
        if isinstance(vehicle_object_schema, dict) else None
    )
    expected_vehicle_fields = {
        "brand_id", "series_id", "model_id", "model_year", "production_date",
        "energy_type", "engine_code", "powertrain_code", "transmission_code",
        "chassis_code", "variant_id", "trim", "options",
    }
    if (
        not isinstance(vehicle_object_schema, dict)
        or vehicle_object_schema.get("type") != "object"
        or vehicle_object_schema.get("additionalProperties") is not False
        or not isinstance(vehicle_object_properties, dict)
        or not expected_vehicle_fields.issubset(vehicle_object_properties)
        or not isinstance(vehicle_object_required, list)
        or not expected_vehicle_fields.issubset(vehicle_object_required)
    ):
        errors.append("vehicle_schema_nested_vehicle_shape_mismatch")

    options_schema = (
        vehicle_object_properties.get("options", {})
        if isinstance(vehicle_object_properties, dict) else {}
    )
    options_items_schema = (
        options_schema.get("items", {})
        if isinstance(options_schema, dict) else {}
    )
    if (
        not isinstance(options_schema, dict)
        or options_schema.get("type") != "array"
        or options_schema.get("uniqueItems") is not True
        or not isinstance(options_items_schema, dict)
        or options_items_schema.get("type") != "string"
        or options_items_schema.get("minLength") != 1
    ):
        errors.append("vehicle_schema_options_items_mismatch")

    evidence_array_schema = vehicle_properties.get("field_evidence")
    evidence_array_items = (
        evidence_array_schema.get("items")
        if isinstance(evidence_array_schema, dict) else None
    )
    if (
        not isinstance(evidence_array_schema, dict)
        or evidence_array_schema.get("type") != "array"
        or not isinstance(evidence_array_items, dict)
        or evidence_array_items.get("$ref") != "#/$defs/fieldEvidence"
    ):
        errors.append("vehicle_schema_evidence_array_shape_mismatch")

    evidence_required = evidence_schema.get("required")
    if (
        evidence_schema.get("type") != "object"
        or evidence_schema.get("additionalProperties") is not False
        or not isinstance(evidence_required, list)
        or not {
            "field", "value", "status", "source_system", "source_record_id",
            "source_version", "observed_at", "valid_until",
        }.issubset(evidence_required)
    ):
        errors.append("vehicle_schema_evidence_object_shape_mismatch")

    conflict_array_schema = vehicle_properties.get("conflicts")
    conflict_array_items = (
        conflict_array_schema.get("items")
        if isinstance(conflict_array_schema, dict) else None
    )
    if (
        not isinstance(conflict_array_schema, dict)
        or conflict_array_schema.get("type") != "array"
        or not isinstance(conflict_array_items, dict)
        or conflict_array_items.get("$ref") != "#/$defs/fieldConflict"
    ):
        errors.append("vehicle_schema_conflict_array_shape_mismatch")

    vin_handling_schema = vehicle_properties.get("vin_handling") or {}
    vin_handling_properties = vin_handling_schema.get("properties") or {}
    raw_vin_rule = vin_handling_properties.get("raw_vin_in_knowledge_service") or {}
    if raw_vin_rule.get("const") is not False:
        errors.append("vehicle_schema_raw_vin_must_remain_disabled")

    expected_vin_provenance_pairs = {
        ("decoder_system", "decode_reference"),
        ("decode_reference", "decoder_system"),
    }
    actual_vin_provenance_pairs: set[tuple[str, str]] = set()
    vin_guards = vehicle_schema.get("allOf")
    if not isinstance(vin_guards, list) or len(vin_guards) != 2:
        errors.append("vehicle_schema_vin_provenance_guard_count_mismatch")
    else:
        for guard in vin_guards:
            if not isinstance(guard, dict):
                continue
            condition = guard.get("if") or {}
            condition_properties = condition.get("properties") or {}
            condition_vin = condition_properties.get("vin_handling") or {}
            condition_vin_properties = condition_vin.get("properties") or {}
            condition_vin_required = condition_vin.get("required") or []
            source_field = next((
                field for field in ("decoder_system", "decode_reference")
                if field in condition_vin_required
                and (condition_vin_properties.get(field) or {}).get("type") == "string"
                and (condition_vin_properties.get(field) or {}).get("minLength") == 1
            ), None)
            then_vin = (
                (guard.get("then") or {}).get("properties", {}).get("vin_handling") or {}
            )
            then_vin_properties = then_vin.get("properties") or {}
            target_field = (
                "decode_reference" if source_field == "decoder_system"
                else "decoder_system" if source_field == "decode_reference"
                else None
            )
            target_schema = then_vin_properties.get(target_field) or {} if target_field else {}
            if (
                source_field
                and target_field
                and "vin_handling" in (condition.get("required") or [])
                and then_vin.get("type") == "object"
                and target_field in (then_vin.get("required") or [])
                and target_schema.get("type") == "string"
                and target_schema.get("minLength") == 1
            ):
                actual_vin_provenance_pairs.add((source_field, target_field))
        if actual_vin_provenance_pairs != expected_vin_provenance_pairs:
            errors.append("vehicle_schema_vin_provenance_pair_mismatch")

    rights_schema = schemas.get("rights", {})
    rights_defs = rights_schema.get("$defs") or {}
    status_schema = rights_defs.get("rightsStatus") or {}
    raw_statuses = status_schema.get("enum", [])
    if (
        not isinstance(raw_statuses, list)
        or not all(isinstance(status, str) for status in raw_statuses)
        or len(raw_statuses) != len(set(raw_statuses))
        or set(raw_statuses) != RIGHTS_STATUSES
    ):
        errors.append("rights_schema_status_enum_mismatch")

    use_schema = rights_defs.get("allowedUse") or {}
    expected_uses = set(PROCESSING_SCOPE_FIELDS) | {"internal_read"}
    raw_uses = use_schema.get("enum", [])
    if (
        not isinstance(raw_uses, list)
        or not all(isinstance(use, str) for use in raw_uses)
        or len(raw_uses) != len(set(raw_uses))
        or set(raw_uses) != expected_uses
    ):
        errors.append("rights_schema_allowed_uses_drift_from_candidate_checker")

    rights_properties = rights_schema.get("properties") or {}
    processing_schema = rights_properties.get("processing_scope") or {}
    processing_properties = processing_schema.get("properties") or {}
    expected_processing_properties = set(PROCESSING_SCOPE_FIELDS.values()) | {
        "storage_regions", "subprocessors",
    }
    if not isinstance(processing_properties, dict) or set(processing_properties) != expected_processing_properties:
        errors.append("rights_schema_processing_scope_field_drift_from_candidate_checker")

    cross_field_guards = rights_schema.get("allOf")
    if not isinstance(cross_field_guards, list) or len(cross_field_guards) != 16:
        errors.append("rights_schema_cross_field_guard_count_mismatch")
    else:
        approved_guard = cross_field_guards[0]
        approved_if = approved_guard.get("if", {})
        approved_if_status = (
            approved_if.get("properties", {}).get("review", {}).get("properties", {}).get("status", {})
        )
        if (
            approved_if_status.get("const") != "approved"
            or "review" not in approved_if.get("required", [])
            or "status" not in approved_if.get("properties", {}).get("review", {}).get("required", [])
        ):
            errors.append("rights_schema_approved_review_gate_missing")

        approved_properties = approved_guard.get("then", {}).get("properties", {})
        approved_review = approved_properties.get("review", {}).get("properties", {})
        expected_review_constraints = {
            "reviewer_role": {"type": "string", "minLength": 1},
            "reviewed_at": {"type": "string", "format": "date-time"},
            "decision_reference": {"type": "string", "minLength": 1},
        }
        for field, constraints in expected_review_constraints.items():
            actual = approved_review.get(field)
            if actual is None:
                errors.append(f"rights_schema_approved_review_evidence_missing:{field}")
            elif not isinstance(actual, dict) or any(actual.get(key) != value for key, value in constraints.items()):
                errors.append(f"rights_schema_approved_review_evidence_invalid:{field}")

        for field in ("rightsholder", "licensor"):
            actual = approved_properties.get(field)
            if not isinstance(actual, dict) or actual.get("type") != "string" or actual.get("minLength") != 1:
                errors.append(f"rights_schema_approved_identity_field_invalid:{field}")

        approved_asset_scope = approved_properties.get("asset_scope", {})
        approved_asset_props = approved_asset_scope.get("properties", {})
        content_version = approved_asset_props.get("content_version", {})
        if not isinstance(content_version, dict) or content_version.get("type") != "string" or content_version.get("minLength") != 1:
            errors.append("rights_schema_approved_content_version_must_be_nonempty")
        asset_alternatives = approved_asset_scope.get("anyOf", [])
        has_asset_id = any(
            isinstance(branch, dict)
            and "asset_id" in branch.get("required", [])
            and branch.get("properties", {}).get("asset_id", {}).get("type") == "string"
            and branch.get("properties", {}).get("asset_id", {}).get("minLength") == 1
            for branch in asset_alternatives
        )
        has_collection_id = any(
            isinstance(branch, dict)
            and "source_collection_id" in branch.get("required", [])
            and branch.get("properties", {}).get("source_collection_id", {}).get("type") == "string"
            and branch.get("properties", {}).get("source_collection_id", {}).get("minLength") == 1
            for branch in asset_alternatives
        )
        if not has_asset_id or not has_collection_id:
            errors.append("rights_schema_approved_asset_scope_must_be_specific")

        approved_basis = approved_properties.get("license_basis", {}).get("properties", {})
        expected_basis_constraints = {
            "basis_type": {"type": "string", "minLength": 1},
            "reference_id": {"type": "string", "minLength": 1},
            "effective_from": {"type": "string", "format": "date-time"},
            "effective_until": {"type": "string", "format": "date-time"},
        }
        for field, constraints in expected_basis_constraints.items():
            actual = approved_basis.get(field)
            if not isinstance(actual, dict) or any(actual.get(key) != value for key, value in constraints.items()):
                errors.append(f"rights_schema_approved_license_basis_field_invalid:{field}")

        approved_territories = approved_basis.get("territories", {})
        if (
            not isinstance(approved_territories, dict)
            or approved_territories.get("minItems") != 1
            or approved_territories.get("uniqueItems") is not True
        ):
            errors.append("rights_schema_approved_territories_must_be_nonempty")

        approved_uses = approved_properties.get("allowed_uses", {})
        if (
            not isinstance(approved_uses, dict)
            or approved_uses.get("minItems") != 1
            or approved_uses.get("uniqueItems") is not True
        ):
            errors.append("rights_schema_approved_allowed_uses_must_be_nonempty")

        approved_scope = approved_properties.get("processing_scope", {}).get("properties", {})
        approved_storage_regions = approved_scope.get("storage_regions", {})
        if (
            not isinstance(approved_storage_regions, dict)
            or approved_storage_regions.get("minItems") != 1
            or approved_storage_regions.get("uniqueItems") is not True
        ):
            errors.append("rights_schema_approved_storage_regions_must_be_nonempty")

        pending_guard = cross_field_guards[1]
        pending_if = pending_guard.get("if", {})
        pending_if_status = (
            pending_if.get("properties", {}).get("review", {}).get("properties", {}).get("status", {})
        )
        if (
            pending_if_status.get("not", {}).get("const") != "approved"
            or "review" not in pending_if.get("required", [])
            or "status" not in pending_if.get("properties", {}).get("review", {}).get("required", [])
        ):
            errors.append("rights_schema_nonapproved_review_gate_missing")

        pending_then = pending_guard.get("then", {}).get("properties", {})
        if pending_then.get("allowed_uses", {}).get("maxItems") != 0:
            errors.append("rights_schema_nonapproved_status_must_block_uses")
        pending_scope = pending_then.get("processing_scope", {}).get("properties", {})
        for field in PROCESSING_SCOPE_FIELDS.values():
            if pending_scope.get(field, {}).get("not", {}).get("const") is not True:
                errors.append(f"rights_schema_nonapproved_status_must_block_scope:{field}")

        allowed_use_guards: set[str] = set()
        enabled_scope_guards: set[str] = set()
        for guard in cross_field_guards[2:]:
            condition = guard.get("if", {}).get("properties", {})
            allowed_uses = condition.get("allowed_uses", {}).get("contains", {}).get("const")
            scope_properties = condition.get("processing_scope", {}).get("properties", {})
            enabled_fields = {
                field for field, rule in scope_properties.items()
                if isinstance(rule, dict) and rule.get("const") is True
            }
            then_properties = guard.get("then", {}).get("properties", {})
            if isinstance(allowed_uses, str):
                target = (
                    then_properties.get("processing_scope", {})
                    .get("properties", {}).get(allowed_uses, {})
                )
                if target.get("const") is True:
                    allowed_use_guards.add(allowed_uses)
            elif len(enabled_fields) == 1:
                field = next(iter(enabled_fields))
                target = then_properties.get("allowed_uses", {}).get("contains", {}).get("const")
                if target == field:
                    enabled_scope_guards.add(field)
        expected_scope_uses = set(PROCESSING_SCOPE_FIELDS.values())
        if allowed_use_guards != expected_scope_uses:
            errors.append("rights_schema_use_to_scope_guard_mismatch")
        if enabled_scope_guards != expected_scope_uses:
            errors.append("rights_schema_scope_to_use_guard_mismatch")

    authority_schema = schemas.get("authority", {})
    authority_defs = authority_schema.get("$defs") or {}

    source_type_enum_schema = authority_defs.get("sourceTypeEnum") or {}
    raw_source_types = source_type_enum_schema.get("enum", [])
    if (
        not isinstance(raw_source_types, list)
        or not all(isinstance(value, str) for value in raw_source_types)
        or len(raw_source_types) != len(set(raw_source_types))
        or set(raw_source_types) != set(SOURCE_TYPE_PRIORITY)
    ):
        errors.append("authority_schema_source_type_enum_mismatch")

    basis_enum_schema = authority_defs.get("classificationBasisTypeEnum") or {}
    raw_basis_types = basis_enum_schema.get("enum", [])
    if (
        not isinstance(raw_basis_types, list)
        or not all(isinstance(value, str) for value in raw_basis_types)
        or len(raw_basis_types) != len(set(raw_basis_types))
        or set(raw_basis_types) != CLASSIFICATION_BASIS_TYPES
    ):
        errors.append("authority_schema_classification_basis_enum_mismatch")

    review_status_schema = authority_defs.get("authorityReviewStatus") or {}
    raw_authority_statuses = review_status_schema.get("enum", [])
    if (
        not isinstance(raw_authority_statuses, list)
        or not all(isinstance(status, str) for status in raw_authority_statuses)
        or set(raw_authority_statuses) != RIGHTS_STATUSES
    ):
        errors.append("authority_schema_review_status_enum_mismatch")

    authority_properties = authority_schema.get("properties") or {}
    priority_schema = authority_properties.get("source_priority") or {}
    if (
        priority_schema.get("type") != ["integer", "null"]
        or priority_schema.get("minimum") != 1
        or priority_schema.get("maximum") != 5
    ):
        errors.append("authority_schema_priority_range_mismatch")

    authority_guards = authority_schema.get("allOf")
    if not isinstance(authority_guards, list) or len(authority_guards) != 7:
        errors.append("authority_schema_guard_count_mismatch")
    else:
        approved_guard = authority_guards[0]
        approved_if = approved_guard.get("if", {})
        approved_if_status = (
            approved_if.get("properties", {}).get("review", {}).get("properties", {}).get("status", {})
        )
        if (
            approved_if_status.get("const") != "approved"
            or "review" not in approved_if.get("required", [])
        ):
            errors.append("authority_schema_approved_review_gate_missing")
        else:
            approved_properties = approved_guard.get("then", {}).get("properties", {})
            approved_review = approved_properties.get("review", {}).get("properties", {})
            expected_review_constraints = {
                "reviewer_role": {"type": "string", "minLength": 1},
                "reviewed_at": {"type": "string", "format": "date-time"},
                "decision_reference": {"type": "string", "minLength": 1},
            }
            for field, constraints in expected_review_constraints.items():
                actual = approved_review.get(field)
                if actual is None:
                    errors.append(f"authority_schema_approved_review_evidence_missing:{field}")
                elif not isinstance(actual, dict) or any(
                    actual.get(key) != value for key, value in constraints.items()
                ):
                    errors.append(f"authority_schema_approved_review_evidence_invalid:{field}")

            approved_source_ref = approved_properties.get("source_ref", {})
            approved_ref_required = (
                approved_source_ref.get("required") if isinstance(approved_source_ref, dict) else None
            )
            approved_ref_properties = (
                approved_source_ref.get("properties") if isinstance(approved_source_ref, dict) else None
            )
            ref_specific = (
                isinstance(approved_ref_required, list)
                and isinstance(approved_ref_properties, dict)
                and set(SOURCE_REF_FIELDS).issubset(approved_ref_required)
                and all(
                    isinstance(approved_ref_properties.get(field), dict)
                    and approved_ref_properties[field].get("type") == "string"
                    and approved_ref_properties[field].get("minLength") == 1
                    for field in SOURCE_REF_FIELDS
                )
            )
            if not ref_specific:
                errors.append("authority_schema_approved_source_ref_must_be_specific")

            approved_source_type = approved_properties.get("source_type") or {}
            if approved_source_type.get("type") != "string":
                errors.append("authority_schema_approved_source_type_must_be_present")
            approved_source_priority = approved_properties.get("source_priority") or {}
            if approved_source_priority.get("type") != "integer":
                errors.append("authority_schema_approved_source_priority_must_be_present")

            approved_basis = approved_properties.get("classification_basis", {})
            approved_basis_required = (
                approved_basis.get("required") if isinstance(approved_basis, dict) else None
            )
            approved_basis_properties = (
                approved_basis.get("properties") if isinstance(approved_basis, dict) else None
            )
            basis_specific = (
                isinstance(approved_basis_required, list)
                and isinstance(approved_basis_properties, dict)
                and {"basis_type", "reference_id"}.issubset(approved_basis_required)
                and all(
                    isinstance(approved_basis_properties.get(field), dict)
                    and approved_basis_properties[field].get("type") == "string"
                    and approved_basis_properties[field].get("minLength") == 1
                    for field in ("basis_type", "reference_id")
                )
            )
            if not basis_specific:
                errors.append("authority_schema_approved_classification_basis_must_be_specific")

        pending_guard = authority_guards[1]
        pending_if = pending_guard.get("if", {})
        pending_if_status = (
            pending_if.get("properties", {}).get("review", {}).get("properties", {}).get("status", {})
        )
        pending_then_properties = pending_guard.get("then", {}).get("properties", {})

        def _requires_null(properties: dict[str, Any], field: str) -> bool:
            rule = properties.get(field)
            return isinstance(rule, dict) and "const" in rule and rule["const"] is None

        pending_basis_properties = (
            pending_then_properties.get("classification_basis", {}).get("properties", {})
        )
        if (
            pending_if_status.get("not", {}).get("const") != "approved"
            or "review" not in pending_if.get("required", [])
            or not _requires_null(pending_then_properties, "source_type")
            or not _requires_null(pending_then_properties, "source_priority")
            or not _requires_null(pending_basis_properties, "basis_type")
            or not _requires_null(pending_basis_properties, "reference_id")
        ):
            errors.append("authority_schema_nonapproved_classification_gate_missing")

        priority_guards: set[tuple[str, int]] = set()
        for guard in authority_guards[2:]:
            condition_type = (
                guard.get("if", {}).get("properties", {}).get("source_type", {}).get("const")
            )
            then_priority = (
                guard.get("then", {}).get("properties", {}).get("source_priority", {}).get("const")
            )
            if (
                isinstance(condition_type, str)
                and isinstance(then_priority, int)
                and not isinstance(then_priority, bool)
            ):
                priority_guards.add((condition_type, then_priority))
        if priority_guards != set(SOURCE_TYPE_PRIORITY.items()):
            errors.append("authority_schema_type_priority_guard_mismatch")

    return list(dict.fromkeys(errors))


def main() -> int:
    errors = validate_draft_examples() + validate_draft_schema_markers()
    if errors:
        for error in errors:
            print(f"FAIL {error}")
        return 1
    print("PASS vehicle example remains draft, unknown, and without fabricated evidence")
    print("PASS rights example remains draft, not_recorded, and without permitted uses")
    print("PASS authority example remains draft, not_recorded, and without any source classification")
    print("PASS vehicle/rights/authority JSON Schemas remain DRAFT, runtime-disabled, and aligned with candidate rules")
    print("PASS runtime guard: these candidate rules do not enable production use")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
