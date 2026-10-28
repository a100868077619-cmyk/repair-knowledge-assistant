# PT-15 计划:材料映射与搜索数据集同步一致性检查(规划阶段产出)

规划依据(只读分析,均已于本阶段核实):

- 冻结任务规格 + `docs/design/fleet-pilot-tasklist-draft-v0.1.md:195-215`(PT-15 登记,与规格逐字一致,无额外 CLI 契约)
- `config/catalog/material_mapping.schema.json`(mapping 记录结构)
- `packages/catalog/catalog/material_mapping.py`(必填字段:`material_unit_id`、`repair_refs[].material_unit_type`)
- `packages/catalog/catalog/material_mapping_builder.py`(builder 输出形态;`material_unit_type` 取值族)
- `services/api-query/src/api_query/app.py:1140-1160`(生产侧映射按 JSONL 逐行加载)、`:2173-2182`(`_material_unit_summary` 以 **`section_title`** 作为摘要出口)
- `scripts/tests/test_contract_draft_validation.py`(scripts 测试的导入范式:`sys.path.insert(ROOT/"scripts")`)
- `.venv/bin/python` = Python 3.14.4,stdlib-only 无兼容问题

## 1. 任务理解

新建一致性检查脚本:输入两个路径参数——「映射源 JSON」与「同步后数据集 JSON」,
两者均为**顶层 JSON 数组、元素为 material mapping 记录**(与 schema/`build_material_mappings`
输出同构;夹具命名 `material_sync_*.json` 决定用 .json 数组而非生产 JSONL)。

校验三类内容,任一命中即非零退出:

1. **id 集合一致**:`material_unit_id` 集合双向相等(源缺=同步丢 id;多出=同步掺入;
   同文件内重复 id 亦视为失败)。
2. **单位字段未漂移**:取 `repair_refs[*].material_unit_type`,按**多重集(sorted list)**
   比较(与 ref 顺序无关)。
3. **摘要字段未漂移**:取 `section_title` 精确字符串比较(不做任何规范化;
   两侧均缺省视为相等,一侧缺一侧有视为漂移)。

退出码:`0` 完全一致;`1` 检出漂移或记录级结构问题(findings 非空);
`2` 输入错误(文件不存在 / JSON 解析失败 / 顶层不是数组)。
报告以 JSON 打印到 stdout(findings 逐条含 `kind`、`material_unit_id`、source/synced 值)。

字段语义固化(防"重释",依据见篇首):
- 「单位」= `repair_refs[].material_unit_type`(`material_mapping.py:22` 必填)
- 「摘要」= `section_title`(api-query `_material_unit_summary` 的摘要出口)

## 2. 要新建/修改的文件(逐个,全部为新增,无修改)

### 2.1 `scripts/check_material_mapping_sync.py`(新建,~120 行)

stdlib-only(argparse/json/sys/pathlib),零第三方依赖,不 import packages/
(避免耦合;既有 builder 测试零影响)。结构:

- `load_mapping_records(path) -> list[dict]`:读文件 + `json.loads`;文件不可读、
  JSON 非法、顶层非数组 → 抛 `MaterialSyncInputError`(main 捕获后 exit 2)。
- `collect_findings(source_records, synced_records) -> list[dict]`:纯函数,产出 findings:
  - `invalid_record`:元素非对象 / `material_unit_id` 非非空字符串 / 共享 id 侧
    `repair_refs` 缺失、非列表、为空或 ref 缺 `material_unit_type`
  - `duplicate_id`:同一文件内 id 重复
  - `missing_in_synced` / `extra_in_synced`:id 集合双向差
  - `unit_type_drift`:共享 id 的单位多重集不等(附 source/synced 两侧值)
  - `summary_drift`:`section_title` 不等或一侧缺一侧有
- `main(argv=None) -> int`:argparse 两个位置参数 `source` `synced`;打印 JSON 报告;
  findings 空 → 0,非空 → 1,输入错误 → 2。`__main__` 用 `SystemExit(main())`。

### 2.2 `scripts/tests/fixtures/material_sync_source.json`(新建)

映射源:4 条 schema 同构的合成记录(自造假数据,含全部必填字段):

1. `material.doc_byd_qin.anti_theft_ecu.p11_12` — 跨页 ECU 端子图,
   单位 `ecu_terminal_reference`,标题「防盗系统ECU端子图」,单个 repair_ref
2. `material.doc_byd_qin.trunk_lid_adjust.p15` — 单页,`remove_install`,「行李箱盖调整」
3. `material.doc_byd_qin.window_fault.p7_8` — `diagnostic_procedure`,
   「窗控系统故障症状表」,**2 个 repair_ref(不同 unit_type)**——锁定多重集语义
