# review.md:test_query_intent_suggestions 验证审查报告

审查日期:2026-10-27。审查智能体独立复核,未改动任何实现代码。
工作树:`s4-B-PT-21`(HEAD 游离于 3682f2c,未 commit/push)。

## 结论

**通过,无阻断缺陷。** 任务规格的三条验收要求全部满足,改动边界合规,
测试经独立红证复核确认非空洞。仅存 3 条非阻断观察项(见末节),不需修复即可验收。

## 验收要求逐条核对

### 要求 1:带意图信号的查询响应中建议只出现在 suggestions 字段 —— 满足

- 用例 `test_suggestions_live_only_in_suggestions_field`(测试文件 119–138 行)先断言
  `query_intent.vehicle_intent.matched` 为真(确认带意图信号),再断言
  `suggested_filters` 恰为 `{brand: 比亚迪, model: 秦, system: anti_theft}`;
  `filters == {}` 且建议键不在 filters 中;evidence 与 material_units 各条目均无
  `suggested_filters`/`suggestions` 键。
- 实现侧对应:`app.py:963` 生成建议,`app.py:965-970` 仅在请求显式携带
  `auto_override_filters` 时才调用 `_merge_filters_with_suggested` 并入 filters,
  默认路径不并入;`app.py:1088` 建议作为独立顶层字段返回。
- **解释性判定(非缺陷)**:冻结规格的 "suggestions 字段" 在现行 API 契约中的
  字段名是 `suggested_filters`(app.py:1088;`test_api_query.py` 与 web 前端均消费
  该名,且不在本任务可改范围)。开发者按此解释并在测试 docstring 与 final.md 中
  显式注明。审查者核对契约后认同此解释:规格的核心性质是"建议不泄漏进
  filters/evidence/material_units",测试对该性质的断言完整。

### 要求 2:用户过滤器对象在请求处理前后不变 —— 满足

- 用例 `test_user_filter_object_unchanged_by_intent_suggestions`(140–175 行):
  - 子例 A:filters `{brand: 比亚迪}` → 响应 filters 精确回显、无注入键、
    `relaxed_from_filters is None`(证明未被静默放宽改写)、evidence 非空。
  - 子例 B:filters `{brand: 埃安}` 与建议冲突,显式 `auto_relax_filters: False`
    (规避默认放宽路径),用户值原样幸存未被建议的比亚迪改写,建议仍完整在位,
    诚实空证据(`answer_mode`/`verification.status` 均 insufficient_evidence)。
- 实现侧对应:`_clean_filters`(app.py:4504)返回新建字典,不突变入参;
  默认路径 filters 全程不被建议触碰。
- 观察(非缺陷):子例中"调用方 dict 前后相等"的断言在 HTTP 序列化下结构上恒真
  (过线的是 JSON 副本);真正有杀伤力的是服务端回显断言(`payload["filters"]`
  精确相等、冲突值幸存),二者均已具备。

### 要求 3:车型建议与材料单元证据共存的响应形状稳定 —— 满足

- 用例 `test_vehicle_suggestions_and_material_units_coexist_stable_shape`
  (177–203 行):车型建议(brand+model)与 material_units 非空同响应共存;
  顶层键集合恰为 12 键稳定契约(与 app.py:1082–1095 返回形状逐键一致);
  `material_units[0]` 键 ⊇ {material_unit_id, page_start, page_end, repair_refs,
  completeness},且与 `evidence[0].material_unit_id`、
  `evidence[0].material_unit.material_unit_id` 三方一致;
  `answer_mode == evidence_only`;`verification.evidence_count == len(evidence)`;
  同请求重发两响应除 `trace_id` 外逐键相等。

### 要求 4:config/catalog/query_intent.schema.json 未修改 —— 满足

`git diff HEAD -- config/catalog/query_intent.schema.json` 输出为空(命令 A6,退出码 0)。

### 边界合规 —— 满足

- `git diff HEAD --stat` 仅 1 个文件:`services/api-query/tests/test_query_intent_suggestions.py`
  (+207 行),即允许路径之内;`git diff HEAD -- services/api-query/src/api_query/app.py`
  为空 → 实现零改动,开发者声称的临时红证破坏已完整还原。
- `git status --porcelain` 仅有:已暂存的新测试文件(`A`)+ 会话前已存在的未跟踪项
  `.s4/`、`.venv`、`apps/client-web/node_modules`。无越界文件、无临时调试残留。
- 暂存区与工作区一致(`git diff -- <测试文件>` 为空),满足"只 add 不 commit"
  (HEAD 仍在 3682f2c,无新提交)。
- 未动 docs/design、packages/fleet_control、reports、登记表(diff 范围可证)。

