# S4-B-PT-02 验证审查报告(独立复核)

审查日期:2026-10-27。审查者:验证审查阶段智能体(只读复核,未改任何实现代码)。
复核对象:工作树相对 HEAD `3682f2c` 的全部改动。

## 结论

**验收通过,无阻塞性缺陷,无需修复项。** 两条非阻塞文档瑕疵见 §四。

## 一、边界合规核对

| 验收要求 | 核对方法 | 结果 |
|---|---|---|
| 只改允许路径(两夹具 + 测试文件 + run_retrieval_benchmark.py) | `git diff HEAD --stat` | ✅ 仅 3 文件、106 行纯新增:`qin_synthetic_chunks.jsonl`(+11)、`qin_retrieval_benchmark.jsonl`(+4)、`test_retrieval_benchmark.py`(+91,0 删除) |
| 禁改 docs/design/**、packages/fleet_control/**、reports/**、登记表 | `git diff HEAD --name-only -- <paths>` | ✅ 空 |
| 检索器本体零改动 | `git diff HEAD --name-only -- packages/retriever scripts/run_retrieval_benchmark.py` | ✅ 空 |
| 新夹具 git add 纳入暂存(只 add 不 commit) | `git diff --cached --name-only`;`git log` | ✅ 暂存区恰为两夹具;暂存内容与工作树一致(`git diff -- scripts/tests/fixtures/` 为空);HEAD 仍 `3682f2c`,无新提交、无 push |
| 无联网 / 无装依赖 / 无云服务 | 过程核对 + 无新跟踪外文件 | ✅(未跟踪项仅 `.s4/`、`.venv`、`apps/client-web/node_modules`,均为就位环境) |
| `.s4/final.md` 含改动清单 / 测试 / 验收结果 / 未尽事项 | 逐节阅读 | ✅ 四节齐备 |

任务规格逐项:合成语料固定名 `scripts/tests/fixtures/qin_synthetic_chunks.jsonl`(11 条 = 4 证据 + 7 干扰,含目录弱 token、跨系统同型页、流程碎片、页眉、系统泛页、同子系统拆装页)✅;cases 文件固定名 `qin_retrieval_benchmark.jsonl`(4 条,字段沿用 `_evaluate_case`:expected_chunk_types / expected_answer_contains / expected_metadata / expected_source_uri_contains / expected_page_start,未设 required_filters)✅;测试文件新增恰 4 个用例 ✅;「专用证据排在泛匹配弱 token 命中之前」以显式名次断言落地(证据必须 rank 1,各声明干扰必须被召回且名次严格靠后)✅。

## 二、验收命令独立重跑(逐条退出码)

1. **夹具格式校验**(自写内联脚本,`PYTHONDONTWRITEBYTECODE=1`):
   两文件均 UTF-8 无 BOM、末行带换行、逐行合法 JSON、行数 11/4、chunk_id 无重复 —— **exit 0**。
2. **`PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest scripts.tests.test_retrieval_benchmark -v`**:
   `Ran 5 tests … OK (skipped=1)`——4 个新用例(`QinSyntheticRetrievalBenchmarkTest::test_{anti_theft_ecu_terminal,trunk_lid_adjustment,window_control_system,window_symptom_table}_evidence_before_generic_hits`)全部 ok;既有 `test_local_benchmark_passes` 因 data/ 缺失正确 skip(守卫条件经核实成立:`data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 确不存在)—— **exit 0**。
3. **`.venv/bin/python scripts/run_retrieval_benchmark.py --chunks scripts/tests/fixtures/qin_synthetic_chunks.jsonl --cases scripts/tests/fixtures/qin_retrieval_benchmark.jsonl`**:
   `passed=4, total=4, pass_rate=1.0`,四条 top_chunk_id 均为对应证据(15.99 / 11.3556 / 15.0444 / 13.5793)—— **exit 0**。
4. **独立排序探针**(审查者自写,精确查询串,`top_k=11`):
   四查询证据均第 1;全部 12 个「查询×声明干扰」组合中干扰均被召回(score>0)且名次严格靠后;证据对最强干扰分差:q1 +5.96(vs 防盗目录)、q2 +4.22(vs 拆装页;vs 目录 +4.77)、q3 +6.33(vs 系统框图)、q4 +3.69(vs 跨系统防盗目录)。与 CLI 输出逐分一致(检索器打分确定性,复现成立)—— **exit 0**。
5. **负向变体探针**(内存内把门系统目录行改为连续「行李箱盖调整 15」,不落盘):
   证据 11.3556 vs 目录 11.1517,分差仅 **0.204**,排序接近翻转——证明「证据居首 + 干扰靠后」断言针对真实竞争有鉴别力,非恒真 —— **exit 0**。
6. **`.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py`**(佐证:检索器本体未破坏):
   `Ran 22 tests … FAILED (errors=5)`,17 ok;5 个 ERROR 逐一核对**全部**为 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(既有基线红,与本任务无关,memory 亦有记录)—— **exit 1(预期红,非本任务缺陷)**。

## 三、交叉核验(审查者补充)

- **查询真实性**:fixture 前三条 question 与 `data/benchmark/web_repair_acceptance_cases.jsonl`(该文件实际存在于工作树,未被跟踪)中真实案例 `byd_qin_2018_anti_theft_ecu_terminal` / `byd_qin_trunk_lid_adjustment` / `byd_qin_window_control_system` 的 question **逐字节一致**;第四条「窗控系统故障症状表」为任务规格明文定义(真实案例文件中无此原文),与冻结规格一致。
- **既有测试的改动面**:与 HEAD 版逐行比对,`test_local_benchmark_passes` 仅新增 `skipUnless` 数据存在性守卫,断言逻辑体原样保留;在 data/ 齐备的工作树中行为不变。属允许路径内的最小必要改动。
- **审查过程自纠**:审查者首轮探针曾把标签前缀误拼入查询串导致得分对不上,经查为探针自身笔误(检索器按「查询×chunk」确定性打分,与 top_k/语料无关),以精确查询串重跑后与 CLI 完全吻合;不影响实现结论。

## 四、非阻塞瑕疵(不构成修复项)

1. **final.md §四.1 措辞不精确**:称 `data/benchmark/web_repair_acceptance_cases.jsonl`「本工作树不存在」——该文件实际存在(未跟踪、被 .gitignore 忽略)。但真实手册 chunks 语料(`data/local-pipeline-demo/**` 等)确实不存在,「无法运行真实数据基准」的结论依然成立。仅文档事实性小偏差。
2. **q1 证据分与计划探针有差**(15.99 vs 计划 §5 的 13.794):final.md §四.4 已如实解释——计划对 chunk 1 只冻结内容要点、实现期自行组织措辞,分差反而更大(5.96 vs 3.77,更稳)。非缺陷,已记录即可。

## 五、总评

实现与冻结计划(§2 文件清单、§3 测试设计)一一对应,四查询「专用证据必须排在泛匹配弱 token 命中之前」的验收核心断言在单测与 CLI 两层均绿且经审查者独立复现,断言经负向变体证明有鉴别力;全部改动收敛在允许路径内,暂存区状态符合「只 add 不 commit」要求。**通过。**
