# Catalog Docs

This folder is the entry point for vehicle and repair-material catalog design.
The catalog layer exists to separate vehicle identity from the repair material a
mechanic is actually asking for.

## Source Files

- `../../config/catalog/vehicle_catalog.cn.nev.seed.json`: China NEV vehicle catalog seed.
- `../../config/catalog/repair_system_tree.cn.json`: repair system, subsystem, component, and material-unit tree.
- `../../config/catalog/material_mapping.schema.json`: complete repair material unit mapping contract.
- `../../config/catalog/query_intent.schema.json`: unified query intent contract.

## Code

- `../../packages/catalog/catalog/vehicle_catalog.py`
- `../../packages/catalog/catalog/repair_catalog.py`
- `../../packages/catalog/catalog/query_intent.py`
- `../../packages/catalog/catalog/material_mapping.py`
- `../../packages/catalog/catalog/material_mapping_builder.py`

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

