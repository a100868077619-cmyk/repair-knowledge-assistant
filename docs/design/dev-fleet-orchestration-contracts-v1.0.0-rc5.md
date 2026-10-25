# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc5

- 状态:**S1 契约冻结候选稿第 5 版(FLEET-S1-REVIEW-004 修订)**;待
  独立外部交叉评审 + 用户批准;批准后升 v1.0.0,N1–N12 达 C 态
- 日期:2026-10-24
- 取代:v1.0.0-rc4(**RC1–RC4 均保留,不覆盖不删改**);基准:架构稿
  v0.3.3 + roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权契约审查修订;不实现、不运行
  项目代码或测试、不提交推送、不改远端保护配置)
- 变更规则:semver;破坏性 = major;可选新增 = minor;文字 = patch;
  变更带版本与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12,format 按断言;时间 RFC3339 UTC;
  Git 对象名 = 40 位小写 hex(sha1,实测);内容摘要/链值 = 64 位小写
  hex(SHA-256);UUID = UUIDv4 正则;规范化 = RFC 8785(JCS);错误码
  见 C-14
- **本文件自包含:实现者无需读取 RC1–RC4**

## 现有限制(维持不变)

供应商矩阵空(DEC-002)→ 模型外发关;server_protection unknown → 真实
合并拒;WSL 探测未执行 → 执行层 dry-run。**BreakGlass 在 S1 阶段默认
关闭**(C-02 §BG)。本修订不改变上述限制。

---

## 0. 自 RC4 的修订记录(FLEET-S1-REVIEW-004)

结论:**4 项 P0 + 3 项 P1**(表项 4+3=7,与声明数双检一致)。全部为
设计修订(D 态);测试向量为本档编写期以独立参考实现(Python hashlib
标准库)计算,不构成测试执行;N24/N25/N26 仍属 S3 未执行。

### P0

| ID | RC4 位置(行号) | 修改前问题 | 修改后规则(RC5) | 交叉引用 |
|----|----------------|-----------|-----------------|---------|
| P0-1 | L441–523 | ①伪码 `WHERE key = idempotency_key` 与 DDL 列 `idempotency_key` 不一致;②Effect 创建伪码字段(`type=/id=`)与 objects 列名不符;③存储信封声明 created_at 但 objects 表无该列;④idempotency_key/outbox.effect_id 的 TEXT PRIMARY KEY 无 NOT NULL(SQLite 主键空值兼容风险);⑤操作↔表读写矩阵缺失 | ①伪码改 `WHERE idempotency_key = ?`;②Effect 创建显式写 `object_type="Effect", object_id=effect_id, version=1, state_json=<初始态>`;③objects 表补 `created_at NOT NULL`;④全部主键列显式 NOT NULL 并注明 SQLite 空值行为;⑤新增操作↔表矩阵与事务边界表 | C-01↔C-10 |
| P0-2 | L478–523;C-11 | Effect 内联创建**未产生可重放事件证据**;重放无法重建 Effect 权威对象与 outbox 投影;重复重放/重放失败/投影不一致无处置 | ①每个新建 Effect 同事务追加 `effect_created` 事件(from=NULL,to=intent,payload=完整初始 Effect);②重放算法(§C-10)从 events 确定性重建 objects/idempotency/outbox/trace_spans/checkpoints;③重复重放幂等(全新库+确定性);④重放失败→恢复模式人工处置,禁静默;⑤投影不一致→比对作业+`outbox_rebuild_from_objects()`;⑥重放期间全局暂停派发与合并 | C-10↔C-11↔C-12 |
| P0-3 | C-02 L277–304;C-09 L416–437 | 合并后异常矩阵不完备:green∧commit_present=false、red∧commit_present=false 无处置;revert 未决状态迁移与冻结规则缺失;recovery_required 无进入/证据/解除规范;completed 前置不严格;BreakGlass 与唯一出口关系未定义 | ①五态处置矩阵(§C-02 PV 矩阵,含矛盾态→recovery_required);②revert 未决 ⇒ 任务 recovery_required + 全局冻结(MERGE_FROZEN),确认后 → failed;③recovery_required 进入/证据/S0 告警/人工解除四要素 + 四出口;④completed 严格前置六条件枚举;⑤**BreakGlass S1 默认关闭**,启用语义(强制 trailer + 自动全局冻结 + 预标记归因)与架构基线冲突登记(FLEET-S1-DEC-101,不擅改);⑥巡检红/未知 → 全局冻结 | C-02↔C-09↔架构 §4.5–§7 |
| P0-4 | C-04 L321–371 | ExecSpec 无正式 JSON Schema;param_schema 仅文字;四工具无具体参数 Schema;注册表无版本快照 | 补 `fleet.exec.v1` 完整 Schema(ExecSpec/ToolRegistryEntry/ParamSchema 元约束);**四工具具体 args Schema**(git_read/test_run/lint/file_edit_local,含 CAS 写守卫);注册表快照 fleet.tools.dryrun.v1;校验序与"先拒后执行"语义冻结 | C-04 |

