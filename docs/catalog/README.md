# Catalog Docs

This folder is the entry point for vehicle and repair-material catalog design.
The catalog layer exists to separate vehicle identity from the repair material a
mechanic is actually asking for.

## Source Files

- `../../config/catalog/vehicle_catalog.cn.full.seed.json`: full China market vehicle catalog seed (all origins and fuel types; user decision 2026-10-07).
- `../../config/catalog/vehicle_catalog.cn.nev.seed.json`: NEV-only seed, kept as the high-fidelity subset and API fallback.
- `../../config/catalog/doc_types.cn.json`: controlled doc type vocabulary (codes aligned with the repair tree material unit types).
- `../../config/catalog/repair_system_tree.cn.json`: repair system, subsystem, component, and material-unit tree.
- `../../config/catalog/material_mapping.schema.json`: complete repair material unit mapping contract.
- `../../config/catalog/query_intent.schema.json`: unified query intent contract.

Catalog v0.2 additions: brand-level `initial` / `name_en` / `drill_config`
(per-brand drill-down dimension order), series-level `variants` summaries
(years, engines, chassis codes, factories, fuel types), and energy types
extended with `ICE_GAS` / `ICE_DIESEL` / `HEV`.

## Code

- `../../packages/catalog/catalog/vehicle_catalog.py`
- `../../packages/catalog/catalog/doc_types.py`
- `../../packages/catalog/catalog/repair_catalog.py`
- `../../packages/catalog/catalog/query_intent.py`
- `../../packages/catalog/catalog/material_mapping.py`
- `../../packages/catalog/catalog/material_mapping_builder.py`
- `../../scripts/crawl_mcbd_vehicle_tree.mjs`: read-only survey crawler (token via env, throttled, resumable).
- `../../scripts/build_full_vehicle_catalog.py`: merges the NEV seed with the surveyed skeleton into the full seed.

## Tests

- `../../packages/catalog/tests/test_vehicle_catalog.py`
- `../../packages/catalog/tests/test_repair_catalog.py`
- `../../packages/catalog/tests/test_query_intent.py`
- `../../packages/catalog/tests/test_material_mapping_builder.py`

## Current Rule

Queries such as `2018年比亚迪秦防盗系统ECU端子图` must resolve as:

- vehicle identity: `比亚迪 / 秦`
- repair intent: `防盗系统 / 防盗ECU / ECU端子图`
- answer unit: complete page group with text and page images

Do not solve these cases by only adding more retrieval keywords. Use the catalog
and material-unit contracts as the stable foundation.

