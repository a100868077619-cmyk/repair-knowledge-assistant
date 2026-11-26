# Next Steps

## 独立租户第三阶段收尾（2026-11-26）

知识库侧本地隔离验收已完成（后端 305/305、客户端 31/31、浏览器竖屏端到端通过），报告 `reports/proactive-knowledge-phase-3-final.md`。当前优先顺序：

1. 与中台评审独立租户网关接口（断言字段/签名 + 独立渠道逐来源许可判定）——两项实物到位前，独立租户生产开放保持 503 阻断，不得以演示模式替代。
2. 独立端技术卡切到 source-candidates + authorized-content 允许清单全流程（代码位 `_tenant_workspace_card`，现为演示直连管道）。
3. 用获授权真实许可替换 `DEMO_LICENSES`、删除 `DEMO_DIRECTORY` 测试资产；上传资料租户化单独立项。
4. 补浏览器旅程用例（同款 A→B→A 恢复、交接后接手人重新取得原页授权）；诊断样本待中台 investigations 渠道开放。
5. 独立推进检索基准六项（来源权威元数据契约 → 真实授权资料 → 解除 F10/EPB-C1/R1/G104 BLOCKED），与本阶段解耦。

## 舰队弃用封存（2026-11-17）

智谱开发舰队已弃用封存（登记见 `PROJECT_HANDOFF.md` 同日节与 `docs/design/dev-fleet-orchestration-handoff.md` §0）；不要再按 S5 恢复触发条件续接舰队工作，重启须全新提案。原遗留 worktree `repair-knowledge-assistant-fleet-adapter-offline` 的未提交内容已于同日按业务负责人裁定丢弃（worktree 移除、分支删除），弃用收口无未决项。

## 当前优先任务：来源权威元数据证据链（2026-10-24）

已完成：候选检索清单 6 项、优先级阈值语义改为 `max_source_priority`（1 最强、5 最弱），旧 `source_priority_min` 显式拒绝；新增检索意图一致性 bonus，使专用 `b48-fault-codes` chunk 排在一般维修手册中的 P0171 smoke 片段之前。回归测试修改前失败、修改后通过。`scripts/tests` 为 78/78，检索器测试为 24/24；独立 acceptance gate 为 1/1 失败，因为本地基准仍 0/6。`document_registry.jsonl` 的 67 条记录和 `raw-docs/index.jsonl` 的 307 条记录均没有可追溯来源类型/优先级/许可权利字段，也没有匹配本地 BMW demo 的记录；因此来源优先级仍 BLOCKED，不能靠猜测补齐。

### 下一步严格顺序

1. 为 `source_type`/`source_priority` 建立单独、可审计的来源权威元数据契约草案和离线校验；明确分类依据、审核人/决策引用、优先级 1–5 的方向，以及缺失/无效时 fail-closed。该草案不得把本地 demo 资料自动升级为已验证或已授权来源。
2. 在得到资料责任人/权利责任人的可追溯证据后，才为具体来源登记 `source_type`/`source_priority`；不能从 `doc_type`、`review_status`、文件名、URI 或内容推断 OEM 权威。
3. F10、EPB-C1、R1、G104 需要获授权、可追溯且车型适用性明确的电路资料。资料缺失时继续 BLOCKED，不生成替代维修内容。
4. 重新运行检索基准、`scripts/tests`、检索器测试、独立 acceptance gate 及 `git diff --check`，更新验收报告和本文件。保持不提交、不推送、不部署。

## 语义完整但嵌套结构非法的跨引擎边界第十四批（2026-10-23）

第十四批用同一份合成车辆候选，只添加 `vehicle.unreviewed_override = true`。基线 Python `assess_vehicle_context` 返回 `candidate_identity_complete=True`、`blockers=[]`，但 Ajv 对同一候选在 `/vehicle` 因 `additionalProperties` 拒绝。Python 仍返回 `production_use_allowed=False`。这明确了语义完整度不等于 Schema 合法性；已将 Python 函数说明改为明确声明“不是 JSON Schema validator”，不改变返回值或业务规则。Python 套件 70/70、Ajv 定向测试 14/14、客户端完整测试 21/21、技术卡/原件读取后端 38/38、API 查询后端 103/103 均通过；Vite 构建、锁文件、Schema 守卫、6 份契约 JSON、编译、运行时隔离和 Git 差异检查通过。详见 `reports/technical-card-semantic-vs-schema-boundary-batch14-2026-10-23.md`。

