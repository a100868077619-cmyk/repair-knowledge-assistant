# 离线契约样例矩阵（纯合成数据）

- 状态：测试夹具，不是正式契约、真实车辆记录、授权凭证或法务结论。
- 执行：`python3 -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py' -v`
- 校验草案示例：`python3 scripts/contract_draft_validation.py`
- 规则版本：候选规则 0.1；正式 schema、枚举和错误契约仍待责任人审批。

## 实车适用性样例

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| VEH-01 | 必需身份字段和每字段证据完整、未过期 | 候选身份字段检查通过；生产使用仍阻断 |
| VEH-02 | 缺少车型年款 | 阻断 |
| VEH-03 | 关键字段没有独立证据 | 阻断 |
| VEH-04 | 证据状态为 candidate 而非 verified | 阻断 |
| VEH-05 | 字段证据已过期 | 阻断 |
| VEH-06 | 证据值与上下文值不一致 | 阻断 |
| VEH-07 | 存在字段冲突 | 阻断 |
| VEH-08 | 发动机和动力总成标识均缺失 | 阻断 |
| VEH-09 | 同一字段存在重复证据 | 阻断 |
| VEH-10 | 证据有效期不是有效时间戳 | 阻断 |
| VEH-11 | 可选字段证据状态不是 verified | 阻断 |
| VEH-12 | 可选字段证据值与上下文不一致 | 阻断 |
| VEH-13 | 出现未登记的证据字段 | 阻断 |
| VEH-14 | 可选字段存在重复证据 | 阻断 |
| VEH-15 | engine_code 与 powertrain_code 同时有值，但其中一项缺少证据 | 阻断 |
| VEH-16 | 可选字段证据已过期 | 阻断 |

## 车辆与 VIN 跨引擎样例（第十批扩展）

共享夹具：`docs/contracts/vehicle-applicability-candidate.synthetic.test.json`。Ajv 检查结构；Python 检查候选语义。两者的职责不同，结果按以下矩阵解释。

