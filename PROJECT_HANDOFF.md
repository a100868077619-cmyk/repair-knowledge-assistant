# Repair Knowledge Assistant - Project Handoff

This file is the durable memory for Codex sessions. When a new chat, new computer,
or compacted context starts, read this file first.

## 独立租户最小产品与双入口（2026-11-26）

"维修技术主动到工位"第三阶段完成知识库侧本地隔离验收。**任务指定的两份前置交接文档（`reports/proactive-knowledge-phase-1-handoff.md`、中台 `docs/saas/evidence/proactive-knowledge-phase-2-handoff.md`）在两仓均不存在**（全 worktree/历史/全文零命中）；阶段一候选改以工作树未提交改动为准（技术卡 1-14 批），开工时 177/177、收尾时全量 305/305 验证通过，未回退未覆盖。新增（全部为增量文件+app.py 增量路由块）：`services/api-query/src/api_query/tenant_workspace.py`（网关断言解析、隔离模拟身份目录、临时任务库、用量回执账本、许可四态判定）、`/tenant/workspace/*` 路由组（demo 回环门禁 + `TENANT_WORKSPACE_INTERNAL_TOKEN` 生产形门禁，未配置一律 503 fail-closed=实际租户开放保持阻断）、`apps/client-web` 独立租户工作区（`/tenant`：身份/选车建任务/技术卡/确认事实/待查项/同租户交接/原页受控打开，缺权益/订阅到期/许可到期分层展示）。回执：后端 46/46 新增、全量 305/305；客户端 31/31 + Vite 47 modules；浏览器端到端（真实 23,565 chunk 索引 + 真实视图 + 手机竖屏 375x812）通过，截图 `gui-test-screenshots/tenant-workspace-e2e-{full,no-ent}-375x812.png`。真实样本：埃安 Y 更换制动液=2 条真实 PDF 证据（P.3/P.1 各 1 页图）+ usage 回执；双入口共享同一 `_technical_card_payload` 管道。用量去重=`operation_id` 幂等（并发单次执行线程验证）；试用起算=每租户首次成功打开手册（失败/拒绝/无内容不触发）只读派生。完整矩阵 A-F、中台接口缺口清单（外部租户身份/权益网关、独立渠道逐来源许可判定、试用对账、工单关联、诊断调查渠道）、暂停/重开条件见 `reports/proactive-knowledge-phase-3-final.md`。未提交、未推送、未部署；演示许可表与模拟身份目录是测试资产，生产前必须整体替换。

## 智谱开发舰队弃用封存（2026-11-17）

