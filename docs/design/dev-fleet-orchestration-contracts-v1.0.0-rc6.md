# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc6

- 状态:**S1 契约冻结候选稿第 6 版(FLEET-S1-REVIEW-005 定向修订)**;
  待独立外部交叉评审 + 用户批准;批准后升 v1.0.0,N1–N12 达 C 态
- 日期:2026-10-24
- 取代:v1.0.0-rc5(**RC1–RC5 均保留,不覆盖不删改**);基准:架构稿
  v0.3.3 + roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权契约审查修订;不实现、不运行
  项目代码或测试、不提交推送、不改远端保护配置)
- 变更规则:semver;破坏性 = major;可选新增 = minor;文字 = patch;
  变更带版本与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12,format 按断言;时间 RFC3339 UTC;
  Git 对象名 = 40 位小写 hex(sha1,实测);内容摘要/链值 = 64 位小写
  hex(SHA-256);UUID = UUIDv4 正则;规范化 = RFC 8785(JCS);错误码
  见 C-14
- **本文件自包含:实现者无需读取 RC1–RC5;各 $id Schema 亦自包含
  (无跨 $id 引用,v5 P1-03 修正)**

## 现有限制(维持不变)

供应商矩阵空(DEC-002)→ 模型外发关;server_protection unknown → 真实
合并拒;WSL 探测未执行 → 执行层 dry-run;**BreakGlass S1 默认关闭**
(C-02 §BG/§DEC-101)。本修订不改变上述限制。

---

## 0. 自 RC5 的修订记录(FLEET-S1-REVIEW-005)

结论:**4 项 P0 + 4 项 P1**(4+4=8,表项与声明数双检一致)。全部为
设计修订(D 态);Event 向量重算是哈希规则修订的**必要**结果(非无谓
重算),Span/Checkpoint 向量**原样保留**(规则未变);不构成测试执行。

### P0

| ID | RC5 位置(行号) | 修改前问题 | 修改后规则(RC6) | 交叉引用 |
|----|----------------|-----------|-----------------|---------|
| P0-1 | L629–649 | 重放伪码字段名与 DDL 不一致(`INSERT idempotency(key, digest, first_result)` 应为 idempotency_key/request_digest/first_result_json);`version=该对象事件序数` 含混;**首幂等结果(first_result_json)的重放恢复规则缺失**;时间字段重建未定义 | 重放算法 v6:全列名对照 DDL;version = 该对象事件流内的**序数计数器**(逐事件 +1,首事件=1);idempotency 首见登记(键/摘要/first_result 三列精确名);**first_result_json 重建公式** = {该事件组末事件后的对象 version, 该组全部 event_ids};**事件分组规则** = 共享相同 (idempotency_key, request_digest) 的连续事件属同一次事务;时间字段重建:objects.created_at = 该对象首事件 created_at、updated_at = 末事件 created_at(outbox 同理) | C-10↔C-12 |
| P0-2 | L578–649 | **事件日志不足以重建全部对象**:GateRecord/ApprovalRecord/Merge/MergeCandidate 等对象的写入未要求发事件;dispatch 标记(非状态字段变更)无事件类型;重放闭合性无证明 | **全量事件化规范**:① 事件类型目录:`object_created / object_changed / effect_created / effect_dispatch_marked / span_recorded / checkpoint_recorded`;② **任何契约对象的创建或修改(含非状态字段,如 dispatch_started_at/invalidated_at/revoked_at)必须发事件**,否则该写非法;③ 重放闭合表:逐对象类型列出"由哪些事件类型重建"(§C-10 重放闭合表),证明事件日志 ⇒ 全部对象 + 投影可重建;④ 重放对 Effect 逐字段恢复(含 dispatch_started_at) | C-10↔C-11↔C-15 |
| P0-3 | L702 | 事件哈希输入仅 payload,**重放与审计关键元数据(seq/event_id/type/created_at/trace_id)不受完整性保护**——篡改元数据不破坏链 | 事件哈希输入升级为**完整事件记录**:`hash = SHA256(UTF8(JCS(record − {hash})) ‖ ASCII(record.prev_hash))`,record = {seq, event_id, trace_id, type, payload, created_at, prev_hash};**Event 向量必要重算**(新值 24c8…7eed;v5 旧值 0410…96ca 系旧规则,作废注明);Span/Checkpoint 向量**原样保留**(规则未变);新增 N27 元数据篡改检测 | C-12↔C-15 |
| P0-4 | L387–436 | 四工具 param_schema 未以正式 JSON 给出(仅表格);ParamField 无条件约束(enum 无 enum_values、integer 无界、text 无上限的非法组合未禁);注册表绑定规则缺失 | ParamField 增 **if/then 条件约束**(enum⇒enum_values 非空;integer⇒minimum≤maximum;type=text⇒max_length≤262144;path/git_object_sha/content_digest/uuid 按格式校验);**四工具完整 param_schema JSON**(git_read/test_run/lint/file_edit_local);注册表绑定规则(tool 唯一解析到 registry_version 快照;args 键 ⊆ param_schema;required 全出现) | C-04 |

