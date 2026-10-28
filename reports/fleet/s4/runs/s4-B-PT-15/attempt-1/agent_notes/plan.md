# PT-15 实施计划:材料映射与搜索数据集同步一致性检查

规划阶段产物(只读分析 + 本文件;未改动任何允许路径文件)。
任务规格冻结出处:`docs/design/fleet-pilot-tasklist-draft-v0.1.md` PT-15 段(约 L195-215)。

## 1. 任务理解

新建一致性检查脚本 `scripts/check_material_mapping_sync.py`:
给定**映射源 JSON**(权威 material mapping)与**同步后数据集夹具**(本地检索数据集)两个路径参数,校验:

1. **material-unit id 集合一致**:源与数据集的 `material_unit_id` 集合双向相等
   (删 id / 多出 id 都算漂移);
2. **单位字段未漂移**:每个 id 的单位定位/范围字段一致;
3. **摘要字段未漂移**:每个 id 的摘要(`section_title`)一致。

三类注入漂移(删 id、改单位、改摘要)必须被检出并以**非零退出码**结束;
干净夹具**零误报**(退出 0、无漂移输出)。

### 数据形态证据(仓库现状)

- **映射源**:记录结构 = `config/catalog/material_mapping.schema.json`
  (必填 `material_unit_id/source_document_id/source_file/page_start/page_end/
  vehicle_refs/repair_refs/provenance`,可选 `source_uri/section_title/
  content_refs/completeness`);由 `packages/catalog/catalog/material_mapping_builder.py`
  产出;真实管线落盘为 chunks 旁的 `combined_material_mappings.jsonl`
  (`services/api-query/src/api_query/app.py:1114`)。
- **同步后数据集**:`app.py:2142 _attach_material_mapping` / `app.py:2173
  _material_unit_summary` 把映射投影为 material unit summary 挂进检索结果,
  字段含 `material_unit_id/source_document_id/source_file/source_uri/
  page_start/page_end/section_title/vehicle_refs/repair_refs/content_refs/
  completeness/provenance`,且**可能附加额外字段**(如 `document`、评分)——
  检查器不得因这些额外字段误报。
- 既有检查脚本约定(参照 `scripts/sync_oss_material_tree.py`):
  `argparse` + `main() -> int` + `raise SystemExit(main())`,stdlib only。
- 测试约定(参照 `scripts/tests/test_check_wechat_public_entry.py`):
  从仓库根 `.venv/bin/python -m unittest scripts/tests/test_xxx.py` 直接可运行
  (已实测 OK,Python 3.14.4;`scripts/` 为命名空间包,测试内
  `from scripts.check_... import ...`)。

## 2. 设计决策

- **比较策略 = 显式字段白名单,不做整对象深比较**:
  - id 集合:双向差集。
  - 单位字段(每个 id):`page_start`、`page_end`、`source_document_id`、`source_file`
    (单位的文档定位与页码范围;"改单位"注入点)。
  - 摘要字段(每个 id):`section_title`("改摘要"注入点)。
  - 缺失与 `null` 归一化为等价(`record.get(field)`);`vehicle_refs/repair_refs/
    content_refs/completeness/provenance` 等复杂投影**不逐字段深比**——同步链路
    会做富化(如 `document` 挂载),深比必然误报,违背"零误报"验收。
  - 数据集条目多出的**额外字段**(document/score 等)不视为漂移。
- **退出码**:`0` 一致;`1` 检出漂移;`2` 输入/用法错误(文件不存在、JSON
  解析失败、结构无法识别、记录缺 `material_unit_id`、单文件内 id 重复)。
  `2` 与 argparse 用法错误码天然一致。
- **输入加载器**(两个参数同一逻辑,结构上有原则的宽容,失败即硬错误不静默):
  1) 顶层 JSON 数组 → 记录列表;
  2) JSON 对象 → 取第一个名为 `material_units/units/records/mappings/items`
     的列表值字段(命中多个或零个 → exit 2);
  3) `.jsonl`/`.ndjson` 后缀 → 按行解析 JSONL(对齐真实
     `combined_material_mappings.jsonl`)。
  每条记录必须是含非空字符串 `material_unit_id` 的对象,否则 exit 2
  (对齐 `app.py:1153` 对缺 id 记录直接抛错的行为,检查器作为门禁更严格)。
- **可测结构**:`load_records(path)`、`collect_drift(source, dataset) -> list[str]`、
  `main(argv=None) -> int` 纯函数化,模块导入无副作用;漂移消息含
  id + 字段 + 期望/实际值(英文,与仓库其余脚本一致)。
- **依赖**:仅 stdlib(argparse/json/pathlib/sys/re),不装任何包,不联网,不触云。

## 3. 要新建/修改的文件(逐个,全部为新增,均属允许 glob)

