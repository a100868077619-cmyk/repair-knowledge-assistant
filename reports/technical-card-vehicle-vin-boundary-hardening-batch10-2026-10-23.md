# 车辆契约与 VIN 边界跨引擎加固第十批（2026-10-23）

## 1. 范围与基线

本批依照 `NEXT_STEPS.md`，在车辆域/中台与隐私/安全负责人尚未提供正式书面决策时，继续仅用合成数据推进车辆身份契约和 VIN 处理边界的离线回归。仓库为 `/home/hj/projects/repair-knowledge-assistant`，分支 `main`，基线 HEAD `8bb95e6`，相对 `origin/main` 领先 25、落后 0。开始前工作区有 42 条状态项、0 个已暂存文件；本批保留既有修改，不清理、不暂存、不提交、不推送。

## 2. 测试先红后绿与发现

先新增回归测试，再修复。旧逻辑下：
- Python 离线候选规则对顶层 DRAFT/运行时标记、VIN 处理对象、原始 VIN 标志和未知顶层字段没有完整约束；初始新增测试中 4 项失败。随后补充 contract identity/version 一致性回归，旧逻辑也未阻断错误 `contract_id`。
- Ajv Schema 允许只提供 `decoder_system` 或只提供 `decode_reference`；新增的解码来源配对测试失败。
- 这说明结构通过不能替代候选语义检查，且 Python 与 Schema 对 VIN 来源可追溯性有一致性缺口。

## 3. 实际修改

### 共用合成车辆候选

新增 `docs/contracts/vehicle-applicability-candidate.synthetic.test.json`。Python 和客户端 Ajv 测试都从此文件加载基线，不再分别维护两份车辆身份样例。夹具中的车辆、目录、证据和引用全部是合成标识，不包含真实 VIN 或真实来源。

### Python 离线候选校验器

修改 `scripts/contract_draft_validation.py`：
- 强制候选记录仍为 `approval_status=draft` 且 `runtime_enabled=false`。
- 校验 `contract_id` 与 `draft-x.y` 版本格式；检查已知顶层字段和必需顶层结构，未知顶层字段阻断。
- 要求 `vin_handling` 为对象且包含所有定义字段。
- `raw_vin_in_knowledge_service` 不是严格布尔 `false` 时阻断。
- 未知 VIN 处理字段阻断；解码系统与解码引用必须同时为空或同时为有效非空字符串。
- 所有结果仍明确返回 `production_use_allowed=false`。

### JSON Schema 与守卫

修改 `docs/contracts/vehicle-applicability.schema.draft.json`：
- 增加双向条件约束：出现非空 `decoder_system` 时必须提供非空 `decode_reference`，反之亦然。
- 既有 `raw_vin_in_knowledge_service=false` 与 `additionalProperties=false` 继续保护 DRAFT 边界。

修改 Schema 守卫 `scripts/contract_draft_validation.py`，确保移除 VIN 禁止规则、删除配对门禁或弱化配对要求都会失败。

### 跨引擎测试与决策输入矩阵

- 修改 `scripts/tests/test_contract_draft_validation.py`，共用车辆夹具，并覆盖缺字段、缺证据、证据过期、值不匹配、冲突、未知字段、原始 VIN、DRAFT/运行时标记和解码来源不完整等场景。
- 修改 `apps/client-web/tests/contract-schema.test.mjs`，共用相同夹具，验证 Schema 对结构错误的拒绝；并明确 Schema 对过期、冲突和缺证据只做结构校验，语义阻断由 Python 完成。
- 修改 `docs/contracts/offline-contract-test-matrix.md`，增加 VEH-17 至 VEH-27 跨引擎结果矩阵。
- 新增 `docs/contracts/vehicle-vin-decision-input-matrix.md`，登记可信来源、字段字典、目录版本、证据新鲜度、冲突、VIN 数据流、解码责任、错误契约、隐私安全和审批记录所需输入。所有责任方决策继续标记 BLOCKED，未擅自填入供应商、阈值或正式错误码。

## 4. 验证结果

- Python 离线契约测试：**55/55 通过**。
- 客户端完整测试：**17/17 通过**；其中车辆/来源 Schema 定向测试 10 项通过。
- 技术卡与原件读取后端回归：**38/38 通过**。
- API 查询后端测试：**103/103 通过**。
- Vite 生产构建：**44 modules transformed，构建通过**。
- `scripts/contract_draft_validation.py`：通过。
- Python `py_compile` 与车辆 Schema/共享夹具 JSON 语法检查：通过。
- `npm ls --package-lock-only --depth=0`：通过。
- API 运行时隔离检查：通过；候选检查器与 DRAFT Schema 未被 API 源码引用。
- 本批目标代码文件尾随空白检查：通过。
- `git diff --check`：通过。

## 5. 未解决事项

可信来源、正式字段定义、目录版本策略、证据新鲜度 SLA、冲突优先级、正式错误/HTTP 契约、VIN 解码主体、数据处理地区、保留/删除和法务/隐私/安全批准仍 **BLOCKED**。当前解码器与引用配对规则是 DRAFT 候选约束，不是已批准业务契约。

本批仅在知识助手仓库修改离线契约、测试和文档。没有修改中台、没有导入 API/运行时、没有读取或处理真实 VIN、没有调用供应商/OSS/外部模型，没有部署、重启、暂存、提交或推送。
