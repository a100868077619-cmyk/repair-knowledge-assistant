# S4-B-PT-02 实现阶段报告

实现完全按 `.s4/plan.md` 冻结版执行,无偏离。检索器本体零改动;未 commit/push;未联网;未装依赖。

## 产物

| 文件 | 动作 | git 状态 |
|---|---|---|
| `scripts/tests/fixtures/qin_synthetic_chunks.jsonl` | 新增(11 条合成 chunk) | 已 add(A) |
| `scripts/tests/fixtures/qin_retrieval_benchmark.jsonl` | 新增(4 条 cases) | 已 add(A) |
| `scripts/tests/test_retrieval_benchmark.py` | 修改(skipUnless 守卫 + 新类 4 用例) | 未暂存(按规则) |

## 验收记录(均于 2026-10-27 实测)

1. **红 1(夹具缺失,先红后绿)**:
   `.venv/bin/python -m unittest scripts.tests.test_retrieval_benchmark -v`
   → `FAILED (errors=1, skipped=1)`,EXIT=1。
   `QinSyntheticRetrievalBenchmarkTest.setUpClass` 报 `FileNotFoundError: …/qin_synthetic_chunks.jsonl`;
   既有 `test_local_benchmark_passes` 正确 skip。
2. **夹具 JSON 规范自检**:11+4 行逐行 `json.loads` 通过、UTF-8 无 BOM、末行带换行,EXIT=0。
3. **绿**:
   `.venv/bin/python -m unittest scripts.tests.test_retrieval_benchmark -v`
   → `Ran 5 tests … OK (skipped=1)`,EXIT=0(4 新用例全过 + 1 skip)。
4. **CLI 基准**:
   `.venv/bin/python scripts/run_retrieval_benchmark.py --chunks scripts/tests/fixtures/qin_synthetic_chunks.jsonl --cases scripts/tests/fixtures/qin_retrieval_benchmark.jsonl`
   → `passed=4, total=4, pass_rate=1.0`,top_chunk_id 逐条正确,EXIT=0。
5. **排序探针(冻结语料,top-5)**:

   | 查询 | #1 证据(分) | 最强干扰(分) | 分差 |
   |---|---|---|---|
   | q1 2018年比亚迪秦防盗系统ECU端子图 | qin_anti_theft_ecu_terminal 15.9900 | qin_anti_theft_toc 10.0275 | 5.96 |
   | q2 秦行李箱盖调整 | qin_trunk_lid_adjustment 11.3556 | qin_trunk_lid_removal 7.1377 | 4.22 |
   | q3 比亚迪秦窗控系统 | qin_window_diagnostic_entry 15.0444 | qin_window_frame_diagram 8.7119 | 6.33 |
   | q4 窗控系统故障症状表 | qin_window_diagnostic_entry 13.5793 | qin_anti_theft_toc 9.8896 | 3.69 |

   四查询中各用例声明的全部干扰 chunk 均被召回(score>0)且严格排在证据之后。
   q2/q4 与计划 §5 探针完全一致;q1 证据分更高(chunk 1 措辞按计划要点自行组织,分差更大,断言不受影响)。
6. **负向变体探针(内存内,不落盘)**:door_toc 改为连续「行李箱盖调整 15」后,
   q2 排序变为 11.3556(证据)vs 11.1517(toc),分差仅 0.204——与计划 §3 预测一致,
   证明「证据居首」断言针对真实竞争,非恒真。
7. **佐证**:`.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py`
   → 17 ok / 5 ERROR;5 个 ERROR 全部为 `FileNotFoundError: data/…`(data/ 被 gitignore,
   既有基线红,与本次改动无关,检索器未改动)。

## 操作记录(透明性)

验证期曾误用带 pathspec 的 `git stash` 核对既有状态,短暂暂存了测试文件改动;
随即 `git stash pop`(EXIT=0)完整恢复并重跑单测确认仍绿(OK, skipped=1, EXIT=0),
stash 已清空,净效果为零。最终 `git status --porcelain`:
`A` 两夹具、` M` 测试文件、`??` 仅 .s4/.venv/node_modules,无其他跟踪文件改动,无 __pycache__。

## 遗留

见 `.s4/final.md` 未尽事项。
