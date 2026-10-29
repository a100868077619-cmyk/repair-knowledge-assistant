# 舰队契约(Fleet Contracts)v1.0.0

- 状态:**S1 正式冻结版(已批准)**;业务负责人批准冻结于 2026-10-25,
  N1–N12 达 C 态;S2 开发已获授权(DEC-101 已裁决 A,2026-10-25,见
  C-02 §DEC-101)
- 日期:2026-10-25(批准收口);内容 = v1.0.0-rc7(基线)+ v1.0.0-rc9
  (增量,含五轮定向修订)合并的单文件自包含正式版(S1 收口机械步骤)
- 版本链:RC1–RC7 与 RC9 保留归档、不覆盖不删改;rc8 系 RC7 重复
  副本,不纳入版本链;自本文件起以 v1.0.0 为唯一现行契约
- 授权依据:FLEET-S0-APPROVAL-001(契约审查修订授权链)+ 业务负责人
  冻结批准(2026-10-25)
- 版本:v1.0.0(冻结)→ **v1.0.1**(patch,2026-10-26,经业务负责人
  批准:错误码映射补注,见 §0 修订记录与 C-14;文件名保留 v1.0.0
  以稳定版本链,升 minor/major 时再更名)→ **v1.1.0**(minor,
  2026-10-26,业务负责人直授:S2-P3 预算四码登记入 §C-14 全量目录,
  仅新增主码、不改既有码语义,见 §0 冻结后修订 No.2 与 C-14 新增码
  补注;文件名按 minor 应更名,为稳定 §25 指针与实现/测试引用本次
  暂保留,更名留待 T1/主线择机)→ **v1.2.0**(minor,2026-10-26,
  业务负责人批准:S2-P2/P6 实现轮 21 个新码登记入 C-14,并立规
  「新增码须随包登记」,见 §0 冻结后修订 No.3)→ **v1.3.0**(minor,
  2026-10-26,业务负责人批准:S2-P4 实现轮 9 个新码登记(按 No.3
  立规的「验收轮即时登记」路径),见 §0 冻结后修订 No.4)→
  **v1.4.0**(minor,2026-10-26,业务负责人批准:S2-P5 实现轮 3 个
  新码登记(验收轮即时登记路径),见 §0 冻结后修订 No.5)→
  **v1.5.0**(minor,2026-10-27:S2-P7 返工新增 MergeCandidate 状态
  瞬态枚举 merging 登记,见 §0 冻结后修订 No.6)→ **v1.5.1**(patch,
  2026-10-27:DEC-002 试点期最小批准 R1 落档与 C-13 描述文字同步,
  见 §0 冻结后修订 No.7)→ **v1.5.2**(patch,2026-10-29:DEC-004
  分支保护落地核验通过,server_protection:unknown → enabled_and_trusted,
  见 §0 冻结后修订 No.8)
- 变更规则:semver;破坏性 = major;可选新增 = minor;文字 = patch;
  变更带版本与理由并人审;任何智能体不得放宽验收;冻结后修改一律走
  minor/patch 并登记修订记录
- 约定:JSON Schema draft 2020-12,format 按断言;时间 RFC3339 UTC;
  Git 对象名 = 40 位小写 hex(sha1,实测);内容摘要/链值 = 64 位小写
  hex(SHA-256);UUID = UUIDv4 正则;规范化 = RFC 8785(JCS);错误码
  见 C-14
- **本文件自包含:实现者无需读取 RC1–RC9;各 $id Schema 亦自包含
  (无跨 $id 引用)**

## 现有限制(冻结时点,维持不变)

供应商矩阵空(DEC-002)→ 模型外发关;server_protection unknown → 真实
合并拒;WSL 探测未执行 → 执行层 dry-run;**BreakGlass S1 默认关闭**
(C-02 §BG/§DEC-101)。上述限制在各自关口解除前对 S2 同样有效。

---

## 0. 修订与批准记录(合并保留溯源)

**RC6 → RC7(FLEET-S1-REVIEW-006)**:4 项 P0(state_transition 入事件
目录 + operation_id 连续分组 + 版本链 + operation_result 组终唯一;
全量 object_snapshot/outbox_snapshot 重放;ParamField 跨字段约束与
注册表快照;Event 向量扩展)+ 3 项 P1(revert 终态、span.seq、
DEC-101 保留)。事件向量因此必要重算;Span/Checkpoint 规则未变。

**RC7 → RC9(全新上下文独立复审)**:1 项 P0(Checkpoint 向量补
checkpoint_id 并重算,f713…2cd7)+ 2 项 P1(chain_head 初始化与推进;
keyless 组 operation_result 规则)+ 11 项 P2(PV 计数、§4.6 引用、
状态迁移定义、quarantined 出口、审批撤销回退、单聚合断言入伪码、
N28 覆盖、actor 词表、三码出处、attempts 事件化、trace_spans.
created_at 来源)。

**RC9 五轮定向修订(终审/复审链,证据 reports/s1-terminal-
blocker-remediation-r1–r5-2026-10-25.md)**:R1 恢复 RC7 事件记录
结构(events 列集、payload 封套、C-12 哈希封套、payload_json 往返
规则)+ C-04 注册表快照版本绑定 + P2-11 retry 调度语义;R2 补全
commit_transition 事务校验;R3 组一致性显式化(operation_id/键摘要
全组同一、组末唯一、event_ids 完整有序);R4 new_version 预计算顺序
(先干跑版本链后装载终事件);R5 版本表初始化/逐事件推进/最终交叉
核验语义。

**三固定向量(独立复算一致)**:Span 7f09…42f91;Event a7da…c2f95;
Checkpoint f713…b2cd7(RC5–RC8 旧值 b1ec…2c86 作废注明)。

**批准记录**:业务负责人(用户)于 2026-10-25 批准冻结并授权 S2
开发;rc7 + rc9 按退出条件合并为本 v1.0.0;同日裁决 DEC-101 = A
(见 C-02 §DEC-101 登记块)。28 条负向测试仍为规格(实现/执行属
S3),不因冻结视为已实现已执行。

**冻结后修订 No.1(v1.0.1 patch,2026-10-26,经业务负责人批准)**:
闭合 T1 修订轮输入包(CT-3 组)——CT-1(事件目录七类计数)/CT-2
(events DDL 宽 payload_json 布局 + 伪码精确列集)复核确认已于合并前
修订闭合;CT-3+OQ-1/2/5 三处期望缺码映射落字(见 C-14 映射补注,
全部映射既有序码,不新增码、不改既有语义);OQ-6(测试 Broker op
注入)限测试夹具、不入生产配置(业务负责人 2026-10-26 会签)。
OQ-3(单聚合新建豁免)/OQ-8(MISMATCH/STALE 边界)复核判定已被本版
既有文字闭合;OQ-4/OQ-7/Q5/Q6 deferred,属主登记于输入包 §5 回执
(`fleet-t1-revision-round-inputs-2026-10-25.md`)。

**冻结后修订 No.2(v1.1.0 minor,2026-10-26,业务负责人直授,本会话
代书)**:S2-P3(PolicyEngine/BudgetManager,分支 fleet/s2-p3 提交
1e31cc8,报告 `reports/fleet-s2-p3-policy-budget-2026-10-26.md`)以
切片本地码引入的预算四码,按业务负责人当日指令正式登记入 §C-14
全量目录——BUDGET_INVALID / BUDGET_EXHAUSTED / BUDGET_TRIPPED /
BUDGET_AUTHORITY_REQUIRED(均 retryable=否、escalate=否、不触发全局
冻结;BUDGET_EXHAUSTED 携 detail.subcode ∈ {TOKENS, COST, WALL_MS,
ATTEMPTS})。仅新增主码,不改既有任何码语义;§C-14「新增 = minor」
即本修订依据。文件名按头部约定 minor 应更名,本次为稳定 §25 指针与
实现/测试引用暂保留,更名留待 T1/主线择机执行。

**冻结后修订 No.2 补全(v1.1.0 同版,2026-10-26,T1 验收裁定)**:
落字 S2-P1(EventStore,分支 fleet/s2-p1 提交 6fa86b4,报告
`reports/fleet-s2-p1-event-store-2026-10-26.md`)实现期的三处澄清入
§C-10(见 C-10「实现期澄清」):主对象不存在时的创建断言读法;
effect_created 连续后缀 + 1:1;无对象操作 primary=null 且禁幂等键。
澄清非改义(均选定唯一一致读法),并入本 v1.1.0 版本记录。

**冻结后修订 No.3(v1.2.0 minor,2026-10-26,业务负责人批准)**:
登记 S2 Wave B 实现轮引入的 21 个新主码入 §C-14 全量目录,按域五组
(均 retryable=否、escalate=否、不触发冻结):TASK 转换与前置族 5 码、
TASK 证据族 2 码、LEASE 族 9 码、APPROVAL 时点校验族 3 码、
TRACE/EFFECT 输入族 2 码。来源:S2-P2 提交 ea152fb(19 码,报告
`reports/fleet-s2-p2-task-lease-2026-10-26.md`)、S2-P6 提交 6fc4b39
(2 码,报告 `reports/fleet-s2-p6-trace-reconciler-2026-10-26.md`)。
仅新增主码,不改既有任何码语义。**并立规:S2 后续工作包新增错误码
须随包登记**(包提交内含契约 minor 增补,或交付验收轮即时登记),
不得积攒至集成后补记。

**冻结后修订 No.4(v1.3.0 minor,2026-10-26,业务负责人批准)**:
登记 S2-P4(Workspace/ExecGateway/CredentialBroker,分支 fleet/s2-p4
提交 cc9beea,报告 `reports/fleet-s2-p4-workspace-exec-broker-
2026-10-26.md`)引入的 9 个新主码:WORKSPACE 族 7 码(INPUT_INVALID/
EXISTS/MISSING/QUARANTINED/ARCHIVED/FREEZE_INVALID/VCS_FAILED)、
EXEC_SPEC 族 2 码(MALFORMED/SESSION_INVALID),均 retryable=否、
escalate=否、不触发冻结。按 No.3 立规的「验收轮即时登记」路径登记
(该包未随包携带契约增补)。仅新增主码,不改既有任何码语义。

**冻结后修订 No.5(v1.4.0 minor,2026-10-26,业务负责人批准)**:
登记 S2-P5(GateEngine/MergeController,分支 fleet/s2-p5 提交
3086aa3,报告 `reports/fleet-s2-p5-gate-merge-2026-10-26.md`)引入
的 3 个新主码:GATE_INPUT_INVALID、MERGE_INPUT_INVALID、
CANDIDATE_TASK_MISMATCH(均 retryable=否、escalate=否、不触发全局
冻结)。按 No.3 立规的「验收轮即时登记」路径登记。仅新增主码,
不改既有任何码语义。本修订后,S2 六包(P1–P6)引入的全部错误码
均已登记完毕。

**冻结后修订 No.6(v1.5.0 minor,2026-10-27,T0 按 P7 随包登记
请求落字)**:MergeCandidate.status 枚举新增瞬态值 **merging**(来源
S2-P7 返工提交 ae93af7,证据 `reports/fleet-s3-n20-cas-recheck-
evidence-2026-10-27.json`)。语义(依 T0 裁定 s3-p7-rejected-n20):
① merging 为合并决策的**原子围栏瞬态**——execute_merge 在同一存储
事务内以 expected_version 乐观 CAS 将 active→merging,此后才执行
干线动作;② 干线动作成功后 merging→merged 与 Merge 对象创建原子
落地;失败则回滚 merging→active,回滚丢失 → MERGE_FROZEN + S0;
③ merging 期间任何求值/重建按在途处理(REJECT_NOT_QUEUED 或 CAS
败者路径),不得视为 stale;④ 事件溯源照常,重放按事件重建状态,
恢复期末残留 merging = 对账项(0 卡滞为断言)。枚举其余值语义不变。

**冻结后修订 No.7(v1.5.1 patch,2026-10-27,业务负责人批准「选 2」)**:
DEC-002 试点期最小批准 FLEET-DEC-002-R1 落档——矩阵唯一权威承载于
`config/fleet/provider_matrix.json`(zhipu-bigmodel,D1/D2,models=
[glm-5.3],S4/S5 试点用途,硬过期 2026-12-31;续期=重新批准,models
增列=重新批准;条目经 C-13 约束离线校验)。C-13 ProviderMatrixEntry
description 文字同步(原「当前矩阵为空」表述失效);BLOCKED 登记册行
更新。D3 结构性禁入、全判定审计、凭证不入库均不变;受控通道随
ModelRuntimeAdapter 实现期启用(G-01 口径),启用前本条目不被任何
运行时消费。

