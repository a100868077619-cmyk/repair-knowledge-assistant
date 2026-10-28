import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import test from "node:test";

const require = createRequire(import.meta.url);
const Ajv2020 = require("ajv/dist/2020");
const addFormats = require("ajv-formats");
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const readJson = (relativePath) => JSON.parse(readFileSync(path.join(root, relativePath), "utf8"));
const vehicleSchema = readJson("docs/contracts/vehicle-applicability.schema.draft.json");
const rightsSchema = readJson("docs/contracts/source-rights.schema.draft.json");
const vehicleExample = readJson("docs/contracts/vehicle-applicability-contract-draft.example.json");
const vehicleCandidateFixture = readJson("docs/contracts/vehicle-applicability-candidate.synthetic.test.json");
const rightsExample = readJson("docs/contracts/source-rights-contract-draft.example.json");
const rightsCandidateFixture = readJson("docs/contracts/source-rights-candidate.synthetic.test.json");

const ajv = new Ajv2020({ allErrors: true, strict: true });
addFormats(ajv);
ajv.addKeyword({ keyword: "x-contract-status", schemaType: "string" });
ajv.addKeyword({ keyword: "x-runtime-enabled", schemaType: "boolean" });
const validateVehicle = ajv.compile(vehicleSchema);
const validateRights = ajv.compile(rightsSchema);

function clone(value) {
  return structuredClone(value);
}

function errorText(validate) {
  return (validate.errors ?? []).map((error) => `${error.instancePath || "/"} ${error.keyword}`).join("; ");
}

function assertRejected(validate, value, label) {
  assert.equal(validate(value), false, `${label} should be rejected`);
  assert.ok(validate.errors?.length, `${label} should expose validation errors`);
}

function syntheticVehicleRecord() {
  return clone(vehicleCandidateFixture);
}
function syntheticPendingRightsRecord() {
  const record = clone(rightsExample);
  record.source_record_id = "synthetic-source-record";
  record.asset_scope = { asset_id: "synthetic-asset", content_version: "synthetic-v1", source_collection_id: null };
  record.rightsholder = "Synthetic rights holder";
  record.licensor = "Synthetic licensor";
  record.license_basis = {
    basis_type: "synthetic-fixture-only", reference_id: "synthetic-license-ref",
    effective_from: "2026-01-01T00:00:00Z", effective_until: "2027-01-01T00:00:00Z",
    territories: ["CN"],
  };
  record.allowed_uses = [];
  record.processing_scope.original_page_display = null;  record.allowed_uses = [];
  record.processing_scope.storage_regions = ["CN"];
  record.processing_scope.original_page_display = null;
  record.review.status = "pending_review";
  return record;
}

test("both checked-in examples validate while remaining draft and disabled", () => {
  assert.equal(validateVehicle(vehicleExample), true, errorText(validateVehicle));
  assert.equal(validateRights(rightsExample), true, errorText(validateRights));
  for (const schema of [vehicleSchema, rightsSchema]) {
    assert.equal(schema["x-contract-status"], "DRAFT");
    assert.equal(schema["x-runtime-enabled"], false);
    assert.equal(schema.properties.approval_status.const, "draft");
    assert.equal(schema.properties.runtime_enabled.const, false);
  }
});

test("shared synthetic rights candidate validates structurally but remains draft and non-runtime", () => {
  assert.equal(validateRights(rightsCandidateFixture), true, errorText(validateRights));
  assert.equal(rightsCandidateFixture.approval_status, "draft");
  assert.equal(rightsCandidateFixture.runtime_enabled, false);
  assert.equal(rightsCandidateFixture.review.status, "approved");
  assert.ok(rightsCandidateFixture.notes.some((note) => note.includes("SYNTHETIC TEST FIXTURE ONLY")));
});

test("vehicle schema accepts a complete synthetic shape without asserting real-world fit", () => {
  const sample = syntheticVehicleRecord();
  assert.equal(validateVehicle(sample), true, errorText(validateVehicle));
  assert.equal(sample.approval_status, "draft");
  assert.equal(sample.runtime_enabled, false);
});

test("vehicle schema rejects raw VIN transfer and partial decoder provenance", () => {
  const rawVinTransfer = syntheticVehicleRecord();
  rawVinTransfer.vin_handling.raw_vin_in_knowledge_service = true;
  assertRejected(validateVehicle, rawVinTransfer, "raw VIN must not enter knowledge service");

  const partialDecoderProvenance = syntheticVehicleRecord();
  partialDecoderProvenance.vin_handling.decoder_system = "synthetic-decoder-only";
  assertRejected(validateVehicle, partialDecoderProvenance, "decoder system requires a decode reference");

  const partialDecodeReference = syntheticVehicleRecord();
  partialDecodeReference.vin_handling.decode_reference = "synthetic-decode-reference";
  assertRejected(validateVehicle, partialDecodeReference, "decode reference requires a decoder system");
});

