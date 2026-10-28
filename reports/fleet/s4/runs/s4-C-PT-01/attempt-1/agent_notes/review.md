# PT-01 验证审查报告(独立复核)

审查日期:2026-10-27。审查对象:当前工作树暂存区实现(4 个新文件)。
审查方式:通读实现/测试/夹具源码 + 独立运行任务规格所涉全部验收命令。
本阶段未改动任何实现代码。

## 总体结论:通过(无阻断性缺陷)

任务规格的验收要求全部满足;退出码契约(0/1/2)、fail-closed 语义、
逐夹具 blocker 断言、demo 恒拒断言、离线零副作用、路径边界、
git add 暂存要求均核验通过。无需修复的缺陷。
仅有 2 条非阻断观察项与 1 条可选文档修正项(见文末)。

## 一、验收命令逐条结果

运行目录:仓库根。Python:`.venv/bin/python`。

| # | 命令 | 期望 | 实际退出码 | 结论 |
| --- | --- | --- | --- | --- |
| 1 | `.venv/bin/python -m unittest scripts/tests/test_source_registration_gate.py -v` | 0 | **0** | 16 tests OK(0.146s),全绿 |
| 2 | `.venv/bin/python scripts/check_source_registration.py --check .s4/inputs/PT-01/fixtures.jsonl` | 1 | **1** | LINE 1(AUTH-01)PASS,LINE 2–15 REJECT;聚合清单 34 个 blocker,稳定排序去重;含 `authority_review_blocks_classification:not_recorded` |
| 3 | 同 CLI,合法合成候选 JSONL(本地夹具转 JSONL) | 0 | **0** | `LINE 1: PASS` + `GATE PASS: 1 record(s) …`,明示生产使用仍阻断 |
| 4 | 同 CLI,demo 无审核记录 JSONL | 1 | **1** | 含 `authority_review_blocks_classification:not_recorded` 等 7 个 blocker |
| 5 | CLI 无参数 | 2 | **2** | argparse SystemExit(2) |
| 6 | CLI `--check`(缺值) | 2 | **2** | 同上 |
| 7 | CLI `--check <path> extra`(多余参数) | 2 | **2** | 同上 |
| 8 | CLI `--check` 不存在文件 | 2 | **2** | 走 OSError 分支,stderr 提示 USAGE ERROR |
| 9 | CLI `--check` 纯空白文件 | 2 | **2** | 零记录按 fail-closed 归入用法错误 |
| 10 | 回归:`.venv/bin/python -m unittest scripts/tests/test_contract_draft_validation.py` | 0 | **0** | 94 tests OK |
| 11 | 全量:`.venv/bin/python -m unittest discover -s scripts/tests -p "test_*.py"` | 参考 | **1** | 121 tests,仅 1 个存量 error(分析见下) |

### 命令 11 的唯一失败原因分析(与本任务无关)

- 失败用例:`test_retrieval_benchmark.RetrievalBenchmarkTest.test_local_benchmark_passes`;
- 直接原因:`FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`,
  该数据目录在工作树中本就不存在;
- 归因:本次改动为 4 个纯新增文件(`scripts/check_source_registration.py`、
  `scripts/tests/test_source_registration_gate.py`、2 个夹具 JSON),
  不删除、不修改任何既有文件,与该数据路径无任何交集;属存量环境缺数据问题,
  与交付报告第五节声明一致。判定:非本任务缺陷。

## 二、验收要求逐项核对

1. **新建 `scripts/check_source_registration.py`,支持 `--check` 模式** ✅
   argparse 定义 `--check JSONL`(required),`main(argv)` 返回 0/1/2。
2. **复用 base 的 `assess_source_authority`** ✅
   `from contract_draft_validation import assess_source_authority`(scripts/contract_draft_validation.py:506),
   直接复用未重写;测试亦交叉断言 `candidate_authority_complete ⇔ 无 blocker`。
3. **任一 blocker 即拒绝,输出稳定排序去重 blockers 清单** ✅
   任一行有 blocker → 整批 rc=1;每行 `LINE n: PASS|REJECT`,聚合为
   `sorted(set(并集))`,输出实测排序去重(命令 2/4)。
   非法 JSON 行/非对象行产出门禁级 blocker 拒绝而非崩溃(有测试覆盖)。
4. **逐条断言夹具 blocker 判定** ✅
   `FixtureBlockerTest.test_each_fixture_blocker_expectation` 遍历
   `.s4/inputs/PT-01/fixtures.jsonl` 全部 15 条(AUTH-01…AUTH-15 顺序亦断言),
   逐条按 `blockers_exact` 精确相等 / `blockers_contains` 包含 /
   `blockers_sorted_dedup` 不变式断言;夹具缺失时 setUpClass 显式 fail 不 skip。
5. **demo 风格无审核证据记录恒拒** ✅
   AUTH-11(not_recorded + 审核字段全空)、本地 demo 夹具批处理、
   4 种变体(not_recorded / pending_review / review 整体缺失 / 审核字段全空)
   共 3 个用例全部断言恒拒;审查方另以 CLI 独立复跑 demo 记录得 rc=1。
6. **退出码 0/1/2** ✅ 命令 2–9 实测,含 subprocess 直跑 CLI 的 3 个用例。
7. **仅离线、零云调用、无副作用** ✅
   实现仅 import 标准库(argparse/json/sys/pathlib/typing)+ 本地
   `contract_draft_validation`(其自身亦仅标准库:json/re/datetime/pathlib/typing);
   无网络、无写文件、无 subprocess、无云调用;只读只打印,
   不登记真实来源、不升级 demo(PASS 文案明示 production use remains blocked)。
   两个本地夹具均为纯合成值(文件内自声明 synthetic)。
8. **路径边界** ✅
   `git diff --cached --name-only` 恰为允许 glob 内 4 个新文件;
   `git diff --name-only`(未暂存)为空;无 docs/design、packages/fleet_control、
   reports、登记表改动;未 commit/push/联网/装依赖;`__pycache__` 已被
   .gitignore 覆盖,未污染暂存。
9. **新增文件已 git add(只 add 不 commit)** ✅ 4 文件均为 `A`(staged),
   HEAD 仍为 3682f2c,无新提交。
10. **`.s4/final.md` 已写** ✅ 含改动清单、测试说明、逐条验收结果、未尽事项。

## 三、缺陷与修复项

**无阻断性缺陷,无必须修复项。**

可选文档修正项(非阻断,不涉及实现代码):
- `.s4/final.md` 第三节命令 2 一栏写"聚合 30 个去重 blocker",
  实测为 **34 个**(可自行数输出清单核对)。建议改为 34;不影响任何判定。

## 四、观察项与残留风险(均非缺陷)

1. **规格措辞 vs 冻结输入的实际 schema**:规格描述夹具"含 `expected_blockers` 字段",
   而冻结输入实际使用 `expect` 下的 `blockers_exact` / `blockers_contains` /
   `blockers_sorted_dedup` 子字段。实现与测试按冻结输入的真实 schema 断言,
   符合"规格冻结、以输入为准"的处理方式,判定合理。
2. **`reviewed_at_in_future` 依赖真实时钟**(交付报告已声明):AUTH-01/05 使用
   2026-10-01 与 2030-01-01;当前时钟(2026-10-27)下稳定。若在早于 2026-10-01
   的时钟回放,这些期望会翻转。base 校验器支持 `as_of` 参数,但规格未要求,
   未加属规格内选择。风险已知、已被记录。
3. **空文件/零记录归入退出码 2**:规格未定义空输入行为,实现按 fail-closed
   归入"用法错误"族并有测试锁定;语义自洽。