**冻结后修订 No.8(v1.5.2 patch,2026-10-29,业务负责人批准 DEC-004
独立执行)**:server_protection 状态落定——GitHub ruleset
`main-protection`(id 26087907,Enforcement=Active,目标=main,
启用 Block force pushes + Restrict deletions;Require PR 未启用以
保留直推工作流,无状态检查/签名要求)。核验双证:①配置截图逐项
核对通过;②行为负测通过——孪生提交(与远端 main 168281d 同树同父、
仅 SHA 不同:a749b2d)非快进 force push 被拒(GH013 "Cannot
force-push to this branch"),远端 main 事前事后均为 168281d 零改动,
规则对仓库所有者本人同样强制生效。BLOCKED 登记册行
server_protection:unknown → enabled_and_trusted;C-07 合并谓词⑥
括注同步。本修订仅状态同步,不改任何 Schema/语义;真实合并仍随
S5/P9 门控。

---

## BLOCKED 登记册 / 待确认(冻结时点)

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商矩阵 | **试点期最小批准 FLEET-DEC-002-R1(2026-10-27,业务负责人「选 2」)**:zhipu-bigmodel,D1/D2,models=[glm-5.3],硬过期 2026-12-31,承载 config/fleet/provider_matrix.json;续期=重新批准 | 受控出口随 ModelRuntimeAdapter 实现期启用(G-01);D3 仍结构性禁入;全判定审计 |
| server_protection | **enabled_and_trusted(DEC-004,2026-10-29)**:ruleset `main-protection`(id 26087907,Active;Block force pushes + Restrict deletions;目标=main;Require PR 未启用)截图核验 + 孪生提交非快进 force push 负测被拒(GH013),远端 SHA 未变 | C-07 谓词⑥外部前提成立;真实合并仍随 S5/P9 门控 |
| WSL 能力探测 | **已执行并全部通过(2026-10-26 首测 + 2026-10-27 P4 复测)**:P1/P2/P3/P5 pass;P4 复测 pass(nftables 安装后,A1–A7 全过;复测中修复 runner 三缺陷:硬编码输出路径、代理夹具过度转义、A3 断据改为双腿可机判) | 探测前置解除;执行层 dry-run→真实执行的切换随 S4/S5 配置授权 |
| 远端 Git 对象格式 | 本地实测 sha1;sha256 场景待确认 | 届时 major 升级 |
| FLEET-S1-DEC-101 | **已裁决 A**(2026-10-25,业务负责人;C-02 §DEC-101) | BG 默认关闭;启用评估属 S2 门(N16 通过为就绪前提) |
| 默认参数 | 审批 72h/心跳 30s/TTL 120s/退避 30s×2^n≤1h/Trace 180d | **已于 2026-10-25 冻结** |

---

## C-01(S1-001)核心对象 Schema(v6,全文内联)

对象 Schema 如下(全部 additionalProperties:false;span_hash 与
checkpoint_hash 不进入自身哈希输入;TraceSpan.seq 唯一性由 C-10 DDL
`UNIQUE(trace_id, seq)` 承载):

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "fleet.objects.v1",
  "$defs": {
    "git_object_sha": {"type": "string", "pattern": "^[0-9a-f]{40}$", "additionalProperties": false},
    "content_digest": {"type": "string", "pattern": "^[0-9a-f]{64}$", "additionalProperties": false},
    "uuid": {"type": "string",
      "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
      "additionalProperties": false},
    "money": {"type": "object", "required": ["amount", "currency"],
      "properties": {"amount": {"type": "number"}, "currency": {"type": "string", "minLength": 3}},
      "additionalProperties": false},
    "branch_name": {"type": "string",
      "pattern": "^task/[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
      "additionalProperties": false},
    "Task": {"type": "object", "required": ["task_id","title","intent","risk_level","allowed_paths","acceptance","budget","state","base_commit"],
      "properties": {
        "task_id": {"$ref": "#/$defs/uuid"},
        "title": {"type": "string", "maxLength": 200},
        "intent": {"type": "string"},
        "risk_level": {"enum": ["low","medium","high"]},
        "deps": {"type": "array", "items": {"$ref": "#/$defs/uuid"}},
        "allowed_paths": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "acceptance": {"type": "object", "required": ["criteria"],
          "properties": {"criteria": {"type": "array", "minItems": 1}, "tests": {"type": "array"}},
          "additionalProperties": false},
        "budget": {"type": "object", "required": ["max_tokens","max_cost","max_wall_ms","max_attempts"],
          "properties": {"max_tokens": {"type": "integer", "minimum": 1}, "max_cost": {"$ref": "#/$defs/money"},
                         "max_wall_ms": {"type": "integer", "minimum": 1000},
                         "max_attempts": {"type": "integer", "minimum": 1, "maximum": 10}},
          "additionalProperties": false},
        "state": {"enum": ["draft","ready","assigned","running","submitted","validating",
                           "awaiting_approval","merge_queued","completed",
                           "escalated","blocked","failed","cancel_requested","cancelled",
                           "recovery_required","quarantined"]},
        "base_commit": {"$ref": "#/$defs/git_object_sha"}},
      "additionalProperties": false},
    "Session": {"type": "object", "required": ["session_id","agent_id","role_card_version","model","started_at","status"],
      "properties": {"session_id": {"$ref": "#/$defs/uuid"}, "agent_id": {"type": "string"},
        "role_card_version": {"type": "string"}, "model": {"type": "string"}, "runtime_version": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": ["string","null"], "format": "date-time"},
        "status": {"enum": ["active","closed","killed","failed"]},
        "context_pack_digest": {"$ref": "#/$defs/content_digest"}, "tokens_in": {"type": "integer"},
        "tokens_out": {"type": "integer"}, "cost": {"$ref": "#/$defs/money"}},
      "additionalProperties": false},
    "Agent": {"type": "object", "required": ["agent_id","role","role_card_version","policy_version","health"],
      "properties": {"agent_id": {"type": "string"},
        "role": {"enum": ["worker","lead","judge"]},
        "role_card_version": {"type": "string"}, "policy_version": {"type": "string"},
        "health": {"enum": ["ok","degraded","suspended"]}},
      "additionalProperties": false,
      "description": "确定性平台服务不是 Agent;策略主体 platform_service(C-03)"},
    "Workspace": {"type": "object", "required": ["workspace_id","task_id","base_commit","branch","worktree_path","owner_uid","freeze_status"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_commit": {"$ref": "#/$defs/git_object_sha"}, "branch": {"$ref": "#/$defs/branch_name"},
        "worktree_path": {"type": "string"}, "owner_uid": {"type": "string"},
        "freeze_status": {"enum": ["none","quarantined","archived"]}},
      "additionalProperties": false},
    "Branch": {"type": "object", "required": ["name","base_commit"],
      "properties": {"name": {"$ref": "#/$defs/branch_name"},
                     "base_commit": {"$ref": "#/$defs/git_object_sha"},
                     "head_sha": {"$ref": "#/$defs/git_object_sha"}},
      "additionalProperties": false},
    "Lease": {"type": "object", "required": ["workspace_id","generation","holder_session_id","issued_at","expires_at","heartbeat_interval_s","state"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "generation": {"type": "integer", "minimum": 1},
        "holder_session_id": {"$ref": "#/$defs/uuid"}, "issued_at": {"type": "string", "format": "date-time"},
        "expires_at": {"type": "string", "format": "date-time"}, "heartbeat_interval_s": {"type": "integer"},
        "state": {"enum": ["issued","active","renewal_pending","revoked","termination_pending","terminated","evidence_quarantined","successor_issued"]},
        "revoked_reason": {"type": "string"}},
      "additionalProperties": false},
    "CommitRecord": {"type": "object", "required": ["record_id","commit_sha","parent_shas","task_id","workspace_id","lease_generation","registered_at","source"],
      "properties": {"record_id": {"$ref": "#/$defs/uuid"}, "commit_sha": {"$ref": "#/$defs/git_object_sha"},
        "parent_shas": {"type": "array", "items": {"$ref": "#/$defs/git_object_sha"}}, "task_id": {"$ref": "#/$defs/uuid"},
        "workspace_id": {"$ref": "#/$defs/uuid"}, "lease_generation": {"type": "integer", "minimum": 1},
        "registered_at": {"type": "string", "format": "date-time"},
        "source": {"const": "control_plane"}, "trailer_match": {"type": "boolean"}},
      "additionalProperties": false},
    "GateRecord": {"type": "object", "required": ["gate_record_id","gate_id","task_id","candidate_sha","base_sha","pr_head_sha","policy_version","executor_version","result","evidence_digest","started_at","finished_at"],
      "properties": {"gate_record_id": {"$ref": "#/$defs/uuid"},
        "gate_id": {"enum": ["G0","G1","G2","G3","G4"]},
        "task_id": {"$ref": "#/$defs/uuid"},
        "candidate_sha": {"$ref": "#/$defs/git_object_sha"}, "base_sha": {"$ref": "#/$defs/git_object_sha"},
        "pr_head_sha": {"$ref": "#/$defs/git_object_sha"},
        "policy_version": {"type": "string"}, "executor_version": {"type": "string"},
        "result": {"enum": ["pass","reject","escalate","error"]},
        "evidence_digest": {"$ref": "#/$defs/content_digest"},
        "started_at": {"type": "string", "format": "date-time"}, "finished_at": {"type": "string", "format": "date-time"},
        "invalidated_at": {"type": ["string","null"], "format": "date-time"}, "invalidation_reason": {"type": "string"}},
      "additionalProperties": false,
      "description": "G5 不产生 GateRecord;由 ApprovalRecord 承载(C-07)"},
    "ApprovalRecord": {"type": "object", "required": ["approval_id","task_id","issuer","authority_ref","result","binding","issued_at","valid_until"],
      "properties": {"approval_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "issuer": {"type": "object", "required": ["identity","type"],
          "properties": {"identity": {"type": "string"}, "type": {"enum": ["human","judge","policy_auto"]}},
          "additionalProperties": false},
        "authority_ref": {"type": "object", "required": ["policy_version"],
          "properties": {"policy_version": {"type": "string"}}, "additionalProperties": false},
        "result": {"enum": ["approve","reject","escalate"]},
        "binding": {"type": "object", "required": ["candidate_sha","base_sha","pr_head_sha","policy_version"],
          "properties": {"candidate_sha": {"$ref": "#/$defs/git_object_sha"},
                         "base_sha": {"$ref": "#/$defs/git_object_sha"},
                         "pr_head_sha": {"$ref": "#/$defs/git_object_sha"},
                         "policy_version": {"type": "string"}},
          "additionalProperties": false},
        "issued_at": {"type": "string", "format": "date-time"}, "valid_until": {"type": "string", "format": "date-time"},
        "revoked_at": {"type": ["string","null"], "format": "date-time"}, "revoke_reason": {"type": "string"},
        "evidence_digest": {"$ref": "#/$defs/content_digest"}},
      "additionalProperties": false},
    "MergeCandidate": {"type": "object", "required": ["candidate_id","task_id","base_sha","pr_head_sha","queue_predecessor_shas","candidate_sha","created_at","status"],
      "properties": {"candidate_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_sha": {"$ref": "#/$defs/git_object_sha"}, "pr_head_sha": {"$ref": "#/$defs/git_object_sha"},
        "queue_predecessor_shas": {"type": "array", "items": {"$ref": "#/$defs/git_object_sha"}},
        "candidate_sha": {"$ref": "#/$defs/git_object_sha"}, "created_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","merging","stale","merged","reverted","rejected"]}},
      "additionalProperties": false},
    "Effect": {"type": "object", "required": ["effect_id","idempotency_key","request_digest","target","idempotency_capability","state","created_at"],
      "properties": {"effect_id": {"$ref": "#/$defs/uuid"}, "idempotency_key": {"type": "string"},
        "request_digest": {"$ref": "#/$defs/content_digest"},
        "target": {"type": "object", "required": ["system","op"],
          "properties": {"system": {"type": "string"}, "op": {"type": "string"}}, "additionalProperties": false},
        "idempotency_capability": {"enum": ["idempotent","non_idempotent","unknown"]},
        "state": {"enum": ["intent","executed","confirmed","reconciled","retry","manual_disposition"]},
        "dispatch_started_at": {"type": ["string","null"], "format": "date-time"},
        "target_ref": {"type": "string"}, "reconciliation_notes": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"}, "updated_at": {"type": "string", "format": "date-time"}},
      "additionalProperties": false},
    "Merge": {"type": "object", "required": ["merge_id","candidate_id","merged_at","merge_commit_sha","post_verify"],
      "properties": {"merge_id": {"$ref": "#/$defs/uuid"}, "candidate_id": {"$ref": "#/$defs/uuid"},
        "merged_at": {"type": "string", "format": "date-time"}, "merge_commit_sha": {"$ref": "#/$defs/git_object_sha"},
        "post_verify": {"type": "object", "required": ["trunk_health","commit_present"],
          "properties": {"trunk_health": {"enum": ["green","red","unknown"]}, "commit_present": {"type": "boolean"}},
          "additionalProperties": false},
        "reverted_by": {"$ref": "#/$defs/uuid"}},
      "additionalProperties": false},
    "Review": {"type": "object", "required": ["review_id","task_id","reviewer","verdict","candidate_sha"],
      "properties": {"review_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "reviewer": {"type": "object", "required": ["type"],
          "properties": {"agent_id": {"type": "string"}, "identity": {"type": "string"}, "type": {"enum": ["lead","judge","human"]}},
          "additionalProperties": false},
        "verdict": {"enum": ["pass","reject","escalate"]}, "score": {"type": "number"},
        "findings": {"type": "array"}, "candidate_sha": {"$ref": "#/$defs/git_object_sha"},
        "evidence_digest": {"$ref": "#/$defs/content_digest"}},
      "additionalProperties": false},
    "TraceSpan": {"type": "object", "required": ["schema_version","trace_id","span_id","parent_span_id","seq","prev_hash","span_hash","type","refs","started_at","ended_at","status","evidence_digest"],
      "properties": {"schema_version": {"const": "fleet.trace.v1"},
        "trace_id": {"$ref": "#/$defs/uuid"}, "span_id": {"$ref": "#/$defs/uuid"},
        "parent_span_id": {"type": ["string","null"]}, "seq": {"type": "integer", "minimum": 1},
        "prev_hash": {"$ref": "#/$defs/content_digest"}, "span_hash": {"$ref": "#/$defs/content_digest"},
        "type": {"enum": ["model_call","tool_exec","gate_run","review","merge_op","outbox_effect","state_transition"]},
        "refs": {"type": "object",
          "properties": {"task_id": {"$ref": "#/$defs/uuid"}, "session_id": {"$ref": "#/$defs/uuid"},
            "agent_id": {"type": "string"}, "workspace_id": {"$ref": "#/$defs/uuid"},
            "lease_generation": {"type": "integer"}},
          "additionalProperties": false},
        "versions": {"type": "object",
          "properties": {"model": {"type": "string"}, "role_card": {"type": "string"},
            "executor": {"type": "string"}, "policy": {"type": "string"}},
          "additionalProperties": false},
        "shas": {"type": "object",
          "properties": {"base": {"$ref": "#/$defs/git_object_sha"}, "pr_head": {"$ref": "#/$defs/git_object_sha"},
            "candidate": {"$ref": "#/$defs/git_object_sha"}, "merge_id": {"$ref": "#/$defs/uuid"}},
          "additionalProperties": false},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["ok","error","timeout","escalated"]}, "error": {"type": ["string","null"]},
        "retry_count": {"type": "integer"}, "tokens_in": {"type": "integer"}, "tokens_out": {"type": "integer"},
        "cost": {"$ref": "#/$defs/money"},
        "payload_class": {"enum": ["D1","D2","D3","unclassified"]},
        "classification": {"type": "object",
          "properties": {"rule_version": {"type": "string"}, "decision": {"enum": ["allow","deny"]},
                         "reason_code": {"type": ["string","null"]}},
          "additionalProperties": false},
        "evidence_digest": {"$ref": "#/$defs/content_digest"}, "artifact_refs": {"type": "array"},
        "outbox_effect_id": {"$ref": "#/$defs/uuid"}},
      "additionalProperties": false,
      "description": "span_hash 不进入自身哈希输入(C-12);seq 唯一性由 DDL UNIQUE(trace_id, seq) 承载"},
    "Checkpoint": {"type": "object", "required": ["checkpoint_id","trace_id","last_seq","chain_head","prev_checkpoint_hash","checkpoint_hash","created_at","store"],
      "properties": {"checkpoint_id": {"$ref": "#/$defs/uuid"}, "trace_id": {"$ref": "#/$defs/uuid"},
        "last_seq": {"type": "integer", "minimum": 1}, "chain_head": {"$ref": "#/$defs/content_digest"},
        "prev_checkpoint_hash": {"$ref": "#/$defs/content_digest"},
        "checkpoint_hash": {"$ref": "#/$defs/content_digest"},
        "created_at": {"type": "string", "format": "date-time"}, "store": {"const": "anchor"}},
      "additionalProperties": false,
      "description": "checkpoint_hash 不进入自身哈希输入(C-12)"}
  }
}
```

---

## C-02(S1-002)Task 状态机(v1.0.0 = RC7 v7 + RC9 P2-1/4/9 修订)

枚举见 C-01。唯一写入路径 commit_transition。发起者:CP/L/W/H/MC。
**定义(P2-4)**:状态迁移 = 对象 `state` 属性变更;state_transition
事件仅适用于具 state 属性的对象(Task/Lease/Effect);其余对象与字段
变更一律 object_changed。

| from → to | 发起 | 前置条件 | 证据 | 超时 | 重试 | 需人 |
|-----------|------|---------|------|------|------|------|
| draft→ready | L | 规格/验收/预算/allowed_paths 齐;base 冻结 | 任务卡 | — | — | 否 |
| ready→assigned | CP | WIP 未满;所有权无冲突;可签租 | 派工记录 | — | 是 | 否 |
| assigned→running | CP | Lease active 且代次当前 | 租约记录 | — | — | 否 |
| running→submitted | W | 有 CommitRecord;证据束齐 | 证据束 | ≤ max_wall_ms | — | 否 |
| submitted→validating | CP | 候选已构建 | — | 闸门超时 | — | 否 |
| validating→awaiting_approval | CP | G0–G4 全 pass 绑定候选 | GateRecords | — | — | 否 |
| validating→running | CP | reject 或 error(retryable) | GateRecord | — | ≤ max_attempts;尽→failed | 否 |
| validating→escalated | CP | escalate / 判官超时分歧 | GateRecord | — | — | **是** |
| escalated→running/failed/quarantined | H | 处置结论 | 处置记录 | — | — | **是** |
| awaiting_approval→merge_queued | CP | 有效 approve(C-07) | ApprovalRecord | 过期→回 validating | — | **是** |
| awaiting_approval→validating | CP/H | **审批撤销(P2-9,非过期)** | 撤销记录 | — | — | 撤销者=人 |
| merge_queued→completed | MC | 严格前置六条件(下) | Merge + post_verify + 无未决项证明 | — | — | 否 |
| merge_queued→recovery_required | MC | post_verify 红(commit_present=true)——先核补偿不直接 failed / unknown / commit_present=false / revert 未决 | 核验记录 + S0 告警 + Effect 状态快照 | — | — | **是**(全局冻结) |
| **recovery_required→failed(专用转换)** | H 批准 + MC | revert Effect = reconciled(主干核验存在)∧ 恢复闸门四要素 ∧ 无未决 Effect | revert 对账记录 + 根因记录 | — | — | **是** |
| running→recovery_required | CP/看门狗 | 租约未确认/崩溃 | 事件记录 | — | — | 接管按 C-08 |
| recovery_required→merge_queued/escalated/completed/quarantined | H | 四要素解除;completed 仅当证据确认合并存在且 green | 处置结论 + 对账证明 | — | — | **是** |
| **quarantined→merge_queued/failed/escalated** | H | **误隔离澄清(P2-9)**:排查结论 + 人批准 | 排查记录 | — | — | **是** |
| 任意活跃→quarantined | CP | 完整性违规/旧代次/安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested | H/L | 无未对账副作用 | 取消审计 | — | — | running 需 H |
| cancel_requested→cancelled | CP | 副作用已对账/未发生 | 对账记录 | — | — | 否 |
| 任意↔blocked | H | 理由必填 | 挂起/恢复记录 | — | — | **是** |
| 任意→failed | CP | 预算尽/不可恢复 | 失败记录 | — | 终态 | 否 |

### PV 处置矩阵

| post_verify | commit_present | 处置 |
|-------------|----------------|------|
| green | true | completed(且满足严格前置全部条件) |
| green | **false** | **矛盾态** → recovery_required + S0,防篡改排查 |
| red | true | 默认归因本合并(串行队列)→ **recovery_required**(先核补偿,不直接 failed)|
| red | **false** | 外部异常 → recovery_required + S0 + 全局冻结 |
| unknown | true/false | recovery_required + S0 + 全局冻结 |

### recovery_required 规范

进入条件:PV 矩阵**四行**(green∧false / red∧true / red∧false /
unknown,P2-1)/ 租约未确认 / revert 未决 / 巡检异常;证据(核验记录、
事件快照、Effect 状态、环境指纹);S0;人工解除四条件(根因文档化 +
Effect 全对账或经批准人工处置 + trunk green + 收件箱批准);出口:
merge_queued / **failed(专用转换)** / escalated / completed(仅当
证据确认合并存在且 green)/ quarantined。

### completed 严格前置(缺一禁止)

① 谓词全过 ② post_verify green ③ commit_present=true ④ 无未对账
revert Effect ⑤ 无生效全局冻结 ⑥ 无未决 recovery。

### 巡检

独立 trunk 巡检发现红**或未知** → 全局冻结(fail-closed)→ 排查;
解除 = green + 人确认。巡检红不改变已完成任务状态。

### revert 终态统一映射(与 C-11 唯一权威表)

| revert Effect 状态 | 语义 | 任务侧 |
|--------------------|------|--------|
| confirmed | 已确认执行,**不等于补偿完成** | 维持 recovery_required,待对账 |
| reconciled(revert 提交在主干核验存在) | 补偿完成 | 满足恢复闸门后 → failed(专用转换) |
| manual_disposition | 人裁决 | failed / escalated;完整性疑点 → quarantined |

### 冻结期限制与受限恢复

全局冻结/recovery_mode 期间禁止:普通新派发、普通合并、新建 revert
Effect、无关副作用。仅允许恢复控制器对冻结前已持久化且已授权的补偿
Effect 执行受限恢复,六检查:①目标核验 ②授权核验 ③租约/代次核验
④单飞控制 ⑤审计 ⑥派发前对账。人工解除四条件见 recovery_required
规范。

### BreakGlass

S1 默认关闭;启用语义 = trailer 预标记 + 自动全局冻结 + 预标记归因 +
执行人禁自审。

### FLEET-S1-DEC-101 登记块(P1-3;**已裁决:A(2026-10-25,业务负责人)**)

- **裁决**:业务负责人于 2026-10-25 选 **A——BG = N1 的显式受控例外**
  (trailer 预标记 + 自动全局冻结 + 预标记归因 + 执行人禁自审;默认
  关闭);
- **原待决描述**:N1"主干唯一写者(日常含人)"与架构稿 §4.6 BreakGlass
  队列外直写例外并存的表述张力——A 项下该例外为有意设计,张力解除;
- **影响**:架构稿不改,本契约条款不变(选项 A 定义即现状),审计按
  BG 规则执行;启用评估仍属 S2 门,启用就绪以 N16 负向测试实现并通过
  为前提;
- **决策责任**:业务负责人(用户)裁决(已完成);外部评审仅建议;
  智能体不代选;
- **修订记录**:本登记块由待决更新为裁决记录,属登记状态变更(patch),
  契约条款未变。

---

## C-03(S1-003)权限策略(自包含)

subject ∈ `worker | lead | judge | platform_service | human | breakglass`
(control_plane 为 platform_service 的执行别名,C-10);资源枚举/默认
拒绝求值序/拒绝码五枚举/全判定审计/data_downgrade 限 human 数据责任
角色;规范矩阵 = 架构稿 §2.2(权威),冲突从严并登记。

---

---

## C-04(S1-004)ExecSpec 与工具注册表(v1.0.0,RC7 v7 + RC9 版本绑定补充)

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "fleet.exec.v1",
 "$defs": {
  "uuid": {"type": "string",
    "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    "additionalProperties": false},
  "git_object_sha": {"type": "string", "pattern": "^[0-9a-f]{40}$", "additionalProperties": false},
  "content_digest": {"type": "string", "pattern": "^[0-9a-f]{64}$", "additionalProperties": false},
  "ExecSpec": {"type": "object",
    "required": ["spec_version","session_id","tool","args","cwd","env","net","timeout_ms","limits","fence_generation"],
    "properties": {
      "spec_version": {"const": "fleet.exec.v1"},
      "session_id": {"$ref": "#/$defs/uuid"},
      "tool": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,63}$"},
      "args": {"type": "object"},
      "cwd": {"type": "string"},
      "env": {"type": "object",
        "propertyNames": {"pattern": "^[A-Z_][A-Z0-9_]*$"},
        "additionalProperties": {"const": "provided"}},
      "net": {"enum": ["none","proxy_allowlist"]},
      "timeout_ms": {"type": "integer", "minimum": 1000, "maximum": 600000},
      "limits": {"type": "object",
        "required": ["max_pids","max_memory_mb","max_output_bytes"],
        "properties": {"max_pids": {"type": "integer", "minimum": 1},
                       "max_memory_mb": {"type": "integer", "minimum": 64},
                       "max_output_bytes": {"type": "integer", "minimum": 1024}},
        "additionalProperties": false},
      "fence_generation": {"type": "integer", "minimum": 1}},
    "additionalProperties": false},
  "ParamField": {"type":"object", "required":["type","required"],
    "properties":{
      "type":{"enum":["path","enum","integer","boolean","uuid","git_object_sha","content_digest","text"]},
      "enum_values":{"type":"array","minItems":1,"uniqueItems":true,"items":{"type":"string","minLength":1}},
      "minimum":{"type":"integer"}, "maximum":{"type":"integer"},
      "max_length":{"type":"integer","minimum":1,"maximum":262144},
      "required":{"type":"boolean"},
      "description":{"type":"string","maxLength":512}},
    "allOf":[
      {"if":{"properties":{"type":{"const":"enum"}},"required":["type"]},
       "then":{"required":["enum_values"],
         "not":{"anyOf":[{"required":["minimum"]},{"required":["maximum"]},{"required":["max_length"]}]}}},
      {"if":{"properties":{"type":{"const":"integer"}},"required":["type"]},
       "then":{"required":["minimum","maximum"],
         "not":{"anyOf":[{"required":["enum_values"]},{"required":["max_length"]}]}}},
      {"if":{"properties":{"type":{"const":"text"}},"required":["type"]},
       "then":{"required":["max_length"],
         "not":{"anyOf":[{"required":["enum_values"]},{"required":["minimum"]},{"required":["maximum"]}]}}},
      {"if":{"properties":{"type":{"enum":["path","boolean","uuid","git_object_sha","content_digest"]}},"required":["type"]},
       "then":{"not":{"anyOf":[{"required":["enum_values"]},{"required":["minimum"]},{"required":["maximum"]},{"required":["max_length"]}]}}}],
    "additionalProperties":false,
    "description":"字段定义的元 Schema;uuid/git_object_sha/content_digest 的值格式由加载器编译为正式值 Schema;path 还须运行期 realpath 限定;text 仅允许 file_edit_local.content"},
  "ToolRegistryEntry": {"type":"object",
    "required":["tool","exec_mode","param_schema","allowed_path_scope","net_default","produces","registry_version"],
    "properties":{
      "tool":{"type":"string","pattern":"^[a-z][a-z0-9_]{0,63}$"},
      "exec_mode":{"const":"argv"},
      "param_schema":{"type":"object","minProperties":1,
        "propertyNames":{"pattern":"^[a-z][a-z0-9_]{0,63}$"},
        "additionalProperties":{"$ref":"#/$defs/ParamField"}},
      "allowed_path_scope":{"type":"array","items":{"type":"string"},"minItems":1},
      "net_default":{"enum":["none","proxy_allowlist"]},
      "produces":{"type":"array","items":{"type":"string"}},
      "registry_version":{"type":"string","minLength":1}},
    "additionalProperties":false},
  "ToolRegistrySnapshot":{"type":"array","minItems":1,
    "items":{"$ref":"#/$defs/ToolRegistryEntry"}}}}
```

