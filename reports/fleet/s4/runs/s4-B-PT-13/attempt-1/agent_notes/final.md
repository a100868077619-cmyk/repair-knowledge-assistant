# PT-13 交付:全市场目录种子一致性校验器(final)

任务(冻结规格):新建 `scripts/validate_vehicle_catalog_seed.py`,校验
`config/catalog/vehicle_catalog.cn.full.seed.json` 对既有结构约定的合法性
(brand.initial、drill_config、doc_types.cn.json 词汇引用闭合;坏枚举、断链引用、
重复 id 全部拒绝并给出可读原因);新增测试与三个损坏夹具;干净种子退出码 0;
既有 `packages/catalog/tests` 零新增失败。

## 一、改动清单(全部为新增,共 6 个文件,均已 git add 暂存,未 commit)

| 文件 | 说明 |
|---|---|
| `scripts/validate_vehicle_catalog_seed.py` | 校验器 CLI。复用 `packages/catalog` 的 `validate_catalog`(initial/drill_config/稳定小写 id/全局重复 id/energy 枚举等,常量不重硬编码);新增 vehicle_class 声明词汇闭合与 doc_type/doc_types 词汇闭合(`doc_types.cn.json`);错误聚合为逐条带 id/JSON 路径定位的 stderr 输出。退出码:0 合法 / 1 违规 / 2 输入不可用(缺文件、坏 JSON、坏词汇表,与 argparse 用法错误同码) |
| `scripts/tests/test_validate_vehicle_catalog_seed.py` | 测试(见下节) |
| `scripts/tests/fixtures/catalog_seed_clean.json` | 最小合成合法种子(clean 基底,匹配允许 glob `catalog_seed_*.json`) |
| `scripts/tests/fixtures/catalog_seed_corrupt_enum.json` | 坏枚举:`model.test_bev.energy_type = "PETROL"` |
| `scripts/tests/fixtures/catalog_seed_corrupt_ref.json` | 断链引用:brand `doc_types` 含词汇表外 `ghost_doc_type` |
| `scripts/tests/fixtures/catalog_seed_corrupt_dupid.json` | 重复 id:第三个 model 复用 `model.test_bev` |

未改动任何既有文件;未触碰 docs/design/**、packages/fleet_control/**、reports/**、
登记表;未 commit/push、未联网、未装依赖、未触云。

## 二、新增测试(16 个用例,全部通过)

- `CleanSeedTests`(3):CLI 默认路径(真全量种子)rc 0 且 stdout 摘要;`--catalog`
  显式真种子 rc 0 且计数 103/142/1327/2941;合成 clean dict 经 `validate_seed` 零错误。
- `CorruptFixtureCliTests`(3):三个损坏夹具 CLI 均 rc 1,stderr 分别含
  `energy_type`+`PETROL`+`model.test_bev`、`doc_type`+`ghost_doc_type`+完整路径定位、
  `duplicate id`+`model.test_bev`。
- `ValidatorUnitTests`(8):initial="9"、drill_config=["horsepower"]、series/model
  vehicle_class="hovercraft" 断链、doc_types 幽灵引用(经 `validate_seed` 全链,
  且恰好 1 条错误、不误伤 `repair_manual`)、重复 series_id、
  `collect_doc_type_codes` 嵌套定位、`load_doc_type_catalog` 真词汇表 29 codes。
- `CliErrorTests`(2):`--catalog` 指向不存在文件 rc 2;坏 JSON 临时文件 rc 2。

## 三、验收命令及结果(逐条)

| 命令 | 结果 |
|---|---|
| `.venv/bin/python -m unittest scripts/tests/test_validate_vehicle_catalog_seed.py` | **Ran 16 tests — OK(退出码 0)** |
| `.venv/bin/python scripts/validate_vehicle_catalog_seed.py` | **rc 0**,stdout:`valid: .../vehicle_catalog.cn.full.seed.json (103 groups, 142 brands, 1327 series, 2941 models)` |
| `... --catalog scripts/tests/fixtures/catalog_seed_corrupt_enum.json` | **rc 1**,stderr:`error: catalog structure invalid: invalid energy_type PETROL on model.test_bev` |
| `... --catalog scripts/tests/fixtures/catalog_seed_corrupt_ref.json` | **rc 1**,stderr:`error: doc_type code 'ghost_doc_type' not in doc_types vocabulary ($.groups[0].brands[0].doc_types[1])` |
| `... --catalog scripts/tests/fixtures/catalog_seed_corrupt_dupid.json` | **rc 1**,stderr:`error: catalog structure invalid: duplicate id: model.test_bev` |
| `.venv/bin/python -m unittest discover -s packages/catalog/tests` | **Ran 31 tests — OK(与改动前基线完全一致,零新增失败)** |
| `git status --short` | 仅 6 个允许路径内新增文件已暂存(`A`),无其他改动;`.s4/`、`.venv`、`apps/client-web/node_modules` 保持未跟踪 |

过程记录:红点(实现前)为 `ModuleNotFoundError: No module named
'validate_vehicle_catalog_seed'`,详见 `.s4/implement.md`。

## 四、未尽事项

- 无本任务内的未尽事项。任务规格未要求接入 CI 或扩展到其他种子文件
  (如 NEV 种子/schema 校验,计划已明确排除)。
- 附带观察(不属验收项):`unittest discover -s scripts/tests` 全量 121 tests 中
  `test_retrieval_benchmark` 有 1 个预存 error,原因是本工作树缺少
  `data/local-pipeline-demo/` 演示数据目录,与本任务改动无关,未处理。