业务负责人确认弃用智谱开发舰队，方案为「文档封存、零删除」。已核验无任何运行时组件需要停机：无 worker/harness 进程、无 cron/systemd/tmux 舰队条目、`rka-fleet-s4` 工作区已不存在；DEC-002-R1 受控通道从未启用、零消费，硬过期 2026-12-31 自然失效；智谱 API key 为 zcode CLI 日常编码共用，不随舰队撤销。S5 暂缓的恢复触发条件（并发 >8 会话或人审/合并成为瓶颈）作废，重启须全新提案。S4 证据（`reports/fleet/s4/`，只追加不覆盖）、`scripts/fleet/`、`packages/fleet_control/` 与契约/路线图文档全部保留。遗留已闭环（2026-11-17 同日）：业务负责人裁定丢弃 worktree `repair-knowledge-assistant-fleet-adapter-offline`（分支 `fleet/offline-model-runtime-adapter`）内全部未提交内容（3 个修改文件 + 17 个未跟踪文件，ModelRuntimeAdapter 离线验证产物）；worktree 已移除、分支已删除（无独立提交，1a2a1fe 已含于 main），会话级临时备份在 `/tmp`（重启即失，仓库不留档）。登记：`docs/design/dev-fleet-orchestration-handoff.md` §0、`dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 `fleet-decommissioned`/`fleet-adapter-discarded` 行。

## 检索基准优先级语义与候选清单（2026-10-24）

- 已新建 6 个检索场景的候选验收清单 `scripts/tests/fixtures/retrieval_benchmark.jsonl`，并让 `scripts/run_retrieval_benchmark.py` 在当前工作区默认使用它；该清单当前未跟踪/未暂存，尚未进入 Git 历史。旧 `data/benchmark/retrieval_benchmark.jsonl` 仍保持忽略/本地状态，未强制加入 Git。
- 来源优先级按 `docs/retrieval-truth-policy.md` 的等级顺序解释：1 最强、5 最弱。runner 使用 `max_source_priority`，拒绝旧字段 `source_priority_min`，避免把“数值越小来源越强”反向处理。
- 当前本地基准仍 0/6。新增检索意图一致性 bonus 后，专用 `b48-fault-codes` chunk 已排在 smoke PDF 的 P0171 片段之前；这是相关性排序修复，不是来源权威认定。登记核查发现 67 条 document registry 和 307 条 raw-doc 索引均没有 `source_type`/`source_priority`/许可权利字段，且没有匹配本地 BMW demo 来源的记录。F10/EPB-C1/R1/G104 仍缺少精确、可追溯、获授权的车型专属资料。未推断 OEM 身份或补造维修数据。
- 验证：检索基准单元/清单测试 4/4 通过；`scripts/tests` 为 78/78；`packages/retriever/tests/test_local_retriever.py` 为 24/24；独立 `scripts/acceptance/test_retrieval_benchmark_acceptance.py` 为 1/1 失败，因为底层基准仍 0/6。专用 DTC 排序回归测试修改前失败、修改后通过。详细记录：`reports/acceptance-remediation-2026-10-24.md`。
- 下一步：制定并评审明确的来源权威元数据契约/登记流程，让 `source_type`/`source_priority` 必须带有可追溯的分类依据和审核记录；真实资料没有该证据前继续 fail-closed。DTC 相关性排序已修复。只有获得授权、车型适用性明确的资料后，才解除 F10/EPB-C1/R1/G104 基准阻塞。未提交、未推送、未部署。

## 语义完整但嵌套结构非法的跨引擎边界第十四批（2026-10-23）

第十四批使用共享合成车辆候选，仅添加 `vehicle.unreviewed_override = true`。同一变异下 Python `assess_vehicle_context` 报告 `candidate_identity_complete=True`、无 blocker，但 Ajv 在 `/vehicle` 以 `additionalProperties` 拒绝；Python 的生产使用门禁仍为 false。新增 Python 与 Ajv 独立回归测试，明确候选语义完整度不是 JSON Schema 验收。Python docstring 已说明它不是 Schema validator；未改变函数返回值、业务规则或正式 API 协议。

验证：Python 70/70、Ajv 14/14、客户端 21/21、技术卡/原件读取后端 38/38、API 查询后端 103/103；Vite 构建、锁文件、Schema 守卫、6 份契约 JSON、编译、运行时隔离和 Git 差异检查通过。报告：`reports/technical-card-semantic-vs-schema-boundary-batch14-2026-10-23.md`。

契约验收必须分别检查 Python 候选语义与 Ajv 结构结果。真实来源、字段定义、版本政策、新鲜度/冲突规则、VIN 数据流、资料权利链及正式错误契约仍未批准；V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。本批不涉及中台、真实 VIN、外部服务、部署/重启、清理、暂存、提交或推送。

## 嵌套结构、数组元素与跨引擎职责边界第十三批（2026-10-23）

第十三批只在知识助手仓库使用合成数据。新增车辆 DRAFT Schema 守卫，覆盖 catalog.required、vehicle.required / additionalProperties、vehicle.options 字符串数组、field_evidence 的元素引用与必需字段、conflicts 元素引用。先写守卫漂移测试时原守卫有 3 个失败，补齐实现后 Python 契约套件 69/69、Ajv Schema 定向套件 13/13、客户端完整测试 20/20、技术卡/原件读取后端 38/38、API 查询后端 103/103 均通过。Vite 构建、依赖锁文件、草案守卫、6 份契约 JSON、编译、运行时隔离及 Git 差异检查通过；详见 `reports/technical-card-nested-structure-cross-engine-batch13-2026-10-23.md`。

职责边界：Ajv 负责结构、类型、必需字段、枚举、格式和额外属性；Python 负责离线候选语义与证据一致性。两层诊断不合并成正式错误码/HTTP/重试契约。Python candidate_identity_complete 不能替代 Ajv Schema 验证，production_use_allowed 仍为 false。V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。

本批未改中台、未处理真实 VIN、未调用外部服务、未部署/重启、未清理、未暂存/提交/推送。

## 来源元数据类型、版本漂移与时间边界第十二批（2026-10-23）

第十二批在知识助手仓库仅用合成数据处理来源元数据和时间边界。Python 现在将 source_system、source_record_id、source_version 限定为非空文本；非文本值返回离线 source-invalid blocker，null/缺失/空白文本返回 source-missing blocker。JSON Schema 增加非空白字符 pattern，拒绝只含空格的来源元数据。Python 不再把无时区时间戳隐式解释为 UTC，和 Ajv date-time 格式约束一致。新增目录版本证据漂移、source_version 未决比较边界、as_of 等值时间边界及 Schema guard 回归。最终验证：Python 66/66、客户端完整测试 18/18、Ajv 定向测试 11/11、技术卡/原件读取后端 38/38、API 查询后端 103/103；Vite 构建、锁文件、Schema guard、6 份契约 JSON、运行时隔离及 Git 差异检查通过。详情见 reports/technical-card-source-metadata-time-boundary-batch12-2026-10-23.md。

版本政策边界：catalog.version 与 catalog_version 字段证据不一致会阻断候选；source_version 是否必须跨来源或与 catalog.version 一致尚无签署依据，因此不自行添加比较规则。所有候选仍是 DRAFT、runtime disabled、production_use_allowed=false。V-01 至 V-04、R-01 至 R-04、I-01 继续 BLOCKED。

本批未改中台、未处理真实 VIN、未调用外部服务、未部署/重启、未清理、未暂存/提交/推送。

## 车辆候选失败语义与离线诊断稳定性第十一批（2026-10-23）

第十一批只在知识助手仓库使用合成数据加固车辆候选失败语义。Python 离线检查器新增证据状态集合及 Schema 枚举守卫；未知证据状态返回 field_evidence_status_unknown:{field}，字段证据为 conflict 时返回 field_evidence_conflict:{field}，阻断标识按稳定顺序排序去重。来源不可用在当前草案中按必需证据缺失 field_evidence_missing:{field} 失败关闭，不伪造证据、不增加未经批准的 source-unavailable API 状态。客户端 Ajv 测试核验未知状态与非法时间戳的 instancePath / keyword，跨引擎矩阵增加 VEH-28 至 VEH-31。

验证：Python 离线契约测试 60/60、客户端完整测试 17/17、技术卡/原件读取后端 38/38、Vite 构建 44 modules、锁文件检查通过。API 查询后端和最终工作区卫生验证结果见 reports/technical-card-vehicle-failure-semantics-batch11-2026-10-23.md。所有临时诊断标识仅供离线候选校验，不是正式 API 错误码或 HTTP 映射。车辆来源、字段字典、有效期/冲突策略、VIN 数据流、资料权利链、正式错误契约及法务/隐私/安全批准继续 BLOCKED。

本批没有改中台、接入运行时、处理真实 VIN、调用外部服务、部署、重启、暂存、提交或推送。

## 车辆契约与 VIN 边界跨引擎加固第十批（2026-10-23）

第十批在知识助手仓库完成车辆候选契约与 VIN 边界的离线加固。新增共享合成车辆候选 `docs/contracts/vehicle-applicability-candidate.synthetic.test.json`，Python 与客户端 Ajv 共用该夹具；Python 候选检查器要求 `contract_id` 与 draft 版本格式有效、顶层 DRAFT/运行时禁用、拒绝未知顶层字段、要求 VIN 处理结构完整且 `raw_vin_in_knowledge_service=false`，并要求 `decoder_system` 与 `decode_reference` 同时为空或同时为非空。车辆 DRAFT Schema 增加双向解码来源配对约束；Schema 守卫检查原始 VIN 禁止规则和配对门禁。跨引擎矩阵补充 VEH-17 至 VEH-27 场景，另新增 `docs/contracts/vehicle-vin-decision-input-matrix.md`，集中登记可信来源、字段字典、目录版本、证据新鲜度、冲突、VIN 数据流、错误契约和审批输入。

验证：Python 离线契约测试 **55/55**、客户端完整测试 **17/17**（车辆/来源 Schema 定向测试 10 项）、技术卡/原件读取后端 **38/38**、API 查询后端 **103/103**、Vite 构建 44 modules、草案守卫、编译/JSON 语法、锁文件一致性、API 运行时隔离及 `git diff --check` 均通过。所有真实来源、正式字段/版本/有效期/冲突/错误规则、VIN 解码主体及隐私/安全/法务审批仍 **BLOCKED**；DRAFT 规则不代表真实车辆适用或生产授权。

本批仅使用合成数据，不修改中台、不接入 API/运行时、不处理真实 VIN、不调用外部服务，不部署、重启、暂存、提交或推送。报告：`reports/technical-card-vehicle-vin-boundary-hardening-batch10-2026-10-23.md`。

## 来源授权跨字段一致性加固第九批（2026-10-23）

第九批完成来源授权 DRAFT Schema 与 Python 离线候选规则的跨字段一致性加固。先新增合成测试复现缺口，再修复：未知用途与非字符串输入失败关闭；记录必须保持 `approval_status=draft`、`runtime_enabled=false`；全部 `allowed_uses` 与处理范围标志双向匹配；用途/许可地域/存储地域清单检查非空、类型和重复；许可起止区间必须有序；权利主体、许可方、资产/集合范围、内容版本、授权依据类型与审核证据必须满足候选规则。

`source-rights.schema.draft.json` 的 `review.status=approved` 条件分支现在要求审核证据有效，且权利主体、许可方、资产或来源集合标识、内容版本、授权依据、许可地域、允许用途和存储地域完整。Python Schema 守卫精确核对用途枚举和处理范围字段，且验证审核状态门禁与 approved 条件。Schema 顶层仍强制 `approval_status=draft`、`runtime_enabled=false`；这些是结构/候选规则，不是真实法律授权。

验证：Python 离线契约测试 **49/49**；客户端测试 **13/13**；Schema 定向测试 **6/6**；技术卡/原件读取后端 **38/38**；API 查询后端 **103/103**；Vite 构建 **44 modules**；Python 编译、Schema JSON 语法、草案守卫、锁文件一致性、API 运行时隔离和 `git diff --check` 均通过。Python 与 Ajv 共用合成候选记录 `docs/contracts/source-rights-candidate.synthetic.test.json`，记录仅用于测试且顶层保持 DRAFT/禁用。报告：`reports/technical-card-source-rights-hardening-batch9-2026-10-23.md`。

本批仅使用合成数据，不修改中台、不接入 API/运行时、不访问真实 VIN/OSS/供应商/模型，不联网、不部署、不重启、不暂存/提交/推送。真实车辆数据契约、VIN 处理边界、来源权利链和法务/隐私/安全审批继续 **BLOCKED**。

## 车辆适用性证据一致性加固第八批（2026-10-22）

第八批继续只做知识助手侧离线契约验证。修复 `scripts/contract_draft_validation.py` 的证据检查盲区：现在会检查所有已提供的字段证据，而非只检查必需字段；可选身份字段的非 `verified` 状态、值不匹配、过期、重复证据均会阻断候选通过；未知证据字段会阻断；当 `engine_code` 与 `powertrain_code` 同时有值时，两者都必须分别有唯一且匹配的证据。Python 守卫现在要求车辆 Schema 的 `fieldEvidence.field.enum` 与 `fieldConflict.field.enum` 均与离线候选检查器的受控字段集合精确一致，防止仅检查必需字段而漏掉可选字段枚举漂移。

测试先红后绿：旧逻辑下新增的六个针对性测试失败，确认可选字段证据和枚举漂移确有漏检；修复后，新增可选字段过期证据测试也通过。最终 Python 离线契约测试 **35/35**、客户端测试 **12/12**、Vite 构建 **44 modules**、相关技术卡后端回归 **52/52** 均通过；草案守卫、Python 编译、两份 JSON Schema 语法、锁文件一致性、API 运行时隔离和 `git diff --check` 均通过。

本批没有修改 JSON Schema 正文，也没有把候选规则提升为正式契约；没有改中台、没有接入 API/运行时、没有访问真实 VIN/OSS/供应商/模型，没有联网、部署、重启、暂存、提交或推送。车辆真实数据契约、VIN 处理边界、来源授权与法务/隐私/安全审批继续 BLOCKED。报告：`reports/technical-card-vehicle-evidence-hardening-batch8-2026-10-22.md`。



## 客户端依赖锁文件离线修复与可复现验收第七批（2026-10-22）

第七批修复 `apps/client-web/package-lock.json` 与 `package.json` 不一致的问题。仅在锁文件根 `devDependencies` 加入已声明的 `ajv@^8.17.1`、`ajv-formats@^3.0.1`，新增锁定包 `ajv@8.20.0`、`ajv-formats@3.0.1` 及其四个传递依赖；没有改变任何既有非根包条目或既有依赖版本。生成前先在临时副本执行 `npm install --package-lock-only --offline --ignore-scripts`，随后使用新锁文件执行隔离 `npm ci --offline --ignore-scripts`。再将完整客户端目录（不含现有 `node_modules`/构建产物）复制到临时仓库，在其中完成离线安装、完整客户端测试与 Vite 构建。

验证：锁文件一致性 `npm ls --package-lock-only --depth=0` 通过；离线干净安装 40 个包通过；完整客户端测试 **12/12**（原工作区与隔离干净安装各一次）通过；隔离 Vite 构建 44 modules 通过；Python 契约测试 **28/28**；相关技术卡后端回归 **52/52**；Python 编译、JSON Schema 语法、契约守卫、API 运行时隔离和 `git diff --check` 均通过。未联网、未运行安装脚本、未覆盖工作区 `node_modules`、未清理 npm 缓存。

本批只修改客户端锁文件和本仓库交接/下一步/报告文件；不改中台、不接入 API/运行时、不访问真实 VIN/OSS/供应商/模型、不部署、不重启、不提交/推送。车辆正式契约、真实来源授权、隐私/安全和法务审批仍 BLOCKED。完整报告：`reports/technical-card-dependency-lock-offline-batch7-2026-10-22.md`。



## 来源许可 Schema 失败关闭加固第六批（2026-10-22）

第六批只在知识助手仓库扩展离线契约校验：来源许可 DRAFT Schema 增加跨字段门禁，非 `approved` 的审核状态必须没有 `allowed_uses` 且不能启用任何处理范围；`approved` 状态必须有非空审核角色、时间与决定引用；七类允许用途与对应处理范围必须双向一致。Ajv 合成测试覆盖待审状态伪装为许可、处理范围提前开启、审核证据缺失及用途/范围不一致；Python Schema 守卫会检测关键门禁被移除。验证：Python 契约测试 **28/28**、独立 Schema 测试 **5/5**、完整客户端测试 **12/12**、相关技术卡后端回归 **52/52**、Vite 构建、Python 编译、运行时隔离和 `git diff --check` 均通过。

第六批发现的依赖复现问题已由第七批解决：`apps/client-web/package-lock.json` 现在包含 `ajv`、`ajv-formats` 及传递依赖，锁文件一致性检查与隔离离线 `npm ci`、完整客户端测试和 Vite 构建均通过。详见 `reports/technical-card-dependency-lock-offline-batch7-2026-10-22.md`。

本批不修改中台、不接入 API/运行时、不访问真实 VIN/OSS/供应商/模型、不部署、不重启、不提交/推送。Schema 仍为 DRAFT 且运行时禁用；真实车辆数据契约、来源授权、隐私与法务审批继续 BLOCKED。报告：`reports/technical-card-contract-hardening-batch6-2026-10-22.md`。



## JSON Schema 契约草案与自动化测试第五批（2026-10-22）

第五批新增 `docs/contracts/vehicle-applicability.schema.draft.json`、`docs/contracts/source-rights.schema.draft.json` 和 `apps/client-web/tests/contract-schema.test.mjs`。两份 JSON Schema 均为 Draft 2020-12，显式标记 `DRAFT`、`runtime_enabled=false`，并在实例层强制 `approval_status=draft`、`runtime_enabled=false`。Python 离线检查器新增 Schema 标记与候选枚举一致性守卫。验证：Python 离线测试 **27/27**、客户端完整测试 **12/12**（新增 Schema 测试 5 组）、相关技术卡后端回归 **52/52**、Python 编译、草案保护检查、运行时隔离检查和 `git diff --check` 均通过。完整报告：`reports/technical-card-contract-json-schema-batch5-2026-10-22.md`。

本批仍不修改中台、不接入 API/运行时、不访问真实 VIN/OSS/供应商/模型服务、不部署、不重启、不提交/推送。Schema 仅验证结构，不能认定实车适用或资料获授权。正式契约继续 BLOCKED，等待车辆域/中台、隐私/安全、资料负责人/采购/权利人及法务的正式决策。



## 离线契约校验与样例测试第四批（2026-10-22）

第四批新增 `scripts/contract_draft_validation.py` 离线候选规则检查器、`scripts/tests/test_contract_draft_validation.py` 合成数据测试及 `docs/contracts/offline-contract-test-matrix.md`。离线测试 **25/25**、相关技术卡后端回归 **52/52**、草案保护检查和 `git diff --check` 均通过。车辆检查覆盖必需字段、字段级证据、状态、值匹配、过期、冲突与重复证据；授权检查覆盖状态、资产/版本范围、授权依据、有效期、地域、用途、处理范围与审核记录。**检查器不被 API 运行时导入，任何合成样例通过都返回 `production_use_allowed=false`。** 完整报告：`reports/technical-card-contract-offline-validation-batch4-2026-10-22.md`。

本批仍不改中台、不接入运行时、不外呼、不部署、不重启、不提交/推送。正式契约仍 BLOCKED，待车辆域/中台责任人、资料负责人、权利人/供应商、法务及安全负责人提供并批准真实来源与授权范围。

## 跨系统契约准备第三批（2026-10-22）

第三批完成了实车适用性与资料来源许可两份**未批准草案**、机器可读示例和责任人决策登记表；完整报告：`reports/technical-card-contract-preparation-batch3-2026-10-22.md`。关键事实已核对：目录树只有品牌/车系与系列候选元数据，缺少统一的字段级实车核验来源/有效期/冲突契约；原件索引 307 条只有定位元数据，没有授权依据或允许用途。草案示例均为 `approval_status=draft`、`runtime_enabled=false`，没有接入运行时代码。验证：后端相关 52/52、前端 7/7、Vite 构建、JSON 草案守卫与 `git diff --check` 均通过。

阻塞：车辆目录/中台责任人尚未批准字段与可信来源；资料负责人、权利人/供应商、法务及安全负责人尚未提供真实许可记录、允许用途与实际处理路径。两份契约均保持 BLOCKED；不访问中台仓库，不执行 VIN/OSS/供应商/模型外呼，不部署、重启、提交或推送。下一步等待责任人书面决定后，再另行评审接口融合与许可门禁。

## 动态维修技术卡知识侧第二批（2026-10-22）

第二批已在现有知识助手仓库完成：新增真实 Chrome/Vue Router 自动化测试，覆盖车系/品牌切换、维修意图变化、旧卡立即失效及旧请求晚返回 fencing；API/前端补齐目录年款、动力、发动机、细分变体缺失提示，并新增独立的实车适用性与来源许可状态。相关回归 Python **251/251**、前端 **7/7**（含浏览器测试）、Vite 构建和 `git diff --check` 均通过。真实索引 23,565 chunks、307 条原件索引；AION Y 页图验证成功，AION V 197 份原件。最终真实浏览器截图：`gui-test-screenshots/technical-card-batch2-rights-final-2026-10-22.png`。完整记录：`reports/dynamic-technical-card-batch2-2026-10-22.md`。

边界：原件索引没有许可/授权字段；当前目录缺少 AION V/Y 的年款、动力、发动机和细分变体。API 明确返回 `source_rights_review=not_recorded` 与 `applicability=conditional`，不推断合法使用权或实车适用性。未改中台、未部署、未推送、未执行真实 OSS 外呼。现存 8080 服务未重启，不能假定已加载本轮代码。

## 动态维修技术卡知识侧第一批（2026-10-22）

已在本仓库完成源码修复与隔离本地验收：无车系拒绝检索、未核验证据不标“资料可用”、配置候选提示、受限原件状态、Vue 切车清除旧卡与演示边界。完整 Python 249/249、定向 45/45、Node 6/6、Vite 构建、diff 检查通过；真实本地索引 23,565 片段，埃安 Y 两张页图成功，埃安 V 197 原件，隔离 Chrome 页面截图成功。当前旧 8080 服务未重启；不要误将旧服务输出视为修改后状态。详细记录：`reports/dynamic-technical-card-batch1-2026-10-22.md`。未推送、未部署、未修改中台。

## WebCodex Connection Verified (2026-10-22)

The real checkout already existed on Windows computer `坚定信念勤奋工`, in its
`Ubuntu` distribution as Linux user `hj`. Source recovery was unnecessary; Git
HEAD `8bb95e60f02bcdc217beb335855826db315ee35e` and all pre-existing changes were
preserved. The previously connected `dev` / `Ubuntu-24.04` Runner belongs to a
different Windows computer, `业精于勤`; its filesystem is separate.

A new Runner on the source computer now uses the existing WebCodex Server and
Tunnel on `业精于勤`. Verified identifiers and configuration:

- Runtime project: `agent:wsl-hj-knowledge:repair-knowledge-assistant`.
- Root and sole allowed root: `/home/hj/projects/repair-knowledge-assistant`.
- Runner: `wsl-hj-knowledge`, running as `hj`, with `allow_cwd_anywhere=false`.
- WebCodex CLI/Runner: `0.4.6`, source `5072608fe74b2bfa6e8f208515c04242f475582f`,
  installed at `/home/hj/.local/opt/webcodex/0.4.6/`; official release checksum verified.
- Enabled user service: `webcodex-runner-knowledge-assistant.service`.
- Runner config: `/home/hj/.config/webcodex-knowledge/http_192.168.31.75_18080/dev/runner.toml`
  (mode `0600`; credentials stay outside this repository).
- Server LAN URL: `http://192.168.31.75:18080`. A Windows administrator approved
  forwarding to the Server's existing `127.0.0.1:8080`; firewall rule
  `WebCodex-KnowledgeRunner-LAN` permits source `192.168.31.68` only.

