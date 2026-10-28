# S4-B-PT-02 实施计划(规划阶段产物)

## 0. 规划期已核实的事实(只读探针,未落盘)

- **现有基线是红的**:`scripts/tests/test_retrieval_benchmark.py::test_local_benchmark_passes`
  引用 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 与
  `data/benchmark/retrieval_benchmark.jsonl`;`data/` 整体被 `.gitignore`(第 19 行)忽略,
  上述两文件在本工作树**不存在**,实测 `unittest` 以 `FileNotFoundError` 报错。
  → 新基准必须自包含于 `scripts/tests/fixtures/`(不被 ignore,`git check-ignore` 无匹配,可 add)。
- `scripts/tests/fixtures/` 目录当前不存在,需新建目录与两个 jsonl。
- 四条真实查询的权威定义在 `data/benchmark/web_repair_acceptance_cases.jsonl`
  (case_id 前三条:byd_qin_2018_anti_theft_ecu_terminal / byd_qin_trunk_lid_adjustment /
  byd_qin_window_control_system;第四条查询为「窗控系统故障症状表」),
  期望证据:防盗系统 ECU 端子图 p11-12(完整两页 material unit)、门系统 行李箱盖调整 p15、
  窗控系统诊断入口/故障症状表 p7-8。
- 检索器 `packages/retriever/retriever/local_retriever.py` **不改**,其打分对合成语料可预期:
  `content_unit.ecu_terminal_reference` +3.75、系统级查询下 `故障症状表` 正文标记 +3.0
  (页 6-9 再 +0.8)、`行李箱盖调整` 词组 +2.8(+正文 1.4)、`窗控系统` 词组 +2.6(+正文 1.8)、
  流程碎片(正常/异常/跳转/更换线束)-1.2。已按此设计并**探针实测**语料排序(见 §5)。
- `.s4/materialized.json` 仅 `{"paths": []}`,无额外约束。

## 1. 任务理解

为四条真实查询建立**全合成、可复现**的检索基准:

1. `2018年比亚迪秦防盗系统ECU端子图`
2. `秦行李箱盖调整`
3. `比亚迪秦窗控系统`
4. `窗控系统故障症状表`

- 语料 = 单一合成 chunks 文件(证据 chunk + 干扰 chunk,含"泛匹配弱 token"型干扰:
  目录页、跨系统同型页、流程碎片、手册页眉)。
- 断言两层:
  a) cases 文件(沿用 `run_retrieval_benchmark.py::_evaluate_case` 的字段:
  `expected_chunk_types` / `expected_answer_contains` / `expected_metadata` /
  `expected_source_uri_contains` / `expected_page_start`)断言 top-1 即专用证据;
  b) 单测内直接 `LocalRetriever.search` 断言名次:专用证据严格排在指定干扰 chunk 之前,
  且干扰 chunk 确实被召回(score>0)——即「专用证据必须排在泛匹配弱 token 命中之前」的显式排序断言。
- 不设 `required_filters`(可选字段):让全部 chunk 同场竞技,排序断言才有意义。
- 检索器本体零改动;真实数据集运行仅人工附加证据(data/ 本就缺失,记录到未尽事项)。
- 新夹具 `git add`(只 add 不 commit);完成后写 `.s4/final.md`。

## 2. 要新建/修改的文件(逐个)

### A. 新建 `scripts/tests/fixtures/qin_synthetic_chunks.jsonl`(11 条,UTF-8,ensure_ascii=False,一行一 JSON)

探针已验证每条的确切得分(§5)。内容冻结如下(键序即写入序):

1. `qin_anti_theft_ecu_terminal` —— 查询 1 证据。system_diagram;section_title「防盗系统 ECU 端子图」;
   text 含 比亚迪/秦/防盗系统 + 端子号/线色/端子描述 + G2R-28、G2R-15、G2S-06 三行端子表;
   source_file `ha-16-防盗系统20170224.pdf`;source_uri `oss://repair-knowledge/raw/byd/qin/anti_theft/repair_manual/ha-16-防盗系统20170224.pdf`;
   p11-12;brand 比亚迪 / year_start 2017 / year_end 2019 / model 秦 / system 防盗系统 / subsystem 防盗ECU / doc_type repair_manual;
   metadata:`{"detected_values":{"wiring_refs":["G2R-28","G2R-15","G2S-06"]},"content_unit":{"unit_type":"ecu_terminal_reference","complete_pages":[11,12]}}`。
