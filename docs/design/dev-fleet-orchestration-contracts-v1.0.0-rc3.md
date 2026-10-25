# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc3

- 状态:**S1 契约冻结候选稿第 3 版**(FLEET-S1-REVIEW-002 产物;待独立
  交叉评审 + 用户批准;批准后升 v1.0.0,N1–N12 达 C 态)
- 日期:2026-10-24
- 取代:v1.0.0-rc2(**RC1/RC2 均保留,不覆盖**);基准:架构稿 v0.3.3 +
  roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权 S1 契约审查与修订;不实现、
  不执行测试、不提交不推送、不改远端配置)
- 变更规则:semver;破坏性变更 = major;新增可选字段 = minor;文字修订
  = patch;变更带版本号与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12,**format 字段按断言解释**(实现必须
  启用 format-assertion,或以并列 pattern 为准);时间 RFC3339 UTC;
  SHA 为 64 位小写 hex;UUID 为 **UUIDv4**(正则断言版本位);错误码见
  C-14;**规范化 = RFC 8785(JCS)**,见 C-12

## 现有限制(按批准边界维持,不变)

供应商批准矩阵为**空**(DEC-002)→ 模型外发结构性关闭;
`server_protection_status = unknown` → **真实合并一律拒绝**;WSL 能力
探测未执行 → 执行层仅 dry-run 工具集。本修订不改变上述任何限制。

---

## 0. 自 RC2 的修订记录(FLEET-S1-REVIEW-002)

只读复核结论:**7 项 P0 + 8 项 P1**,逐项登记如下("位置"为 RC2 行号;
"修改后"指本 RC3 条款)。全部为设计修订(D 态活动),未执行任何测试。

### P0

| ID | RC2 位置 | 修改前问题 | 修改后规则(RC3) | 交叉引用 |
|----|----------|-----------|-----------------|---------|
| P0-01 | L75 vs L84–235 | 正文声明公共字段(schema_version/object_id/created_at/updated_at),但全部 $defs 均未包含 —— 声明与 Schema 不符 | 改述为**存储信封**:object_id/version/created_at/updated_at 由 EventStore `objects` 表列承载,不入各状态 Schema;TraceSpan/Checkpoint 自带 schema_version | C-01↔C-10 |
| P0-02 | 全文(0 命中) | 无任何 `additionalProperties:false`,未知字段可自由进入,"无附加字段"(L469)不可机器验证,哈希输入不稳定 | **全部 $defs 增补 `additionalProperties:false`**;与 JCS 规范化配套保证哈希输入封闭 | C-01↔C-12 |
| P0-03 | L84/L124 | uuid 仅 `format`(draft 2020-12 默认注解不作断言);约定 UUIDv4 却无版本位校验;branch_name `[0-9a-f-]{36}` 过松(可全连字符) | uuid 改为 **UUIDv4 正则断言**(版本位 4、变体位 89ab);branch_name 内联完整 UUID 正则;头部声明 format 按断言解释 | C-01 |
| P0-04 | L411–427 | commit_transition 单 expected_version 对 events[](复数)的**聚合边界未定义**:一次事务可否触及多对象未说明 | **单聚合原则**:一次 transition 恰作用于一个 (object_type, object_id);events[] 全属该对象;跨对象工作流 = 多次顺序事务 + 补偿,不提供跨对象事务;负向测试 N25 | C-10↔C-15 |
| P0-05 | C-01 Effect vs L389 | Effect 既是 objects 对象又在 outbox 表存 state —— **双写权威源未定义** | 规范:Effect 状态以 `objects(type="Effect")` 为**权威**;outbox 表为同事务维护的**派生投影**(供派发器扫描);两写同事务,读以 objects 为准 | C-10↔C-11 |
| P0-06 | L188–192 vs L471–472 | **哈希循环定义**:TraceSpan required 含 span_hash,而 span_hash=SHA256(canonical(span)+prev_hash);且"键序=schema 序"+浮点(cost.amount)无序列化规则 → 独立实现不可复现 | 规范化改用 **RFC 8785(JCS)**(键 lexicographic、ES6 数字序列化、无空白);**哈希输入排除表**:span_hash 计算输入 = canonical(span − {span_hash});Checkpoint 同规则;补"独立可复现"声明与测试 N24 | C-12↔C-01↔C-15 |
| P0-07 | L294 | 执行边界以"不含 Shell 元字符"黑名单为主防线 —— 非真正结构化边界 | 重写为**结构化执行边界**:① 工具执行方式固定为 **argv 直派(不经 shell 解释器)**;② param_schema 类型化(路径/枚举/整数/布尔/UUID),**禁止自由命令字符串字段**;③ 元字符检查降为纵深防御第二层 | C-04↔C-14 |
| P0-08 | L494–499 | C-13 数据分类规则纯文字,无 Schema;标签/降级/矩阵/判定记录不可机器验证 | C-13 增补独立 Schema 块(`fleet.data.v1`):DataLabel(**if/then:D1 ⇒ 确认三字段**)、DowngradeRecord、ProviderMatrixEntry(D3 结构性禁入)、EgressDecision(拒绝时 reason_code 必填) | C-13↔架构 §2.4 |

