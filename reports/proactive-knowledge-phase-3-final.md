# 维修技术主动到工位 · 第三阶段最终交接：独立租户最小产品与双入口验收

日期：2026-11-26
仓库：`/home/hj/projects/repair-knowledge-assistant`（知识库，主写）
只读参考：`/home/hj/work/repair-ai-middle-platform`（中台，未改动）
状态：**本地隔离验收通过；独立租户生产开放继续阻断（等网关身份/权益接口）；未提交、未推送、未部署。**

---

## 0. 最重要的三条结论

1. **任务指定的两份前置交接文档都不存在。** `reports/proactive-knowledge-phase-1-handoff.md`（知识库）与 `docs/saas/evidence/proactive-knowledge-phase-2-handoff.md`（中台）在两仓全部 worktree、Git 历史与全文检索中均无踪迹（"proactive/主动到工位"零命中）。按任务兜底条款，本阶段改为以**实际已核实的仓库状态**为基线（见 §1），并如实向中台报告接口缺口（见 §6）。
2. **独立租户最小产品已在知识库侧可运行、可验证、可阻断。** 演示身份（隔离模拟、仅回环）完成"身份 → 选车 + 描述任务 → 自动准备技术卡 → 手机竖屏打开原页 → 确认事实/待查项 → 同租户交接"闭环；生产形租户路由因网关身份/权益接口不存在而 fail-closed（503），实际租户开放保持阻断。未在知识库另造生产身份、计费或工单系统。
3. **双入口共享同一证据管道已成立。** 中台入口（`POST /technical-card`，内部令牌+逐来源允许清单）与独立端（`POST /tenant/workspace/card`）复用同一个 `_technical_card_payload` 严格检索管道；真实样本（埃安 Y 更换制动液）两侧同构证据，仅中台渠道许可的文档在独立端被拒（`license_channel_not_licensed`）。

## 1. 实际基线（代替缺失的阶段一/二交接）

### 知识库（本仓库）

- HEAD：`f2573c8f9d5eca8d2c5895dba54f8c3fc9e4c331`（2026-11-17，main）。
- **阶段一候选 = 工作树未提交改动**（本阶段开始前已存在，69 条 status 条目）：动态技术卡 1-14 批（`services/api-query/src/api_query/app.py` +683 行：`/technical-card`、`/technical-card/source-candidates`、`/technical-card/authorized-content`、demo 回环门禁、候选指纹、`allowed_document_ids` 白名单、直链剥离）、检索意图 bonus 与候选清单（`packages/retriever/`、`scripts/run_retrieval_benchmark.py`）、配套报告与契约文件。本阶段**未回退、未覆盖任何这些改动**，只做增量叠加。
- 基线验证：本阶段开始时运行 `test_technical_card + test_api_query + test_raw_docs + test_local_retriever` = **177/177 通过**，确认候选可用。
- 本阶段新增文件（全部为新增，不删不改既有文件逻辑）：
  - `services/api-query/src/api_query/tenant_workspace.py`（断言解析、模拟身份目录、临时任务库、用量回执账本、许可判定）
  - `services/api-query/src/api_query/app.py`（增量：`/tenant/workspace/*` 路由组）
  - `services/api-query/tests/test_tenant_workspace.py`（46 个测试）
  - `apps/client-web/src/tenant-workspace/logic.js`、`src/views/TenantWorkspaceView.vue`、`src/api/index.js`（增量）、`src/router/index.js`（增量）、`src/App.vue`（增量入口链接）
  - `apps/client-web/tests/tenant-workspace.test.mjs`（9 个）、`tests/tenant-workspace.browser.test.mjs`（真实后端+真实浏览器端到端）、`tests/tenant-workspace-view-harness.html`

### 中台（只读核对，未改动）