契约验收必须分别检查 Python 候选语义与 Ajv 结构结果；任何单层通过都不能覆盖另一层失败。没有新增正式错误码、HTTP 映射、重试策略或运行时融合。V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。

## 第十四批当时的下一步（历史记录）

1. 继续只用合成数据核对 Schema 守卫与实际 Schema 的嵌套约束是否一致，重点检查 required、additionalProperties、items/ref 的漂移；只修复有测试证据的缺口。
2. 复核离线矩阵、候选检查器说明和调用边界，不允许将 `candidate_identity_complete` 解释为完整契约验证结果；不引入正式错误码、HTTP 或重试政策。
3. 只有可信来源、字段定义、目录/来源版本政策、新鲜度/冲突规则、VIN 数据流、资料权利链与正式错误契约获得书面批准并有获准非生产样本后，才评审中台融合与运行时门禁；此前不改中台、不外呼、不部署。

## 嵌套结构、数组元素与跨引擎职责边界第十三批（2026-10-23）

第十三批继续只用合成数据。先添加 Schema 守卫漂移测试，原实现对 catalog 必需字段、vehicle.options 元素类型、field_evidence 元素引用的 3 项变异均未报警；补齐守卫后通过。Python 离线契约测试 69/69、Ajv 定向测试 13/13、客户端完整测试 20/20、技术卡/原件读取后端 38/38、API 查询后端 103/103 均通过。Vite 44 modules 构建、依赖锁文件、Schema 守卫、6 份契约 JSON、Python 编译、运行时隔离、无尾随空白及 git diff --check 均通过。职责明确：Ajv 管结构/类型/格式，Python 管候选语义和证据一致性；两层诊断不合并为正式错误协议，Python 候选通过不能替代 Schema 验证。详见 `reports/technical-card-nested-structure-cross-engine-batch13-2026-10-23.md`。

当前仍不改变来源版本比较政策、正式错误码、HTTP 映射或重试语义；V-01 至 V-04、R-01 至 R-04、I-01 均 BLOCKED。生产使用仍禁止。

## 当前下一步（严格顺序）

1. 用合成数据继续核验 Schema 守卫覆盖面与 Python 候选语义边界，特别是 schema-invalid 但语义检查看似完整的候选，确保文档不会把语义通过当成结构通过。
2. 复核 Python/Ajv 的诊断顺序、路径、关键字和 blocker 稳定性；不把不同层次强行合并为正式协议。
3. 只有正式来源、字段定义、版本策略、新鲜度/冲突规则、VIN 数据流、资料权利链和正式错误契约获得书面批准且获准非生产样本到位后，才评审中台融合与运行时门禁。此前不改中台、不外呼、不部署。

## 来源元数据类型、版本漂移与时间边界第十二批（2026-10-23）

第十二批测试先红后绿修复了来源元数据类型与时间戳格式边界。Python 现在要求 source_system、source_record_id、source_version 为非空文本；数字、布尔值、数组等错误类型不会再因“truthy”而被接受。JSON Schema 对三项来源元数据增加非空白字符约束。Python 不再把无时区时间戳默认为 UTC，与 Ajv 的 date-time 格式边界保持一致。最终验证：Python 离线契约测试 66/66、客户端完整测试 18/18、Ajv 定向测试 11/11、技术卡/原件读取后端 38/38、API 查询后端 103/103；Vite 44 modules 构建、锁文件、Schema guard、6 份契约 JSON、运行时隔离、尾随空白和 git diff --check 均通过。详情见 reports/technical-card-source-metadata-time-boundary-batch12-2026-10-23.md。

版本边界：catalog.version 变化但 catalog_version 证据仍为旧值时，候选检查阻断；source_version 的跨记录/跨 catalog 比较规则尚无批准依据，因此不擅自设定一致性政策。候选完整不等于生产授权。V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。

## 当前下一步（严格顺序）

1. 继续只用合成数据覆盖缺失/错误类型、时间戳格式和边界、catalog_version 证据一致性及来源版本变化；source_version 跨来源比较政策保持 BLOCKED，不推导正式错误码或 HTTP 行为。
2. 继续核验 Python/Ajv 在结构错误与语义阻断之间的职责边界；不把不同层次的诊断字符串强行合并为正式协议。
3. 只有责任方书面确认可信来源、版本兼容策略、字段定义、新鲜度/冲突规则、VIN 数据流、资料权利链及正式错误契约，并提供获准非生产样本后，才评审中台接口融合与运行时门禁。此前不改中台、不外呼、不部署、不启用生产授权。

## 车辆候选失败语义与离线诊断稳定性第十一批（2026-10-23）

