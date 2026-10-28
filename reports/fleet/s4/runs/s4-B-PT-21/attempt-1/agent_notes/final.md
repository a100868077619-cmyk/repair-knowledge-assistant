# final.md:test_query_intent_suggestions 试点任务收尾

日期:2026-10-27。工作树:`s4-B-PT-21`(HEAD 游离,未 commit/push,符合边界)。

## 改动清单

| 路径 | 动作 | 说明 |
| --- | --- | --- |
| `services/api-query/tests/test_query_intent_suggestions.py` | 新建,已 `git add`(未 commit) | 唯一代码产物,204 行 |
| `services/api-query/src/api_query/app.py` | **零改动** | `git diff` 为空;临时红证破坏已完整还原 |
| `config/catalog/query_intent.schema.json` | 零改动 | 越界自查通过 |
| `.s4/plan.md` / `.s4/implement.md` / `.s4/final.md` | 规划/实施/收尾文档 | 不算改动产物 |

边界自查:`git status --short` 仅新测试文件(已暂存)与 `.s4/`、`.venv`、
`apps/client-web/node_modules` 三个会话前已存在的未跟踪项;`git diff HEAD --stat`
仅含新测试文件;未 commit、未 push、未联网、未装依赖、未触云;未动 docs/design、
packages/fleet_control、reports、登记表。

## 新增测试(3 个用例,全部合成夹具,不触真实云/数据)

类 `QueryIntentSuggestionsTest`(unittest + ThreadingHTTPServer 集成,夹具为临时目录内
一条 anti_theft chunk + 一条 material mapping,env 指向临时 trace 与缺失注册表):

1. `test_suggestions_live_only_in_suggestions_field` —— 意图信号在
   (`vehicle_intent.matched`)时,建议恰为 `{brand: 比亚迪, model: 秦, system: anti_theft}`
   且只存在于 `suggested_filters` 字段;`filters == {}`,建议键与建议值不泄漏进 filters、
   evidence 条目、material_units 条目。
   注:现行 API 契约的建议字段名即 `suggested_filters`(test_api_query.py:565 与 web
   前端均消费该字段且不可改动),冻结规格的 "suggestions 字段" 按此解释,已在测试
   docstring 注明。
2. `test_user_filter_object_unchanged_by_intent_suggestions` —— 子例 A:filters
   `{brand: 比亚迪}`,响应 filters 精确回显、无注入键、`relaxed_from_filters is None`、
   证据非空;调用方 dict 对象前后不变。子例 B:filters `{brand: 埃安}` +
   `auto_relax_filters: False`(默认 True 会走放宽路径,须显式关闭),用户值原样幸存
   未被建议的比亚迪改写,建议仍完整在位,诚实空证据
   (`answer_mode`/`verification.status` 均 insufficient_evidence)。
3. `test_vehicle_suggestions_and_material_units_coexist_stable_shape` —— 车型建议
   (brand+model)与材料单元证据同响应共存:顶层键集合恰为 12 键稳定契约;
   `material_units[0]` 键 ⊇ {material_unit_id, page_start, page_end, repair_refs,
   completeness} 且与 `evidence[0].material_unit_id`、
   `evidence[0].material_unit.material_unit_id` 三方一致;`answer_mode ==
   evidence_only`,`verification.evidence_count == len(evidence)`;同请求重发,两响应
   除 `trace_id` 外逐键相等。

## 验收命令及结果(逐条)

| 命令(均在仓库根,`.venv/bin/python`) | 结果 | 退出码 |
| --- | --- | --- |
| `.venv/bin/python -m unittest services/api-query/tests/test_query_intent_suggestions.py`(未改动 app.py) | Ran 3 tests, OK | 0 |
| 同上(建议装配点临时破坏后) | FAILED (failures=2):用例 1 `{'brand': '比亚迪'} != {}`,用例 2 `{'brand': '比亚迪'} != {'brand': '埃安'}` | 1 |
| `git diff -- services/api-query/src/api_query/app.py`(破坏还原后) | 空输出(0 行) | 0 |
| 同上第一条(还原后复跑) | Ran 3 tests, OK | 0 |
| `.venv/bin/python -m unittest services/api-query/tests/test_selected_vehicle_scope.py services/api-query/tests/test_query_intent_suggestions.py` | Ran 7 tests, OK | 0 |
| `.venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/fc-oss-ingest/tests/test_handler.py`(AGENTS.md 回归命令中数据无关 7 套) | Ran 57 tests, OK | 0 |
| `.venv/bin/python -m unittest services/api-query/tests/test_api_query.py` | 环境性失败:`FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` | 1 |
| `.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py` | 环境性失败:同上缺失文件,5 errors | 1 |

环境性失败说明:`data/` 整目录被 .gitignore(第 19 行)忽略,demo chunks 从未入库,
本工作树无该先决数据;失败全部发生在读取该文件的 setUp/用例上,与本次改动无关
(改动零触及这两个文件)。

## 实现修复

无。现行 app.py 在默认路径(未开 `auto_override_filters`)下本就不把建议并入 filters,
三条断言零改动即满足。红-绿链证明测试非空洞:临时把 app.py:965 改为无条件合并建议,
用例 1/2 立即在注入断言上失败,还原后复绿。

## 未尽事项

1. `test_api_query.py`、`test_local_retriever.py` 依赖 gitignored 的 demo 数据
   (`data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`),在本工作树无法运行;
   如需全量回归,需先从主检出拷入该数据。
2. 意图匹配依赖真实目录种子(vehicle_catalog 全量 seed + repair_entity_synonyms,只读);
   种子若大改,夹具问题文本需同步(继承计划风险 4)。
3. 计划夹具的 source_uri(`raw/…`)会触发 `_metadata_from_source_uri` 的 brand 覆写,
   已改用 `inbox/…` 规避并在测试内注释;若未来给 inbox 路径也加元数据推断,此夹具
   需要跟进(见 .s4/implement.md"与计划的唯一偏差")。
