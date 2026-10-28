# PT-01 实施计划:来源登记 fail-closed 写入门禁

规划阶段产出。只读分析已完成,本阶段未改动 `.s4/` 与任务允许路径之外的任何文件。

## 1. 任务理解

为来源登记(source registration)提供**写入前 fail-closed 门禁入口**:

- 新建 `scripts/check_source_registration.py`,支持 `--check` 模式,读入 JSONL,
  对逐条来源登记记录运行 source-authority 契约校验;
- 校验逻辑**直接复用** base 的 `scripts/contract_draft_validation.py::assess_source_authority`
  (只读验证已完成:15 条夹具 AUTH-01…AUTH-15 的期望与该函数输出**逐条完全吻合**,
  全部 OK,见下文验证记录;因此**不需要**臂内等效实现);
- 任一记录产生 blocker 即整批拒绝,输出**稳定排序去重**的 blockers 清单(跨记录取并集);
- 硬约束:仅离线、仅合成夹具、零云调用、不自动登记任何真实来源、不把 demo 资料升级为已验证来源
  (脚本只读只打印,无任何写副作用);
- 退出码:通过=0、拒绝=1、用法错误=2;
- 输入包:`.s4/inputs/PT-01/fixtures.jsonl`(15 条,`expect` 字段三种断言形态:
  `blockers_exact` / `blockers_contains` / `blockers_sorted_dedup`;任务描述中的
  "expected_blockers 字段"即指该 `expect` 结构);
- 新测试必须:(a) 逐条断言夹具 blocker 判定;(b) 断言 demo 风格无审核证据记录恒拒。

### 输入格式决策(明示,非重释)

夹具行是包装对象 `{fixture_id, description, record, expect}`。门禁对 JSONL 行的输入契约定义为:

- 行是 JSON 对象且含 `record` 键(值为对象)→ 校验该内层 `record`(包装形态,其余键忽略);
- 行是 JSON 对象且不含 `record` 键 → 该对象本身即待登记记录(裸记录形态,常规使用形态);
- 依据:source-authority 契约顶层字段白名单不含 `record`,两种形态不会歧义。

### 退出码边界决策

- 用法错误=2:缺 `--check`、`--check` 无值、多余参数(argparse 自身报错即退出 2)、
  输入路径不存在/不可读(OSError)、文件中无任何记录(纯空白,fail-closed 视为调用方失误);
- 拒绝=1:任何记录的契约 blocker,以及数据级输入缺陷(行非合法 JSON、行非对象、
  包装形态 `record` 非对象 → 形如 `input_line_invalid_json:<行号>` 等门禁级 blocker,不崩溃)。

## 2. 要新建/修改的文件(逐个)

全部在允许路径内;`git status` 确认无 ignore 规则命中,新建后逐个 `git add`(只 add 不 commit)。

### 2.1 新建 `scripts/check_source_registration.py`(核心,唯一代码产物)

- 模块 docstring 写明:离线门禁、永不登记/升级来源、PASS 仅代表通过离线候选检查、退出码契约;
- `from contract_draft_validation import assess_source_authority`:同目录兄弟导入,
  以脚本方式运行时 `scripts/` 自动在 `sys.path`;测试沿用仓库惯例
  (`sys.path.insert(0, ROOT/"scripts")`)后导入本模块同样成立(已确认 `scripts/` 无 `__init__.py`,
  与 `test_contract_draft_validation.py` 导入方式一致);
- 库函数 + CLI 分层,便于单测:
  - `parse_jsonl_lines(path)`:逐行解析,跳过空白行,产出 `(行号, 对象|None, 解析blocker|None)`;
  - `extract_registration_record(obj, 行号)`:包装/裸记录两种形态抽取,坏形态产出
    `input_record_*` blocker(fail-closed,不崩溃);
  - `assess_registration_record(record) -> list[str]`:包 `assess_source_authority`,
    返回前再做 `sorted(set(...))` 归一(门禁自身保证稳定排序去重,不依赖 base 内部行为);
  - `check_jsonl(path) -> (记录数, 逐记录blockers, 聚合blockers)`;
  - `main(argv=None) -> int`:argparse 定义 `--check <jsonl路径>`(flag 带必填值,
  天然使"缺 flag / 缺值 / 多余参数 / 裸路径"全部落入退出码 2);文件 OSError → 2;
  - 输出:逐行 `LINE <n>: PASS|REJECT <blockers…>`,拒绝时末尾输出
    `BLOCKERS (sorted, deduplicated):` + 并集清单(每行一条);
- 纯 stdlib(argparse/json/pathlib/sys),Python 3.14 无兼容问题。

### 2.2 新建 `scripts/tests/test_source_registration_gate.py`(唯一测试产物)

unittest,仓库既有风格(`ROOT = Path(__file__).resolve().parents[2]` + sys.path 注入)。
详细设计见 §3。

### 2.3 新建 `scripts/tests/fixtures/source-registration-valid-candidate.json`

单条**完全合法**的合成登记记录(裸记录形态,以 AUTH-01 为模板、自包含合成值),
用于 CLI 通过路径(exit 0)端到端测试。目录 `scripts/tests/fixtures/` 需新建。

### 2.4 新建 `scripts/tests/fixtures/source-registration-demo-unreviewed.json`

demo 风格无审核证据的合成记录(review `not_recorded`、审核字段全空、
source_type/priority 未分类、合成 demo source_ref),用于"demo 恒拒"的 CLI 端到端断言。

### 2.5 不修改任何既有文件

- `scripts/contract_draft_validation.py`:只导入,不改;
- `.s4/inputs/PT-01/fixtures.jsonl`:只读;
- docs/design、packages/fleet_control、reports、登记表:零接触。