### P1

| ID | RC4 位置 | 修改前问题 | 修改后规则 | 交叉引用 |
|----|----------|-----------|-----------|---------|
| P1-1 | C-13 | DataLabel/DowngradeRecord/ProviderMatrixEntry 引用自 RC3 未在 RC4 全文出现;待决业务决策未标注 | 四个 $defs 全文内联;供应商矩阵空 = **DEC-002 待决**(不编造批准);降级须 human 数据责任角色 approval_id | C-13 |
| P1-2 | C-12/C-14 | TRACE_CHAIN_INVALID 与 BROKEN/REORDERED/DUP_SEQ/TRUNCATED 命名关系未定(疑似双码);缺 POST_VERIFY_INCONCLUSIVE;码表无"调用方动作"列 | 统一:**主码 TRACE_CHAIN_INVALID,子情形为 detail.subcode**(非独立码);新增 POST_VERIFY_INCONCLUSIVE;全目录每码标注 retryable/escalate/触发全局冻结/调用方动作 | C-12↔C-14↔C-15 |
| P1-3 | C-12 L554–589;C-15 N24 | 仅 Span 向量 + genesis 常量;无非 genesis Event/Checkpoint 向量 | 补 Event 向量(prev=events genesis,hash=0410…96ca)与 Checkpoint 向量(prev=checkpoints genesis,hash=b1ec…2c86),各含输入字段/排除字段/canonical/前序哈希/终值;N24 覆盖三类向量 | C-12↔C-15 |

---

## BLOCKED 登记册 / 待确认(不编造事实)

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商矩阵 | **空 = DEC-002 待决** | 外发结构性关闭 |
| server_protection | unknown(rulesets 空;保护端点 401) | 真实合并拒绝 |
| WSL 能力探测 | 未执行(S3) | 执行层 dry-run |
| 远端 Git 对象格式 | 本地实测 sha1(40 位);远端 sha256 场景待确认 | 若远端改 sha256 → major 升级 |
| BreakGlass | **S1 默认关闭**;启用需单独审批(C-02 §BG) | 关闭期队列外写入一律拒绝 |
| 默认参数 | 审批 72h/心跳 30s/TTL 120s/退避 30s×2^n≤1h/Trace 180d | 冻结于批准时 |

---

## C-01(S1-001)核心对象 Schema(v5)

**存储信封(P0-1.3)**:object_id、version、created_at、updated_at 由
EventStore `objects` 表列承载(本版 objects 已含 created_at,§C-10),
不入各状态 Schema;TraceSpan/Checkpoint 自带 schema_version。全部
$defs 关闭未知字段。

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
      "description": "span_hash 不进入自身哈希输入(C-12)"},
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

