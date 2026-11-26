# JSON Schema 契约草案与自动化测试：第五批（2026-10-22）

## 1. 本批目标与边界

在正式车辆数据契约和资料授权依据暂时无法提供的情况下，将前一批候选契约落成可验证的 JSON Schema，并通过离线自动化测试检查结构与候选规则的一致性。

- 工作区：`/home/hj/projects/repair-knowledge-assistant`。
- 不修改 `repair-ai-middle-platform`，不接入 API/技术卡运行时。
- 不访问真实 VIN 解码、OSS、供应商、模型或其他外部业务服务。
- 测试样例全部为合成数据；不代表真实车辆已核验或资料已获授权。
- 两份 Schema 均声明 JSON Schema Draft 2020-12、`x-contract-status=DRAFT`、`x-runtime-enabled=false`；实例必须保持 `approval_status=draft` 和 `runtime_enabled=false`。

## 2. 新增/修改交付

1. `docs/contracts/vehicle-applicability.schema.draft.json`：车辆适用性上下文 Schema，定义目录/车辆字段、VIN 处理边界、字段级证据和冲突记录的类型、枚举、日期格式及额外字段拒绝规则。
2. `docs/contracts/source-rights.schema.draft.json`：资料许可记录 Schema，定义资料/版本范围、许可依据、有效期、地域、用途、处理范围和审核状态。
3. `apps/client-web/tests/contract-schema.test.mjs`：基于 Ajv 2020-12 的自动化结构测试；覆盖示例、合成记录、缺字段、未知字段/状态/用途、无效日期、错误类型和运行时开启尝试。
4. `apps/client-web/package.json`：增加测试用开发依赖 `ajv`、`ajv-formats`，接入现有 `npm test` 测试入口。
5. `scripts/contract_draft_validation.py`：增加 Schema 草案标记、字段集合和候选状态/用途枚举一致性检查。
6. `scripts/tests/test_contract_draft_validation.py`：增加 Schema/候选规则一致性与防止状态枚举漂移的测试。
7. 修正两份契约草案中此前格式损坏的离线校验章节标题，并更新离线测试矩阵、交接文档和下一步台账。

## 3. 验证结果

- Python 离线契约检查器测试：**27/27 通过**。
- 管理端完整 Node 测试：**12/12 通过**，其中新增 JSON Schema 测试 5 组。
- 相关技术卡后端回归：**52/52 通过**。
- `.venv/bin/python scripts/contract_draft_validation.py`：通过；示例仍无伪造车辆证据/许可用途，Schema 保持 DRAFT 且运行时禁用。
- Python `py_compile`：通过。
- `git diff --check`：通过。
- 对 `services/api-query/src` 的只读引用检查：未发现草案 Schema/离线检查器被 API 运行时代码引用。
- 未提交、未推送、未部署、未重启服务。

## 4. 解释限制

JSON Schema 只能验证数据形状、字段类型、枚举和日期格式，不能证明某个数据源真实可信、车辆字段对应实际车辆、授权文件有效、签署人有权授权，或某种用途在法律上获准。候选规则中的字段必需性、状态语义和用途映射仍是待审批建议。

## 5. 仍然 BLOCKED 的事项

- 车辆域/中台负责人：正式可信来源、字段字典、目录版本、证据新鲜度/冲突策略和错误契约。
- 隐私/安全负责人：VIN 处理、日志、保留、访问和删除边界。
- 资料负责人/采购/权利人/供应商：真实授权依据、资料和版本范围、允许用途、地域、处理方与有效期。
- 法务：权利链、签署权限、许可限制、删除/返还义务及审核记录。
- 相关责任人：批准正式契约版本与非生产测试样本。

在以上正式决策完成前，继续只做离线文档/Schema/合成测试；不得据此融合接口或开放运行时授权门禁。