第十一批通过测试先红后绿修复了离线候选诊断的稳定性问题。Python 现在为未知证据状态返回 field_evidence_status_unknown:{field}，为显式字段冲突状态返回 field_evidence_conflict:{field}，并对阻断列表稳定排序、去重；Schema 守卫会检测车辆证据状态枚举漂移。来源不可用目前保守映射为必需字段证据缺失 field_evidence_missing:{field}，不伪造证据、不静默回退。Python 测试 60/60、客户端完整测试 17/17、技术卡/原件读取后端 38/38、Vite 构建 44 modules、锁文件检查均通过；API 查询回归和最终收尾结果见第十一批报告：reports/technical-card-vehicle-failure-semantics-batch11-2026-10-23.md。

以上是离线候选诊断标识，不是已批准 API 错误码或 HTTP 映射。V-01 至 V-04、R-01 至 R-04、I-01 仍 BLOCKED。

## 当前下一步（严格顺序）

1. 保持正式车辆来源、字段语义、目录版本、有效期/冲突策略、VIN 数据流、资料权利链与正式错误契约为 BLOCKED，直至责任方提供可追溯书面依据。
2. 在没有正式依据时，继续只用合成数据覆盖来源版本漂移、缺失/非法来源元数据、空值/错误类型、时间边界及 Ajv/Python 诊断一致性；不自行定义 HTTP 状态、重试策略或正式业务错误码。
3. 只有正式契约与获准非生产样本齐备后，才单独评审知识助手与中台接口融合和运行时门禁；此前不改中台、不外呼、不部署、不启用生产授权。

## 车辆契约与 VIN 边界跨引擎加固第十批（2026-10-23）

第十批完成车辆候选契约与 VIN 边界的离线加固。新增共享合成车辆候选文件 `docs/contracts/vehicle-applicability-candidate.synthetic.test.json`，Python 与 Ajv 共用同一夹具；Python 现在校验 contract_id 与 draft 版本格式，阻断非 DRAFT/运行时启用、未知顶层字段、缺少 VIN 处理结构、原始 VIN 进入知识服务，以及解码系统/引用不成对。JSON Schema 增加双向解码来源配对约束，Python Schema 守卫检查原始 VIN 禁止规则和配对门禁。Python 测试 **55/55**、客户端完整测试 **17/17**、技术卡/原件读取后端 **38/38**、API 查询后端 **103/103**、Vite 构建 44 modules、草案守卫和锁文件检查均通过。详见 `reports/technical-card-vehicle-vin-boundary-hardening-batch10-2026-10-23.md`。

决策输入矩阵：`docs/contracts/vehicle-vin-decision-input-matrix.md`。车辆可信来源、字段字典、目录版本、有效期 SLA、冲突规则、正式错误契约、VIN 数据流与解码责任、隐私/安全/法务审批均保持 **BLOCKED**。测试通过不代表真实车辆已核验或生产授权可用。

## 当前下一步（严格顺序）

1. 将决策输入矩阵交由车辆域/中台负责人及隐私/安全负责人书面确认；同时由资料负责人、采购、权利人/供应商和法务核验资料权利链及授权范围。
2. 责任方未提供资料时，继续仅用合成数据扩展跨引擎缺失/冲突/过期/未知字段和错误契约测试，不推测正式来源、有效期阈值或 HTTP 错误映射。
3. 只有正式契约和获准的非生产样本齐备后，才单独评审知识助手与中台的接口融合和运行时授权门禁。此前不改中台、不外呼、不部署、不启用生产授权。

## 来源授权跨字段一致性加固第九批（2026-10-23）

第九批已完成：修复 Python 候选规则与来源授权 DRAFT Schema 的一致性缺口，并让 Python/Ajv 共用同一份合成候选记录。Python 离线测试 **49/49**、客户端测试 **13/13**、Schema 定向测试 **6/6**、技术卡/原件读取后端 **38/38**、API 查询后端 **103/103**、Vite 构建 **44 modules**、编译/Schema 语法/草案守卫/锁文件/运行时隔离/`git diff --check` 均通过。详见 `reports/technical-card-source-rights-hardening-batch9-2026-10-23.md`。

## 当前下一步（严格顺序）

