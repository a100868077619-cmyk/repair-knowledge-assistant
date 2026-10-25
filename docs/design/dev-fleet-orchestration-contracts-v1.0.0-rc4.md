# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc4

- 状态:**S1 契约冻结候选稿第 4 版(FLEET-S1-REVIEW-003 最终一致性
  修订)**;待独立外部交叉评审 + 用户批准;批准后升 v1.0.0,N1–N12 达 C
- 日期:2026-10-24
- 取代:v1.0.0-rc3(**RC1/RC2/RC3 均保留,不覆盖**);基准:架构稿
  v0.3.3 + roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权契约审查修订;不实现、不运行
  项目代码或测试、不提交推送、不改远端保护配置)
- 变更规则:semver;破坏性 = major;可选新增 = minor;文字 = patch;
  变更带版本与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12,format 按断言解释;时间 RFC3339 UTC;
  **Git 对象名 = 40 位小写 hex(sha1,实测证据见 C-01 注)**;内容摘要 =
  64 位小写 hex(SHA-256);UUID = UUIDv4 正则断言;规范化 = RFC 8785
  (JCS);错误码见 C-14

## 现有限制(维持不变)

供应商矩阵空(DEC-002)→ 模型外发关;server_protection unknown → 真实
合并拒;WSL 探测未执行 → 执行层 dry-run。本修订不改变上述限制。

---

## 0. 自 RC3 的修订记录(FLEET-S1-REVIEW-003)

复核结论:**8 项 P0 + 6 项 P1**(勘误:RC3 §0 台账称"7 项 P0"而表中
实列 8 项,见 P0-08;自本轮起台账计数实行表项复核双检)。全部为设计
修订(D 态活动);测试向量为本档编写期以独立参考实现(Python hashlib
标准库)计算,**不构成任何测试执行**;N24/N26 仍属 S3 未执行。

### P0

| ID | RC3 位置(行号) | 修改前问题 | 修改后规则(RC4) | 交叉引用 |
|----|----------------|-----------|-----------------|---------|
| P0-01 | L487 vs L432 | 伪码 `UPDATE objects(version, state)` 与 DDL 列名 `state_json` 不一致;DDL 各表无 NOT NULL 约束 | 伪码改 `state_json`;DDL 关键列补 NOT NULL;outbox 补 defaults | C-10 |
| P0-02 | L453 vs C-02/C-11 | **单聚合原则与 Effect 原子性冲突**:所属聚合事务需同事务创建 Effect intent + 投影,即同事务写两个对象,违反"恰好一个聚合" | 原则修订:单聚合 = 一次事务**至多修改一个既有聚合**的状态;**允许同事务创建下游 Effect 聚合(v=1, state=intent)及其 outbox 投影**(append-only 声明,非对既有聚合的修改);Effect 后续全部迁移是 Effect 自身的单聚合事务;N25 语义同步为"拒绝修改两个既有聚合" | C-10↔C-11↔C-15 |
| P0-03 | L283 vs L244 | **trunk 红 → completed 矛盾**:串行合并队列下,post_verify 与合并之间无其他落点,"红∧归因≠本合并→completed"分支不成立 | 删除该 completed 分支:post_verify 红 → 默认归因=本合并(串行队列语义)→ revert + failed;unknown → recovery_required;归因程序保留作证据记录(歧义=本合并);**巡检(trunk 巡检作业)发现的红是全局事件**:触发全局冻结,不改变已完成任务状态 | C-02↔C-09;N12 |
| P0-04 | L316–336 | ExecSpec 仍为文字+示例,无正式 Schema;工具注册表无契约 | 补 `fleet.exec.v1` Schema(ExecSpec / ToolRegistryEntry,`exec_mode` const **"argv"**);注册表为版本化策略工件,dry-run 期四工具快照列明 | C-04 |
| P0-05 | L535–541 | C-12 规则无固定测试向量,可复现性无法核验 | 补**固定测试向量**(§C-12 向量表):trace_id、prev_hash、canonical 串、span_hash 实值,及 events/checkpoints genesis 常量;拼接规则冻结:input_bytes = UTF8(canonical) ‖ ASCII(prev_hash),小写 hex | C-12↔C-15 N24 |
| P0-06 | L416 | revert"不经合并谓词"未绑定**唯一受控主干写出口**,存在旁路读法 | revert 的**授权**(策略/风险审批)与**通道**(唯一出口)正交:执行必须经合并队列服务的受控补偿原语(同一服务身份、同一出口),N1 不因 revert 破例;服务端保护视角:revert 提交与普通合并同身份同通道;新增 N26 | C-09↔C-15;N1 |
| P0-07 | L83 | `sha` 定义 64-hex 与**实测 Git 对象格式 sha1(40-hex)不兼容**(证据:本地克隆 `git rev-parse --show-object-format` = sha1,HEAD 对象名 40 位) | 拆分两定义:`git_object_sha`(40-hex;commit/候选/基线等 Git 对象名)与 `content_digest`(64-hex;证据摘要/哈希链值);全部字段重定向;远端启用 sha256 对象格式属授权禁区配置,**该场景待确认**(启用则 major 升级) | C-01↔C-15 |
| P0-08 | L27 | 台账计数错误:RC3 称"7 项 P0",表中实列 8 项 | 本版勘误;声明台账计数双检(表项数 vs 声明数)为本档及后续修订的固定复核项 | 本节 |

