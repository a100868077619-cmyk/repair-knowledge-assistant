# 客户端依赖锁文件离线修复与可复现验收第七批（2026-10-22）

## 1. 目标和安全边界

修复客户端 `package.json` 已声明 Ajv 测试依赖、但 `package-lock.json` 未同步的可复现性问题。

- 仓库：`/home/hj/projects/repair-knowledge-assistant`。
- 只改客户端锁文件及本仓库开发记录。
- 不联网、不访问外部 registry、不运行安装脚本。
- 不覆盖现有 `node_modules`，不清理 npm 缓存。
- 不修改中台，不接入 API/技术卡运行时，不访问真实 VIN、OSS、供应商、模型或业务服务。
- 不部署、不重启、不暂存、不提交、不推送。
- 既有工作区改动全部保留。

## 2. 锁文件修复

更新文件：`apps/client-web/package-lock.json`。

在临时副本中通过 `npm install --package-lock-only --offline --ignore-scripts --no-audit --no-fund` 生成锁文件，并比较原锁文件后确认：

- 根 `devDependencies` 与 `package.json` 一致，包含 `ajv@^8.17.1` 和 `ajv-formats@^3.0.1`。
- 新增 `ajv@8.20.0`、`ajv-formats@3.0.1`、`fast-deep-equal@3.1.3`、`fast-uri@3.1.2`、`json-schema-traverse@1.0.0`、`require-from-string@2.0.2` 六个包条目。
- 除锁文件根包条目的预期依赖声明更新外，所有既有非根包条目保持不变；没有移除包或更改现有依赖版本。
- 锁文件 SHA-256：`e0f2c073d28a4c009f9c6b551635a208a9d5f947ea86aa00b2722b34dfc08835`。

## 3. 可复现安装和测试

在临时隔离仓库中复制客户端源代码、测试、锁文件及所需 DRAFT Schema/示例，然后执行：

- `npm ci --offline --ignore-scripts --no-audit --no-fund`：通过，安装 40 个包。
- 隔离副本完整客户端测试：**12/12 通过**。
- 隔离副本 Vite 生产构建：**通过，44 modules transformed**。
- Ajv Draft 2020-12 校验器在隔离安装中的解析和初始化：通过。

工作区最终回归：

- `npm ls --package-lock-only --depth=0`：通过，无 UNMET DEPENDENCY。
- 客户端完整测试：**12/12 通过**。
- Vite 生产构建：**通过，44 modules transformed**。
- Python 离线契约测试：**28/28 通过**。
- 相关技术卡后端回归：**52/52 通过**。
- Python `py_compile`：通过。
- 两份 JSON Schema 语法和 `scripts/contract_draft_validation.py`：通过。
- API 运行时隔离检查：通过，草案校验器/Schema 没有被 API 源码引用。
- `git diff --check`：通过。

## 4. 结果解释

现在锁文件、清单和离线缓存能够支持可复现的客户端测试安装。隔离验证禁用了安装脚本且未访问网络；不代表生产部署或真实资料授权已经验收。测试只验证现有客户端和离线候选契约逻辑，不代表真实车辆适用性或资料使用权成立。

## 5. Git 状态与剩余阻塞

- 分支：`main`；HEAD：`8bb95e6`。
- 相对 `origin/main`：本地领先 25 个提交、落后 0 个。
- 本轮仅更新客户端锁文件及开发记录；未暂存、提交或推送。
- 正式车辆数据契约、VIN 处理边界、真实资料授权依据、隐私/安全与法务审批、获准非生产样本仍为 BLOCKED。

## 6. 下一步

先继续离线核对车辆适用性 Schema 与 Python 候选规则的跨字段一致性并补充合成边界测试；同时等待车辆域/中台、隐私/安全、资料负责人、权利人/供应商和法务的正式决策。只有正式契约及获准非生产样本齐备后，才另行评审接口融合和运行时授权门禁。