### P1

| ID | RC5 位置 | 修改前问题 | 修改后规则 | 交叉引用 |
|----|----------|-----------|-----------|---------|
| P1-1 | L278 vs C-11 | C-02 与 C-11 的 revert 终态条件表述不同步(failed 前置 vs 状态机终态) | 统一终态映射:revert Effect ∈ {confirmed, reconciled} ⇒ 任务 failed;manual_disposition ⇒ 人裁决 → failed 或 escalated(完整性疑点 → quarantined);**恢复期(recovery_mode 或全局冻结)冻结一切新派发/合并;人工解除四条件统一**(根因文档化 + Effect 全对账 + trunk green + 收件箱批准) | C-02↔C-11 |
| P1-2 | L533 区域 | trace_spans 缺 (trace_id, seq) 唯一约束——TraceSpan.seq 的唯一性只在文字层 | DDL 增 `UNIQUE(trace_id, seq)`;重放校验含 seq 连续 + 唯一 | C-10↔C-12 |
| P1-03 | C-04/C-13 | $ref 跨 $id(fleet.exec.v1 / fleet.data.v1 → fleet.objects.v1)使单文件校验器不可用 | uuid/git_object_sha/content_digest 三个格式定义**内联**进 fleet.exec.v1 与 fleet.data.v1;各 $id 自包含,可独立加载校验 | C-04↔C-13 |
| P1-04 | L335 | FLEET-S1-DEC-101 仅一句带过,待决项/影响/责任/时点未结构化 | 专设 DEC-101 登记块(§C-02 §DEC-101):描述/两种裁定的影响/决策责任(业务负责人,外部评审仅建议)/时点(S2 前)/当前处置(S1 关闭) | C-02 |

**复核后维持不变**:幂等查找先于版本检查;Effect 创建豁免(单聚合);
PV 五态矩阵;gate_id=G0–G4;单持租者;judge 审批仅建议;fail-closed
三限制 + BreakGlass 关闭;**Span/Checkpoint 两个哈希向量逐字节原样保留**。

---

## BLOCKED 登记册 / 待确认

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商矩阵 | 空 = DEC-002 待决 | 外发结构性关闭 |
| server_protection | unknown | 真实合并拒绝 |
| WSL 能力探测 | 未执行(S3) | 执行层 dry-run |
| 远端 Git 对象格式 | 本地实测 sha1;sha256 场景待确认 | 届时 major 升级 |
| **FLEET-S1-DEC-101** | **待决**(见 §C-02 §DEC-101) | BreakGlass 启用评估属 S2 门 |
| 默认参数 | 审批 72h/心跳 30s/TTL 120s/退避 30s×2^n≤1h/Trace 180d | 冻结于批准时 |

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