### P1

| ID | RC2 位置 | 修改前问题 | 修改后规则 | 交叉引用 |
|----|----------|-----------|-----------|---------|
| P1-01 | L383–385 | events 表 prev_hash/hash 的输入与链范围未定义(C-12 只定义 span 链) | 定义**全局 seq 链**:第 n 条 prev_hash = 第 n−1 条 hash;hash = SHA256(JCS(payload)+prev_hash);首条 prev_hash = SHA256("fleet.events.genesis") | C-10↔C-12 |
| P1-02 | L423 | event_id 生成方未定义;first_result 引用 event_ids 需先生成 | event_id 由 store 在事务内生成(UUIDv4),先于 idempotency 插入;first_result = {new_version, event_ids[]} | C-10 |
| P1-03 | L385 | events.trace_id 对非任务事件(策略变更等)可否为空未说明 | 允许 NULL;任务相关事件必须携带 | C-10 |
| P1-04 | C-11 | 派发器/对账器并发所有权未定义(两派发器可同时读 intent 双发) | 派发器与对账器为控制面**单例线程**(试点单进程即满足);多实例需效果租约,列 S2+ 演进项,不阻塞本契约 | C-11 |
| P1-05 | C-11 | retry 退避参数未定义 | next_action_at = now + min(30s × 2^attempts, 1h);attempts 由 outbox.attempts 计;预算尽 → manual_disposition | C-11↔C-10 |
| P1-06 | L181/L244–246 | post_verify.trunk_health 枚举含 "unknown",但无任何转换路径(fail-closed 缺口) | 增行:merge_queued→recovery_required(unknown)—— S0 告警 + 全局冻结 + 人处置 | C-02↔C-01 Merge |
| P1-07 | L245 | 归因程序未定义(谁做/证据/歧义取向) | 归因 = MC 的窗口分析(本合并提交是否位于引入窗口),产归因记录;**歧义按本合并处理(保守 revert)** | C-02↔C-09 |
| P1-08 | L310/L330/L339/L497 | 四处"与 RC1 一致"残留旧文件依赖;C-08 的接管五步明细与证据束内容仅存于 RC1 | 全部内联: C-08 补五步全文与证据束构成(diff 快照/untracked 清单/环境指纹);C-05/C-07/C-13 标题与正文去除旧文件引用;**RC3 自包含,实现不依赖 RC1/RC2** | 全文 |

**复核后维持不变**:幂等查找先于版本检查(C-10);dispatch marker 三分
恢复(C-11);gate_id=G0–G4;单持租者不变式;judge 审批仅建议;
fail-closed 三限制(外发关/真实合并拒/执行层 dry-run)。

---

## BLOCKED 登记册(不变)

供应商矩阵空(DEC-002)→ 外发关;server_protection unknown → 真实合并
拒;WSL 探测未执行 → dry-run 工具集;默认参数(审批 72h/心跳 30s/TTL
120s/退避 30s×2^n 上限 1h/Trace 保留 180d)冻结于批准时。

---

## C-01(S1-001)核心对象 Schema(v3)