| # | 文件 | 内容 |
|---|------|------|
| 1 | `scripts/check_material_mapping_sync.py` | 检查器本体:argparse 两个位置参数 `mapping_source`、`synced_dataset`;加载器 + 白名单比较 + 漂移报告(逐条 `[missing-id]/[extra-id]/[field-drift] ...` + 汇总行)+ 退出码 0/1/2 |
| 2 | `scripts/tests/test_check_material_mapping_sync.py` | unittest 套件(见 §4);`ROOT = Path(__file__).resolve().parents[2]` 锚定并防御性 `sys.path.insert`,fixture 路径由 ROOT 拼接,不依赖 cwd |
| 3 | `scripts/tests/fixtures/material_sync_source_clean.json` | 干净映射源:3 条 schema 合法记录(镜像 builder 测试数据):跨页 ECU 端子图(doc_byd_qin_2018_anti_theft, p11-12)、单页行李箱盖调整(doc_byd_qin_body, p15)、页范围窗控症状表(doc_byd_qin_window, p7-8);id 形如 `material-doc_byd_qin_2018_anti_theft-11-12-system_diagram-unit`,满足 `^[a-z0-9][a-z0-9_.:-]*$` |
| 4 | `scripts/tests/fixtures/material_sync_dataset_clean.json` | 干净同步数据集:`{"material_units": [...]}` 包装(顺带覆盖加载器分支 2);条目 = 单位摘要投影,**刻意附加** `document: null`、`score` 等额外字段以证明零误报 |
| 5 | `scripts/tests/fixtures/material_sync_dataset_missing_id.json` | 删 id 注入:删去"行李箱盖调整"条目 |
| 6 | `scripts/tests/fixtures/material_sync_dataset_unit_drift.json` | 改单位注入:ECU 端子图条目 `page_end` 12 → 15 |
| 7 | `scripts/tests/fixtures/material_sync_dataset_summary_drift.json` | 改摘要注入:窗控症状表条目 `section_title` 改为旧标题 |

说明:多余 id、非法输入等场景在测试内对干净 fixture 做副本变异后写
`tempfile` 断言,不再增设 fixture 文件(避免夹具膨胀;7 个文件已覆盖规格
点名的三类注入与干净对)。

## 4. 测试设计(先红后绿)

**先红**:先写测试文件与全部夹具并运行
`.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py`
→ 预期 ImportError/失败(脚本尚不存在),留存输出作为红点证据。

**后绿逐条**(与验收标准一一对应):

- G1 零误报:`collect_drift(clean_source, clean_dataset) == []`;
  `main([source, dataset]) == 0`;subprocess 真跑 CLI 退出码 0 且无
  `[field-drift]`/`[missing-id]`/`[extra-id]` 输出。
- G2 删 id 检出:`main([source, missing_id_fixture]) == 1`,消息含被删 id
  与 `missing`;subprocess 退出码非零。
- G3 改单位检出:`main([source, unit_drift]) == 1`,消息含该 id、字段
  `page_end`、期望 12 与实际 15。
- G4 改摘要检出:`main([source, summary_drift]) == 1`,消息含该 id、字段
  `section_title` 及新旧值。
- G5 多出 id 检出(集合双向):tempfile 副本追加一条未知 id 条目 → 退出 1,
  消息含 `extra` 与该 id。
- G6 输入错误:文件不存在 / JSON 语法错 / 顶层结构无法识别 / 记录缺
  `material_unit_id` / 同文件 id 重复 → 各自 `== 2`。
- G7 用法错误:无参数运行 → SystemExit(2)(argparse 约定)。
- G8 额外字段容忍(零误报的反向钉子):数据集条目含 `document`/`score`
  额外字段时不产生漂移(已内嵌于 G1 夹具,单独断言消息列表为空)。

**回归护栏**(非本套件内,验收命令):既有
`packages/catalog/tests/test_material_mapping_builder.py` 保持 4 例全绿
(规划阶段已实测基线:`Ran 4 tests ... OK`)。

## 5. 风险与顺序

### 风险

1. **白名单过严/过宽**:过严→同步富化字段误报;过宽→漂移漏检。
   对策:白名单只含规格点名的字段;G1+G8 钉零误报,G3+G4 钉必检出。
2. **缺字段 vs null 语义**:源无 `section_title`(schema 可选)而数据集有值
   是否算漂移——决策:算(同步不得发明/丢失标题),`get()` 归一化后比较;
   该决策已写入 §2,如评审异议仅一行改动。
3. **退出码冲突**:argparse 自身用 2 → 语义上对齐为"输入/用法错误=2",
   无冲突;文档化于脚本 docstring。
4. **运行方式依赖 cwd**:验收命令从仓库根运行;测试内 ROOT 锚定 +
   防御性 sys.path.insert 双保险(已实测 `-m unittest scripts/tests/...` 可用)。
5. **依赖/越界**:stdlib only;所有写入仅限 3 个允许 glob + `.s4/`;
   不 commit/push、不联网、不触 `docs/design/**`、`packages/fleet_control/**`、
   `reports/**`、登记表。

### 顺序

1. 写夹具(§3 #3-#7)与测试文件(#2)→ 跑红,留存输出。
2. 实现检查器(#1)→ 跑绿:
   `.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py`。
3. 手工 CLI 冒烟:干净对退出 0、三类漂移对分别退出 1(逐条贴退出码)。
4. 回归:`.venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py`。
5. `git add scripts/check_material_mapping_sync.py
   scripts/tests/test_check_material_mapping_sync.py
   scripts/tests/fixtures/material_sync_*.json`(只 add 不 commit)。
6. 写 `.s4/final.md`:改动清单、测试清单、验收命令逐条退出码/结论、未尽事项。