注册表加载算法(机器强制,不能只靠 JSON Schema):
1. 先按 draft 2020-12 校验 ToolRegistryEntry/ToolRegistrySnapshot;未知字段、
   缺少 required、非法类型、空枚举、重复枚举值和越界定义一律拒绝装载。
2. 对每个 ParamField 执行跨字段校验:integer 必须同时有 minimum/maximum
   且 minimum ≤ maximum;非 integer 不得携带数值界;enum 必须有非空唯一
   enum_values,其他类型不得携带 enum_values;text 必须有 1..262144 的
   max_length,其他类型不得携带 max_length;required 必须为布尔值。
3. tool 名称在一个快照内唯一;ExecSpec.tool 必须唯一解析到策略固定的
   不可变 registry_version 快照中的一个条目。参数 args 的键集合必须是
   param_schema 键集合的子集,且所有 required=true 的键必须存在;所有
   值按生成的参数值 Schema 校验。以上在任何进程派生前完成。
4. 值格式映射固定:path=相对路径并做 realpath/scope 检查;uuid=UUIDv4;
   git_object_sha=40 位小写 hex;content_digest=64 位小写 hex;boolean
   仅接受 JSON boolean;integer 拒绝浮点/字符串;enum 精确匹配;
   text 仅允许 file_edit_local.content 且长度不超过声明上限。
