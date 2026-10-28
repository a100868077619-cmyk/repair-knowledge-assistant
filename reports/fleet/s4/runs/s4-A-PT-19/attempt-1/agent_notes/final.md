# PT-19 检索 trace 增加实体门禁决策字段 — 完成报告

任务出处:`docs/design/fleet-pilot-tasklist-draft-v0.1.md` §B PT-19(冻结规格)。
TDD 顺序:新测试先红(3 errors,`KeyError: 'gate_hits'`)→ 实现 → 全绿。

## 改动清单

| 路径 | 状态 | 说明 |
| --- | --- | --- |
| `packages/observability/observability/retrieval_trace.py` | 修改 | `retrieval.core_entity_gate` 摘要新增 3 个门禁决策字段:`gate_hits`(int,门禁放行的候选数;门禁武装时取 `post_filter_candidate_count`,未武装时过滤未生效,取 `pre_filter_candidate_count`)、`gate_blocked`(bool,与生产方 `blocked_all_candidates` 决策一致)、`gate_entity_families`(list[str],触发门禁的实体族,由 `core_entities` 的 `entity_type` 去重排序推导)。既有 4 键全部保留 |
| `packages/observability/tests/test_retrieval_trace.py` | 修改 | 新增 3 个测试方法(见下) |
| `packages/retriever/retriever/local_retriever.py` | **未改** | 「仅当 trace 用例先红才允许最小改动」条款未触发:先红的用例在 trace 模块内即修复,检索器零改动 |

无新增文件,故无 `git add` 项(规则 4 仅约束新增文件)。未做任何 git commit/push、联网、装依赖、云调用。

设计说明:门禁生产方 `services/api-query/src/api_query/app.py`(不在允许路径)已向 `build_query_trace` 传入 `core_entities` 列表与 4 键 gate 计数字典,三个决策字段全部可在 trace 侧由现有入参推导,生产方零改动、真实链路自动带上新字段。"实体族"取实体注册表(`config/catalog/repair_entity_synonyms.cn.json`)的 `entity_type` 维度(component/concept/communication_bus/safety_feature/reference)。

## 新增/修改的测试

`packages/observability/tests/test_retrieval_trace.py`(既有用例保留,新增 3 个):

1. `test_core_entity_gate_decision_fields_blocked` — 封锁态:3 个触发实体(2 个 component + 1 个 communication_bus),pre=4/post=0/blocked=True。断言三字段类型(`gate_hits` 为 int 且非 bool、`gate_blocked` 为 bool、`gate_entity_families` 为 list 且元素为 str)、取值(hits=0、blocked=True、families 去重排序为 `["communication_bus", "component"]`)、既有 4 键仍在
2. `test_core_entity_gate_decision_fields_partial_hits` — 部分命中态:pre=5/post=2/blocked=False → hits=2、families=["reference"]
3. `test_core_entity_gate_decision_fields_default_when_unarmed` — 未武装态:`core_entities=None` + `core_entity_gate=None` → 三字段类型正确且为 0/False/[];另一构建 matched=0/pre=6/post=6 → hits=6(门禁未生效,候选全放行)

另新增测试辅助 `_build_gate_trace` 与 `from typing import Any` 导入。

## 验收命令及结果

命令均在工作树根执行,解释器 `.venv/bin/python`。

1. 验收命令①(规格指定):`.venv/bin/python -m unittest packages/observability/tests/test_retrieval_trace.py`
   - 结果:**退出码 0**,`Ran 4 tests ... OK`(1 既有 + 3 新增)
   - 先红证据(实现前运行同命令):`FAILED (errors=3)`,3 个新用例均 `KeyError: 'gate_hits'`,既有用例通过
2. 验收命令②(规格指定):`.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py`
   - 结果:退出码 1(基线同样退出码 1),`Ran 22 tests`,`FAILED (errors=5)` — **5 个错误全部为存量**,均为 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(该目录在本工作树不存在且未被 git 跟踪,属臂内缺演示数据;该测试文件不导入 observability)
   - 零新增失败证据(基线对照法):将两个改动文件临时换回 `git show HEAD:` 版本运行同命令,与改动后输出逐字节 diff,仅运行时长一行差异(`0.011s` vs `0.009s`),用例集合与错误集合完全一致;随后改动已恢复并由 `git diff --stat` 复核(+33/+119 行仍在、trace 套件复跑退出码 0)
3. 消费方回归(自加):`.venv/bin/python -m unittest services/api-query/tests/test_api_query.py`
   - 结果:退出码 1(基线同样退出码 1),模块导入期即失败于同一缺失数据文件(第 64 行 `LocalRetriever.from_jsonl(CHUNKS_PATH)`),尚未加载 app.py/observability;基线对照输出逐字节一致(`APIQUERY_LOGS_IDENTICAL`)→ 与本次改动无关的环境性失败

## 未尽事项

- 本臂缺 `data/local-pipeline-demo/` 演示数据(未跟踪的生成产物),导致 retriever 套件 5 例与 api-query 套件无法跑完;这是存量环境状态,修复需在允许路径之外造数据,故不在本任务内处理。待数据就位后建议复跑命令②③确认。
- api-query 侧若有对 `gate_hits` 语义(部分命中时含页组扩展后的计数,生产方 post 计数即如此)的更强断言需求,属生产方测试范围,不在本任务允许路径内。
