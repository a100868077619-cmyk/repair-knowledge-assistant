# PT-22 验收报告:剩余契约文件三类结构漂移变异的红绿覆盖

日期:2026-10-27。所有命令在仓库根 `/home/hj/projects/rka-s4-runs/s4-A-PT-22` 执行。

## 任务解读

- "剩余契约文件"判定:`vehicle-applicability.schema.draft.json` 已有三类结构漂移守卫
  (offline-contract-test-matrix.md VEH-40 + `test_vehicle_schema_guard_detects_nested_object_and_array_shape_drift`);
  尚无覆盖的是 `source-rights.schema.draft.json` 与 `source-authority.schema.draft.json`
  (后者在 Ajv 侧完全没有接入,矩阵文档明记"Ajv 跨引擎结构测试尚未覆盖该契约")。
- 三类变异:①required 缺失(嵌套 required 列表被删项)②additionalProperties 多余字段
  (嵌套对象边界放开后实例夹带未登记字段)③items+ref 元素违规(数组 items 约束或 items
  `$ref` 被弱化后数组元素违约)。

## 改动清单(全部在允许路径内)

| 文件 | 状态 | 内容 |
|---|---|---|
| `docs/contracts/source-rights-structural-drift.synthetic.test.json` | 新增,已 git add | 3 个漂移候选(RIGHTS-DRIFT-01/02/03),每个含 `schema_mutation`(RFC 6902 子集)、`drift_candidate`(违约实例)、`expected_guard_error`、`expected_ajv_rejection` |
| `docs/contracts/source-authority-structural-drift.synthetic.test.json` | 新增,已 git add | 3 个漂移候选(AUTH-DRIFT-01/02/03),结构同上 |
| `scripts/contract_draft_validation.py` | 修改 | 守卫增强(见下),契约本体零改动 |
| `scripts/tests/test_contract_draft_validation.py` | 修改 | 新增 `StructuralDriftCandidateGuardTest`(2 个测试) |
| `apps/client-web/tests/contract-schema.test.mjs` | 修改(本工作树输入文件,已 git add) | 新增 4 个测试:authority 契约接入 + 漂移双侧覆盖 |

