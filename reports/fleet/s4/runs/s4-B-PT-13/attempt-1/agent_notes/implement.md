# PT-13 实现阶段记录(validate_vehicle_catalog_seed)

实现严格按 `.s4/plan.md` 执行,先红后绿。工作树:
`/home/hj/projects/rka-s4-runs/s4-B-PT-13`,解释器 `.venv/bin/python`(3.14.4)。

## 执行过程

1. **基线**:`.venv/bin/python -m unittest discover -s packages/catalog/tests`
   → Ran 31 tests, OK(与规划阶段基线一致)。
2. **夹具**(先写):`catalog_seed_clean.json`(1 group / 1 brand / 1 series / 2 models,
   顶层声明 energy_types 五码 + vehicle_classes 两码)+ 三个损坏夹具,各自注入单处缺陷:
   - enum:`model.test_bev.energy_type = "PETROL"`
   - ref:brand 增加 `"doc_types": ["repair_manual", "ghost_doc_type"]`
   - dupid:第三个 model 复用 `model_id = "model.test_bev"`(name_cn 不同,隔离单缺陷)
3. **红点**:`.venv/bin/python -m unittest scripts/tests/test_validate_vehicle_catalog_seed.py`
   → `ModuleNotFoundError: No module named 'validate_vehicle_catalog_seed'`,
   整个文件以 1 error 失败(符合预期红点)。
4. **实现**:`scripts/validate_vehicle_catalog_seed.py`——
   - `sys.path.insert(packages/catalog)` 后 `from catalog.vehicle_catalog import
     CatalogValidationError, validate_catalog` 复用既有结构校验(含 initial/drill_config/
     稳定小写 id/全局重复 id/energy 枚举),未重硬编码任何常量;
   - 新增两类闭合检查:vehicle_class 对种子顶层 `vehicle_classes` 声明码闭合
     (series 与 model,存在且非 null 才查);`doc_type`/`doc_types` 对
     `doc_types.cn.json` 词汇闭合(递归收集,路径定位 `$.groups[0]...`);
   - `validate_seed(data, doc_type_codes) -> list[str]` 聚合错误;
     `collect_doc_type_codes` / `load_doc_type_catalog` / `main(argv) -> int` 可导入。
   - 退出码:0 合法(stdout 摘要);1 违规(stderr 逐条 `error: ...` 带 id/路径);
     2 文件缺失/JSON 坏/词汇表坏(与 argparse 用法错误同码,已写入 docstring)。
5. **绿点**:16 tests OK。期间唯一修正:`test_corrupt_ref_rejected` 曾断言
   stderr 含 `brand.testev`(超出计划要求),doc_type 错误的定位符是 JSON 路径,
   改为断言 `$.groups[0].brands[0].doc_types[1]`,与计划(§2.6"含 ghost_doc_type 与
   doc_type")一致。

## 与计划的偏差

- 无实质偏差。计划 §1 表格中"import VALID_DRILL_DIMENSIONS"一行,实现上体现为
  drill 检查完全复用 `validate_catalog`(常量唯一来源在 `catalog.vehicle_catalog`
  模块内),脚本自身未引入任何硬编码维度集——这正是该行的目的(防重硬编码误杀种子)。
- `collect_doc_type_codes` 返回类型注解为 `list[tuple[str, Any]]`(计划写
  `tuple[str, str]`):非字符串条目原样透出、由闭合检查以
  "doc_type reference must be a string" 拒绝,比伪装成 str 更诚实。

## 附带观察(非本任务验收项)

`python -m unittest discover -s scripts/tests` 全量(121 tests)有 1 个预存 error:
`test_retrieval_benchmark.py::test_local_benchmark_passes` 因
`data/local-pipeline-demo/` 目录在本工作树不存在而 FileNotFoundError。
与本任务无关(改动仅为允许路径内的新增文件),未处理。