2. `qin_anti_theft_system_overview` —— 干扰(系统级泛页)。system_diagram;「防盗系统 系统框图 智能钥匙 车身控制器 防盗控制器 CAN 通信」;p5;brand 比亚迪/model 秦/system 防盗系统;同 source。
3. `qin_anti_theft_toc` —— 干扰(目录弱 token 泛命中,查询 1 的主要对照组)。chunk_type text;
   「秦乘用车维修手册 防盗系统 目录 / 系统概述 5 系统框图 6 ECU 端子图 11 端子图 11 故障症状表 13」;p2;brand 比亚迪/model 秦;无 system 字段。
4. `qin_ac_ecu_terminal` —— 干扰(跨系统同型页:空调端子图)。system_diagram;「空调系统 ECU 端子图 + G3K-12/G3K-08 两行」;
   p21-22;brand 比亚迪/model 秦/system 空调系统;source_uri 换 hvac 路径;无 content_unit。
5. `qin_trunk_lid_adjustment` —— 查询 2 证据。procedure;section_title「行李箱盖调整」;
   text「图 6-3 行李箱盖调整示意图 + 1、松开行李箱盖铰链固定螺栓; 2、调整行李箱盖与车身轮廓平齐; 3、调整行李箱盖锁扣位置; 4、可靠地拧紧每一个螺栓; 5、确认行李箱盖开启正常并可锁止。」;
   source_file `ha-16a门系统20170224.pdf`;source_uri `…/byd/qin/door_system/repair_manual/ha-16a门系统20170224.pdf`;
   p15;brand 比亚迪/model 秦/system 门系统/subsystem 行李箱盖;metadata 含 `content_unit:{unit_type:"remove_install",complete_pages:[15]}`。
6. `qin_trunk_lid_removal` —— 干扰(同子系统拆装页,命中「行李箱盖」不命中「调整」)。procedure;「行李箱盖拆卸 + 断开行李箱盖线束连接器 + 拆下行李箱盖铰链螺栓并取下行李箱盖 + 行李箱盖安装按拆卸相反顺序进行。」;p13;brand 比亚迪/model 秦/system 门系统。
7. `qin_door_toc` —— 干扰(目录弱 token 泛命中,查询 2 主要对照组)。text;
   「秦乘用车维修手册 门系统 目录 / 门锁控制 5 后视镜 10 行李箱盖拆卸与安装 13 行李箱盖装配与调整 15」;p2;brand 比亚迪/model 秦。
   注意措辞必须是「行李箱盖**装配与**调整」(非连续):规划探针实测若写成连续「行李箱盖调整 15」,
   证据分差仅 0.204(11.356 vs 11.152),过脆;改措辞后分差 4.28(11.356 vs 7.080)。
8. `qin_window_diagnostic_entry` —— 查询 3、4 共同证据(p7-8 完整两页 material unit,对应验收
   `must_be_complete_material_unit`)。chunk_type wiring(沿用检索器已验证的胜出形态);
   section_title「秦乘用车维修手册」;
   text「秦乘用车维修手册 7 结束 故障症状表 故障描述 可能发生部位 整个窗控系统不工作 左前玻璃升降器开关组配电 玻璃升降器电机电源电路 左前车窗开关无法控制左前车窗升降 保险 左前车窗电机 左前车窗开关 线束」;
   source_file `ha16-窗控系统20170224.pdf`;source_uri `…/byd/qin/window_control/repair_manual/ha16-窗控系统20170224.pdf`;
   p7-8;brand 比亚迪/model 秦/system 窗控系统;metadata 含 `content_unit:{unit_type:"diagnostic_procedure",complete_pages:[7,8]}`。
9. `qin_window_flow_fragment` —— 干扰(流程碎片,弱 token)。procedure;p26;
   「正常 更换线束 异常 正常 跳转到对应玻璃升降器回路检查 B 检查窗控系统电源 A」(触发 -1.2 碎片惩罚);system 窗控系统。
10. `qin_window_header` —— 干扰(页眉弱 token)。text;p3;「秦乘用车维修手册 3 窗控系统」。
11. `qin_window_frame_diagram` —— 干扰(系统级泛页)。system_diagram;p5;「窗控系统 系统框图 玻璃升降器电机 车窗开关 车身控制器 LIN 通信」;system 窗控系统。

