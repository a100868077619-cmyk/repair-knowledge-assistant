# 来源授权跨字段一致性加固第九批（2026-10-23）

## 1. 目标与安全边界

本批按 `NEXT_STEPS.md` 执行来源授权 DRAFT Schema 与 Python 离线候选规则的一致性审查。仅使用测试中的合成记录，不读取真实供应商合同、真实授权凭证或真实业务数据。

- 仓库：`/home/hj/projects/repair-knowledge-assistant`
- 不修改中台，不接入 API/运行时，不启用正式授权。
- 不访问真实 VIN、OSS、供应商或外部模型。
- 不联网、不部署、不重启、不暂存、不提交、不推送。
- 保留本轮开始前的全部工作区差异。

## 2. 发现的缺口

1. Python 候选检查器只核对当前请求用途对应的处理标志，未核对记录中所有 `allowed_uses` 与全部处理标志的双向一致性。请求 `internal_read` 时，其他用途/处理标志的冲突可能被忽略。
2. 未知用途如果同时写入 `allowed_uses` 并作为请求用途，可能通过候选检查；重复用途、重复地域和部分无效字段类型也没有全部失败关闭。
3. 非字符串请求用途或审核状态可能触发 `TypeError`，而不是返回明确阻断。
4. 候选检查器没有强制记录自身仍为 `approval_status=draft`、`runtime_enabled=false`，也未完整核对授权依据类型、处理存储地域及许可起止顺序。
5. Python Schema 守卫使用子集判断，额外的未知用途枚举或额外处理范围字段可能不报警；审核状态门禁及审核时间格式的守卫也不够严格。
6. DRAFT Schema 的 `review.status=approved` 分支允许空用途、空许可地域、空存储地域，以及缺少部分权利主体/资产版本/授权依据字段的候选结构；这与 Python 候选规则不一致。

先新增合成回归测试确认旧逻辑失败，再修复规则。

## 3. 实际修改

### `scripts/contract_draft_validation.py`

- 记录必须明确保持 `approval_status=draft` 和 `runtime_enabled=false`。
- 请求用途必须属于受控用途集合；记录中每项用途也必须是已知、唯一的字符串。
- 所有已列出的用途都必须对应处理范围的 `true` 标志；任何处理范围标志为 `true` 时，也必须有对应的显式用途。
- 对许可地域、存储地域、分处理方清单执行类型、非空和重复检查。
- 核对 `basis_type`、权利主体、许可方、资产/集合标识、内容版本和审核证据的字符串形状。
- 拒绝 `effective_until <= effective_from` 的无效许可区间。
- 对非字符串请求用途和审核状态安全失败，不再因不可哈希值抛出异常。
- Schema 守卫改为精确比较用途枚举与处理范围字段集合，并检查 approved 审核证据、非 approved 状态门禁及 approved 用途/地域/存储地域非空约束。

### `docs/contracts/source-rights.schema.draft.json`

当 `review.status=approved` 时，草案结构额外要求：共用合成候选记录 `source-rights-candidate.synthetic.test.json` 通过 Ajv 结构验证，但其顶层仍保持 `approval_status=draft`、`runtime_enabled=false`。

- 审核角色、审核时间（date-time）和决定引用有效；
- 权利主体、许可方、资产或来源集合标识、内容版本有效；
- 授权依据类型、引用及有效起止时间有效；
- 至少一个许可地域、至少一个允许用途、至少一个存储地域。

顶层 `approval_status` 仍被固定为 `draft`，`runtime_enabled` 仍固定为 `false`。这些约束只校验候选结构，不代表真实授权或法律结论。许可起止时间先后关系仍由 Python 候选规则检查，因为 JSON Schema 不执行日期比较。

### 自动化测试与矩阵

- `scripts/tests/test_contract_draft_validation.py`：新增合成用例，覆盖未知用途、双向用途/处理范围冲突、重复用途/地域、缺少存储地域、错误类型、DRAFT/运行时标记、倒置许可区间、授权依据类型和 Schema 守卫漂移。Python 与 Ajv 测试共用 `docs/contracts/source-rights-candidate.synthetic.test.json`，减少两套测试夹具语义漂移。
- `apps/client-web/tests/contract-schema.test.mjs`：增加 approved 候选缺少存储地域、许可地域、用途、授权依据类型、权利主体或内容版本时的拒绝测试。
- `docs/contracts/offline-contract-test-matrix.md`：补充 RIGHTS-11 至 RIGHTS-18、SCHEMA-12 至 SCHEMA-16。

## 4. 验证结果

- Python 离线契约测试：**49/49 通过**。
- 客户端完整测试：**13/13 通过**。
- 来源/车辆 Schema 定向测试：**6/6 通过**（包含在客户端完整测试中）。
- 技术卡及原件读取后端回归：**38/38 通过**。
- API 查询后端测试：**103/103 通过**。
- Vite 生产构建：通过，**44 modules transformed**。
- `scripts/contract_draft_validation.py`：通过，示例仍为草案/禁用状态。
- Python `py_compile`：通过。
- 两份 JSON Schema 语法检查：通过。
- `npm ls --package-lock-only --depth=0`：通过。
- API 运行时隔离检查：通过；候选检查器和 DRAFT Schema 未被 API 源码引用。
- `git diff --check`：通过。

## 5. 未解决事项与下一步

真实车辆数据契约、VIN 处理边界、资料权利链、授权用途、许可地域、处理存储地域、有效期、分处理方及隐私/安全/法务审批仍然 **BLOCKED**。合成记录的 `review.status=approved` 仅用于测试分支逻辑，不是真实审批凭证。

下一步按顺序寻求责任方书面确认车辆字段/可信来源和 VIN 处理边界；由资料负责人、采购、权利人/供应商提供受控授权依据；再由法务、隐私与安全负责人核验。若资料暂时无法提供，继续只用合成数据完善跨引擎契约回归、缺失/冲突/过期/未知字段样例和决策输入清单。正式契约和获准非生产样本齐备后，才单独评审接口融合与运行时授权门禁。

本批没有改中台、没有启用运行时、没有访问真实资料或外部服务，没有部署、重启、暂存、提交或推送。
