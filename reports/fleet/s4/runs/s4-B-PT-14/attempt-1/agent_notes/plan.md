# 实施计划:scripts/validate_failure_cases.py(试点任务,规划阶段产物)

## 1. 任务理解(冻结规格,不复述边界,只写实现要点)

新建 CLI 脚本 `scripts/validate_failure_cases.py`:对给定 JSONL 文件**逐行**对照
`config/eval/benchmark_case.schema.json` 做结构合法性校验;非法条目必须**指出具体字段**(字段路径 + 原因);支持路径参数;不联网、不装依赖。配套新测试 `scripts/tests/test_validate_failure_cases.py` 与合成夹具 `scripts/tests/fixtures/failure_cases_*.jsonl`:合法夹具通过,缺字段 / 错类型 / 未知枚举夹具被拒。测试不得触碰未跟踪的真实 data 文件(即 `data/**`,该目录整段在 `.gitignore` "Large local data" 中)。

## 2. 只读分析结论(证据)

1. **schema 实际只用一个很小的 JSON Schema 关键字子集**(`config/eval/benchmark_case.schema.json`,draft 2020-12):
   - `type`(仅 string / integer / boolean / object / array)、`enum`、`pattern`(`case_id` 的 `^[a-z0-9][a-z0-9_.:-]*$`)、`required`、`properties`、`items`、`minimum`、`additionalProperties: false`(顶层及 `expected_intent.vehicle/repair`、`evidenceRequirements`、`required_page_ranges` 子对象、`knownFailure` 全部封死)、本地 `$ref: #/$defs/<name>`。
   - 顶层必填 7 项:`case_id, question, case_type, expected_behavior, risk_level, expected_intent, evidence_requirements`;`evidenceRequirements` 内必填 `min_evidence_count`(integer, ≥0)。
2. **`.venv` 无任何 JSON Schema 库**(Python 3.14.4;site-packages 仅 PIL/pdfminer/cryptography/reportlab/pypdf 等)→ 必须用 stdlib 自实现结构校验(规格明示允许)。
3. **`packages/eval/eval_case.py` 的既有校验器与 schema 已漂移,不可复用**:`VALID_CASE_TYPES` 多出 `"acceptance"`,`VALID_EXPECTED_BEHAVIORS` 多出 `"clarify_or_precise_fuzzy_match"`、`"verified_answer_or_clarification"`;且不校验 `expected_intent`/`known_failure`/`notes` 结构与 `additionalProperties`。该路径亦在禁区。真实数据 `data/benchmark/web_repair_acceptance_cases.jsonl` 正使用了这些漂移值 → **按 schema 校验真实数据会失败,这是已知边界,不修不放宽,只在文档记录**(这也是"测试不触碰真实 data 文件"的原因)。
4. **仓库约定**(取自 `contract_draft_validation.py` / `run_retrieval_benchmark.py` / `test_contract_draft_validation.py`):
   - 脚本:`from __future__ import annotations`、`ROOT = Path(__file__).resolve().parents[1]`、argparse、`main() -> int` + `raise SystemExit(main())`、逐行 `FAIL ...` / 汇总 `PASS ...` 输出。
   - 测试:unittest、`ROOT = Path(__file__).resolve().parents[2]` + `sys.path.insert(0, str(ROOT / "scripts"))` 直接 import 被测模块、tempfile 造临时输入、subTest 参数化;夹具命名带 `synthetic` 字样。
   - 验收命令形态 `.venv/bin/python -m unittest scripts/tests/test_xxx.py`(路径式)已实测可用(无 `__init__.py`,namespace import 正常,94 tests OK)。
5. `scripts/tests/fixtures/` 目录不存在,需新建(在允许 glob 内)。

## 3. 设计决策