### B. 新建 `scripts/tests/fixtures/qin_retrieval_benchmark.jsonl`(4 条 cases,格式沿用 `_evaluate_case`)

```jsonl
{"case_id":"qin_2018_anti_theft_ecu_terminal","question":"2018年比亚迪秦防盗系统ECU端子图","expected_chunk_types":["system_diagram"],"expected_answer_contains":["ECU","端子"],"expected_metadata":{"brand":"比亚迪","model":"秦","system":"防盗系统"},"expected_source_uri_contains":"anti_theft","expected_page_start":11}
{"case_id":"qin_trunk_lid_adjustment","question":"秦行李箱盖调整","expected_chunk_types":["procedure"],"expected_answer_contains":["行李箱盖","调整"],"expected_metadata":{"brand":"比亚迪","model":"秦","system":"门系统"},"expected_source_uri_contains":"door_system","expected_page_start":15}
{"case_id":"qin_window_control_system","question":"比亚迪秦窗控系统","expected_chunk_types":["wiring"],"expected_answer_contains":["窗控系统"],"expected_metadata":{"brand":"比亚迪","model":"秦","system":"窗控系统"},"expected_source_uri_contains":"window_control","expected_page_start":7}
{"case_id":"qin_window_symptom_table","question":"窗控系统故障症状表","expected_chunk_types":["wiring"],"expected_answer_contains":["故障症状表"],"expected_metadata":{"brand":"比亚迪","model":"秦","system":"窗控系统"},"expected_source_uri_contains":"window_control","expected_page_start":7}
```

(写入时保持一行一 case、UTF-8 中文直存;与 `data/benchmark/web_repair_acceptance_cases.jsonl` 风格一致。)

### C. 修改 `scripts/tests/test_retrieval_benchmark.py`

1. **既有用例守卫(最小必要改动,在本文件允许路径内)**:`test_local_benchmark_passes` 加
   `@unittest.skipUnless((ROOT/"data"/"local-pipeline-demo"/"doc_b48_oil_service.chunks.jsonl").exists()
   and (ROOT/"data"/"benchmark"/"retrieval_benchmark.jsonl").exists(), "demo benchmark data not present in this worktree (data/ is gitignored)")`。
   理由:本工作树 data/ 缺失该测试必红,阻塞验收;skipUnless 在数据存在处仍原样执行,不删除任何逻辑。
2. **新增 4 个用例**(新类 `QinSyntheticRetrievalBenchmarkTest`):
   - 模块顶部:`from retriever import LocalRetriever`(`run_retrieval_benchmark` 导入时已把
     `packages/retriever` 插入 `sys.path`,可直接导入);
     常量 `QIN_CHUNKS = ROOT/"scripts"/"tests"/"fixtures"/"qin_synthetic_chunks.jsonl"`、
     `QIN_CASES = …/"qin_retrieval_benchmark.jsonl"`。
   - `setUpClass`:`LocalRetriever.from_jsonl(QIN_CHUNKS)` + `run_benchmark(QIN_CHUNKS, QIN_CASES)`
     结果按 case_id 建字典,四用例共享。
   - 辅助 `assert_ranking(question, evidence_id, weaker_ids)`:`search(question, top_k=11)`;
     断言 `ids[0] == evidence_id`;每个干扰 `assertIn(cid, ids)`(确被召回)且
     `rank[evidence] < rank[cid]`(证据严格在前)。
   - 四个方法(每个先断言对应 outcome.passed 且 top_chunk_id 为证据 chunk_id,再做排序断言):
     1. `test_anti_theft_ecu_terminal_evidence_before_generic_hits`
        干扰:`qin_anti_theft_toc`、`qin_ac_ecu_terminal`、`qin_anti_theft_system_overview`
     2. `test_trunk_lid_adjustment_evidence_before_generic_hits`
        干扰:`qin_door_toc`、`qin_trunk_lid_removal`
     3. `test_window_control_system_evidence_before_generic_hits`
        干扰:`qin_window_frame_diagram`、`qin_window_flow_fragment`、`qin_window_header`
     4. `test_window_symptom_table_evidence_before_generic_hits`
        干扰:`qin_anti_theft_toc`(跨系统目录在 q4 下排第 2,是实测最强泛匹配)、
        `qin_window_frame_diagram`、`qin_window_flow_fragment`、`qin_window_header`