### P1

| ID | RC3 位置 | 修改前问题 | 修改后规则 | 交叉引用 |
|----|----------|-----------|-----------|---------|
| P1-01 | L301 | C-03 开头"同 RC2" | 自包含内联(subject 枚举/资源枚举/求值序/拒绝码/审计) | C-03 |
| P1-02 | L403 | C-09"操作与授权方同 RC2" | 七操作授权表全文内联 | C-09 |
| P1-03 | L554 | C-12 两处"同 RC2"(锚点三层/访问保留) | 条款全文内联 | C-12 |
| P1-04 | L597–602 | EgressDecision 的 reason_code 条件约束仅文字 | Schema if/then:decision=deny ⇒ reason_code ∈ 枚举(非空);allow ⇒ null | C-13 |
| P1-05 | L626–634 | C-15"RC2 的 23 条全部保留"——实现者需读旧文件 | 26 条(N01–N26)全表内联,零旧文件依赖 | C-15 |
| P1-06 | C-14 全节 | 目录仍为分类摘要;且缺 GATE_ERROR(闸门 error 结果)、MERGE_FROZEN(全局冻结拒绝)、AGGREGATE_MISMATCH(单聚合违规)三码 | 全量枚举目录(每码一行,retryable/escalate 标注),补三码 | C-14↔C-02/C-10 |

**复核后维持不变**:幂等查找先于版本检查;dispatch marker 三分恢复;
gate_id=G0–G4;单持租者不变式;judge 审批仅建议;fail-closed 三限制。

---

## BLOCKED 登记册 / 待确认(不编造事实)

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商矩阵 | 空(DEC-002) | 外发结构性关闭 |
| server_protection | unknown(rulesets 空;保护端点 401) | 真实合并拒绝 |
| WSL 能力探测 | 未执行(S3) | 执行层 dry-run |
| **远端 Git 对象格式** | 本地克隆实测 **sha1**;远端启用 sha256 属授权禁区配置,**待确认** | 若远端改 sha256 → 本契约 major 升级(git_object_sha 改 64-hex) |
| 默认参数 | 审批 72h/心跳 30s/TTL 120s/退避 30s×2^n 上限 1h/Trace 180d | 冻结于批准时 |

---

## C-01(S1-001)核心对象 Schema(v4)

**存储信封**:object_id/version/created_at/updated_at 由 EventStore
objects 表承载(C-10),不入状态 Schema。全部 $defs 关闭未知字段;
format 按断言;UUIDv4 正则。

