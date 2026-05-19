# Next Steps

## Session Startup Routine

1. Confirm the active project root:
   `/home/hj/projects/repair-knowledge-assistant`
2. Read only the durable context needed for the task:
   - `PROJECT_HANDOFF.md`
   - `NEXT_STEPS.md`
   - `docs/codex-workflow.md`
   - source files directly related to the current task
3. Run commands in Ubuntu / WSL only for the main local workflow.
4. Keep the implementation inside the current task boundary.
5. Run relevant tests or local checks.
6. Update `PROJECT_HANDOFF.md` only when verified project state changes.

## Immediate Engineering Order

The current highest-value implementation order is now:

1. Finish removing remaining Windows-specific docs and helper assumptions.
2. Verify the OSS trigger accepts supported `raw/` uploads instead of only `.txt`.
3. Re-run the web upload -> ingest task -> parse latest -> sync chunks loop with PDF.
4. Rebuild local demo datasets that still mix older and newer chunk metadata generations.
5. Re-test retrieval filters end to end on regenerated data.

## Current Priority

Right now the project should follow this sequence:

- first keep the runnable path pure WSL
- then finish repo-level doc cleanup
- then decide which historical normalized/chunk artifacts need regeneration

## WSL PDF Runtime Command

Before accepting the next real PDF, run:

```bash
.venv/bin/python scripts/check_pdf_runtime.py
```

If it reports missing dependencies, install the WSL PDF runtime with:

```bash
sudo apt-get update
sudo apt-get install -y poppler-utils
.venv/bin/python -m pip install pypdf reportlab
```

`pypdf` is used by the parser, `reportlab` is used by PDF smoke generation, and
Poppler commands help inspect/render real PDFs before ingestion.

## Closed-Loop Target

The next concrete proof point is:

- upload a real PDF from the web UI
- see a new ingest task appear
- parse the latest task successfully
- sync cloud chunks into `data/cloud-search/combined_chunks.jsonl`
- query the synced evidence from the same running web loop

Choose a PDF with clean extractable text first. Avoid using
`data/web-parse-latest/2.0升汽油发动机-cvja-20260518200748-899e3221.pdf`
as the retrieval-quality acceptance sample because current extraction is
mostly garbled.

## After The Loop Works

Once the runnable path is verified again, continue with:

- regenerate the active local demo dataset with the newest metadata inference and chunker output
- re-test `system`, `doc_type`, and `dtc` filters end to end
- expand metadata inference for more realistic repair materials