## 3. 测试设计(先红后绿)

### 3.1 测试结构(test_source_registration_gate.py)

- `TestFixtureBlockers`:加载 `.s4/inputs/PT-01/fixtures.jsonl`,逐条 `subTest`:
  - 有 `blockers_exact` → 断言 blockers 与期望列表排序去重后完全相等
    (AUTH-01/03/04/05/06/07/08/09/14);
  - 有 `blockers_contains` → 断言包含全部指定码(AUTH-02/10/11/12/13/15);
  - 有 `blockers_sorted_dedup: true` → 断言 `blockers == sorted(set(blockers))`(AUTH-15);
  - 通用:无 blocker ⇔ 判定通过;
  - 夹具文件缺失时以明确错误 fail(不 skip,fail-closed);
- `TestDemoStyleAlwaysRejected`(任务硬性要求):
  - AUTH-11(夹具内 demo:not_recorded + 无审核证据)→ 恒拒且含
    `authority_review_blocks_classification:not_recorded`;
  - 本地 demo 夹具文件 → CLI 层 exit 1 且 blockers 非空;
  - 变体扫描:`not_recorded` / `pending_review` / review 整体缺失 / 审核字段全空
    四种 demo 变体全部恒拒(blockers 非空);
- `TestCliGate`(经 `main(argv)` 库层 + 至少两条 `subprocess` 真跑 CLI,`sys.executable`):
  - `.s4` 夹具整文件 → rc 1(仅 AUTH-01 通过,其余拒绝),聚合清单含并集 blocker;
  - 仅合法记录(本地 valid 夹具写入临时 JSONL)→ rc 0;
  - 裸记录形态:解包 AUTH-02 的 `record` 直接写临时 JSONL → rc 1 且 blocker 码一致
    (证明裸记录输入路径与包装路径等价);
  - 坏数据 fail-closed:非法 JSON 行 → rc 1 含 `input_line_invalid_json:<n>`;
  - 用法错误族:无参数 / 缺 `--check` 值 / 多余参数 / 文件不存在 / 空白文件 → 全部 rc 2;
- 临时文件一律 `tempfile`,不落仓库。

### 3.2 先红后绿点

1. **红点 1(模块不存在)**:先写全量测试 →
   `import check_source_registration` 即 ModuleNotFoundError,`python -m unittest` 整体 error;
2. **红点 2(CLI 不存在)**:subprocess 用例返回非零(oserror/2),同批次暴露;
3. **绿点 1**:实现 `check_source_registration.py` 后,
   `.venv/bin/python -m unittest scripts.tests.test_source_registration_gate` 全绿
   (预期一次转绿:base 函数与夹具期望已逐条只读验证吻合,`ALL OK`);
4. **绿点 2(验收命令,后一阶段执行)**:
   - `.venv/bin/python -m unittest scripts/tests/test_source_registration_gate.py -v` → rc 0;
   - `.venv/bin/python scripts/check_source_registration.py --check .s4/inputs/PT-01/fixtures.jsonl` → rc 1(整批含拒绝记录,符合预期);
   - 合法记录 JSONL → rc 0;
   - 各用法错误 → rc 2;
   - 回归:既有 `scripts/tests/test_contract_draft_validation.py` 不受影响 → rc 0。

## 4. 风险与顺序

### 风险

- **R1 时间依赖**:`reviewed_at_in_future` 以真实当前时间判定(AUTH-05 用 2030 年)。
  当前时钟 2026-10-27,安全;若回放环境时钟异常(<2026-10-01)会使 AUTH-01…05 期望翻转。
  缓解:计划不新增 `--as-of`(规格冻结、最小实现),风险记录在案;
- **R2 夹具路径依赖**:测试硬依赖 `.s4/inputs/PT-01/fixtures.jsonl`(任务保证存在);
  缺失时测试显式 fail 并给出路径错误信息;
- **R3 越界风险**:仅触碰 §2 四个新文件 + `.s4/final.md`;不动 base 校验、docs、登记表;
  不 commit/push/联网/装依赖;
- **R4 git add 遗漏**:新增 4 个文件逐一 `git add`,`git status` 复核暂存区;
  `.s4/` 不 add;
- **R5 argparse 退出码**:argparse 报错默认退出 2,与用法错误=2 恰好对齐;
  需在测试中固化该行为,防止未来 argparse 演变破坏契约(以显式断言锁住)。

### 实施顺序

1. 写 `scripts/tests/test_source_registration_gate.py`(全量用例,先红);
2. 跑一次确认红(ModuleNotFoundError / CLI 缺失);
3. 写 `scripts/check_source_registration.py`;
4. 建 `scripts/tests/fixtures/` 两个本地夹具 JSON;
5. 跑测试到全绿(§3.2 绿点 1);
6. 回归既有 `test_contract_draft_validation.py`;
7. CLI 手工验收(绿点 2 命令组,记录逐条退出码);
8. `git add` 四个新文件并复核暂存;
9. 写 `.s4/final.md`(改动清单、测试清单、验收命令及结果、未尽事项)。

## 附:规划阶段验证记录(只读)

- `assess_source_authority` 对 15 条夹具逐条 dry-run:AUTH-01…AUTH-15 全部 `OK`
  (0/5/1/3/1/1/1/1/2/5/8/3/3/1/20 个 blocker,三种期望形态全部满足),结论 `ALL OK`;
- `git check-ignore`:计划新建路径无 ignore 命中,可 add;
- `scripts/`、`scripts/tests/` 均无 `__init__.py`,兄弟导入/sys.path 注入与既有测试惯例一致;
- Python 3.14.4(`.venv`),纯 stdlib 实现无兼容问题。