## C-02(S1-002)Task 状态机(v6,P1-1 终态统一)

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
| merge_queued→failed | MC | post_verify 红(commit_present=true);revert Effect 已 reconciled | revert Effect 证据 + 归因记录 | — | — | 低风险自动;余是 |
| merge_queued→recovery_required | MC | post_verify unknown / commit_present=false / revert 未决 | 核验记录 + S0 告警 + Effect 状态快照 | — | — | **是**(全局冻结) |
| running→recovery_required | CP/看门狗 | 租约未确认/崩溃 | 事件记录 | — | — | 接管按 C-08 |
| recovery_required→merge_queued/failed/completed/quarantined | H | 四要素解除(下) | 处置结论 + 对账证明 | — | — | **是** |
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
| red | true | 默认归因本合并(串行队列)→ revert + failed |
| red | **false** | 本合并未落而主干红 = 外部异常 → recovery_required + S0 + 全局冻结 |
| unknown | true/false | recovery_required + S0 + 全局冻结 |

### recovery_required 规范

进入条件(PV 矩阵三行 / 租约未确认 / revert 未决 / 巡检异常);持久化
证据(核验记录、事件快照、Effect 状态、环境指纹);告警 S0;人工解除
四条件(根因文档化 + Effect 全对账 + trunk green + 收件箱批准);出口:
merge_queued(重跑)/ failed / completed(仅当证据确认合并存在且
green)/ quarantined。

### completed 严格前置(缺一禁止)

① 谓词全过 ② post_verify green ③ commit_present=true ④ 无未对账
revert Effect ⑤ 无生效全局冻结 ⑥ 无未决 recovery。

### 巡检

独立 trunk 巡检发现红**或未知** → 全局冻结(fail-closed)→ 排查;
解除 = green + 人确认。巡检红不改变已完成任务状态。

**revert 终态统一映射(P1-1,C-02 与 C-11 唯一权威表)**:

| revert Effect 终态 | 任务终态/去向 |
|--------------------|--------------|
| reconciled(revert 提交已在主干核验存在,补偿完成) | **failed**(补偿完成;归因记录入证据) |
| confirmed(revert 已执行确认,对账未跑) | 维持 recovery_required,待对账 → reconciled |
| manual_disposition(人裁决) | 人裁决结果:**failed**(放弃补偿)或 **escalated**;完整性疑点 → **quarantined** |

**恢复期冻结与人工解除(统一条款)**:凡处于 recovery_mode(重放)或
全局冻结(trunk 红/unknown、revert 未决、巡检异常、依赖不可用)期间:
新派发、新合并、新 revert 一律拒绝(MERGE_FROZEN);人工解除四条件:
① 根因文档化 ② 全部相关 Effect 对账完成 ③ trunk green
④ 决策收件箱批准。四条件缺一不可。

**BreakGlass(P0-3 延续)**:S1 默认关闭;启用语义 = trailer 预标记 +
自动全局冻结 + 预标记归因 + 执行人禁自审。

### FLEET-S1-DEC-101 登记块(P1-04,待决;不擅改架构基线)

- **待决描述**:N1"主干唯一写者(日常含人)"与架构稿 §4.5 BreakGlass
  队列外直写例外并存——二者为有意设计(例外通道 + 受控窗口),但构成
  表述张力,需业务负责人裁定最终形态;
- **裁定选项与影响**:
  - A 维持:BG = N1 的显式受控例外(预标记 + 自动冻结 + 事后核验 +
    禁自审);影响:架构稿不改,本契约不变,审计按 BG 规则;
  - B 修订:取消 BG 直写,一切修复经 FastLane(队列内加急);影响:
    架构稿 §2.2/§4.5/N1 需人审修订,契约相应 minor 变更;
- **决策责任**:业务负责人(用户)裁决;外部评审可提建议;任何智能体
  不得裁决或默认选择;