## C-02(S1-002)Task 状态机(v5,P0-3 全项)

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
| merge_queued→completed | MC | **严格前置六条件**(下) | Merge + post_verify + 无未决项证明 | — | — | 否 |
| merge_queued→failed | MC | post_verify 红(commit_present=true);revert Effect 已 reconciled | revert Effect 证据 + 归因记录 | — | — | 低风险自动;余是 |
| merge_queued→recovery_required | MC | post_verify unknown / **commit_present=false(任何 trunk_health)** / revert 未决 | 核验记录 + S0 告警 + Effect 状态快照 | — | — | **是**(全局冻结) |
| running→recovery_required | CP/看门狗 | 租约未确认/崩溃 | 事件记录 | — | — | 接管按 C-08 |
| recovery_required→merge_queued/failed/completed/quarantined | H | 见恢复规范(下);completed 仅当证据确认合并存在且 trunk green | 处置结论 + 全部对账证明 | — | — | **是** |
| 任意活跃→quarantined | CP | 完整性违规/旧代次/安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested | H/L | 无未对账副作用 | 取消审计 | — | — | running 需 H |
| cancel_requested→cancelled | CP | 副作用已对账/未发生 | 对账记录 | — | — | 否 |
| 任意↔blocked | H | 理由必填 | 挂起/恢复记录 | — | — | **是** |
| 任意→failed | CP | 预算尽/不可恢复 | 失败记录 | — | 终态 | 否 |

### PV 处置矩阵(P0-3.1/3.2)

| post_verify | commit_present | 处置 |
|-------------|----------------|------|
| green | true | completed(且满足严格前置全部条件) |
| green | **false** | **矛盾态**(核验绿但提交缺失=完整性疑点)→ recovery_required + S0,防篡改排查 |
| red | true | 默认归因本合并(串行队列)→ revert + failed |
| red | **false** | 本合并未落而主干红 = 外部异常 → recovery_required + S0 + 全局冻结 |
| unknown | true/false | recovery_required + S0 + 全局冻结 |

### revert 未决规则(P0-3.3/3.4)

revert Effect ∈ {intent∧标记后, executed 未确认, retry,
manual_disposition} ⇒ **全局合并冻结持续生效**(谓词第⑧项,
MERGE_FROZEN);任务保持 recovery_required(不进入 failed);对账
confirmed → 任务 failed(补偿完成);manual_disposition → 人处置后
failed 或 escalated。

### recovery_required 规范(P0-3.5)

- 进入条件:PV 矩阵三行 / 租约未确认 / revert 未决 / 巡检异常;
- 持久化证据:核验记录、事件快照、全部相关 Effect 状态、环境指纹;
- 告警:S0;
- 人工解除条件:根因文档化 + 全部相关 Effect 对账完成 + trunk green +
  决策收件箱批准;
- 出口:merge_queued(重跑)/ failed / completed(仅当证据确认合并存在
  且 green)/ quarantined。

### completed 严格前置(P0-3.7,缺一禁止)

① 合并谓词全过;② post_verify green;③ commit_present=true;
④ 无未对账 revert Effect;⑤ 无生效的全局冻结;⑥ 无未决 recovery。
禁止在任何必要条件未满足时进入 completed。

### 巡检(P0-3.6)

独立 trunk 巡检作业发现红**或未知** → 全局冻结(fail-closed,
unknown 也冻结)→ 排查;解除 = green + 人确认。巡检红不改变已完成
任务状态(P0-03/RC3 修正延续)。

### BreakGlass(P0-3.9)

**S1 阶段默认关闭**(策略配置态;启用需单独审批)。契约仍定义启用
语义:① BG 提交强制携带 `BreakGlass-Id` trailer(预标记);② 任何 BG
使用**自动触发全局冻结**,直至事后核验关闭;③ 归因:主干异常排查先查
BG 提交,BG 窗口内异常默认归因 BG(可证伪);④ BG 是 N1 的**显式受控
例外通道**(架构 §4.5),启用即受控例外窗口,执行人禁自审。**架构基线
冲突登记(FLEET-S1-DEC-101,待决)**:N1"唯一写者含人"与 §4.5 BG
例外并存为有意设计;若外部评审裁定架构需改,登记待决,不擅改基线。
关闭期(= S1)队列外写入一律拒绝。

