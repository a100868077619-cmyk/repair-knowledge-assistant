# PT-01 交付报告(修复收尾阶段终版):来源登记 fail-closed 写入门禁

独立复核(`.s4/review.md`,2026-10-27)结论:**通过,无阻断性缺陷、无必须修复项**。
按收尾阶段规则,本阶段**未做任何代码改动**;仅重跑全部验收命令(结果与复核一致)
并将唯一可选文档修正项(命令 2 聚合 blocker 数 30 → 实测 **34**)落入本报告。

## 一、改动清单(4 个新文件,全部已 git add;零修改既有文件)

| 文件 | 说明 |
| --- | --- |
| `scripts/check_source_registration.py` | 门禁入口。逐行解析 JSONL(跳空白行);支持包装形态 `{"record": {...}}` 与裸记录形态;非法行/非对象行产出 `input_line_invalid_json:<n>` 等门禁级 blocker(拒绝而非崩溃);复用 `contract_draft_validation.assess_source_authority`(scripts/contract_draft_validation.py:506)并对结果再 `sorted(set(...))`;输出逐行 `LINE n: PASS\|REJECT` + `BLOCKERS (sorted, deduplicated):` 聚合并集;任一行有 blocker 即整批 rc=1;用法错误 rc=2(argparse 缺参/缺值/多余参数、文件不可读、空文件按 fail-closed 归入) |
| `scripts/tests/test_source_registration_gate.py` | 16 个测试用例(见第二节) |
| `scripts/tests/fixtures/source-registration-valid-candidate.json` | 合成合法候选记录(裸记录形态,全合成值),用于 CLI 通过路径 |
| `scripts/tests/fixtures/source-registration-demo-unreviewed.json` | 合成 demo 风格无审核证据记录(review `not_recorded`、审核字段全空、未分类),用于"demo 恒拒"断言 |

未修改任何既有文件;`scripts/contract_draft_validation.py`、`.s4/inputs/PT-01/fixtures.jsonl`
只读;docs/design、packages/fleet_control、reports、登记表零接触。
仅 import 标准库 + 本地 `contract_draft_validation`(其自身亦仅标准库):无网络、无写文件、
无 subprocess(实现内)、无云调用;不登记真实来源、不把 demo 资料升级为已验证来源
(PASS 文案明示 `production use remains blocked (contract_not_approved)`)。

## 二、新增测试(16 用例,`scripts/tests/test_source_registration_gate.py`)

- `FixtureBlockerTest`(硬性要求 a:逐条断言夹具 blocker 判定):
  - `test_each_fixture_blocker_expectation`:逐条断言 `.s4/inputs/PT-01/fixtures.jsonl`
    的 AUTH-01…AUTH-15(AUTH 编号顺序亦断言)—— `blockers_exact` 精确相等(排序去重后)、
    `blockers_contains` 全包含、`blockers_sorted_dedup` 排序去重不变式;并交叉断言
    `candidate_authority_complete ⇔ 无 blocker`;夹具文件缺失时 setUpClass 显式 fail 不 skip;
  - `test_fixture_pack_gate_run_rejects_whole_batch`:整包跑门禁,15 条中恰 1 条
    (AUTH-01)通过,聚合清单含 `authority_review_blocks_classification:not_recorded` 且排序去重;
- `DemoStyleAlwaysRejectedTest`(硬性要求 b:demo 风格无审核证据记录恒拒):
  - AUTH-11(demo not_recorded + 无审核证据)恒拒且含
    `authority_review_blocks_classification:not_recorded`;
  - 本地 demo 夹具经批处理门禁恒拒;
  - 变体扫描 4 种(not_recorded / pending_review / review 整体缺失 / 审核字段全空)全部恒拒;
- `CliGateTest`(退出码契约 0/1/2):
  - 合法单记录 → 0;夹具整包 → 1;裸记录形态与包装形态判定等价(AUTH-02);
    非法 JSON 行 → 1 含 `input_line_invalid_json:2` 不崩溃;
    用法错误族(无参数 / `--check` 缺值 / 多余参数 / 文件不存在 / 空白文件)全部 =2;
  - subprocess 真跑 CLI 3 条:合法=0、demo=1(输出含 REJECT 与 not_recorded 码)、缺文件=2;