| 样例 | 输入变化 | JSON Schema / Ajv | Python 候选规则 | 生产使用 |
|---|---|---|---|---|
| VEH-17 | 完整共享合成候选 | 通过 | 候选身份检查通过 | 始终阻断 |
| VEH-18 | 删除必需车辆字段 | 拒绝 | 缺字段阻断 | 阻断 |
| VEH-19 | 删除必需字段证据 | 结构可通过 | `field_evidence_missing` 阻断 | 阻断 |
| VEH-20 | 证据时间戳格式有效但已过期 | 结构可通过 | `field_evidence_expired` 阻断 | 阻断 |
| VEH-21 | 存在结构有效的字段冲突记录 | 结构可通过 | `vehicle_field_conflicts_present` 阻断 | 阻断 |
| VEH-22 | 使用未登记的证据字段 | 拒绝 | `field_evidence_field_unknown` 阻断 | 阻断 |
| VEH-23 | 将 `raw_vin_in_knowledge_service` 改为 true | 拒绝 | `raw_vin_must_not_enter_knowledge_service` 阻断 | 阻断 |
| VEH-24 | 只提供 decoder system 或 decode reference 其中之一 | 拒绝 | `vin_decoder_provenance_incomplete` 阻断 | 阻断 |
| VEH-25 | 加入未知顶层字段 | 拒绝 | `unknown_context_field` 阻断 | 阻断 |
| VEH-26 | 将顶层状态改为非 draft 或开启运行时 | 拒绝 | 对应 DRAFT/运行时阻断 | 阻断 |
| VEH-27 | 修改 contract_id 或使用不符合 draft-x.y 形式的 contract_version | 拒绝 | `contract_id_invalid` / `contract_version_invalid` 阻断 | 阻断 |
| VEH-28 | 来源不可用导致必需字段没有证据记录 | 结构可通过 | field_evidence_missing:{field} 阻断，不补造证据 | 阻断 |
| VEH-29 | 证据状态使用未登记值 | 拒绝 | field_evidence_status_unknown:{field} 阻断 | 阻断 |
| VEH-30 | 单条字段证据状态为 conflict，但无冲突列表 | 结构可通过 | field_evidence_conflict:{field} 阻断 | 阻断 |
| VEH-31 | 多个错误同时出现 | 按结构规则校验 | blocker 列表稳定排序并去重 | 阻断 |
| VEH-32 | catalog.version 更新但 catalog_version 字段证据仍为旧值 | 结构可通过 | field_evidence_value_mismatch:catalog_version 阻断 | 阻断 |
| VEH-33 | 单条 evidence 的 source_version 从 fixture-v1 改为 fixture-v2 | 字符串形状可通过 | 不擅自推导跨来源/跨 catalog 版本一致性政策；生产仍阻断 | 阻断 |
| VEH-34 | source_system / source_record_id / source_version 为 null、非文本或空白 | 拒绝 | source_missing 或 source_invalid 内部 blocker | 阻断 |
| VEH-35 | observed_at / valid_until 不含时区 | 拒绝 date-time 格式 | 对应时间戳 invalid blocker | 阻断 |
| VEH-36 | observed_at 或 valid_until 恰好等于 as_of | 结构可通过 | 当前候选规则：observed_at 等值不算未来，valid_until 等值算过期；正式 SLA 仍 BLOCKED | 阻断 |
| VEH-37 | catalog 缺少 market 或 vehicle 缺少嵌套必需字段 | 拒绝并提供包含对象路径的 Ajv 诊断 | 对应 required 字段/证据缺失时阻断；两层诊断不要求同文本 | 阻断 |
| VEH-38 | vehicle.options 含非字符串项，或 field_evidence 含非对象项 | 拒绝并提供精确数组元素路径 | 语义检查独立失败关闭；Python 通过不能替代 Schema 通过 | 阻断 |
| VEH-39 | vehicle.model_year、options 元素、source_system、observed_at 同时非法 | allErrors 返回对应路径/关键字，不固定错误数组顺序 | blocker 稳定排序去重；不合并为正式错误协议 | 阻断 |
| VEH-40 | catalog/vehicle/evidence/conflicts 的嵌套 Schema 约束发生漂移 | Schema 守卫检测 required、items/ref、对象边界漂移 | 守卫失败即停止候选契约验收 | 阻断 |
| VEH-41 | field_evidence 容器不是数组或数组中含非对象元素 | 由结构 Schema 拒绝 | Python 离线语义检查独立产生稳定 blocker，不补造证据 | 阻断 |
| VEH-42 | 在字段与证据完整的合成候选 vehicle 对象增加 unreviewed_override | Ajv 因 /vehicle additionalProperties 拒绝 | Python 语义检查可返回 candidate_identity_complete=true；production_use_allowed 仍为 false，语义通过不得替代 Schema 校验 | 阻断 |

`VEH-19` 至 `VEH-21` 是刻意保留的跨引擎差异：Schema 负责结构，不负责时间相对判断或业务冲突裁决；不得把 Schema 通过当作实车适用性证明。


## 来源许可样例

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| RIGHTS-01 | 合成审批记录为 approved，指定用途/地域完整匹配 | 候选用途检查通过；生产使用仍阻断 |
| RIGHTS-02 | not_recorded / pending_review | 阻断 |
| RIGHTS-03 | restricted / expired / revoked / rejected | 阻断 |
| RIGHTS-04 | 有效期已过 | 阻断 |
| RIGHTS-05 | 生效时间在未来 | 阻断 |
| RIGHTS-06 | 请求用途未在 allowed_uses 中明确列出 | 阻断 |
| RIGHTS-07 | 请求地域不在许可地域中 | 阻断 |
| RIGHTS-08 | 请求操作未被 processing_scope 显式允许 | 阻断 |
| RIGHTS-09 | 存在无法机器解释的自由文本限制 | 转人工审核并阻断 |
| RIGHTS-10 | 缺授权依据、审核决定或资料版本范围 | 阻断 |

