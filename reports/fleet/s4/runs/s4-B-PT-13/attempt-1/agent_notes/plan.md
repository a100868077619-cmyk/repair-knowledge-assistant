# PT-13 实施计划:全市场目录种子一致性校验器(规划阶段产出)

规划阶段只做了只读分析;本文件是唯一产出。以下所有"已验证"结论均在
工作树 `/home/hj/projects/rka-s4-runs/s4-B-PT-13` 用 `.venv/bin/python`(3.14.4)实测。

## 1. 任务理解(冻结规格 → 具体检查项)

新建 `scripts/validate_vehicle_catalog_seed.py`:校验
`config/catalog/vehicle_catalog.cn.full.seed.json` 的结构合法性。规格点逐条落位:

| 冻结规格点 | 落位为具体检查 |
|---|---|
| brand.initial 约定 | 若 brand 带 `initial`,必须为单个大写字母 A–Z(可缺省/为 null——实测干净种子 142 个品牌中 18 个商用品牌无 initial,**不得强制必填**,否则干净种子非零退出) |
| drill_config 约定 | 若 brand 带 `drill_config`,必须为非空列表且每个维度 ∈ `VALID_DRILL_DIMENSIONS`(11 个,含拼写特殊的 `Chassis_code`,实测种子用到其中 10 个;**必须 import 复用常量,禁止重新硬编码**) |
| doc_types.cn.json 词汇引用闭合 | 加载并校验 `config/catalog/doc_types.cn.json`(29 个 code);递归扫描种子中任意层级的 `doc_type`(字符串)/`doc_types`(字符串列表)字段,引用的 code 必须存在于词汇表。实测干净种子目前不含任何 doc_type 引用 → 空过(退出码 0 成立) |
| 坏枚举 | `model.energy_type` ∈ `VALID_ENERGY_TYPES` ∪ 种子顶层 `energy_types` 声明的 codes;initial 非 A–Z;drill 维度非法 |
| 断链引用 | `model.vehicle_class`、`series.vehicle_class`(存在且非 null 时)必须 ∈ 种子顶层 `vehicle_classes` 声明的 codes;doc_type 引用不在词汇表 |
| 重复 id | group/brand/series/model 四级 id 全局唯一 + id 稳定小写格式 |
| 可读原因 | 违规逐条带定位(id/路径)输出到 stderr,退出码非零 |

复用而非重写:上述 initial/drill_config/重复 id/energy 枚举/variants 形状/别名冲突,
`packages/catalog/catalog/vehicle_catalog.py` 的 `validate_catalog()`
(61–136 行)已实现并抛 `CatalogValidationError`。实测**干净种子通过
`validate_catalog`**。校验器脚本 `sys.path.insert(0, ROOT/'packages'/'catalog')`
后 import 复用(符合 AGENTS.md "先查仓库既有 helper" 规则);
脚本自身新增的是:声明词汇闭合(D)、doc_types 词汇闭合(E)、错误聚合与 CLI 出口。

### 明确不做(防执行期走偏)

- **不做** `vehicle_catalog.schema.json` 合法性校验:该 schema 面向 NEV 种子
  (`scope` const `new_energy_only`、无 `initial`/`drill_config`/`variants` 字段、
  `additionalProperties:false`),全量种子(scope `all_fuel_types`)对其必然非法——
  加了会直接违反"干净种子退出码 0"。冻结任务文本也已将该检查从设计稿原文
  (docs/design/fleet-pilot-tasklist-draft-v0.1.md PT-13 节)中移除,以冻结文本为准。
- **不做** variants 字段与 docs/contracts 车辆适用性草案
  (`vehicle-applicability-contract-draft.md`,DRAFT、runtime_enabled=false)的
  交叉校验:冻结规格括号清单未列 variants,不扩界。