4. `material.doc_byd_han.fuse_relay.p30` — `wiring_diagram`,「保险丝与继电器盒」

### 2.3 `scripts/tests/fixtures/material_sync_synced_clean.json`(新建)

与源**内容相同、数组顺序打乱**——同时证明干净零误报与"按 id 比较、顺序无关"。

### 2.4 `scripts/tests/fixtures/material_sync_synced_drift.json`(新建)

在源基础上注入全部三类漂移(各恰好一处):
- 删 id:整条删去记录 2(→ `missing_in_synced`)
- 改单位:记录 1 的 `material_unit_type` `ecu_terminal_reference` → `remove_install`
- 改摘要:记录 4 的 `section_title` 改为不同字符串

### 2.5 `scripts/tests/test_check_material_mapping_sync.py`(新建)

沿用 `test_contract_draft_validation.py` 导入范式(`ROOT = parents[2]`;
`sys.path.insert(0, str(ROOT/"scripts"))`;裸模块名 import),与 cwd 无关。

## 3. 测试设计(先红后绿)

**红**:先写夹具 + 测试文件并运行 → 因模块不存在而失败(记录退出码 1 作为红证据)。
**绿**:再实现脚本 → 全绿。

用例(`unittest.TestCase`,共 11 个):

| # | 用例 | 断言要点 |
|---|------|----------|
| 1 | clean 夹具零误报 | `collect_findings(source, clean)==[]` 且 `main` 返回 0 |
| 2 | drift 夹具整体非零 | `main([src, drift])==1` |
| 3 | 删 id 检出 | findings 含 `missing_in_synced` 且 id 正确 |
| 4 | 改单位检出 | `unit_type_drift` 含 source/synced 前后值 |
| 5 | 改摘要检出 | `summary_drift` 且 id 正确 |
| 6 | 多出 id 检出 | 内联记录(源 1 条/同步 2 条)→ `extra_in_synced` |
| 7 | 重复 id 拒绝 | 单侧重复 → `duplicate_id`,main 返回 1 |
| 8 | 摘要缺省不对称 = 漂移 | 一侧 None 一侧有值 → `summary_drift`;两侧 None → 无 finding |
| 9 | 单位多重集顺序无关 | 两 ref 换序无 finding;多重集不同(如 2×A vs A+B)→ finding |
| 10 | 输入错误 exit 2 | 文件不存在 / 坏 JSON(临时文件)/ 顶层对象 → main 返回 2 |
| 11 | 子进程级退出码 | `sys.executable` 跑脚本:clean rc=0、drift rc=1(证明真实进程退出语义) |

验收命令(执行阶段逐条记录结果):

```bash
.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py   # 全绿
.venv/bin/python scripts/check_material_mapping_sync.py \
  scripts/tests/fixtures/material_sync_source.json \
  scripts/tests/fixtures/material_sync_synced_clean.json        # rc=0
.venv/bin/python scripts/check_material_mapping_sync.py \
  scripts/tests/fixtures/material_sync_source.json \
  scripts/tests/fixtures/material_sync_synced_drift.json        # rc=1
.venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py  # 零新增失败
```

## 4. 风险与顺序

风险(均已定对策):

1. **字段语义歧义**(最大风险):「单位/摘要」无逐一对应字段。已按代码证据固化
   (`material_unit_type` / `section_title`),本 plan 即为裁决记录,实现不得再释。
2. **顺序敏感误报**:同步后数组顺序可能变 → 按 id 建索引比较;clean 夹具故意乱序。
3. **过度校验**:不比对 page/content_refs/provenance 等未指明字段(规格冻结三类,
   AGENTS.md 禁越范围);不对 mapping 做全 schema 校验。
4. **字符串规范化掩盖漂移**:一律精确比较,不 trim/不折叠空白。
5. **越界**:仅写 4 个允许路径 + `.s4/`;不触碰 docs/design、packages、reports;
   `git add` 仅 4 个新文件,不 commit;不联网、不装依赖、不触发云服务。
6. **导入路径**:scripts 无 `__init__.py`,沿用 sys.path.insert 范式(勿用
   `from scripts.…`——那依赖 cwd=仓库根)。

执行顺序:

1. 写 3 个夹具 + 测试文件 → 跑测试留红证据
2. 实现 `check_material_mapping_sync.py`
3. 新测试全绿;按上文 4 条验收命令逐条执行并记录退出码
4. `git add` 4 个新文件(仅 add)
5. 写 `.s4/final.md`:改动清单、测试清单、验收命令逐条结果、未尽事项
