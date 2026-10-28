# PT-11 燃油车 taxonomy 推断扩展 — 收尾报告

- 工作树:`/home/hj/projects/rka-s4-runs/s4-A-PT-11`
- 日期:2026-10-27
- 任务:扩展 `infra/aliyun/cloud_parse_worker.py` 的 `_taxonomy_metadata`:新建燃油
  taxonomy 词汇文件;燃油类型/ICE 字段 → taxonomy 元数据;字段缺失 → 显式
  unresolved(不得猜测);upload-form 字段优先级策略写入决策记录;新增测试
  (燃油映射、unresolved、NEV 行为零变化);既有用例零新增失败;全程 mock 云。

## 一、改动清单(均已 git add,未 commit)

| 文件 | 状态 | 说明 |
| --- | --- | --- |
| `config/taxonomy/fuel.cn.json` | 新增 | 燃油词汇表:`energy_types`(ICE_GAS 汽油 / ICE_DIESEL 柴油 / HEV 油电混合非插电,码位与 `vehicle_catalog.cn.full.seed.json` 对齐)+ `ice_markers`(内燃机/燃油/fuel 等通用词,仅判 ICE 范围);`alias_policy` 记录从严规则及与全量目录"燃油"别名分歧的原因 |
| `infra/aliyun/cloud_parse_worker.py` | 修改 | ①新增 `_load_fuel_taxonomy()` 与 `_fuel_taxonomy_metadata()`;②`_taxonomy_metadata` 在 NEV 判为 `out_of_scope` 时才运行燃油 pass(NEV classified/metadata_conflict 不触发,保证 NEV 输出逐字节不变);③`_backfill_taxonomy_from_raw_path` 将文档回填升级为 NEV classified 时丢弃预发的燃油标记 |
| `infra/aliyun/TAXONOMY_FUEL_DECISION.md` | 新增 | 决策记录:含"扩展推断 vs 仅依赖 upload-form 字段"两方案取舍表与结论(选扩展推断,附三条硬边界);upload-form 字段优先级策略(表单经 object key 前缀传入的字段覆盖推断值,推断只补表单无法表达的 fuel_type/ice_scope);元数据契约;未尽事项 |
| `infra/aliyun/tests/test_cloud_parse_worker.py` | 修改 | 新增 `FuelTaxonomyMetadataTest` 10 个用例(见下) |

禁改路径核验:`git diff --stat HEAD -- config/taxonomy/nev.cn.json docs/design packages/fleet_control reports` 输出 0 行,未触碰;NEV 文件、登记表、reports 均未改动。

### 元数据契约(新)

- `fuel_type`:`ICE_GAS`/`ICE_DIESEL`/`HEV`/`unresolved`(缺失即显式 unresolved,不猜)
- `fuel_type_name_cn`:仅 resolve 时存在
- `ice_scope`:`true`(有 ICE/燃油词汇证据)/`unresolved`(无证据)
- `fuel_note`:仅多类型证据冲突时存在,如 `ambiguous fuel type evidence: ICE_GAS|ICE_DIESEL`
- resolve 时同步写 `energy_type`(与全量目录口径一致)、`classification_status=classified`、
  `taxonomy_scope=fuel_vehicles_only`;unresolved 时维持既有 `out_of_scope` 行为不变

## 二、新增/修改的测试

新增类 `FuelTaxonomyMetadataTest`(10 个用例,全部只测本地元数据函数,零云调用):

