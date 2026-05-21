# Retrieval Truth Policy

This policy defines what a trustworthy repair answer means for this project.
It is a product and engineering constraint, not only a prompt guideline.

## Core Principle

The system must prefer a traceable, limited, and honest answer over a fluent but
unsupported answer. Repair instructions, torque values, capacities, wiring
details, diagnostic conclusions, and part compatibility must never be invented.

## Required Evidence

Every production repair answer must be grounded in retrieved source chunks. A
source chunk used as evidence should include:

- `source_uri`
- `source_file`
- `page_start` and `page_end`
- `brand`
- `model` when available
- `year` or year range when available
- `engine` or engine generation when relevant
- `system` and `subsystem` when available
- `doc_type`
- `section_title` when available
- `chunk_type`

If required evidence is missing, the answer must say that the source is
insufficient instead of filling the gap.

## Source Priority

When sources conflict, prefer sources in this order:

1. OEM repair manual, workshop manual, wiring manual, or official specification.
2. OEM technical service bulletin, recall, campaign, or service information.
3. Validated field case with clear vehicle applicability and outcome.
4. Parts catalog or service data provider with traceable source.
5. Forum, social media, chat, or unverified mechanic notes.

Forum/community content must not be presented as official repair standard. It
can only be used as weak supporting context and must be labeled as such.

## Vehicle Applicability

The system must not silently transfer evidence across incompatible vehicles.
Before using a chunk as evidence, verify the strongest available applicability
fields:

- brand
- model
- production year or year range
- engine code
- engine generation
- transmission
- market/region
- system/subsystem
- fault code or symptom

If a query specifies `BMW B48 2020`, evidence for another engine, generation, or
year must be rejected unless the source explicitly states that it applies.

## Core Entity Applicability

Vehicle match alone is not enough. When a query names a concrete repair entity,
the returned evidence must match that entity or a registered synonym.

Concrete repair entities include:

- fault codes and diagnostic trouble codes
- connector, terminal, pin, fuse, relay, ground, wire color, and ECU/module IDs
- component names such as `起动型铁电池`, `12V电池`, `低压蓄电池`,
  `动力电池`, `高压蓄电池`, `电机控制器`, and `压缩机`
- procedure names, symptom names, and subsystem names

If the query asks for `起动型铁电池`, evidence that only mentions a broad term
such as `电池`, `蓄电池`, `混合动力`, or the vehicle name is not sufficient by
itself. The response should either return a page that matches the registered
entity/synonym set or clearly report insufficient precise evidence and suggest
nearby searchable terms.

## High-Risk Answer Types

These answer types require stricter evidence and should expose uncertainty when
evidence is thin:

- torque values
- fluid capacities and specifications
- timing, belt, chain, and valve train procedures
- brake, airbag, high-voltage, steering, and suspension procedures
- wiring pinouts, fuse/relay assignments, and module connectors
- fault-code diagnostic trees
- part compatibility and replacement alternatives
- safety warnings and required special tools

## Answer Behavior

The answer should:

- cite evidence rather than only presenting a conclusion
- preserve units exactly as provided by the source
- keep original warnings and preconditions attached to procedures
- show applicability fields when they affect correctness
- distinguish confirmed facts from likely interpretations
- return `evidence_only` or `insufficient_evidence` when answer generation is not
  safe

The answer must not:

- invent missing steps, values, wiring labels, or part numbers
- merge evidence from different vehicles without saying so
- hide citation gaps
- convert units without retaining the original unit and source value
- treat OCR-damaged text as authoritative without confidence flags
- use old or weak evidence when stronger OEM evidence is available

## Model Invocation Policy

Large language models, including Aliyun Bailian, are optional explanation tools.
They must not be used as the default retrieval path.

For ordinary queries, return source-backed results directly:

- original manual page preview when available
- page number or page range
- source file/manual title
- whole-manual link
- short source text snippet only when useful

Call a model only when the user asks for explanation, summary, or complex
diagnosis. Even then, the model input must be limited to the strongest retrieved
evidence pages or chunks. Do not send whole PDFs to the model for normal query
answering.

The model must produce evidence-only explanations. If retrieval does not find
enough evidence, the answer should remain `insufficient_evidence` instead of
asking the model to guess.

## Minimum Verification Checks

Before an answer is considered trustworthy, verification should check:

- at least one cited chunk exists
- cited chunks contain source URI and page range
- metadata matches the query or explicitly covers the query
- source priority is acceptable for the answer type
- no incompatible brand/model/year/engine evidence is mixed in
- answer statements are supported by the cited text
- confidence reflects evidence quality and metadata match

## Confidence Guidance

Confidence should not be a language-model feeling. It should reflect:

- metadata match strength
- source priority
- citation completeness
- retrieval score and rerank score
- agreement between independent sources
- parser/OCR confidence
- whether the answer type is high risk

High confidence requires strong evidence. If only weak or partial evidence is
available, return a lower confidence and explain the limitation.

## Failure Recording

Any failure involving wrong applicability, missing citation, hallucinated repair
steps, wrong torque/capacity, bad OCR, or weak source priority should be recorded
as a failure case. Each record should include:

- question
- expected answer or expected behavior
- actual wrong behavior
- failure type
- root cause
- proposed fix
- verification status

Failure cases are long-term project assets and should feed future benchmark,
metadata, chunking, retrieval, and verification improvements.
