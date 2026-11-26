# 来源元数据类型、版本漂移与时间边界第十二批（2026-10-23）

## 1. 范围与保护边界

本批继续在 /home/hj/projects/repair-knowledge-assistant 内进行合成数据离线开发。启动时分支 main、HEAD 8bb95e60f02bcdc217beb335855826db315ee35e，相对 origin/main 领先 25、落后 0；工作区 44 条状态项，已暂存 0 个。本批保留全部既有工作区状态，不清理、不暂存、不提交、不推送。

正式决策登记 V-01 至 V-04、R-01 至 R-04、I-01 仍全部 BLOCKED。没有真实 VIN、外部数据源、供应商、OSS、模型或中台运行时调用。

## 2. 测试先红后绿

先增加 Python 与 Ajv 回归，再执行测试：
- Python 定向契约套件先出现 4 个失败：数字 source_system、数组 source_record_id、布尔 source_version 被接受；不带时区的时间戳被 Python 当作 UTC 接受。
- Ajv 定向套件先出现 1 个失败：只含空白的 source_version 被 schema 接受。

修复后：
- Python 离线契约测试 **66/66 通过**。
- Ajv Schema 定向测试 **11/11 通过**。
- Schema guard 检测来源元数据约束和 date-time 格式漂移。

## 3. 实际修改

### scripts/contract_draft_validation.py

- 来源字段 source_system、source_record_id、source_version 必须是非空文本；缺失、null 或空白文本保留 source-missing blocker，非文本类型产生独立的离线 source-invalid blocker。
- 不再把无时区时间戳自动解释为 UTC；无时区值现在按非法时间戳阻断，与 Schema 的 date-time 格式边界一致。
- 不改动已存在的 provisional 时间比较行为：observed_at 等于 as_of 不属于未来；valid_until 等于 as_of 按已过期阻断。该行为是当前候选检查器逻辑，不是已签署的新鲜度 SLA。

### docs/contracts/vehicle-applicability.schema.draft.json

- source_system、source_record_id、source_version 继续要求字符串和最小长度，并增加非空白字符 pattern，拒绝只包含空白的值。
- observed_at、valid_until 保持 date-time 格式要求。

### 测试

- scripts/tests/test_contract_draft_validation.py 新增来源元数据缺失/错误类型、目录版本证据漂移、source_version 未决比较边界、as_of 时间边界、无时区时间戳和 Schema guard 漂移测试。
- apps/client-web/tests/contract-schema.test.mjs 新增 Ajv 来源元数据类型/空白/版本形状以及无时区时间戳诊断路径测试。

## 4. 版本策略的明确边界

catalog.version 变化而 catalog_version 字段证据未同步时，Python 会通过现有字段值一致性规则阻断候选。source_version 是每条证据的来源版本元数据；目前没有获批规则说明它必须等于 catalog.version，或所有不同来源的 source_version 必须一致。因此非空 source_version 的版本差异仅作为待决策场景覆盖，不自行添加跨来源比较规则。即使候选完整性检查通过，production_use_allowed 仍为 false，正式运行时仍未授权。

## 5. 验证

- Python 离线契约测试：66/66 通过。
- Ajv Schema 定向测试：11/11 通过。
- 客户端完整测试：18/18 通过。
- 技术卡及原件读取后端回归：38/38 通过。
- API 查询后端回归：103/103 通过。
- Vite 构建：44 modules transformed，构建通过。
- npm ls --package-lock-only --depth=0：通过。
- Schema guard、Python 编译、docs/contracts 下 6 份 JSON 语法、运行时隔离、9 个本批修改文件无尾随空白、git diff --check：全部通过。
- 本批不触碰生产 API、中台仓库、真实 VIN、外部服务或部署环境。

## 6. 最终工作区状态

最终分支 main，HEAD 仍为 8bb95e6；相对 origin/main 领先 25、落后 0。最终 Git 状态 45 条，已暂存文件 0 个。本批没有提交或推送，且保留了所有先前修改和未跟踪文件。

## 7. 仍然 BLOCKED

真实来源身份和许可范围、来源版本兼容策略、跨来源版本优先级、证据新鲜度 SLA、字段冲突策略、正式错误码/HTTP 映射/重试行为、VIN 数据流、资料权利链及法务/隐私/安全批准均保持 BLOCKED。当前离线 blocker 不是正式 API 错误码。