- HEAD：`1ae40b594486ca3366112433656f79163de81a3c`，分支 `codex/pre-luna-checkpoint-20260903`，工作树干净。
- 阶段二实际状态：技术卡会话 API 完整（`POST /technical-cards/sessions/resolve` 临时会话、`/sessions/{id}/confirm-context`、`/sessions/{id}/build`、questions、investigations、agent-runs），EVD 证据层（EVD-01..05：来源权利登记、AI-run 用量记账、反馈缺口台账、人工核认），AGT 引擎批次，C 系列协作链，发布记录 `0c5f82b`（DEPLOYED_VERIFIED）与 `d11975b`（stage B + evidence layer）。跨仓联调历史见本仓库 `PROJECT_HANDOFF.md` 2026-10-09 边界记录（中台 `bef5f13` 真实 PG 并发 + 与本服务真实联调 3/3；`596cf70` 全栈浏览器 E2E 9/9）。
- **没有面向外部独立租户的身份/权益/渠道许可网关接口**——这是本阶段最主要的缺口（§6）。

### 关于"阶段"命名的说明

中台大纲 `docs/DYNAMIC_TECHNICAL_CARD_GLM_IMPLEMENTATION_PLAN.md` §17 的阶段 A/B/C（DTC/AGT/C 批次）与任务书"主动到工位阶段一/二/三"是两套命名，仓库中未见后者的立项文档。若业务侧有该立项文本，请补入仓库后再对齐批次号。

## 2. 可复现路径

```bash
cd /home/hj/projects/repair-knowledge-assistant

# 后端（隔离单元 + HTTP 路由级，46 个）
.venv/bin/python -m unittest services.api-query/tests/test_tenant_workspace.py

# 后端全量回归（本阶段 + 既有候选，305 个）
.venv/bin/python -m unittest \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/api-query/tests/test_api_query.py \
  services/api-query/tests/test_full_scope_catalog.py \
  services/api-query/tests/test_catalog_tree.py \
  services/api-query/tests/test_manual_outline.py \
  services/api-query/tests/test_technical_card.py \
  services/api-query/tests/test_raw_docs.py \
  services/api-query/tests/test_selected_vehicle_scope.py \
  services/api-query/tests/test_catalog_cache.py \
  services/api-query/tests/test_tenant_workspace.py \
  services/fc-oss-ingest/tests/test_handler.py

# 客户端（31 个，含真实浏览器端到端：真实 23,565 chunk 索引 + 真实视图 + 手机竖屏 375x812）
cd apps/client-web && npm test && npm run build
```

本地演示环回（人工体验）：

```bash
TENANT_WORKSPACE_DEMO_MODE=1 TECHNICAL_CARD_DEMO_MODE=1 \
  .venv/bin/python services/api-query/src/api_query/server.py \
  --chunks data/cloud-search/combined_chunks.jsonl --host 127.0.0.1 --port 8080
cd apps/client-web && npm run dev   # 浏览器打开 /tenant
```

手机竖屏实测截图（Chrome headless，真实后端）：

- `gui-test-screenshots/tenant-workspace-e2e-full-375x812.png`（完整旅程：身份 → 任务 → 技术卡证据与页图）
- `gui-test-screenshots/tenant-workspace-e2e-no-ent-375x812.png`（缺权益拒绝态）

## 3. 候选版本与指纹

| 项 | 值 |
|---|---|
| 知识库 HEAD | `f2573c8f9d5eca8d2c5895dba54f8c3fc9e4c331` |
| 知识库工作树 | 未提交（阶段一候选 + 本阶段增量共存；`git status` 69 条；`git diff --check` 干净） |
| 阶段一候选验证 | 技术 177/177（本阶段开工时）；全量 305/305（本阶段收尾时） |
| 本阶段新增后端测试 | `test_tenant_workspace.py` 46/46 |
| 客户端 | 31/31（`node --test`）+ Vite 构建 47 modules |
| 中台 HEAD | `1ae40b594486ca3366112433656f79163de81a3c`（`codex/pre-luna-checkpoint-20260903`，干净） |
| 真实数据 | chunks 23,565；raw-docs 索引 307 条；原页缓存 23 个文件（成功打开路径未触发 OSS 外呼） |
| 真实样本回执 | 埃安 Y / 更换制动液：`technical-card.knowledge.v1`，证据 2 条（`2.1.4-更换和调整--…09db25c2.pdf` P.3、`2.1.1-系统概述-…00c041ae.pdf` P.1，各 1 张页图），card_status=conditional（车辆年款/动力待确认，目录已知边界），usage 回执含 operation_id |

