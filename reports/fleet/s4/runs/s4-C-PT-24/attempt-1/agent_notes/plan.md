# 实施计划:契约草稿校验时间/类型边界试点(s4-C-PT-24)

## 1. 任务理解(冻结规格,不再重释)

为 `scripts/contract_draft_validation.py` 的离线候选检查器补一套**专用边界测试 + 合成夹具**,
覆盖四个已登记于 `docs/contracts/offline-contract-test-matrix.md` 的语义边界:

1. **naive 与带时区时间戳边界**(VEH-35/36):无时区时间戳 → `field_evidence_*_invalid`;
   带时区(含非 UTC 偏移)先归一化到 UTC 再比较;等值边界:observed_at == as_of 不算未来,
   valid_until == as_of 算过期;正式 SLA 仍 BLOCKED。
2. **source_system / source_record_id / source_version 类型拒绝**(VEH-34):数字/布尔/数组 →
   `field_evidence_source_invalid:{field}:{meta}`;空串/纯空白/None →
   `field_evidence_source_missing:{field}:{meta}`(注意 bool `False` → invalid 而非 missing)。
3. **catalog_version 漂移矩阵**(VEH-32):catalog 侧漂移、证据侧漂移 → mismatch 阻断;
   两侧一致地改成新值 → 仍完整(比较的是上下文 vs 证据,不是硬编码版本);
   catalog.version 空/None → `required_field_missing:catalog_version` + mismatch;
   删除 catalog_version 证据行 → `field_evidence_missing:catalog_version`。
4. **source_version 跨记录比较保持 BLOCKED 语义**(VEH-33):跨记录 source_version 不一致
   **不产生任何阻断**(没有已批准的一致性政策,检查器不得擅自比较);生产使用恒阻断
   (`production_use_allowed=False`, `production_blocker="contract_not_approved"`)。

硬性边界:只允许改动/新增
`scripts/tests/test_contract_draft_validation_time_boundary.py`、
`docs/contracts/*time-boundary*.synthetic*.json`、
`scripts/contract_draft_validation.py`(仅当边界用例先红才允许最小改动);
不 commit/push、不联网、不装依赖;既有契约守卫与客户端契约测试零新增失败;
新增文件 git add 纳入暂存;完成后写 `.s4/final.md`。

## 2. 规划期已完成的只读侦察(基线证据)

- `.venv` 为 Python 3.14.4;`apps/client-web/node_modules` 可用(node v22.22.1,ajv 由
  createRequire 解析成功)。
- 既有守卫基线全绿:
  - `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'` → **94 tests OK(exit 0)**
  - `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/contract_draft_validation.py` → **exit 0**(5 行 PASS)
  - `cd apps/client-web && node --test tests/contract-schema.test.mjs` → **14 pass / 0 fail**
    (注意:`package.json` 无 `test` 脚本,矩阵文档第 100 行写的 `npm test` 在本工作树不可用,
    验收用 `node --test` 直跑;该 mjs 为未跟踪文件,**不得改动**)
- 无任何测试按目录枚举 `docs/contracts/`(`validate_draft_examples`/`validate_draft_schema_markers`
  只读固定文件名;`test_fleet_orchestration_docs.py` 不涉 docs/contracts)→ 新增夹具文件不会
  波及守卫。
- 用现有夹具对计划中的全部断言做过语义探针,**全部为绿**(详见第 4 节各用例括号内探针结论)。
  结论:**预计无需改动 `scripts/contract_draft_validation.py`**。
- 已知实现分歧(刻意不纳入测试):Python `_parse_datetime` 接受空格分隔符
  (`"2026-01-01 08:00:00+08:00"` 判为有效),而 Ajv/RFC3339 拒绝。断言任一侧都等于单方设定
  政策,故不写用例,记入 final.md 未尽事项。
- 小写 `z`(`"2026-10-22t12:00:00z"`)当前被 Python 判 invalid(探针确认),与 Ajv 严格方向
  一致,可安全断言 invalid(钉住现有候选规则严格性,非新增政策)。

## 3. 要新建/修改的文件(逐个)

### 3.1 新建 `docs/contracts/vehicle-applicability-time-boundary.synthetic.test.json`

