# Retrieval benchmark fixture

`retrieval_benchmark.jsonl` is the candidate acceptance manifest intended for version control. It is currently untracked and unstaged, so it is not yet part of Git history or reproducible from other clones. It contains query/expectation metadata only; it is not a repair manual, a source of repair facts, or evidence of license/production rights.

## Source-priority semantics

The repository's truth policy ranks sources from `1` (strongest: OEM repair/workshop/wiring manual or official specification) through `5` (weakest: forum/community/unverified notes). Therefore `max_source_priority` is the strongest allowed numeric value: a result with priority `2` fails a case requiring `max_source_priority: 1`. A missing priority is a failure, not an implicit default. The old field `source_priority_min` is rejected explicitly because its direction conflicts with the verifier's established semantics.

The numeric value must come from traceable document metadata/registry. Do not infer OEM status from a filename, URI prefix, or a document's topical wording.

## Local corpus dependency and known blockers

The chunk corpus under `data/local-pipeline-demo/` is intentionally local and ignored by Git. Run the benchmark with that corpus when available:

```bash
.venv/bin/python scripts/run_retrieval_benchmark.py
```

The default case manifest is in a non-ignored path but remains untracked/unstaged until a separate Git review and approved staging step; the local chunk data is not tracked. The current corpus does not carry `source_priority` or `source_type` metadata. The local `data/registry/document_registry.jsonl` has 67 records but no `source_type`, `source_priority`, `rights_status`, or `license_status` fields, and none of its records match the local BMW demo sources. The 307-row `data/raw-docs/index.jsonl` is a locator/catalog index and has none of those authority fields either. Do not infer priority from `doc_type`, `review_status`, filename, URI, or topical wording.

The retriever now gives a small additional relevance bonus when both the chunk and document are classified as `fault_code`; this makes the dedicated `b48-fault-codes` chunk outrank a P0171 fragment embedded in a general repair-manual smoke PDF. This is relevance ranking only, not proof of source authority or licensing. The BMW priority gate remains blocked until a traceable source-authority record is approved. The four electrical cases must remain blocked until an authorized, traceable, vehicle-specific source supplies the exact F10, EPB-C1, relay R1, and ground point G104 references. Do not add fabricated repair text or assign priority based only on a filename.

The DTC case expects the dedicated `b48-fault-codes` source identifier based on the local normalized document metadata. This is a retrieval-source expectation only; it does not establish that the source is OEM, independently verified, or licensed for production use.