## 4. 独立租户最小功能实现边界

1. **身份和入口**：租户身份=每次请求由网关携带的断言（`X-RKA-Tenant-Assertion`，JSON：tenant/store/member/roles/entitlements/subscription/channel）。服务不保存身份、不设口令。演示身份目录（两租户、三门店、含在职/退出/缺权益/订阅到期成员）仅回环 demo 门禁开启时可用，页面显式标注"演示身份：仅限本机回环访问的隔离模拟"。`TENANT_WORKSPACE_INTERNAL_TOKEN` 未配置时生产形路由一律 503 `tenant_workspace_auth_unconfigured`——**实际租户开放保持阻断**。缺权益成员：任务列表/技术卡/原页全部 403 `tenant_entitlement_missing`，身份面板如实显示"缺知识库权益"。老板可兼技师（roles 含 owner+technician）。
2. **临时维修任务**：选车（目录树）+ 描述 → `tasks/create` → 技术卡（同一严格管道，`auto_relax=false`）→ 手机竖屏看卡/页图 → 补充实测与配置（确认事实）→ 待查项 → 点开原页（租户受控入口）。本人默认可见（task_private）；交接=creator 向同租户成员授予查看权（demo 模式经目录校验同租户在职；生产由网关校验）；**授权不随任务转移**——接手人每次打开受限内容仍按其本人断言与当次许可判定。任务只有 open/archived 两个状态，无车主授权/完工/交车/质检/回访字段（测试断言这些字段不存在）。
3. **租户与门店资料**：可见性三级=task_private / store_private（同门店）/ enterprise_shared（同企业跨门店），只能由 creator 逐级放宽（不允许收窄混淆，回退走归档/新任务）；跨租户一律不可见。上传资料的租户化（registry 租户字段、逐用途判断分享/下载/AI 处理）**未实现**，见 §7。撤权路径：退出成员身份解析即拒（`tenant_member_not_active`）；旧链接（GET open-original）对退出成员 403；缓存/代理层面由"每请求重新判定"约束，服务端无内容级缓存放行。
4. **技术体验**：卡状态五态如实（可用/配置待确认/未找到/访问受限/读取失败）；相同适用条件+同等渠道权利下同结论（同一管道，见矩阵 A）；通报故障、资料不足、配置歧义、无权限、候选版本过期分别有独立状态/错误码（`source_rights_review`、`missing`、`system_candidates`、`license_*`、409 `tenant_task_version_stale`）。逐来源许可当前如实标注 `not_recorded`（不伪装已授权）；独立端生产开放前必须走 source-candidates + authorized-content 允许清单流程（已写入卡片 notices）。
5. **接续与用量**：工单关联临时任务有记录面 `tasks/link`——需要 `technician_confirmed=true` + 车辆品牌/车系匹配，不匹配 409 `tenant_link_vehicle_mismatch`；本服务不验证工单号真伪、不产生工单。两台同款车隔离=任务级车辆绑定（卡请求与任务车辆不一致 409）+ 任务级阅读进度（互不污染）。用量去重=`operation_id` 幂等（同指纹复用首次结果并标 `deduplicated`，不同指纹 409 冲突，并发同操作只执行一次——线程级测试证明）；试用起算只读派生 `trial_start_candidates`：**每租户首次成功打开手册，failed/denied/no_content 一律不触发，去重成功不重复计**（与中台"首次成功打开手册"语义对齐）；回执面显式声明"不构成账务结论"。订阅到期（断言 `subscription_state=expired` → 卡/原页 403 `tenant_subscription_expired`，任务记录仍可读）与单份资料许可到期（`license_expired`）分码、分文案。
6. **范围**：一个保养样本（埃安 Y 更换制动液，真实 PDF 证据+页图）跑通全链；诊断样本未跑真实数据（诊断随新事实更新依赖中台 investigations 接口，见 §6）；未做语音、多轮 Agent、全国案例、离线包、全车型、支付。跨页图/插接器观察面/参数脚注：跨页材料单元与页码区间由既有管道保留（材料单元 P.3 等页码在证据上可见）；插接器观察面/脚注作为"必要条件字段"提供白名单机制——旧客户端对不认识的必要条件**隐藏原值并提示升级**，不错误渲染（`renderableConditions`，logic 测试覆盖）；真实样本中暂无这两类字段数据，属资料侧缺口非代码缺口。

