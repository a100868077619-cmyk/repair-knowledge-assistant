# 车辆候选失败语义与离线诊断稳定性第十一批（2026-10-23）

## 1. 范围与边界

本批在知识助手仓库 /home/hj/projects/repair-knowledge-assistant 继续车辆候选契约的合成数据离线验证。检查 docs/contracts/contract-decision-register.md：V-01 至 V-04、R-01 至 R-04、I-01 仍全部 BLOCKED；未发现可解锁正式契约/运行时融合的签署证据。

基线 HEAD 为 8bb95e60f02bcdc217beb335855826db315ee35e，分支 main，相对 origin/main 领先 25、落后 0。开始时工作区 43 条状态项、0 个已暂存文件。本批保留所有既有改动，不清理、不暂存、不提交、不推送。

## 2. 测试先红后绿

新增回归后，Python 离线测试先出现 4 项失败，确认：
- Schema 守卫未检测车辆证据状态枚举漂移。
- 多问题并发时阻断列表未按稳定顺序排列。
- conflict 证据状态只返回泛化的未核验原因。
- 未登记的证据状态同样只返回泛化原因。

修复后，Python 离线契约测试 60/60 通过；客户端 Schema 定向测试 10/10 通过。

## 3. 实际修改

### Python 离线候选检查器

修改 scripts/contract_draft_validation.py：
- 新增受控证据状态集合，并由 Schema 守卫精确核对 JSON Schema 状态枚举。
- 对未知状态返回 field_evidence_status_unknown:{field}；对显式 conflict 状态返回 field_evidence_conflict:{field}；其他已知但未核验状态继续阻断。
- 将离线阻断标识按稳定字典序排序并去重，避免集合迭代或多错误叠加造成输出顺序漂移。
- 对 VIN 处理字段缺失的报告顺序使用排序集合。

这些标识是候选校验器内部的临时诊断标识，不是已批准的 API 错误码，不定义 HTTP 状态、重试语义或用户文案。

### 合成失败场景与跨引擎边界

修改 scripts/tests/test_contract_draft_validation.py：
- 覆盖来源不可用时缺少必需字段证据：保持 field_evidence_missing:{field}，不合成或补写证据，候选完成与生产使用均为 false。
- 覆盖未知证据状态、字段证据状态为 conflict、多个错误同时发生时的稳定且唯一诊断列表。
- 覆盖 Schema 证据状态枚举漂移的守卫。

修改 apps/client-web/tests/contract-schema.test.mjs：明确检查 Ajv 对未知证据状态与非法时间戳返回稳定的 instancePath 和 keyword。Ajv 的结构诊断与 Python 的语义阻断码是不同层次，不伪装成一套已批准的跨系统错误协议。

修改 docs/contracts/offline-contract-test-matrix.md：新增 VEH-28 至 VEH-31，记录来源不可用/缺证据、未知状态、字段冲突状态和复合失败排序。

修改 docs/contracts/vehicle-vin-decision-input-matrix.md：增加临时离线诊断映射说明，明确当前来源不可用按“必需证据缺失”失败关闭，不擅自添加正式 source-unavailable API 状态或 HTTP 映射。

## 4. 验证结果

- Python 离线契约测试：60/60 通过。
- 客户端完整测试：17/17 通过。
- 技术卡与原件读取后端回归：38/38 通过。
- API 查询后端回归：103/103 通过。
- Vite 构建：44 modules transformed，构建通过。
- npm ls --package-lock-only --depth=0：通过。
- 草案 Schema 守卫、Python 编译、docs/contracts 下全部 6 份 JSON 语法、API 运行时隔离、8 个本批修改文件无尾随空白及 git diff --check：全部通过。

## 5. 未解决事项

真实可信来源、字段字典、目录版本/兼容策略、证据新鲜度 SLA、字段冲突优先级、来源不可用状态机、正式错误码、HTTP 映射、重试语义、VIN 解码主体、隐私/安全/法务批准仍 BLOCKED。

在责任方提供书面依据前，来源不可用只按必需证据缺失阻断；不能从离线 blocker 字符串推导正式 API 契约。

本批仅使用合成数据；未改中台、未接入 API/运行时、未处理真实 VIN、未调用外部服务，未部署或重启服务，未暂存、提交或推送。

## 6. 最终工作区状态

最终分支仍为 main，HEAD 仍为 8bb95e6；相对 origin/main 领先 25、落后 0。最终 Git 状态 44 条，已暂存文件 0 个。该状态包含本批之前已存在的改动；本批未清理或重新归类既有文件。