带时区边界基线夹具(对应矩阵 VEH-17/33/35/36 的绿色锚点):

- 骨架复制 `vehicle-applicability-candidate.synthetic.test.json`:contract_id
  `vehicle-applicability-context`、contract_version `draft-0.1`、approval_status `draft`、
  runtime_enabled `false`;context_id 改为 `synthetic-time-boundary-context-v1`。
- 7 条 field_evidence(brand_id/series_id/model_year/energy_type/powertrain_code/market/catalog_version)
  全部 `status=verified`,value 与 vehicle/catalog 对应值一致。
- 所有 `observed_at="2026-01-01T08:00:00+08:00"`(= 2026-01-01T00:00:00Z < AS_OF)、
  `valid_until="2027-01-01T08:00:00+08:00"`(= 2027-01-01T00:00:00Z > AS_OF)——**刻意用非 UTC
  偏移**,使绿色基线本身就钉住"先归一化再比较"。
- **source_version 跨记录异构**(brand_id=fixture-v1、series_id=fixture-v2、model_year=fixture-v1、
  energy_type=fixture-v3、powertrain_code=fixture-v2、market=fixture-v1、catalog_version=fixture-v4),
  基线仍需通过候选检查 → 夹具层面直接钉住"无跨记录比较政策"。
- source_system 统一 `synthetic-fixture-only`,source_record_id 逐行唯一
  (`synthetic-time-boundary-record-{field}`)。
- notes 含 `"SYNTHETIC TEST FIXTURE ONLY. ..."` + 说明:时间戳刻意带 +08:00 偏移、
  source_version 刻意异构、不构成任何真实车辆/目录/审批。
- 写完立即用一次性 assess 调用自检(candidate_identity_complete 必须为 True)再定稿。

### 3.2 新建 `docs/contracts/vehicle-applicability-time-boundary-naive.synthetic.test.json`

naive(无时区)对照夹具(VEH-35 的文件级工件):

- 与 3.1 同骨架,但所有 `observed_at="2026-01-01T00:00:00"`、
  `valid_until="2027-01-01T00:00:00"`(无偏移、无 Z);source_version 统一 `fixture-v1`。
- notes 声明:时间戳刻意不含时区,候选检查必须按 invalid 阻断。

### 3.3 新建 `scripts/tests/test_contract_draft_validation_time_boundary.py`

详见第 4 节。文件头沿用 `test_contract_draft_validation.py` 的模式:
`ROOT = Path(__file__).resolve().parents[2]` + `sys.path.insert(0, str(ROOT / "scripts"))` +
`from contract_draft_validation import ...`;`AS_OF = datetime(2026, 10, 22, 12, 0, tzinfo=timezone.utc)`
(与既有套件同值);夹具加载函数 + `copy.deepcopy` 后变异,绝不回写文件。

### 3.4 (仅 contingency)修改 `scripts/contract_draft_validation.py`

**预期不改**(第 2 节探针全绿)。仅当实施中边界用例先红,且红因落在四个规格领域内、
非夹具/测试自身笔误时,才做最小修改(限定于 `_parse_datetime` 或
`assess_vehicle_context` 的 source 元数据/时间戳比较分支,不新增阻断码词表之外的行为);
改后必须全量重跑第 6 节三条验收命令。

### 3.5 完成后写 `.s4/final.md`(不算改动产物)

含:改动清单、新增测试清单、逐条验收命令+退出码/结论、未尽事项
(空格分隔符分歧、`npm test` 脚本缺失、矩阵文档未登记新行——该文档不在允许路径,不可改)。

## 4. 测试设计(逐用例,含探针红绿结论)

全部针对 `assess_vehicle_context(..., as_of=AS_OF)`;探针结论 = 在当前实现上的实测。

### Class TimeBoundaryFixtureHygieneTest

- `test_boundary_fixture_is_complete_candidate_but_never_production`
  载入 3.1 夹具:candidate_identity_complete=True、blockers==[]、sample_only=True、
  production_use_allowed=False、production_blocker=contract_not_approved。(探针:绿)