## 5. 最终验收矩阵 A-F 实测结果

| 项 | 结果 | 证据 |
|---|---|---|
| A. 同题双入口 | **本地联调通过（隔离/演示级）** | 双入口共用 `_technical_card_payload`：中台 `POST /technical-card`（内部令牌）与独立端 `POST /tenant/workspace/card` 同构出卡；真实样本埃安 Y 制动液 2 条证据+页码+页图一致。仅中台渠道许可文档在独立端 open-original 403 `license_channel_not_licensed`（单元+HTTP+浏览器三层验证）。注：中台侧本轮未启动实服务对照（其需 NEV_KNOWLEDGE_ENABLED 部署门禁），一致性由"同管道"架构保证+知识侧双路由对照，非两服务进程级实测。 |
| B. 双租户与多门店 | **通过（隔离测试）** | tenant-a 任务对 tenant-b 不可见（store+HTTP+浏览器 `cross_tenant_task_invisible`）；store_private 同店可见/跨店不可见；enterprise_shared 跨店可见但不出租户；交接后可见、退出成员拒、旧链接（GET）403。页图/原文走许可判定同隔离。 |
| C. 单人店中断 | **通过（单元级+客户端逻辑级）** | 两台同款车=两个任务，进度互不串（per-task reading_progress 测试）；服务器版本 fencing（expected_version 不符 409 `tenant_task_version_stale`）；客户端 fencing（`createFencing`：切任务后旧序号响应不可写入——logic 测试；TechnicalCardView 同模式已在既有浏览器测试覆盖）。"看车A→同款B→回A 恢复位置"的完整浏览器旅程未显式脚本化（任务切换恢复由任务详情加载 reading_progress 实现），列为后续浏览器用例。 |
| D. 兼容、纠错和撤权 | **部分通过** | 撤权后重新打开：许可未登记/渠道不符/租户不符/过期分别 403，每请求判定（无内容级放行）；旧客户端隐藏不能表达的必要条件（logic 测试）；"更正配置后撤下旧参数"依赖既有候选指纹机制（阶段一能力：`candidate_revision` 不符 409 stale），本轮未新增真实配置更正样本；"反馈一次即可关联来源/版本/上下文"未实现（中台 EVD-02 已有反馈缺口台账，知识侧无反馈接口）→ 缺口。 |
| E. 重试与计量 | **通过（隔离测试）** | 同 operation_id 重复/重试=去重回执不重复计数（单元+HTTP）；并发同操作只执行一次（线程测试）；operation_id 换指纹=409；试用起点=首次成功打开（失败/拒绝/无内容不触发）；账务不宣称：summary 标注 receipt_only + "缺少可核对回执不宣称账务验收通过"。真实计费对账需中台 EVD-03 回执比对 → 缺口。 |
| F. 分层结论 | 见 §8 | 纯合成 46/46；两服务本地联调：单服务双路由对照通过、与中台实进程联调未跑；获准真实样本：埃安 Y 保养真实 PDF 证据+页图通过（该批资料为本地既有演示样本，其许可权利链仍未核验，`source_rights_review=not_recorded`）；门店技师观察：无；正式渠道放行：无。知识库六项检索基准独立状态未动：本地基准仍 0/6，F10/EPB-C1/R1/G104 继续 BLOCKED（见 `reports/acceptance-remediation-2026-10-24.md`），本轮未改变其状态。 |

