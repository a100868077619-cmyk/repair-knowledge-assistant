# Reports

This folder is for durable human-readable run reports, acceptance summaries, and
small regression outputs that should survive chat context loss.

## What Belongs Here

- Short acceptance summaries.
- Regression result notes.
- Human-readable ingest or parse investigation notes.

## What Does Not Belong Here

- Raw repair PDFs.
- Large OCR outputs.
- Large normalized document JSON.
- Large chunk JSONL files.
- Secrets or cloud credentials.

Large generated assets should stay in OSS or under `data/` when they are small
enough and intentionally versioned.