## 来源许可样例（第九批扩展）

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| RIGHTS-11 | 未知用途既写入 `allowed_uses` 又作为请求用途 | 阻断 |
| RIGHTS-12 | 任一已列用途没有对应 `processing_scope=true` | 阻断 |
| RIGHTS-13 | 任一处理标志为 true，但没有对应显式用途 | 阻断 |
| RIGHTS-14 | 用途或许可地域重复 | 阻断 |
| RIGHTS-15 | 缺少存储地域、分处理方形状错误或处理标志类型错误 | 阻断 |
| RIGHTS-16 | `effective_until <= effective_from` | 阻断 |
| RIGHTS-17 | 顶层状态不是 draft、运行时启用，或请求/审核状态类型异常 | 阻断，不抛出类型异常 |
| RIGHTS-18 | 权利主体、许可方、授权依据类型或资产版本字段类型/内容无效 | 阻断 |

| RIGHTS-19 | Python 候选规则与 Ajv 共用同一份合成授权候选记录 | 候选检查通过、Schema 结构通过；生产使用仍阻断 |

## JSON Schema 结构测试

- 车辆上下文：`docs/contracts/vehicle-applicability.schema.draft.json`
- 资料许可记录：`docs/contracts/source-rights.schema.draft.json`
- JSON Schema 版本：Draft 2020-12；两份 Schema 均设置 `x-contract-status=DRAFT`、`x-runtime-enabled=false`，实例字段也强制 `approval_status=draft`、`runtime_enabled=false`。
- 执行：`cd apps/client-web && npm test`（包含 `tests/contract-schema.test.mjs`）。

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| SCHEMA-01 | 现有未批准示例 | 结构通过，仍为 DRAFT/禁用 |
| SCHEMA-02 | 完整合成车辆字段与证据结构 | 结构通过；不代表真实实车适用 |
| SCHEMA-03 | 缺必填字段、未知字段或错误类型 | 拒绝 |
| SCHEMA-04 | 未知车辆证据状态或无效时间格式 | 拒绝 |
| SCHEMA-05 | 资料许可状态/用途不在枚举中 | 拒绝 |
| SCHEMA-06 | 许可日期无效或处理范围类型错误 | 拒绝 |
| SCHEMA-07 | 将 `runtime_enabled` 改为 true | 拒绝 |

| SCHEMA-08 | 审核状态非 approved，却声明 allowed_uses | 拒绝 |
| SCHEMA-09 | 审核状态非 approved，却启用处理范围 | 拒绝 |
| SCHEMA-10 | review.status=approved 但缺少审核角色、时间或决定引用 | 拒绝 |
| SCHEMA-11 | allowed_uses 与 processing_scope 不一致 | 拒绝 |

## JSON Schema 守卫扩展（第九批）

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| SCHEMA-12 | 添加未登记的 allowed-use 枚举或 processing_scope 字段 | Python Schema 守卫失败 |
| SCHEMA-13 | 弱化非 approved 审核状态门禁或 approved 审核时间格式 | Python Schema 守卫失败 |
| SCHEMA-14 | review.status=approved，但用途、许可地域或存储地域为空 | 拒绝 |
| SCHEMA-15 | review.status=approved，但权利主体、许可方、资产范围、内容版本或授权依据不完整 | 拒绝 |
| SCHEMA-16 | 共用的合成授权候选记录结构有效，但顶层仍为 draft/运行时禁用 | 结构通过；不构成真实授权 |

车辆 Schema 守卫还要求 `$defs.fieldEvidence.properties.field.enum` 与 `$defs.fieldConflict.properties.field.enum` 均与 Python 离线候选检查器的受控字段集合精确一致；删除或增加不一致字段应触发守卫失败。该守卫只保护 DRAFT 契约的一致性，不表示 Schema 已获批准。

## 来源权威元数据样例（2026-10-25）

