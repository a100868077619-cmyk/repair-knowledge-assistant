# PT-15 交付报告:材料映射与搜索数据集同步一致性检查

任务规格(冻结):新建 `scripts/check_material_mapping_sync.py`,校验映射源与
同步后数据集的 material-unit id 集合一致、单位/摘要字段未漂移;三类注入漂移
(删 id、改单位、改摘要)必须检出(非零退出);新测试 + 合成夹具;干净夹具
零误报;既有 builder 测试零新增失败。**全部达成。**

## 1. 改动清单(7 个新文件,均属允许 glob,已 git add,未 commit)

- `scripts/check_material_mapping_sync.py` — 检查器。两个位置参数
  `mapping_source` / `synced_dataset`;加载 JSON 数组 / 对象包装
  (`material_units|units|records|mappings|items`,歧义或缺失=exit 2)/
  JSONL;比较 id 集合(双向)+ 白名单字段(单位 `source_document_id/
  source_file/page_start/page_end`,摘要 `section_title`);数据集额外字段
  (document/score 等)不误报。退出码 0=一致,1=漂移,2=输入/用法错误。
- `scripts/tests/test_check_material_mapping_sync.py` — 新测试,14 例。
- `scripts/tests/fixtures/material_sync_source_clean.json` — 干净映射源(3 条
  schema 合法记录:跨页 ECU 端子图 / 单页行李箱盖 / 页范围症状表)。
- `scripts/tests/fixtures/material_sync_dataset_clean.json` — 干净数据集
  (`material_units` 包装,条目附加 `document`/`score` 额外字段)。
- `scripts/tests/fixtures/material_sync_dataset_missing_id.json` — 删 id 注入。
- `scripts/tests/fixtures/material_sync_dataset_unit_drift.json` — 改单位注入
  (`page_end` 12→15)。
- `scripts/tests/fixtures/material_sync_dataset_summary_drift.json` — 改摘要注入
  (`section_title` 改旧标题)。

未修改任何既有文件;未触 `docs/design/**`、`packages/fleet_control/**`、
`reports/**`、登记表;未 commit/push、未联网、未装依赖、未触云。

## 2. 新增测试(14 例,全绿)

零误报 ×2(进程内 + subprocess CLI)、额外字段容忍、删 id 检出、改单位检出、
改摘要检出、多出 id 检出、输入错误 ×5(缺文件/语法错/结构不可识别/记录缺
id/同文件 id 重复 → 均 exit 2)、JSONL 加载双向(干净 0/漂移 1)、无参数
SystemExit(2)。

## 3. 验收命令及结果(仓库根,`.venv/bin/python`)

| # | 命令(可执行文件为 scripts/check_material_mapping_sync.py) | 结果 |
|---|---|---|
| 1 | `.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py -v` | `Ran 14 tests ... OK`,exit=0 |
| 2 | CLI:source_clean × dataset_clean | exit=0,`material mapping sync check passed: 3 material unit(s) consistent`(零误报) |
| 3 | CLI:source_clean × dataset_missing_id | exit=1,`[missing-id] material-doc_byd_qin_body-15-procedure-unit: ...`(删 id 检出) |
| 4 | CLI:source_clean × dataset_unit_drift | exit=1,`[field-drift] ... unit field 'page_end' drifted: source=12 dataset=15`(改单位检出) |
| 5 | CLI:source_clean × dataset_summary_drift | exit=1,`[field-drift] ... summary field 'section_title' drifted: source='窗控系统故障症状表' dataset='窗控系统症状表'`(改摘要检出) |
| 6 | CLI:缺文件 / 无参数 | 均 exit=2(输入/用法错误) |
| 7 | `.venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py` | `Ran 4 tests ... OK`,exit=0(零新增失败) |

先红后绿流程:检查器实现前同套件 `ModuleNotFoundError`(FAILED, exit=1);
实现后全绿。详见 `.s4/implement.md`。

## 4. 未尽事项

- 源缺 `section_title` 而数据集有值,按计划决策视为漂移(同步不得发明/丢失
  标题);如需放宽仅改 `collect_drift` 一行。
- 复杂投影字段(vehicle/repair/content_refs、completeness、provenance)不做
  深比——同步链路会富化,深比必然误报;更强门禁不在本任务范围。
