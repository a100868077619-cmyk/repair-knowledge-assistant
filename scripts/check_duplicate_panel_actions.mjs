import { evaluateDuplicateUploadAction } from "../apps/web-repair/duplicate-upload.js";

const candidate = {
  document_id: "doc_existing",
  title: "HAC-EPB维修手册（最新）",
  source_file: "HAC-EPB维修手册（最新）.pdf",
};

const checks = [
  {
    name: "continue",
    result: evaluateDuplicateUploadAction({
      hasFile: true,
      duplicateDecision: "continue",
      duplicateCandidates: [candidate],
      selectedCandidate: candidate,
    }),
    expectedAction: "upload",
  },
  {
    name: "reuse",
    result: evaluateDuplicateUploadAction({
      hasFile: true,
      duplicateDecision: "reuse",
      duplicateCandidates: [candidate],
      selectedCandidate: candidate,
    }),
    expectedAction: "reuse",
  },
  {
    name: "cancel",
    result: evaluateDuplicateUploadAction({
      hasFile: true,
      duplicateDecision: "cancel",
      duplicateCandidates: [candidate],
      selectedCandidate: candidate,
    }),
    expectedAction: "cancelled",
  },
];

console.log(JSON.stringify(checks, null, 2));

if (checks.some((item) => item.result.action !== item.expectedAction)) {
  process.exit(1);
}