- **自包含、schema 驱动的迷你校验器**(stdlib `json` + `re`):启动时加载 schema 文件;**预扫描关键字白名单**(支持上述子集 + 忽略元关键字 `$schema/$id/title`),遇到不支持的关键字立即显式报错退出(fail-closed,符合仓库"不得用 fallback 掩盖不确定性"规则——schema 未来演进超出子集时宁可失败,不可静默漏检)。这比硬编码字段表更贴合"对照 schema 文件校验"的规格,且天然由测试钉死(见测试设计第 7 条)。
- **可导入 API**(供测试直接调用,免 subprocess):`load_schema(path)`、`validate_case(entry, schema) -> list[str]`(返回"字段路径: 原因"错误串)、`validate_file(path, schema) -> list[CaseError]`(`CaseError` 含 `line_number/field/message`)、`main(argv: list[str] | None = None) -> int`。
- **错误指出字段**:错误串带行号与 JSON 路径,如 `line 3: evidence_requirements.required_page_ranges[0].page_start: must be an integer >= 1`、`line 4: missing required field(s): risk_level`、`line 5: case_type: 'acceptance' not in enum (positive, negative, regression, failure)`、`line 6: unexpected field: owner`。单条目**收集全部错误**而非首错即停;遍历顺序确定(schema `properties` 文档序、`required` 排序后),输出稳定可断言。
- **退出码**:0 = 全部条目合法(含空文件/全空行);1 = 存在非法条目(含 JSON 不可解析行、整行非 JSON object);2 = 输入 JSONL 或 schema 文件不可读/不存在(argparse 自身错误亦为 2)。
- **类型判断细节**:Python 中 `bool` 是 `int` 子类 → `integer` 检查必须显式排除 `bool`;错类型夹具与测试用 `min_evidence_count: true` 钉死此点。
- **JSONL 解析**:逐行 1 基编号;跳过空/纯空白行(与 `load_benchmark_cases` 行为一致);`json.JSONDecodeError` 归为该行非法条目(退出码 1),不崩溃。
- **不加 schema 之外的规则**(如 case_id 唯一性、page_end ≥ page_start 等)——冻结规格是 schema 符合性,越界即范围蔓延。

## 4. 要新建/修改的文件(逐个,全部为新增;无需改动任何既有文件)

| # | 文件 | 内容要点 |
|---|------|----------|
| 1 | `scripts/tests/fixtures/failure_cases_valid.jsonl` | 3 条全合成合法条目:①全字段(含 `known_failure`、`notes`、`required_page_ranges`、嵌套 `expected_intent`);②仅 7 项必填的最小条目;③含空可选对象的条目。`case_id` 用 `synthetic.` 前缀。 |
| 2 | `scripts/tests/fixtures/failure_cases_missing_field.jsonl` | 条目 A 缺顶层必填(删 `risk_level`);条目 B 缺嵌套必填(`evidence_requirements` 无 `min_evidence_count`)。 |
| 3 | `scripts/tests/fixtures/failure_cases_wrong_type.jsonl` | `question` 为整数;`min_evidence_count` 为 `"2"`;另一条 `min_evidence_count: true`(bool 冒充 int);`must_include_page_images: "yes"`;`expected_intent` 为数组。 |
| 4 | `scripts/tests/fixtures/failure_cases_unknown_enum.jsonl` | `case_type: "acceptance"`(恰为 packages/eval 漂移值,起回归钉作用)、`expected_behavior: "clarify_or_precise_fuzzy_match"`、`risk_level: "extreme"`、`known_failure.status: "reopened"`。 |
| 5 | `scripts/tests/fixtures/failure_cases_extra_field.jsonl` | 顶层未知字段 `owner`、嵌套未知字段(如 `expected_intent.vehicle.vin`)、`case_id` 大写违反 pattern。覆盖 `additionalProperties:false` 与 `pattern`。 |
| 6 | `scripts/tests/test_validate_failure_cases.py` | 见 §5 测试设计;含夹具设计说明注释(JSONL 无法内嵌注释)。 |
| 7 | `scripts/validate_failure_cases.py` | 见 §3 设计决策;CLI:`positional jsonl_path` + 可选 `--schema`(默认 `ROOT/config/eval/benchmark_case.schema.json`);模块 docstring 记录与 packages/eval 校验器的枚举漂移边界。 |

夹具一律合成数据(`synthetic` 命名),绝不复制 `data/**` 内容。

## 5. 测试设计(先红后绿)

