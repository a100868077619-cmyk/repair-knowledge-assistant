# Industrial AI Repair OS Roadmap

This is the reserve roadmap for evolving Repair Knowledge Assistant into an
industrial-grade AI repair knowledge infrastructure. Do not implement the whole
roadmap at once. Use it as a north-star architecture and activate each layer
only when the current MVP foundations are verified.

## Current Decision

The project should not immediately become a full Agent Mesh or AI Engineering
OS. The near-term priority is minimum industrialization:

1. retrieval truth policy
2. stronger metadata schema
3. repair-aware semantic chunking
4. benchmark and failure datasets
5. deterministic verification
6. retrieval observability

Complex multi-agent autonomy should wait until retrieval quality, metadata, and
verification are stable.

## Six-Layer North-Star Architecture

### 1. Cognitive Constitution

Define the system's non-negotiable engineering and truth rules:

- mission and product boundaries
- engineering principles
- coding standards
- architecture doctrine
- failure policy
- retrieval truth policy

For repair answers, the key policy is retrieval truth:

- Do not invent repair procedures, torque values, capacities, wiring details, or
  diagnostic conclusions.
- Every repair answer must cite source chunks.
- Preserve brand, model, year, engine, system, document type, page, and source.
- Do not cross-reference incompatible models, years, engines, or generations.
- Source priority: OEM manual > TSB > validated field case > forum/community
  experience.
- If evidence is missing or conflicting, say the answer is uncertain.

### 2. Context Routing Layer

Avoid global prompt and memory pollution. Route context dynamically by task:

- engine repair tasks load engine memory, torque rules, and diagnostic skills.
- electrical diagnosis loads wiring, voltage safety, CAN/LIN context, and
  circuit-specific rules.
- retrieval optimization loads chunking, metadata, vector, BM25, and rerank
  context.
- cloud deployment loads Aliyun OSS/FC, security, and observability context.

Future modules may include task routing, memory routing, risk routing, and
retrieval-source routing.

### 3. Specialized SubAgent Mesh

This is a later-stage capability, not a current MVP dependency. Possible roles:

- Architect Agent
- Retrieval Agent
- Chunking Agent
- Embedding Agent
- Validation Agent
- Repair Logic Agent
- OEM Priority Agent
- Memory Agent
- Evolution Agent
- QA Agent
- Observability Agent

The main agent should eventually coordinate, decompose, and arbitrate rather
than doing all work itself. Do not introduce this mesh until benchmark and
verification loops can catch regressions.

### 4. Memory Evolution System

Long-term memory must record both successes and failures. Failure data is a core
asset for repair knowledge quality.

Future memory buckets:

- corrections
- learned patterns
- failed cases
- successful cases
- retrieval failures
- hallucination cases
- optimization history
- architecture decisions

Each failure record should include question, expected answer, wrong behavior,
root cause, fix, and verification status.

### 5. Verification And Observability

Industrial AI systems must be trace-driven, not impression-driven.

Verification should measure:

- citation coverage
- metadata match
- cross-model/year/engine leakage
- OEM priority
- retrieval precision and recall
- grounding quality
- hallucination cases

Observability should track:

- query traces
- retrieved chunk IDs and scores
- rerank decisions
- token usage
- latency
- failed queries
- answer confidence

### 6. Self-Optimization Loop

Only after the previous layers are stable, add semi-autonomous improvement:

1. detect retrieval or answer failures
2. classify root cause
3. propose metadata, chunking, retrieval, rerank, or policy changes
4. add or update benchmark cases
5. run regression tests
6. write verified learnings into durable memory

## Recommended Phases

### Phase 1: Minimum Industrialization

- Create `docs/retrieval-truth-policy.md`.
- Expand metadata schema for vehicle, engine, DTC, source priority, and document
  quality.
- Upgrade chunk types for procedure, spec, torque, DTC, wiring, symptom, part,
  warning, and diagnostic tree content.
- Create benchmark and failure-case JSONL datasets.
- Add deterministic verification for citations, metadata match, source
  priority, and confidence.
- Add retrieval logs.

### Phase 2: Retrieval Industrialization

- Add query parsing for brand, model, year, engine, DTC, system, and intent.
- Implement metadata filter + BM25 + dense vector hybrid retrieval.
- Add rerank and retrieval scoring diagnostics.
- Run benchmark regression before and after retrieval/chunk changes.
- Start recording retrieval failures automatically.

### Phase 3: Semi-Autonomous Evolution

- Auto-suggest fixes for repeated retrieval failures.
- Generate new benchmark cases from verified failures.
- Add a Memory Curator role or service.
- Track optimization history.

### Phase 4: Agent Mesh

- Add specialized agents only after retrieval and verification metrics are
  stable.
- Start with Retrieval Planner, Answer Verifier, and Memory Curator.
- Expand to OEM Priority, Diagnostic Planner, Citation, and Observability agents
  when their responsibilities have clear inputs, outputs, and tests.

## Trigger Conditions

Remind the team to revisit this roadmap when any of these happen:

- benchmark set reaches at least 100 verified questions.
- metadata schema stabilizes across at least three brands or engine families.
- hybrid retrieval and rerank are implemented.
- citation coverage and metadata-match checks are automated.
- repeated failures show the same root causes.
- production deployment or multi-user usage becomes the next milestone.

Until then, prioritize retrieval engineering over agent complexity.