## 6. 向中台报告的接口缺口（准确清单）

独立租户开放在中台侧缺 5 项接口/凭证，知识库侧已按可对接形态预留：

1. **外部租户身份/权益网关接口**（最关键）：为独立租户成员签发请求级断言（tenant/store/member/roles/entitlements.knowledge_base/subscription_state/channel），并随内部令牌通道传递或签名。中台现有技术卡会话走内部 JWT（员工身份），不能直接当外部租户接口（任务边界要求）。知识库解析契约：`parse_tenant_assertion`（`tenant_workspace.py`，schema 见模块 docstring），字段集需双方书面确认。
2. **独立渠道逐来源许可判定输出**：独立端技术卡生产化必须复用 `POST /technical-card/source-candidates` → 中台按其权利登记（EVD-03）决定 `allowed_document_ids` → `POST /technical-card/authorized-content`。中台需为独立租户渠道暴露该判定（含许可到期时间），知识库 open-original 的许可表（现为演示数据）由真实权利登记替换。
3. **试用事件对齐**：中台"首次成功打开手册"试用起算需消费知识库 `manual_open` 回执（success/deduplicated 语义已在回执中），或由网关自行按打开回执起算；两侧需一次对账口径书面确认。
4. **工单关联接口**：中台工单域提供"权限+车辆匹配→技师确认→关联"的用户路径，并把确认事件落到知识库 `tasks/link`（`technician_confirmed=true` + 车辆匹配已强制）。中台工单→技术卡会话既有链路（DTC-04/05）与临时任务的互认需一次联合设计。
5. **诊断样本与调查接口**：诊断"随新事实更新"依赖中台 investigations（DTC-06 起）对独立渠道开放；本轮只验保养样本。

## 7. 知识库侧已知边界与未做事项

- 上传资料的租户化（tenant/store 归属字段、逐用途分享/下载/AI 处理/对客展示判断、合法留存业务记录的许可化处理）未实现——现有上传管道无租户维度，本阶段未动它（避免大范围改造）；独立租户"上传资料"功能当前不提供。
- "更正配置后撤下旧参数"未用真实配置样本验证；"反馈一次关联"未实现。
- 完整浏览器旅程用例（A→同款B→回A 恢复）待补。
- 演示许可表（`DEMO_LICENSES`）与模拟身份目录（`DEMO_DIRECTORY`）是测试资产，生产前必须整体移除/替换，不能带入生产配置。
- 埃安 Y 样本资料的许可权利链仍未核验（与阶段一结论一致）；演示仅证明管道行为，不证明该资料已获授权。

## 8. 分层结论（矩阵 F 展开）

- **纯合成**：46 后端 + 9 客户端逻辑 = 全部通过；覆盖可见性矩阵、撤权、许可四态、订阅/许可到期区分、幂等去重、并发单次执行、试用语义、fencing、条件白名单。
- **两服务本地联调**：知识库单服务内双路由对照通过（同管道）；与中台实进程联调**未跑**（中台需部署门禁 NEV_KNOWLEDGE_ENABLED + 本轮只读边界），中台 9 个网关套件历史失败为既有状态（clean HEAD 可复现，见 2026-10-09 记录）。
- **获准真实样本**：埃安 Y 保养样本为**本地既有演示资料**，非新获授权资料；管道真实检索/PDF/页图真实，权利链未核验。诊断样本未跑。
- **门店技师观察**：无。**正式渠道放行**：无。不存在任何生产签收材料，本报告不构成生产放行结论。

## 9. 负责人待补实物（缺任一则对应能力不得开放）