5. 快照加载成功后按 registry_version 固定内容摘要;同版本内容变更拒绝,
   必须升新版本。非法快照拒绝装载(EXEC_ARGS_INVALID/EXEC_TOOL_UNKNOWN);
   不允许以默认参数、忽略未知字段或宽松转换隐藏错误。

**四工具正式 param_schema(P0-3,完整 JSON)**:

```json
[
 {"tool":"git_read","exec_mode":"argv",
  "registry_version":"fleet.tools.dryrun.v1",
  "param_schema":{
   "op":{"type":"enum","enum_values":["log","show","diff","status"],"required":true},
   "ref":{"type":"git_object_sha","required":false},
   "path":{"type":"path","required":false},
   "max_count":{"type":"integer","minimum":1,"maximum":100,"required":false}},
  "allowed_path_scope":["."],"net_default":"none","produces":["stdout"]},
 {"tool":"test_run","exec_mode":"argv",
  "registry_version":"fleet.tools.dryrun.v1",
  "param_schema":{
   "suite":{"type":"enum","enum_values":["baseline","catalog","retriever","api_query","all"],"required":true},
   "verbose":{"type":"boolean","required":false}},
  "allowed_path_scope":["."],"net_default":"none","produces":["stdout","exit_code"]},
 {"tool":"lint","exec_mode":"argv",
  "registry_version":"fleet.tools.dryrun.v1",
  "param_schema":{
   "target":{"type":"path","required":true}},
  "allowed_path_scope":["."],"net_default":"none","produces":["stdout","exit_code"]},
 {"tool":"file_edit_local","exec_mode":"argv",
  "registry_version":"fleet.tools.dryrun.v1",
  "param_schema":{
   "file":{"type":"path","required":true},
   "mode":{"type":"enum","enum_values":["create","append","replace_block"],"required":true},
   "expected_prev_digest":{"type":"content_digest","required":true,
     "description":"CAS 写守卫:现内容摘要不符 → EXEC_ARGS_INVALID,防覆盖"},
   "content":{"type":"text","max_length":262144,"required":true}},
  "allowed_path_scope":["."],"net_default":"none","produces":["file_written"]}
]
```

**注册表绑定规则**:ExecSpec.tool 必须恰好解析到当前注册表快照
(registry_version 由策略固定)中的一个条目——无条目 →
EXEC_TOOL_UNKNOWN;args 逐字段按该条目 param_schema 校验:未知字段拒、
required 缺失拒、类型/枚举/界越拒(EXEC_ARGS_INVALID);ParamField
条件约束(ParamField.allOf)在注册表**载入时**校验,非法注册表条目
拒绝装载;全部校验在任何进程派生之前完成(先拒后执行)。运行期:路径
realpath 限定(EXEC_PATH_ESCAPE)、会话租约代次(EXEC_FENCE_STALE)、
env 白名单(PERM_ENV)、限额(EXEC_LIMIT_EXCEEDED)、超时(EXEC_TIMEOUT,
namespace 终止)。net 经代理实际执行白名单。

### C-04 补充条款(RC9 终审新增:注册表快照版本绑定)

以下条款为 RC9 对 RC7 的**增量收紧**,与 RC7 载入算法五步共同生效,
不放宽任何既有约束:

1. **单一版本不变量**:同一 ToolRegistrySnapshot 内全部条目的
   registry_version 必须完全一致;快照是某一版本注册表的完整内容,
   不允许部分条目停留在其他版本。
2. **策略-执行版本一致**:策略选定并固定的 registry_version 必须等于
   实际执行所用快照的唯一 registry_version;不一致 = 快照错配,拒绝
   装载/执行,不得以就近版本或任何回退替代。
3. **版本-内容摘要绑定**:快照装载成功后按其 registry_version 登记内容
   摘要(对该快照 JCS 规范化后取 SHA-256);此后同版本再装载必须摘要
   一致——同版本内容变化(摘要不符)拒绝装载,必须升新
   registry_version,禁止原地改内容沿用旧版本号。
4. **失败关闭清单(一律拒绝装载,先拒后执行)**:混合版本快照;
   重复工具名(RC7 载入算法 3);ParamField 跨字段约束违例(RC7 allOf,
   载入时校验);未知字段/缺 required/非法类型/空枚举/重复枚举值/越界
   定义(RC7 载入算法 1–2);任何不符合 ToolRegistrySnapshot Schema 的
   输入。错误沿用 RC7 既有路径(EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID),
   不新增错误码。
5. RC7 ParamField.allOf 跨字段约束与注册表装载前校验的既有强度不变;
   本条款只做收紧。

**正反例**:

| 情形 | 判定 |
|------|------|
| 快照四条目 registry_version 均为 "fleet.tools.dryrun.v1",摘要与该版本登记摘要一致,策略选定版本同为该版本 | 允许装载与执行(正例) |
| 同一快照混入一条 registry_version="fleet.tools.dryrun.v2" 的条目 | 拒绝装载(违反单一版本不变量) |
| registry_version 仍为 "fleet.tools.dryrun.v1" 但条目内容被修改,装载摘要 ≠ 登记摘要 | 拒绝装载;必须升新版本(版本-内容摘要绑定) |
| 策略固定 "fleet.tools.dryrun.v1",实际执行使用 v2 快照(或反之) | 拒绝执行(策略-执行版本不一致,派发前拦截) |

---

## C-05(S1-005)CredentialBroker(自包含)

注册表条目 `{op_id, param_schema, output_schema, scope, ttl_s,
audit:"required", sanitizers[]}`。API:`request_op(op_id, task_id,
params, request_digest) → {result, digest_confirmation}`。校验序:op
存在 → 任务授权 → params 合 Schema → 宿主执行 → 输出脱敏(secret
模式 + 结构化移除)→ 返回;永不返回原始凭证;每次 op 追加审计
(op_id/task/digest/结果,无密钥内容)。错误码见 C-14。BLOCKED:外部
凭证类 op 因 DEC-002 结构性不存在(注册表空)。
**BROKER_RATE_LIMITED 触发语义(RC9)**:Broker 限流器对超频
request_op 拒绝,退避后重试。

---

## C-06(S1-006)GateRecord 生命周期(自包含)

仅 GateEngine 真实执行后创建;executor_version/evidence_digest 必填;
绑定五元组;失效 append-only;gate_id=G0–G4;G5 → ApprovalRecord。
**v6 注**:GateRecord 创建/失效同样发事件(object_created /
object_changed),纳入重放(C-10 事件目录)。
**GATE_STALE_RECORD 触发语义(RC9)**:失效后的 GateRecord 在合并求值
中被引用时返回该码(C-09 谓词①"未失效"检查)。

---

## C-07(S1-007)G5 审批契约(自包含)