1. 车辆域/中台负责人书面确认可信车辆来源、字段定义、目录版本、证据有效期/冲突规则和错误契约；隐私/安全负责人确认 VIN 处理边界。
2. 资料负责人、采购、权利人/供应商提供受控授权依据及允许用途、许可地域、存储地域、分处理方、有效期和限制条件。
3. 法务核验权利链、签署权限、合同版本与生效范围、用途、地域、分处理方及删除/返还义务；隐私/安全负责人核验实际数据处理路径。
4. 正式契约和获准非生产样本齐备后，再评审知识助手与中台的接口融合及运行时授权门禁。在此之前不改中台、不外呼、不部署，不将合成测试结果视为真实业务授权。
5. 若责任方暂时无法提供资料，继续只用合成数据完善跨引擎契约回归、缺失/冲突/过期/未知字段样例和决策输入清单；不得将离线测试通过解释为真实业务授权或实车核验。

## 车辆适用性证据一致性加固第八批（2026-10-22，历史记录）

第八批补齐车辆适用性离线候选检查的跨字段盲区：所有提供的字段证据都必须受控、唯一、状态为 `verified`、值与上下文一致且来源/有效期有效；未知证据字段阻断；每个已填的发动机/动力总成标识都必须有独立证据。Python 守卫现在精确比较 Schema 的证据字段和冲突字段枚举。Python 契约测试 **35/35**、客户端测试 **12/12**、Vite 构建 **44 modules**、技术卡后端回归 **52/52**、草案守卫、编译、Schema 语法、运行时隔离和 `git diff --check` 通过。报告：`reports/technical-card-vehicle-evidence-hardening-batch8-2026-10-22.md`。

第八批当时记录的下一步顺序（第九批已完成第 1 项）：
1. 已由第九批完成来源授权 DRAFT Schema 与 Python 候选规则的跨字段一致性检查和合成失败关闭测试。
2. 车辆域/中台负责人书面确认可信来源、字段定义、目录版本、证据有效期/冲突规则和错误契约；隐私/安全负责人确认 VIN 处理边界。
3. 资料负责人、采购、权利人/供应商提供受控授权依据；法务核验权利链、有效期、用途、地域、分处理方及删除/返还义务。
4. 正式契约与获准非生产样本齐备后，再评审接口融合与运行时授权门禁。在此之前不改中台、不外呼、不部署。






## WebCodex Entry (2026-10-22)

Connection verified against the real checkout. Select
`agent:wsl-hj-knowledge:repair-knowledge-assistant` on Runner `wsl-hj-knowledge`.
Keep the source computer (`192.168.31.68`), its Ubuntu environment and the
existing WebCodex Server computer (`192.168.31.75`) running. Recheck LAN addresses
and `webcodex-runner-knowledge-assistant.service` if disconnected. Detailed
connection and credential locations are in `PROJECT_HANDOFF.md`; credentials
remain outside the repository. Continue the knowledge-side follow-up below.

## Scope Before Choosing Next Work (2026-10-09)

This repository supplies the knowledge/evidence capability embedded in
`repair-ai-middle-platform`. Business pages and knowledge-entry/asset integration
belong in `/home/hj/work/repair-ai-middle-platform`; catalogs, parsing, retrieval,
evidence API, and source-reader work belong here. Read the parent repository's
current startup documents and Git diff before taking a middle-platform task.
The standalone-client milestones below do not authorize replacing the parent's
internal knowledge entry or supersede its current sprint. See `AGENTS.md` and
`PROJECT_HANDOFF.md` for the confirmed repository boundary.

## Current Knowledge-Side Follow-Up (2026-10-18)

Repository/source recheck completed; original-index failure handling is now
implemented and locally verified. Missing, unreadable or damaged indexes must
remain `error`/HTTP 500 rather than a false `missing`; valid no-match results
remain `missing`. Preserve the tests in `test_raw_docs.py` and
`test_technical_card.py`, including recovery without restart, strict vehicle
scope and retention of independently available source citations.

The old sync/parse-latest/tasks endpoint smoke tests were found to call real
cloud operations during regression. They now mock success/failure explicitly;
keep that isolation. Never treat a broad test run as inherently read-only.
Final verification: 248/248 backend tests passed with zero unexpected cloud
subprocesses; frontend 5/5 and Vite build passed.

Next bounded acceptance work: verify these failure/recovery states in the
client browser alongside the reader and whole-manual entry. HTTP verification
already confirms AION Y source/page images and AION V's honest evidence gap with
197 indexed originals; it does not verify current public deployment or OSS
credentials. CLI presence still means an OSS fetch can be attempted, not that
remote permission has been verified. Keep any further readability work explicit
about that distinction.