- **决策时点**:S2 启动前必须裁决(BG 启用评估是 S2 门条件之一);
- **当前处置**:S1 阶段 BG = off,关闭期无冲突行为;本契约对"关闭"与
  "启用"两种形态均给出完整定义,裁决不阻塞 S1。

---

## C-03(S1-003)权限策略(自包含)

subject ∈ `worker | lead | judge | platform_service | human | breakglass`;
资源枚举 / 默认拒绝求值序 / 拒绝码五枚举 / 全判定审计 /
data_downgrade 限 human 数据责任角色;规范矩阵 = 架构稿 §2.2(权威),
冲突从严并登记。

---

## C-04(S1-004)ExecSpec 与工具注册表(v6,P0-4/P1-03 正式 Schema)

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
  "ParamField": {"type": "object", "required": ["type"],
    "allOf": [
      {"if": {"properties": {"type": {"const": "enum"}}, "required": ["type"]},
       "then": {"required": ["enum_values"],
                "properties": {"enum_values": {"type": "array", "minItems": 1,
                               "items": {"type": "string"}}}}},
      {"if": {"properties": {"type": {"const": "integer"}}, "required": ["type"]},
       "then": {"properties": {"minimum": {"type": "integer"},
                               "maximum": {"type": "integer"}}}},
      {"if": {"properties": {"type": {"const": "text"}}, "required": ["type"]},
       "then": {"properties": {"max_length": {"type": "integer",
                              "maximum": 262144}}}}],
    "properties": {"type": {"enum": ["path","enum","integer","boolean","uuid",
                                     "git_object_sha","content_digest","text"]},
                   "enum_values": {"type": "array", "items": {"type": "string"}},
                   "minimum": {"type": "integer"}, "maximum": {"type": "integer"},
                   "max_length": {"type": "integer"},
                   "required": {"type": "boolean"},
                   "description": {"type": "string"}},
    "additionalProperties": false,
    "description": "path=text+运行期 realpath 限定;uuid/git_object_sha/content_digest 按 fleet.objects.v1 同款正则校验(已内联);text 仅允许用于写文件类参数;其余条件约束见 allOf"},
  "ToolRegistryEntry": {"type": "object",
    "required": ["tool","exec_mode","param_schema","allowed_path_scope","net_default","produces","registry_version"],
    "properties": {
      "tool": {"type": "string", "pattern": "^[a-z][a-z_]{1,63}$"},
      "exec_mode": {"const": "argv"},
      "param_schema": {"type": "object",
        "description": "字段名 → ParamField;对象级 additionalProperties 禁止"},
      "allowed_path_scope": {"type": "array", "items": {"type": "string"}, "minItems": 1},
      "net_default": {"enum": ["none","proxy_allowlist"]},
      "produces": {"type": "array", "items": {"type": "string"}},
      "registry_version": {"type": "string"}},
    "additionalProperties": false}}}
