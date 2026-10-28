# PT-15 收链:材料映射与搜索数据集同步一致性检查

任务规格(冻结)全部满足:新建 `scripts/check_material_mapping_sync.py`,
给定映射源 JSON 与同步后数据集 JSON 两个路径参数,校验 material-unit id
集合一致、单位字段(`repair_refs[*].material_unit_type` 多重集)未漂移、
摘要字段(`section_title`)未漂移;注入漂移(删 id、改单位、改摘要)均被检出
(非零退出);干净夹具零误报;既有 builder 测试零新增失败。

## 改动清单(全部新增,均已 git add,未 commit)

| 文件 | 内容 |
|------|------|
| `scripts/check_material_mapping_sync.py` | 一致性检查脚本,stdlib-only;`load_mapping_records` / `collect_findings` / `main`;退出码 0=一致、1=检出漂移或记录级结构问题、2=输入错误;JSON 报告打 stdout |
| `scripts/tests/test_check_material_mapping_sync.py` | 11 个 unittest 用例(见下) |
| `scripts/tests/fixtures/material_sync_source.json` | 映射源:4 条 schema 同构合成记录(比亚迪秦×3 + 汉×1),含跨页 ECU 端子图与双 repair_ref 记录 |
| `scripts/tests/fixtures/material_sync_synced_clean.json` | 干净同步:与源内容相同、数组顺序打乱(证明按 id 比较、顺序无关,且零误报) |
| `scripts/tests/fixtures/material_sync_synced_drift.json` | 漂移注入:删 `...trunk_lid_adjust.p15`(删 id)、`...anti_theft_ecu.p11_12` 单位 `ecu_terminal_reference`→`remove_install`(改单位)、`...fuse_relay.p30` 摘要改串(改摘要) |

无任何既有文件被修改(除 `.s4/`,不计改动产物)。

## 新增/修改的测试

新增 `scripts/tests/test_check_material_mapping_sync.py`,11 个用例,零修改:

1. clean 夹具零误报(collect_findings==[] 且 main 返回 0)
2. drift 夹具 main 返回 1
3. 删 id → `missing_in_synced` 且 id 正确
4. 改单位 → `unit_type_drift` 含 source/synced 前后值
5. 改摘要 → `summary_drift` 且 id 正确
6. 多出 id → `extra_in_synced`(内联:源 1 条/同步 2 条)
7. 重复 id → `duplicate_id`,main 返回 1
8. 摘要一侧缺一侧有 → `summary_drift`;两侧均缺 → 无 finding
9. 单位多重集顺序无关(换序无 finding;2×A vs A+B → finding)
10. 输入错误 exit 2(文件不存在/坏 JSON/顶层非数组;`load_mapping_records` 抛
    `MaterialSyncInputError`)
11. 子进程级退出码(clean rc=0 / drift rc=1,stdout 为合法 JSON 报告)

既有 `packages/catalog/tests/test_material_mapping_builder.py`:未改动,零新增失败。

## 验收命令及结果(逐条)

```text
[1] .venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py
    退出码 0 —— Ran 11 tests in 0.095s, OK(全绿)
    (实现前同命令:退出码 1,ModuleNotFoundError,先红后绿)

[2] .venv/bin/python scripts/check_material_mapping_sync.py \
      scripts/tests/fixtures/material_sync_source.json \
      scripts/tests/fixtures/material_sync_synced_clean.json
    退出码 0 —— stdout JSON:status "ok",source/synced_record_count 均 4,
    findings_count 0(干净夹具零误报)

[3] .venv/bin/python scripts/check_material_mapping_sync.py \
      scripts/tests/fixtures/material_sync_source.json \
      scripts/tests/fixtures/material_sync_synced_drift.json
    退出码 1 —— stdout JSON:status "drift",findings_count 3:
      - missing_in_synced: material.doc_byd_qin.trunk_lid_adjust.p15
      - summary_drift:    material.doc_byd_han.fuse_relay.p30
        ("保险丝与继电器盒" → "保险丝与继电器盒(前舱)")
      - unit_type_drift:  material.doc_byd_qin.anti_theft_ecu.p11_12
        (["ecu_terminal_reference"] → ["remove_install"])
    三类注入漂移全部检出

[4] .venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py
    退出码 0 —— Ran 4 tests in 0.042s, OK(零新增失败)
```

## 边界核验

- 仅写 5 个允许路径文件 + `.s4/`;`git status --porcelain` 显示无任何已跟踪
  文件被修改,5 个新文件全部 staged(仅 add,未 commit)。
- 未 commit/push、未联网、未装依赖、未触发云服务;未触碰
  docs/design/**、packages/fleet_control/**、reports/**、登记表。

## 未尽事项

- 无阻塞未尽事项。规格冻结为三类校验;page/content_refs/provenance 等字段
  的同步校验与生产侧 JSONL 输入形态不在本任务范围(plan §3 已裁定不扩展)。