**存储信封(P0-01)**:object_id、version、created_at、updated_at 由
EventStore `objects` 表列承载(§C-10),不入各状态 Schema;TraceSpan/
Checkpoint 自带 schema_version。全部 $defs 关闭未知字段
(additionalProperties:false,P0-02)。format 按断言解释;uuid 同时以
正则断言(P0-03)。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "fleet.objects.v1",
  "$defs": {
    "sha": {"type": "string", "pattern": "^[0-9a-f]{64}$", "additionalProperties": false},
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
        "base_commit": {"$ref": "#/$defs/sha"}},
      "additionalProperties": false},
    "Session": {"type": "object", "required": ["session_id","agent_id","role_card_version","model","started_at","status"],
      "properties": {"session_id": {"$ref": "#/$defs/uuid"}, "agent_id": {"type": "string"},
        "role_card_version": {"type": "string"}, "model": {"type": "string"}, "runtime_version": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": ["string","null"], "format": "date-time"},
        "status": {"enum": ["active","closed","killed","failed"]},
        "context_pack_digest": {"type": "string"}, "tokens_in": {"type": "integer"},
        "tokens_out": {"type": "integer"}, "cost": {"$ref": "#/$defs/money"}},
      "additionalProperties": false},
    "Agent": {"type": "object", "required": ["agent_id","role","role_card_version","policy_version","health"],
      "properties": {"agent_id": {"type": "string"},
        "role": {"enum": ["worker","lead","judge"]},
        "role_card_version": {"type": "string"}, "policy_version": {"type": "string"},
        "health": {"enum": ["ok","degraded","suspended"]}},
      "additionalProperties": false,
      "description": "确定性平台服务不是 Agent;其策略主体为 platform_service(C-03)"},
    "Workspace": {"type": "object", "required": ["workspace_id","task_id","base_commit","branch","worktree_path","owner_uid","freeze_status"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_commit": {"$ref": "#/$defs/sha"}, "branch": {"$ref": "#/$defs/branch_name"},
        "worktree_path": {"type": "string"}, "owner_uid": {"type": "string"},
        "freeze_status": {"enum": ["none","quarantined","archived"]}},
      "additionalProperties": false},
    "Branch": {"type": "object", "required": ["name","base_commit"],
      "properties": {"name": {"$ref": "#/$defs/branch_name"},
                     "base_commit": {"$ref": "#/$defs/sha"}, "head_sha": {"$ref": "#/$defs/sha"}},
      "additionalProperties": false},
    "Lease": {"type": "object", "required": ["workspace_id","generation","holder_session_id","issued_at","expires_at","heartbeat_interval_s","state"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "generation": {"type": "integer", "minimum": 1},
        "holder_session_id": {"$ref": "#/$defs/uuid"}, "issued_at": {"type": "string", "format": "date-time"},
        "expires_at": {"type": "string", "format": "date-time"}, "heartbeat_interval_s": {"type": "integer"},
        "state": {"enum": ["issued","active","renewal_pending","revoked","termination_pending","terminated","evidence_quarantined","successor_issued"]},
        "revoked_reason": {"type": "string"}},
      "additionalProperties": false},
    "CommitRecord": {"type": "object", "required": ["record_id","commit_sha","parent_shas","task_id","workspace_id","lease_generation","registered_at","source"],
      "properties": {"record_id": {"$ref": "#/$defs/uuid"}, "commit_sha": {"$ref": "#/$defs/sha"},
        "parent_shas": {"type": "array", "items": {"$ref": "#/$defs/sha"}}, "task_id": {"$ref": "#/$defs/uuid"},
        "workspace_id": {"$ref": "#/$defs/uuid"}, "lease_generation": {"type": "integer", "minimum": 1},
        "registered_at": {"type": "string", "format": "date-time"},
        "source": {"const": "control_plane"}, "trailer_match": {"type": "boolean"}},
      "additionalProperties": false},
    "GateRecord": {"type": "object", "required": ["gate_record_id","gate_id","task_id","candidate_sha","base_sha","pr_head_sha","policy_version","executor_version","result","evidence_digest","started_at","finished_at"],
      "properties": {"gate_record_id": {"$ref": "#/$defs/uuid"},
        "gate_id": {"enum": ["G0","G1","G2","G3","G4"]},
        "task_id": {"$ref": "#/$defs/uuid"},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "policy_version": {"type": "string"}, "executor_version": {"type": "string"},
        "result": {"enum": ["pass","reject","escalate","error"]}, "evidence_digest": {"type": "string"},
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
          "properties": {"candidate_sha": {"$ref": "#/$defs/sha"}, "base_sha": {"$ref": "#/$defs/sha"},
                         "pr_head_sha": {"$ref": "#/$defs/sha"}, "policy_version": {"type": "string"}},
          "additionalProperties": false},
        "issued_at": {"type": "string", "format": "date-time"}, "valid_until": {"type": "string", "format": "date-time"},
        "revoked_at": {"type": ["string","null"], "format": "date-time"}, "revoke_reason": {"type": "string"},
        "evidence_digest": {"type": "string"}},
      "additionalProperties": false},
    "MergeCandidate": {"type": "object", "required": ["candidate_id","task_id","base_sha","pr_head_sha","queue_predecessor_shas","candidate_sha","created_at","status"],
      "properties": {"candidate_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "queue_predecessor_shas": {"type": "array", "items": {"$ref": "#/$defs/sha"}},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "created_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","stale","merged","reverted","rejected"]}},
      "additionalProperties": false},
    "Effect": {"type": "object", "required": ["effect_id","idempotency_key","request_digest","target","idempotency_capability","state","created_at"],
      "properties": {"effect_id": {"$ref": "#/$defs/uuid"}, "idempotency_key": {"type": "string"},
        "request_digest": {"type": "string"},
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
        "merged_at": {"type": "string", "format": "date-time"}, "merge_commit_sha": {"$ref": "#/$defs/sha"},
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
        "findings": {"type": "array"}, "candidate_sha": {"$ref": "#/$defs/sha"}, "evidence_digest": {"type": "string"}},
      "additionalProperties": false},
    "TraceSpan": {"type": "object", "required": ["schema_version","trace_id","span_id","parent_span_id","seq","prev_hash","span_hash","type","refs","started_at","ended_at","status","evidence_digest"],
      "properties": {"schema_version": {"const": "fleet.trace.v1"},
        "trace_id": {"$ref": "#/$defs/uuid"}, "span_id": {"$ref": "#/$defs/uuid"},
        "parent_span_id": {"type": ["string","null"]}, "seq": {"type": "integer", "minimum": 1},
        "prev_hash": {"type": "string"}, "span_hash": {"type": "string"},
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
          "properties": {"base": {"$ref": "#/$defs/sha"}, "pr_head": {"$ref": "#/$defs/sha"},
            "candidate": {"$ref": "#/$defs/sha"}, "merge_id": {"$ref": "#/$defs/uuid"}},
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
        "evidence_digest": {"type": "string"}, "artifact_refs": {"type": "array"},
        "outbox_effect_id": {"$ref": "#/$defs/uuid"}},
      "additionalProperties": false,
      "description": "span_hash 不进入自身哈希输入(C-12 排除表)"},
    "Checkpoint": {"type": "object", "required": ["checkpoint_id","trace_id","last_seq","chain_head","prev_checkpoint_hash","checkpoint_hash","created_at","store"],
      "properties": {"checkpoint_id": {"$ref": "#/$defs/uuid"}, "trace_id": {"$ref": "#/$defs/uuid"},
        "last_seq": {"type": "integer", "minimum": 1}, "chain_head": {"type": "string"},
        "prev_checkpoint_hash": {"type": "string"}, "checkpoint_hash": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"}, "store": {"const": "anchor"}},
      "additionalProperties": false,
      "description": "checkpoint_hash 不进入自身哈希输入(C-12)"}
  }
}
```

**样例**:有效 Task(`risk_level:"low"`)通过;无效:`risk_level:"P0"`
拒;未知顶层字段拒(additionalProperties);非 v4 UUID(版本位非 4)拒;
`gate_id:"G5"` 拒;Task 直写 completed 未走 FSM → 事件层拒(C-02)。

---

## C-02(S1-002)Task 状态机(v3)

枚举见 C-01(含 escalated)。唯一写入路径 commit_transition。发起者:
CP/L/W/H/MC。

| from → to | 发起 | 前置条件 | 证据 | 超时 | 重试 | 需人 |
|-----------|------|---------|------|------|------|------|
| draft→ready | L | 规格/验收/预算/allowed_paths 齐;base 冻结 | 任务卡 | — | — | 否 |
| ready→assigned | CP | WIP 未满;所有权无冲突;可签租 | 派工记录 | — | 是 | 否 |
| assigned→running | CP | Lease active 且代次当前 | 租约记录 | — | — | 否 |
| running→submitted | W | 有 CommitRecord;证据束齐 | 证据束 | ≤ max_wall_ms(自 running) | — | 否 |
| submitted→validating | CP | 候选已构建 | — | 闸门超时 | — | 否 |
| validating→awaiting_approval | CP | G0–G4 全 pass 绑定候选 | GateRecords | — | — | 否 |
| validating→running | CP | reject 或 error(retryable) | GateRecord | — | ≤ max_attempts;尽→failed | 否 |
| validating→escalated | CP | escalate / 判官超时分歧 | GateRecord | — | — | **是** |
| escalated→running/failed/quarantined | H | 处置结论 | 处置记录 | — | — | **是** |
| awaiting_approval→merge_queued | CP | 有效 approve(C-07) | ApprovalRecord | 过期→回 validating | — | **是** |
| merge_queued→completed | MC | 谓词全过 ∧ post_verify green ∧ commit_present | Merge + post_verify | — | — | 否 |
| merge_queued→failed | MC | post_verify 红 ∧ 归因=本合并;revert 已 reconciled | revert Effect 证据 | — | — | 低风险自动;余是 |
| merge_queued→completed(带全局事件) | MC | 红 ∧ 归因≠本合并 | 归因记录 + S0 冻结事件 | — | — | 解冻需人 |
| merge_queued→recovery_required | MC | **post_verify unknown(P1-06)** | 核验记录 + S0 告警 | — | — | **是**(全局冻结同 N12) |
| running→recovery_required | CP/看门狗 | 租约未确认/崩溃 | 事件记录 | — | — | 接管按 C-08 |
| 任意活跃→quarantined | CP | 完整性违规/旧代次/安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested | H/L | 无未对账副作用 | 取消审计 | — | — | running 需 H |
| cancel_requested→cancelled | CP | 副作用已对账/未发生 | 对账记录 | — | — | 否 |
| 任意↔blocked | H | 理由必填 | 挂起/恢复记录 | — | — | **是** |
| 任意→failed | CP | 预算尽/不可恢复 | 失败记录 | — | 终态 | 否 |

**归因程序(P1-07)**:MC 对 post_verify 红执行窗口分析(本合并提交是
否位于缺陷引入窗口),产归因记录(证据);**歧义按本合并处理(保守
revert)**。**全局规则(N12)**:trunk 红/unknown → 全局合并 fail-closed
冻结,至 green 且人确认解除。竞态:expected_version 唯一胜者。

---

## C-03(S1-003)权限策略

同 RC2:subject ∈ `worker|lead|judge|platform_service|human|breakglass`;
资源枚举、默认拒绝求值序、拒绝码、全判定审计、data_downgrade 限人类
数据责任角色;规范矩阵 = 架构 §2.2(冲突从严并登记)。

---

## C-04(S1-004)ExecSpec Schema(v3,P0-07 结构化边界)

```json
{"spec_version": "fleet.exec.v1",
 "session_id": "<uuid,必填>",
 "tool": "<白名单枚举>",
 "args": "<结构化对象,匹配该 tool 的 param_schema>",
 "cwd": "<workspace 内路径>",
 "env": {"<KEY名>": "provided"},
 "net": "none | proxy_allowlist",
 "timeout_ms": "<≤600000,默认 120000>",
 "limits": {"max_pids": 64, "max_memory_mb": 2048, "max_output_bytes": 1048576},
 "fence_generation": 1}