test("shared synthetic vehicle candidate validates but remains draft and VIN-minimized", () => {
  assert.equal(validateVehicle(vehicleCandidateFixture), true, errorText(validateVehicle));
  assert.equal(vehicleCandidateFixture.approval_status, "draft");
  assert.equal(vehicleCandidateFixture.runtime_enabled, false);
  assert.equal(vehicleCandidateFixture.vin_handling.raw_vin_in_knowledge_service, false);
  assert.ok(vehicleCandidateFixture.notes.some((note) => note.includes("SYNTHETIC TEST FIXTURE ONLY")));
});

test("shared synthetic vehicle candidate rejects contract identity and state drift", () => {
  const wrongContractId = clone(vehicleCandidateFixture);
  wrongContractId.contract_id = "unreviewed-contract";
  assertRejected(validateVehicle, wrongContractId, "unknown contract id");

  const wrongContractVersion = clone(vehicleCandidateFixture);
  wrongContractVersion.contract_version = "latest";
  assertRejected(validateVehicle, wrongContractVersion, "non-draft contract version");

  const wrongApprovalState = clone(vehicleCandidateFixture);
  wrongApprovalState.approval_status = "approved";
  assertRejected(validateVehicle, wrongApprovalState, "non-draft approval state");

  const runtimeEnabled = clone(vehicleCandidateFixture);
  runtimeEnabled.runtime_enabled = true;
  assertRejected(validateVehicle, runtimeEnabled, "runtime enablement");
});

test("vehicle schema is structural: semantic evidence gaps remain for the Python candidate checker", () => {
  const missingEvidence = clone(vehicleCandidateFixture);
  missingEvidence.field_evidence = missingEvidence.field_evidence.filter((item) => item.field !== "series_id");
  assert.equal(validateVehicle(missingEvidence), true, "schema permits incomplete evidence arrays; candidate checker must block");

  const expiredEvidence = clone(vehicleCandidateFixture);
  expiredEvidence.field_evidence[0].valid_until = "2026-01-01T00:00:00Z";
  assert.equal(validateVehicle(expiredEvidence), true, "schema validates date shape, not time-relative expiry");

  const explicitConflict = clone(vehicleCandidateFixture);
  explicitConflict.conflicts = [{ field: "model_year", source_values: ["2024", "2025"] }];
  assert.equal(validateVehicle(explicitConflict), true, "schema validates conflict shape but does not resolve conflicts");

  const missingField = clone(vehicleCandidateFixture);
  delete missingField.vehicle.model_year;
  assertRejected(validateVehicle, missingField, "missing required vehicle field");

  const unknownEvidenceField = clone(vehicleCandidateFixture);
  unknownEvidenceField.field_evidence[0].field = "unregistered_vehicle_field";
  assertRejected(validateVehicle, unknownEvidenceField, "unknown evidence field");
});

test("vehicle schema requires source metadata strings and leaves version policy unresolved", () => {
  const wrongSourceSystemType = clone(vehicleCandidateFixture);
  wrongSourceSystemType.field_evidence[0].source_system = 123;
  assertRejected(validateVehicle, wrongSourceSystemType, "numeric source_system");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/source_system" && error.keyword === "type"),
    "source_system type failure should expose a stable Ajv path and keyword"
  );

  const nullSourceRecordId = clone(vehicleCandidateFixture);
  nullSourceRecordId.field_evidence[0].source_record_id = null;
  assertRejected(validateVehicle, nullSourceRecordId, "null source_record_id");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/source_record_id" && error.keyword === "type"),
    "source_record_id type failure should expose a stable Ajv path and keyword"
  );

  const blankSourceVersion = clone(vehicleCandidateFixture);
  blankSourceVersion.field_evidence[0].source_version = "  ";
  assertRejected(validateVehicle, blankSourceVersion, "blank source_version");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/source_version" && error.keyword === "pattern"),
    "blank source_version should expose a stable Ajv path and keyword"
  );

  const driftedSourceVersion = clone(vehicleCandidateFixture);
  driftedSourceVersion.field_evidence[0].source_version = "fixture-v2";
  assert.equal(validateVehicle(driftedSourceVersion), true, "a non-empty version remains structurally valid without an approved comparison policy");
  assert.equal(driftedSourceVersion.runtime_enabled, false);
});