## 3. 测试设计(先红后绿)

- **红 1(咬合证明)**:先只写入测试方法(夹具未建)→
  `.venv/bin/python -m unittest scripts.tests.test_retrieval_benchmark -v` →
  4 个新用例 `FileNotFoundError`(红);记录输出。
- **红 2(排序断言确有鉴别力,规划期已实测并记录)**:目录行若用连续「行李箱盖调整 15」,
  证据对目录分差仅 0.204(11.356 vs 11.152)——排序接近翻转,证明「证据居首」断言针对真实竞争,
  而非形式上恒真;实现期可再跑一次该变体作为负向证据(内联 python,不落盘)。
- **绿**:写入两个夹具后同命令 → 4 passed + 1 skipped(exit 0);
  CLI:`.venv/bin/python scripts/run_retrieval_benchmark.py --chunks scripts/tests/fixtures/qin_synthetic_chunks.jsonl --cases scripts/tests/fixtures/qin_retrieval_benchmark.jsonl`
  → exit 0,JSON `passed=4 total=4`。
- 佐证(可选,检索器未改动):`.venv/bin/python -m unittest packages/retriever/tests/test_local_retriever.py`。
- 真实数据集运行不作判据(data/ 缺失),记入未尽事项。

## 4. 风险与顺序

**顺序**
1. 修改测试文件:守卫 + 4 新用例 → 跑红(红 1),留存输出。
2. 写入夹具 A、B(内容照 §2,不得再改措辞——分差已按此冻结)。
3. 跑单测至绿;跑 CLI 至 exit 0;留存分数/名次(§5 表)作 final.md 证据。
4. `git add scripts/tests/fixtures/qin_synthetic_chunks.jsonl scripts/tests/fixtures/qin_retrieval_benchmark.jsonl`
   (只 add 不 commit;测试文件的修改按规则不入暂存)。
5. `git status --porcelain` + `git diff --cached --name-only` 核对:暂存区仅两夹具,无其他跟踪文件改动。
6. 写 `.s4/final.md`:改动清单、新增/修改测试、验收命令逐条贴退出码/结论、未尽事项。

**风险与对策**
- *分差脆*:语料措辞冻结(尤其 qin_door_toc 的「装配与调整」、证据 chunk 的领域词与 content_unit);
  检索器打分是确定性的(无随机),冻结语料 ⇒ 结果可复现;四查询最小分差 ≥2(见 §5)。
- *越界*:只动 §2 三个文件 + `.s4/`;一切验证用内联 python(PYTHONDONTWRITEBYTECODE=1,免产 `__pycache__`);
  不碰 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表;不 commit/push/联网/装依赖。
- *既有用例在本树必红*:以 skipUnless 守卫(数据存在时行为不变),并在 final.md 中明示这是对既有测试的
  最小必要改动及原因。
- *jsonl 规范*:UTF-8 无 BOM、一行一记录、末行带换行、中文不转义;写毕用
  `python -c "json.loads"` 逐行自检。
- *git add 失败可能*:已确认无 ignore 规则匹配该路径;若 add 被拒(权限/钩子),如实记录并停止,不得 force。

## 5. 探针实测记录(2026-10-27,现行检索器,语料=§2 冻结版)

| 查询 | #1 证据(分) | 最强干扰(分) | 分差 |
|---|---|---|---|
| q1 2018年比亚迪秦防盗系统ECU端子图 | qin_anti_theft_ecu_terminal 13.794 | qin_anti_theft_toc 10.027 | 3.77 |
| q2 秦行李箱盖调整 | qin_trunk_lid_adjustment 11.356 | qin_trunk_lid_removal 7.080(次强 qin_door_toc 6.586) | 4.28 |
| q3 比亚迪秦窗控系统 | qin_window_diagnostic_entry 15.044 | qin_window_frame_diagram 11.128 | 3.92 |
| q4 窗控系统故障症状表 | qin_window_diagnostic_entry 13.579 | qin_anti_theft_toc 9.890 | 3.69 |

四查询 top-1 均为专用证据且满足各自 case 的全部 `_evaluate_case` 断言(探针已按字段逐项核对:
chunk_type / answer_contains / metadata / source_uri / page_start)。