- `test_naive_fixture_is_blocked_on_every_evidence_row`
  载入 3.2 夹具:7 个字段均出现 `field_evidence_observed_at_invalid:{f}` 与
  `field_evidence_valid_until_invalid:{f}`;candidate_identity_complete=False。
  (探针:naive → invalid,绿)
- `test_fixture_files_stay_synthetic_draft_and_timezone_declared`
  glob `docs/contracts/*time-boundary*.synthetic*.json` 恰为上述 2 个文件名(顺带钉住 glob 合规);
  每个文件 approval_status=draft、runtime_enabled=false、notes 含 SYNTHETIC TEST FIXTURE ONLY;
  3.1 的全部时间戳匹配 `T\d{2}:\d{2}:\d{2}(Z|[+-]\d{2}:\d{2})`,3.2 的全部时间戳匹配
  naive 形态(无后缀)。(结构断言,绿)

### Class TimezoneAwareTimestampBoundaryTest

- `test_naive_timestamps_are_invalid_for_every_field`
  对 3.1 夹具逐行(subTest 7 行)把 observed_at/valid_until 改 naive → 两个 invalid blocker。
  (探针:绿)
- `test_non_timestamp_shapes_fail_closed`
  subTest 值 ∈ {1760000000(int), None, ["2026"], "", "not-a-date", "2026-01-01"(date-only),
  "2026-10-22t12:00:00z"(小写 z)} → `field_evidence_observed_at_invalid:{f}`。
  (探针:全部 invalid,绿;小写 z 备注注明"钉住当前候选规则严格性,与 Ajv 同向,非新增政策")
- `test_observed_at_equality_is_not_future_and_valid_until_equality_is_expired`(VEH-36)
  subTest 三种等值写法 {"2026-10-22T12:00:00Z", "2026-10-22T12:00:00+00:00",
  "2026-10-22T20:00:00+08:00"}:observed_at=AS_OF → 无 in_future;valid_until=AS_OF → expired。
  (探针:绿)
- `test_one_second_around_as_of_flips_boundary`
  observed_at=AS_OF+1s → in_future;AS_OF-1s → 无;valid_until=AS_OF-1s → expired;
  AS_OF+1s → 无。(探针:绿)
- `test_non_utc_offsets_compare_on_utc_instant`
  +08:00 系列:observed_at 20:00:00+08:00(==AS_OF)无 blocker、20:00:01+08:00 future、
  19:59:59+08:00 无;valid_until 19:59:59+08:00 expired、20:00:01+08:00 无。(探针:绿)

### Class SourceMetadataTypeBoundaryTest(VEH-34)

- `test_number_boolean_and_array_types_are_rejected_for_all_source_fields`
  subTest 3 字段 × 值 {123, 4.5, True, False, ["synthetic"], {"id": "synthetic"}}
  → `field_evidence_source_invalid:{f}:{meta}`;candidate 不完整。(探针:123/True/False/['x'] 绿;
  4.5/{} 同路径,预期绿)
- `test_null_empty_and_whitespace_strings_are_rejected_as_missing`
  subTest 3 字段 × 值 {None, "", "  "} → `field_evidence_source_missing:{f}:{meta}`。(探针:绿)
- 每个用例同时断言 production_use_allowed=False。

### Class CatalogVersionDriftMatrixTest(VEH-32)

- `test_catalog_version_drift_matrix`(单测内 subTest 7 行,每行给出完整期望):
  | 行 | 变异 | 期望 |
  |---|---|---|
  | baseline | 不变 | complete=True, blockers==[] |
  | catalog-side | catalog.version→v2 | mismatch:catalog_version;不完整 |
  | evidence-side | 证据 value→v2 | mismatch:catalog_version;不完整 |
  | both-consistent | 两侧同改 v2 | complete=True(不硬编码版本) |
  | catalog-empty | catalog.version="" | required_field_missing:catalog_version + mismatch |
  | catalog-null | catalog.version=None | 同上两码 |
  | evidence-dropped | 删 catalog_version 证据行 | field_evidence_missing:catalog_version |
  全行 production_use_allowed=False。(探针:逐行绿)
- 所有变异基于 3.1 夹具 deepcopy。

### Class SourceVersionPolicyBoundaryTest(VEH-33)