### 并发与重放(P0-3.8)

expected_version 竞争唯一胜者(VERSION_CONFLICT);重复事件由
event_id/seq 唯一约束拒绝;**恢复重放期间全局暂停派发与合并**
(recovery_mode,C-10),重放完成 + 校验通过 + 人批准后恢复;冻结期
并发合并不可能(谓词⑧)。

---

## C-03(S1-003)权限策略(自包含)

subject ∈ `worker | lead | judge | platform_service | human | breakglass`。
资源枚举:`worktree | trunk | network | credential | budget | task_state |
merge_approval | policy_admin | audit | anchor | data_downgrade`。
默认拒绝;求值:显式 deny > allow > 默认 deny。拒绝码:PERM_ROLE /
PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION。规范矩阵 =
架构稿 §2.2(权威);冲突从严并登记。每次判定(allow/deny)追加审计。
data_downgrade 仅 human 数据责任角色。

---

## C-04(S1-004)ExecSpec 与工具注册表(v5,P0-4 正式 Schema)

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
  "ParamField": {"type": "object", "required": ["type"],
    "properties": {"type": {"enum": ["path","enum","integer","boolean","uuid",
                                     "git_object_sha","content_digest","text"]},
                   "enum_values": {"type": "array", "items": {"type": "string"}},
                   "minimum": {"type": "integer"}, "maximum": {"type": "integer"},
                   "max_length": {"type": "integer"},
                   "required": {"type": "boolean"},
                   "description": {"type": "string"}},
    "additionalProperties": false,
    "description": "path=text+运行期 realpath 限定;enum 须 enum_values;integer 可带界;text 上限 262144 且仅允许用于写文件类参数;uuid/git_object_sha/content_digest 按对应格式校验;禁止其他类型"},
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

**args 绑定与校验规则**:ExecSpec.args 的每个键必须存在于该工具
param_schema(未知字段 → EXEC_ARGS_INVALID);每个 required ParamField
必须出现;字段值按 ParamField.type 校验(path=字符串+运行期 realpath
限定;enum ∈ enum_values;integer 含界;boolean;uuid/git_object_sha/
content_digest 按格式;text ≤ max_length 默认 262144,仅允许出现在写
文件类参数,**永不进入命令执行**);校验失败一律在**任何进程派生之前**
拒绝(先拒后执行)。

**四个 dry-run 工具的具体 args Schema**(注册表快照
`registry_version = "fleet.tools.dryrun.v1"`,exec_mode 均 = argv):

| 工具 | args Schema(required 加粗) |
|------|------------------------------|
| git_read | **op** ∈ {log,show,diff,status};ref?: git_object_sha;path?: path;max_count?: integer[1,100] |
| test_run | **suite** ∈ {baseline,catalog,retriever,api_query,all};verbose?: boolean |
| lint | **target**: path |
| file_edit_local | **file**: path;**mode** ∈ {create,append,replace_block};**expected_prev_digest**: content_digest(CAS 写守卫:现内容摘要不符 → EXEC_ARGS_INVALID,防覆盖);**content**: text |

**前置校验序(任一失败整体拒绝,零副作用)**:tool ∈ 注册表
(EXEC_TOOL_UNKNOWN)→ args 逐字段按 param_schema(EXEC_ARGS_INVALID)
→ 会话绑定(session 持 active Lease 且 generation==fence_generation,
EXEC_FENCE_STALE)→ 路径 realpath 限定(EXEC_PATH_ESCAPE)→ env 键
白名单(PERM_ENV)→ 限额(EXEC_LIMIT_EXCEEDED)。运行期超时 →
namespace 终止 + EXEC_TIMEOUT。net 经代理实际执行白名单。

---

## C-05(S1-005)CredentialBroker(自包含)