```

**四工具正式 param_schema(P0-4,完整 JSON)**:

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

---

## C-05(S1-005)CredentialBroker(自包含)

注册表条目 `{op_id, param_schema, output_schema, scope, ttl_s,
audit:"required", sanitizers[]}`。API:`request_op(op_id, task_id,
params, request_digest) → {result, digest_confirmation}`。校验序:op
存在 → 任务授权 → params 合 Schema → 宿主执行 → 输出脱敏(secret
模式 + 结构化移除)→ 返回;永不返回原始凭证;每次 op 追加审计
(op_id/task/digest/结果,无密钥内容)。错误码见 C-14。BLOCKED:外部
凭证类 op 因 DEC-002 结构性不存在(注册表空)。

---

## C-06(S1-006)GateRecord 生命周期(自包含)

仅 GateEngine 真实执行后创建;executor_version/evidence_digest 必填;
绑定五元组;失效 append-only;gate_id=G0–G4;G5 → ApprovalRecord。
**v6 注**:GateRecord 创建/失效同样发事件(object_created /
object_changed),纳入重放(C-10 事件目录)。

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
代次;⑥ server_protection_status == enabled_and_trusted(现 unknown
→ 拒);⑦ 控制面/策略/存储/必需执行器可用(fail-closed);⑧ 无未
解除全局冻结(含 revert 未决、巡检红/unknown、依赖不可用)。

**拒绝码**:COMMIT_NO_RECORD / COMMIT_STALE_GENERATION / CANDIDATE_STALE
/ REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN / MERGE_FROZEN /
POST_VERIFY_INCONCLUSIVE。合并后处置按 C-02 PV 矩阵;revert 授权与
通道正交(唯一出口, N1 不破例);BreakGlass 见 C-02 §BG(S1 关闭)。

---

## C-10(S1-010)EventStore DDL / API / 事件目录 / 重放(v6,P0-1/P0-2/P1-2)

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

**事件类型目录(P0-2;任何契约对象的创建或修改必须发事件,否则该写
非法——全量事件化规范)**:

| 事件 type | 触发 | 重放作用 |
|-----------|------|---------|
| object_created | 任何契约对象创建(Task/Lease/GateRecord/ApprovalRecord/MergeCandidate/Merge/Effect/…) | objects 插入该对象 v=1 |
| object_changed | 任何既有对象的状态或非状态字段变更(含 invalidated_at/revoked_at/revoke_reason/dispatch_started_at) | objects 状态/字段更新 |
| effect_created | Effect 在所属聚合事务内创建(= object_created 特化,payload=完整初始 Effect) | objects 插入 Effect + outbox 投影行 |
| effect_dispatch_marked | 派发器写 dispatch_started_at(= object_changed 特化) | 更新 Effect.dispatch_started_at + outbox 列 |
| span_recorded | span 写入 | trace_spans 插入 |
| checkpoint_recorded | checkpoint 写入 | checkpoints 插入 |

每个事件 payload 必含 object_type/object_id/actor;状态类事件必含
from_state/to_state;归属事务的事件必含 idempotency_key/request_digest
(effect_created 继承所属事务的幂等字段)。**重放闭合表(P0-2)**:

| 对象/投影 | 重建自 |
|-----------|--------|
| objects 全部类型 | object_created + object_changed(+effect_created)|
| idempotency | 按 (idempotency_key, request_digest) 分组的 transition 事件首见登记 |
| outbox 投影 | effect_created + effect_dispatch_marked + object_changed(Effect)|
| trace_spans / checkpoints | span_recorded / checkpoint_recorded |

**事件分组规则(P0-1)**:共享相同 (idempotency_key, request_digest)
的事件属同一次事务;**first_result_json 重建公式**:该组末事件处理完成
后的对象 version + 该组全部 event_ids。

**commit_transition 规范伪码(v6;哈希按 C-12 全记录规则)**:

```
commit_transition(expected_version, events[], idempotency_key,
                  request_digest, outbox_effects[]):
  BEGIN IMMEDIATE
  row := SELECT request_digest, first_result_json FROM idempotency
         WHERE idempotency_key = ?
  IF row:
     IF row.request_digest == request_digest:
        ROLLBACK; return {result: row.first_result_json, deduplicated: true}
     ELSE: ROLLBACK; return IDEMPOTENCY_CONFLICT
  v := SELECT version FROM objects
       WHERE object_type = ? AND object_id = ?
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  new_version := v + 1
  FOR e IN events:
      e.event_id := uuid4()
      record := {seq: 分配序, event_id, trace_id, type: "state_transition"
                 或 "effect_created", payload: e.payload+{object_type,
                 object_id, from_state, to_state, actor,
                 idempotency_key, request_digest},
                 created_at: now, prev_hash: 链尾}
      e.hash := SHA256(UTF8(JCS(record)) ‖ ASCII(record.prev_hash))
      INSERT INTO events(...)
  INSERT INTO idempotency(idempotency_key, request_digest,
                          first_result_json={new_version, event_ids})
  UPDATE objects SET version=new_version, state_json=?, updated_at=?
  FOR fx IN outbox_effects:
      INSERT INTO objects(object_type="Effect", object_id=fx.effect_id,
                          version=1, state_json=<intent 初始态>, ...)
      INSERT INTO outbox(..., state="intent", attempts=0,
                         dispatch_started_at=NULL, ...)
      -- effect_created 事件已含于 events[](type=effect_created)
  COMMIT; return {new_version, event_ids}
