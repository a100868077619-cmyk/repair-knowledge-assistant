# PT-19 实施计划:检索 trace 增加 core-entity 门禁决策字段

规划阶段产物(只读分析 + 本计划)。信息基线:HEAD = 3682f2c,工作树仅
`.s4/`、`.venv`、`node_modules` 未跟踪,允许路径内无未提交改动。

## 一、任务理解

来源 `docs/design/fleet-pilot-tasklist-draft-v0.1.md` §B PT-19(冻结):
`packages/observability/observability/retrieval_trace.py` 的
`core_entity_gate` 摘要增加**门禁决策字段**三个:

| 字段(输出键) | 类型 | 语义(失败归因视角) |
|---|---|---|
| `gate_hits` | `list[str]` | 门禁实体中在留存证据里实际命中的实体标识(哪些实体存活) |
| `gate_blocked` | `bool` | 门禁是否拦截(全量候选被滤空的决策位) |
| `triggered_entity_families` | `list[str]` | 触发门禁的实体族(entity_type 族,如 `component`/`system`) |

命名说明:任务原文 `gate_hits`/`gate_blocked` 为英文,「触发实体族」无既定
英文键(全仓 grep 仅设计文档该行提及),取 `triggered_entity_families`,
与模块既有英文 snake_case 键(`matched_query_entities` 等)一致。

关键约束(决定实现形态):`core_entity_gate` 的生产方
`services/api-query/src/api_query/app.py:1074` **不在允许路径内**,本任务
不可更新,当前只传 4 个旧键(`matched_query_entities` /
`pre_filter_candidate_count` / `post_filter_candidate_count` /
`blocked_all_candidates`)。因此:

1. 新字段必须以**可选输入键 + 类型化默认值**方式进入摘要函数
   (`gate.get(...)`,与 `_candidate_counts`/`_core_entity_summaries`
   既有防御式塑形风格一致),不改变 `build_query_trace` 签名;
2. `gate_blocked` 缺省时回落 `blocked_all_candidates`(同一输入字典内的
   同义旧旗标):否则现行生产方产出的每条 trace 会出现
   `blocked_all_candidates=True` 而 `gate_blocked=False` 的自相矛盾,
   直接违背「支持失败用例事后归因」的任务目的。显式键存在时回落不生效,
   无语义风险。此为唯一一处非纯透传,其余两个字段纯透传。

`packages/retriever/retriever/local_retriever.py`:**预期零改动**。
「仅当 trace 用例先红才允许最小改动」的红只能来自 trace 测试;而
`test_retrieval_trace.py` 只 import observability 包(自行
sys.path.insert),与检索器无任何耦合,红不可能指向检索器代码。该条件
不触发,检索器不动,在 final.md 中显式声明。

## 二、文件清单(逐个)

| # | 路径 | 动作 | 改动内容 |
|---|---|---|---|
| 1 | `packages/observability/observability/retrieval_trace.py` | 修改 | 仅 `_core_entity_gate_summary`:返回字典在既有 4 键后追加 3 键——`"gate_hits": [str(item) for item in gate.get("gate_hits") or []]`;`"gate_blocked": bool(gate.get("gate_blocked", gate.get("blocked_all_candidates", False)))`(附一行注释说明生产方仍为旧键、显式键优先);`"triggered_entity_families": [str(item) for item in gate.get("triggered_entity_families") or []]`。不改签名、不改其他函数 |
| 2 | `packages/observability/tests/test_retrieval_trace.py` | 修改 | 既有用例原样保留(旧式输入回归护栏);新增测试类 `CoreEntityGateDecisionFieldsTest` + 模块级小助手 `_build_trace_with_gate(gate)`,共 4 个用例(见 §三) |
| 3 | `packages/retriever/retriever/local_retriever.py` | 不改 | 见 §一;先红条件不触发 |

无新建文件 → 规则 4 的 git add 不适用(仅新增文件才须 add;两个目标
文件均为已跟踪文件的修改)。不 commit、不 push、不联网、不装依赖。

## 三、测试设计(先红后绿)

红点(实现前运行,必须失败并留档):
- 用例 1、4:`payload["retrieval"]["core_entity_gate"]["gate_hits"]`
  抛 `KeyError` → ERROR;
- 用例 2、3:`gate_hits` 键不存在 + `gate_blocked` 回落缺失 → 断言失败。