Enrollment used a device-bound one-time pairing code. WebCodex reports the new
Runner online and the project registered; real `read_files` returned this
checkout's README/handoff, and Runner execution confirmed its root, Git HEAD,
existing dirty state and `.venv` Python `3.14.4`. This verifies the connection,
not application, cloud, ingestion or deployment readiness.

Both computers and the source Ubuntu environment must remain running. If either
LAN address changes, update the forwarding/firewall rule and Runner Server URL.
Check the local Runner with `systemctl --user status webcodex-runner-knowledge-assistant.service`.
Windows forwarding script on the Server computer:
`C:\Users\55036\AppData\Local\WebCodexLauncher\Enable-KnowledgeRunner-LAN.ps1`
(use `-Undo` as administrator to remove its forwarding and firewall rule).

## Repository Recheck And Index Integrity (2026-10-18)

Resumed from the actual WSL checkout, startup documents, source/tests and local
Git history. The latest local commit at startup was `8bb95e6`; the delivered
knowledge-side work includes full-market catalogs, scoped evidence/original
lookup and the two technical-card batches described below. Earlier deployment,
parent-repository and acceptance entries remain dated records, not fresh runtime
verification. Existing uncommitted documents, components, design files and
screenshots were preserved; this session did not resume third-party login or
collection, start an ingestion batch, or change remote/cloud resources.

Focused follow-up: original-index integrity now fails explicitly instead of
claiming there are no materials. Missing/unreadable/non-UTF-8 JSONL, invalid JSON
or malformed records raise a server-side index error. `/raw-docs/search` returns
HTTP 500 for these faults (invalid user scope still returns 400); technical-card
originals report `error`, preserving separately available cited evidence as a
partial card. A valid empty index or a valid query with no matches still means
`missing`. Cache identity includes resolved path, nanosecond timestamps and size;
failed reloads do not return stale/partial rows, and repairs reload without a
restart. Source index files themselves were not rewritten.

Fresh isolated local HTTP verification against the current real dataset:

- API loads 23,565 chunks; the complete raw index validates all 307 rows.
- AION Y `识别信息`: strict brand/model/doc-type filters, two PDF evidence
  items from pages 1 and 2, source URIs preserved, both PNG endpoints return 200;
  five matching historical originals use the valid Chinese `埃安/y` path.
- AION V repair manuals: evidence `missing`, originals `ready` with 197 indexed
  documents, card `partial`; no cross-vehicle evidence substitution.
- SHA-256 unchanged before/after for the raw index, combined chunk index and
  full-market/NEV vehicle seeds. Originals were listed, not downloaded or parsed.
- Final backend regression 248/248 passed with zero unexpected real cloud
  commands under the subprocess guard; frontend node tests 5/5, Vite build and
  `git diff --check` passed. Verification details, exact
  backend commands and remaining limits: `reports/raw-doc-index-integrity-2026-10-18.md`.

Regression isolation issue found in this session: existing `/sync`,
`/parse-latest` and `/tasks` smoke tests invoked real OSS/worker operations.
The first broad run was stopped. It downloaded local chunk/mapping caches and
a task report/HTML; HTML is unsupported, so no new normalized/chunk/status
parse outputs were produced. Main index/seed hashes remained unchanged.
These three tests now explicitly mock cloud operations and assert both success
and failure. Five fixture-only deletion/entity tests also mock missing-source
downloads. The downloaded cache data was retained; generated CLI reports were
moved outside the checkout. Do not use the aborted run as acceptance proof.

## Parent Product Integration (2026-10-09)

The user confirmed that this knowledge assistant is an embedded capability of
`repair-ai-middle-platform`, the repair-shop AI business platform. The parent
product's authoritative repository is `/home/hj/work/repair-ai-middle-platform`;
this knowledge service's repository remains
`/home/hj/projects/repair-knowledge-assistant`.

The parent repository's `AGENTS.md`, `docs/MODULE_OWNERSHIP.md`, and
`docs/knowledge_gateway_integration.md` confirm the boundary. Its
`admin_web/src/views/Knowledge/index.vue` calls its internal knowledge gateway;
the gateway integrates this external knowledge service. Business-entry and asset
integration work belongs there; this repository owns its evidence capability.
Existing clients, manuals, catalogs, and retrieval behavior are preserved.

For middle-platform work, recover current state from its own `AGENTS.md`,
`docs/CURRENT_SPRINT.md`, source/tests, and Git diff. Historical standalone-web
and deployment notes below are dated records of this knowledge service, not the
current authority for the parent product. This boundary check did not verify or
change live deployment state.

## Codex with ChatGPT Connection (2026-10-11)

First configuration completed against the authoritative WSL repository through
its Windows UNC path. Connector: `Codex with ChatGPT · repair-knowledge-assistant`;
workspace identity: `865532d0615c`. The dedicated ChatGPT Project uses project-only
memory with library access disabled; its instructions name this connector only.
C2C settings and pairing credentials remain outside the repository.

Verified in the project's first ChatGPT conversation: `workspace_info` returned
`repair-knowledge-assistant`; `read_file` read lines 1-45 of `README.md` and
`docs/project-system/PROJECT_CONSTITUTION.md`, returning the correct headings
and total line counts (152 and 120). Local connection health passed.

Known boundary: the Windows-hosted connector reports `git.isRepo=false` and
`projectType=unknown` for the WSL UNC root, although WSL Git confirms this is a
repository. File access is verified; Git/diff review through this connector is
not yet verified. Continue running development, Git and tests in WSL.

## Current Goal

Build a small real working loop before expanding to the full 100GB repair-material
system:

1. Upload repair files from a web page to Aliyun OSS.
2. OSS upload triggers Aliyun FC.
3. FC writes an ingest task report.
4. Parser worker parses the uploaded document.
5. Chunker creates searchable repair knowledge chunks.
6. Query API syncs/searches chunks.
7. Web page lets repair workers upload, parse, sync, and query.

Target example query:

```text
2020 BMW B48 oil capacity
```

Expected verified answer from the current smoke data:

```text
Capacity with filter: 5.25 L
```

## Cloud Settings

- Aliyun region: `cn-beijing`
- OSS endpoint: `oss-cn-beijing.aliyuncs.com`
- OSS bucket: `repair-knowledge-dev`
- FC service: `repair-knowledge`
- FC function: `process-materials`
- FC runtime: Python 3.10
- FC handler: `index.handler`
- Aliyun CLI in WSL: `aliyun` or `~/.local/bin/aliyun`

Current public ECS deployment verified as of 2026-05-28:

- Aliyun ECS public IP: `8.140.213.174`
- ECS OS: `Ubuntu 22.04`
- Main public domain plan is active under `xinhangjia.cn`
- Public subdomains now in use:
  - `www.xinhangjia.cn`: simple landing page
  - `admin.xinhangjia.cn`: static admin frontend from the other project
  - `repair.xinhangjia.cn`: mechanic-facing repair knowledge web
  - `api.xinhangjia.cn`: query API health/public API entry
- Server-side key paths:
  - static repair web root: `/var/www/xhj-repair`
  - static admin web root: `/var/www/xhj-admin`
  - landing page root: `/var/www/xinhangjia`
  - deployed query API app root: `/opt/repair-knowledge-assistant`
  - nginx site config: `/etc/nginx/sites-available/xinhangjia.conf`
  - API log: `/var/log/repair-query-api.log`

Do not commit or paste secrets. The local Aliyun CLI is already configured on the
user's machine.

## Network Note

- General internet access may be available during development.
- GitHub remote connectivity is controlled separately and may be disabled even
  when other external network access works.
- Before running `git push`, `git pull`, or other GitHub remote operations,
  explicitly confirm that GitHub remote access has been enabled by the user.

## Important Local Paths