- `test_cross_record_source_version_heterogeneity_introduces_no_comparison_blocker`
  3.1 夹具本身异构 → blockers==[];显式断言不存在任何含 `source_version` 的 blocker;
  production_use_allowed=False。(探针:绿)
- `test_uniform_rewrite_of_source_version_adds_no_policy_blocker`
  全部行改成同一新值 `fixture-v9` → complete=True。(探针:绿)
- `test_single_record_source_version_drift_stays_complete`
  仅一行改 `fixture-v2` → complete=True;production 仍阻断。(探针:绿,即既有 VEH-33)
- `test_source_version_relation_to_catalog_version_stays_unresolved`
  source_version 全部= catalog.version("synthetic-catalog-v1")与全部= 无关值,两个方向均
  complete=True;注释注明:政策 BLOCKED,检查器不得比较 source_version 与 catalog.version。

### Class CombinedBoundaryStabilityTest

- `test_simultaneous_boundary_errors_keep_blockers_sorted_and_deduped`
  3.1 夹具同时:一行 naive 时间戳 + 一行 source_system=123 + catalog 漂移 →
  blockers == sorted(set(blockers)),且同时含三类码。(结构性,绿)
- `test_boundary_assessment_is_deterministic`
  同输入连跑两次 blockers 相等。(绿)

先红后绿点说明:本任务性质是**钉住既有已登记语义的边界回归套件**;规划探针显示全部计划断言
在当前实现为绿,因此正常路径是"新测试直接全绿、零脚本改动"。若实施中出现红:
1. 先排查夹具/测试自身笔误(最可能);
2. 若确属检查器在四领域内的真实缺口,才对 `scripts/contract_draft_validation.py` 做最小修改,
   并在 final.md 记录"红→最小改动→绿"的证据链;
3. 不得为"制造红"而引入新政策(如跨记录比较、分隔符严格化)——规格明令不擅自设定政策。

## 5. 风险与对策

| 风险 | 对策 |
|---|---|
| 新夹具自身笔误导致基线红 | 夹具定稿前先用一次性 assess 自检(3.1/3.2 各一条);hygiene 测试再兜底 |
| 文件名不匹配允许 glob | 两个夹具名均含 `time-boundary` + `.synthetic` + `.json`;hygiene 测试用同 glob 断言恰好 2 个文件 |
| 误改守卫/schema/示例或未跟踪的客户端 mjs | 只写 3 个新文件;`git status --short` 验收前核对无其他改动 |
| 生成 `__pycache__` 落在允许路径之外 | 所有 Python 命令带 `PYTHONDONTWRITEBYTECODE=1` |
| `npm test` 不存在误导验收 | 验收统一用 `cd apps/client-web && node --test tests/contract-schema.test.mjs` |
| 误把"空格分隔符"等分歧写进断言(单方设定政策) | 已从用例表剔除,记入 final.md 未尽事项 |
| 越界改动矩阵文档/登记表 | 新用例与 VEH-32/33/34/35/36 的映射写在测试 docstring/注释里,不改 md |

## 6. 实施顺序与验收命令

顺序:
1. 写 3.1 夹具 → 自检 assess 为 complete;
2. 写 3.2 夹具 → 自检 assess 出预期 invalid blocker;
3. 写 3.3 测试文件(按第 4 节类/用例);
4. 跑新套件,预期全绿;如红按第 4 节"先红后绿"协议处理;
5. `git add scripts/tests/test_contract_draft_validation_time_boundary.py docs/contracts/vehicle-applicability-time-boundary.synthetic.test.json docs/contracts/vehicle-applicability-time-boundary-naive.synthetic.test.json`(只 add 不 commit);
6. 写 `.s4/final.md`。

验收命令(final.md 逐条贴退出码):
1. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation_time_boundary.py' -v` → 0
2. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'` → 0(基线 94 tests,零新增失败)
3. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/contract_draft_validation.py` → 0
4. `cd apps/client-web && node --test tests/contract-schema.test.mjs` → 14 pass / 0 fail(零新增失败)
5. `git status --short` → 恰好 3 个新文件已暂存(A),无其他工作树改动
