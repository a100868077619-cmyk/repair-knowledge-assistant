# PT-11 燃油 taxonomy 推断扩展 — 实现报告(implement 阶段)

- 日期:2026-10-27
- 依据:.s4/plan.md(冻结规格),按计划 §6 实施顺序 ①→⑥ 完成

## 1. 改动清单(仅允许路径,已核对 git status)

| 文件 | 动作 | git |
|------|------|-----|
| `infra/aliyun/TAXONOMY_FUEL_DECISION.md` | 新建:决策记录(方案 A「扩展推断」vs 方案 B「仅依赖 upload-form 字段」取舍结论、upload-form 优先级策略、命名空间与不猜测语义、词汇保守原则) | 已 add(未 commit) |
| `config/taxonomy/fuel.cn.json` | 新建:燃油词汇文件,匹配 glob `config/taxonomy/fuel*.json`;4 个燃料类型(gasoline/diesel/natural_gas/non_plugin_hev)+ 7 个 ICE 指示词 | 已 add(未 commit) |
| `infra/aliyun/cloud_parse_worker.py` | 修改(3 处):① `FUEL_TAXONOMY_PATH`/`FUEL_METADATA_KEYS` 常量 + `_load_fuel_taxonomy()`(文件缺失返回空结构,仿 NEV 模式);② `_apply_fuel_metadata()` + `_taxonomy_metadata` 末段燃油分支,仅 `classification_status == "out_of_scope"` 时运行(NEV-first gating);③ `_backfill_taxonomy_from_raw_path` 升级 NEV classified 时剥离全部 5 个 fuel 键(互斥契约) | 已跟踪 |
| `infra/aliyun/tests/test_cloud_parse_worker.py` | 修改:新增 `FuelTaxonomyMetadataTest` 类 + `_single_page_document` 辅助函数 + `FUEL_METADATA_KEYS` 常量;既有 11 用例零改动 | 已跟踪 |

NEV 文件 `config/taxonomy/nev.cn.json` 零字节变化(`git diff` 为空,见 §3 验收 4)。

## 2. 新增测试(9 个,先红后绿)

红确认(实现前):`FAILED (errors=6)`——T1/T2/T3/T3b/T4/T8 因 `fuel_type` 缺失 KeyError;T5/T6/T7 为守卫型用例,实现前即为绿,实现后保持绿。

| 用例 | 覆盖 |
|------|------|
| `test_gasoline_manual_maps_to_fuel_type` | 燃油映射(汽油,文本+路径双通道),`classification_status` 仍 `out_of_scope`、无 `energy_type` |
| `test_diesel_filename_path_channel_maps_fuel_type` | 柴油经文件名路径通道命中 |
| `test_ice_evidence_without_fuel_type_is_explicit_unresolved` | ICE 证据但类型不可定 → 显式 unresolved + note |
| `test_multiple_fuel_type_hits_do_not_guess` | 汽油+柴油同时命中 → unresolved,不取首个 |
| `test_no_fuel_signal_is_unresolved_not_false` | 无信号 → `fuel_type`/`is_ice` 均 unresolved(永不写 "false") |
| `test_nev_documents_have_zero_fuel_keys` | NEV 行为零变化(秦 PHEV、Model Y BEV:5 个 fuel 键全 absent) |
| `test_raw_path_backfill_to_nev_strips_fuel_keys` | 互斥契约:结构化路径回填升级 NEV 后 fuel 键全剥离 |
| `test_fuel_vocabulary_file_is_wellformed_and_disjoint_from_nev` | 词汇文件结构守卫 + 与 nev.cn.json 别名零交集 |
| `test_parse_report_uploads_diesel_fuel_metadata` | 全链路(mock `oss_cp`,零真实云调用):上传 OSS 的 normalized JSON 含 `metadata.fuel_type=="diesel"` |

## 3. 验收命令及结果

1. `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py -v`
   → **EXIT=0**,`Ran 20 tests ... OK`(11 既有 + 9 新增,零失败)
2. `.venv/bin/python -m unittest scripts/tests/test_local_pipeline.py -v`(唯一隐藏消费者)
   → **EXIT=0**,`Ran 1 test ... OK`
3. `.venv/bin/python -m json.tool config/taxonomy/fuel.cn.json > /dev/null`
   → **OK**(有效 JSON)
4. 边界自查 `git status --short`:
   ```
   A  config/taxonomy/fuel.cn.json
   A  infra/aliyun/TAXONOMY_FUEL_DECISION.md
    M infra/aliyun/cloud_parse_worker.py
    M infra/aliyun/tests/test_cloud_parse_worker.py
   ```
   仅 4 个允许路径;`git diff --stat -- config/taxonomy/nev.cn.json`(工作区+暂存)为空;
   `docs/design/**`、`packages/fleet_control/**`、`reports/**` 无任何改动。
   `.s4/`、`.venv`、`apps/client-web/node_modules` 为任务开始前既有未跟踪项,非本次产物。

## 4. 约束遵守情况

- 未 git commit / git push(两个新文件仅 `git add` 暂存)。
- 未联网下载、未安装依赖、未触发真实云服务(唯一涉 OSS 的用例全 mock `oss_cp`)。
- 未改动 `config/taxonomy/nev.cn.json` 及任何禁改路径;无删码、无无关重构、无兜底逻辑。

## 5. 未尽事项

- 未来 upload-form/任务报告 schema 增加 `fuel_type` 显式字段后,需在合并层落实
  「显式字段 > 推断」的 setdefault 优先级(决策记录 §5 已约定,当前无表单通道,无实现面)。
- 词汇加宽(如甲醇/乙醇燃料)须待实证语料,并同步更新 T7 交集守卫(决策记录 §7)。
- `taxonomy_scope` 仍指向 NEV 词汇 scope(new_energy_only);燃油侧无对应 scope 键,
  语义由决策记录 §6 说明,如需独立 scope 键属后续增量(additive),不在本冻结规格内。
