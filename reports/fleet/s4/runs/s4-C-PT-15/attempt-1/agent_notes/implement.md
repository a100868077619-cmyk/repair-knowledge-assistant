# PT-15 实现阶段记录:check_material_mapping_sync

依据 `.s4/plan.md` 执行,实现阶段无偏离。

## 实现内容(全部为新增,无修改既有文件)

1. `scripts/check_material_mapping_sync.py`(~215 行,stdlib-only)
   - `MaterialSyncInputError` + `load_mapping_records(path)`:文件不可读/非 UTF-8/
     JSON 非法/顶层非数组 → 输入错误(exit 2)
   - `collect_findings(source_records, synced_records)` 纯函数,findings 语义:
     - `invalid_record`:元素非对象 / `material_unit_id` 非非空字符串 /
       共享 id 侧 `repair_refs` 缺失、非列表、为空、ref 非对象或缺
       `material_unit_type`
     - `duplicate_id`:同文件内 id 重复
     - `missing_in_synced` / `extra_in_synced`:id 集合双向差
     - `unit_type_drift`:共享 id 的 `repair_refs[*].material_unit_type`
       多重集(sorted list)不等,附 source/synced 两侧值
     - `summary_drift`:`section_title` 精确比较,一侧缺一侧有为漂移,两侧均缺为相等
   - `main(argv=None) -> int`:两个位置参数 `source` `synced`;JSON 报告打印到
     stdout;0=一致、1=findings 非空、2=输入错误
2. `scripts/tests/fixtures/material_sync_source.json`:4 条 schema 同构合成记录
   (含跨页 ECU 端子图、双 repair_ref 多重集用例)
3. `scripts/tests/fixtures/material_sync_synced_clean.json`:内容相同、数组顺序打乱
4. `scripts/tests/fixtures/material_sync_synced_drift.json`:三类漂移各注入一处
   (删记录 2、记录 1 改单位、记录 4 改摘要)
5. `scripts/tests/test_check_material_mapping_sync.py`:11 个用例,沿用
   `sys.path.insert(ROOT/"scripts")` 导入范式,与 cwd 无关

## 先红后绿证据

- 红:实现脚本前运行 `.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py`
  → 退出码 1,`ModuleNotFoundError: No module named 'check_material_mapping_sync'`
- 绿:实现后同一命令 → 退出码 0,Ran 11 tests, OK

## 验收结果(逐条)

| # | 命令 | 退出码 | 结论 |
|---|------|--------|------|
| 1 | `.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py` | 0 | Ran 11 tests, OK |
| 2 | `.venv/bin/python scripts/check_material_mapping_sync.py .../material_sync_source.json .../material_sync_synced_clean.json` | 0 | `status: ok`,findings_count 0(干净夹具零误报) |
| 3 | 同上,`material_sync_synced_drift.json` | 1 | `status: drift`,findings_count 3:missing_in_synced + summary_drift + unit_type_drift,三类漂移全部检出 |
| 4 | `.venv/bin/python -m unittest packages/catalog/tests/test_material_mapping_builder.py` | 0 | Ran 4 tests, OK(零新增失败) |

## git 状态

- 5 个新文件已 `git add`(仅 add,未 commit);`git status` 无任何已跟踪文件改动。