```

**重放算法(v6;P0-1 全字段对照 + P0-2 闭合)**:

```
replay():
  进入 recovery_mode(暂停派发/合并/巡检动作;N12)
  目标 = 全新临时库
  per_object_seq := 空映射(对象 → 已见事件计数)
  prev := SHA256("fleet.events.genesis")
  FOR e IN events(按 seq 升序):
      断言 e.prev_hash == prev
      断言 e.hash == SHA256(UTF8(JCS(e.record − {hash})) ‖ ASCII(prev))
      断言 (e.trace_id, e.payload.seq_span) 若为 span 则 UNIQUE
      -- ▲ 断言使用与 DDL 相同的列名与字段(P0-1)
      o := e.payload.object_type + "/" + e.payload.object_id
      per_object_seq[o] := (per_object_seq[o] 或 0) + 1
      IF e.type = "object_created" 或 "effect_created":
         INSERT objects(type, id, version=1,
                        state_json=<created 事件初始态或 to_state>,
                        created_at=e.created_at, updated_at=e.created_at)
      ELSE IF e.type = "object_changed" 或 "effect_dispatch_marked":
         UPDATE objects SET version=per_object_seq[o],
                state_json=<to_state/字段补丁>,
                updated_at=e.created_at
      IF e.payload.idempotency_key 存在
         且该键在重建库首见:
         INSERT idempotency(idempotency_key=e.payload.idempotency_key,
            request_digest=e.payload.request_digest,
            first_result_json={new_version: per_object_seq[o],
                               event_ids: 该组全部 event_ids})   -- ▲ P0-1
      IF object_type = "Effect":
         INSERT/UPDATE outbox 投影(state=to_state,
            dispatch_started_at=payload.dispatch_started_at,
            created_at=首事件 created_at, updated_at=末事件 created_at)
      IF e.type = "span_recorded": INSERT trace_spans(...)
      IF e.type = "checkpoint_recorded": INSERT checkpoints(...)
      prev := e.hash
  全链 + seq 唯一/连续 + 全对象非空校验通过
      → 原子替换主库,保持 recovery_mode 待人批准恢复
  任一失败 → 终止并保留证据;禁止静默重建(N12)