| 用例 | 名称 | 断言要点 |
|---|---|---|
| 1 | `test_gate_decision_fields_present_with_types` | 完整 gate 字典(4 旧键 + 3 新键,`gate_blocked=True`):`assertIsInstance(gate["gate_hits"], list)` 且逐元素 str 且值等于输入;`assertIsInstance(gate["gate_blocked"], bool)` 且为 True;`triggered_entity_families` 同 gate_hits 校验;旧 4 键仍在且值不变(回归护栏) |
| 2 | `test_gate_decision_field_defaults_when_keys_absent` | gate 字典只含 4 旧键(镜像现行 api-query 生产方形态),`blocked_all_candidates=True`:`gate_hits == []`(list);`gate_blocked is True`(同字典回落,本任务关键语义);`triggered_entity_families == []` |
| 3 | `test_gate_decision_field_defaults_when_gate_none` | `core_entity_gate=None`:三新字段取默认 `[]` / `False` / `[]`,旧 4 键默认不变 |
| 4 | `test_gate_decision_fields_survive_jsonl_roundtrip` | `write_query_trace` 落盘重读:3 个新字段在 JSONL 取证工件中持久(证明事后归因数据可留存) |

绿点:实现 §二-1 后,observability 套件 5 用例(1 旧 + 4 新)全 OK。

## 四、基线快照(已实测,「零新增失败」的对照)

| 套件 | 基线结果 | 说明 |
|---|---|---|
| `packages/observability/tests/test_retrieval_trace.py` | 1 test, OK | 干净 |
| `packages/retriever/tests/test_local_retriever.py` | 22 tests, 5 errors(17 过) | 5 个 error 均为**既有环境失败**:夹具 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 不在工作树,`LocalRetriever.from_jsonl` 抛 `FileNotFoundError`;失败用例名:`test_metadata_filter_excludes_other_engine`、`test_retrieves_fault_code_exact_match`、`test_retrieves_oil_capacity_with_metadata_filters`、`test_token_index_cache_keeps_results_identical`、`test_token_index_rebuilds_when_chunks_list_is_replaced`。与本任务代码无关,验收标准 = 改后仍为**同 5 个 error、零新增** |
| `services/api-query/tests/test_api_query.py` | 收集阶段即崩(EXIT=1,0 用例) | 同一缺失夹具在 import 期触发;既有环境问题。不能作运行时门禁,改用结构性兼容论证:其用例只做单键 `assertEqual`/`assertIn`(test_api_query.py:1302-1303),无整字典相等断言;本改动为纯加键,旧键值不变 |

## 五、风险与顺序

风险与对策:
1. **加键破坏形状敏感消费者** —— 已排查:全仓 `build_query_trace`/
   `write_query_trace` 调用方仅 api-query app 与 observability 自身;
   api-query 断言方式安全(§四)。trace JSONL 为 append-only 日志,加键
   是本模块既定演进方式(`core_entities`/`core_entity_gate` 即如此加入)。
2. **`gate_blocked` 回落被质疑超范围** —— 理由已述(§一);显式键恒优
   先,用例 2 钉死该行为;实现附一行注释固化约束。
3. **基线漂移误判为新增失败** —— 实施第一步重跑基线并存 /tmp 日志,
   收尾逐失败名比对(只比名字列表)。
4. **误触检索器** —— 计划明示零改动;若红阶段异常出现检索器痕迹,
   停下核查而不是顺手改(那才是「先红才可改」的真语义,预期不会发生)。

实施顺序:
1. 重跑并留存两套件基线(§四命令,日志存 /tmp);
2. 先写测试(§三 4 用例)→ 跑 observability 套件,确认 4 新红 1 旧绿,
   留档红输出;
3. 实现 `_core_entity_gate_summary` 改动(§二-1);
4. 跑 observability 套件 → 5 用例全绿;
5. 跑检索器套件 → 与基线逐名比对,零新增失败;
6. 兼容探针:`.venv/bin/python -c` 以**旧 4 键**构造 trace,断言无异常、
   旧键值不变、新键为默认值(模拟现行生产方,替代跑不起来的 api-query
   套件);
7. 写 `.s4/final.md`:改动清单、测试清单、逐条验收命令 + 退出码/结论、
   未尽事项(检索器零改动声明、api-query 套件环境性不可运行声明、
   生产方后续补传新键属未来任务)。

验收命令(均自仓库根,`.venv/bin/python`):
- `.venv/bin/python -m unittest packages/observability/tests/test_retrieval_trace.py` → 全绿
- `.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py` → 与基线一致(5 既有 error)