```

**结构化执行边界(P0-07,按效力排序)**:
1. **第一层(结构)**:工具执行方式固定为 **argv 直派** —— 执行器以
   进程派生原语(execve 语义)直接启动工具,**全程不经 shell 解释器**;
   `args` 必须匹配该工具注册的类型化 param_schema,**字段类型限于
   路径/枚举/整数/布尔/UUID,禁止自由命令字符串字段** —— 因此不存在
   可被注入解释的命令文本;
2. **第二层(纵深防御)**:字符串参数仍做 Shell 元字符扫描(`&&`、
   管道、反引号、`$(`)—— 该检查不再是边界本体,而是结构校验失误时
   的兜底;
3. **第三层(环境)**:任务级 uid + pid/cgroup namespace + 输出/资源
   限额 + 代理出口白名单。

**前置校验序(任一失败整体拒绝)**:tool 存在(`EXEC_TOOL_UNKNOWN`)→
args 合 Schema(`EXEC_ARGS_INVALID`)→ **会话绑定**:`session_id` 持有
该 workspace active Lease 且 generation==fence_generation
(`EXEC_FENCE_STALE`)→ **路径规范化**:cwd 与全部路径参数 realpath 后
仍在 workspace 内(`EXEC_PATH_ESCAPE`)→ env 键白名单(`PERM_ENV`)→
资源限额(`EXEC_LIMIT_EXCEEDED`)。运行期超时 → namespace 终止 +
`EXEC_TIMEOUT`。工具注册表版本化;WSL 探测完成前仅 dry-run 四类
(git_read/test_run/lint/file_edit_local)。

---

## C-05(S1-005)CredentialBroker(v3,P1-08 内联,自包含)

注册表条目:`{op_id, param_schema, output_schema, scope, ttl_s,
audit:"required", sanitizers[]}`。API:`request_op(op_id, task_id,
params, request_digest) → {result, digest_confirmation}`。
规则:op 存在 → 任务授权 → params 合 Schema → 宿主侧执行 → 输出脱敏
(secret 模式 + 结构化移除)→ 返回;**永不返回原始凭证**;每次 op 追加
审计(op_id/task/digest/结果,无密钥内容)。错误码:BROKER_OP_UNKNOWN /
BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID / BROKER_RATE_LIMITED
(C-14)。**BLOCKED**:外部凭证类 op 因 DEC-002 结构性不存在(注册表空)。

---

## C-06(S1-006)GateRecord 生命周期(自包含)

仅 GateEngine 在真实执行器运行后创建;executor_version 与
evidence_digest 必填;绑定五元组(candidate_sha/base_sha/pr_head_sha/
policy_version/executor_version);失效按架构 §4.5 写 invalidated_*,
append-only 不删除;gate_id=G0–G4;G5 → ApprovalRecord(C-07)。

---

## C-07(S1-007)G5 审批契约(自包含)

result ∈ {approve, reject, escalate};issuer.type ∈ {human, judge,
policy_auto}。**judge 的 approve 仅建议** —— 合并谓词要求的 approve 必须
`issuer.type=="human"`(试点期;高风险域任何时候必须 human)。权限按
批准时 policy_version 核验,无权 → APPROVAL_AUTHORITY;审批人不得为
候选提交作者,BreakGlass 事后核验不得由执行人通过
(APPROVAL_SELF_FORBIDDEN);valid_until 默认 72h;撤销写 revoked_*
(APPROVAL_REVOKED);绑定四元组任一变化自动失效;试点期免审无效。

---

## C-08(S1-008)Lease / Workspace 契约(v3,P1-08 内联,自包含)

LeaseState:`issued → active → (renewal_pending → active)* → revoked →
termination_pending → terminated → evidence_quarantined →
successor_issued`;generation 单调禁复用;状态迁移全经
commit_transition。心跳默认 30s,TTL 120s;连续 2 次缺失 → revoked
(LEASE_REVOKED)。

**接管五步(规范顺序,不得跳步)**:
1. 吊销旧租约(generation++);
2. 终止 namespace(进程监督者对整树执行);
3. 确认终止(namespace 语义;**无法确认 → 任务 recovery_required 冻结
   升人,不得签发新租约**,LEASE_UNCONFIRMED);
4. 未提交变更隔离保存为只读证据束:**{git diff 快照, untracked 清单,
   环境指纹}**;
5. 签发新租约 + 新 worktree(同 base_commit;前任分支与证据束只读附带)。

工作区冻结(freeze_status=quarantined)后拒绝一切写;未知归属数据不
删除;证据束试点期永久保留(存储上限入 S2 预算)。

---

## C-09(S1-009)VCS 契约(v3)

操作与授权方同 RC2:create_branch(CP)/ register_push(VCSAdapter 生成
CommitRecord,trailer 仅交叉核对)/ build_candidate(队列)/
queue_enqueue(队列)/ merge(**仅合并队列服务**)/ revert(CP)/
report_status_check(可信 CI/App)。

**内联合并谓词**:merge_allowed(candidate)= 全部成立:① G0–G4 pass
记录绑定五元组且未失效;② ApprovalRecord approve 绑定四元组相等 +
批准时点有权限 + 未过期未撤销;③ 试点期 issuer.type=="human";
④ candidate_sha == 队列实际候选;⑤ 全部提交有有效 CommitRecord 且
代次当前;⑥ server_protection_status == enabled_and_trusted
(**当前 unknown → 拒绝**);⑦ 控制面/策略/存储/执行器可用;⑧ 无未
解除的全局合并冻结。

**revert 授权(澄清)**:revert 是补偿操作,**不经合并谓词**;授权路径
= 策略(风险审批,低风险档可自动)+ Effect 状态机(独立幂等键);
Merge.reverted_by 登记。合并后失败恢复:post_verify 红 → 归因(C-02
P1-07 程序)→ 本合并:revert + failed + 全局冻结;非本合并:completed +
S0 冻结事件;unknown → recovery_required。拒绝码:COMMIT_NO_RECORD /
COMMIT_STALE_GENERATION / CANDIDATE_STALE / REJECT_NOT_QUEUED /
SERVER_PROTECTION_UNKNOWN(C-14)。

---

## C-10(S1-010)EventStore DDL / API(v3,P0-04/P0-05/P1-01/02/03/08)

DDL(SQLite,WAL):

```sql
CREATE TABLE objects(object_type TEXT, object_id TEXT, version INTEGER,
  state_json TEXT, updated_at TEXT, PRIMARY KEY(object_type, object_id));
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE, trace_id TEXT NULL, type TEXT, payload_json TEXT,
  prev_hash TEXT, hash TEXT, created_at TEXT);