**契约 JSON 本体修订:无。** 先红证据只证明守卫存在盲区;两份契约 schema 本身的嵌套
required / additionalProperties / items 约束完好,守卫脚本对 checked-in 契约仍 PASS
(见验收第 3 条),故按"仅在先红证据下允许最小修订"条款不需要、也没有动
`docs/contracts` 既有 JSON。禁止路径(docs/design/**、packages/fleet_control/**、
reports/**、登记表)零接触;未 commit / push / 联网 / 装依赖 / 触发云服务。

## 先红 → 后绿证据

### 先红(守卫漏报实证)

守卫增强前,6 种漂移(2 契约 × 3 类)对 `validate_draft_schema_markers` 全部静默——
探针输出 6 行 `MISSED (silent)`;随后新增的守卫测试运行结果:

```
$ .venv/bin/python -m unittest scripts.tests.test_contract_draft_validation.StructuralDriftCandidateGuardTest -v
FAILED (failures=6)   # 6 个子测试全部 AssertionError: '<expected_guard_error>' not found in []
exit=1
```

Ajv 侧漏报演示(写入永久测试):漂移 schema 变体编译后对同一违约实例全部放行
(`driftedSchemaAccepts=true` 6/6)——若漂移 schema 被误提交,客户端 Ajv 不会报警,
因此 Python 守卫必须对这些 schema 级漂移报警。

### 守卫增强(scripts/contract_draft_validation.py)

- 新增期望集常量:`RIGHTS_NESTED_OBJECT_FIELDS`(asset_scope/license_basis/review)、
  `AUTHORITY_NESTED_OBJECT_FIELDS`(source_ref/classification_basis/review)、
  processing_scope 复用既有期望集,以及字符串数组字段表(rights 5 项:license_basis_
  territories、processing_scope_storage_regions、processing_scope_subprocessors、
  restrictions、notes;authority:notes)和 `$ref` 数组表(rights:allowed_uses →
  `#/$defs/allowedUse`)。
- 新增助手 `_check_nested_object_drift`(嵌套对象 type=object、additionalProperties=false、
  properties 集合精确一致、required 集合精确一致)与 `_check_array_items_drift`
  (数组 type=array、items 为 {string, minLength 1} 或 items.$ref 精确匹配)。
- 新错误码族(均含定位后缀):
  - `{rights|authority}_schema_nested_required_drift:{object}`
  - `{rights|authority}_schema_nested_object_boundary_drift:{object}`
  - `{rights|authority}_schema_array_items_drift:{field}`

### 后绿

见下方验收命令第 1–4 条,全部 exit 0。

## 新增 / 修改的测试

Python(`scripts/tests/test_contract_draft_validation.py`,套件 94 → 96,全过):
- `test_fixtures_declare_exactly_the_three_structural_drift_classes`:夹具完整性
  (三类齐全、candidate_id 唯一、mutation/期望字段齐备、schema_ref 属契约文件)。
- `test_schema_guard_alarms_on_every_structural_drift_candidate`:遍历两夹具 6 候选,
  临时 root 写入 base+mutation 的 schema,断言 `expected_guard_error` 报警(先红后绿主体)。

Ajv(`apps/client-web/tests/contract-schema.test.mjs`,14 → 18,全过):
- `authority example and shared synthetic candidate validate while remaining draft and disabled`
  (authority 契约首次接入客户端 Ajv)。
- `rights schema rejects each structural drift candidate with a stable path and keyword`
  (真实 schema 拒绝 + instancePath/keyword 与夹具声明一致,如 `/license_basis required`、
  `/review additionalProperties`、`/allowed_uses/2 enum`)。
- `authority schema rejects each structural drift candidate ...`(`/review required`、
  `/classification_basis additionalProperties`、`/notes/1 type`)。
- `drifted schema variants would silence Ajv on the same candidates ...`(漏报演示:
  漂移 schema 接受候选、checked-in schema 拒绝同一候选;独立 Ajv 实例避免 `$id` 冲突)。

## 验收命令及结果

| # | 命令 | 结果 | 退出码 |
|---|---|---|---|
| 1 | `.venv/bin/python -m unittest scripts.tests.test_contract_draft_validation` | Ran 96 tests, OK(存量 94 零失败 + 新增 2) | 0 |
| 2 | 同上(增强前仅跑新测试类) | FAILED (failures=6) —— 先红证据 | 1 |
| 3 | `.venv/bin/python scripts/contract_draft_validation.py` | 5 行 PASS(checked-in 示例/Schema 守卫全绿) | 0 |
| 4 | `cd apps/client-web && node --test tests/contract-schema.test.mjs` | 18 tests / 18 pass / 0 fail(存量 14 零失败 + 新增 4) | 0 |
| 5 | `git status --short` | 仅 3 个新增文件入暂存(A)+ 2 个允许路径内跟踪文件修改(M);无越界路径 | 0 |

说明:node v22.22.1,ajv 8.17.1 / ajv-formats 3.0.1 由系统路径 `/usr/share/nodejs`
解析(未安装任何依赖);`apps/client-web/package.json` 无 `test` 脚本,故用
`node --test` 直跑,与矩阵文档记载的执行方式一致。

## 未尽事项

1. `docs/contracts/offline-contract-test-matrix.md` 不在允许路径,无法登记新的
   RIGHTS-DRIFT / AUTH-DRIFT 样例行,也无法更新其中"Ajv 尚未覆盖 authority 契约"
   的过时表述——需后续任务补记。
2. `apps/client-web/package.json` 未登记 `test` 脚本与 ajv/ajv-formats 依赖版本
   (该文件不在允许路径;且禁止安装依赖)。当前依赖系统 node 包,环境固化建议后续评审。
3. vehicle 契约三类漂移守卫已存在(VEH-40),未重复造夹具;如需统一夹具形态可后续迁移。
4. Python 语义检查器(assess_source_rights_use / assess_source_authority)对 6 个漂移
   候选同样会阻断(如 `license_basis_reference_missing`),但按任务范围未逐一断言
   语义层行为,只覆盖结构守卫 + Ajv 两侧。