1. `test_gasoline_document_maps_to_fuel_taxonomy_metadata` — 燃油映射:汽油→ICE_GAS 全字段
2. `test_diesel_document_maps_to_fuel_taxonomy_metadata` — 柴油→ICE_DIESEL(正文含通用词"燃油"不干扰)
3. `test_non_plugin_hev_document_maps_to_fuel_taxonomy_metadata` — 双擎/油电混合→HEV
4. `test_generic_fuel_word_keeps_fuel_type_explicitly_unresolved` — 仅有 "fuel trim" 通用词 → `fuel_type=unresolved`、`ice_scope=true`、状态仍 `out_of_scope`
5. `test_no_fuel_evidence_keeps_explicit_unresolved_scope` — 零证据 → `fuel_type=unresolved`、`ice_scope=unresolved`
6. `test_conflicting_fuel_evidence_stays_unresolved_with_note` — 汽油+柴油歧义 → unresolved + `fuel_note` 列出两个候选码,不猜
7. `test_upload_form_path_fields_keep_priority_on_fuel_documents` — 规范路径(表单字段)下 brand/model/system/doc_type 保持表单值,燃油字段并存不覆盖
8. `test_nev_hit_takes_priority_and_emits_no_fuel_fields` — NEV 命中(含"汽油"字样的 DM-i 文档)→ 无任何 fuel 键,energy_type=PHEV
9. `test_nev_taxonomy_metadata_output_is_unchanged_for_nev_document` — NEV 零变化:直接调 `_taxonomy_metadata` 断言整字典逐键相等(17 键,无 fuel 键)
10. `test_nev_path_backfill_drops_fuel_unresolved_markers` — NEV 路径回填升级 classified 后燃油标记被清除

既有 11 个用例未修改(仅 import 行加入 `_taxonomy_metadata`),全部通过。

## 三、验收命令及结果

| # | 命令 | 结果 |
| --- | --- | --- |
| 1 | `.venv/bin/python -c "import json; json.load(open('config/taxonomy/fuel.cn.json'))"` | 退出码 0,fuel.cn.json 合法 |
| 2 | `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py -v` | **21 tests OK,退出码 0**(既有 11 + 新增 10,零失败) |
| 3 | `.venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py`(及 test_repair_catalog、test_query_intent) | 三项退出码均 0 |
| 4 | `.venv/bin/python -m unittest packages/chunker/tests/test_repair_chunker.py` | 退出码 0 |
| 5 | `.venv/bin/python -m unittest packages/verification/tests/test_evidence_verifier.py` | 退出码 0 |
| 6 | `.venv/bin/python -m unittest services/fc-oss-ingest/tests/test_handler.py` | 退出码 0 |
| 7 | `.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py` | 退出码 1(22 tests,5 errors)——**基线对照**:git stash 掉本任务改动后重跑,同样 5 errors,同因:`data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 缺失(本工作树未跟踪本地数据资产不存在)。既有环境问题,非本次引入,零新增失败 |
| 8 | `.venv/bin/python -m unittest services/api-query/tests/test_api_query.py` | 退出码 1——**基线对照**:stash 前后报错逐字相同(同一 FileNotFoundError)。既有环境问题,零新增失败 |
| 9 | `git diff --stat HEAD -- config/taxonomy/nev.cn.json docs/design packages/fleet_control reports` | 输出 0 行,禁改路径零触碰 |
| 10 | `git status --short` | 暂存区恰为 4 个允许路径文件(2 新增 A、2 修改 M),未 commit |

云调用核验:新增用例仅调用 `_infer_metadata`/`_taxonomy_metadata` 本地函数;既有
`test_parse_report_persists_material_mappings` 使用 `patch("cloud_parse_worker.oss_cp")`
mock。全程零真实云调用、零联网、零依赖安装。

## 四、未尽事项

1. **upload 表单无 fuel_type 字段**(现状仅 brand/family/model/year/system/doc_type):
   未来表单若增加该字段,需扩展 object key 前缀契约与 `_metadata_from_raw_path`
   提取规则;届时表单值按已记录的优先级策略自然覆盖推断值,本决策不需推翻。
2. **燃油品牌推断明确不做**:NEXT_STEPS #3 要求在无摄取证据前不放宽品牌同义词;
   本任务仅做燃油类型/ICE 字段(任务规格如此)。
3. **ice_markers 词表维护**:通用词(如英文 "ice")依赖词边界匹配,后续可按实测
   误报修剪 `fuel.cn.json`,无需改代码。
4. **本工作树环境缺陷(超出允许路径,未处理)**:`data/local-pipeline-demo/` 本地
   数据缺失导致 retriever/api-query 两个套件在基线即失败;修复需引入未跟踪数据
   资产,不在本任务允许路径内,仅作记录。