契约：`docs/contracts/source-authority-contract-draft.md`（DRAFT）。共享夹具：
`docs/contracts/source-authority-candidate.synthetic.test.json`。校验入口为
`scripts/contract_draft_validation.py` 的 `assess_source_authority`；优先级方向
遵循 `docs/retrieval-truth-policy.md`：1 最强（OEM 手册）→ 5 最弱（社区）。

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| AUTH-01 | 完整合成候选：approved 审核 + source_ref + 受控分类依据 | 候选权威检查通过；生产使用仍阻断 |
| AUTH-02 | 审核状态为 not_recorded/pending_review/restricted/expired/revoked/rejected | `authority_review_blocks_classification:{status}` 阻断 |
| AUTH-03 | 审核状态不在受控词表 | `authority_review_status_invalid` 阻断 |
| AUTH-04 | approved 但缺审核角色、审核时间或决定引用 | 对应 `review_*_missing` / `reviewed_at_invalid` 阻断 |
| AUTH-05 | reviewed_at 在未来 | `reviewed_at_in_future` 阻断 |
| AUTH-06 | source_type 缺失或不在五类词表 | `source_type_missing` / `source_type_invalid` 阻断 |
| AUTH-07 | source_priority 缺失、非整数（含 bool）、越界 | `source_priority_missing` / `source_priority_invalid` 阻断 |
| AUTH-08 | source_priority 与 source_type 映射不一致（如 OEM 手册配 5） | `source_priority_direction_invalid` 阻断；方向由词表唯一决定 |
| AUTH-09 | 分类依据缺失、词表外或引用缺失 | 对应 `classification_basis_*` 阻断 |
| AUTH-10 | 非 approved 审核却预填 source_type/source_priority/分类依据 | `unapproved_review_must_not_*` 阻断 |
| AUTH-11 | demo 来源（document_registry/local-demo）无可追溯审核 | 保持未分类并阻断；不自动升级 demo 资料 |
| AUTH-12 | 顶层出现未知字段（如 auto_inferred_from_doc_type）或缺字段 | `unknown_record_field` / `contract_field_missing` 阻断 |
| AUTH-13 | contract_id/version 不符、顶层非 draft、运行时启用 | 对应身份/DRAFT/运行时阻断 |
| AUTH-14 | source_ref 非对象、字段未知、非文本或缺失 | 对应 `source_ref_*` 阻断 |
| AUTH-15 | 多个错误同时出现 | blocker 稳定排序并去重 |

## 来源权威 Schema 守卫（2026-10-25）

| 样例 | 输入变化 | 预期结果 |
|---|---|---|
| AUTG-01 | sourceTypeEnum 增删词表值 | Python Schema 守卫失败 |
| AUTG-02 | classificationBasisTypeEnum 增删词表值 | Python Schema 守卫失败 |
| AUTG-03 | 删除任一 source_type→source_priority if/then 门禁 | `authority_schema_guard_count_mismatch` |
| AUTG-04 | 弱化 approved 分支的审核证据约束 | `authority_schema_approved_review_evidence_missing:{field}` |
| AUTG-05 | 删除非 approved 禁止分类的门禁 | `authority_schema_nonapproved_classification_gate_missing` |
| AUTG-06 | 篡改 type→priority 常量对（如 OEM 手册→5） | `authority_schema_type_priority_guard_mismatch` |
| AUTG-07 | 未填充示例预填 source_type/source_priority | `authority_example_must_not_classify_source_type` / `authority_example_must_not_assign_priority` |
| AUTG-08 | authorityReviewStatus 词表与 rights 状态词表漂移 | `authority_schema_review_status_enum_mismatch` |

Schema：`docs/contracts/source-authority.schema.draft.json`（Draft 2020-12，
`x-contract-status=DRAFT`、`x-runtime-enabled=false`）。Ajv 跨引擎结构测试
尚未覆盖该契约；如需客户端侧结构验证，另行评审后扩展
`apps/client-web/tests/contract-schema.test.mjs`。

## 永久安全断言
即使合成样例通过候选字段/用途检查，工具也必须返回 `sample_only=true`、`production_use_allowed=false`。只有草案文档与样例，不会创建 API、授权记录或真实实车核验结论。此检查器不被运行时导入。