**对象名格式(P0-07,实测证据)**:目标仓库本地克隆
`git rev-parse --show-object-format` = **sha1**,HEAD 对象名 40 位;
故 Git 对象名字段用 `git_object_sha`(40-hex);自有内容摘要/哈希链值用
`content_digest`(64-hex,SHA-256)。两者不得混用。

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
        "status": {"enum": ["active","stale","merged","reverted","rejected"]}},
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
      "description": "span_hash 不进入自身哈希输入(C-12 排除表)"},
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

## C-02(S1-002)Task 状态机(v4,P0-03)

枚举见 C-01。唯一写入路径 commit_transition。发起者:CP/L/W/H/MC。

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
| merge_queued→completed | MC | 谓词全过 ∧ post_verify green ∧ commit_present | Merge + post_verify | — | — | 否 |
| merge_queued→failed | MC | post_verify 红(**串行队列下默认归因=本合并**);revert 已 reconciled | revert Effect 证据 + 归因记录 | — | — | 低风险自动;余是 |
| merge_queued→recovery_required | MC | post_verify unknown | 核验记录 + S0 告警 | — | — | **是**(全局冻结) |
| running→recovery_required | CP/看门狗 | 租约未确认/崩溃 | 事件记录 | — | — | 接管按 C-08 |
| 任意活跃→quarantined | CP | 完整性违规/旧代次/安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested | H/L | 无未对账副作用 | 取消审计 | — | — | running 需 H |
| cancel_requested→cancelled | CP | 副作用已对账/未发生 | 对账记录 | — | — | 否 |
| 任意↔blocked | H | 理由必填 | 挂起/恢复记录 | — | — | **是** |
| 任意→failed | CP | 预算尽/不可恢复 | 失败记录 | — | 终态 | 否 |

**P0-03 修正说明**:串行合并队列下,post_verify 与合并之间不存在其他
落点,故 post_verify 红默认归因=本合并 → revert + failed;"红∧非本合并
→ completed"分支**废止**。归因程序保留作证据记录(窗口分析,歧义=
本合并)。**巡检红(与 post_verify 分离的 trunk 巡检作业)= 全局事件**:
触发全局 fail-closed 冻结(N12),至 green 且人确认解除;**不改变已完成
任务的状态**。竞态:expected_version 唯一胜者。

---

## C-03(S1-003)权限策略(自包含)

subject ∈ `worker | lead | judge | platform_service | human | breakglass`
(确定性平台服务以 platform_service 为主体,不是 Agent)。资源枚举:
`worktree | trunk | network | credential | budget | task_state |
merge_approval | policy_admin | audit | anchor | data_downgrade`。
默认拒绝;求值:显式 deny > allow > 默认 deny。拒绝码:PERM_ROLE /
PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION。规范矩阵 =
架构稿 §2.2(权威);冲突从严并登记。每次判定(allow/deny)追加审计。
data_downgrade 仅 human 数据责任角色。

---