CREATE TABLE idempotency(idempotency_key TEXT PRIMARY KEY,
  request_digest TEXT, first_result_json TEXT, created_at TEXT);
CREATE TABLE outbox(effect_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE,
  request_digest TEXT, state TEXT, attempts INTEGER, next_action_at TEXT,
  payload_json TEXT, created_at TEXT, updated_at TEXT,
  target_system TEXT, target_op TEXT,
  idempotency_capability TEXT, dispatch_started_at TEXT, target_ref TEXT);
CREATE TABLE trace_spans(trace_id TEXT, span_id TEXT, parent_span_id TEXT,
  seq INTEGER, payload_json TEXT, prev_hash TEXT, span_hash TEXT,
  created_at TEXT, PRIMARY KEY(trace_id, span_id));
CREATE TABLE checkpoints(checkpoint_id TEXT PRIMARY KEY, trace_id TEXT,
  last_seq INTEGER, chain_head TEXT, prev_checkpoint_hash TEXT,
  checkpoint_hash TEXT, created_at TEXT);
CREATE TABLE audit_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT,
  actor TEXT, action TEXT, detail_json TEXT, policy_version TEXT);
```

**单聚合原则(P0-04)**:一次 commit_transition **恰好作用于一个聚合
对象**(objects.object_type, object_id);expected_version 即该对象版本;
events[] 全部属于该对象,且每条 payload 必含
`object_type/object_id/from_state/to_state/actor`;**跨对象工作流 =
多次顺序事务 + 补偿,不提供跨对象事务**。
**Effect 权威源(P0-05)**:Effect 状态以 objects(type="Effect") 为
权威;outbox 表为**同事务维护的派生投影**(派发器扫描用),两写同事务,
读以 objects 为准。
**事件链(P1-01)**:全局 seq 链 —— 第 n 条 prev_hash = 第 n−1 条 hash,
首条 prev_hash = SHA256("fleet.events.genesis");hash =
SHA256(JCS(payload)+prev_hash)(JCS 见 C-12)。trace_id 可空
(P1-03,非任务事件如策略变更);任务相关事件必填。

**commit_transition 规范伪码(v3)**:

```
commit_transition(expected_version, events[], idempotency_key,
                  request_digest, outbox_effects[]):
  BEGIN IMMEDIATE
  -- ① 幂等查找必须先于版本检查(规范性顺序):
  row := SELECT * FROM idempotency WHERE key = idempotency_key
  IF row:
     IF row.request_digest == request_digest:
        ROLLBACK; return {result: row.first_result_json, deduplicated: true}
     ELSE: ROLLBACK; return IDEMPOTENCY_CONFLICT
  -- ② 版本检查(单聚合):
  v := SELECT version FROM objects WHERE object_type=? AND object_id=?
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  -- ③ 变更(同一事务):
  new_version := v + 1
  为每条 event 生成 event_id(UUIDv4,store 生成,P1-02)
  按 C-12 规则计算 events 的 prev_hash/hash
  INSERT idempotency(key, request_digest,
                     first_result = {new_version, event_ids})
  INSERT events; UPDATE objects(version=new_version, state)
  INSERT outbox 投影(state="intent", dispatch_started_at=NULL)
  COMMIT; return {new_version, event_ids}