- 不改 `vehicle_catalog.cn.full.seed.json`、`doc_types.cn.json`、packages/** 任何文件。

## 2. 要新建/修改的文件(逐个,全部为新建;无既有文件修改)

### 2.1 `scripts/validate_vehicle_catalog_seed.py`(新)

- CLI:`--catalog PATH`(默认 `ROOT/config/catalog/vehicle_catalog.cn.full.seed.json`)、
  `--doc-types PATH`(默认 `ROOT/config/catalog/doc_types.cn.json`)。
  默认路径从 `ROOT = Path(__file__).resolve().parents[1]` 解析,**不依赖 cwd**。
- 核心可导入函数(供测试直接调用):
  - `validate_seed(data: dict, doc_type_codes: set[str]) -> list[str]`
    ——内部先 try/except 跑 `validate_catalog(data)`(首个异常转为一条错误串),
    再跑 D/E 两类闭合检查并收集全部错误;返回错误串列表(空 = 合法)。
  - `collect_doc_type_codes(catalog: dict) -> list[tuple[str, str]]`
    ——递归找 `(定位, code)` 引用对。
  - `main(argv: list[str] | None = None) -> int`。
- 退出码约定(写进模块 docstring 与 `--help`):`0` 合法;`1` 存在校验违规
  (stderr 逐条 `error: <原因> (<定位>)`);`2` 文件缺失/JSON 解析失败/词汇表非法
  (与 argparse 用法错误同档)。stdout 成功时打一行摘要
  (`valid: <path> (N groups, N brands, N series, N models)`)。
- 顶层结构字段计数(group/brand/series/model)顺手从遍历获得,不额外扫描。

### 2.2 `scripts/tests/fixtures/catalog_seed_clean.json`(新)

最小合成合法种子(1 group / 1 brand(initial "T"、name_en、drill_config
`["model_year","model"]`)/ 1 series(vehicle_class passenger_car、variants 齐全)/
2 models(BEV+passenger_car、PHEV+suv)),顶层声明
`energy_types`(含必填 BEV/PHEV/EREV/FCEV + UNKNOWN)与
`vehicle_classes`(passenger_car、suv)。实测约束已核对:别名/路径无冲突、id 全小写格式。
作用:单元测试基准 + 三个损坏夹具的派生基底。文件名匹配允许 glob
`scripts/tests/fixtures/catalog_seed_*.json`(规格只强制三个损坏夹具固定名,
clean 基底属同 glob 内的附加测试资产)。

### 2.3–2.5 三个损坏夹具(新,固定名,自 clean 基底各注入**单处**缺陷)

- `catalog_seed_corrupt_enum.json`:`model.test_bev.energy_type` 改为 `"PETROL"`
  (坏枚举:不在 VALID_ENERGY_TYPES 也不在声明 codes)。
- `catalog_seed_corrupt_ref.json`:brand 增加
  `"doc_types": ["repair_manual", "ghost_doc_type"]`
  (断链引用:doc_types.cn.json 词汇闭合被打破;`repair_manual` 为真 code,
  `ghost_doc_type` 不存在)。注:`validate_catalog` 不做 additionalProperties
  检查(已核实),此注入只会命中闭合检查,不产生误伤噪音。
- `catalog_seed_corrupt_dupid.json`:series.models 追加第三个 model,
  `model_id` 复用 `"model.test_bev"`(重复 id)。

夹具全部 UTF-8、带缩进、中文可读;写完后 `git add`(只 add 不 commit)。

### 2.6 `scripts/tests/test_validate_vehicle_catalog_seed.py`(新)

沿用 `scripts/tests/test_contract_draft_validation.py` 的约定:
`ROOT = Path(__file__).resolve().parents[2]`;`sys.path.insert(0, str(ROOT/"scripts"))`
后 `import validate_vehicle_catalog_seed`;unittest 风格;CLI 用例用
`subprocess.run([sys.executable, str(ROOT/"scripts/validate_vehicle_catalog_seed.py"), ...],
capture_output=True, text=True, cwd=ROOT)`。

测试类与方法(约 12 个用例):

- `CleanSeedTests`
  - `test_cli_default_path_exit_zero`:无参数(默认即全量真种子)rc == 0。
  - `test_cli_explicit_full_seed_exit_zero`:`--catalog <真种子>` rc == 0。
  - `test_validate_seed_clean_synthetic_dict`:`validate_seed(clean夹具dict, 真code集)` == []。
- `CorruptFixtureCliTests`(逐夹具:rc == 1 且 stderr 有可读定位)
  - `test_corrupt_enum_rejected`:stderr 同时含 `energy_type` 与 `PETROL`。
  - `test_corrupt_ref_rejected`:stderr 含 `ghost_doc_type` 与 `doc_type`。
  - `test_corrupt_dupid_rejected`:stderr 含 `duplicate id` 与 `model.test_bev`。
- `ValidatorUnitTests`(内存 dict 直接注入,覆盖夹具未覆盖的分支)
  - initial=`"9"` → 报 initial 原因;drill_config=`["horsepower"]` → 报维度原因;
    `vehicle_class="hovercraft"`(model 与 series 各一)→ 报声明词汇断链;
    doc_types 引用 ghost(经由 `validate_seed` 全链);重复 series_id → 报重复。
  - `test_doc_type_vocabulary_loads`:`load_doc_type_catalog(真词汇表)` 正常,29 codes。
- `CliErrorTests`
  - `--catalog` 指向不存在文件 → rc == 2;写一个坏 JSON 临时文件(tempfile)→ rc == 2。

## 3. 测试设计:先红后绿点

- **红点(先写测试与夹具,后写实现)**:按 2.2→2.6 顺序先落夹具与测试文件,执行
  `.venv/bin/python -m unittest scripts/tests/test_validate_vehicle_catalog_seed.py`
  ——此时 `import validate_vehicle_catalog_seed` ModuleNotFoundError,整个文件红
  (红点记录:报错名 + 用例数)。
- **绿点**:实现 2.1 脚本后同命令全绿(0 failures);再跑三个夹具 CLI
  逐个非零退出且 stderr 可读。
- **回归门**:改动前基线已实测 `packages/catalog/tests` 31 tests OK;
  收尾重跑 `.venv/bin/python -m unittest discover -s packages/catalog/tests`
  仍须 31 OK(零新增失败)。

## 4. 风险与顺序

风险:

1. **`Chassis_code` 大写 C 维度**是既定常量而非笔误——重硬编码维度集会误杀干净
   种子;必须 `from catalog.vehicle_catalog import VALID_DRILL_DIMENSIONS, validate_catalog`。
2. **18 个品牌 initial 为 null** 与 **78 个品牌无 drill_config** 是合法态——检查必须
   "存在才校验",禁止改成必填(同上,否则违反退出码 0 验收)。
3. sys.path 的 `catalog` 包名只在 `packages/catalog/catalog` 存在,与 `ROOT/scripts`
   无冲突(已核实现有测试同法混用);脚本内 ROOT 取 `parents[1]`,测试内取 `parents[2]`。
4. 真种子 2.9MB,子进程用例每次重新解析约 <1s,共约 6 次子进程调用,可接受。
5. 退出码 2 与 argparse 用法错误同码,docstring 写明,避免执行阶段误判。
6. 边界自查:仅 6 个新文件 + `git add`;不 commit/push;不联网;不装依赖;
   不触 docs/design/**、packages/fleet_control/**、reports/**、登记表。

实施顺序:

1. 写 4 个夹具(2.2–2.5)→ 2. 写测试文件(2.6)→ 3. 跑红点并记录 →
3. 4. 写校验器脚本(2.1)→ 5. 新测试全绿 + 三夹具 CLI 非零抽查 →
4. 6. `packages/catalog/tests` 回归 31 OK → 7. `git add` 六个新文件 →
5. 8. 写 `.s4/final.md`(改动清单/测试/验收命令逐条贴退出码/未尽事项)。

验收命令清单(final.md 须逐条贴结果):

```
.venv/bin/python -m unittest scripts/tests/test_validate_vehicle_catalog_seed.py   # 全绿
.venv/bin/python scripts/validate_vehicle_catalog_seed.py                           # rc 0
.venv/bin/python scripts/validate_vehicle_catalog_seed.py --catalog scripts/tests/fixtures/catalog_seed_corrupt_enum.json   # rc 1,可读原因
.venv/bin/python scripts/validate_vehicle_catalog_seed.py --catalog scripts/tests/fixtures/catalog_seed_corrupt_ref.json    # rc 1
.venv/bin/python scripts/validate_vehicle_catalog_seed.py --catalog scripts/tests/fixtures/catalog_seed_corrupt_dupid.json  # rc 1
.venv/bin/python -m unittest discover -s packages/catalog/tests                    # 31 OK(零新增失败)
git status --short                                                                  # 仅允许路径内新增已暂存
```
