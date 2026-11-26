# 嵌套结构、数组元素与跨引擎职责边界第十三批（2026-10-23）

## 1. 范围与保护边界

本批仅在 `/home/hj/projects/repair-knowledge-assistant` 使用合成夹具扩展车辆契约离线测试。没有处理真实 VIN、真实供应商数据、外部 API/OSS/模型调用，没有修改 `repair-ai-middle-platform`，没有部署/重启/清理，也没有暂存、提交或推送。

启动复核：分支 `main`，HEAD `8bb95e60f02bcdc217beb335855826db315ee35e`；`git rev-list --left-right --count origin/main...HEAD` 为 `0 25`（本地比远端领先 25，落后 0）；工作区 45 个状态项，暂存 0 个。结束时重新核验。

正式决策项 V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。

## 2. 测试先红后绿

先为 Schema 守卫添加 nested catalog required、vehicle options item type、field_evidence item ref 的漂移测试。初次运行出现 3 个预期失败，证明原守卫未检测这些嵌套结构漂移。补齐守卫后，这些测试通过。

随后扩展 Python 语义阻断与 Ajv 结构诊断测试：
- Python：非 list 的 field_evidence 容器、非对象数组元素、字段值证据不一致、来源元数据错误类型、时间戳无效、冲突同时出现；阻断项仍稳定排序且去重。
- Ajv：catalog 缺必需嵌套字段、vehicle 字段类型错误、options 数组元素错误、field_evidence 元素错误、未知嵌套属性，以及多个结构错误同时出现。
- Ajv 诊断以 `instancePath` 和 `keyword` 断言关键位置；不固定完整错误数组顺序，也不把 Ajv 诊断翻译成 Python blocker 或正式 API 错误码。

## 3. 本批变更

### `scripts/contract_draft_validation.py`

扩展 `validate_draft_schema_markers` 守卫，检查：
- catalog 必需的 version / market、对象类型与拒绝额外属性；
- vehicle 对象必需字段及拒绝额外属性；
- vehicle.options 为唯一字符串数组且字符串非空；
- field_evidence 数组元素引用 fieldEvidence 定义，证据对象必需字段与拒绝额外属性；
- conflicts 数组元素引用 fieldConflict 定义。

这些检查防止 DRAFT Schema 意外弱化；它们不批准新的车辆业务语义、来源版本政策或正式接口行为。

### 测试文件

- `scripts/tests/test_contract_draft_validation.py`：新增嵌套 Schema 漂移、错误证据容器与多语义阻断测试。
- `apps/client-web/tests/contract-schema.test.mjs`：新增嵌套对象/数组结构和多结构错误路径测试。

### 离线矩阵

`docs/contracts/offline-contract-test-matrix.md` 新增 VEH-37 至 VEH-41，记录嵌套字段、数组元素、并发错误和守卫漂移场景。

## 4. 职责边界

- **Ajv / JSON Schema**：回答输入是否符合候选数据的结构、类型、必需字段、枚举、格式和额外属性约束；多错误时可提供路径与关键字。
- **Python 离线候选检查器**：回答现有候选语义规则是否有证据缺失、值不一致、状态冲突、时间边界或来源元数据问题；blocker 按稳定顺序排序并去重。
- 两层诊断不是同一种协议，不能强制要求文本完全相同。Python 的 `candidate_identity_complete` 不能替代 Ajv 结构验证；无论两者通过与否，`production_use_allowed` 始终为 false。
- 这不是正式 API 错误码、HTTP 映射、重试语义或对外承诺。

## 5. 验证结果

- Python 离线契约套件：**69/69 通过**。
- Ajv Schema 定向套件：**13/13 通过**。
- 客户端完整测试：**20/20 通过**。
- 技术卡及原件读取后端回归：**38/38 通过**。
- API 查询后端回归：**103/103 通过**。
- Vite 构建：**44 modules transformed，构建通过**。
- `npm ls --package-lock-only --depth=0`：通过。
- 草案 Schema 守卫、Python 编译、`docs/contracts` 下 6 份 JSON 语法、运行时隔离、本批修改文件无尾随空白及 `git diff --check`：全部通过。

## 6. 最终工作区状态

结束复核：分支 `main`，HEAD 仍为 `8bb95e6`；相对 `origin/main` 领先 25、落后 0。Git 状态 46 条，暂存 0 个。本批保留所有既有改动，没有提交或推送。

## 7. 仍然 BLOCKED

真实可信来源及许可、字段业务定义、目录与来源版本兼容策略、新鲜度 SLA、冲突裁决、VIN 数据流、资料权利链、正式错误码/HTTP/重试契约、法务/隐私/安全批准继续 BLOCKED。不得将合成夹具或 Schema 守卫通过解释为真实车辆适用性证明或生产授权。