注册表条目 `{op_id, param_schema, output_schema, scope, ttl_s,
audit:"required", sanitizers[]}`。API:`request_op(op_id, task_id,
params, request_digest) → {result, digest_confirmation}`。校验序:op
存在 → 任务授权 → params 合 Schema → 宿主执行 → 输出脱敏 → 返回;
永不返回原始凭证;每次 op 审计。错误码见 C-14。BLOCKED:外部凭证类 op
因 DEC-002 结构性不存在。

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
确认 → recovery_required 冻结升人,不签新租约)④ 未提交变更隔离为
只读证据束 {git diff 快照, untracked 清单, 环境指纹} ⑤ 签发新租约 +
新 worktree(同 base_commit;前任分支与证据束只读附带)。冻结后拒一切
写;未知归属数据不删除;证据束试点期永久保留。

---

## C-09(S1-009)VCS 契约(v5)

| 操作 | 授权方 | 语义 |
|------|--------|------|
| create_branch | CP | 仅 task/<task_id>,基于冻结 base |
| register_push | VCSAdapter | 生成 CommitRecord;trailer 仅交叉核对 |
| build_candidate | 合并队列服务 | rebase onto 最新基线 + 队列前序 |
| queue_enqueue/position | 合并队列服务 | 串行,不语义重排 |
| merge(candidate) | 仅合并队列服务 | 先求值谓词(下) |
| revert(merge_id) | **合并队列服务(同一唯一出口)** | 授权(策略/风险审批)与通道(唯一出口)正交;Effect 状态机承载;**revert 未决 ⇒ 全局冻结(C-02)** |
| report_status_check | 可信 CI/App | 其余身份不采信 |

**合并谓词(内联)**:① G0–G4 pass 绑定五元组未失效 ② approve 绑定
四元组+权限+时效 ③ 试点期 human ④ candidate==队列实际候选 ⑤ 提交
登记完备且代次当前 ⑥ server_protection enabled_and_trusted(现
unknown→拒)⑦ 依赖可用(fail-closed)⑧ 无未解除全局冻结(含 revert
未决与巡检异常)。
**拒绝码**:COMMIT_NO_RECORD / COMMIT_STALE_GENERATION / CANDIDATE_STALE
/ REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN / MERGE_FROZEN /
**POST_VERIFY_INCONCLUSIVE**(PV 矛盾态/unknown 的恢复登记,C-14)。
合并后处置按 C-02 PV 矩阵;BreakGlass 语义见 C-02 §BG(S1 关闭)。

---

## C-10(S1-010)EventStore DDL / API / 重放(v5,P0-1/P0-2)

DDL(SQLite,WAL;v5:objects 补 created_at;全部主键列显式 NOT NULL
—— **SQLite 允许 TEXT PRIMARY KEY 列为 NULL,本 DDL 不依赖该兼容
行为**;idempotency_key/outbox.effect_id 已加 NOT NULL):