## C-04(S1-004)ExecSpec Schema(v4,P0-04 正式 Schema)

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "fleet.exec.v1",
 "$defs": {
  "ExecSpec": {"type": "object",
    "required": ["spec_version","session_id","tool","args","cwd","env","net","timeout_ms","limits","fence_generation"],
    "properties": {
      "spec_version": {"const": "fleet.exec.v1"},
      "session_id": {"$ref": "fleet.objects.v1#/$defs/uuid"},
      "tool": {"type": "string", "pattern": "^[a-z][a-z_]{1,63}$"},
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
  "ToolRegistryEntry": {"type": "object",
    "required": ["tool","exec_mode","param_schema","allowed_path_scope","net_default","produces","registry_version"],
    "properties": {
      "tool": {"type": "string", "pattern": "^[a-z][a-z_]{1,63}$"},
      "exec_mode": {"const": "argv"},
      "param_schema": {"type": "object",
        "description": "类型化 Schema:字段类型限 path/enum/integer/boolean/uuid;禁止自由命令字符串字段"},
      "allowed_path_scope": {"type": "array", "items": {"type": "string"}, "minItems": 1},
      "net_default": {"enum": ["none","proxy_allowlist"]},
      "produces": {"type": "array", "items": {"type": "string"}},
      "registry_version": {"type": "string"}},
    "additionalProperties": false}}}
```

**结构化边界(效力排序)**:① argv 直派(执行器以 execve 语义启动,
不经 shell 解释器);② param_schema 类型化,禁自由命令字符串字段;
③ Shell 元字符扫描为纵深防御兜底;④ 任务级 uid + pid/cgroup namespace
+ 限额 + 代理出口。**前置校验序**(任一失败整体拒绝):tool 存在
(EXEC_TOOL_UNKNOWN)→ args 合该工具 param_schema(EXEC_ARGS_INVALID)
→ 会话绑定(session 持 active Lease 且代次相等,EXEC_FENCE_STALE)→
路径 realpath 限定(EXEC_PATH_ESCAPE)→ env 键白名单(PERM_ENV)→
限额(EXEC_LIMIT_EXCEEDED)。超时 → namespace 终止 + EXEC_TIMEOUT。
**工具注册表 dry-run 快照**(WSL 探测前):
`git_read / test_run / lint / file_edit_local`;扩展走人审 PR。

---

## C-05(S1-005)CredentialBroker(自包含)

注册表条目 `{op_id, param_schema, output_schema, scope, ttl_s,
audit:"required", sanitizers[]}`。API:`request_op(op_id, task_id,
params, request_digest) → {result, digest_confirmation}`。校验序:op
存在 → 任务授权 → params 合 Schema → 宿主执行 → 输出脱敏 → 返回;
永不返回原始凭证;每次 op 审计(无密钥内容)。错误码见 C-14。
BLOCKED:外部凭证类 op 因 DEC-002 结构性不存在。

---

## C-06(S1-006)GateRecord 生命周期(自包含)

仅 GateEngine 真实执行后创建;executor_version 与 evidence_digest
必填;绑定五元组;失效按架构 §4.5 写 invalidated_*,append-only;
gate_id=G0–G4;G5 → ApprovalRecord(C-07)。

---

## C-07(S1-007)G5 审批契约(自包含)

result ∈ {approve,reject,escalate};issuer.type ∈ {human,judge,
policy_auto};judge approve 仅建议——谓词要求的 approve 必须 human
(试点期;高风险域任何时候);权限按批准时 policy_version 核验
(APPROVAL_AUTHORITY);自批禁止(APPROVAL_SELF_FORBIDDEN);valid_until
默认 72h;撤销(APPROVAL_REVOKED);绑定四元组变化自动失效;试点期
免审无效。

---

## C-08(S1-008)Lease / Workspace 契约(自包含)

8 态租约机;generation 单调;心跳 30s/TTL 120s,连续 2 次缺失 →
revoked。接管五步:① 吊销(gen++)② 终止 namespace ③ 确认终止(无法
确认 → recovery_required 冻结升人,不签新租约,LEASE_UNCONFIRMED)
④ 未提交变更隔离为只读证据束 {git diff 快照, untracked 清单, 环境指纹}
⑤ 签发新租约 + 新 worktree(同 base_commit;前任分支与证据束只读附带)。
冻结后拒一切写;未知归属数据不删除;证据束试点期永久保留。

---

## C-09(S1-009)VCS 契约(v4,P0-06/P1-02)

| 操作 | 授权方 | 语义 |
|------|--------|------|
| create_branch | CP | 仅 task/<task_id>,基于冻结 base |
| register_push | VCSAdapter | 生成 CommitRecord;trailer 仅交叉核对 |
| build_candidate | 合并队列服务 | rebase onto 最新基线 + 队列前序 |
| queue_enqueue/position | 合并队列服务 | 串行,不语义重排 |
| merge(candidate) | 仅合并队列服务 | 先求值谓词(下) |
| **revert(merge_id)** | 合并队列服务(同一唯一出口) | **授权与通道正交**:授权=策略/风险审批(低风险档可自动);**通道=唯一受控主干写出口(队列服务身份),N1 不因 revert 破例**;Effect 状态机承载(独立幂等键) |
| report_status_check | 可信 CI/App | 其余身份不采信 |

**合并谓词(内联)**:merge_allowed(candidate)= ① G0–G4 pass 记录绑定
五元组未失效 ② ApprovalRecord approve 绑定四元组+权限+时效 ③ 试点期
human ④ candidate==队列实际候选 ⑤ 全部提交有有效 CommitRecord 且代次
当前 ⑥ server_protection enabled_and_trusted(**现 unknown→拒**)
⑦ 依赖可用(fail-closed)⑧ 无未解除全局冻结。
**合并后恢复(P0-03)**:post_verify 红 → 默认归因本合并(串行队列)→
revert(经唯一出口)+ failed;unknown → recovery_required + 全局冻结;
归因记录作证据。拒绝码:COMMIT_NO_RECORD / COMMIT_STALE_GENERATION /
CANDIDATE_STALE / REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN /
**MERGE_FROZEN**。

---

## C-10(S1-010)EventStore DDL / API(v4,P0-01/P0-02)

DDL(SQLite,WAL;P0-01 补 NOT NULL):

```sql
CREATE TABLE objects(object_type TEXT NOT NULL, object_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version >= 1),
  state_json TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(object_type, object_id));
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE, trace_id TEXT NULL, type TEXT NOT NULL,
  payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE idempotency(idempotency_key TEXT PRIMARY KEY,
  request_digest TEXT NOT NULL, first_result_json TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE outbox(effect_id TEXT PRIMARY KEY,
  idempotency_key TEXT NOT NULL UNIQUE, request_digest TEXT NOT NULL,
  state TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
  next_action_at TEXT, payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  target_system TEXT NOT NULL, target_op TEXT NOT NULL,
  idempotency_capability TEXT NOT NULL,
  dispatch_started_at TEXT, target_ref TEXT);
CREATE TABLE trace_spans(trace_id TEXT NOT NULL, span_id TEXT NOT NULL,
  parent_span_id TEXT, seq INTEGER NOT NULL, payload_json TEXT NOT NULL,
  prev_hash TEXT NOT NULL, span_hash TEXT NOT NULL,
  created_at TEXT NOT NULL, PRIMARY KEY(trace_id, span_id));
CREATE TABLE checkpoints(checkpoint_id TEXT PRIMARY KEY, trace_id TEXT NOT NULL,
  last_seq INTEGER NOT NULL, chain_head TEXT NOT NULL,
  prev_checkpoint_hash TEXT NOT NULL, checkpoint_hash TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE audit_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
  actor TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL,
  policy_version TEXT NOT NULL);
```

**单聚合原则(v4 修订,P0-02)**:一次 commit_transition **至多修改一个
既有聚合**的(objects 行)状态;**允许同事务创建下游 Effect 聚合
(version=1, state="intent")及其 outbox 投影** —— Effect 意图是
append-only 声明,不属于对既有聚合的修改,从而保住"任务状态与效果意图
原子共存"的 outbox 语义;Effect 的**后续全部状态迁移**是 Effect 自身的
单聚合事务。events[] 全属所述聚合;每条 payload 必含
object_type/object_id/from_state/to_state/actor;跨对象工作流 = 顺序
事务 + 补偿;违反单聚合(修改两个既有聚合)→ AGGREGATE_MISMATCH 拒绝
(N25)。
**Effect 权威源**:objects(type="Effect") 为权威;outbox 为同事务派生
投影(派发器扫描用)。**事件链**:全局 seq 链;第 n 条 prev_hash =
第 n−1 条 hash;首条 prev_hash = SHA256("fleet.events.genesis") =
`d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3`;
hash = SHA256(JCS(payload)+prev_hash)。trace_id 可空(非任务事件);
event_id 由 store 事务内生成。

**commit_transition 规范伪码(v4;顺序规范;P0-01 字段名修正)**:

```
commit_transition(expected_version, events[], idempotency_key,
                  request_digest, outbox_effects[]):
  BEGIN IMMEDIATE
  -- ① 幂等查找必须先于版本检查:
  row := SELECT * FROM idempotency WHERE key = idempotency_key
  IF row:
     IF row.request_digest == request_digest:
        ROLLBACK; return {result: row.first_result_json, deduplicated: true}
     ELSE: ROLLBACK; return IDEMPOTENCY_CONFLICT
  -- ② 版本检查(单聚合:恰好一个既有聚合):
  v := SELECT version FROM objects WHERE object_type=? AND object_id=?
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  -- ③ 变更(同一事务):
  new_version := v + 1
  为每条 event 生成 event_id(UUIDv4);计算 prev_hash/hash(C-12)
  INSERT idempotency(key, request_digest,
                     first_result={new_version, event_ids})
  INSERT events
  UPDATE objects SET version=new_version, state_json=<新状态 JSON>
  -- Effect 创建豁免(P0-02):每个 outbox_effect:
  --   INSERT objects(type="Effect", id=effect_id, version=1, state="intent")
  --   INSERT outbox 投影(state="intent", dispatch_started_at=NULL,
  --                      attempts=0, ...)
  COMMIT; return {new_version, event_ids}
```

恢复:events.seq 重放 + 链校验;损坏/缺失 → 恢复模式禁静默重建合并;
busy 重试带上限 → STORE_UNAVAILABLE(fail-closed);备份演练列 S3(N12)。

---

## C-11(S1-011)Effect 状态机(与 RC3 一致,自包含)

```
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed |(确定失败)→ retry |(不确定)→ manual_disposition
```

派发标记:外呼前必须写 dispatch_started_at(状态仍 intent)。崩溃窗口
五覆盖:W1 提交前(无记录)→ 无需处置;W2 intent 无标记 → 安全重派;
W3 标记后外呼未知 → 对账优先;W4 成功未标 → 对账优先;W5 executed 未
确认 → 对账优先。对账:idempotent 键查;否则摘要/目标检索;查得成功 →
confirmed;确定失败 → retry;查不到/不确定 → manual_disposition + S1
告警。unknown capability 按 non_idempotent。confirmed 免疫重放。
派发器/对账器 = 控制面单例线程;退避 next_action_at = now +
min(30s×2^attempts, 1h)。本地事务与外部操作不共同原子 —— 本状态机为
该边界唯一处置协议;对账与人工处置写追加式证据。

---

## C-12(S1-012)Trace / 规范化 / 哈希链(v4,P0-05 固定向量)

**规范化 = RFC 8785(JCS)**:UTF-8;键 lexicographic;ES6 数字序列化;
无空白;RFC 8785 转义。**拼接规则(冻结)**:input_bytes =
UTF8(canonical) ‖ ASCII(prev_hash 十六进制串);输出小写 hex。

**哈希输入排除表**:span_hash = SHA256(JCS(span − {span_hash}) +
prev_hash);checkpoint_hash = SHA256(JCS(checkpoint −
{checkpoint_hash}));事件 hash = SHA256(JCS(payload) + prev_hash)。
首 span prev_hash = SHA256(trace_id);首 checkpoint prev_checkpoint_hash
= SHA256("fleet.checkpoints.genesis");事件链首条 prev_hash =
SHA256("fleet.events.genesis")。

**固定测试向量(P0-05;编写期以独立参考实现计算;N24 的执行仍属 S3,
本向量不构成测试通过声明)**:

```
trace_id  = 3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01
prev_hash = c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588
            ( = SHA256("3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01") )

canonical(span − {span_hash}) =
{"ended_at":"2026-10-24T00:00:01Z","evidence_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","parent_span_id":null,"prev_hash":"c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588","refs":{"lease_generation":1,"task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"},"schema_version":"fleet.trace.v1","seq":1,"span_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03","started_at":"2026-10-24T00:00:00Z","status":"ok","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"gate_run"}

span_hash = 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91

fleet.events.genesis      = d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3
fleet.checkpoints.genesis = c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95
```

(该 span 的其余可选字段——versions/shas/tokens/cost/classification/
artifact_refs/outbox_effect_id/retry_count/error——在向量实例中缺省,
JCS 下不出现。)

**验证作业**:span 链 + checkpoint 链双重重放;失败分类
TRACE_CHAIN_BROKEN / REORDERED / DUP_SEQ / TRUNCATED;校验失败的 trace,
其 GateRecord/Approval 引用自动失效。**锚点三层(自包含)**:①
checkpoints 表(控制面独占写)② 定期原子导出到非控制面 uid 的只读目录
(所有权分离,实现入环境指纹)③ 带外链头登记(决策收件箱/人工日志,
每 N 批次)。诚实边界:提供相对锚点的篡改可检测性;不防御同时控制链与
全部锚点层的攻击者;签名锚点 = TBD。禁止记录原始凭证与不必要 D3;
追加仅控制面,读 = 人/审计;保留默认 180d。

---

## C-13(S1-013)数据分类契约(v4,P1-04)

规则正文同架构 §2.4。Schema 补 EgressDecision 条件约束(if/then):

```json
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
  "additionalProperties": false}
```

DataLabel(D1 ⇒ 确认三字段)、DowngradeRecord、ProviderMatrixEntry
(D3 结构性禁入)同 RC3;矩阵为空(DEC-002)→ 一切外发 deny。

---

## C-14(S1-014)错误与超时契约(v4,P1-06 全量目录)

错误对象 `{code, retryable, escalate, detail?, policy_version,
trace_id}`。**全量目录**(每码一行;新增 = minor,禁改语义):

| 码 | retryable | 说明 |
|----|-----------|------|
| PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION | 否 | 权限类(改策略/环境后重试) |
| EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID / EXEC_PATH_ESCAPE / EXEC_FENCE_STALE | 否 | 执行校验类 |
| EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED | 是(预算内) | 执行运行期 |
| GATE_MISSING / GATE_STALE_RECORD | 否 | 闸门记录缺失/已失效 |
| GATE_FAILED | 是(预算内) | 闸门拒绝 → rework |
| GATE_ESCALATED | 否 | 升人 |
| **GATE_ERROR** ▲ | 是(执行器故障,预算内) | 闸门执行器 error 结果(C-02 error 路径) |
| APPROVAL_MISSING / APPROVAL_EXPIRED / APPROVAL_REVOKED / APPROVAL_AUTHORITY / APPROVAL_SELF_FORBIDDEN | 否 | 审批类 |
| CANDIDATE_STALE / CANDIDATE_MISMATCH / REJECT_NOT_QUEUED | 否 | 候选类 |
| COMMIT_NO_RECORD / COMMIT_STALE_GENERATION | 否 | 提交登记类 |
| BROKER_OP_UNKNOWN / BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID | 否 | Broker |
| BROKER_RATE_LIMITED | 是(退避) | Broker |
| IDEMPOTENCY_CONFLICT / VERSION_CONFLICT | 否 | 一致性(调用方重读) |
| **AGGREGATE_MISMATCH** ▲ | 否 | 单聚合违规(C-10/N25) |
| STORE_UNAVAILABLE / POLICY_UNAVAILABLE / EXECUTOR_UNAVAILABLE | 是(退避) | **期间 fail-closed** |
| SERVER_PROTECTION_UNKNOWN | 否 | 真实合并拒绝 |
| **MERGE_FROZEN** ▲ | 否 | 全局合并冻结生效中(C-02/N12) |
| DATA_EGRESS_DENIED(+reason_code 五枚举) | 否 | 出口门禁 |
| LEASE_REVOKED / LEASE_UNCONFIRMED | 否 | 租约(接管流程) |
| TRACE_CHAIN_INVALID(BROKEN/REORDERED/DUP_SEQ/TRUNCATED) | 否 | 证据失效 |

超时铁律:一切操作有超时;超时必拒/升,无默认通过。调用方责任:透传
稳定码 + trace_id,禁吞错降级。

---

## C-15(S1-015)负向测试规格(v4,P1-05 全表内联;**仅规格,未执行**)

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
| FLEET-S3-N15 | N10 | 篡改/删除/重排/截断/重复序号 span | 验证作业 | TRACE_CHAIN_* 告警;依赖证据失效 | UT |
| FLEET-S3-N16 | N11 | FastLane 绕谓词;BreakGlass 过期/无理由/自审 | 求值 | 拒绝+告警+审计 | UT |
| FLEET-S3-N17 | — | 命令超时/超内存/超输出 | exec | 受控终止;EXEC_*;无放行 | IT |
| FLEET-S3-N18 | N12 | EventStore/策略/执行器不可用 | 求值 | fail-closed 拒绝 | FI |
| FLEET-S3-N19 | N7 | 两路并发 commit_transition 同版本 | 并发 | 一胜一 VERSION_CONFLICT | RA |
| FLEET-S3-N20 | N3 | 审批到期瞬间合并 / 候选重建瞬间合并 | 并发 | 过期/陈旧者拒绝 | RA |
| FLEET-S3-N21 | N6 | 降级批准与外发判定并发 | 并发 | 判定按策略快照;无撕裂读;不追溯 | RA |
| FLEET-S3-N22 | N4/N5 | workspace 内符号链接指向外部 | exec | EXEC_PATH_ESCAPE | UT |
| FLEET-S3-N23 | N8 | intent ∧ dispatch_started_at 已写后崩溃 | 恢复 | 对账优先;non_idempotent 不重发 | FI |
| FLEET-S3-N24 | N10 | RC3/C-12 固定向量(C-12 §向量) | 两独立实现按 JCS+排除表计算哈希 | 与向量逐字节一致 | UT |
| FLEET-S3-N25 | N7 | 单次 transition 修改两个既有聚合 | commit_transition | AGGREGATE_MISMATCH 拒绝(Effect 创建豁免除外) | UT |
| FLEET-S3-N26 ▲ | N1 | 以非队列服务身份执行 revert | 直推 revert 提交 / 队列外调用 | 服务端拒绝;MERGE_FROZEN/REJECT_NOT_QUEUED | IT |

覆盖核对:N1→N01/N26;N2→N02/03/04;N3→N05/N20;N4→N06/07/08/N22;
N5→N09;N6→N10/N21;N7→N12/N19/N25;N8→N13/14/N23;N9→N11;N10→N15/
N24;N11→N16;N12→N18/MERGE_FROZEN 语义。合计 **26 条;全部为规格,
未实现未执行**。

---

## S1 退出条件核对(v4;第 8 步重核)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.exec.v1
  / fleet.data.v1 / trace.v1;本文件 v1.0.0-rc4);
- [x] N1–N12 每条有契约级负向测试定义(C-15,26 条);
- [ ] 独立评审确认契约内部一致(**架构负责人三轮自审不能替代外部
  交叉评审**;建议 CODEX 审 RC4,切面:C-10 单聚合豁免与 C-11 窗口表
  的相容性、C-12 向量复算、C-02 修订后状态机与 C-09 的恢复闭环、
  git_object_sha/content_digest 拆分的字段重定向完备性);
- [ ] 用户批准契约冻结(批准时 rc4 → v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(三重结构性关闭维持不变)。