test("vehicle schema enforces nested object and array structure", () => {
  const missingCatalogMarket = clone(vehicleCandidateFixture);
  delete missingCatalogMarket.catalog.market;
  assertRejected(validateVehicle, missingCatalogMarket, "missing nested catalog market");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/catalog" && error.keyword === "required"),
    "nested required property should report the containing object path"
  );

  const wrongVehicleFieldType = clone(vehicleCandidateFixture);
  wrongVehicleFieldType.vehicle.brand_id = [];
  assertRejected(validateVehicle, wrongVehicleFieldType, "array brand_id");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/vehicle/brand_id" && error.keyword === "anyOf"),
    "vehicle field union type failure should retain the nested field path"
  );

  const wrongOptionItemType = clone(vehicleCandidateFixture);
  wrongOptionItemType.vehicle.options = ["synthetic-option", 7];
  assertRejected(validateVehicle, wrongOptionItemType, "non-string vehicle option");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/vehicle/options/1" && error.keyword === "type"),
    "array item type failure should identify the exact item"
  );

  const wrongEvidenceItemType = clone(vehicleCandidateFixture);
  wrongEvidenceItemType.field_evidence[0] = null;
  assertRejected(validateVehicle, wrongEvidenceItemType, "null evidence item");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0" && error.keyword === "type"),
    "evidence item type failure should identify the array element"
  );

  const unknownNestedProperty = clone(vehicleCandidateFixture);
  unknownNestedProperty.vehicle.unreviewed_override = true;
  assertRejected(validateVehicle, unknownNestedProperty, "unknown nested vehicle property");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/vehicle" && error.keyword === "additionalProperties"),
    "unknown nested properties should report the containing object path"
  );
});

test("Ajv rejects the nested unknown override used in the semantic-only assessment boundary test", () => {
  const malformed = clone(vehicleCandidateFixture);
  malformed.vehicle.unreviewed_override = true;
  assertRejected(validateVehicle, malformed, "nested override despite otherwise complete candidate evidence");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/vehicle" && error.keyword === "additionalProperties"),
    "schema rejection must remain independent of Python semantic completeness"
  );
});

test("Ajv reports multiple structural errors by path without defining a formal error order", () => {
  const malformed = clone(vehicleCandidateFixture);
  malformed.vehicle.model_year = {};
  malformed.vehicle.options = [false];
  malformed.field_evidence[0].source_system = 17;
  malformed.field_evidence[0].observed_at = "not-a-date";

  assertRejected(validateVehicle, malformed, "multiple simultaneous structural errors");
  const pathsAndKeywords = (validateVehicle.errors ?? []).map((error) => [error.instancePath, error.keyword]);
  for (const expected of [
    ["/vehicle/model_year", "anyOf"],
    ["/vehicle/options/0", "type"],
    ["/field_evidence/0/source_system", "type"],
    ["/field_evidence/0/observed_at", "format"],
  ]) {
    assert.ok(
      pathsAndKeywords.some(([path, keyword]) => path === expected[0] && keyword === expected[1]),
      `expected Ajv diagnostic ${expected[0]} ${expected[1]}`
    );
  }
});

test("vehicle schema rejects missing fields, unknown evidence statuses, invalid timestamps and extra keys", () => {
  const missing = clone(vehicleExample);
  delete missing.vehicle;
  assertRejected(validateVehicle, missing, "missing vehicle");

  const unknownStatus = syntheticVehicleRecord();
  unknownStatus.field_evidence[0].status = "model_guessed";
  assertRejected(validateVehicle, unknownStatus, "unknown evidence status");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/status" && error.keyword === "enum"),
    "unknown evidence status should expose a stable Ajv path and keyword"
  );

  const invalidTime = syntheticVehicleRecord();
  invalidTime.field_evidence[0].observed_at = "not-a-date";
  assertRejected(validateVehicle, invalidTime, "invalid observed_at");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/observed_at" && error.keyword === "format"),
    "invalid timestamp should expose a stable Ajv path and keyword"
  );

  const timezoneLessTime = syntheticVehicleRecord();
  timezoneLessTime.field_evidence[0].observed_at = "2026-01-01T00:00:00";
  assertRejected(validateVehicle, timezoneLessTime, "timezone-less observed_at");
  assert.ok(
    validateVehicle.errors?.some((error) => error.instancePath === "/field_evidence/0/observed_at" && error.keyword === "format"),
    "timezone-less timestamp should expose a stable Ajv path and keyword"
  );

  const extraKey = clone(vehicleExample);
  extraKey.unreviewed_override = true;
  assertRejected(validateVehicle, extraKey, "unknown top-level property");

  const enabled = clone(vehicleExample);
  enabled.runtime_enabled = true;
  assertRejected(validateVehicle, enabled, "runtime enablement");
});

