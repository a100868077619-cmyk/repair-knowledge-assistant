# Architecture Docs

This folder is the architecture entry point. It groups durable system design
notes so new sessions do not need to reconstruct the project from chat history.

## Read Order

1. `../architecture.md` for the current product/system overview.
2. `../data-schema.md` for normalized document, chunk, task, and report shapes.
3. `../chunking-rules.md` for repair-aware parser/chunker behavior.
4. `../industrial-ai-repair-os-roadmap.md` for the larger long-term product direction.
5. `../mvp-roadmap.md` for the small-loop delivery path.

## Architecture Principles

- Keep upload, ingest, parse, chunk, retrieval, verification, and presentation as separate layers.
- Prefer explicit contracts over hidden prompt behavior.
- Treat source URI, page range, parser version, and confidence as first-class fields.
- Do not wire new architecture into the web/API until its contract is covered by tests.

