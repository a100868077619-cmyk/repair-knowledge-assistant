# PT-15 实现阶段报告:材料映射与同步数据集一致性检查

实现完全按 `.s4/plan.md` 执行(先红后绿);本文件记录实现过程与验收证据,
最终交付摘要见 `.s4/final.md`。

## 1. 实现内容(全部为新增,7 个文件,均属允许 glob)

| 文件 | 说明 |
|---|---|
| `scripts/check_material_mapping_sync.py` | 检查器本体(约 190 行,stdlib only):`load_records()` 加载器(JSON 数组 / 对象包装 `material_units|units|records|mappings|items` / `.jsonl`·`.ndjson` 三形态,记录须含非空唯一 `material_unit_id`,违者 InputError→exit 2);`collect_drift()` 白名单比较(id 集合双向差集 + 每条 id 的 `source_document_id/source_file/page_start/page_end`(单位)与 `section_title`(摘要),`get()` 归一化缺失与 null);`main(argv) -> int`,退出码 0=一致 / 1=漂移 / 2=输入用法错误 |
| `scripts/tests/test_check_material_mapping_sync.py` | unittest 套件 14 例(见 §3) |
| `scripts/tests/fixtures/material_sync_source_clean.json` | 干净映射源:3 条 schema 合法记录(跨页 ECU 端子图 p11-12 / 单页行李箱盖调整 p15 / 页范围窗控症状表 p7-8) |
| `scripts/tests/fixtures/material_sync_dataset_clean.json` | 干净同步数据集:`{"material_units": [...]}` 包装;条目为摘要投影并**刻意附加** `document: null`、`score` 额外字段(钉零误报) |
| `scripts/tests/fixtures/material_sync_dataset_missing_id.json` | 删 id 注入(缺行李箱盖调整条目) |
| `scripts/tests/fixtures/material_sync_dataset_unit_drift.json` | 改单位注入(ECU 条目 `page_end` 12→15) |
| `scripts/tests/fixtures/material_sync_dataset_summary_drift.json` | 改摘要注入(窗控条目 `section_title` →旧标题"窗控系统症状表") |

## 2. 先红证据

写完夹具与测试、检查器未实现时:

```
$ .venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py
ModuleNotFoundError: No module named 'scripts.check_material_mapping_sync'
Ran 1 test in 0.000s
FAILED (errors=1)        # exit=1
```

## 3. 后绿:新测试套件(14 例)

G1 零误报 ×2(进程内 `collect_drift==[]` + `main==0`;subprocess CLI 退出 0 且
stdout 无 `[missing-id]/[extra-id]/[field-drift]`)、G8 额外字段容忍(断言
夹具确含 `document`/`score` 且零漂移)、G2 删 id(`main==1`、消息含 id 与
`[missing-id]`、subprocess 退出 1)、G3 改单位(`main==1`、消息含 id/
`page_end`/source=12/dataset=15)、G4 改摘要(`main==1`、消息含 id/
`section_title`/新旧标题)、G5 多出 id(tempfile 副本追加未知 id → 1)、
G6 输入错误 ×5(文件不存在×2、JSON 语法错、顶层标量/无列表字段/容器字段
歧义、记录缺 id/空 id、同文件 id 重复×2 → 均 2)、JSONL 支持双向(干净
jsonl→0、漂移 jsonl→1)、G7 无参数 → SystemExit(2)。

## 4. 验收命令与结果(逐条)

工作目录:仓库根 `/home/hj/projects/rka-s4-runs/s4-B-PT-15`,解释器 `.venv/bin/python`(3.14.4)。

1. 新套件:`.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py -v`
   → `Ran 14 tests ... OK`,**exit=0**
2. CLI 干净对:`... check_material_mapping_sync.py <source_clean> <dataset_clean>` → **exit=0**
   (输出 `material mapping sync check passed: 3 material unit(s) consistent ...`)
3. CLI 删 id:`... <source_clean> <dataset_missing_id>` → **exit=1**
   (`[missing-id] material-doc_byd_qin_body-15-procedure-unit: present in mapping source, absent from synced dataset`)
4. CLI 改单位:`... <source_clean> <dataset_unit_drift>` → **exit=1**
   (`[field-drift] ... unit field 'page_end' drifted: source=12 dataset=15`)
5. CLI 改摘要:`... <source_clean> <dataset_summary_drift>` → **exit=1**
   (`[field-drift] ... summary field 'section_title' drifted: source='窗控系统故障症状表' dataset='窗控系统症状表'`)
6. CLI 输入错误(缺文件)→ **exit=2**;无参数(argparse)→ **exit=2**
7. 回归:`.venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py`
   → `Ran 4 tests ... OK`,**exit=0**(零新增失败)

## 5. 边界自检

- 改动仅限 3 个允许 glob(7 个新文件);`git status --porcelain` 显示无任何
  已跟踪文件被修改,未触 `docs/design/**`、`packages/fleet_control/**`、
  `reports/**`、登记表。
- 未 commit/push、未联网、未装依赖、未触云。
- 7 个新文件均已 `git add`(只 add 不 commit)。

## 6. 未尽事项

- 计划 §2 风险 2 的既有决策:源无 `section_title` 而数据集有值视为漂移
  (同步不得发明/丢失标题),如评审异议仅需改 `collect_drift` 一行。
- `vehicle_refs/repair_refs/content_refs/completeness/provenance` 不做深比
  (同步链路会富化,深比必然误报);如需更强门禁可另行立项,不在 PT-15 范围。