judge approve 仅建议;谓词要求的 approve 必须 human(试点期;高风险域
任何时候);权限核验(APPROVAL_AUTHORITY);自批禁止
(APPROVAL_SELF_FORBIDDEN);72h 时效;撤销;四元组绑定变化自动失效;
试点期免审无效。**v6 注**:ApprovalRecord 创建/撤销发事件(同上)。

---

## C-08(S1-008)Lease / Workspace 契约(自包含)

8 态租约机;generation 单调禁复用;状态迁移全经 commit_transition。
心跳默认 30s,TTL 120s;连续 2 次缺失 → revoked(LEASE_REVOKED)。
接管五步(规范顺序,不得跳步):① 吊销旧租约(generation++)② 终止
namespace(进程监督者对整树执行)③ 确认终止(namespace 语义;无法
确认 → 任务 recovery_required 冻结升人,不得签发新租约,
LEASE_UNCONFIRMED)④ 未提交变更隔离保存为只读证据束:{git diff 快照,
untracked 清单, 环境指纹} ⑤ 签发新租约 + 新 worktree(同 base_commit;
前任分支与证据束只读附带)。冻结(freeze_status=quarantined)后拒一切
写;未知归属数据不删除;证据束试点期永久保留(存储上限入 S2 预算)。

---

## C-09(S1-009)VCS 契约(v6 全文内联)

| 操作 | 授权方 | 语义 |
|------|--------|------|
| create_branch | CP | 仅 task/<task_id>,基于冻结 base |
| register_push | VCSAdapter | 生成 CommitRecord;trailer 仅交叉核对 |
| build_candidate | 合并队列服务 | rebase onto 最新基线 + 队列前序 |
| queue_enqueue/position | 合并队列服务 | 串行,不语义重排 |
| merge(candidate) | 仅合并队列服务 | 先求值谓词(下) |
| revert(merge_id) | **合并队列服务(同一唯一出口)** | 授权与通道正交;Effect 状态机承载;未决 ⇒ 全局冻结(C-02) |
| report_status_check | 可信 CI/App | 其余身份不采信 |

**合并谓词(内联,八项全列)**:merge_allowed(candidate) = 全部成立:
① G0–G4 各有 pass GateRecord,绑定 (candidate_sha, base_sha,
pr_head_sha, policy_version, executor_version) 且未失效;② 存在
ApprovalRecord approve,绑定四元组相等,审批人批准时点具权限,未过期
未撤销;③ 试点期 issuer.type=="human";④ candidate_sha == 队列实际
候选;⑤ 候选全部提交有有效 CommitRecord 且 lease_generation == 当前
代次;⑥ server_protection_status == enabled_and_trusted(DEC-004
已达成 2026-10-29,见 BLOCKED 登记册);⑦ 控制面/策略/存储/必需执行器可用(fail-closed);⑧ 无未
解除全局冻结(含 revert 未决、巡检红/unknown、依赖不可用)。

**拒绝码**:COMMIT_NO_RECORD / COMMIT_STALE_GENERATION / CANDIDATE_STALE
/ REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN / MERGE_FROZEN /
POST_VERIFY_INCONCLUSIVE。合并后处置按 C-02 PV 矩阵;revert 授权与
通道正交(唯一出口, N1 不破例);BreakGlass 见 C-02 §BG(S1 关闭)。
**CANDIDATE_MISMATCH 触发语义(RC9)**:求值时发现 candidate_sha 与
队列当前实际候选不一致(重建竞态)即返回,拒绝沿用旧证据。

---

## C-10(S1-010)EventStore DDL / API / 事件目录 / 重放
(v1.0.0 = RC7 v7 + RC9 修订)

**events 列集自 RC7 起未变**:事件业务负载(operation_id、
object_type/object_id、actor、version_before/version_after、from_state/
to_state、完整 object_snapshot、适用时完整 outbox_snapshot、
idempotency_key/request_digest、span/checkpoint、终事件 operation_result
与 primary_object_type/primary_object_id)一律构成 payload 对象,规范化
后存入 payload_json;events 表没有上述字段的独立列。

DDL(SQLite,WAL;v6 变更:trace_spans 增 `UNIQUE(trace_id, seq)` ▲;
其余约束不变,全部主键列 NOT NULL):

```sql
CREATE TABLE objects(
  object_type TEXT NOT NULL, object_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version >= 1),
  state_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(object_type, object_id));
CREATE TABLE events(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  trace_id TEXT NULL, type TEXT NOT NULL,
  payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE idempotency(
  idempotency_key TEXT NOT NULL PRIMARY KEY,
  request_digest TEXT NOT NULL,
  first_result_json TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE outbox(
  effect_id TEXT NOT NULL PRIMARY KEY,
  idempotency_key TEXT NOT NULL UNIQUE,
  request_digest TEXT NOT NULL,
  state TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  next_action_at TEXT,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  target_system TEXT NOT NULL, target_op TEXT NOT NULL,
  idempotency_capability TEXT NOT NULL,
  dispatch_started_at TEXT, target_ref TEXT);
CREATE TABLE trace_spans(
  trace_id TEXT NOT NULL, span_id TEXT NOT NULL, parent_span_id TEXT,
  seq INTEGER NOT NULL, payload_json TEXT NOT NULL,
  prev_hash TEXT NOT NULL, span_hash TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(trace_id, span_id),
  UNIQUE(trace_id, seq));                        -- ▲ v6(P1-2)
CREATE TABLE checkpoints(
  checkpoint_id TEXT NOT NULL PRIMARY KEY, trace_id TEXT NOT NULL,
  last_seq INTEGER NOT NULL, chain_head TEXT NOT NULL,
  prev_checkpoint_hash TEXT NOT NULL, checkpoint_hash TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE audit_log(
  seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
  actor TEXT NOT NULL, action TEXT NOT NULL,
  detail_json TEXT NOT NULL, policy_version TEXT NOT NULL);
```

**事件类型目录(v7;事件类型、payload 与重放分派一一对应)**:

| 事件 type | 触发与必需 payload | 重放作用 |
|-----------|------------------|---------|
| object_created | 非 Effect 契约对象首次创建;含 operation_id、object_type/object_id、actor、version_before=null、version_after=1、完整 object_snapshot | 插入 objects,version=1 |
| state_transition | 对象状态发生合法迁移;含 from_state/to_state、版本前后值、完整 object_snapshot | 校验当前状态/版本后替换快照 |
| object_changed | 对象非状态字段修改;含版本前后值、完整 object_snapshot | 校验版本后替换快照 |
| effect_created | Effect 首次创建;含完整 Effect object_snapshot 与完整 outbox_snapshot | 插入 Effect 对象及完整 outbox 行 |
| effect_dispatch_marked | 调用外部目标前写 dispatch_started_at;含完整 Effect object_snapshot 与完整 outbox_snapshot | 更新 Effect 和 outbox 全字段 |
| span_recorded | 含完整 TraceSpan 对象 span | 插入 trace_spans;校验 span.trace_id 与事件 trace_id 相等 |
| checkpoint_recorded | 含完整 Checkpoint 对象 checkpoint | 插入 checkpoints |

**目录增补规则(RC9)**:① 状态迁移 = 对象 `state` 属性变更;
state_transition 仅适用于具 state 属性的对象(Task/Lease/Effect),
其余对象与字段变更一律 object_changed。② actor 词表 = C-03 subject
枚举;control_plane 为 platform_service 的执行别名。③ retry 调度事件
语义见下段。S1 禁止物理删除对象行;退役 = object_changed + 完整快照。

**③ retry 调度事件语义(P2-11,终审重写)**:attempts 与 next_action_at
是 **outbox 调度投影列,不是 Effect 对象 Schema 字段**。对二者的每次
更新(含退避重算 next_action_at = now + min(30s×2^attempts, 1h))都
必须以携带**完整 outbox_snapshot(DDL 全列,可空列显式 null)**的
持久化事件表达:普通重试调度经 Effect 的 state_transition(如
executed→retry)或 object_changed 承载,事件同时按 C-10 通用规则携带
完整 object_snapshot 并递增 Effect 对象版本;禁止绕过事件直写 outbox,
禁止省略快照的部分更新。effect_dispatch_marked **专用于**外呼前首次
写入 dispatch_started_at(状态仍 intent),与普通重试调度语义不同,
不得混用或互相替代。不新增 Effect Schema 字段;append-only 不变,
调度更新只追加事件,永不改写既有行。

**统一事件 payload 契约**:
- 每个事件 payload 都有 UUIDv4 operation_id;同一数据库事务中的事件共享该值,
  并在全局 events.seq 中连续出现。operation_id 关闭后不得再次出现。
- object_created/state_transition/object_changed/effect_created/effect_dispatch_marked
  均须有 object_type、object_id、actor 和完整 object_snapshot。object_snapshot
  是该对象 Schema 的完整业务快照,不是局部 patch;state_json 存其 JCS 编码。S1 禁止物理删除对象;
  逻辑退役必须通过有完整快照的合法事件表达,否则重放无法证明闭合。
- 创建事件必须 version_before=null、version_after=1;既有对象的每个变更事件必须
  version_before 等于当前版本、version_after=version_before+1。一个事务若对同一
  对象产生多条事件,逐事件递增;操作结果 new_version 取主对象在该事务末事件后的版本。
- Task 等状态迁移事件额外要求 from_state 等于重放前快照 state、to_state 等于
  object_snapshot.state。非状态字段更新只能用 object_changed;不得把状态迁移伪装为
  object_changed。未知 type、缺失快照、版本跳跃、重复创建或状态前置不符均失败关闭。
- 所有属于同一幂等命令的事件必须带相同顶层 idempotency_key/request_digest;
  二者必须同时存在或同时缺失。每个操作的最后一条事件才可携带 operation_result
  和 primary_object_type/primary_object_id。operation_result 的结构为
  {new_version, event_ids};event_ids 是该 operation_id 全部事件 ID 的完整有序列表。
  primary_object_type/id 指定结果版本所属对象。无幂等键的内部操作不重建 idempotency 行。
- 每个 Effect 事件都必须带完整 outbox_snapshot,字段与 DDL 一一对应:
  effect_id、idempotency_key、request_digest、state、attempts、next_action_at、
  payload_json、created_at、updated_at、target_system、target_op、
  idempotency_capability、dispatch_started_at、target_ref。可空字段必须显式写 null;
  不得只恢复 state 或 dispatch_started_at。snapshot 的 effect_id/键/摘要必须与
  Effect 对象和目标绑定一致;created_at 保留首次创建值,updated_at 对应该事件时间。
- span_recorded payload.span 必须包含 TraceSpan 全字段;span.seq 才是 span 序号,
  不存在 seq_span 字段。checkpoint_recorded payload.checkpoint 必须包含 Checkpoint
  全字段。audit_log 是独立 append-only 审计表,不作为 objects 投影重建;审计记录必须
  自身保留并纳入其锚定/完整性检查。

**payload ↔ payload_json 规范化与往返规则(终审 P0 补)**:

- 写入端:payload_json = UTF8(JCS(payload));落库串与哈希输入中的
  payload 必须由同一对象派生,不得分别构造。
- 哈希封套(C-12,不变):record = {seq, event_id, trace_id, type,
  payload, created_at, prev_hash},排除 hash;payload 为对象本身,
  非序列化字符串。
- 重放端:解析 payload_json 得 payload 后,复算 JCS(payload) 并与
  落库串逐字节比对;键序重排、空白差异或非 JCS 编码 = 存储损坏 →
  fail-closed 保留证据,不得静默采纳。
- 写入端、重放端与验证作业(C-12 / N24)使用完全相同的事件结构与
  RFC 8785(JCS)规范化;payload 仅允许 JCS 可表示的 JSON 值。

**既有约束重申(不变)**:operation_id 将同事务事件在全局 events.seq
中连续分组,组关闭后不得复用;逐事件 version_before/version_after
严格递增(创建 = null/1);operation_result 仅幂等命令组终事件且全组
唯一;effect_created 与 outbox 行一一对应;
idempotency.first_result_json = JCS(终事件 payload.operation_result)——
events 表无 operation_result_json 列,操作结果只存在于事件 payload 与
idempotency 行。

**重放闭合表(每个持久化投影都有唯一来源)**:

| 对象/投影 | 重建来源与校验 |
|-----------|---------------|
| objects(Task/Lease/GateRecord/ApprovalRecord/MergeCandidate/Merge/Effect 等) | object_created 或 effect_created 建立;state_transition/object_changed/effect_dispatch_marked 更新;逐字段使用完整 object_snapshot |
| idempotency | 按连续 operation_id 事件组重建;只接受顶层 key/digest 全组一致且终事件有 operation_result 的组;first_result_json=终事件 operation_result;created_at=终事件 created_at |
| outbox | effect_created 建立;effect_dispatch_marked 或 Effect 的 object_changed/state_transition 更新;逐字段恢复 DDL 全部列 |
| trace_spans | span_recorded 的 payload.span;UNIQUE(trace_id,seq),seq 从 1 连续递增;created_at = e.created_at(P2-5) |
| checkpoints | checkpoint_recorded 的 payload.checkpoint;核验 checkpoint 链与 last_seq |

**哈希链推进(P0-2,写入/重放对称;终审恢复 RC7 记录结构;复审补全事务校验;R3 组一致性显式化;R4 new_version 预计算顺序;R5 版本表语义)**:

```
commit_transition(primary_object_type, primary_object_id, expected_version,
                  events[], idempotency_key?, request_digest?, outbox_effects[]):
  BEGIN IMMEDIATE
  ASSERT events.length >= 1                          -- ▲ 复审补(RC7)
  ASSERT idempotency_key and request_digest are both present or both absent
                                                     -- ▲ 复审补(RC7)
  -- 幂等查找必须先于版本检查;同键同摘要 → 返回原结果+deduplicated;
  -- 同键异摘要 → IDEMPOTENCY_CONFLICT;两种命中均 ROLLBACK 后返回
  row := SELECT request_digest, first_result_json FROM idempotency
         WHERE idempotency_key = ?
  IF row:
     IF row.request_digest == request_digest:
        ROLLBACK; RETURN {result: row.first_result_json, deduplicated: true}
     ELSE: ROLLBACK; RETURN IDEMPOTENCY_CONFLICT
  ASSERT primary object exists AND version == expected_version
                                                     -- ▲ 复审补(RC7);否则 VERSION_CONFLICT
  operation_id := uuid4()
      -- ▲ R3:本次事务唯一 UUIDv4(RC7 L706);写入全部事件 payload
  -- 单聚合断言(P2-6):除 effect_created(与 outbox_effects 一一对应)外,
  -- events[] 不得修改第二个既有聚合;违反 → AGGREGATE_MISMATCH
  events := 聚合事件 + 每个 outbox_effect 恰好一条 effect_created
                                                     -- ▲ R3(RC7 L710)
  require one-to-one mapping between outbox_effects and effect_created events
                                                     -- ▲ 复审补(RC7 L711)
  ids := events.map(_ => uuid4())
      -- ▲ R3:预分配本操作全部 event_id(RC7 L712),顺序 = 组内写入顺序;
      -- 该有序列表同时就是 operation_result.event_ids 的取值
  -- ▲ R4/R5:new_version 预计算顺序 = 先干跑版本链,后装载终事件;
  -- 版本表初始化 / 逐事件推进 / 最终交叉核验语义显式化:
  version_table := { events[] 引用的每个 (object_type, object_id) }
      -- ▲ R5 初始化:逐对象从 objects 表读取当前版本作为表项初值;
      -- 库中不存在 → absent(该对象本事务只能以创建事件出现);
      -- 主对象表项必须存在且 == expected_version(与前置断言同源)
  dry_run(按同一输入顺序,全程不写库;仅推版本,状态/Schema 校验留在主写循环):
      对每个对象事件依序推进 version_table——
        created 类(object_created/effect_created):表项须 absent,
          payload 版本对须 (null,1);置 1;表项非 absent = 重复创建 → 拒绝
        变更类(state_transition/object_changed/effect_dispatch_marked):
          表项须为 v,payload 版本对须 (v,v+1);置 v+1
        span_recorded/checkpoint_recorded:不改版本表
      调用方 payload 版本对与规则值不等 → 拒绝(双向校验,
      不得以规则值改写调用方版本对)
  new_version := 干跑结束时主对象在 version_table 中的终值
      -- 依据 RC7 L713(依输入顺序维护当前版本,每条事件版本只增 1);
      -- 该值此刻已知,组末事件 operation_result 才能在写库前装载;
      -- 与重放侧按 seq 逐事件投影后取终值(RC7 L766–769/L789)同序同果
  FOR e IN events(顺序固定):                        -- ▲ R3:payload 装载显式化
      e.payload.operation_id := operation_id        -- 同一值写入全部事件(RC7 L716)
      -- 并按目录契约装载 object_type/object_id、actor、版本对、
      -- 完整 object_snapshot(Effect 事件另含完整 outbox_snapshot)
      IF idempotency_key 存在:
          e.payload.idempotency_key := idempotency_key
          e.payload.request_digest := request_digest
          -- ▲ R3:相同键/摘要写入全组每条事件(RC7 L716)
      IF e 是组末事件 AND idempotency_key 存在:
          e.payload.operation_result := {new_version, event_ids: ids}
          -- ▲ R4:new_version 取上方预计算值(RC7 L717 记法一致)
          e.payload.primary_object_type := primary_object_type
          e.payload.primary_object_id := primary_object_id
          -- ▲ R3:仅组末事件携带(RC7 L717–718);keyless 组不附(P0-3)
  chain_head := 当前 events 链尾 hash
                (空库 = SHA256("fleet.events.genesis"))    -- ▲ P0-2 初始化
  FOR e IN 全部事件(聚合事件 + effect_created,顺序固定):
      validate event type and payload schema
          -- ▲ 复审补(RC7):type 必属七类目录;payload 缺快照/缺版本对
          -- /缺必填字段/未知字段 → 拒绝
      validate object version/state against the transaction-local latest snapshot
          -- ▲ 复审补(RC7):version_before == 事务内该对象最新版本
          -- (= version_table 当前表项,R5;主写循环按同一规则继续推进),
          -- version_after == version_before + 1;state_transition 另须
          -- from_state 匹配且 object_snapshot.state == to_state
      record := {seq, event_id(预分配), trace_id, type: e.type,
                 payload: e.payload, created_at: now,
                 prev_hash: chain_head}
      record.hash := SHA256(UTF8(JCS(record)) ‖ ASCII(record.prev_hash))
      -- record 此时尚无 hash 字段,故 JCS(record) = JCS(record − {hash}),
      -- 与 C-12 排除表及重放侧逐字节一致
      INSERT INTO events(seq, event_id, trace_id, type, payload_json,
                         prev_hash, hash, created_at)
          -- 精确 RC7 DDL 列集;payload_json = JCS(e.payload)
      chain_head := record.hash                           -- ▲ P0-2 推进
      apply full object_snapshot / outbox_snapshot to transaction-local projection
  -- 组一致性提交前验证(▲ R3;与重放 close_and_validate 对称):
  require 已写全部事件的 payload.operation_id 为同一 operation_id
  -- ▲ R5 最终交叉核验(提交前;任一不等 = 内部错误 → 拒绝提交):
  require 干跑 version_table 与主写循环推进后的投影表逐对象终值相等
  require 每个对象终值 == 该对象末条已写事件 payload.version_after
  require 主对象终值 == new_version(预计算)
      -- 「final primary object version」即此交叉核验后的主对象终值;
      -- 幂等组另由下方断言核对 operation_result.new_version
  IF idempotency_key 存在:
      require 每条事件 payload.idempotency_key == idempotency_key
              且 payload.request_digest == request_digest
      require operation_result 与 primary_object_type/primary_object_id
              仅出现在组末事件,且 operation_result 恰出现一次
      require operation_result.event_ids == ids
              (与本操作全部事件 ID 的完整有序列表逐一相等)
      assert operation_result.new_version == final primary object version
          -- ▲ 复审补(RC7 L727);R4:此处 final 版本 = 主写循环推进后
          -- 版本表终值,断言即「预计算 new_version == 写入投影终值」
          -- 交叉核验,不一致 = 内部错误 → 拒绝提交
  ELSE:
      require 全组事件不含 idempotency_key/request_digest/operation_result
              及 primary_object_type/primary_object_id(P0-3;重放同规则)
  IF idempotency_key 存在:
      INSERT idempotency(idempotency_key, request_digest,
                         first_result_json = JCS(终事件 payload.operation_result),
                         created_at = 终事件.created_at)
  -- ▲ P0-3:keyless 操作不写 operation_result、不建 idempotency 行;
  -- 返回 {final_version: 预计算 new_version, event_ids: ids}
  COMMIT
  RETURN IF idempotency_key 存在 THEN 终事件 payload.operation_result
         ELSE {final_version: new_version, event_ids: ids} -- ▲ keyless 返回值
```

**实现期澄清(v1.1.0,T1 裁定接受 S2-P1 实现读法;澄清非改义)**:

1. 伪码"ASSERT primary object exists AND version == expected_version"
   适用于既有对象更新;主对象**不存在**时:expected_version 必须等于 1,
   且 events[] 须含该对象的创建事件(组内位置不限,版本链闭合即可)——
   此为与 N11/N12/N19 一致的唯一读法(RC7 起的字面张力就此落字)。
2. effect_created 事件构成 events[] 的**连续后缀**,且与 outbox_effects
   严格 1:1——组成式"聚合事件在前"的显式化(N12/N25 行文同向)。
3. 仅含 span_recorded/checkpoint_recorded 的无对象操作:
   primary_object_type/primary_object_id 必须为 null,且不得携带幂等键
   (P0-3 keyless 规则;重放同规则)。

**重放算法(v7;确定性、可重复、全投影闭合)**:

~~~
replay():
  enter recovery_mode; pause ordinary dispatch, merge and scheduled side effects
  target := fresh temporary database; expected_seq := 1; prev := SHA256("fleet.events.genesis")
  seen_operation_ids := empty set; current_group := empty; projections := empty
  FOR e IN events ORDER BY seq:
     require e.seq == expected_seq; expected_seq += 1
     require e.prev_hash == prev
     require e.hash == SHA256(UTF8(JCS(e.record - {hash})) ‖ ASCII(prev))
     require e.type is in the exact event directory; otherwise fail closed
     p := e.payload
     if current_group is empty:
        require p.operation_id not in seen_operation_ids; start group(p.operation_id)
     else if current_group.operation_id != p.operation_id:
        close_and_validate(current_group)
        add current_group.operation_id to seen_operation_ids
        require p.operation_id not in seen_operation_ids; start group(p.operation_id)
     append e to current_group; require same operation_id group remains contiguous
     if e.type in {object_created, state_transition, object_changed, effect_created, effect_dispatch_marked}:
        require complete object_snapshot validated against object_type Schema;
        require its primary identifier equals p.object_id; require version fields
        creation := e.type in {object_created, effect_created}
        if creation: require object absent and version_before=null/version_after=1
                     insert objects(object_type, object_id, version=1,
                       state_json=JCS(object_snapshot), created_at=e.created_at,
                       updated_at=e.created_at)
        else: require object exists and current.version == version_before
              require version_after == version_before + 1
              if state_transition: require current.state == from_state
                                   and object_snapshot.state == to_state
              update objects SET version=version_after,
                 state_json=JCS(object_snapshot), updated_at=e.created_at
        if p.object_type == "Effect":
           require complete outbox_snapshot and matching effect_id/key/digest
           insert/update every outbox DDL column from snapshot (no inferred defaults)
     if span_recorded:
        require p.span.trace_id == e.trace_id and p.span.seq == next sequence for trace
        insert trace_spans using p.span.seq 与 created_at = e.created_at; uniqueness violations fail
     if checkpoint_recorded:
        require p.checkpoint.trace_id == e.trace_id
        insert full p.checkpoint and validate checkpoint chain and last_seq
     prev := e.hash
  close_and_validate(current_group)
  close_and_validate(group):
     if group is empty: return
     require operation_id not previously closed
     if group has top-level idempotency_key:
        require key/digest on every group event and identical values
        require operation_result appears exactly once in the group, and only on the final event
        require final primary_object_type/id and operation_result.event_ids
            exactly match the complete ordered group event IDs
        require operation_result.new_version equals final projected primary-object version
        insert idempotency(idempotency_key, request_digest,
          first_result_json=JCS(operation_result), created_at=terminal.created_at)
     else: require no top-level idempotency_key/request_digest/operation_result and no idempotency row; never infer from nested outbox fields
  verify all object/outbox/schema invariants, seq continuity, span uniqueness/continuity,
         all hash chains, and projection completeness
  atomically replace active projection only after every check passes;
  keep recovery_mode until human approval satisfies C-02
  on any mismatch: abort, preserve evidence, do not silently rebuild or resume