Local WSL migration confirmed on 2026-10-05:

- The same machine's Ubuntu distribution has been migrated in full.
- Running virtual disk: `D:\WSL\Ubuntu\ext4.vhdx` (WSL registration checked).
- Direct cold startup from D: is confirmed by the user; the old C-drive
  compatibility disk link is no longer required.
- Linux paths remain unchanged; the project root below is still the main
  development, Git, test, and build repository. Do not move it to `/mnt/d/...`.
- `D:\WSL\Backups` contains complete backups, not the running distribution
  or the main source repository. Keep backups intact.
- WSL program components remain on C: and must be retained.
- Docker must be checked independently. On 2026-10-05, neither the Ubuntu nor
  Windows command lookup found a Docker CLI; Ubuntu's `docker.service` and
  `containerd.service` were `not-found`. Do not assume container readiness.
- Local environment, backup/recovery boundaries, and startup quality gates:
  `docs/operations/local-wsl-environment.md`.
- Post-migration local validation passed: API tests `103 / 103`, remaining
  architecture regression `73 / 73`, web acceptance `12 / 12`, manual links
  `14 / 14`, PDF readiness, frontend build, and diff checks. Current local
  API loads `23565` chunks. Details and test scope limitations:
  `reports/local-wsl-migration-validation-2026-10-05.md`.

- Current Ubuntu project root:
  `/home/hj/projects/repair-knowledge-assistant`
- Preferred Python runtime:
  `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`
- Web app:
  `/home/hj/projects/repair-knowledge-assistant/apps/web-repair/index.html`
- Query API:
  `/home/hj/projects/repair-knowledge-assistant/services/api-query/src/api_query/app.py`
- FC ingest function:
  `/home/hj/projects/repair-knowledge-assistant/services/fc-oss-ingest`
- Parser worker:
  `/home/hj/projects/repair-knowledge-assistant/services/worker-parser`
- Cloud scripts:
  `/home/hj/projects/repair-knowledge-assistant/infra/aliyun`
- WSL PDF runtime check:
  `/home/hj/projects/repair-knowledge-assistant/scripts/check_pdf_runtime.py`

## Codex Access And Model Policy

When working from Codex on this machine, treat Ubuntu / WSL as the primary runtime
environment and run project commands there:

```powershell
wsl -d Ubuntu --cd /home/hj/projects/repair-knowledge-assistant --exec bash -lc 'pwd; git rev-parse --show-toplevel; git status --short'
```

Replace the shell body with the task's Linux command, keeping this Windows entry
point. Record existing Git changes before editing and preserve them.

Use the smallest capable model for each task while preserving engineering quality.

- Strong model: architecture decisions, cross-module changes, Aliyun OSS/FC
  deployment work, difficult debugging, retrieval quality, chunking strategy,
  schema design, and final review before important milestones.
- Medium or coding model: bounded implementation tasks, adding API endpoints,
  fixing tests, small frontend changes, parser/chunker rule improvements, and
  normal day-to-day engineering.
- Small or cheap model: summarizing logs, drafting documentation, compressing
  context, extracting TODOs, and rewriting notes.

Token-saving rules:

- Start new sessions by reading only `PROJECT_HANDOFF.md`, `NEXT_STEPS.md`,
  `docs/codex-workflow.md`, and files directly related to the current task.
- Do not paste full chat history into prompts.
- Keep durable project state in `PROJECT_HANDOFF.md`.
- Keep immediate task order in `NEXT_STEPS.md`.
- After meaningful progress, update this file with verified facts only.

## Unified Deployment Handoff

Verified project-management decision as of 2026-05-29:

- Unified ECS deployment ownership is now intentionally delegated to
  `Claude Code` from the `repair-ai-middle-platform` side.
- The canonical unified deployment document for cross-project ECS/Nginx/systemd
  work is:
  `/home/hj/projects/repair-knowledge-assistant/DEPLOYMENT_MASTER.md`
- `CODEX` remains responsible for `repair-knowledge-assistant` code, retrieval,
  API behavior, web UI, and repair-manual route continuity, but is not the
  overall deployment orchestrator for both projects.

Cross-project deployment rule:

- If a future deployment session needs to touch both
  `repair-knowledge-assistant` and `repair-ai-middle-platform`, direct that
  session to read `DEPLOYMENT_MASTER.md` first.
- Protect current repair public routes during any unified deployment:
  - `repair.xinhangjia.cn`
  - `api.xinhangjia.cn`
  - `/kb/api/`
  - `/manual-viewer/`
  - `/manual-open/`
  - `/manuals/`
  - `/documents/`
  - `/page-images/`

## Current Web And Retrieval State

Public deployment state verified as of 2026-05-28:

- `repair.xinhangjia.cn` is now live behind Nginx and serves the `apps/web-repair`
  frontend from `/var/www/xhj-repair`.
- Public frontend API base is fixed to same-origin reverse proxy:
  `window.REPAIR_API_BASE = "/kb/api"`.
- Public query API health is reachable at:
  `http://repair.xinhangjia.cn/kb/api/health`
  and
  `http://api.xinhangjia.cn/health`
- Current public query API reported:
  - `status: ok`
  - `chunk_count: 21021`
  - chunks path:
    `/opt/repair-knowledge-assistant/data/cloud-search/combined_chunks.jsonl`
- Public/manual proxy routes verified through Nginx:
  - `/kb/api/`
  - `/manual-viewer/`
  - `/manual-open/`
  - `/manuals/`
  - `/documents/`
  - `/page-images/`
- Manual/PDF assets required for whole-manual access are present on ECS under:
  - `/opt/repair-knowledge-assistant/data/web-parse-latest`
  - `/opt/repair-knowledge-assistant/data/registry`
- Frontend cache-hardening changes were applied for the public site:
  - `apps/web-repair/config.js` uses `/kb/api`
  - `apps/web-repair/sw.js` excludes dynamic API/manual routes from cache
  - service-worker cache key was bumped to force stale shell replacement
  - `apps/web-repair/app.js` now triggers service-worker update on load
  - public placeholder text no longer defaults to `127.0.0.1:8080`
- Public result cards now show evidence text directly instead of hiding it in
  collapsed details.
- The manual reading page issue was traced to missing ECS PDF preview/runtime
  dependencies. The following were installed on ECS and verified:
  - `poppler-utils`
  - `fonts-noto-cjk`
  - `fontconfig`
- After installing those packages, public/manual viewer behavior was reverified:
  - `manual-viewer` can render PDF page previews as PNG
  - query API now returns `page_images` for PDF evidence
  - prior warning about missing Chinese PDF render fonts is cleared when the
    browser fetches fresh API results
- Example repaired document that now renders page preview correctly:
  `ssp489_q5混合动力_cn-20260521131604-2ccc1a81.pdf`

Verified as of 2026-05-18:

- The local web flow is now fully usable for iterative testing on:
  `http://127.0.0.1:8000`
- Additional verified local debug entry as of 2026-06-06:
  - repair web frontend: `http://127.0.0.1:8010`
  - local repair API: `http://127.0.0.1:8081`
  - use this alternate pair when `127.0.0.1:8000` is occupied by another local
    project on the user's machine
- Verified browser loop:
  1. upload source file
  2. parse latest task
  3. sync cloud chunks
  4. query evidence
  5. switch task context from the task list
- The web UI now includes:
  - upload / parse / sync / query busy states
  - auto-refreshing task list
  - task summary counts
  - clickable task cards
  - task-context panel showing whether metadata came from latest parse or historical backfill
  - query filters for `system`, `doc_type`, and `dtc`
- Task detail API now exists:
  - `GET /tasks`
  - `GET /tasks/{task_id}`
- Historical parsed tasks without embedded metadata are backfilled from local cached
  registry/manual metadata when possible.

Verified locally on 2026-06-08 for core-entity retrieval hardening:

- The repair-entity synonym registry now also covers `高压互锁` / `HVIL`
  in addition to the earlier `起动型铁电池`, `CAN通信`, `ECU端子图/端子表`,
  and `恒定减速度` query families.
- `services/api-query` regression coverage now proves the core-entity gate:
  - blocks broad-only `高压` overview matches for `高压互锁`
  - keeps exact `高压互锁回路` evidence pages
  - preserves prior `CAN通信` gate behavior and retrieval trace recording
- Local document deletion flow is now available in the query API:
  - `POST /documents/delete`
  - accepts `document_id`
  - removes registry record, local parse artifacts, local per-document search files,
     combined chunk/material indexes, and attempts OSS cleanup for raw/normalized/chunk/
     material-mapping/parse-status objects
- The local web task list now exposes a `删除资料` button for each task card:
  - frontend resolves parsed task detail first
  - delete request prefers `source_uri` to avoid the upload-registry-id vs parser-id mismatch
  - current cache-bust build id: `20260606-document-delete-v14`
- Important implementation note for deletion:
  - upload registry `document_id` and parser output `document_id` are not guaranteed to
     be identical
  - deletion therefore expands by `source_uri` and discovered parse artifacts instead of
     trusting only one id
  normalized documents when available.
- Verified local pipeline change as of 2026-06-06:
  - visual PDF watermark removal is no longer handled online inside this project
  - the attempted in-system cleaned-PDF generation was reverted because it
    damaged page layout and made whole-manual reading unusable
  - current final rule:
    - upload / storage / parse / whole-manual reading all stay on the original PDF
      upload chain
    - retrieval still keeps text-level watermark cleanup during extraction only
    - if a visually cleaned PDF is required, process it offline first and then upload
  - local document/manual open fallback was also verified:
    - when `manual-viewer` or document-library `查看资料` cannot find the PDF in
      local cache, the API now resolves the matching registry record and
      downloads the canonical/manual/original OSS object back into
      `data/web-parse-latest/manual-cache/` before serving the viewer
    - this specifically fixes the local error:
      `{"error":"Manual PDF not found in local cache."}`
      when opening manuals from the deletion/document-library area
- Metadata inference has been strengthened in `infra/aliyun/cloud_parse_worker.py`
  to better detect NEV taxonomy fields, `brand`, `year`, `model`, `system`,
  `dtc`, and improved `doc_type` heuristics.
- The current retrieval layer now accepts structured filters for:
  - `brand`
  - `year`
  - `model`
- Verified local retrieval/API guardrail as of 2026-06-08:
  - the core-entity gate for `起动型铁电池` is now active in the query API
  - broad-only weak matches such as pages that mention generic battery terms but
     not the requested starter-LFP battery entity are filtered out before
     mechanic-facing evidence is returned
  - when this gate blocks all candidate evidence, the API now returns
     `insufficient_evidence`, emits verification issue
     `core_entity_not_found_in_evidence`, and includes a clarification message
     instead of showing unrelated pages
  - retrieval traces now also record:
    - matched `core_entities`
    - pre/post core-entity filter candidate counts
    - whether the core-entity gate blocked all candidates
  - the same guardrail pattern is now locally covered for:
    - `CAN通信`
    - `ECU端子图` / `ECU端子表`
  - `CAN线` was intentionally rejected as a core synonym because it was too broad
    and matched generic line-harness pages
  - `engine`
  - `system`
  - `doc_type`
  - `dtc`

Current vehicle taxonomy state verified as of 2026-05-19:

- The active taxonomy file is `config/taxonomy/nev.cn.json`.
- The taxonomy scope is China domestic new-energy vehicles only:
  `BEV`, `PHEV`, `EREV`, and `FCEV`.
- ICE, diesel, gasoline, and non-plugin HEV vehicles are intentionally out of
  the main taxonomy scope.
