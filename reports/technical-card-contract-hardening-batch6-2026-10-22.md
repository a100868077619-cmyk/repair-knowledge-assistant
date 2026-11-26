# 来源许可 Schema 失败关闭加固第六批（2026-10-22）

## 1. 范围与边界

在真实车辆数据契约、来源授权依据、隐私/安全和法务审批仍不可用的情况下，继续对契约草案进行离线结构加固与合成测试。

- 仓库：`/home/hj/projects/repair-knowledge-assistant`。
- 仅修改知识助手侧离线 Schema、测试、说明和交接记录；未访问或修改中台仓库。
- 不访问真实 VIN、OSS、供应商、外部模型或业务 API。
- 不接入 API/技术卡运行时，不部署、不重启服务、不提交、不推送。
- 不更新 `package-lock.json`，不联网安装依赖。
- 所有通过样例均为合成数据；Schema 仍为 DRAFT，`runtime_enabled=false`。

## 2. 本批实现

### 来源许可 Schema 跨字段门禁

文件：`docs/contracts/source-rights.schema.draft.json`

1. `review.status=approved` 时，要求存在非空 `reviewer_role`、合法 `reviewed_at` 和非空 `decision_reference`。
2. 当审核状态不是 `approved` 时，`allowed_uses` 必须为空，任何处理范围开关不得为 `true`。
3. 对 `original_page_display`、`customer_facing_display`、`external_sharing`、`download`、`model_processing`、`derived_content` 和 `resale` 七类用途，Schema 强制 `allowed_uses` 与 `processing_scope` 双向匹配。
4. 根级 `approval_status=draft` 与 `runtime_enabled=false` 仍为常量约束；审核字段即使为合成 `approved`，也不会使契约获批或启用运行时。

### 自动化测试与守卫

- `apps/client-web/tests/contract-schema.test.mjs`：加入待审状态却声明允许用途、待审状态开启处理范围、缺失审核证据、用途与处理范围不一致等拒绝样例。
- `scripts/contract_draft_validation.py`：增加对关键状态门禁、审核证据要求及 7 组用途/范围双向约束的结构守卫。
- `scripts/tests/test_contract_draft_validation.py`：新增对 Schema 关键门禁被移除的回归测试。
- `docs/contracts/offline-contract-test-matrix.md`：登记新增的纯合成测试场景。

## 3. 当前验证

- Python 离线契约测试：**28/28 通过**。
- 独立 JSON Schema/Ajv 测试：**5/5 通过**（5 个测试组，包含新增拒绝断言）。
- 完整客户端测试：**12/12 通过**。
- Vite 生产构建：**通过**（44 modules transformed）。
- 相关技术卡后端回归：**52/52 通过**。
- Python `py_compile`、两份 Schema 的 JSON 语法、`scripts/contract_draft_validation.py`、API 运行时隔离检查、`git diff --check` 和本批文件尾随空白检查：**全部通过**。
- 未运行全新环境 `npm ci`：锁文件不一致且本批未获准更新锁文件，因此安装可复现性仍为 BLOCKED。

## 4. 发现但未擅自修复的依赖复现问题

只读检查发现：

- `apps/client-web/package.json` 声明 `ajv@^8.17.1`、`ajv-formats@^3.0.1`。
- `apps/client-web/package-lock.json` 根 `devDependencies` 与锁定包没有对应条目。
- `npm ls --package-lock-only --depth=0` 报告两个 `UNMET DEPENDENCY`。

当前电脑测试能解析系统目录中的 Ajv，但这不能证明干净环境通过 `npm ci` 可复现。本批依照“先只读核查，不联网安装、不更新锁文件”的限制，没有更改锁文件或安装依赖。后续需要限定授权的离线锁文件同步，或者调整测试依赖方案，并用干净安装验证。不能把当前电脑的测试通过夸大为可移植安装已通过。

## 5. 仍然 BLOCKED

- 正式车辆数据源、字段字典、目录版本、证据时效/冲突策略和错误契约。
- VIN 处理、日志、保留、访问与删除边界。
- 真实资料来源、许可合同、版本范围、用途、地域、分处理方、有效期及删除/返还义务。
- 相关责任人对正式契约和非生产测试样本的书面批准。
- 客户端 Ajv 依赖锁文件同步及干净环境安装验证。

## 6. Git 状态

- 分支：`main`；HEAD：`8bb95e6`。
- 与 `origin/main` 比较：本地领先 25 个提交，落后 0 个。
- 工作区原本已有大量未提交改动；本批保留全部改动，没有暂存、提交或推送。
- `apps/client-web/package-lock.json` 未修改；锁文件复现问题保持显式 BLOCKED。

本批没有把候选规则提升为正式法律/业务规则；新增约束只为 DRAFT 样例提供保守失败关闭的结构门禁，最终语义仍需责任方审核。
