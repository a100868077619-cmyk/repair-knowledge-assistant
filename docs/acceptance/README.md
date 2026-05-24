# Acceptance Docs

This folder is the entry point for real-world acceptance records. It should link
to small durable acceptance assets, not store large raw repair PDFs.

## Current Acceptance Assets

- `../../data/benchmark/web_repair_acceptance_cases.jsonl`: web repair regression cases.
- `../../data/acceptance/byd-qin-plus-dmi-nev-acceptance.txt`: small BYD Qin NEV acceptance sample.
- `../../data/acceptance/ac-system-diagram-acceptance.pdf`: system diagram acceptance sample.
- `../../data/cloud-search/combined_chunks.jsonl`: current synced local cloud-search dataset.
- `mvp-launch-checklist.md`: frozen launch scope and launch gates for the current MVP.

## Real Web Loop To Prove

1. Upload a real PDF from `http://127.0.0.1:8000`.
2. Confirm a new OSS ingest task appears.
3. Parse latest task successfully.
4. Sync cloud chunks into `data/cloud-search/combined_chunks.jsonl`.
5. Query from the same web page.
6. Verify complete text plus page images for multi-page materials.

## Key Acceptance Queries

- `2018年比亚迪秦防盗系统ECU端子图`
- `秦行李箱盖调整`
- `比亚迪秦窗控系统`
- `窗控系统故障症状表`
- `C113486`
- `B1FCD17`
- `D17`
- `起动型铁电池`
- `秦防盗CAN通信`
- `混合动力 11年奥迪`

When a query fails, add or update a benchmark/failure case before changing broad
retrieval behavior.