- `GateParsingTest`:解析/抽取单元断言(空行跳过、行号保留、包装/裸/坏形态)。

## 三、验收命令及结果(修复收尾阶段重跑,2026-10-27)

运行目录:仓库根;Python:`.venv/bin/python`。

| # | 命令 | 期望 | 实际(本次重跑) | 结论 |
| --- | --- | --- | --- | --- |
| 1 | `.venv/bin/python -m unittest scripts/tests/test_source_registration_gate.py -v` | rc=0 | **rc=0**,16 tests OK(0.141s)全绿 | 通过 |
| 2 | `.venv/bin/python scripts/check_source_registration.py --check .s4/inputs/PT-01/fixtures.jsonl` | rc=1 | **rc=1**;LINE 1(AUTH-01)PASS,LINE 2–15 REJECT;聚合 **34 个**去重 blocker 稳定排序,含 `authority_review_blocks_classification:not_recorded` | 通过 |
| 3 | 同 CLI,合法合成候选 JSONL(本地夹具压缩为单行 JSONL) | rc=0 | **rc=0**,`LINE 1: PASS` + `GATE PASS: 1 record(s) … production use remains blocked (contract_not_approved)` | 通过 |
| 4 | 同 CLI,demo 无审核记录 JSONL | rc=1 | **rc=1**,含 `authority_review_blocks_classification:not_recorded` 等 7 个 blocker | 通过 |
| 5 | CLI 无参数 | rc=2 | **rc=2** | 通过 |
| 6 | CLI `--check`(缺值) | rc=2 | **rc=2** | 通过 |
| 7 | CLI `--check <path> extra`(多余参数) | rc=2 | **rc=2** | 通过 |
| 8 | CLI `--check` 不存在文件 | rc=2 | **rc=2** | 通过 |
| 9 | CLI `--check` 纯空白文件 | rc=2 | **rc=2**(零记录按 fail-closed 归入用法错误) | 通过 |
| 10 | 回归:`.venv/bin/python -m unittest scripts/tests/test_contract_draft_validation.py` | rc=0 | **rc=0**,94 tests OK | 通过 |
| 11 | 全量:`.venv/bin/python -m unittest discover -s scripts/tests -p "test_*.py"` | 参考 | **rc=1**:121 tests,仅 1 个存量 error(见下) | 与复核一致 |

命令 11 唯一失败(与本任务无关,复核已归因):`test_retrieval_benchmark.RetrievalBenchmarkTest.test_local_benchmark_passes`
因 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 失败——该数据目录
在工作树中本就不存在;本次交付为 4 个纯新增文件,零修改既有文件,与该数据路径无交集,属存量环境缺数据。

## 四、硬性边界核对(收尾阶段复核)

- 改动仅在允许 glob 内(上述 4 文件),`git diff --cached --name-only` 恰为这 4 个新文件;
  `git diff --name-only`(未暂存)为空;修复收尾阶段零新增代码改动;
- 未 commit / 未 push / 未联网 / 未安装依赖 / 未触发任何云服务;HEAD 仍为 3682f2c;
- 未改动 docs/design、packages/fleet_control、reports、登记表;
- 仅离线、仅合成夹具、零云调用;脚本只读只打印,不自动登记任何真实来源,
  不把 demo 资料升级为已验证来源。

## 五、未尽事项

- 复核观察项(非缺陷):冻结输入实际以 `expect.blockers_exact` / `blockers_contains` /
  `blockers_sorted_dedup` 子字段承载期望(规格措辞为 `expected_blockers`);实现按冻结输入
  真实 schema 断言,判定合理,已维持;
- `reviewed_at_in_future` 以真实时钟判定:AUTH-01/05 使用 2026-10-01 与 2030-01-01,
  当前时钟(2026-10-27)下稳定;若回放环境时钟早于 2026-10-01,这些期望会翻转
  (规格未要求 `--as-of`,未加属规格内选择;风险已记录);
- 空文件/零记录归入退出码 2:规格未定义空输入行为,实现按 fail-closed 归入"用法错误"族
  并有测试锁定;
- `scripts/tests/test_retrieval_benchmark.py` 的存量数据缺失失败与本任务无关,未处理
  (超出允许改动路径)。
