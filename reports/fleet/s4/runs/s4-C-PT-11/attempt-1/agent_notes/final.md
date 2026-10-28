# PT-11 燃油车 taxonomy 推断扩展 — 收尾报告(final)

- 日期:2026-10-27
- 任务:扩展 `infra/aliyun/cloud_parse_worker.py` 的 `_taxonomy_metadata`(燃油 taxonomy、显式 unresolved、决策记录、测试、零真实云调用),冻结规格见 .s4/plan.md
- 实现详情见 .s4/implement.md;本文件为任务规格要求的收尾产物

## 1. 改动清单(仅允许路径)

| 文件 | 动作 | git |
|------|------|-----|
| `infra/aliyun/TAXONOMY_FUEL_DECISION.md` | 新建:upload-form 优先级策略与方案取舍决策记录;含「扩展推断 vs 仅依赖 upload-form 字段」两方案优劣与**取舍结论:选扩展推断(方案 A)**,以 NEV-first gating、保守别名、缺失即显式 unresolved 三条边界控风险 | add(未 commit) |
| `config/taxonomy/fuel.cn.json` | 新建:燃油词汇(匹配 glob `config/taxonomy/fuel*.json`);fuel_types:gasoline/diesel/natural_gas/non_plugin_hev,ice_indicators 7 词 | add(未 commit) |
| `infra/aliyun/cloud_parse_worker.py` | 修改:`_load_fuel_taxonomy` + `_apply_fuel_metadata` + `_taxonomy_metadata` 燃油分支(仅 `classification_status=="out_of_scope"` 时运行,NEV 输出逐字节不变);`_backfill_taxonomy_from_raw_path` 升级 NEV classified 时剥离全部 fuel 键(互斥契约) | 已跟踪 |
| `infra/aliyun/tests/test_cloud_parse_worker.py` | 修改:新增 `FuelTaxonomyMetadataTest` 9 用例,既有 11 用例零改动 | 已跟踪 |

产出元数据键(additive,全字符串值):`fuel_type`(code 或 `"unresolved"`)、
`fuel_type_name_cn`、`fuel_classification_status`(`classified`/`unresolved`)、
`is_ice`(`"true"`/`"unresolved"`,永不写 `"false"`)、`fuel_type_note`(仅 unresolved)。
`config/taxonomy/nev.cn.json` 零字节变化。

## 2. 新增/修改的测试

新增 9 个(先红:实现前 `FAILED (errors=6)`;后绿):

- 燃油映射:汽油(文本)×1、柴油(路径通道)×1、全链路上传(mock 云)×1
- unresolved:ICE 证据类型不可定 ×1、多燃料类型命中不猜测 ×1、无信号 ×1
- NEV 行为零变化:秦 PHEV / Model Y BEV 全部 fuel 键 absent ×1;路径回填升级 NEV 剥离 fuel 键 ×1
- 守卫:词汇文件结构 + 与 nev.cn.json 别名零交集 ×1

既有 11 用例零改动、零新增失败。

## 3. 验收命令及结果(逐条)

| # | 命令 | 结果 |
|---|------|------|
| 1 | `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py -v` | **EXIT=0**,Ran 20 tests,OK(11 既有 + 9 新增,0 失败) |
| 2 | `.venv/bin/python -m unittest scripts/tests/test_local_pipeline.py -v`(唯一隐藏消费者) | **EXIT=0**,Ran 1 test,OK |
| 3 | `.venv/bin/python -m json.tool config/taxonomy/fuel.cn.json > /dev/null` | **OK**(有效 JSON) |
| 4 | `git status --short` + `git diff --stat -- config/taxonomy/nev.cn.json` | 仅 4 个允许路径(2 新增已 add、2 修改);nev.cn.json 工作区+暂存 diff 均为空;`docs/design/**`、`packages/fleet_control/**`、`reports/**` 零改动 |

## 4. 未尽事项

- upload-form/任务报告 schema 未来增加 `fuel_type` 显式字段后,需在合并层落实「显式字段 > 推断」优先级(决策记录 §5 已约定;当前上传通道无 fuel 字段,故现值全部来自推断)。
- 词汇加宽(甲醇/乙醇等)须待实证语料并同步 T7 守卫(决策记录 §7)。
- 燃油侧未新增 scope 键(`taxonomy_scope` 仍指 NEV 词汇),语义由决策记录 §6 说明,属后续增量、不在本冻结规格内。
