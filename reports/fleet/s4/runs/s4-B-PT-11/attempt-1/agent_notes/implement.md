# PT-11 实现阶段记录(实现智能体产出)

基线:HEAD `3682f2c`,既有 11 tests OK(2026-10-27 实测复核)。
计划:`.s4/plan.md`,全部设计决策照计划落地,无偏移。

## 实施过程(红→绿)

1. **写测试(只增不改)**:`infra/aliyun/tests/test_cloud_parse_worker.py` 新增
   `FuelTaxonomyMetadataTest`,8 个用例,全部走 `_infer_metadata(object_key, document)`
   端到端断言,零云调用。Model Y 快照期望 dict 取自基线代码实跑输出(非手推)。
2. **跑红**:`Ran 19 tests, FAILED (errors=5)` —— 红点恰为计划 §3 预期的 5 个:
   gasoline / diesel / HEV / unresolved / missing-file(KeyError fuel_type 等);
   防漂移钉(泛词反例、NEV 优先、NEV 快照)与既有 11 条起点全绿,基线未破坏。
3. **建词表**:`config/taxonomy/fuel.cn.json`(计划 §2 草稿原样),`git add` 暂存。
4. **改 worker**(`+47/-1` 最小 diff):
   - `FUEL_TAXONOMY_PATH` 模块常量(供测试 patch);
   - `_load_fuel_taxonomy()`:镜像 NEV 加载器容错(缺失 → 空表 + 默认 scope/version);
   - `_fuel_taxonomy_metadata(metadata, lowered, text_body) -> bool`:NEV 优先守卫
     (energy_type 已置位即返回)→ 类型词命中(fuel_type/fuel_type_name_cn/
     engine_category + 镜像 energy_type/energy_type_name_cn)→ ICE 指示词命中但
     无类型词 → 显式 unresolved(fuel_type="unresolved"、engine_category="ICE",
     不猜 energy_type);产生信号时置 taxonomy_scope/version 为燃油词表值;
   - `_taxonomy_metadata`:powertrain 环路后插入燃油 pass;状态链在 classified
     之后、else 之前插入 `unresolved` 分支(含英文 note);out_of_scope note 文案
     更新为双词表口径(grep 核实无任何测试断言旧文案);
   - 未动:`_load_vehicle_taxonomy`、NEV 匹配环路、`_backfill_taxonomy_from_raw_path`、
     `_metadata_from_raw_path`、`_infer_metadata` 其余部分。
5. **写决策记录**:`infra/aliyun/TAXONOMY_FUEL_DECISION.md`(背景/方案 A/方案 B/
   取舍结论选 A/P1-P3+Future 优先级/词表对齐与刻意分歧/契约表/known quirks),
   `git add` 暂存。

## 验收结果(命令 + 退出码/结论)

| # | 命令 | 结果 |
|---|---|---|
| 1 | 红阶段 `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py` | Ran 19, errors=5(退出码 1);红点集合与计划 §3 完全一致 ✅ |
| 2 | 绿阶段同命令(改 worker 后) | `Ran 19 tests ... OK`,退出码 **0** ✅(复跑 ≥3 次稳定) |
| 3 | `-m unittest infra.aliyun.tests.test_cloud_parse_worker.FuelTaxonomyMetadataTest` | `Ran 8 tests ... OK` ×3 ✅(注:文件编辑后同一复合命令内首次单类调用出现过 1 次瞬态 error,独立重跑 3 次全绿,判定为 pycache 瞬态) |
| 4 | 更广回归 8 文件(catalog×3/chunker/retriever/verification/worker/fc-oss-ingest) | `Ran 87 tests, errors=5`(退出码 1);5 个 error 全部为 `test_local_retriever` 读取 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 缺失——该目录整体不存在且未被 git 跟踪,回溯链仅涉 packages/retriever,与本改动无 import 关联,**既有环境问题** ⚠️ |
| 5 | AGENTS.md 9 文件全集(加 test_api_query) | test_api_query 在**模块导入期**读取同一缺失演示数据即崩溃(收集失败);grep 核实该文件不引用 cloud_parse_worker/taxonomy,**既有环境问题** ⚠️ |
| 6 | 边界:`git status --short` | 仅 4 个允许路径:fuel.cn.json(A 暂存)、TAXONOMY_FUEL_DECISION.md(A 暂存)、cloud_parse_worker.py(M)、test_cloud_parse_worker.py(M);`.s4/`、`.venv`、node_modules 为任务前既有未跟踪项 ✅ |
| 7 | 边界:`git diff HEAD -- config/taxonomy/nev.cn.json` | 0 行(禁改文件零改动) ✅ |
| 8 | 过程红线 | 零 git commit/push、零联网、零依赖安装、零真实云调用(测试全部纯函数或既有 oss_cp mock) ✅ |

## 结论

任务规格全部达成:燃油类型/ICE 字段 → taxonomy 元数据(码对齐
VALID_ENERGY_TYPES);字段缺失 → 显式 unresolved 不猜;泛词反例钉死;NEV
行为零变化(优先级测试 + 全字典快照 + 既有 11 条零失败);决策记录含两方案
取舍结论与 upload-form 优先级策略;既有用例零新增失败(仅 5+收集期失败为
本工作树预置演示数据缺失的既有问题,与本改动无关)。