| 事项 | 负责人 | 解锁什么 |
|---|---|---|
| 外部租户身份/权益网关接口（断言字段书面确认+签发/签名方案） | 中台负责人 + 安全负责人 | 独立租户入口（解除 503 阻断） |
| 独立渠道逐来源许可判定（真实权利登记替换演示许可表） | 资料责任人/权利人 | 独立端技术卡与原页内容 |
| 获授权、可追溯、车型适用的保养与诊断样本各一（含跨页图/插接器观察面/参数脚注必要条件数据） | 资料责任人 | 真实样本层验收 |
| 试用事件对账口径书面确认 | 中台负责人 + 业务负责人 | 试用起算 |
| 工单关联用户路径设计与确认事件 | 中台工单域负责人 | 接续关联 |
| 隐私/安全/法务审批（租户数据边界、撤权承诺、可收回范围说明） | 法务/安全 | 试点门店观察 |
| 门店技师现场观察记录 | 业务负责人 | 观察层验收 |
| 订阅到期可读范围（当前实现=记录可读、内容拒）业务确认 | 业务负责人 | 到期策略定版 |

## 10. 灰度与停用办法

- **灰度**：一切生产化前先"演示模式灰度"——`TENANT_WORKSPACE_DEMO_MODE=1` 仅限本机回环，无外部可达面；中台网关就绪后按"单试点租户 → 白名单门店 → 全量"推进，每步都要求 §9 对应实物到位。知识库侧无需配置变更即可保持全阻断（默认 503）。
- **停用**：`unset TENANT_WORKSPACE_DEMO_MODE`（演示面立即 503）+ `unset TENANT_WORKSPACE_INTERNAL_TOKEN`（生产形路由立即 503）；任务/回执数据为本地 JSONL（`data/tenant-workspace/`），停用不影响既有公共检索/阅读面（`/query`、`/raw-docs/*`、`/technical-card*` 均未改动语义）。无需停服务即可回退到阶段一候选状态（本阶段改动全部为增量文件+app.py 增量路由块，可按块摘除）。

## 11. 后续清单（优先级序）

1. 中台独立租户网关接口设计评审（§6.1/6.2 字段与签名方案）。
2. 独立端技术卡改走 source-candidates + authorized-content 全流程（当前演示卡直连检索管道，生产必须换允许清单流程；代码位：`_tenant_workspace_card`）。
3. 上传资料租户化设计（registry 租户字段 + 逐用途判断），单独立项。
4. 浏览器旅程用例补齐（A→B→A 恢复、交接后接手人重新取得原页授权的可视路径）。
5. 真实许可登记接入 open-original（替换 `DEMO_LICENSES`）。
6. 诊断样本接入与 investigations 渠道开放（依赖中台）。
7. 检索基准六项独立推进（与本阶段解耦）：来源权威元数据契约 → 真实授权资料登记 → 解除 F10/EPB-C1/R1/G104 BLOCKED。

## 12. 应暂停的最小范围与重开验证条件

出现以下任一情况时，暂停对应最小范围（其余不受影响）：

- **越权展示/串租户**：暂停独立租户全部内容面（演示模式一并关闭），重开条件=复现用例修复 + 双租户隔离全绿 + 一次跨租户渗透用例（A 断言取 B 数据全路径 404/403）通过。
- **参数缺必要条件**（如跨页图/观察面/脚注在独立端被截断）：暂停该样本的独立端展示（中台入口不受影响），重开条件=条件字段全链路（chunk→卡→客户端白名单）保真验证 + 真实样本复验。
- **许可判定失真**（未登记却放行/已撤仍可读）：暂停 open-original 与授权内容两面，重开条件=许可四态判定全绿 + 撤权后旧链接/缓存/代理三路径实测拒绝。
- **计量失真**（重复扣减或冲突未 409）：暂停用量回执输出（只记不供），重开条件=幂等/并发/换指纹三组测试重跑全绿并由中台出具可核对回执比对。

---

*本报告只描述本地隔离验收事实。没有真实签收材料，任何一方不得据此宣称生产放行或账务验收通过。*