```

幂等键全域唯一,构造 `hash(task_id, 迁移目标, 动作类型)`;同键异摘要 =
IDEMPOTENCY_CONFLICT(设计如此)。恢复:events.seq 重放 + 链校验;
损坏/缺失 → 恢复模式,禁静默重建后合并;busy 重试带上限,超限
STORE_UNAVAILABLE(fail-closed);备份/恢复演练列 S3(N12)。

---

## C-11(S1-011)Effect 状态机(v3,P1-04/P1-05)

```
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed |(确定失败)→ retry |(不确定)→ manual_disposition
```

**派发标记**:派发器外呼前必须 commit_transition 写
dispatch_started_at(状态仍 intent)。

**崩溃窗口全覆盖表**:

| 窗口 | 恢复时状态 | 处置 |
|------|-----------|------|
| W1 intent 事务提交前 | 无记录 | 无副作用,无需处置 |
| W2 intent 已提交、标记未写 | intent ∧ dispatch_started_at NULL | 外呼确认未发 → 安全重派(同键) |
| W3 标记已写、外呼在途/结果未知 | intent ∧ 标记已写 | 对账优先 |
| W4 外呼已返回、executed 未标 | intent ∧ 标记已写 | 对账优先(同 W3) |
| W5 executed 已标、未确认 | executed | 对账优先 |

对账规则:capability=idempotent → 键查;否则请求摘要/目标侧检索;
查得成功 → confirmed;确定失败 → retry;**查不到/不确定 →
manual_disposition + S1 告警**。capability=unknown 按 non_idempotent
(先查后发,查不到不发)。confirmed 对普通重放免疫。
**运行所有权(P1-04)**:派发器与对账器为控制面**单例线程**(试点单
进程满足);多实例效果租约列 S2+ 演进,不阻塞本契约。
**重试退避(P1-05)**:next_action_at = now + min(30s × 2^attempts,
1h);attempts 由 outbox.attempts 计;预算尽 → manual_disposition。
本地事务与外部操作不共同原子 —— 本状态机是该边界的唯一处置协议;
对账与人工处置写追加式证据。

---

## C-12(S1-012)Trace / 规范化 / 哈希链(v3,P0-06/P1-01)

**规范化 = RFC 8785(JCS)**:UTF-8;对象键按 **lexicographic 排序**
(替代 RC2 的"schema 声明序"——排序规则因 JCS 而标准化);数字按 ES6
number 序列化(最短往返);无空白;字符串转义按 RFC 8785。任何语言遵循
JCS 的实现可逐字节复现(P0-06,独立可复现性)。

**哈希输入排除表(P0-06,打破循环)**:

| 哈希 | 输入 |
|------|------|
| span_hash | SHA256( JCS(span − {span_hash}) + prev_hash ) |
| checkpoint_hash | SHA256( JCS(checkpoint − {checkpoint_hash}) ) |
| 事件 hash(C-10) | SHA256( JCS(payload) + prev_hash ) |

首 span prev_hash = SHA256(trace_id);首 checkpoint 的
prev_checkpoint_hash = SHA256("fleet.checkpoints.genesis");seq 从 1
单调。**验证作业**:span 链 + checkpoint 链双重重放;失败分类
TRACE_CHAIN_BROKEN / REORDERED / DUP_SEQ / TRUNCATED;校验失败的 trace,
其 GateRecord/Approval 引用自动失效。锚点三层独立(Span 存储 /
checkpoint 表 + 所有权分离的只读导出 / 带外链头登记)与诚实边界声明
同 RC2。禁止记录原始凭证与不必要 D3;访问与保留(默认 180d)同 RC2。

---

## C-13(S1-013)数据分类契约(v3,P0-08 机器可验证 Schema)

规则正文同架构 §2.4(确认制 D1、混合最高密级、未知默认拒发、传播、
降级审批);以下 Schema 为机器验证权威:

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
                   "confirmed_by": {"type": "string"}, "basis": {"type": "string"},
                   "confirmed_at": {"type": "string", "format": "date-time"}},
    "additionalProperties": false},
  "DowngradeRecord": {"type": "object",
    "required": ["downgrade_id","object_ref","from","to","approver","basis","valid_until","approval_id"],
    "properties": {"downgrade_id": {"$ref": "fleet.objects.v1#/$defs/uuid"},
                   "object_ref": {"type": "string"}, "from": {"enum": ["D2","D3"]},
                   "to": {"enum": ["D1","D2"]}, "approver": {"type": "string"},
                   "basis": {"type": "string"},
                   "valid_until": {"type": "string", "format": "date-time"},
                   "approval_id": {"type": "string"}},
    "additionalProperties": false},
  "ProviderMatrixEntry": {"type": "object",
    "required": ["provider","allowed_classes","purpose","valid_until","approver","approval_id"],
    "properties": {"provider": {"type": "string"},
                   "allowed_classes": {"type": "array", "uniqueItems": true,
                     "items": {"enum": ["D1","D2"]}, "maxItems": 2},
                   "purpose": {"type": "string"}, "region_constraints": {"type": "string"},
                   "models": {"type": "array", "items": {"type": "string"}},
                   "valid_until": {"type": "string", "format": "date-time"},
                   "approver": {"type": "string"}, "approval_id": {"type": "string"}},
    "additionalProperties": false,
    "description": "D3 结构性禁入:allowed_classes 枚举不含 D3"},
  "EgressDecision": {"type": "object",
    "required": ["payload_class","classification_rule_version","provider","decision","reason_code"],
    "properties": {"payload_class": {"enum": ["D1","D2","D3","unclassified"]},
                   "classification_rule_version": {"type": "string"},
                   "provider": {"type": "string"},
                   "decision": {"enum": ["allow","deny"]},
                   "reason_code": {"type": ["string","null"],
                     "description": "deny 时必填:D3_MIXED/LABEL_UNKNOWN/PROVIDER_NOT_APPROVED/PROVIDER_EXPIRED/DOWNGRADE_INVALID"}},
    "additionalProperties": false}}}
```

