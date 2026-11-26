# 语义完整但嵌套结构非法的跨引擎边界第十四批（2026-10-23）

## 1. 目标与安全边界

本批只在 `/home/hj/projects/repair-knowledge-assistant` 使用现有共享合成车辆候选夹具。目标是明确区分 Python 候选语义检查与 Ajv JSON Schema 结构校验，避免将 `candidate_identity_complete` 当成完整契约验证结果。

不处理真实 VIN 或真实供应商数据；不调用外部 API、OSS 或模型；不修改 `repair-ai-middle-platform`；不部署、重启、清理、暂存、提交或推送。正式决策 V-01 至 V-04、R-01 至 R-04、I-01 保持 BLOCKED。

## 2. 基线观察

对 `docs/contracts/vehicle-applicability-candidate.synthetic.test.json` 只增加一个嵌套未知属性：

```python
sample["vehicle"]["unreviewed_override"] = True
```

基线结果：
- Python `assess_vehicle_context`：`candidate_identity_complete=True`、`blockers=[]`。
- Python 仍返回 `production_use_allowed=False`、`production_blocker="contract_not_approved"`。
- Ajv 对同一夹具与同一变异拒绝候选，诊断位于 `/vehicle`，关键字为 `additionalProperties`。

这不是需要让 Python 复制整份 Schema 的理由，而是明确其输出仅描述候选字段/证据语义完整度，不能证明 JSON Schema 结构有效。

## 3. 本批变更

- `scripts/contract_draft_validation.py`：收紧 `assess_vehicle_context` docstring，明确它不是 JSON Schema validator，不断言真实车辆适用性；不改变返回值或语义规则。
- `scripts/tests/test_contract_draft_validation.py`：新增 `test_semantic_completeness_does_not_imply_schema_validity`，固定同一嵌套未知属性下的 Python 语义结果，同时断言生产使用仍被阻断。
- `apps/client-web/tests/contract-schema.test.mjs`：新增 Ajv 对同一变异的独立结构拒绝测试，并检查 `instancePath=/vehicle` 与 `keyword=additionalProperties`。
- `docs/contracts/offline-contract-test-matrix.md`：新增 VEH-42，记录跨引擎边界。
- `NEXT_STEPS.md`、`PROJECT_HANDOFF.md`：记录证据、边界和后续顺序。

测试是刻画两层有意不同的职责；没有添加统一正式错误协议、HTTP 映射、重试策略或运行时融合。

## 4. 职责边界

- Python `candidate_identity_complete`：候选字段/证据语义检查器的结果，不是完整 Schema 验收标志。
- Ajv JSON Schema：单独判断嵌套属性、必需字段、类型、数组结构等结构约束。
- 契约验收需要分别检查这两类结果；任何单层通过都不能覆盖另一层的失败。
- 即使两层均通过，候选仍为 DRAFT 且 `production_use_allowed=False`，直到正式审批门禁满足条件。

## 5. 验证结果

- Python 离线契约套件：**70/70 通过**。
- Ajv Schema 定向套件：**14/14 通过**。
- 客户端完整测试：**21/21 通过**。
- 技术卡及原件读取后端回归：**38/38 通过**。
- API 查询后端回归：**103/103 通过**。
- Vite 构建、依赖锁文件、Schema 守卫、Python 编译、6 份契约 JSON、运行时隔离、修改文件尾随空白和 `git diff --check`：均通过。

## 6. 最终工作区状态

结束复核：分支 `main`，HEAD 仍为 `8bb95e6`；`origin/main...HEAD` 为 `0 25`（落后 0、领先 25）。Git 状态 47 条，暂存 0 个。所有既有工作区改动均保留；未提交、未推送。

## 7. 仍然 BLOCKED

真实可信来源及许可、字段业务定义、目录与来源版本兼容策略、新鲜度 SLA、冲突裁决、VIN 数据流、资料权利链、正式错误码/HTTP/重试契约、法务/隐私/安全批准继续 BLOCKED。不得把合成夹具、Python 语义结果或 Schema 通过解释为真实车辆适用性证明或生产授权。
