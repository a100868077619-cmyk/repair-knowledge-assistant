# 车辆适用性证据一致性加固第八批（2026-10-22）

## 1. 目标和边界

本批按 `NEXT_STEPS.md` 继续车辆适用性 DRAFT 契约的离线一致性审查，只使用测试文件中的合成车辆上下文。保留全部既有工作区差异，不处理其他模块。

- 仓库：`/home/hj/projects/repair-knowledge-assistant`。
- 不改中台、不接入 API/运行时、不升级契约状态。
- 不访问真实 VIN、OSS、供应商、模型或业务服务。
- 不联网、不部署、不重启、不暂存、不提交、不推送。

## 2. 发现的问题

原 `assess_vehicle_context()` 只检查必需证据字段。非必需字段（如 `model_id`）上提供的证据，即使状态不是 `verified`、值不匹配、已过期或重复，也可能被忽略；未知字段的证据也可能被忽略。另一个缺口是 `engine_code` 与 `powertrain_code` 同时存在时，原逻辑只要求其中一个标识有证据。Schema 守卫只验证证据字段枚举包含必需字段，没有要求证据/冲突枚举完整一致，因此可选字段枚举漂移不会报警。

先添加针对性测试，旧逻辑下六个测试失败，复现上述漏检；修复后所有测试通过。

## 3. 实际修改

### `scripts/contract_draft_validation.py`

- 新增统一的受控车辆证据字段集合。
- 对每条已提供证据执行受控字段、唯一性、`verified` 状态、上下文值一致、来源元数据、观察时间和有效期检查。
- 可选字段上的无效证据同样阻断候选身份检查。
- 每个已填充的 `engine_code` 和 `powertrain_code` 均要求独立证据；其中任意一项缺失即阻断。
- Schema 守卫要求 `fieldEvidence.field.enum` 与 `fieldConflict.field.enum` 精确匹配候选检查器字段集合。

### `scripts/tests/test_contract_draft_validation.py`

新增合成测试，覆盖：
- 可选字段证据状态未核验；
- 可选字段证据值不匹配；
- 未登记证据字段；
- 可选字段重复证据；
- 可选字段证据过期；
- 两种动力系统标识同时存在但缺少其中一项证据；
- Schema 证据字段/冲突字段枚举漂移。

### `docs/contracts/offline-contract-test-matrix.md`

新增 VEH-11 至 VEH-16 样例及 Schema 枚举漂移守卫说明。

### 交接记录

更新 `PROJECT_HANDOFF.md`、`NEXT_STEPS.md`，记录修复、验证和下一步顺序。

## 4. 验证结果

- Python 离线契约测试：**35/35 通过**。
- 客户端完整测试：**12/12 通过**。
- Vite 生产构建：**通过，44 modules transformed**。
- 相关技术卡后端回归：**52/52 通过**。
- `scripts/contract_draft_validation.py`：通过；已签入示例仍为草案/禁用状态。
- Python `py_compile`：通过。
- 两份 JSON Schema JSON 语法：通过。
- 客户端 `npm ls --package-lock-only --depth=0`：通过。
- API 运行时隔离检查：通过；候选检查器和 DRAFT Schema 未被 API 源码引用。
- `git diff --check`：通过。

## 5. 状态、限制与下一步

本批没有修改 Schema 正文，没有真实车辆适用性结论，也没有资料使用权结论。合成样例通过仅说明候选检查逻辑符合当前暂定规则，不能替代正式契约审批或真实来源证据。

当前分支仍为 `main`，HEAD `8bb95e6`；工作区已有大量历史未提交和未跟踪改动，本批未暂存、提交或推送。

下一批按顺序审查来源授权 DRAFT Schema 与 Python 候选规则的跨字段一致性，继续只做合成离线测试。车辆数据契约、VIN 处理边界、资料权利链、用途/地域/有效期、分处理方及隐私/安全/法务审批仍 BLOCKED；在正式契约和获准非生产样本齐备前，不开展接口融合或运行时授权门禁实施。