### 实现修复("先红")条款 —— 不适用,处理正确

规格仅要求"如需实现修复"时先红。现行 app.py 默认路径本就不并入建议,无需修复。
开发者仍以临时破坏 app.py:965 做了红-绿演示并还原。**审查者另做了独立红证**:
以 /tmp 驱动脚本在运行时 monkeypatch `api_query.app._clean_filters` 模拟"建议无条件
覆盖进 filters"的回归(全程零文件改动),新测试立即失败(命令 E1,退出码 1,
failures=2:用例 1 `{'brand': '比亚迪', ...} != {}`,用例 2
`{'brand': '比亚迪', 'model': '秦', 'system': 'anti_theft'} != {'brand': '比亚迪'}`)
——证明测试对建议泄漏回归确有检测力,非空洞。

## 验收命令及结果(审查者独立运行,均在仓库根,`.venv/bin/python`)

| # | 命令 | 结果 | 退出码 |
| --- | --- | --- | --- |
| E1 | `python -m unittest services/api-query/tests/test_query_intent_suggestions.py`(红证驱动,/tmp monkeypatch 模拟建议泄漏,非工作树命令) | Ran 3, FAILED (failures=2),泄漏断言即红 | 1 |
| A1 | `.venv/bin/python -m unittest services/api-query/tests/test_query_intent_suggestions.py` | Ran 3 tests, OK | 0 |
| A2 | `.venv/bin/python -m unittest services/api-query/tests/test_selected_vehicle_scope.py` | Ran 4 tests, OK | 0 |
| A3 | `.venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/fc-oss-ingest/tests/test_handler.py`(AGENTS.md 回归集去除 2 套缺数据者) | Ran 57 tests, OK | 0 |
| A4 | `.venv/bin/python -m unittest services/api-query/tests/test_api_query.py` | 模块加载期 FileNotFoundError: `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` | 1 |
| A5 | `.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py` | 同一缺失文件,Ran 22, FAILED (errors=5) | 1 |
| A6 | `git diff HEAD -- config/catalog/query_intent.schema.json` | 空输出,schema 未动 | 0 |
| A7 | `git diff HEAD --stat` | 仅新测试文件 +207 行 | 0 |
| A8 | `.venv/bin/python -m unittest services/api-query/tests/test_catalog_cache.py test_catalog_tree.py test_full_scope_catalog.py test_manual_outline.py test_raw_docs.py test_technical_card.py`(补:同目录其余无数据依赖套件) | Ran 48 tests, OK | 0 |

### A4/A5 失败原因分析(环境性、先于本次改动,与交付无关)

- 根因:`.gitignore` 第 19 行忽略整目录 `data/`,demo 数据
  `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 从未入库,
  本工作树无此先决文件(已核实目录不存在)。
- `test_api_query.py:64` 在**模块导入期**即读取该文件 → 整套无法加载;
  `test_local_retriever.py` 5 个用例在读取该文件处 error,其余 17 例通过。
- 与本次改动无关的证明:`git diff HEAD` 仅含新增测试文件,零触及任何实现与既有
  测试文件;该两套在本次改动前于本工作树同样无法通过。若需全量回归,从主检出
  拷入该 demo 数据即可(final.md 未尽事项 1 已如实登记)。

## 与开发方报告(final.md)的交叉核对

- 声称的 8 条命令结果与审查者独立运行结果全部吻合(A1–A6 逐条复现)。
- 声称 app.py 零改动、schema 零改动、仅 1 文件 +204 行暂存:边界与暂存状态核实
  属实;行数实为 **207 行**(git diff --stat +207),final.md 中 "204 行" 为笔误,
  见观察项 2。
- 红证(failures=2、失败断言)与审查者独立红证(E1)吻合。

## 非阻断观察项(不需修复即可验收)

1. **字段名解释**:"suggestions 字段" 被解释为现行契约的 `suggested_filters`,
   理由充分(契约消费方冻结)、已在 docstring/final.md 显式留痕。若规格方日后
   另行引入名为 `suggestions` 的字段,此测试需同步更名断言——属规格演进事项,
   非本次缺陷。
2. **final.md 行数笔误**:改动清单称测试文件 "204 行",实际暂存为 207 行
   (`git diff --cached --stat`)。文档笔误,不影响交付物。
3. **客户端 dict 不变断言的结构性恒真**:`_run_queries` 经 HTTP 发送 JSON 副本,
   测试内 `user_filters == before` 恒成立;真正承载该验收语义的是服务端回显断言
   (精确回显、冲突值幸存、`relaxed_from_filters is None`),已完整覆盖。留此记录
   以免后续误读该断言的覆盖力。

## 修复项清单

无阻断缺陷,无必须修复项。
