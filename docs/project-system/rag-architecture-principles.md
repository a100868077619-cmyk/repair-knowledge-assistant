# RAG Architecture Principles For Repair Knowledge

This document captures retrieval and vector-search lessons that should guide the
project as it grows beyond the local MVP.

## 1. Separate Identity, Intent, And Evidence

A repair query contains different kinds of meaning:

- vehicle identity: brand, series, model, year, engine, market
- repair intent: system, subsystem, component, material type
- constraints: symptoms, DTC, configuration, year, page labels
- evidence: concrete source pages/chunks that can support an answer

Do not let one embedding search solve all of these. Parse identity and intent
first, then search evidence.

## 2. Metadata Filtering Is Not Optional

Vector similarity alone will confuse similar models, years, engines, and
systems. Use metadata as hard or soft filters:

- hard filters for explicit incompatible brand/model/engine/year when known
- soft filters when metadata is incomplete but alias/context suggests relevance
- conflict detection when upload path and content disagree

## 3. Hybrid Retrieval Beats Single-Mode Retrieval

Use multiple retrieval channels:

- lexical/BM25 for exact repair terms, DTCs, connector IDs, model codes, torque
  values, and page labels
- vector retrieval for natural-language descriptions and symptoms
- structured catalog matching for vehicle and repair system intent
- material-unit lookup for known complete page groups

Rerank should combine these signals rather than trusting a single score.

## 4. Complete Units Beat Isolated Chunks

Repair users need complete output:

- procedures with warnings and preconditions
- specification tables with headers and units
- wiring diagrams with page image and connector context
- ECU terminal references across all relevant pages
- diagnostic trees with symptom, cause, and checks

Chunking may store small units for recall, but final evidence should assemble
complete material units.

## 5. Provenance Drives Trust

Every indexed item should preserve:

- source URI and file
- page start/end
- parser and chunker version
- OCR/parser confidence
- source type and source priority
- vehicle applicability
- catalog matching confidence
- review status

If provenance is weak, answer confidence must be weak.

## 6. Benchmarks Are Product Memory

Each verified or failed real query should become a benchmark case:

- query
- expected source document/pages
- expected answer or expected refusal
- vehicle intent
- repair intent
- evidence requirements
- known failure mode

Regression tests should run before retrieval, chunking, catalog, or parser
changes are committed.

## 7. Observability Before Autonomy

Before adding autonomous optimization, record traces:

- parsed query intent
- filters applied
- candidate counts
- sparse/vector/material-unit scores
- rerank score details
- verifier outcome
- final evidence ids

Only optimize automatically when traces and benchmarks can catch regressions.