Retain the real originals, image assets, import manifests, raw index and catalog
seeds. Do not resume third-party login/collection or start AION V parsing or
full ingestion by default. Business sessions/permissions/workorders remain in
the parent repository, whose current state must be read there before changes.
See `reports/raw-doc-index-integrity-2026-10-18.md` for this session's proof and
limits; older priorities and test counts below are historical context.

## Codex with ChatGPT Follow-Up (2026-10-11)

Initial configuration and real ChatGPT reads of README/project constitution
passed. Before a C2C coding task relies on independent Git/diff review, resolve
or explicitly verify the Windows-hosted connector's WSL UNC Git detection
(`workspace_info` currently reports `git.isRepo=false`). Keep the authoritative
repository and all development/Git/test commands in WSL. Connection/session
settings are stored outside the repository; do not copy credentials here.

## Session Startup Routine

1. Confirm the active project root: /home/hj/projects/repair-knowledge-assistant.
2. Read durable project memory first:
   - AGENTS.md
   - PROJECT_HANDOFF.md
   - NEXT_STEPS.md
   - docs/project-system/README.md
   - docs/codex-workflow.md
3. Run development, Git, tests, and builds in that Ubuntu / WSL root. From
   Windows use `wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc '...'`.
   Record `git status --short` before editing and preserve existing changes.
4. Keep the implementation inside the current task boundary.
5. Run relevant tests or local checks.
6. Update durable memory only with verified facts.

Local migration is complete as confirmed on 2026-10-05: Ubuntu runs from
`D:\WSL\Ubuntu\ext4.vhdx` and can cold-start directly from D:; Linux project
paths remain unchanged. `D:\WSL\Backups` is the complete backup directory,
not a runtime or source root. Retain WSL components on C:. Before the next local
loop, use `docs/operations/local-wsl-environment.md` to check services and startup;
Docker readiness must be checked separately (CLI and service units were absent
in the 2026-10-05 check). This migration does not change public deployment work.

## Current Priority

The project should stay file-memory-first. Chat context is not reliable enough to
carry architecture or acceptance state. Use committed files as the source of
truth.

Current public ECS deployment priority verified as of 2026-05-28:

- The public Aliyun ECS deployment is now usable for demo/testing on:
  - `http://repair.xinhangjia.cn`
  - `http://api.xinhangjia.cn/health`
- Recently fixed public blockers:
  - stale service-worker/frontend cache serving old API base
  - public frontend still showing `127.0.0.1:8080` placeholder text
  - `manual-viewer` opening but failing to render page preview
  - public query result cards incorrectly warning about missing Chinese PDF fonts
- Verified ECS runtime packages now required for public manual preview:
  - `poppler-utils`
  - `fonts-noto-cjk`
  - `fontconfig`
- Before changing public manual behavior again, first re-check:
  - `http://repair.xinhangjia.cn/kb/api/health`
  - one real PDF result on `repair.xinhangjia.cn`
  - whether API evidence returns `page_images` and no `page_image_notice`

Recommended next public-web order:

1. Keep the current `repair.xinhangjia.cn` public loop stable; do not regress
   cache busting, `/kb/api` proxying, or manual preview.
2. The short ECS/Nginx/static/API runbook now exists at
   `docs/operations/ecs-nginx-repair-web-runbook.md`; keep it aligned with
   real ECS behavior.
3. If the user wants the other project online beyond static admin pages, plan
   the backend/runtime needs through `DEPLOYMENT_MASTER.md`, which is now the
   canonical unified-deployment handoff for Claude Code as overall owner.
4. Move public site to HTTPS when the user is ready with备案/证书 workflow.

Unified deployment coordination note:

- `Claude Code` is now the intended overall owner for cross-project ECS
  deployment and Nginx orchestration.
- `CODEX` should keep `repair-knowledge-assistant` deployment facts, routes,
  runbooks, and API behavior documented clearly so Claude can execute the
  unified deployment without relying on chat reconstruction.
- Before any unified deployment cutover, Claude should first preserve the
  currently working repair routes and verify:
  - `http://repair.xinhangjia.cn/kb/api/health`
  - `http://api.xinhangjia.cn/health`
  - one real PDF/manual result on `repair.xinhangjia.cn`

Current Aliyun mobile-web test priority:

- Use the temporary single-file signed OSS URL for immediate WeChat/mobile
  testing.
- Before sharing a new test link, rebuild and upload:
  `node scripts/build_web_standalone.mjs`
  then upload `data/deploy/web-repair-standalone/index.html` to
  `oss://repair-knowledge-web-test/standalone/index.html` and sign it with
  `aliyun oss sign`.