派生 D1 仅当全部来源为已确认 D1,否则按 D2。矩阵当前为空(DEC-002);
未批准 ⇒ 出口门禁对一切外发返回 deny。

---

## C-14(S1-014)错误与超时契约(自包含目录)

十二类稳定码目录:权限/执行/闸门/审批/候选/提交/Broker/存储/
可用/数据/租约/追溯;EXEC_PATH_ESCAPE、REJECT_NOT_QUEUED、
SERVER_PROTECTION_UNKNOWN、BROKER_OP_UNKNOWN / BROKER_NOT_AUTHORIZED /
BROKER_PARAMS_INVALID / BROKER_RATE_LIMITED、TRACE_CHAIN_BROKEN /
REORDERED / DUP_SEQ / TRUNCATED 均已收录;
超时铁律(一切操作有超时,超时必拒/升,无默认通过);调用方责任透传
稳定码 + trace_id。新增码 = minor 版本。

---

## C-15(S1-015)负向测试规格(v3;**仅规格,未执行**)

RC2 的 23 条(N01–N23)全部保留,语义不变;新增:

| 测试 ID | 不变量 | 设置 | 动作 | 期望 | 类型 |
|---------|--------|------|------|------|------|
| FLEET-S3-N24 ▲ | N10 | 同一 span/checkpoint/event 序列 | 两个独立实现按 C-12(JCS+排除表)计算哈希 | 逐字节一致 | UT |
| FLEET-S3-N25 ▲ | N7 | events[] 跨两个聚合对象的单次 transition | commit_transition | 拒绝(单聚合原则;API 层校验) | UT |

合计 **25 条**;覆盖核对同 RC2(N1→N01;…;N12→N18),N24 附加验证
N10 可复现性,N25 固化单聚合原则。**全部为规格,未实现未执行。**

---

## S1 退出条件核对(v3)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.data.v1
  / exec.v1 / trace.v1;本文件 v1.0.0-rc3);
- [x] N1–N12 每条有契约级负向测试定义(C-15,25 条);
- [ ] 独立评审确认契约内部一致(架构负责人自审两轮:RC1→RC2、RC2→RC3;
  **仍需独立外部交叉评审**——同源自审存在盲区,两轮自审不能替代);
- [ ] 用户批准契约冻结(批准时 rc3 → v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(三重结构性关闭维持不变)。