test("rights schema validates pending-review shape but never upgrades it to approval", () => {
  const sample = syntheticPendingRightsRecord();
  assert.equal(validateRights(sample), true, errorText(validateRights));
  assert.equal(sample.approval_status, "draft");
  assert.equal(sample.runtime_enabled, false);
  assert.equal(sample.review.status, "pending_review");
});

test("rights schema rejects unknown statuses/uses, invalid dates, wrong types and extra keys", () => {  const pendingUse = syntheticPendingRightsRecord();
  pendingUse.allowed_uses = ["original_page_display"];
  pendingUse.processing_scope.original_page_display = true;
  assertRejected(validateRights, pendingUse, "pending review cannot claim permitted use");

  const pendingScope = syntheticPendingRightsRecord();
  pendingScope.processing_scope.download = true;
  assertRejected(validateRights, pendingScope, "pending review cannot enable processing scope");

  const approvedWithoutReviewEvidence = syntheticPendingRightsRecord();
  approvedWithoutReviewEvidence.review.status = "approved";
  assertRejected(validateRights, approvedWithoutReviewEvidence, "approved status requires review evidence");

  const approvedUse = syntheticPendingRightsRecord();
  approvedUse.review.status = "approved";
  approvedUse.review.reviewer_role = "synthetic-reviewer";
  approvedUse.review.reviewed_at = "2026-01-01T00:00:00Z";
  approvedUse.review.decision_reference = "synthetic-decision-reference";
  approvedUse.allowed_uses = ["original_page_display"];
  approvedUse.processing_scope.original_page_display = true;
  assert.equal(validateRights(approvedUse), true, errorText(validateRights));
  assert.equal(approvedUse.approval_status, "draft");
  assert.equal(approvedUse.runtime_enabled, false);

  const missingStorageRegion = clone(approvedUse);
  missingStorageRegion.processing_scope.storage_regions = [];
  assertRejected(validateRights, missingStorageRegion, "approved use requires an explicit storage region");

  const missingTerritory = clone(approvedUse);
  missingTerritory.license_basis.territories = [];
  assertRejected(validateRights, missingTerritory, "approved use requires an explicit license territory");

  const missingUse = clone(approvedUse);
  missingUse.allowed_uses = [];
  assertRejected(validateRights, missingUse, "approved use requires at least one permitted use");

  const missingBasisType = clone(approvedUse);
  missingBasisType.license_basis.basis_type = null;
  assertRejected(validateRights, missingBasisType, "approved use requires a license basis type");

  const missingRightsholder = clone(approvedUse);
  missingRightsholder.rightsholder = null;
  assertRejected(validateRights, missingRightsholder, "approved use requires a rightsholder");

  const missingContentVersion = clone(approvedUse);
  missingContentVersion.asset_scope.content_version = null;
  assertRejected(validateRights, missingContentVersion, "approved use requires an asset content version");

  const mismatchedUse = clone(approvedUse);
  mismatchedUse.processing_scope.original_page_display = false;
  assertRejected(validateRights, mismatchedUse, "permitted use requires matching processing scope");

  const unlistedScope = clone(approvedUse);
  unlistedScope.allowed_uses = [];
  assertRejected(validateRights, unlistedScope, "enabled processing scope requires explicit use");

  const unknownStatus = syntheticPendingRightsRecord();
  unknownStatus.review.status = "implicitly_approved";
  assertRejected(validateRights, unknownStatus, "unknown rights status");

  const unknownUse = syntheticPendingRightsRecord();
  unknownUse.allowed_uses = ["all"];
  assertRejected(validateRights, unknownUse, "unknown allowed use");

  const invalidDate = syntheticPendingRightsRecord();
  invalidDate.license_basis.effective_until = "next year";
  assertRejected(validateRights, invalidDate, "invalid license end date");

  const wrongType = clone(rightsExample);
  wrongType.processing_scope.download = "yes";
  assertRejected(validateRights, wrongType, "wrong processing-scope type");

  const extraKey = clone(rightsExample);
  extraKey.review.legal_conclusion = "authorized";
  assertRejected(validateRights, extraKey, "unknown review property");

  const enabled = clone(rightsExample);
  enabled.runtime_enabled = true;
  assertRejected(validateRights, enabled, "runtime enablement");
});