- Do not use the FC default URL as the final page entrance because FC adds
  `Content-Disposition: attachment`.
- Do not make `repair-knowledge-dev` public.
- The chosen durable public-entry path is now:
  custom domain/CDN in front of the frontend-only bucket
  `repair-knowledge-web-test`; keep FC as the API backend and do not relax the
  private policy on `repair-knowledge-dev`.
- Use `docs/operations/wechat-public-entry.md` as the runbook for this formal
  WeChat/mobile entrance.
- The lightweight mechanic mini-program shell is now under
  `apps/wechat-mini-repair/`. Next mini-program work should stay query-only and
  focus on real-device validation, result-shape slimming, and mobile response
  speed before adding any new operator/admin behavior.
- The current mini-program-ready API path is `/mini/health` and `/mini/query`.
  Next mini-program proof should happen in WeChat DevTools plus one real-device
  smoke run after request-domain allowlist setup.
- Cloud query works but is slow on FC, about 23 seconds for each core smoke
  query. Optimize cloud query performance before calling this production-ready.

MVP scope is now locked as baseline `mvp-web-baseline-2026-05-24` around the
smallest launchable mechanic loop. Use `docs/acceptance/mvp-launch-checklist.md`
as the primary acceptance gate before taking on new feature work.

Current baseline rule:

- Do not expand scope or refactor architecture during MVP hardening.
- Only accept P0/P1 fixes against the frozen web loop.
- Before and after any baseline patch, run the narrow relevant test plus the
  affected acceptance script.
- Preserve the current verified checks unless a new failure case proves a change
  is needed:
  - `services/api-query` unit tests: `70 / 70`
  - web acceptance cases: `12 / 12`
  - manual link checks: `14 / 14`
  - duplicate panel action script: continue / reuse / cancel

Current architecture focus before API hookup:

1. Keep AGENTS.md, README.md, and docs/project-system/ as the project operating system.
2. Keep the left-sidebar project folders as navigation anchors; do not move source into src/ without a migration plan.
3. Benchmark/failure-case schema is now in place; keep adding real cases when web acceptance finds issues.
4. Material mappings now sync into the local search dataset and API/web query results include material-unit ids and summaries.
5. Web results should be page-first for mechanics: original page preview,
   source/manual title, page number, and whole-manual link first; internal
   material-unit ids and OSS page-image paths should remain hidden or folded
   away from normal users.
6. Query intent now suggests filters in API/web without silently changing user filters; next browser proof should cover vehicle suggestions plus material-unit evidence.
7. Troubleshooting quick-reference now exists at docs/operations/troubleshooting.md; keep adding real WSL/PDF/editor failures as they are verified.
8. Security and AI code-review guardrails now exist at docs/security/README.md; keep dependency, secret, injection, and fallback checks there.
9. Add a simple Mermaid data-flow diagram under docs/project-system/ that shows the current small loop from PDF upload to ingest, parse, chunk, sync/search, and evidence query.
10. Continue the exact-entity retrieval foundation. The first extractor now records automotive identifiers such as DTCs, terminal IDs, connector IDs, fuse IDs, relay IDs, ground points, wire colors, wire sizes, ECU IDs, and page codes in chunk metadata; next build a persisted entity index and add real failure cases from web testing.
11. Continue the precision material lookup loop, but do not reopen already-fixed
    exact-code vehicle-filter regressions unless a new failing benchmark proves
    it. `C113486` and `B1FCD17` are currently green in the local acceptance run.
12. Keep the Bailian/token policy explicit: ordinary lookup does not call
    Bailian; explanation mode calls Bailian only with selected evidence;
    complex diagnosis can use multi-step retrieval plus Bailian as a higher-cost
    mode.
13. Add the core-entity retrieval gate. The current failure case is
    `起动型铁电池`, where weak matches such as only `电池`, `秦`, or
    `混合动力` can return unrelated pages. Build a component/entity synonym
    registry for battery terms first (`起动型铁电池`, `启动型铁电池`,
    `磷酸铁锂起动电池`, `12V电池`, `低压蓄电池`, `辅助蓄电池`,
    `高压蓄电池`, `动力电池`) and require a core-entity hit before showing
    mechanic-facing evidence.
    Verified on 2026-06-08:
    local API regression now blocks broad-only weak matches for
    `起动型铁电池` and returns `insufficient_evidence` plus clarification when
    no core-entity evidence remains. Next expand this pattern to more component
    families and real browser benchmarks.
    Expanded locally on 2026-06-08:
    the same core-entity gate now has regression coverage for `CAN通信` and
    `ECU端子图/ECU端子表`; next focus should move to browser-visible benchmark
    proof and additional repair entities instead of widening weak synonyms.
    Expanded again locally on 2026-06-08:
    `高压互锁` / `HVIL` now has the same gate coverage, blocking broad-only
    high-voltage overview matches while keeping exact `高压互锁回路` evidence.
    Next priority remains browser-visible benchmark proof on the locked MVP
    loop, not broader synonym expansion.