```

投影不一致检测与重建、恢复模式(recovery_mode 暂停派发/合并/巡检)、
busy 重试带上限 → STORE_UNAVAILABLE(fail-closed)、备份演练(N12)
条款如上文;重复重放幂等(全新库 + 确定性);重放与派发互斥。

---

## C-11(S1-011)Effect 状态机(v6,P1-1 全文内联)

```
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed |(确定失败)→ retry |(不确定)→ manual_disposition
```

派发标记:外呼前必须写 dispatch_started_at(状态仍 intent)。
崩溃窗口五覆盖:W1 提交前(无记录)→ 无处置;W2 intent 无标记 →
安全重派(同键);W3 标记后外呼未知 → 对账优先;W4 成功未标 → 对账
优先;W5 executed 未确认 → 对账优先。对账:idempotent 键查;否则摘要/
目标检索;成功 → confirmed;确定失败 → retry;查不到/不确定 →
manual_disposition + S1 告警。unknown capability 按 non_idempotent
(先查后发,查不到不发)。confirmed 免疫重放。
派发器/对账器 = 控制面单例线程;退避 next_action_at = now +
min(30s×2^attempts, 1h)。
**终态统一(与 C-02 唯一权威表一致)**:Effect 业务终态 ∈
{reconciled, manual_disposition};revert 类 Effect:reconciled ⇒ 任务
failed;manual_disposition ⇒ 人裁决(failed/escalated/quarantined)。
**恢复期冻结与人工解除**见 C-02 统一条款。全部状态迁移与派发标记均发
事件(C-10 目录),重放可重建。

---

## C-12(S1-012)Trace / 规范化 / 哈希链与固定向量(v6,P0-3)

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

**固定测试向量(三个;Span/Checkpoint 原样保留自 RC5——规则未变,
逐字节未重算;Event 因规则修订必要重算,v5 旧值作废注明)**:

```
── 向量 1:Span(规则未变,原样保留)──
trace_id  = 3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01
prev_hash = c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588
canonical(span − {span_hash}) =
{"ended_at":"2026-10-24T00:00:01Z","evidence_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","parent_span_id":null,"prev_hash":"c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588","refs":{"lease_generation":1,"task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"},"schema_version":"fleet.trace.v1","seq":1,"span_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03","started_at":"2026-10-24T00:00:00Z","status":"ok","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"gate_run"}
span_hash = 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91

── 向量 2:Event(v6 全记录规则重算;v5 旧值 04107727…f96ca 为
   payload-only 旧规则产物,作废)──
prev_hash = d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3
            ( = SHA256("fleet.events.genesis") )
canonical(record − {hash}) =
{"created_at":"2026-10-24T00:00:00Z","event_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c04","payload":{"actor":"control_plane","from_state":"validating","idempotency_key":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01:awaiting_approval:v1","object_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10","object_type":"Task","request_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","to_state":"awaiting_approval"},"prev_hash":"d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3","seq":1,"trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"state_transition"}
hash = 24c836964f563298339aab15ca899d15dbe867ba7029146d05ec985432277eed

── 向量 3:Checkpoint(规则未变,原样保留)──
prev_checkpoint_hash = c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95
                       ( = SHA256("fleet.checkpoints.genesis") )
canonical(checkpoint − {checkpoint_hash}) =
{"chain_head":"7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91","created_at":"2026-10-24T00:00:02Z","last_seq":1,"prev_checkpoint_hash":"c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95","store":"anchor","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"}
checkpoint_hash = b1ec024c879243cf003c9daffa9efa6804368c129c061fa4f11d28aa609c2c86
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
    "description": "D3 结构性禁入。当前矩阵为空 = DEC-002 待决,不视为批准"},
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
| TRACE_CHAIN_INVALID(subcode: BROKEN/REORDERED/DUP_SEQ/TRUNCATED) | 否 | 是 | 否(但依赖证据失效) | 证据排查;依赖审批自动失效 |

超时铁律:一切操作有超时;超时必拒/升,无默认通过。调用方责任:透传
稳定码 + trace_id,禁吞错降级。新增码 = minor;禁改既有码语义。

---

## C-15(S1-015)负向测试规格(v6 全表内联;**仅规格,未执行**)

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
N10→N15/N24/N27;N11→N16;N12→N18/MERGE_FROZEN。合计 **28 条;全部为
规格,未实现未执行。**

---

## S1 退出条件核对(v6)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.exec.v1
  / fleet.data.v1 / trace.v1;本文件 v1.0.0-rc6);
- [x] N1–N12 每条有契约级负向测试定义(28 条);
- [ ] 独立评审确认契约内部一致(五轮自审不能替代外部交叉评审;建议
  切面:C-10 事件目录的完备性(是否存在未事件化的对象变更)、重放算法
  与 DDL 的最终字段对照、C-12 全记录规则与三向量的自洽、C-04 ParamField
  约束可实现性、DEC-101 待决登记充分性);
- [ ] 用户批准契约冻结(批准时 rc6 → v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(外发关/真实合并拒/dry-run/
  BreakGlass 关闭)。
