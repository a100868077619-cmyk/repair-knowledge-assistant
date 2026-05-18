# Next Steps

## Session Startup Routine

1. Confirm the active project root:
   `/home/hj/projects/repair-knowledge-assistant`
2. Read only the durable context needed for the task:
   - `PROJECT_HANDOFF.md`
   - `NEXT_STEPS.md`
   - `docs/codex-workflow.md`
   - source files directly related to the current task
3. Run commands in Ubuntu / WSL first. Treat Windows scripts as helper entrypoints only.
4. Keep the implementation inside the current task boundary.
5. Run relevant tests or local checks.
6. Update `PROJECT_HANDOFF.md` only when verified project state changes.

## Immediate Engineering Order

The current highest-value implementation order is now:

1. Finish WSL-first executable entrypoints and cloud smoke configuration.
2. Verify the OSS trigger accepts supported `raw/` uploads instead of only `.txt`.
3. Re-run the web upload -> ingest task -> parse latest -> sync chunks loop with PDF.
4. After the runnable path is stable, align the key project docs with the WSL-first workflow.
5. Only then rebuild local demo datasets and historical outputs that depend on old metadata or old paths.

## Current Priority

Right now the project should follow this sequence:

- first fix whether the runnable path works in pure WSL
- then update core handoff and README-level instructions
- then decide which historical normalized/chunk artifacts need regeneration

## Closed-Loop Target

The next concrete proof point is:

- upload a PDF from the web UI
- see a new ingest task appear
- parse the latest task successfully
- sync cloud chunks into `data/cloud-search/combined_chunks.jsonl`
- query the synced evidence from the same running web loop

## After The Loop Works

Once the runnable path is verified again, continue with:

- regenerate the active local demo dataset with the newest metadata inference and chunker output
- re-test `system`, `doc_type`, and `dtc` filters end to end
- expand metadata inference for more realistic repair materials
