# Web MVP Acceptance Run - 2026-05-22

Command:

```bash
.venv/bin/python scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080
.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080
.venv/bin/python scripts/check_duplicate_uploads.py --api-base http://127.0.0.1:8080
node scripts/check_duplicate_panel_actions.mjs
```

Local loop:

- Web: `http://127.0.0.1:8000/`
- API: `http://127.0.0.1:8080/health`
- Chunks: `data/cloud-search/combined_chunks.jsonl`
- Chunk count: `5347`

Result:

- Passed: `9 / 9`
- Pass rate: `1.0`
- Manual link checks: `14 / 14`
- Duplicate reminder check: `same-name duplicate detected`
- Duplicate panel action checks: `continue / reuse / cancel` all verified

Passing cases:

- `byd_qin_2018_anti_theft_ecu_terminal`
- `byd_qin_trunk_lid_adjustment`
- `byd_qin_window_control_system`
- `hac_epb_dtc_c113486`
- `body_security_code_b1fcd17`
- `body_security_code_d17_partial`
- `byd_qin_starting_lfp_battery`
- `byd_qin_anti_theft_can`
- `audi_hybrid_2011_broad_query`

Previously failing case now covered:

- `byd_qin_window_control_system`
- Query: `比亚迪秦窗控系统`
- Expected page range: `7-8`
- Current evidence pages include: `1-1`, `7-7`, `2-2`, `8-8`
- Reason: diagnostic page-group expansion adds the next page after a matched
  `故障症状表` page, so the result set covers the complete `7-8` requirement.

Verified note:

- Short partial identifier query `D17` now returns a short-identifier clarification
  instead of a misleading vehicle/system clarification.

Remaining risk:

- `比亚迪秦窗控系统` still ranks the table-of-contents page before the diagnostic
  evidence pages. The result set covers the required pages, but ranking should
  still be improved before calling query precision fully stable.
- Browser automation was unavailable in this run, so whole-manual opening was
  verified by HTTP checks of the same web/API links rather than direct click
  automation. The checked links returned `200` with expected `text/html` viewer
  or `application/pdf` content types.
- Duplicate reminder is now covered by API regression plus a small script for
  running service state. Title-based duplicate matching is verified by unit
  tests, and duplicate-panel decision logic is covered by a small frontend
  action script. It is not yet covered by browser click automation in this run.

Update verified on 2026-05-23:

- Canonical upload-path parsing for `AION Y` manuals is fixed. The parser now
  preserves NEV taxonomy classification from canonical raw paths and no longer
  misreads segments like `brand/series/system/doc_type` as literal metadata.
- PDF parsing now includes OCR fallback plus page-level OCR optimization:
  - AES-encrypted PDFs no longer crash `parse-latest`
  - scanned PDFs can produce chunks through OCR fallback
  - OCR runs page-by-page only for pages with missing/very short extracted text
  - OCR uses lower render DPI, small parallelism, and page cache for better
    repeat performance
- Verified local parse outcomes for `AION Y` manuals:
  - `1.1.1-如何使用本手册`: `37` chunks
  - `1.1.2-识别信息`: `19` chunks
  - `1.1.3-维修说明`: `2` chunks
  - `1.1.4-警告和注意事项`: `215` chunks
  - `1.1.5-电路故障维修`: `85` chunks

New remaining risk:

- OCR-backed parsing is still slower than clean text-PDF parsing.
- Browser retrieval proof for the newly parsed `AION Y` manuals still needs to
  be executed after sync to confirm search quality, not just parse success.

Update verified on 2026-05-23:

- The local acceptance set now passes `12 / 12` against
  `http://127.0.0.1:8080`.
- Added `AION Y` acceptance coverage now passing:
  - `aion_y_identification_info`
  - `aion_y_warning_notes`
  - `aion_y_electrical_repair`
- The exact-code regressions `hac_epb_dtc_c113486` and
  `body_security_code_b1fcd17` were fixed by preventing exact repair-code
  queries from auto-inheriting vehicle-brand filters from accidental vehicle
  alias matches.

Current remaining risk:

- OCR-backed parsing remains materially slower than clean text-PDF parsing.
- This report still reflects API/script verification rather than browser click
  automation for the latest acceptance rerun.