- Human-facing taxonomy fields use Chinese names while stable internal keys
  remain English, for example `brand_id`, `series_id`, and `energy_type`.
- Parser taxonomy inference is content-first. Upload path brand folders are
  used for conflict detection, not as the primary classification source.

Current WSL PDF runtime state verified as of 2026-05-19:

- `scripts/check_pdf_runtime.py` now passes in WSL.
- Python PDF modules available: `pypdf`, `reportlab`.
- Poppler commands available: `pdfinfo`, `pdftotext`, `pdftoppm`.
- Real PDF extraction quality still varies by source document:
  - `data/cloud-parse-worker/ea888第二代发动机详解-20260518195936-090e17da.pdf`
    has usable text extraction samples.
  - `data/web-parse-latest/2.0升汽油发动机-cvja-20260518200748-899e3221.pdf`
    currently extracts mostly garbled text and is not a good retrieval-quality
    acceptance sample.

Verified local web-debug issue and fix as of 2026-06-06:

- The upload classification panel ("资料归属声明") can appear empty even when
  `catalog/upload-schema` is healthy if the local frontend bundle is stale or
  the local page is pointing at the wrong API port.
- Real root cause verified on this machine:
  1. `apps/web-repair/app.js` local port inference was wrong for `8010`, so the
     page did not actually call the intended `8081` API.
  2. the local web shell/service-worker cache preserved older frontend bundles,
     which hid the fix until cache-busting asset versions were bumped.
  3. a prior frontend edit had also dropped `loadUploadSchema()` from the local
     page initialization path, which prevented upload schema loading even when
     the API was healthy.
- Verified fix:
  - restore `loadUploadSchema()` during frontend initialization
  - restore local initialization calls for health polling, catalog status, and
    task refresh
  - correct local port inference so `8000 -> 8080` and `8010 -> 8081`
  - bump `apps/web-repair/index.html`, `apps/web-repair/sw.js`, and
    `apps/web-repair/app.js` cache/build versions to force a fresh bundle
- When this symptom reappears, first verify:
  - `http://127.0.0.1:8010/`
  - `http://127.0.0.1:8081/catalog/upload-schema`
  - whether the browser fetched the latest `app.js` / `sw.js` asset versions

## MVP Baseline Locked

Baseline: `mvp-web-baseline-2026-05-24`

As of 2026-05-24, the local web MVP is frozen as the current baseline. Do not
expand scope unless a new issue is P0/P1 for the frozen mechanic loop.

Verified baseline checks:

- `services/api-query` unit tests: `70 / 70`
- web acceptance cases:
  `.venv/bin/python scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080`
  passes `12 / 12`
- manual link checks:
  `.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080`
  passes `14 / 14`
- duplicate upload panel actions:
  `node scripts/check_duplicate_panel_actions.mjs` verifies continue / reuse /
  cancel behavior
- local web loop:
  `scripts/start_local_web_loop.sh` starts API on `127.0.0.1:8080` and web on
  `127.0.0.1:8000`

Locked MVP behaviors:

- Query acceptance set is fixed in
  `data/benchmark/web_repair_acceptance_cases.jsonl`.
- Whole-manual opening uses a stable `/manual-open/...` HTML wrapper before
  direct PDF navigation, with PDF preview, current-page PDF open, and download
  links.
- `/manuals/...` serves PDF as `inline`, supports HTTP `Range`, and keeps
  `?download=1` for attachment download.
- `file://` launches of the web UI redirect to `http://127.0.0.1:8000/` before
  form submission can fall back to local-file navigation.

Post-baseline change rule:

- Accept P0 fixes: upload/query/manual-open main loop broken, accepted evidence
  cannot be retrieved, or existing launch checks fail.
- Accept P1 fixes: result could materially mislead a mechanic.
- Defer UI polish, broad catalog expansion, OCR architecture work, ranking
  tuning beyond the fixed acceptance set, and new feature panels until after
  MVP launch review.

Current PDF/OCR parser state verified as of 2026-05-23:

- WSL OCR runtime is now available:
  - `tesseract 5.5.0`
  - Tesseract languages verified: `chi_sim`, `eng`
  - Python packages verified in `.venv`: `pytesseract`, `pdfplumber`,
    `cryptography`
- `packages/document-parser/document_parser/parser.py` now supports:
  - AES-encrypted PDF fallback without crashing `parse-latest`
  - OCR fallback for PDF pages whose extracted text is empty or extremely short
  - page-level OCR instead of whole-document OCR when possible
  - lower OCR render DPI and small parallelism for faster scanned-PDF parsing
  - page-level OCR cache for repeated parsing of the same PDF pages
- `infra/aliyun/cloud_parse_worker.py` now backfills NEV taxonomy metadata from
  canonical upload paths such as:
  `raw/brand/<brand>/series/<series>/system/<system>/doc_type/<doc_type>/...`
- Verified `AION Y` parse outcomes from the local loop:
  - `1.1.1-如何使用本手册`: `4` pages, `37` chunks
  - `1.1.2-识别信息`: `2` pages, `19` chunks
  - `1.1.3-维修说明`: `6` pages, `2` chunks
  - `1.1.4-警告和注意事项`: `11` pages, `215` chunks
  - `1.1.5-电路故障维修`: `6` pages, `85` chunks
- A previous zero-chunk bug in page-level OCR was caused by an incorrect
  assumption about `pdftoppm` output names (`-1.png` vs `-01.png`). This is now
  fixed and covered by regression tests.
- Query API acceptance is currently green again on the local MVP loop:
  - `scripts/run_web_acceptance_cases.py --api-base http://127.0.0.1:8080`
    now passes `12 / 12`
  - exact repair-code queries such as `C113486` and `B1FCD17` no longer auto-add
    incorrect vehicle-brand filters from accidental catalog alias matches
  - the fix is intentionally narrow in `services/api-query/src/api_query/app.py`:
    exact repair-code queries skip vehicle filter suggestion/override, while
    normal vehicle queries such as `埃安Y 识别信息` still keep vehicle suggestions

Important current limitation:

- Structured filters are now wired through the API and web UI.
- Retrieval quality on the local demo still depends on sample coverage and
  metadata inference quality, but no longer depends on a mixed old/new demo
  dataset state.
- The NEV taxonomy is a stable scaffold and seed catalog, not yet a complete
  MIIT catalog import.
- Automotive exact-entity extraction has started in the chunker. New chunks can
  record `metadata.extracted_entities` for DTCs, terminal IDs, pin IDs,
  connector IDs, fuse IDs, relay IDs, ground points, splice IDs, wire colors,
  wire sizes, ECU IDs, and page codes. The local retriever includes these entity
  values in searchable text and exact-match scoring. Existing cloud chunks must
  be re-parsed or re-synced before they contain this new metadata.
- A lightweight document registry foundation now exists for the precision
  material lookup loop. Uploads can include manual classification fields
  (`brand`, `model`, `year`, `system`, `doc_type`, `version`, `title`), the API
  writes `data/registry/document_registry.jsonl`, classified uploads use a
  canonical raw path when enough fields are present, and query evidence/material
  units can include a `document` summary with an entire-manual link.
- The product direction is retrieval-first and token-conscious. Ordinary
  mechanic lookup should return original source pages, page numbers, and
  whole-manual links without calling Bailian. Bailian should be used only for
  explanation or complex diagnosis after retrieval has selected a small set of
  high-quality evidence pages/chunks.
- WSL Chinese PDF page rendering has been fixed by installing `fonts-noto-cjk`.
  `scripts/check_pdf_runtime.py` now reports a usable CJK render font:
  `Noto Sans CJK SC`. Cached page images under `data/page-images/` were cleared
  so page previews can be regenerated with the correct font.

## Current Implementation State

This project is not yet production complete. It is in an MVP/small-loop stage.

Working now:

- Local repair-aware parser/chunker for sample text and simple PDF inputs.
- Local JSONL retriever.
- Local query API on `127.0.0.1:8080`.
- Browser web page for repair workers.
- Upload from web/API to Aliyun OSS.
- OSS -> FC trigger that creates ingest task reports.
- Local parser worker that consumes latest OSS ingest report.
- Local sync from OSS `chunks/` into `data/cloud-search/combined_chunks.jsonl`.

Not finished yet:

- Real vector database integration.
- Bailian answer-generation integration.
- Production browser direct upload with STS.
- Full 100GB batch ingestion.
- OCR-heavy PDF/image/table extraction quality hardening.
- User login, permissions, audit logs, and mobile App.
- Production deployment of the web/API service.

Current known parser limitations after the OCR fix:

- Pure scanned large PDFs are still slower than text PDFs because OCR remains
  the dominant cost.
- The current speed optimization reduces unnecessary OCR, but does not yet show
  page-level progress in the web UI.
- OCR quality still depends on source clarity and may misread tables, warning
  icons, or dense schematic pages.

## Verified Pipeline

The real Aliyun small loop has been verified:

1. Local web/API uploads `.txt` and small `.pdf` files to OSS.
2. OSS trigger watches `raw/` uploads without a hardcoded `.txt` suffix.
3. FC writes ingest reports under:
   `oss://repair-knowledge-dev/reports/ingest-tasks/`
4. Local parser worker reads the latest ingest report, downloads the source file,
   then writes:
   - `normalized/*.json`
   - `chunks/*.jsonl`
   - `reports/parse-status/*.json`
5. Local sync downloads cloud chunks to:
   `data/cloud-search/combined_chunks.jsonl`
6. Local query returns evidence from synced chunks.

Current local API port:

```text
http://127.0.0.1:8080
```

Verified alternate test port:

```text
http://127.0.0.1:8090
```

Current launcher:

- Primary entrypoint: `./scripts/start_cloud_web.sh` from WSL

Current verified local regression state:

```text
python3 -m unittest infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py -> 25 tests passing
```

Latest verified local dataset state:

```text
2026-05-18 data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl rebuilt from current pipeline
rebuilt_documents: 14
combined_chunks: 34
skipped_sources: 0
```

Latest verified retrieval/filter regression state:

```text
python3 scripts/check_filter_regression.py -> PASS
python3 -m unittest packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py -> 15 tests passing
```

Known verified objects:

- Full strict cloud smoke upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48-oil-service-smoke-20260517190735.txt`
- Web upload smoke:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/upload-smoke-20260517.txt`
- API upload smoke after fixing web upload:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/api-upload-test.txt`
- PDF upload smoke:
  `oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf`

Known verified query result:

```text
Question: 2020 BMW B48 oil capacity
Answer/evidence text: Capacity with filter: 5.25 L
verification.status: verified
confidence: 0.9
```

## Latest Verified PDF Small-Loop

```text
2026-05-18 17:08 +0800
upload pdf -> OSS -> FC ingest report -> parse latest -> sync chunks -> query
source_uri: oss://repair-knowledge-dev/raw/bmw/2020/b48/b48-pdf-smoke.pdf
task_id: tsk_repair_knowledge_dev_raw_bmw_2020_b48_b48_pdf_smoke_pdf_e72d48eb6d89e2cd840ba7f39e26e96e
normalized_uri: oss://repair-knowledge-dev/normalized/doc_b48_pdf_smoke.json
chunks_uri: oss://repair-knowledge-dev/chunks/doc_b48_pdf_smoke.jsonl
chunk_count after parse: 1
chunk_count after sync: 17
query trace verification: verified (0.9)
```

## Latest Catalog Architecture State

Verified as of 2026-05-20:

- AGENTS.md is now the first AI-session operating manual.
- docs/project-system/README.md is the durable project navigation layer.
- docs/project-system/rag-architecture-principles.md records mature RAG and
  vector retrieval principles for repair knowledge.
- The catalog architecture was added as a stable foundation:
  - config/catalog/vehicle_catalog.cn.nev.seed.json
  - config/catalog/repair_system_tree.cn.json
  - config/catalog/material_mapping.schema.json
  - config/catalog/query_intent.schema.json
  - packages/catalog/catalog/vehicle_catalog.py
  - packages/catalog/catalog/repair_catalog.py
  - packages/catalog/catalog/material_mapping.py
  - packages/catalog/catalog/query_intent.py
- The CN NEV seed catalog currently contains 48 groups, 67 brands, 179 series,
  and 261 models.
- Current catalog design separates vehicle identity, repair intent, complete
  material-unit mapping, and unified query intent.
- The vehicle catalog layer is now lightly wired into services/api-query and the
  web UI for catalog status and question-to-vehicle matching.
- Repair intent, material mapping persistence, and query_intent are not yet fully
  wired into live query behavior.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    66 tests OK

Latest relevant commits:

    65d3224 feat(catalog): add unified query intent contract
    3b0cb4b feat(catalog): add repair intent and material mapping contracts
    8224b2e feat(catalog): add cn nev vehicle directory foundation
    0961ed8 fix(retrieval): prefer window system content over vehicle headers
    cce27fe feat(retrieval): improve evidence completeness for repair queries

## Latest Full-Market Catalog State (2026-10-07)

Verified user decision 2026-10-07 (Plan B): the vehicle catalog scope expanded
from CN new-energy-only to the full China market - domestic, joint-venture,
import, and all fuel types. New energy remains the deepest-curated segment.

- New full catalog seed: `config/catalog/vehicle_catalog.cn.full.seed.json`
  (v0.2.0, scope `all_fuel_types`): 103 groups, 142 brands, 1327 series,
  2941 models. The NEV seed stays as the fallback and high-fidelity subset.
- Catalog schema v0.2 additions (validated in
  `packages/catalog/catalog/vehicle_catalog.py`):
  - brand-level optional `initial`, `name_en`, `drill_config`
    (per-brand drill-down dimension order)
  - series-level optional `variants` summaries (years, engines, chassis
    codes, fuel types, factories, model names, driving modes, variant_count)
  - energy types extended with `ICE_GAS`, `ICE_DIESEL`, `HEV`
- New controlled doc type vocabulary: `config/catalog/doc_types.cn.json`
  (29 quick-lookup types such as 油液用量/正时拆装/大修力矩/保养灯复位) with
  loader `packages/catalog/catalog/doc_types.py`. Codes are aligned with the
  repair tree material unit types (e.g. `service_maintenance`, `parts_catalog`,
  `owner_manual`) so one vocabulary serves both.
- Data provenance: the full-market skeleton (125 brands, 1183 series,
  condensed variant dimensions; no logos, document links, internal ids,
  or third-party assets copied) was surveyed locally in one pass and is
  now maintained directly as seed data with explicit editorial maps for
  brand equivalence, group placement, and ownership classification.
- Query API (`services/api-query`): prefers the full seed with NEV-seed
  fallback (`_resolve_vehicle_catalog_file`); `/catalog/vehicles` now
  reports `all_fuel_types`; `catalog/upload-schema` doc_types are the union
  of the controlled vocabulary and repair-tree material unit types;
  `/catalog/source-status` reports the resolved vehicle catalog file.
- Web frontend: catalog status label is scope-aware ("CN 全品牌目录"),
  build id bumped to `20261007-full-catalog-v25` (index.html, app.js, sw.js).
- Verified regression state 2026-10-07:
  `catalog + api-query + full architecture set`: 190 tests OK
  (includes new `services/api-query/tests/test_full_scope_catalog.py`).
- Browser-visible verification 2026-10-07 (local loop 8000/8080, headless
  Edge via CDP; screenshots in `gui-test-screenshots/`, untracked):
  - catalog panel shows "CN 全品牌目录：142 个品牌，1327 个车系，2941 个车型"
    with a scope-aware heading ("车型目录（全品牌）", commit `5f5fb5a`)
  - 识别车型 on "宝马1系 电路图" returns
    "已识别：宝马进口 / 宝马 / 宝马1系 / 114d / UNKNOWN" and backfills filters
  - upload doc_type dropdown lists 38 types incl. 油液用量/保养灯复位/
    正时拆装/大修力矩; selecting 油液用量 submits value `fluid_capacity`
  - follow-up fix: panel heading is now scope-aware
    (apps/web-repair, same cache build id)
- OSS catalog upload verified 2026-10-07:
  `oss://repair-knowledge-dev/catalog/vehicle_catalog.cn.full.seed.json`
  (2,902,095 bytes, remote ETag equals local MD5) and
  `oss://repair-knowledge-dev/catalog/doc_types.cn.json` added; existing
  catalog objects untouched. With `USE_OSS_CATALOG=1` the query API
  resolves the full seed from OSS cache and reports `source: oss_cache`
  with scope `all_fuel_types` and the full counts.
- Known follow-ups (not regressions):
  - parser taxonomy inference (`config/taxonomy/nev.cn.json`) is still
    NEV-first; fuel-document metadata relies on upload-form fields
  - fuel-brand retrieval quality needs real benchmark cases once fuel
    manuals are ingested


## Latest Client UI And Tenant Design State (2026-10-07)

Architect design proposal delivered (user request 2026-10-07, pending review):

- Visual style decided by the user 2026-10-07: ALLDATA-based palette.
  Tokens extracted from ALLDATA's live site CSS (not eyeballed):
  primary `#1b3d6e` / primary-light `#004987` / secondary orange `#f16824`
  (CTA only), grays `#54565a`/`#35363a`, charcoal `#292929`, Montserrat +
  Noto Sans SC, small-radius professional-tool styling. Canonical spec:
  `docs/design/design-tokens.md`. concept-4 prototype restyled to match and
  re-verified (home/brands/reader renders in
  `reports/design-mockups/concept-4-alldata-*.png`).

- Design doc: `docs/design/client-ui-and-tenant-architecture.md`
  - splits the product into three surfaces: mechanic client
    (`apps/client-web`, new), tenant console (evolved from the 8000 test
    bench), platform operator console (`apps/admin-console` reserved)
  - mechanic client is catalog-driven (brand library with ownership tabs +
    letter index, series grid with year ranges, drill via per-brand
    `drill_config`, doc-type card wall with honest "未收录" state, evidence
    reader with text/page/whole-manual citation) - borrows the generic
    navigation pattern of reference apps, not their assets
  - tenancy: shared public catalog + tenant-private materials (pool model),
    `tenant_id` enforced server-side across registry/chunks/mappings/OSS
    paths, RBAC (platform admin / tenant admin / librarian / mechanic /
    guest), entitlements (brand scope, doc-type scope, quotas), audit
    events, white-labeling, lifecycle (trial/active/frozen/export/delete)
  - phased roadmap P0 design -> P1 client v2 (no auth, single tenant) ->
    P2 auth + tenant console (hard security boundary before external
    tenants) -> P3 operator console + metering; `apps/web-repair` MVP
    acceptance surface untouched until a separate switchover review
- Interactive prototype: `reports/design-mockups/concept-4-mechanic-client-v2.html`
  (single file, six screens, real catalog samples; PNG render verified
  defect-free, indexed in the mockup index)
- Open decision resolved by the user 2026-10-07: frontend stack = R1
  (Vue3 + Vite). P1 started.
- P1 first increment delivered 2026-10-07 (commits `00a04f8`, `3f8ce95`):
  - API: `GET /catalog/tree` (ownership-grouped brand layer with
    initial/name_en/drill_config) and `GET /catalog/tree/{brand_id}`
    (series + variant summaries + models), read-only
  - Client scaffold `apps/client-web` (Vue3 + Vite, deps locked:
    vue/vue-router/vite/@vitejs/plugin-vue, see its README), ALLDATA
    tokens, unified API adapter, five views (home / brand library with
    ownership tabs + letter index / series / model detail with the
    38-type doc card wall / evidence-first search)
  - Verified: vite build passes; 10/10 acceptance cases in headless Edge
    against the local loop (`docs/acceptance/client-web-acceptance-cases.md`);
    full backend regression 195/195; zero console errors
  - Dev loop: `cd apps/client-web && npm run dev` (vite picked 5174 when
    5173 is busy; /api proxies to 8080)
- P1 second increment delivered 2026-10-07 (commit `fd7f215`): evidence
  reader (`/reader/:chunkId` - full text, real rendered PDF page images,
  whole-manual manual-open link, material-unit context, prev/next),
  localStorage recent queries surfaced on home, and mobile bottom
  navigation under 860px. Verified R1-R5 in headless Edge (acceptance doc
  updated), zero console errors; page images confirmed loading from
  rendered PDFs.
- P1 fourth increment delivered 2026-10-07 (commits `8aa8e04`, `faee71d`):
  reader chapter tree + deep links.
  - API: `GET /manuals/outline?source_file=` (page-ordered sections;
    untitled chunks continue the previous section) and
    `GET /chunks/{chunk_id}` (reader-ready evidence with page images,
    document summary, material unit). 7 new tests.
  - Client: sticky left outline with keyword filter, sections collapsed
    except the active one; any chunk loads standalone (deep-linkable
    /reader/:chunkId). Fixed a Vue 3.5 watch-signature bug that silently
    skipped loading. Verified in headless Edge; zero console errors.
  - Full regression 204/204.
  - Data note: OCR manuals can carry thousands of fine-grained
    section_titles (Tesla sample: 3690 sections / 5600 chunks) - the
    collapsed tree + filter handles it; section-title normalization is
    a future chunker-quality item.
- Known client-side boundaries (documented, not bugs): fuel-brand
  queries can return weak NEV-manual matches until fuel manuals are
  ingested (query takes ~2.9s warm on 23565 chunks after the perf fix).
- Browser vehicle-scope verification 2026-10-09: catalog-selected
  searches now pass explicit identity filters without automatic relaxation;
  original lookup filters by catalog brand/series before keyword ranking.
  Fixed short-name V/EV ambiguity and reversed year ranges. SL03 missing
  material and AION V's 197 originals were verified in the browser, including
  an original with 8/8 loaded images. Python 65 tests, frontend 3 tests and
  build passed. Details: `reports/client-web-vehicle-browser-test-2026-10-09.md`.


## Latest Dynamic Technical Card State (2026-10-09)

Knowledge-side minimal loop of the 动态维修技术卡 (parent outline:
`/home/hj/work/repair-ai-middle-platform/docs/DYNAMIC_TECHNICAL_CARD_GLM_IMPLEMENTATION_PLAN.md`).
This batch stays inside this repository's evidence capability; no
api-workspace, no work order/tenant/auth system was built.

### Batch 1 - minimal loop (delivered 2026-10-09)

- API: `POST /technical-card` in `services/api-query` (schema
  `technical-card.knowledge.v1`). Input: catalog `brand_id`/`series_id` +
  `doc_type` (controlled vocabulary) and/or `intent_text`. Assembly
  (`_technical_card_payload`) strictly scopes retrieval with
  `auto_relax_filters=false`, reuses `_run_query_pipeline`,
  `/catalog/tree`, upload-schema doc labels, and the raw-docs index.