```sql
CREATE TABLE objects(
  object_type TEXT NOT NULL, object_id TEXT NOT NULL,
  version INTEGER NOT NULL CHECK(version >= 1),
  state_json TEXT NOT NULL,
  created_at TEXT NOT NULL,            -- ▲ v5(P0-1.3)
  updated_at TEXT NOT NULL,
  PRIMARY KEY(object_type, object_id));
CREATE TABLE events(
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE,
  trace_id TEXT NULL, type TEXT NOT NULL,
  payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
  hash TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE idempotency(
  idempotency_key TEXT NOT NULL PRIMARY KEY,   -- ▲ v5(P0-1.4)
  request_digest TEXT NOT NULL,
  first_result_json TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE outbox(
  effect_id TEXT NOT NULL PRIMARY KEY,         -- ▲ v5(P0-1.4)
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
  created_at TEXT NOT NULL, PRIMARY KEY(trace_id, span_id));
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

**操作↔表矩阵(P0-1.5)**:

| 操作 | 读 | 写 |
|------|----|----|
| commit_transition | objects(该聚合), idempotency, events 链尾 | idempotency, events, objects(聚合 UPDATE), objects(新建 Effect INSERT), outbox(投影 INSERT) |
| dispatch tick | outbox, objects(Effect) | objects(Effect), events, outbox(dispatch_started_at) |
| reconcile | objects(Effect), 目标系统 | objects(Effect), events, outbox |
| 巡检/post_verify | git, objects(Merge/MergeCandidate) | objects, events |
| replay(恢复模式) | events(唯一输入) | objects, idempotency, outbox, trace_spans, checkpoints(全重建) |
| 投影一致性比对 | objects(Effect), outbox | outbox(重建) |
| 审计/锚点 | — | audit_log, checkpoints |

事务边界:commit_transition、dispatch 标记、reconcile 各为单事务;
replay 在 recovery_mode 下独占运行(全库重建)。

**单聚合原则(沿用 v4,P0-2.1/2.2)**:一次 commit_transition 至多
**修改**一个既有聚合;**允许同事务创建下游 Effect(version=1)及其
outbox 投影**——因此任务状态与效果意图原子共存;违反(修改两个既有
聚合)→ AGGREGATE_MISMATCH。

**Effect 创建的事件证据(P0-2.3)**:每个新建 Effect 除写 objects 行与
outbox 投影外,**必须同事务追加一条事件**:
`{type:"effect_created", object_type:"Effect", object_id=effect_id,
from_state:null, to_state:"intent", payload=<完整初始 Effect,
含 idempotency_key/request_digest>}`,纳入全局事件链——重放因此可
重建 Effect。

**commit_transition 规范伪码(v5;字段与 DDL 逐一对应)**:

```
commit_transition(expected_version, events[], idempotency_key,
                  request_digest, outbox_effects[]):
  BEGIN IMMEDIATE
  -- ① 幂等查找先于版本检查(规范顺序):
  row := SELECT request_digest, first_result_json FROM idempotency
         WHERE idempotency_key = ?                      -- ▲ 列名修正
  IF row:
     IF row.request_digest == request_digest:
        ROLLBACK; return {result: row.first_result_json, deduplicated: true}
     ELSE: ROLLBACK; return IDEMPOTENCY_CONFLICT
  -- ② 版本检查(单聚合):
  v := SELECT version FROM objects
       WHERE object_type = ? AND object_id = ?
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  -- ③ 事件写入(全局 seq 链;payload 含幂等字段供重放重建):
  new_version := v + 1
  FOR e IN events:
      e.payload += {object_type, object_id, from_state, to_state,
                    actor, idempotency_key, request_digest}
      e.event_id := uuid4()
      e.prev_hash := 事件链尾 hash(空则 SHA256("fleet.events.genesis"))
      e.hash := SHA256(UTF8(JCS(e.payload)) ‖ ASCII(e.prev_hash))
      INSERT INTO events(...)
  -- ④ 聚合状态与幂等登记:
  INSERT INTO idempotency(idempotency_key, request_digest,
                          first_result_json={new_version, event_ids})
  UPDATE objects SET version=new_version, state_json=?, updated_at=?
  -- ⑤ Effect 创建(P0-2:对象 + 投影 + 事件,三者同事务):
  FOR fx IN outbox_effects:
      INSERT INTO objects(object_type="Effect", object_id=fx.effect_id,
                          version=1, state_json=<intent 初始态>,
                          created_at=now, updated_at=now)
      INSERT INTO outbox(effect_id=fx.effect_id,
                         idempotency_key=fx.key, request_digest=fx.digest,
                         state="intent", attempts=0,
                         dispatch_started_at=NULL, ...)
      INSERT INTO events(effect_created 事件,入全局链)
  COMMIT; return {new_version, event_ids}