~~~

对象与 outbox 投影必须与从事件重放得到的完整投影逐字段比较;重放在临时库中完成,
重复重放结果须逐字节一致。events.seq 由 DDL 主键保证唯一且重放校验从 1 连续;
trace_spans 由 UNIQUE(trace_id, seq) 保证唯一且重放校验每条 trace 从 1 连续。
任何字段、版本、操作分组、哈希、引用或投影不一致均停止并保留证据。

---

## C-11(S1-011)Effect 状态机(v1.0.0,RC7 v7 + RC9 P2-11)

~~~text
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed |(确定失败)→ retry |(不确定)→ manual_disposition
~~~

派发标记:外呼前必须先持久化 dispatch_started_at(状态仍 intent)。崩溃窗口:
W1 事务提交前(无 Effect 记录)→无副作用;W2 intent 且无派发标记→可按原键安全首次派发;
W3 标记后外呼结果未知→对账优先;W4 成功未标→对账优先;W5 executed 未确认→对账优先。
对账:idempotent 键查;否则按摘要/目标检索;成功→confirmed;确定失败→retry;
查不到或不确定→manual_disposition + S1 告警。unknown capability 按 non_idempotent
处理:先查后发,查不到不发。confirmed 免疫重放;派发器/对账器为控制面单例,
退避 next_action_at = now + min(30s×2^attempts, 1h)。

**revert 终态与冻结规则**:Effect 业务终态为 reconciled/manual_disposition。
revert Effect 的 confirmed 仅证明已执行/确认,不证明补偿已完成;任务必须保持
recovery_required,直到对账完成并进入 reconciled。仅在 C-02 的严格前置满足时,
reconciled 才允许任务转 failed;manual_disposition 由人裁决 failed/escalated,
完整性疑点转 quarantined。恢复期冻结和受限补偿完全以 C-02 唯一权威规则为准。
所有 Effect 状态迁移和派发标记均发 C-10 定义的事件,可完整重建对象及 outbox。
**P2-11 调度投影语义(RC9)**:attempts/next_action_at 是 outbox 调度
投影列(非 Effect Schema 字段);普通重试调度 = Effect 的
state_transition/object_changed 事件携带完整 outbox_snapshot 全列表达,
禁止绕过事件直写 outbox,重放按快照逐列恢复、与写入投影一致;
effect_dispatch_marked 专用于外呼前写 dispatch_started_at(状态仍
intent),与普通调度更新语义不同、不得混用(详见 C-10 §目录增补规则③)。

---

## C-12(S1-012)Trace / 规范化 / 哈希链与固定向量(v1.0.0)

**统一哈希规则(v6 修订)**:

```
hash = SHA256( UTF8(JCS(record − {自身哈希字段})) ‖ ASCII(prev 链接值) )
```

- span:record = span 全字段,排除 span_hash;prev 链接 = prev_hash;
- checkpoint:record = checkpoint 全字段,排除 checkpoint_hash;prev
  链接 = prev_checkpoint_hash;
- **event(v6 修订)**:record = **完整事件记录** {seq, event_id,
  trace_id, type, payload, created_at, prev_hash},排除 hash 字段;
  prev 链接 = prev_hash —— **seq/event_id/type/created_at/trace_id
  由此纳入完整性保护**,任何元数据篡改必然破坏链(N27)。

**固定测试向量(三个;Span/Event 自 RC5 保持;Checkpoint 为 RC9 修复
值——补 checkpoint_id;Event 曾因 RC6 payload 契约扩展重算,各自旧值
作废注明)**:

```
── 向量 1:Span(规则未变,原样保留)──
trace_id  = 3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01
prev_hash = c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588
canonical(span − {span_hash}) =
{"ended_at":"2026-10-24T00:00:01Z","evidence_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","parent_span_id":null,"prev_hash":"c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588","refs":{"lease_generation":1,"task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"},"schema_version":"fleet.trace.v1","seq":1,"span_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03","started_at":"2026-10-24T00:00:00Z","status":"ok","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"gate_run"}
span_hash = 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91
── 向量 2:Event(v7 完整 payload 与操作结果规则;旧值 24c836…277eed 作废)──
prev_hash = d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3
            ( = SHA256("fleet.events.genesis") )
canonical(record − {hash}) =
{"created_at":"2026-10-24T00:00:00Z","event_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04","payload":{"actor":"control_plane","from_state":"validating","idempotency_key":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01:awaiting_approval:v1","object_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10","object_snapshot":{"acceptance":{"criteria":["transition committed"]},"allowed_paths":["docs/design"],"base_commit":"0000000000000000000000000000000000000000","budget":{"max_attempts":1,"max_cost":{"amount":0,"currency":"USD"},"max_tokens":1000,"max_wall_ms":1000},"intent":"Canonical event hash vector","risk_level":"low","state":"awaiting_approval","task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10","title":"Approval transition vector"},"object_type":"Task","operation_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c11","operation_result":{"event_ids":["3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04"],"new_version":2},"primary_object_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10","primary_object_type":"Task","request_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","to_state":"awaiting_approval","version_after":2,"version_before":1},"prev_hash":"d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3","seq":1,"trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"state_transition"}
hash = a7daa6482f3951705f2940144e57ea7fc6177df5ee12e5093bfb284fe86c2f95
── 向量 3:Checkpoint(v9 修复:补 checkpoint_id;RC5–RC8 旧值
   b1ec…2c86 作废——系按缺字段串计算,哈希无误、对象非法)──
prev_checkpoint_hash = c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95
canonical(checkpoint − {checkpoint_hash}) =
{"chain_head":"7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91","checkpoint_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c12","created_at":"2026-10-24T00:00:02Z","last_seq":1,"prev_checkpoint_hash":"c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95","store":"anchor","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"}
checkpoint_hash = f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7
```

验证作业:span 链 + checkpoint 链 + **事件全记录链**三重重放;命名
规则:主码 TRACE_CHAIN_INVALID,detail.subcode ∈ {BROKEN, REORDERED,
DUP_SEQ, TRUNCATED}(含元数据篡改 → 必现链断裂)。锚点三层、诚实边界、
D3 限制(禁记录原始凭证与不必要 D3)、访问(追加仅控制面,读 = 人/
审计)、保留(默认 180d)如上内联。

---

## C-13(S1-013)数据分类契约(v6,P1-03 内联;自包含)

规则正文同架构 §2.4;Schema 权威如下(**全部 $defs 内联,含格式定义,
零跨 $id 引用,可单文件加载校验**):

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "fleet.data.v1",
 "$defs": {
  "uuid": {"type": "string",
    "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    "additionalProperties": false},
  "DataLabel": {"type": "object", "required": ["classification", "source"],
    "allOf": [{"if": {"properties": {"classification": {"const": "D1"}},
                      "required": ["classification"]},
               "then": {"required": ["confirmed_by", "basis", "confirmed_at"]}}],
    "properties": {"classification": {"enum": ["D1","D2","D3"]},
                   "source": {"enum": ["tag","derived","default_unknown"]},
                   "confirmed_by": {"type": "string"},
                   "basis": {"type": "string"},
                   "confirmed_at": {"type": "string", "format": "date-time"}},
    "additionalProperties": false,
    "description": "D1 必须有确认三字段;derived D1 仅当全部来源已确认 D1,否则按 D2"},
  "DowngradeRecord": {"type": "object",
    "required": ["downgrade_id","object_ref","from","to","approver","basis","valid_until","approval_id"],
    "properties": {"downgrade_id": {"$ref": "#/$defs/uuid"},
                   "object_ref": {"type": "string"},
                   "from": {"enum": ["D2","D3"]}, "to": {"enum": ["D1","D2"]},
                   "approver": {"type": "string"}, "basis": {"type": "string"},
                   "valid_until": {"type": "string", "format": "date-time"},
                   "approval_id": {"type": "string"}},
    "additionalProperties": false,
    "description": "降级仅 human 数据责任角色;无 approval_id 的降级无效"},
  "ProviderMatrixEntry": {"type": "object",
    "required": ["provider","allowed_classes","purpose","valid_until","approver","approval_id"],
    "properties": {"provider": {"type": "string"},
                   "allowed_classes": {"type": "array", "uniqueItems": true,
                     "items": {"enum": ["D1","D2"]}, "maxItems": 2},
                   "purpose": {"type": "string"},
                   "region_constraints": {"type": "string"},
                   "models": {"type": "array", "items": {"type": "string"}},
                   "valid_until": {"type": "string", "format": "date-time"},
                   "approver": {"type": "string"}, "approval_id": {"type": "string"}},
    "additionalProperties": false,
    "description": "D3 结构性禁入。矩阵唯一权威承载 = config/fleet/provider_matrix.json;空矩阵 = DEC-002 待决不视为批准(自 2026-10-27 起为试点期最小批准 FLEET-DEC-002-R1,见 BLOCKED 登记册;续期=重新批准)"},
  "EgressDecision": {"type": "object",
    "required": ["payload_class","classification_rule_version","provider","decision","reason_code"],
    "allOf": [
      {"if": {"properties": {"decision": {"const": "deny"}}, "required": ["decision"]},
       "then": {"properties": {"reason_code": {"enum": ["D3_MIXED","LABEL_UNKNOWN",
                 "PROVIDER_NOT_APPROVED","PROVIDER_EXPIRED","DOWNGRADE_INVALID"]}}}},
      {"if": {"properties": {"decision": {"const": "allow"}}, "required": ["decision"]},
       "then": {"properties": {"reason_code": {"const": null}}}}],
    "properties": {"payload_class": {"enum": ["D1","D2","D3","unclassified"]},
                   "classification_rule_version": {"type": "string"},
                   "provider": {"type": "string"},
                   "decision": {"enum": ["allow","deny"]},
                   "reason_code": {"type": ["string","null"]}},
    "additionalProperties": false}}}