- Honest section statuses in one contract:
  `ready / conditional / missing / restricted / error` (资料可用/配置待确认/
  未找到/访问受限/读取失败). Card-level status: ready/partial/conditional/
  missing/error. Failures are never masked as 未找到: retrieval exception →
  error; originals indexed but unreadable (no cache + no OSS CLI) →
  restricted; empty strict search → missing with "不代表该车型没有资料" wording.
- Per-original `open_state`: cached / oss_fetch / unavailable. Unverified
  evidence (verification != verified) adds an explicit notice that missing
  values/units are NOT model-filled; vehicle identity is marked 目录选择,
  非 VIN 级核验, with pending engine/fuel/year candidates from series variants.
- Client (`apps/client-web`): new `/card` view (TechnicalCardView.vue),
  route + `buildTechnicalCard` API adapter; ModelView doc-type cards gained
  a 技术卡 secondary entry (main click still goes to evidence search).
  Card reuses the existing reader (`/reader/:chunkId`), manual-open links,
  page images, and `/raw-docs/open` originals in new tabs.

### Batch 2 - intent mapping + catalog cache (delivered 2026-10-09)

- Repair-intent resolution (`_technical_card_resolve_repair_intent`):
  intent_text is matched against the repair system tree
  (`match_repair_intent`, cached catalog) and exact DTC codes (same
  P/C/B/U+hex pattern as the chunker). Only unambiguous single hits become
  strict filters (`system` / `dtc`); ambiguous systems or multiple DTCs stay
  visible suggestions (outline rule 歧义不自动选定). Applied mappings carry a
  词表推断 notice so the mapping is never presented as confirmed config.
- mtime/size-keyed parse caches `_cached_catalog` for vehicle/repair
  catalogs plus an upload-schema cache keyed to both catalog states.
  Measured on the local loop: warm `POST /technical-card`
  ~2.9s → ~0.33s; warm in-page regeneration ~0.44s. `test_catalog_cache.py`
  covers reuse, file-change invalidation, and stat-miss bypass.
- Client intent section now shows 已映射维修系统 (or multi-system
  candidates with 未自动限定), DTC chips, and the strict filter line picks
  up system/dtc automatically.

### Verification state (both batches, 2026-10-09)

- Backend regression 234/234 (includes `test_technical_card.py` 13 tests
  and `test_catalog_cache.py` 5 tests); frontend node tests 5/5;
  vite build; `git diff --check` clean.
- Browser (local loop API 8080 + vite 5174, headless Edge CDP):
  batch 1 12/12 (cw11-cw13) + batch 2 7/7 (cw14-cw16, untracked
  screenshots): system mapping shown and applied (AION Y 制动液更换 →
  system=制动系统, 2 real brake evidence items), ambiguity not applied
  (制动 转向 → two candidates), single DTC applied (B1FCD17), plain
  intent unchanged (识别信息 still ready).
- Known boundaries (intentional, per batch scope): demo/local data only
  (stated in card notices), no middle-platform work-order/permission
  binding, no versioned card revisions/jobs, no Agent; restricted state
  covers OSS-tool unavailability, not per-user rights (no auth in P1).
- Remaining knowledge-side follow-ups are recorded in NEXT_STEPS.md;
  everything else in the outline (DTC-01 contracts onward) is
  middle-platform work for a separately authorized fusion batch.

### Cross-repo boundary note (2026-10-09)

Middle-platform DTC-00 (capability review) + DTC-01 (domain contract
drafts, incl. the mapping of this service's `technical-card.knowledge.v1`
five states into VerificationDecision sections) were delivered as a
docs-only batch in the parent repo, commit `c63501d`
(`docs/dtc/DTC-00-CAPABILITY-REVIEW.md`, `docs/dtc/DTC-01-CONTRACTS.md`,
4 JSON Schema drafts). DTC-02 (persistent technical sessions, insert-only
card revisions, idempotent build jobs, three-entry resolve API under
workorder visibility) followed as commit `267ed84`: new `technical_card`
module (registry 22 modules PASS), migration 071, 10/10 SQLite/JWT tests,
adjacent suites 37/37. DTC-03 (strict evidence adapter) landed as commit
`5ee769b`: `NEVKnowledgeClient.technical_card()` calling this service's
`POST /technical-card` (outbound = catalog ids + intent only), five-state
honest mapping into insert-only sections with quotation-only source refs,
confirm-context human mapping confirmation, build → 422
unsupported_constraint when conditions cannot be expressed; 17/17 local
tests (stubbed knowledge client; real integration needs
NEV_KNOWLEDGE_ENABLED + base URL at deploy time). Catalog-mapping carrier
(DTC-01 §12 ②) decided as reuse of `VehicleExternalMapping` with
confirm-context as the human confirmation surface. Gateway suite's 9
failures were verified pre-existing on clean HEAD (parallel sprint).
Module-registry/docs-os checks passed; no deploy (G1 未放行,生产只读);
actual-PG concurrency deferred to DTC-05/10 per `docs/dtc/DTC-02-DELIVERY.md`
and `DTC-03-DELIVERY.md`. DTC-04 (workorder-item UI entry) landed as commits
`757e8ee` + `6e1c3a2`: typed API adapter, injectable panel state machine,
shared 640px drawer (quotation-only evidence refs, five-state badges,
confirm-form for catalog mapping), read-only '技术资料' dropdown entry with
zero changes to existing workorder operations; frontend 90/90 tests, vue-tsc
strict build, module help doc added (docs-os back to 1 pre-existing warning).
Browser E2E deferred until backend candidates deploy (G1). DTC-05 (event
updates + recovery) landed as commit `b7fea4b`: consumer for
workorder.item_completed/quality.passed with same-transaction cursor dedup,
business-state refresh bumping context_version, atomic job claim with
monotonic fencing tokens and pre-publish double guard (stale jobs never
publish - tests prove zero stale revisions), lease recovery, poll-triggered
ops routes (no background worker process in V1, stated honestly), and a
workorder item technical-materials badge column. Backend 26/26, frontend
90/90. DTC-06 (explicit-path investigation) landed as commit `5f92d4b`:
investigation/run/step/assertion objects (migration 072), task routing
(prepared_card_lookup from published revisions without runs), runs
registered before first tool call under a measured ControlProfile
(whitelist+budgets, missing policy refuses to start), controlled stop
reasons with no_verified_source leaving answers empty - zero model calls in
the batch, stated honestly. Backend 35/35 across four suites. DTC-07 (read-only costs +
view-mode) and DTC-08 (private case drafts) landed together as commit
`8b10908`: cost summary projects ServiceItem reference hours/price plus
workorder line amounts (no quoting/margin, quality display-only), card
view_mode reorders sections as pure presentation; CaseDraft assembles
idempotently from workorder.item_completed, preserves technician edits
across re-assembly, never touches Case.verified, creator-private with
submitted/discarded lifecycle. Backend 44/44 across six suites, frontend
90/90, migration 073 sqlite-verified. DTC-09/10 local parts landed
as commit `e953329`: voice status endpoint reports the real ASR config
(provider=mock) honestly with always-available text entry; drawer gained
the evidence-only question flow; and an E2E journey test chains the
outline §4.2 path end to end (45/45 backend, 92/92 frontend). Outline
development is now complete to the maximum locally-verifiable extent -
every remaining item is a user/environment gate: real ASR provider choice,
CODEX PG cluster, NEV_KNOWLEDGE_ENABLED + knowledge-service URL at deploy,
browser E2E after G1 release, and AGT Phase B entry (needs Phase A field
acceptance evidence + legal golden set). Cross-repo verification then closed
two more gates locally (middle-platform commit `bef5f13`): real-PostgreSQL
concurrency on a self-owned isolated PG18 cluster (partial unique indexes
collapse concurrent resolves, single claim winner, monotonic fencing with
stale workers fenced out, contiguous revisions - 4/4), and REAL integration
with this service running live (subprocess over its 23565-chunk index): a
real AION Y card published with genuine PDF source refs, AION V kept honest
(evidence missing + originals ready), question answering with real
citations - 3/3, skipping cleanly when this repo is absent. Documented
behavior note: keyword intent on this service's card ranks originals by
title match and honestly returns zero when absent (no relaxation).
Finally a full-stack browser E2E (middle-platform commit `596cf70`) ran
login -> workorder item -> drawer -> mapping confirm -> REAL assembly
through this live service -> real PDF-cited question, 9/9 with
screenshots (middle-platform reports/dtc-e2e/), hardening two real
frontend defects found by the run. Knowledge-side code batches committed
locally: `6ce6b8d` (endpoint+tests) and `e7f25bb` (/card view); the
modified memory/doc files (PROJECT_HANDOFF/NEXT_STEPS etc.) stay
uncommitted pending user review since they mix pre-session edits. A final
middle-platform batch (`1e1463d`) closed the last two outline code items:
controlled source opening (sources/open accepts only refs registered in
the session's current card revision, CSP-hardened proxy with
session-scoped asset routing, dependency failures 503) and DTC-09 voice
input reusing the platform's existing /voice/transcribe (record ->
transcribe -> mandatory human confirm draft; voice/status reports true ASR
mode, production_ready only for opensource). Backend 49/49, frontend
97/97. A recheck of outline section 5.1
then surfaced one more code item, closed as commit `7cb595b`: the
knowledge-page entry now opens the SAME shared drawer via a temporary
session (resolveTemporary + openTemporary; no customer-master writes,
mapping stays human-confirmed; frontend 98/98). The outline's three
entries are all live: workorder-item, knowledge-page temporary, and
in-context questions. Three-entry verification then closed as
commit `c7d4ed1`: knowledge-page temporary-entry browser E2E 6/6 (zero
master-data writes, creator-only access, unknown-config hints, real
assembly, vehicle-switch isolation with BYD-missing honest gap), backend
sessions 13/13, frontend panel 11/11. Remaining items are non-code by
nature: production deploy release (G1/NEV enablement/ASR service) and AGT
Phase B entry (field acceptance + legal golden set + measured budgets).


## Latest Query Performance State (2026-10-07)

Retrieval latency fix delivered (commit `930f4b5`), profiled and measured:

- Profile verdict on 23565 chunks: `retriever.search` was 8.1s of the
  8.6s query (98%); catalog/intent/page-image costs were noise.
- Fix: per-chunk query-invariant index cached in `LocalRetriever`
  (searchable text / token set / ordered terms / compact text /
  normalized terms), invalidated when the chunks list is replaced;
  hot regexes precompiled; query-side normalization computed once per
  search. Scoring semantics unchanged (identical top scores on real
  queries; 197/197 regression including core-entity gates).
- Measured: search 8.1s -> 2.4s (3.4x); end-to-end POST /query
  8.6s -> ~2.9s warm, 5.6s first query (one-time index build + first
  PDF page renders). The pending electrical entity work was committed
  first as its own focused commit (`50dcd73`).
- Remaining known cost (~0.4s/query): vehicle catalog parse+validate
  (51ms x several loads per query) and alias-index rebuild per match;
  fix later with an mtime-keyed catalog cache in the query service.
  Further search speedups (inverted index / candidate prefilter) would
  risk ranking semantics and need acceptance-case proof first.


## Latest Raw-Doc Direct Lookup State (2026-10-07)

New retrieval criterion delivered (user request; commits `3a81fae`,
`d6e26a7`): 文档直查 - direct document lookup over catalog-tree-stored
originals, desktop-manual-browser style, with NO parsing/chunking
(per user rule for this data).