```

**重放算法(P0-2.4–2.6)**:

```
replay():
  进入 recovery_mode:暂停派发/合并/巡检动作(N12)
  目标 = 全新临时库;prev := SHA256("fleet.events.genesis")
  FOR e IN events(按 seq 升序):
      断言 e.prev_hash == prev 且 e.hash 正确,否则终止 → 人工处置
      upsert objects(object_type,object_id;version=该对象事件序数,
                     state=to_state 或 effect_created 初始态)
      IF e.payload.idempotency_key 且该键在重建库首见:
         INSERT idempotency(key, digest, first_result)
      IF object_type = "Effect":
         INSERT/UPDATE outbox 投影(state=to_state,
                                   dispatch_started_at 按 payload)
      IF 事件携带 span/checkpoint:重建对应表
      prev := e.hash
  全链 + 全对象校验通过 → 原子替换主库,保持 recovery_mode 待人批准恢复
  校验失败 → 终止并保留证据;禁止静默重建(N12)
```

重复重放幂等:重建目标为全新库,同一事件流两次重放产出确定性一致;
重放与派发互斥(recovery_mode),Effect 不因重放产生外部副作用。
重复事件防御:event_id UNIQUE + seq 唯一 + 幂等键唯一。
**投影不一致检测与重建(P0-2.6)**:比对作业校验 objects(Effect).state
与 outbox.state 一致;不一致 → S1 告警 + `outbox_rebuild_from_objects()`
(以权威 objects 重写投影,单事务 + 审计记录)。
恢复:busy 重试带上限 → STORE_UNAVAILABLE(fail-closed);备份演练列
S3(N12)。

---

## C-11(S1-011)Effect 状态机(v5,自包含)

```
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed |(确定失败)→ retry |(不确定)→ manual_disposition
```

派发标记:外呼前必须写 dispatch_started_at(状态仍 intent)。崩溃窗口
五覆盖:W1 提交前(无记录)→ 无处置;W2 intent 无标记 → 安全重派;
W3 标记后外呼未知 → 对账优先;W4 成功未标 → 对账优先;W5 executed 未
确认 → 对账优先。对账:idempotent 键查;否则摘要/目标检索;成功 →
confirmed;确定失败 → retry;查不到/不确定 → manual_disposition + S1
告警。unknown capability 按 non_idempotent。confirmed 免疫重放。
派发器/对账器 = 控制面单例线程;退避 min(30s×2^attempts, 1h)。
**与重放的关系**:Effect 状态迁移全部经事件(§C-10),重放可确定性
重建;revert 未决的全局冻结语义见 C-02。本地事务与外部操作不共同
原子——本状态机为该边界唯一处置协议。

---

## C-12(S1-012)Trace / 规范化 / 哈希链与固定向量(v5,P1-3)

规范化 = RFC 8785(JCS);拼接规则:input_bytes = UTF8(canonical) ‖
ASCII(prev 链接值);输出小写 hex。**统一哈希规则**:hash =
SHA256(UTF8(JCS(X − {自身哈希字段})) ‖ ASCII(X.prev 链接字段));
适用于 span(span_hash)/checkpoint(checkpoint_hash)/event(hash,
自身无哈希字段故仅 payload)。

**固定测试向量(三类;编写期以独立参考实现计算;N24 执行仍属 S3)**:

```
── 向量 1:Span(首 span,prev = SHA256(trace_id))──
trace_id  = 3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01
prev_hash = c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588
canonical(span − {span_hash}) =
{"ended_at":"2026-10-24T00:00:01Z","evidence_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","parent_span_id":null,"prev_hash":"c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588","refs":{"lease_generation":1,"task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"},"schema_version":"fleet.trace.v1","seq":1,"span_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03","started_at":"2026-10-24T00:00:00Z","status":"ok","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"gate_run"}
span_hash = 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91

── 向量 2:Event(prev = events genesis;payload 含幂等字段)──
prev_hash = d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3
            ( = SHA256("fleet.events.genesis") )
canonical(payload) =
{"actor":"control_plane","from_state":"validating","idempotency_key":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01:awaiting_approval:v1","object_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c10","object_type":"Task","request_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","to_state":"awaiting_approval"}
hash = 04107727d49c48dec58279689a8bf09be78561da2fdece8ee7e4073fb08f96ca

── 向量 3:Checkpoint(prev = checkpoints genesis)──
prev_checkpoint_hash = c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95
                       ( = SHA256("fleet.checkpoints.genesis") )
canonical(checkpoint − {checkpoint_hash}) =
{"chain_head":"7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91","created_at":"2026-10-24T00:00:02Z","last_seq":1,"prev_checkpoint_hash":"c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95","store":"anchor","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"}
checkpoint_hash = b1ec024c879243cf003c9daffa9efa6804368c129c061fa4f11d28aa609c2c86
```

验证作业:span 链 + checkpoint 链 + 事件链三重重放;**命名规则**:
主码 `TRACE_CHAIN_INVALID`,`detail.subcode` ∈ {BROKEN, REORDERED,
DUP_SEQ, TRUNCATED}(子情形不是独立码,C-14)。校验失败的 trace,其
GateRecord/Approval 引用自动失效。锚点三层(checkpoints 表 / 所有权
分离只读导出 / 带外链头登记)与诚实边界声明沿用;禁记录原始凭证与
不必要 D3;追加仅控制面;保留默认 180d。

---

## C-13(S1-013)数据分类契约(v5,P1-1 全量内联)

规则正文同架构 §2.4;Schema 权威如下(**全部 $defs 内联,零旧版
依赖**):

```json
{"$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": "fleet.data.v1",
 "$defs": {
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
    "properties": {"downgrade_id": {"$ref": "fleet.objects.v1#/$defs/uuid"},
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

## C-14(S1-014)错误与超时契约(v5,P1-2 全量目录)

错误对象 `{code, retryable, escalate, freeze?, detail?, policy_version,
trace_id}`。命名规则:主码唯一登记于此;子情形进 `detail.subcode`
(如 TRACE_CHAIN_INVALID.detail.subcode = BROKEN)。**全量目录**:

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
| POST_VERIFY_INCONCLUSIVE ▲ | 否 | 是 | 是 | 登记 recovery_required,人处置 |
| DATA_EGRESS_DENIED(+reason_code 五枚举) | 否 | 否 | 否 | 修正分类/供应商批准 |
| LEASE_REVOKED / LEASE_UNCONFIRMED | 否 | 否 | 否 | 接管流程(C-08) |
| TRACE_CHAIN_INVALID(subcode: BROKEN/REORDERED/DUP_SEQ/TRUNCATED) | 否 | 是 | 否(但依赖证据失效) | 证据排查;依赖审批自动失效 |

超时铁律:一切操作有超时;超时必拒/升,无默认通过。调用方责任:透传
稳定码 + trace_id,禁吞错降级。新增码 = minor;禁改既有码语义。

---

## C-15(S1-015)负向测试规格(v5 全表内联;**仅规格,未执行**)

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
| FLEET-S3-N15 | N10 | 篡改/删除/重排/截断/重复序号 span | 验证作业 | TRACE_CHAIN_INVALID(+subcode);依赖证据失效 | UT |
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

覆盖核对:N1→N01/N26;N2→N02/03/04;N3→N05/N20;N4→N06/07/08/N22;
N5→N09;N6→N10/N21;N7→N12/N19/N25;N8→N13/14/N23;N9→N11;
N10→N15/N24;N11→N16;N12→N18/MERGE_FROZEN。合计 **26 条;全部为
规格,未实现未执行。**

---

## S1 退出条件核对(v5)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.exec.v1
  / fleet.data.v1 / trace.v1;本文件 v1.0.0-rc5);
- [x] N1–N12 每条有契约级负向测试定义(26 条);
- [ ] 独立评审确认契约内部一致(架构负责人四轮自审不能替代外部交叉
  评审;建议切面:C-10 重放算法对 Effect/outbox/idempotency 的重建
  完备性、C-02 PV 矩阵与 C-09 谓词闭环、C-04 四工具 Schema 可实现性、
  C-12 三向量复算);
- [ ] 用户批准契约冻结(批准时 rc5 → v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(外发关/真实合并拒/dry-run/
  BreakGlass 关闭)。