**执行顺序**:先写夹具(1–5)+ 测试文件(6)→ 运行 → **红**(被测模块不存在,import 失败,记录输出)→ 实现脚本(7)→ 重跑 → **绿**(记录输出)→ 跑 `scripts/tests/` 全量回归确认无串扰。

测试类与用例(unittest,仓库风格):

- `ValidFixtureTest`
  1. `validate_file(valid_fixture)` 返回空错误列表,且 `main([valid_fixture]) == 0`。
- `MissingFieldTest`
  2. 缺字段夹具被拒:错误含行号、含字段名 `risk_level` 与 `min_evidence_count`(嵌套路径),`main` 返回 1。
- `WrongTypeTest`
  3. 错类型夹具被拒:错误路径含 `question`、`evidence_requirements.min_evidence_count` 等,消息指出期望类型;`true` 被拒(bool ≠ integer)。
- `UnknownEnumTest`
  4. 未知枚举夹具被拒:错误精确指到 `case_type` / `expected_behavior` / `risk_level` / `known_failure.status` 字段,消息含非法值本身。
- `ExtraFieldTest`
  5. 未知字段与 pattern 违例被拒:错误指到具体多余字段路径与大写 `case_id`。
- `EdgeCaseTest`(全部 tempfile,不落盘到允许路径外)
  6. 不可解析 JSON 行、整行非对象(如 `"[1,2]"`)均按"非法条目"拒绝(退出码 1);空文件 / 全空行文件合法(退出码 0);输入文件不存在 → 2。
  7. **schema 驱动而非硬编码**:tempfile 复制 schema 并向 `case_type.enum` 加入 `"acceptance"` 后,原 `case_type: "acceptance"` 条目不再产生该字段错误 → 钉死"对照 schema 文件"这一规格性质。
  8. CLI 输出断言:`contextlib.redirect_stdout` 捕获,校验输出含行号与字段路径(满足"指出字段")。

## 6. 风险与实施顺序

风险:
- **R1 真实数据按 schema 必失败**(枚举漂移,§2.3)——不修、不放宽、不触碰;在脚本 docstring 与 final.md 记录边界。
- **R2 迷你校验器子集不足**——预扫描 + 不支持关键字显式失败兜底,并由测试 7 证明 schema 驱动。
- **R3 越界风险**——所有产物严格落在 3 个允许 glob 内;`git add` 仅这 7 个新文件,不 commit;`.s4/final.md` 记录改动清单、测试、逐条验收命令与退出码、未尽事项。
- **R4 依赖/联网**——零新依赖、零联网,纯 stdlib。

顺序:夹具 → 测试(红,留存输出)→ 脚本 → 绿 → `scripts/tests` 全量回归 → `git add`(只 add)→ 写 `.s4/final.md`。

## 7. 验收命令(实现阶段逐条执行并记录退出码)

```bash
# 窄测试(先红后绿两轮都记录)
.venv/bin/python -m unittest scripts/tests/test_validate_failure_cases.py

# scripts/tests 全量回归
.venv/bin/python -m unittest scripts/tests/test_check_wechat_public_entry.py \
  scripts/tests/test_contract_draft_validation.py \
  scripts/tests/test_fleet_orchestration_docs.py \
  scripts/tests/test_inspect_real_pdfs.py \
  scripts/tests/test_local_pipeline.py \
  scripts/tests/test_retrieval_benchmark.py \
  scripts/tests/test_validate_failure_cases.py

# CLI 行为手验
.venv/bin/python scripts/validate_failure_cases.py scripts/tests/fixtures/failure_cases_valid.jsonl          # 期望 exit 0
.venv/bin/python scripts/validate_failure_cases.py scripts/tests/fixtures/failure_cases_unknown_enum.jsonl  # 期望 exit 1,输出指字段
.venv/bin/python scripts/validate_failure_cases.py scripts/tests/fixtures/failure_cases_missing_field.jsonl # 期望 exit 1
.venv/bin/python scripts/validate_failure_cases.py /nonexistent.jsonl                                       # 期望 exit 2

# 暂存(只 add,不 commit)
git add scripts/validate_failure_cases.py scripts/tests/test_validate_failure_cases.py scripts/tests/fixtures/
```
