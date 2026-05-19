# Chunker

汽修资料切分器。

## Responsibility

- 将 normalized document 转换为 retrieval chunks
- 维护 chunk type
- 保留来源页码和章节上下文
- 根据维修资料类型应用不同切分策略

## First Supported Types

- Procedure
- Specification table
- Fault code
- Maintenance schedule

## Current MVP

The first implementation converts a `NormalizedDocument` into `RetrievalChunk` objects and preserves:

- Source file
- Source URI
- Page number
- Section title when detectable
- Brand, year, model, engine, system, subsystem, and doc type metadata

Current rule-based chunk types:

- `fault_code`
- `fluid_spec`
- `maintenance_schedule`
- `parts_catalog`
- `procedure`
- `spec_table`
- `system_diagram`
- `text`
- `torque_spec`
- `warning`
- `wiring`

`system_diagram` keeps diagram-like pages, such as system block diagrams, as a
single page-level chunk and stores page code, component hints, and signal hints
under `metadata.diagram`.

Run tests from repository root:

```bash
cd /home/hj/projects/repair-knowledge-assistant
.venv/bin/python -m unittest packages/chunker/tests/test_repair_chunker.py
```

## Next Improvements

- Add table-aware chunking from parser table output
- Add parent-child chunks for long procedures
- Add stronger BMW metadata extraction from object key and document title
- Add OCR confidence gates for scanned documents