- Inventory: `scripts/build_raw_docs_index.py` lists OSS
  `raw/brand/**` into `data/raw-docs/index.jsonl` (307 indexed originals,
  verified locally 2026-10-09: 197 AION V 2020 manuals, 75 AION Y
  2021 manuals and 35 other stored originals). Re-run whenever new
  originals land in OSS.
- API: `GET /raw-docs/search?q=` (title/chapter/brand-series-year
  keyword match, ranked) and `GET /raw-docs/open?key=` (strict key
  validation - raw/brand/ prefix, html/pdf suffix, traversal rejected;
  OSS fetch with local cache `data/raw-docs-cache/`; serve-time HTML
  rewrite - images routed to `/raw-docs/asset`, vendor scripts/styles
  and any `<base>` tag stripped, CSP blocks all script execution).
- Client: search view has dual mode tabs (证据检索 unchanged /
  文档直查); doc cards open originals in a new tab.
- Verified: 11 new tests, full regression 215/215; browser end-to-end
  (query 制动液 -> hit -> popup renders the original manual content;
  唐电路 finds historical BYD PDF; injection attempts -> 400).
- Image fix 2026-10-07 (commit `e2fc574`, user-reported broken images):
  stored HTML references `../graphics/*` assets; serve-time rewrite now
  routes in-document images through `/raw-docs/asset` (local cache ->
  OSS `_assets` tree -> honest placeholder when an asset is not yet
  stored). Assets live alongside documents under
  `.../doc_type/<type>/_assets/<rel>`.
- Watermark/base fix 2026-10-07 (user: "图片没出来，水印却出来了"): a
  foreign `<base>` tag poisoned root-relative rewritten image URLs and
  let an external viewer script execute. Fix: serve-time rewrite REMOVES
  all `<base>` tags and strips external scripts/stylesheets;
  `/raw-docs/open` HTML responses carry
  `Content-Security-Policy: default-src 'none'; img-src 'self' data:;
  style-src 'unsafe-inline'`; invalid base param is now a 400. Verified:
  headless-Edge popup check - 0 scripts, 10/10 images via our asset
  endpoint, no watermark, no console errors.
- Test-corpus inventory (aion brand): AION Y 2021 manuals (75 stored,
  manifest at `data/catalog-import/aiony-manifest.jsonl`) and AION V
  2020 repair-manual batch (197 stored; state at
  `data/catalog-import/aionv-state.json`), originals only, no
  parsing/chunking.
- Existing original files, image assets, import manifests, raw-document
  index and vehicle catalog seeds are retained. Current work focuses on
  the assistant's catalog, retrieval and reader architecture.


Verified as of 2026-05-20:

- `services/api-query` now exposes:
  - `GET /catalog/vehicles`
  - `POST /catalog/vehicles/match`
- `GET /catalog/vehicles` returns CN NEV catalog scope and counts:
  48 groups, 67 brands, 179 series, and 261 models.
- `POST /catalog/vehicles/match` matches query text against the vehicle catalog
  and returns `vehicle_intent` plus `suggested_filters`.
- `apps/web-repair` now shows a "新能源车型目录" panel and a "识别车型"
  button that can call the match endpoint and backfill brand/model fields.
- This is a low-risk web-test hook only. It does not yet change retrieval ranking,
  material mapping persistence, or query_intent behavior.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py services/api-query/tests/test_api_query.py

    23 tests OK

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py

    46 tests OK


## Latest Vehicle Catalog API And Web Hookup State

Verified as of 2026-05-20:

- `services/api-query` now exposes:
  - `GET /catalog/vehicles`
  - `POST /catalog/vehicles/match`
- `GET /catalog/vehicles` returns CN NEV catalog scope and counts:
  48 groups, 67 brands, 179 series, and 261 models.
- `POST /catalog/vehicles/match` matches query text against the vehicle catalog
  and returns `vehicle_intent` plus `suggested_filters`.
- `apps/web-repair` now shows a "新能源车型目录" panel and a "识别车型"
  button that can call the match endpoint and backfill brand/model fields.
- This is a low-risk web-test hook only. It does not yet change retrieval ranking,
  material mapping persistence, or query_intent behavior.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py services/api-query/tests/test_api_query.py

    23 tests OK

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py

    46 tests OK

## Latest Query Intent API Trace State

Verified as of 2026-05-20:

- `services/api-query` now parses `query_intent` during `POST /query`.
- Query responses include `query_intent` with vehicle intent, repair intent,
  residual query, and confidence.
- Retrieval traces now receive the same parsed `query_intent` instead of an
  empty object.
- Query responses now include `suggested_filters` derived from parsed intent.
- The web UI shows intent suggestions after query and lets the user apply them
  manually to brand/model/system fields.
- This is intentionally user-controlled. Parsed intent suggestions do not
  silently rewrite filters or change retrieval ranking.

Latest verified regression state:

    .venv/bin/python -m unittest packages/catalog/tests/test_query_intent.py packages/observability/tests/test_retrieval_trace.py services/api-query/tests/test_api_query.py

    25 tests OK

    .venv/bin/python -m unittest packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/observability/tests/test_retrieval_trace.py packages/retriever/tests/test_local_retriever.py services/api-query/tests/test_api_query.py

    50 tests OK

## Latest Evaluation And Trace Contract State

Verified as of 2026-05-20:

- Added benchmark/failure-case schema: config/eval/benchmark_case.schema.json.
- Added web repair acceptance benchmark cases: data/benchmark/web_repair_acceptance_cases.jsonl.
- Added benchmark case loader/validator: packages/eval/eval_case.py.
- Added richer retrieval trace schema: config/observability/retrieval_trace.schema.json.
- Updated retrieval traces to include query_intent, retrieval.candidate_counts, rerank reasons, material_unit_id, and material_units.
- Current real-query regression cases include:
  - 2018年比亚迪秦防盗系统ECU端子图
  - 秦行李箱盖调整
  - 比亚迪秦窗控系统

Latest verified regression state:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    68 tests OK

## Latest Material Mapping Generation State

Verified as of 2026-05-20:

- Added conservative material mapping generator:
  `packages/catalog/catalog/material_mapping_builder.py`.
- The generator builds complete material-unit mappings from parser/chunker
  chunks and validates each output against `material_mapping.py`.
- It supports explicit query intent plus catalog-assisted chunk text inference:
  vehicle refs come from the vehicle catalog, repair refs come from the repair
  system tree, and chunk body text can fill a more specific subsystem.
- Cross-page chunks with `metadata.content_unit.unit_type` are marked as
  `completeness.page_grouping = cross_page_unit`.
- `page_image_base_uri` creates one `page_image_uri` per source page so web
  output can include complete text plus page images.
- Covered regression examples:
  - 2018年比亚迪秦防盗系统ECU端子图 -> pages 11-12 as one cross-page unit.
  - 秦行李箱盖调整 -> page 15 as a single-page unit.
  - 比亚迪秦窗控系统 -> catalog refs can be inferred from chunk text.
- Parser worker persistence is now wired:
  - local file: `{document_id}.material-mappings.jsonl`
  - OSS URI: `oss://<bucket>/material-mappings/{document_id}.jsonl`
  - parse status field: `material_mappings_uri`
  - parse status count: `material_mapping_count`
- Cloud search sync now downloads `oss://<bucket>/material-mappings/` into
  `data/cloud-search/material-mappings/` and writes
  `data/cloud-search/combined_material_mappings.jsonl`.
- `services/api-query` loads `combined_material_mappings.jsonl`, attaches
  `material_unit_id` and `material_unit` summaries to matching evidence by
  `chunk_id`, and includes `material_units` in query responses and traces.
- The web UI now renders `material_units` as complete material-unit cards above
  individual evidence chunks, including page range, repair refs, vehicle refs,
  completeness, and content refs.

Latest verified regression state:

    .venv/bin/python -m unittest packages/eval/tests/test_eval_cases.py packages/observability/tests/test_retrieval_trace.py packages/catalog/tests/test_vehicle_catalog.py packages/catalog/tests/test_repair_catalog.py packages/catalog/tests/test_query_intent.py packages/catalog/tests/test_material_mapping_builder.py packages/chunker/tests/test_repair_chunker.py packages/retriever/tests/test_local_retriever.py packages/verification/tests/test_evidence_verifier.py infra/aliyun/tests/test_cloud_parse_worker.py services/api-query/tests/test_api_query.py services/fc-oss-ingest/tests/test_handler.py

    83 tests OK

Latest web check:

    node --check apps/web-repair/app.js

    OK

## Latest File-First Project Structure State

Verified as of 2026-05-20:

- The repository now has a clearer left-sidebar/project-file navigation layer.
- Root entry files:
  - `AGENTS.md`: first AI/Codex session operating manual.
  - `PROJECT_HANDOFF.md`: durable verified project memory.
  - `NEXT_STEPS.md`: immediate task queue.
  - `README.md`: human-facing project overview and repository map.
- Documentation entry folders now exist:
  - `docs/architecture/README.md`
  - `docs/catalog/README.md`
  - `docs/retrieval/README.md`
  - `docs/acceptance/README.md`
  - `docs/operations/README.md`
- Navigation anchor folders now exist:
  - `src/README.md`: explains that real source remains in `apps/`,
    `services/`, `packages/`, and `infra/`.
  - `tests/README.md`: points to package/service test locations and the
    current regression command.
  - `reports/README.md`: defines what durable reports belong in Git.
- No source files were moved. This was intentionally an index/navigation
  architecture change to avoid breaking imports or historical paths.

## Aliyun Mobile Web Test State

Verified as of 2026-05-24:

- Fast launch direction remains phone-adapted web/PWA first; WeChat mini-program
  and native app are deferred.
- Test FC function:
  `web-query-test` under service `repair-knowledge` in `cn-beijing`.
- FC public trigger URL:
  `https://web-query-test-repair-nowledge-kiqwtkdsqe.cn-beijing.fcapp.run`
- FC `/health` returns 200 with `chunk_count = 21021`.
- Core cloud query smoke is functional but slow on FC:
  - `C113486`: verified evidence, about 23 seconds
  - `B1FCD17`: verified evidence, about 23 seconds
  - `AION Y`: verified evidence, about 24 seconds
- Default FC trigger URLs add `Content-Disposition: attachment`; this makes
  them unsuitable as the final WeChat page entrance without a custom domain.
- A separate OSS test bucket exists for frontend-only files:
  `repair-knowledge-web-test`.
- Account policy currently blocks public object ACL changes, so unsigned OSS
  object URLs can return 403 even for frontend test files.
- The repo now includes a formal public-entry runbook at:
  `docs/operations/wechat-public-entry.md`
  and `scripts/deploy_web_static_oss.sh` no longer attempts to switch bucket ACL
  to `public-read`; the intended path is custom domain/CDN in front of the
  frontend-only bucket.
- Temporary WeChat/mobile testing uses a single-file standalone HTML uploaded to:
  `oss://repair-knowledge-web-test/standalone/index.html`
  and opened through a time-limited OSS signed URL.
- Do not make `repair-knowledge-dev` public. It remains the private raw-data and
  deployment bucket.
- A lightweight WeChat mini-program shell now exists at:
  `apps/wechat-mini-repair/`
  It is query-only for mechanics: question input, result list, page-image
  preview, and share-back entry. It intentionally does not include upload,
  parse, sync, task management, or duplicate-handling flows.
- The API now exposes lightweight mini-program endpoints:
  `GET /mini/health` and `POST /mini/query`.
- `apps/wechat-mini-repair/project.config.json.example` and
  `apps/wechat-mini-repair/README.md` now document WeChat DevTools import and
  first real-device validation steps.