14. Stop expanding non-MVP catalog breadth unless it directly improves a launch
    checklist item in `docs/acceptance/mvp-launch-checklist.md`.
15. The next development cycles should prioritize only P0/P1 stabilization:
    - rerun browser smoke proof on the locked baseline
    - fix only reproducible launch-blocking whole-manual/open/query/upload issues
    - record any accepted failure as a benchmark or troubleshooting note
    - for local browser debugging, remember that this machine may need
      `8010/8081` instead of `8000/8080`; if "资料归属声明" is empty, verify
      `catalog/upload-schema`, local API port inference, and frontend cache
      versions before debugging catalog data itself
    - if document deletion is extended to the frontend, keep the backend contract on
      `POST /documents/delete` and do not regress the current full-chain local cleanup
      behavior: registry + parse artifacts + per-document search files + combined indexes
    - current local web already has task-card delete entry; if deletion UX is refined
      later, preserve the `source_uri`-first delete request path because task id and
      upload registry id are not a safe 1:1 mapping
    - visual PDF watermark removal has been explicitly moved out of system scope:
      handle it offline before upload, do not rebuild a cleaned reading PDF inside
      this project unless a new verified pipeline can preserve page fidelity
    - current PDF rule:
      - upload / parse / viewer / manual-open use the original uploaded PDF
      - retrieval-only text extraction may still apply watermark text cleanup
    - if `查看资料` from the document deletion/library area reports
      `Manual PDF not found in local cache`, first verify the local fallback path:
      registry lookup by `source_file` -> canonical/manual/original OSS URI ->
      download into `data/web-parse-latest/manual-cache/` -> reopen viewer
      before assuming the document record itself is broken
16. The `AION Y` upload/parse loop is now producing chunks for multiple scanned
   manuals after canonical-path taxonomy backfill plus OCR fallback, and the
    local acceptance run is green after sync. If parse work continues inside MVP,
    prefer progress/status UX and operator feedback before broader OCR
    architecture work.

## Client UI And Tenant Design Next Steps (2026-10-07)

Design decisions closed 2026-10-07: three-surface split confirmed, stack = R1
(Vue3+Vite), visual tokens = ALLDATA-based. P1 increments 1-4 shipped
(five views + `/catalog/tree`; evidence reader + recent + mobile;
query perf 8.6s → ~2.9s; reader chapter tree + deep links).
20/20 client acceptance cases, 204/204 regression. Remaining P1:

1. PWA service worker (cache shell only; API/manual routes stay dynamic).
2. Optional perf follow-up: mtime-keyed vehicle catalog cache in the
   query service (~0.4s/query left); deeper search speedups need
   acceptance-case proof first (see PROJECT_HANDOFF perf section).
3. Data quality follow-up: normalize OCR section titles for cleaner
   chapter trees (chunker-level, Tesla sample has 3690 sections).
4. Raw-doc criterion ops note: re-run `scripts/build_raw_docs_index.py`
   whenever new originals land in OSS `raw/brand/**` so 文档直查 sees
   them. Preserve existing originals, image assets, import manifests
   and catalog seeds while developing the assistant.
5. After P1 hardening: P2 auth + tenant console per the design doc.

## Dynamic Technical Card Next Steps (2026-10-09)

Knowledge-side minimal loop delivered (see PROJECT_HANDOFF.md
"Latest Dynamic Technical Card State"): `POST /technical-card` with honest
five-state sections (ready/conditional/missing/restricted/error), strict
catalog-vehicle scope without relaxation, `/card` client view reusing the
existing reader/originals, ModelView 技术卡 entry. Batch 2 added
repair-intent mapping (single-hit system/DTC strict filters, ambiguity
stays suggestions) and mtime-keyed catalog/upload-schema caching
(warm card build ~2.9s → ~0.33s). Verified locally: 19/19 CDP browser
checks across both batches, 234/234 backend regression, 5/5 frontend
tests. Remaining follow-ups:

1. Contract review against the middle-platform outline DTC-01
   (TechnicalContext/Claim/VerificationDecision) before widening this
   endpoint; the knowledge-side schema is `technical-card.knowledge.v1`
   and intentionally smaller. 中台负责工单绑定、权限与版本化卡片。
   DTC-01 契约定稿及之后全部批次属于中台仓库的融合批次,须按其
   AGENTS.md/CURRENT_SPRINT/G1 门禁单独授权后开工。
2. Data: decide whether AION V's 197 originals get a parsing batch; until
   then its cards stay evidence-missing/originals-ready by design. Starting
   it needs explicit user authorization (no full ingestion by default).
3. Optional: surface material-unit type as a card section (tree material
   mapping already returns unit summaries on evidence items).
4. Keep the five states honest: any new failure cause (OSS auth, index
   missing) must map to restricted/error, never to missing.

## Full-Market Catalog Follow-Ups (2026-10-07)

Scope expanded to the full China market (user decision 2026-10-07, Plan B).
The full seed, doc type vocabulary, API wiring, and regression suite are in
place (see PROJECT_HANDOFF.md "Latest Full-Market Catalog State"). Next:

1. Done 2026-10-07: `vehicle_catalog.cn.full.seed.json` and `doc_types.cn.json`
   uploaded to `oss://repair-knowledge-dev/catalog/` (additive; existing
   objects untouched) and the `USE_OSS_CATALOG=1` path verified locally
   (`source: oss_cache`). Remaining: enable `USE_OSS_CATALOG` on the ECS
   deployment when the public API should serve the full catalog.
2. Extend parser taxonomy inference beyond NEV (fuel-type/ICE fields) or keep
   relying on upload-form fields for fuel documents; decide explicitly.
3. Add real fuel-brand benchmark cases (for example 大众/宝马/丰田 manual
   queries) once fuel manuals are ingested; do not widen weak synonyms for
   brands that have no ingested evidence yet.
4. Done 2026-10-07: browser proof on the local MVP loop passed (catalog panel
   "CN 全品牌目录" counts, 识别车型 matched 宝马1系, upload doc_type options
   include the new vocabulary). Evidence: `gui-test-screenshots/` (untracked)
   and PROJECT_HANDOFF verification notes.
5. Optional UX follow-up: brand letter-index browsing (brand.initial is
   already in the full seed) and per-brand drill order (drill_config).

## Catalog Architecture Follow-Up

Recent architecture work added:

- CN NEV vehicle catalog seed
- repair system tree
- material mapping contract
- unified query intent contract
- project-system navigation docs

Real query cases that should become benchmarks/failure cases:

- 2018年比亚迪秦防盗系统ECU端子图
- 秦行李箱盖调整
- 比亚迪秦窗控系统
- 窗控系统故障症状表
- HAC-EPB 故障码 C113486
- 起动型铁电池

## WSL PDF Runtime Command

Before accepting the next real PDF, run:

    .venv/bin/python scripts/check_pdf_runtime.py

If it reports missing dependencies, install the WSL PDF runtime with:

    sudo apt-get update
    sudo apt-get install -y poppler-utils fonts-noto-cjk
    .venv/bin/python -m pip install pypdf reportlab
    fc-cache -fv

Near-term documentation follow-up:

- keep docs/operations/troubleshooting.md current for common WSL/PDF failures:
  missing poppler tools, missing Python PDF packages, garbled extraction, path
  confusion between Windows and WSL, editor opening the wrong file, and
  encoding/font issues
- keep fixes short and command-first so a new operator can recover quickly

Optional but useful onboarding improvement:

- add a Mermaid architecture/data-flow diagram showing:
  web upload -> OSS ingest task -> parser worker -> normalized output ->
  chunk JSONL -> local/cloud search sync -> query/evidence response

## Closed-Loop Target

Do not start 100GB ingestion yet. The next concrete web proof point remains:

- upload a real PDF from the web UI
- see a new ingest task appear
- parse the latest task successfully
- sync cloud chunks into data/cloud-search/combined_chunks.jsonl
- query synced evidence from the same running web loop
- verify complete text plus page-image evidence when the material spans pages

Choose PDFs with clean extractable text for retrieval-quality acceptance. Avoid
using garbled extraction samples as acceptance proof.

Verified exception as of 2026-05-23:

- A subset of scanned `AION Y` manuals can now be used in the local MVP loop
  because OCR fallback is wired in and has produced non-zero chunk outputs.
- Continue to treat OCR-heavy documents as higher-risk than clean text PDFs when
  judging launch readiness.

## Regression Command

Use this before committing catalog/retrieval architecture changes:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py