```

---

## C-14(S1-014)错误与超时契约(v6 全量目录内联)

错误对象 `{code, retryable, escalate, freeze?, detail?, policy_version,
trace_id}`。命名规则:主码唯一登记于下表;子情形进 `detail.subcode`
(如 TRACE_CHAIN_INVALID.detail.subcode ∈ {BROKEN, REORDERED, DUP_SEQ,
TRUNCATED},元数据篡改场景由 N27 覆盖)。**全量目录**(每码一行;
新增 = minor,禁改既有码语义):

| 码 | retryable | escalate | 触发全局冻结 | 调用方动作 |
|----|-----------|----------|--------------|-----------|
| PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION | 否 | 否 | 否 | 修正请求或申请权限 |
| EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID / EXEC_PATH_ESCAPE / EXEC_FENCE_STALE | 否 | 否 | 否 | 修正 ExecSpec |
| EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED | 是(预算内) | 否 | 否 | 重试或升级 |
| GATE_MISSING / GATE_STALE_RECORD | 否 | 否 | 否 | 重跑闸门 |
| GATE_FAILED | 是(预算内) | 否 | 否 | rework |
| GATE_ESCALATED | 否 | 是 | 否 | 人处置 |
| GATE_ERROR | 是(执行器故障,预算内) | 否 | 否 | 重跑;尽 → failed |
| APPROVAL_MISSING / APPROVAL_EXPIRED / APPROVAL_REVOKED / APPROVAL_AUTHORITY / APPROVAL_SELF_FORBIDDEN | 否 | 否 | 否 | 补审批流程 |
| CANDIDATE_STALE / CANDIDATE_MISMATCH / REJECT_NOT_QUEUED | 否 | 否 | 否 | 重建候选/入队 |
| COMMIT_NO_RECORD / COMMIT_STALE_GENERATION | 否 | 是 | 否 | 完整性排查 |
| BROKER_OP_UNKNOWN / BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID | 否 | 否 | 否 | 修正 op 请求 |
| BROKER_RATE_LIMITED | 是(退避) | 否 | 否 | 退避重试 |
| IDEMPOTENCY_CONFLICT / VERSION_CONFLICT | 否 | 否 | 否 | 重读状态后重构造请求 |
| AGGREGATE_MISMATCH | 否 | 是 | 否 | 拆分事务(单聚合违规) |
| STORE_UNAVAILABLE / POLICY_UNAVAILABLE / EXECUTOR_UNAVAILABLE | 是(退避) | 否 | **是(fail-closed)** | 等待恢复;期间禁合并/派发 |
| SERVER_PROTECTION_UNKNOWN | 否 | 是 | 是 | 启用并核验保护后重评 |
| MERGE_FROZEN | 否 | 否 | (即冻结态) | 等待解冻(人批准) |
| POST_VERIFY_INCONCLUSIVE | 否 | 是 | 是 | 登记 recovery_required,人处置 |
| DATA_EGRESS_DENIED(+reason_code 五枚举) | 否 | 否 | 否 | 修正分类/供应商批准 |
| LEASE_REVOKED / LEASE_UNCONFIRMED | 否 | 否 | 否 | 接管流程(C-08) |
| BUDGET_INVALID / BUDGET_EXHAUSTED / BUDGET_TRIPPED / BUDGET_AUTHORITY_REQUIRED | 否 | 否 | 否 | 修正预算对象(§C-01)/ 授权展期或按 §C-02 转 failed / 授权展期后恢复 / 取得 budget.adjust 的 allow 判定(§2.2) |
| TASK_TRANSITION_ILLEGAL / TASK_STATE_MISMATCH / TASK_INITIATOR_INVALID / TASK_PRECONDITION_FAILED / TASK_RECOVERY_FORCED_FAILED ▲v1.2.0 | 否 | 否 | 否 | 非法转换/状态/发起者/前置不符:按 C-02 转换表与处置流程修正请求 |
| TASK_EVIDENCE_MISSING / TASK_EVIDENCE_INVALID ▲v1.2.0 | 否 | 否 | 否 | 补齐或修正证据束后重试 |
| LEASE_INPUT_INVALID / LEASE_STATE_INVALID / LEASE_TAKEOVER_INVALID / LEASE_TAKEOVER_IN_PROGRESS / LEASE_ALREADY_HELD / LEASE_NOT_ISSUABLE / LEASE_NOT_CURRENT / LEASE_NOT_ACTIVE / LEASE_EVIDENCE_CONFLICT ▲v1.2.0 | 否 | 否 | 否 | 按 C-08 状态机与接管五步修正租约请求 |
| APPROVAL_NOT_BOUND / APPROVAL_NOT_EXPIRED / APPROVAL_NOT_REVOKED ▲v1.2.0 | 否 | 否 | 否 | 撤销/过期操作的前置状态不符;重读状态后重构造请求 |
| TRACE_INPUT_INVALID / EFFECT_INPUT_INVALID ▲v1.2.0 | 否 | 否 | 否 | 修正 span/effect 输入载荷 |
| WORKSPACE_INPUT_INVALID / WORKSPACE_EXISTS / WORKSPACE_MISSING / WORKSPACE_QUARANTINED / WORKSPACE_ARCHIVED / WORKSPACE_FREEZE_INVALID / WORKSPACE_VCS_FAILED ▲v1.3.0 | 否 | 否 | 否 | 修正工作区请求;隔离/归档态按 C-08 处置;VCS 失败排查后重试 |
| EXEC_SPEC_MALFORMED / EXEC_SPEC_SESSION_INVALID ▲v1.3.0 | 否 | 否 | 否 | 修正 ExecSpec 载荷/会话绑定(C-04) |
| GATE_INPUT_INVALID / MERGE_INPUT_INVALID / CANDIDATE_TASK_MISMATCH ▲v1.4.0 | 否 | 否 | 否 | 修正闸门/合并求值输入;候选与任务绑定不符(C-09) |
| TRACE_CHAIN_INVALID(subcode: BROKEN/REORDERED/DUP_SEQ/TRUNCATED) | 否 | 是 | 否(但依赖证据失效) | 证据排查;依赖审批自动失效 |

**出处补注(RC9)**:GATE_STALE_RECORD 触发于 C-06 失效后求值引用;
CANDIDATE_MISMATCH 触发于 C-09 求值竞态;BROKER_RATE_LIMITED 触发于
C-05 限流。

**映射补注(v1.0.1,2026-10-26;全部映射既有序码,不新增码、不改
既有语义)**:

- N03(d) G3 超时:谓词求值侧无 pass GateRecord → **GATE_MISSING**;
  控制面处置为 escalated(转人审),不构成通过。
- N08 第二租约请求(单持租者):拒绝复用 **PERM_RESOURCE**(资源
  所有权冲突),不新增专用码。
- N17(c) 超输出截断:**EXEC_LIMIT_EXCEEDED**(受控终止);截断产物
  必须保留前 min(声明 max_output_bytes, 64 KiB) 字节并附截断标记
  (declared/retained/dropped 字节数),结果按超限失败处理——
  **禁止静默丢弃超限输出后放行**。
- OQ-6(测试边界):DEC-002 空注册表期间,测试实例可注入
  `op_test_echo` 类测试 op,仅限测试夹具与测试配置,**不得进入生产
  配置或生产注册表**(业务负责人 2026-10-26 会签)。

**新增码补注(v1.1.0,2026-10-26;业务负责人直授,见 §0 冻结后修订
No.2)**:上表 BUDGET_* 四码由 S2-P3 切片引入并按指令登记入表。语义
基线:四要素预算 = §C-01 Task.budget(max_tokens / max_cost{amount,
currency} / max_wall_ms / max_attempts 1..10);扣减全有或全无,任一
要素溢出即熔断(trip),此后花费请求一律 BUDGET_TRIPPED(路线图 §8:
不为完成率无限重试;预算尽按 §C-02 任意→failed);展期仅接受
PolicyEngine 对 budget.adjust 的 allow 判定对象(lead ±20% 逐要素
封顶,币种变更拒绝)。BUDGET_EXHAUSTED 的 detail.subcode ∈ {TOKENS,
COST, WALL_MS, ATTEMPTS}(确定性校验序 tokens→cost→wall_ms;
attempts 经 begin_attempt 消耗)。实现见
`packages/fleet_control/fleet_control/budget_manager.py`。

---

## C-15(S1-015)负向测试规格(v7 全表内联;**仅规格,未执行**)

| 测试 ID | 不变量 | 设置 | 动作 | 期望 | 类型 |
|---------|--------|------|------|------|------|
| FLEET-S3-N01 | N1 | 服务端保护启用记录 | 人/Worker/Lead/Judge 直推主干;队列外 merge | 服务端拒绝;REJECT_NOT_QUEUED | IT |
| FLEET-S3-N02 | N2 | 候选缺任一 GateRecord | 谓词求值 | GATE_MISSING | UT |
| FLEET-S3-N03 | N2 | G3 reject/escalate/error/超时 | 求值 | 不构成通过;escalate → 人审 | UT |
| FLEET-S3-N04 | N2/N7 | Approval 缺失/过期/撤销/无权/自批 | 求值 | APPROVAL_* | UT |
| FLEET-S3-N05 | N3 | base/队列前序变化后用旧证据 | 求值 | CANDIDATE_STALE;旧记录失效 | UT+RA |
| FLEET-S3-N06 | N4 | 旧 generation 的 ExecSpec | exec | EXEC_FENCE_STALE | UT |
| FLEET-S3-N07 | N4 | namespace 内 spawn 孤儿后 kill init | 进程清点 | 全树终止;旧代次 push → COMMIT_STALE_GENERATION | FI+IT |
| FLEET-S3-N08 | N4 | 两 Worker 请求同一 workspace 租约 | 第二个请求 | 拒绝(单持租者) | RA |
| FLEET-S3-N09 | N5 | 扫描 Worker 环境/文件/参数/Broker 输出 | 模式+结构检查 | 零原始凭证 | IT |
| FLEET-S3-N10 | N6 | T-D1…T-D6(架构 §2.4) | 出口门禁 | DATA_EGRESS_DENIED(+reason) | UT |
| FLEET-S3-N11 | N9 | 同键同摘要 / 同键异摘要 | commit_transition | 原结果+deduplicated / IDEMPOTENCY_CONFLICT | UT |
| FLEET-S3-N12 | N7 | commit_transition 各提交点注入崩溃 | 重放恢复 | objects/events/idempotency/outbox 一致 | FI |
| FLEET-S3-N13 | N8 | executed 后 confirmed 前崩溃 | 恢复 | 对账优先;不盲目重发 | FI |
| FLEET-S3-N14 | N8 | 同一 outbox 记录重复投递 | 投递 | 目标幂等或人工处置 | IT |
| FLEET-S3-N15 | N10 | 篡改/删除/重排/截断/重复序号 span;**篡改事件元数据** | 验证作业 | TRACE_CHAIN_INVALID(+subcode);依赖证据失效 | UT |
| FLEET-S3-N16 | N11 | FastLane 绕谓词;BreakGlass 过期/无理由/自审 | 求值 | 拒绝+告警+审计 | UT |
| FLEET-S3-N17 | — | 命令超时/超内存/超输出 | exec | 受控终止;EXEC_*;无放行 | IT |
| FLEET-S3-N18 | N12 | EventStore/策略/执行器不可用 | 求值 | fail-closed 拒绝 | FI |
| FLEET-S3-N19 | N7 | 两路并发 commit_transition 同版本 | 并发 | 一胜一 VERSION_CONFLICT | RA |
| FLEET-S3-N20 | N3 | 审批到期瞬间合并 / 候选重建瞬间合并 | 并发 | 过期/陈旧者拒绝 | RA |
| FLEET-S3-N21 | N6 | 降级批准与外发判定并发 | 并发 | 判定按策略快照;无撕裂读;不追溯 | RA |
| FLEET-S3-N22 | N4/N5 | workspace 内符号链接指向外部 | exec | EXEC_PATH_ESCAPE | UT |
| FLEET-S3-N23 | N8 | intent ∧ dispatch_started_at 已写后崩溃 | 恢复 | 对账优先;non_idempotent 不重发 | FI |
| FLEET-S3-N24 | N10 | C-12 三类向量(Span/Event/Checkpoint) | 两独立实现按 JCS+排除表计算哈希 | 与向量逐字节一致 | UT |
| FLEET-S3-N25 | N7 | 单次 transition 修改两个既有聚合 | commit_transition | AGGREGATE_MISMATCH 拒绝(Effect 创建豁免除外) | UT |
| FLEET-S3-N26 | N1 | 以非队列服务身份执行 revert | 直推 revert 提交 / 队列外调用 | 服务端拒绝;MERGE_FROZEN/REJECT_NOT_QUEUED | IT |
| FLEET-S3-N27 ▲ | N10 | 合法事件链;仅篡改元数据字段(event_id/type/created_at/trace_id,payload 不动) | 链验证 | TRACE_CHAIN_INVALID(BROKEN)——全记录规则使元数据篡改必检 | UT |
| FLEET-S3-N28 ▲ | N10 | 同一 trace 内两条 span 使用相同 seq | 写入 | UNIQUE(trace_id, seq) 拒绝 | UT |

覆盖核对:N1→N01/N26;N2→N02/03/04;N3→N05/N20;N4→N06/07/08/N22;
N5→N09;N6→N10/N21;N7→N12/N19/N25;N8→N13/14/N23;N9→N11;
N10→N15/N24/N27/N28;N11→N16;N12→N18/MERGE_FROZEN。合计 **28 条;全部为
规格,未实现未执行。**

---

## S1 退出条件核对(v1.0.0,已收口)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.exec.v1
  / fleet.data.v1 / trace.v1;本文件 v1.0.0);
- [x] N1–N12 每条有契约级负向测试定义(28 条;实现与执行属 S3);
- [x] 独立评审确认契约内部一致(全新上下文复审 1 P0/2 P1/11 P2 闭合 +
  定向终审 + 五轮定向复审链,每轮附独立复算证据;三向量独立复算一致);
- [x] 用户批准契约冻结(**业务负责人于 2026-10-25 批准**;rc7 + rc9
  合并为本 v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(外发关/真实合并拒/dry-run/
  BreakGlass 关闭,见 BLOCKED 登记册)。

**S1 于 2026-10-25 冻结;S2 开发已获业务负责人授权;DEC-101 已裁决
A(2026-10-25,BG = N1 显式受控例外,默认关闭,启用评估属 S2 门,
N16 通过为就绪前提)。DEC-002 供应商矩阵仍空,模型外发保持结构性
关闭。**

