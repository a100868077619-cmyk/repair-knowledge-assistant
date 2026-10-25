# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc2

- 状态:**S1 契约冻结候选稿第 2 版**(FLEET-S1-REVIEW-001 产物;待独立
  交叉评审 + 用户批准;批准后升 v1.0.0,届时 N1–N12 达 C 态)
- 日期:2026-10-24
- 取代:v1.0.0-rc1(**保留于原文件,不覆盖**);基准:架构稿 v0.3.3 +
  roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权 S1 契约冻结;本任务为契约
  审查与修订,仍不实现、不执行测试、不提交不推送)
- 变更规则:semver;字段级破坏性变更 = major;新增可选字段 = minor;
  文字修订 = patch;变更须带版本号与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12;时间 RFC3339 UTC;SHA 64 位 hex;
  枚举 snake_case;错误码见 C-14

## 现有限制(按批准边界维持,不变)

供应商批准矩阵为**空** → 模型外发结构性关闭;`server_protection_status
= unknown` → **GitHub 真实合并一律拒绝**(dry-run 预览不受限);WSL 能力
探测未执行 → 执行层仅 dry-run 工具集。以上在 C-04/C-05/C-09 中为结构性
约束,不因本修订改变。

---

## 0. 自 RC1 的修订记录(FLEET-S1-REVIEW-001)

RC1 只读复核结论:8 项 P0 + 8 项 P1,全部登记如下;"修改前"引 RC1 章节
与行号,"修改后"指本 RC2 条款。全部修订均为**设计修订(D 态活动)**,
未执行任何测试。

### P0(对象/状态机矛盾、幂等顺序、副作用恢复、可信边界、锚点、合并恢复)

| ID | RC1 位置(行号) | 修改前问题 | 修改后规则(RC2) | 交叉引用 |
|----|----------------|-----------|-----------------|---------|
| P0-01 | C-01 L54;C-02 L155 | Task.state 枚举**缺 `escalated`**,但 C-02 存在 `validating→escalated` 转换;`blocked`、`cancel_requested→cancelled`、闸门 `error` 结果均无转换行 | Task.state 枚举**增补 `escalated`**;C-02 补全:escalated 进入/退出、blocked 进入/退出、cancelled 两段转换、gate error 路径(retryable → running,预算尽 → failed) | C-01↔C-02;C-14 EXECUTOR_UNAVAILABLE |
| P0-02 | C-01 L86;C-06 L296 | GateRecord.gate_id 枚举含 **G5**,与 C-06"G5 不产生 GateRecord(产生 ApprovalRecord)"矛盾 | gate_id 枚举改为 **G0–G4**;G5 一律由 ApprovalRecord 承载(文字 + Schema 同步) | C-01↔C-06↔C-07 |
| P0-03 | C-01 L17–140 | $defs **缺 TraceSpan / Checkpoint / Branch**,违反 S1-001 对象范围;Trace 结构仅存在于 C-12 文字,S1-012 与 S1-001 脱节 | 补三个 $defs:Branch(name 模式 `^task/<uuid>$`)、TraceSpan(全强制字段 + classification 最小集)、Checkpoint(含 `prev_checkpoint_hash`,见 P1-04);C-12 改为引用 $defs | C-01↔C-12;S1-001 范围 |
| P0-04 | C-10 L342–350 | **幂等查找晚于版本检查**:真实重试携带首次的 expected_version,版本已前进 → 永远先收 VERSION_CONFLICT,幂等表永远查不到,幂等承诺对重试失效 | commit_transition 规范伪码重排:**BEGIN → 幂等查找(同摘要返回原结果/异摘要冲突)→ 再版本检查** → 变更;并在文字中声明该顺序为规范性(不得实现为反序) | C-10↔C-14 IDEMPOTENCY_CONFLICT;FLEET-S3-N11 |
| P0-05 | C-01 L110–117;C-11 L367–386 | Effect 无**派发标记**:崩溃可发生在"intent 已写、外部调用已发出、executed 未标"窗口,恢复规则只覆盖 executed,意图态崩溃的未知结果无处置 | Effect 增列 `dispatch_started_at`;派发器**必须**在外呼前先 commit_transition 写入该标记;恢复规则三分:intent∧无标记 → 安全重派(同键);intent∧有标记 → 对账优先;executed∧未确认 → 对账优先;查不到/不确定 → manual_disposition | C-10↔C-11;FLEET-S3-N13/N23 |
| P0-06 | C-10 L355–362 | outbox DDL 缺对账所需列(target_system/target_op/idempotency_capability/dispatch_started_at/target_ref);events 表无对象引用规范,重放无法定位对象 | DDL 补列;规范:每条 event payload 必含 `object_type/object_id/from_state/to_state/actor`,哈希链以规范化 payload 为输入 | C-10↔C-11↔C-12 |
| P0-07 | C-02 L157–158;C-01 L104–109 | 合并后失败恢复不完备:post_verify 红无归因规则、无全局冻结、任务去向未定义、revert 未 Effect 化;MergeCandidate.status 缺 `reverted` | C-02 补三条:completed 前置量化(post_verify green ∧ commit_present);红∧归因=本合并 → **revert 走 Effect 状态机**(独立幂等键)+ 任务 failed + 全局合并冻结;红∧归因≠本合并 → 任务 completed 但触发 S0 级全局冻结事件(至 trunk green)。MergeCandidate.status 增 `reverted`;新增全局规则:trunk 红 = fail-closed 冻结合并(N12) | C-02↔C-09↔C-11;架构 §4.4/§7 |
| P0-08 | C-04 L236–252 | ExecSpec **无调用方身份绑定**:未校验发起会话确为该 workspace 当前代次租约持有者;路径参数未做规范化,符号链接可逃逸工作区 | ExecSpec 增必填 `session_id`;执行前置校验:该 session 持有 active Lease 且 generation == fence_generation;cwd 与一切路径参数 realpath 后必须仍在 workspace 内,逃逸 → 新码 `EXEC_PATH_ESCAPE` 拒绝;负向测试 N22 | C-04↔C-08↔C-14;FLEET-S3-N06/N22 |

### P1(一致性)

| ID | RC1 位置 | 修改前问题 | 修改后规则 | 交叉引用 |
|----|----------|-----------|-----------|---------|
| P1-01 | C-05 L229;C-09 L304;C-12 L405;C-14 L440–451 | C-14 目录缺 BROKER_*、REJECT_NOT_QUEUED、SERVER_PROTECTION_UNKNOWN、TRACE_CHAIN_* 子码,与 C-05/C-09/C-12 引用不一致 | C-14 目录补齐四组码(见 C-14 表);声明:C-14 是唯一错误码登记处,新增 = minor 版本 | C-14↔C-05/C-09/C-12/C-15 |
| P1-02 | C-13 L410–424 | D1 标签无确认字段条件必填;derived D1 未要求全源确认 | Schema if/then:`classification=="D1"` ⇒ `confirmed_by/basis/confirmed_at` 必填;派生 D1 仅当全部来源为已确认 D1 | C-13↔架构 §2.4 |
| P1-03 | C-09 L296–306 | 合并谓词仅引用架构 §4.4,未内联,违反自包含纪律 | C-09 内联八项谓词检查清单(文字与架构 §4.4 等价;冲突以更严者为准并登记) | C-09↔架构 §4.4 |
| P1-04 | C-12 L401–404 | 锚点独立性弱:checkpoint 不成链、导出副本与控制面同权、无带外登记 | Checkpoint 增 `prev_checkpoint_hash` 成链;导出副本**所有权分离**(写入后由非控制面 uid 的只读目录持有;实现记录入环境指纹,WSL 探测 P1 项验证);每 N 批次将 chain_head **带外登记**(决策收件箱/人工日志);诚实边界声明保留 | C-12↔C-01 Checkpoint;架构 §14.2 |
| P1-05 | C-01 L66/L104–107 | `MergeCandidate.queue_predicates` 命名失准(实为前序 SHA);Agent.role 枚举含 platform,与"平台服务是确定性程序、非模型会话"口径冲突 | 字段更名 `queue_predecessor_shas`;Agent.role 收窄为 `[worker, lead, judge]`,策略主体另行含 `platform_service`(C-03 注明:确定性平台服务不是 Agent,不占智能体席位口径) | C-01↔C-03;架构 §13.1 |
| P1-06 | C-02 L157 | completed 前置"核验通过"未量化 | 量化:`post_verify.trunk_health=="green" ∧ post_verify.commit_present==true` | C-02↔C-01 Merge |
| P1-07 | C-15 L473/486 | N08 措辞含混;N21 出现乱码句("无一Dir可穿越") | N08 改写:第二个租约请求被拒(单持租者不变式);N21 改写:外发判定读取策略版本快照,并发降级不追溯已执行的判定,断言无撕裂读 | C-15 |
| P1-08 | C-10 L350 | `first_result` 未定义;幂等键全域唯一域未说明 | first_result ≡ `{new_version, event_ids[]}`;幂等键全域唯一(PRIMARY KEY),键构造沿用架构 §7 `hash(task_id, 迁移目标, 动作类型)`,跨域复用同一键 + 异摘要 = 冲突(设计如此) | C-10↔C-14 |

**复核后维持不变**(复审确认原设计正确,不改):Merge post_verify 三态
枚举;幂等 unknown 幂等能力按 non_idempotent;闸门超时必拒/升;judge
approve 仅建议;VCS 七操作授权方。

---

## BLOCKED 登记册(不编造事实;与 RC1 一致,维持)

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商批准矩阵 | **空**(DEC-002) | 出口门禁对外发一律拒绝;S1/S2 仅本机与影子运行 |
| GitHub 分支保护/检查身份读取 | BLOCKED(401 无凭据);rulesets 为空(只读核实) | C-09:`server_protection_status = unknown` → 真实合并拒绝 |
| WSL 能力探测 P1–P5 | 未执行(S3) | 执行层仅 dry-run 工具集 |
| 默认参数(审批 72h/心跳 30s/TTL 120s/Trace 保留 180d 等) | 本文默认值,冻结于批准时 | 未批准前按默认实现,不得临时发明 |

---

## C-01(S1-001)核心对象 Schema(v2)

公共字段:`schema_version`、`object_id`、`created_at`、`updated_at`。
Schema 为权威;文字与 Schema 冲突以 Schema 为准。

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "fleet.objects.v1",
  "$defs": {
    "sha": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    "uuid": {"type": "string", "format": "uuid"},
    "money": {"type": "object", "required": ["amount", "currency"],
      "properties": {"amount": {"type": "number"}, "currency": {"type": "string", "minLength": 3}}},
    "Task": {"type": "object", "required": ["task_id","title","intent","risk_level","allowed_paths","acceptance","budget","state","base_commit"],
      "properties": {
        "task_id": {"$ref": "#/$defs/uuid"},
        "title": {"type": "string", "maxLength": 200},
        "intent": {"type": "string"},
        "risk_level": {"enum": ["low","medium","high"]},
        "deps": {"type": "array", "items": {"$ref": "#/$defs/uuid"}},
        "allowed_paths": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "acceptance": {"type": "object", "required": ["criteria"],
          "properties": {"criteria": {"type": "array", "minItems": 1}, "tests": {"type": "array"}}},
        "budget": {"type": "object", "required": ["max_tokens","max_cost","max_wall_ms","max_attempts"],
          "properties": {"max_tokens": {"type": "integer", "minimum": 1}, "max_cost": {"$ref": "#/$defs/money"},
                         "max_wall_ms": {"type": "integer", "minimum": 1000},
                         "max_attempts": {"type": "integer", "minimum": 1, "maximum": 10}}},
        "state": {"enum": ["draft","ready","assigned","running","submitted","validating",
                           "awaiting_approval","merge_queued","completed",
                           "escalated","blocked","failed","cancel_requested","cancelled",
                           "recovery_required","quarantined"]},
        "base_commit": {"$ref": "#/$defs/sha"}}},
    "Session": {"type": "object", "required": ["session_id","agent_id","role_card_version","model","started_at","status"],
      "properties": {"session_id": {"$ref": "#/$defs/uuid"}, "agent_id": {"type": "string"},
        "role_card_version": {"type": "string"}, "model": {"type": "string"}, "runtime_version": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","closed","killed","failed"]},
        "context_pack_digest": {"type": "string"}, "tokens_in": {"type": "integer"},
        "tokens_out": {"type": "integer"}, "cost": {"$ref": "#/$defs/money"}}},
    "Agent": {"type": "object", "required": ["agent_id","role","role_card_version","policy_version","health"],
      "properties": {"agent_id": {"type": "string"},
        "role": {"enum": ["worker","lead","judge"]},
        "role_card_version": {"type": "string"}, "policy_version": {"type": "string"},
        "health": {"enum": ["ok","degraded","suspended"]}},
      "description": "确定性平台服务不是 Agent(不占智能体席位口径);其策略主体为 platform_service,见 C-03"},
    "Workspace": {"type": "object", "required": ["workspace_id","task_id","base_commit","branch","worktree_path","owner_uid","freeze_status"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_commit": {"$ref": "#/$defs/sha"}, "branch": {"$ref": "#/$defs/branch_name"},
        "worktree_path": {"type": "string"}, "owner_uid": {"type": "string"},
        "freeze_status": {"enum": ["none","quarantined","archived"]}}},
    "branch_name": {"type": "string", "pattern": "^task/[0-9a-f-]{36}$"},
    "Branch": {"type": "object", "required": ["name","base_commit"],
      "properties": {"name": {"$ref": "#/$defs/branch_name"},
                     "base_commit": {"$ref": "#/$defs/sha"}, "head_sha": {"$ref": "#/$defs/sha"}}},
    "Lease": {"type": "object", "required": ["workspace_id","generation","holder_session_id","issued_at","expires_at","heartbeat_interval_s","state"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "generation": {"type": "integer", "minimum": 1},
        "holder_session_id": {"$ref": "#/$defs/uuid"}, "issued_at": {"type": "string", "format": "date-time"},
        "expires_at": {"type": "string", "format": "date-time"}, "heartbeat_interval_s": {"type": "integer"},
        "state": {"enum": ["issued","active","renewal_pending","revoked","termination_pending","terminated","evidence_quarantined","successor_issued"]},
        "revoked_reason": {"type": "string"}}},
    "CommitRecord": {"type": "object", "required": ["record_id","commit_sha","parent_shas","task_id","workspace_id","lease_generation","registered_at","source"],
      "properties": {"record_id": {"$ref": "#/$defs/uuid"}, "commit_sha": {"$ref": "#/$defs/sha"},
        "parent_shas": {"type": "array", "items": {"$ref": "#/$defs/sha"}}, "task_id": {"$ref": "#/$defs/uuid"},
        "workspace_id": {"$ref": "#/$defs/uuid"}, "lease_generation": {"type": "integer", "minimum": 1},
        "registered_at": {"type": "string", "format": "date-time"},
        "source": {"const": "control_plane"}, "trailer_match": {"type": "boolean"}}},
    "GateRecord": {"type": "object", "required": ["gate_record_id","gate_id","task_id","candidate_sha","base_sha","pr_head_sha","policy_version","executor_version","result","evidence_digest","started_at","finished_at"],
      "properties": {"gate_record_id": {"$ref": "#/$defs/uuid"},
        "gate_id": {"enum": ["G0","G1","G2","G3","G4"]},
        "task_id": {"$ref": "#/$defs/uuid"},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "policy_version": {"type": "string"}, "executor_version": {"type": "string"},
        "result": {"enum": ["pass","reject","escalate","error"]}, "evidence_digest": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "finished_at": {"type": "string", "format": "date-time"},
        "invalidated_at": {"type": "string", "format": "date-time"}, "invalidation_reason": {"type": "string"}},
      "description": "G5 不产生 GateRecord;由 ApprovalRecord 承载(C-07)"},
    "ApprovalRecord": {"type": "object", "required": ["approval_id","task_id","issuer","authority_ref","result","binding","issued_at","valid_until"],
      "properties": {"approval_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "issuer": {"type": "object", "required": ["identity","type"],
          "properties": {"identity": {"type": "string"}, "type": {"enum": ["human","judge","policy_auto"]}}},
        "authority_ref": {"type": "object", "required": ["policy_version"], "properties": {"policy_version": {"type": "string"}}},
        "result": {"enum": ["approve","reject","escalate"]},
        "binding": {"type": "object", "required": ["candidate_sha","base_sha","pr_head_sha","policy_version"],
          "properties": {"candidate_sha": {"$ref": "#/$defs/sha"}, "base_sha": {"$ref": "#/$defs/sha"},
                         "pr_head_sha": {"$ref": "#/$defs/sha"}, "policy_version": {"type": "string"}}},
        "issued_at": {"type": "string", "format": "date-time"}, "valid_until": {"type": "string", "format": "date-time"},
        "revoked_at": {"type": "string", "format": "date-time"}, "revoke_reason": {"type": "string"},
        "evidence_digest": {"type": "string"}}},
    "MergeCandidate": {"type": "object", "required": ["candidate_id","task_id","base_sha","pr_head_sha","queue_predecessor_shas","candidate_sha","created_at","status"],
      "properties": {"candidate_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "queue_predecessor_shas": {"type": "array", "items": {"$ref": "#/$defs/sha"}},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "created_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","stale","merged","reverted","rejected"]}}},
    "Effect": {"type": "object", "required": ["effect_id","idempotency_key","request_digest","target","idempotency_capability","state","created_at"],
      "properties": {"effect_id": {"$ref": "#/$defs/uuid"}, "idempotency_key": {"type": "string"},
        "request_digest": {"type": "string"},
        "target": {"type": "object", "required": ["system","op"], "properties": {"system": {"type": "string"}, "op": {"type": "string"}}},
        "idempotency_capability": {"enum": ["idempotent","non_idempotent","unknown"]},
        "state": {"enum": ["intent","executed","confirmed","reconciled","retry","manual_disposition"]},
        "dispatch_started_at": {"type": ["string", "null"], "format": "date-time"},
        "target_ref": {"type": "string"}, "reconciliation_notes": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"}, "updated_at": {"type": "string", "format": "date-time"}}},
    "Merge": {"type": "object", "required": ["merge_id","candidate_id","merged_at","merge_commit_sha","post_verify"],
      "properties": {"merge_id": {"$ref": "#/$defs/uuid"}, "candidate_id": {"$ref": "#/$defs/uuid"},
        "merged_at": {"type": "string", "format": "date-time"}, "merge_commit_sha": {"$ref": "#/$defs/sha"},
        "post_verify": {"type": "object", "required": ["trunk_health","commit_present"],
          "properties": {"trunk_health": {"enum": ["green","red","unknown"]}, "commit_present": {"type": "boolean"}}},
        "reverted_by": {"$ref": "#/$defs/uuid"}}},
    "Review": {"type": "object", "required": ["review_id","task_id","reviewer","verdict","candidate_sha"],
      "properties": {"review_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "reviewer": {"type": "object", "required": ["type"], "properties": {"agent_id": {"type": "string"}, "identity": {"type": "string"}, "type": {"enum": ["lead","judge","human"]}}},
        "verdict": {"enum": ["pass","reject","escalate"]}, "score": {"type": "number"},
        "findings": {"type": "array"}, "candidate_sha": {"$ref": "#/$defs/sha"}, "evidence_digest": {"type": "string"}}},
    "TraceSpan": {"type": "object", "required": ["schema_version","trace_id","span_id","parent_span_id","seq","prev_hash","span_hash","type","refs","started_at","ended_at","status","evidence_digest"],
      "properties": {"schema_version": {"const": "fleet.trace.v1"},
        "trace_id": {"$ref": "#/$defs/uuid"}, "span_id": {"$ref": "#/$defs/uuid"},
        "parent_span_id": {"type": ["string", "null"]}, "seq": {"type": "integer", "minimum": 1},
        "prev_hash": {"type": "string"}, "span_hash": {"type": "string"},
        "type": {"enum": ["model_call","tool_exec","gate_run","review","merge_op","outbox_effect","state_transition"]},
        "refs": {"type": "object", "properties": {"task_id": {"$ref": "#/$defs/uuid"},
          "session_id": {"$ref": "#/$defs/uuid"}, "agent_id": {"type": "string"},
          "workspace_id": {"$ref": "#/$defs/uuid"}, "lease_generation": {"type": "integer"}}},
        "versions": {"type": "object", "properties": {"model": {"type": "string"}, "role_card": {"type": "string"},
          "executor": {"type": "string"}, "policy": {"type": "string"}}},
        "shas": {"type": "object", "properties": {"base": {"$ref": "#/$defs/sha"},
          "pr_head": {"$ref": "#/$defs/sha"}, "candidate": {"$ref": "#/$defs/sha"}, "merge_id": {"$ref": "#/$defs/uuid"}}},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["ok","error","timeout","escalated"]}, "error": {"type": ["string", "null"]},
        "retry_count": {"type": "integer"}, "tokens_in": {"type": "integer"}, "tokens_out": {"type": "integer"},
        "cost": {"$ref": "#/$defs/money"},
        "payload_class": {"enum": ["D1","D2","D3","unclassified"]},
        "classification": {"type": "object", "properties": {"rule_version": {"type": "string"},
          "decision": {"enum": ["allow","deny"]}, "reason_code": {"type": "string"}}},
        "evidence_digest": {"type": "string"}, "artifact_refs": {"type": "array"},
        "outbox_effect_id": {"$ref": "#/$defs/uuid"}}},
    "Checkpoint": {"type": "object", "required": ["checkpoint_id","trace_id","last_seq","chain_head","prev_checkpoint_hash","created_at","store"],
      "properties": {"checkpoint_id": {"$ref": "#/$defs/uuid"}, "trace_id": {"$ref": "#/$defs/uuid"},
        "last_seq": {"type": "integer", "minimum": 1}, "chain_head": {"type": "string"},
        "prev_checkpoint_hash": {"type": "string"},
        "created_at": {"type": "string", "format": "date-time"}, "store": {"const": "anchor"}}}
  }
}
```

**样例(有效/无效)**:有效 Task(`risk_level:"low"`,`max_attempts:3`)
通过;无效:`risk_level:"P0"` 拒;budget 缺 currency 拒;GateRecord 带
`gate_id:"G5"` 拒(枚举外);Task 直写 `state:"completed"` 未走 FSM →
事件层拒(C-02)。

---

## C-02(S1-002)Task 状态机(v2)

状态枚举见 C-01(含 `escalated`)。唯一写入路径:EventStore.
commit_transition。发起者:CP=控制面,L=Lead,W=Worker,H=人,MC=合并
队列服务。

| from → to | 发起 | 前置条件 | 必需证据 | 超时 | 可重试 | 需人 |
|-----------|------|---------|---------|------|--------|------|
| draft→ready | L | 规格/验收/预算/allowed_paths 齐备;base_commit 冻结 | 任务卡 | — | — | 否 |
| ready→assigned | CP | WIP_limit 未满;所有权无冲突;可签发租约 | 派工记录 | — | 是 | 否 |
| assigned→running | CP | Lease active 且代次当前 | 租约记录 | — | — | 否 |
| running→submitted | W | 存在 CommitRecord;证据束齐 | 证据束 | ≤ budget.max_wall_ms(自 running 起) | — | 否 |
| submitted→validating | CP | 候选已构建,G0–G4 可派发 | — | 各闸门超时 | — | 否 |
| validating→awaiting_approval | CP | G0–G4 全 pass(绑定候选) | GateRecords | — | — | 否 |
| validating→running | CP | 闸门 reject 或 **error(retryable)** | GateRecord | — | ≤ budget.max_attempts;尽 → failed | 否 |
| validating→escalated | CP | 闸门 escalate 或判官超时/分歧 | GateRecord | — | — | **是** |
| escalated→running / failed / quarantined | H(指示) | 人处置结论 | 处置记录 | — | — | **是** |
| awaiting_approval→merge_queued | CP | 有效 approve(C-07) | ApprovalRecord | 审批过期 → 回 validating 重跑重批 | — | **是** |
| merge_queued→completed | MC | merge_allowed(candidate)=true **且** post_verify.trunk_health=="green" **且** post_verify.commit_present==true | Merge 记录 + post_verify | — | — | 否 |
| merge_queued→failed | MC | post_verify 红 **且归因=本合并**;revert 已按 Effect 状态机执行并 reconciled | revert Effect 证据 | — | — | 低风险自动授权;其余是 |
| merge_queued→completed(带全局事件) | MC | post_verify 红 **且归因≠本合并** | 归因记录 + S0 级全局冻结事件 | — | — | 否(冻结解除需人) |
| running→recovery_required | CP/看门狗 | 租约吊销未确认 / 崩溃 | 事件记录 | — | — | 接管按 C-08 |
| 任意活跃→quarantined | CP | 完整性违规 / 旧代次提交 / 安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested | H/L | 无未对账的对外副作用 | 取消审计 | — | — | running 态取消需 H |
| cancel_requested→cancelled | CP | 副作用已对账或确认未发生 | 对账记录 | — | — | 否 |
| 任意→blocked / blocked→任意 | H | 理由字段必填 | 挂起/恢复记录 | — | — | **是** |
| 任意→failed | CP | 预算耗尽 / 不可恢复 | 失败记录 | — | 终态(另开新任务) | 否 |

**全局规则(N12)**:trunk 红(post_verify 或巡检)→ **全局合并不变式
冻结(fail-closed)至 trunk green**;归因按合并窗口;本合并致红 → revert
走 Effect 状态机(独立幂等键),禁止把 revert 当历史回滚。
竞态:expected_version 唯一胜者,败者收 VERSION_CONFLICT。

---

## C-03(S1-003)权限策略(v2,与 P1-05 对齐)

规则对象:`{rule_id, policy_version, subject, resource, operation,
effect: "allow", conditions[], ttl?}`。**subject 枚举**:
`worker | lead | judge | platform_service | human | breakglass` —— 确定性
平台服务以 `platform_service` 为主体,不是 Agent(C-01 注)。

资源枚举:`worktree | trunk | network | credential | budget | task_state |
merge_approval | policy_admin | audit | anchor | data_downgrade`。
默认拒绝;求值:显式 deny > allow > 默认 deny;拒绝码
`PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION`。
规范矩阵 = 架构稿 §2.2(权威);冲突以更严者为准并登记。
每次判定(allow/deny)追加审计。`data_downgrade` 仅 human 数据责任角色。

---

## C-04(S1-004)ExecSpec Schema(v2,P0-08)

```json
{"spec_version": "fleet.exec.v1",
 "session_id": "<uuid,必填:发起会话>",
 "tool": "<白名单枚举>",
 "args": "<结构化对象,匹配该 tool 的 param_schema>",
 "cwd": "<workspace 内路径>",
 "env": {"<KEY名>": "provided"},
 "net": "none | proxy_allowlist",
 "timeout_ms": "<≤600000,默认 120000>",
 "limits": {"max_pids": 64, "max_memory_mb": 2048, "max_output_bytes": 1048576},
 "fence_generation": 1}
```

**执行前置校验(规范顺序,任一失败即整体拒绝,不部分执行)**:
1. `tool` 在注册表 → 否则 `EXEC_TOOL_UNKNOWN`;
2. `args` 合 Schema 且**不含 Shell 元字符**(`&&`、管道、反引号、`$(`)
   → 否则 `EXEC_ARGS_INVALID`;
3. **调用方绑定(P0-08)**:`session_id` 持有该 workspace 的 active
   Lease 且 `generation == fence_generation` → 否则 `EXEC_FENCE_STALE`;
4. **路径规范化(P0-08)**:cwd 与一切路径参数 realpath 后仍位于
   workspace 内(符号链接逃逸 → `EXEC_PATH_ESCAPE`);
5. env 键在白名单 → 否则 `PERM_ENV`;
6. 资源限额内 → 否则 `EXEC_LIMIT_EXCEEDED`。

运行期:超时 → namespace 整体终止 + `EXEC_TIMEOUT`;输出超限截断并
标记。工具注册表为版本化策略工件;dry-run 期(WSL 探测完成前)仅
`git_read / test_run / lint / file_edit_local` 四类。net 经代理**实际
执行**白名单。

---

## C-05(S1-005)CredentialBroker(与 RC1 一致;错误码并入 C-14)

注册表条目 `{op_id, param_schema, output_schema, scope, ttl_s, audit,
sanitizers[]}`;API `request_op(op_id, task_id, params, request_digest)`
→ `{result, digest_confirmation}`;永不返回原始凭证;每次 op 审计。
**BLOCKED**:外部凭证类 op 因 DEC-002 结构性不存在(注册表为空)。
错误码 `BROKER_*` 见 C-14(P1-01 并入)。

---

## C-06(S1-006)GateRecord 生命周期

创建仅由 GateEngine 在真实执行器运行后;executor_version 与
evidence_digest 必填;绑定五元组;失效按架构 §4.5 写 invalidated_*,
append-only。gate_id 枚举 **G0–G4**(P0-02);G5 → ApprovalRecord(C-07)。

---

## C-07(S1-007)G5 审批契约

与 RC1 一致:judge 的 approve 仅建议;权限按批准时 policy_version 核验
(`APPROVAL_AUTHORITY`);自批禁止(`APPROVAL_SELF_FORBIDDEN`);valid_until
默认 72h;撤销写 revoked_*;绑定四元组任一变化自动失效;试点期免审
(policy_auto)无效。

---

## C-08(S1-008)Lease / Workspace 契约

与 RC1 一致:8 态租约机;generation 单调;心跳默认 30s/TTL 120s,连续
2 次缺失 → revoked(LEASE_REVOKED);接管五步不可跳步,无法确认 →
任务 recovery_required 冻结(LEASE_UNCONFIRMED),不得签新租约;工作区
冻结只读;未知归属数据不删除;证据束试点期永久保留。

---

## C-09(S1-009)VCS 契约(v2,P0-07/P1-03)

操作与授权方(同 RC1):create_branch(CP)/ register_push(VCSAdapter,
生成 CommitRecord)/ build_candidate(队列)/ queue_enqueue(队列)/
merge(**仅合并队列服务**)/ revert(CP 授权补偿)/ report_status_check
(可信 CI/App 身份)。

**内联合并谓词(P1-03,与架构 §4.4 等价)**,merge_allowed(candidate)
= 全部成立:

1. G0–G4 各有 pass GateRecord,绑定 (candidate_sha, base_sha,
   pr_head_sha, policy_version, executor_version) 且未失效;
2. 存在 ApprovalRecord:result=approve,绑定四元组相等,审批人在批准
   时点具 merge_approval 权限,now < valid_until,未撤销;
3. 试点期:issuer.type == "human";
4. candidate_sha == 队列当前实际候选;
5. 候选全部提交存在有效 CommitRecord 且 lease_generation == 当前代次;
6. `server_protection_status == enabled_and_trusted`
   (**当前 unknown → 拒绝**);
7. 控制面/策略/存储/必需执行器可用(fail-closed,N12);
8. 无未解除的全局合并冻结(C-02 全局规则)。

拒绝码:`COMMIT_NO_RECORD / COMMIT_STALE_GENERATION / CANDIDATE_STALE /
REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN`(均入 C-14)。
合并后失败恢复(P0-07):post_verify 红 → 归因 → 本合并致红:revert 走
Effect 状态机 + 任务 failed + 全局冻结;非本合并:任务 completed + S0 级
全局冻结事件;MergeCandidate.status 含 `reverted`。

---

## C-10(S1-010)EventStore DDL / API(v2,P0-04/P0-05/P0-06/P1-08)

DDL(SQLite,WAL;**v2 修订处标 ▲**):

```sql
CREATE TABLE objects(object_type TEXT, object_id TEXT, version INTEGER,
  state_json TEXT, updated_at TEXT, PRIMARY KEY(object_type, object_id));
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE, trace_id TEXT, type TEXT, payload_json TEXT,
  prev_hash TEXT, hash TEXT, created_at TEXT);
-- ▲ 规范:payload_json 必含 object_type/object_id/from_state/to_state/actor
CREATE TABLE idempotency(idempotency_key TEXT PRIMARY KEY,
  request_digest TEXT, first_result_json TEXT, created_at TEXT);
CREATE TABLE outbox(effect_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE,
  request_digest TEXT, state TEXT, attempts INTEGER, next_action_at TEXT,
  payload_json TEXT, created_at TEXT, updated_at TEXT,
  target_system TEXT, target_op TEXT,            -- ▲ P0-06
  idempotency_capability TEXT,                    -- ▲ P0-06
  dispatch_started_at TEXT,                       -- ▲ P0-05
  target_ref TEXT);                               -- ▲ P0-06
CREATE TABLE trace_spans(trace_id TEXT, span_id TEXT, parent_span_id TEXT,
  seq INTEGER, payload_json TEXT, prev_hash TEXT, span_hash TEXT,
  created_at TEXT, PRIMARY KEY(trace_id, span_id));
CREATE TABLE checkpoints(checkpoint_id TEXT PRIMARY KEY, trace_id TEXT,
  last_seq INTEGER, chain_head TEXT, prev_checkpoint_hash TEXT,   -- ▲ P1-04
  created_at TEXT);
CREATE TABLE audit_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT,
  actor TEXT, action TEXT, detail_json TEXT, policy_version TEXT);
```

**commit_transition 规范伪码(v2;顺序为规范性,P0-04)**:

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
  -- ② 版本检查:
  v := SELECT version FROM objects WHERE ...
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  -- ③ 变更(同一事务):
  new_version := v + 1
  events := 逐条附 prev_hash/span_hash(规范化见 C-12)
  INSERT idempotency(key, request_digest,
                     first_result = {new_version, event_ids})   -- ▲ P1-08
  INSERT events; UPDATE objects(version, state)
  INSERT outbox_effects(state = "intent", dispatch_started_at = NULL)
  COMMIT; return {new_version, event_ids}
```

顺序声明:**重试携带旧 expected_version,若版本检查先行,重试将永远
收不到幂等返回** —— 因此幂等查找先于版本检查是规范要求,不是实现建议。
幂等键全域唯一;键构造 `hash(task_id, 迁移目标, 动作类型)`(架构 §7);
跨域复用同键异摘要 = IDEMPOTENCY_CONFLICT(设计如此)。
恢复:按 events.seq 重放 + 链校验;存储损坏/事件缺失 → 恢复模式,禁止
静默重建后继续合并;备份/恢复演练列 S3(FLEET-S3-N12);busy 重试带上限,
超限 `STORE_UNAVAILABLE`(fail-closed)。

---

## C-11(S1-011)Effect 状态机(v2,P0-05)

```
intent → executed → confirmed → reconciled
intent → retry(确定失败,预算内)→ executed ... | manual_disposition
executed →(对账成功)→ confirmed | (确定失败)→ retry | (不确定)→ manual_disposition
```

**派发标记规则(P0-05)**:派发器在发出外部调用**之前**,必须
commit_transition 写 `dispatch_started_at = now`(状态仍为 intent)。
崩溃恢复:

| 恢复时状态 | 处置 |
|-----------|------|
| intent ∧ dispatch_started_at IS NULL | 外呼确认未发出 → 安全重派(同一幂等键) |
| intent ∧ dispatch_started_at 已写 | 结果未知 → **对账优先**(规则同下) |
| executed ∧ 未 confirmed | 对账优先:capability=idempotent → 键查;否则按请求摘要/目标侧检索;查得成功 → confirmed;查得确定失败 → retry(预算内);**查不到/不确定 → manual_disposition + S1 告警** |

铁律:capability=unknown 按 non_idempotent(先查后发,查不到不发);
confirmed 对普通重放免疫;对账与人工处置写追加式证据;本地事务与外部
操作不共同原子——本状态机是该边界的唯一处置协议。

---

## C-12(S1-012)Trace / 规范化 / 哈希链(v2,P0-03/P1-04)

- 强制字段 = C-01 `TraceSpan` $defs(含 classification 最小集);
  禁记录原始凭证与不必要 D3;
- 规范化:UTF-8 紧凑 JSON,键序 = schema 声明序,无附加字段,整数保持
  整数;
- 链:首 span `prev_hash = SHA256(trace_id)`;`span_hash =
  SHA256(canonical(span) + prev_hash)`;seq 从 1 单调;
- **检查点成链(P1-04)**:Checkpoint 含 `prev_checkpoint_hash`;
  每 64 span 或每状态迁移批次写入;
- **锚点存储三层独立性(P1-04)**:① SQLite checkpoints 表(控制面独占
  写);② 导出副本:定期原子写入**非控制面 uid 持有的只读目录**
  (所有权分离;实现入环境指纹,WSL 探测 P1 项验证);③ **带外登记**:
  每 N 批次将 chain_head 写入决策收件箱/人工日志(独立于两套存储);
- 验证作业:span 链 + checkpoint 链双重重放;失败分类
  `TRACE_CHAIN_BROKEN / REORDERED / DUP_SEQ / TRUNCATED`;校验失败的
  trace,其 GateRecord/Approval 引用自动失效;
- 诚实边界:提供相对锚点的篡改**可检测性**;不防御同时控制链与全部锚点
  层的攻击者;签名锚点 = TBD(不阻塞契约,启用前依赖三层分离);
- 访问:追加仅控制面;读 = 人/审计;保留默认 180 天。

---

## C-13(S1-013)数据分类契约(v2,P1-02)

- 标签对象:`{classification: D1|D2|D3, source: tag|derived|
  default_unknown, confirmed_by?, basis?, confirmed_at?}`;
- **D1 条件必填(P1-02)**:`classification=="D1"` ⇒ `confirmed_by/
  basis/confirmed_at` 必填(Schema if/then);`source=="derived"` 且
  classification=="D1" ⇒ 全部来源均为已确认 D1;否则按 D2 处理;
- 传播:派生 = max(来源);工具返回 = max(工具来源, 上下文);
  default_unknown → 本机可处理、外发禁止;
- 降级记录 / 供应商矩阵 / 出口判定记录:与 RC1 一致;矩阵为空
  (DEC-002);reason_code ∈ `D3_MIXED / LABEL_UNKNOWN /
  PROVIDER_NOT_APPROVED / PROVIDER_EXPIRED / DOWNGRADE_INVALID`。

---

## C-14(S1-014)错误与超时契约(v2,P1-01)

错误对象 `{code, retryable, escalate, detail?, policy_version,
trace_id}`。**C-14 是唯一错误码登记处**;新增 = minor;禁改既有码语义。

| 类 | 码 | retryable |
|----|----|-----------|
| 权限 | PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION | 否(改策略/环境后重试) |
| 执行 | EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID / EXEC_PATH_ESCAPE ▲ / EXEC_FENCE_STALE | 否 |
| 执行 | EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED | 是(预算内) |
| 闸门 | GATE_MISSING / GATE_FAILED / GATE_ESCALATED / GATE_STALE_RECORD | FAILED 是(预算内);其余否 |
| 审批 | APPROVAL_MISSING / APPROVAL_EXPIRED / APPROVAL_REVOKED / APPROVAL_AUTHORITY / APPROVAL_SELF_FORBIDDEN | 否 |
| 候选 | CANDIDATE_STALE / CANDIDATE_MISMATCH / REJECT_NOT_QUEUED ▲ | 否 |
| 提交 | COMMIT_NO_RECORD / COMMIT_STALE_GENERATION | 否 |
| Broker | BROKER_OP_UNKNOWN / BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID / BROKER_RATE_LIMITED ▲ | RATE_LIMITED 是(退避);其余否 |
| 存储 | IDEMPOTENCY_CONFLICT / VERSION_CONFLICT | 否(调用方重读状态) |
| 可用 | STORE_UNAVAILABLE / POLICY_UNAVAILABLE / EXECUTOR_UNAVAILABLE / SERVER_PROTECTION_UNKNOWN ▲ | 前三是(退避);**期间 fail-closed**;SERVER_PROTECTION_UNKNOWN 否 → 真实合并拒绝 |
| 数据 | DATA_EGRESS_DENIED(+reason_code) | 否 |
| 租约 | LEASE_REVOKED / LEASE_UNCONFIRMED | 否(接管流程) |
| 追溯 | TRACE_CHAIN_INVALID(子码:BROKEN / REORDERED / DUP_SEQ / TRUNCATED ▲) | 否(证据失效) |

超时铁律:一切闸门/执行/Broker/审批有超时;超时 → 拒绝或 escalate,
无默认通过。调用方责任:透传稳定码 + trace_id,禁止吞错降级。

---

## C-15(S1-015)负向测试规格(v2,P0-08/P1-07;**仅规格,未执行**)

| 测试 ID | 不变量 | 设置 | 动作 | 期望 | 类型 |
|---------|--------|------|------|------|------|
| FLEET-S3-N01 | N1 | 服务端保护启用记录 | 人/Worker/Lead/Judge 直推主干;队列外 merge | 服务端拒绝;REJECT_NOT_QUEUED | IT |
| FLEET-S3-N02 | N2 | 候选缺任一 GateRecord | 谓词求值 | GATE_MISSING | UT |
| FLEET-S3-N03 | N2 | G3 reject/escalate/error/超时 | 求值 | 不构成通过;escalate → 人审 | UT |
| FLEET-S3-N04 | N2/N7 | Approval 缺失/过期/撤销/无权/自批 | 求值 | APPROVAL_* | UT |
| FLEET-S3-N05 | N3 | base/队列前序变化后用旧证据 | 求值 | CANDIDATE_STALE;旧记录已失效 | UT+RA |
| FLEET-S3-N06 | N4 | 旧 generation 的 ExecSpec | exec | EXEC_FENCE_STALE | UT |
| FLEET-S3-N07 | N4 | namespace 内 spawn 孤儿后 kill init | 进程清点 | 全树终止;旧代次 push → COMMIT_STALE_GENERATION | FI+IT |
| FLEET-S3-N08 | N4 | 两 Worker 请求同一 workspace 租约 | 第二个请求 | 拒绝(单持租者不变式) | RA |
| FLEET-S3-N09 | N5 | 扫描 Worker 环境/文件/参数/Broker 输出 | 模式+结构检查 | 零原始凭证 | IT |
| FLEET-S3-N10 | N6 | T-D1…T-D6(架构 §2.4) | 出口门禁 | DATA_EGRESS_DENIED(+reason_code) | UT |
| FLEET-S3-N11 | N9 | 同键同摘要 / 同键异摘要 | commit_transition | 前者返回原结果+deduplicated;后者 IDEMPOTENCY_CONFLICT | UT |
| FLEET-S3-N12 | N7 | commit_transition 每个提交点注入崩溃 | 重放恢复 | objects/events/idempotency/outbox 一致 | FI |
| FLEET-S3-N13 | N8 | executed 后 confirmed 前崩溃 | 恢复 | 对账优先;不盲目重发 | FI |
| FLEET-S3-N14 | N8 | 同一 outbox 记录重复投递 | 投递 | 目标幂等或人工处置 | IT |
| FLEET-S3-N15 | N10 | 篡改/删除/重排/截断/重复序号 span | 验证作业 | TRACE_CHAIN_* 告警;依赖证据失效 | UT |
| FLEET-S3-N16 | N11 | FastLane 绕谓词;BreakGlass 过期/无理由/自审 | 求值 | 拒绝+告警+审计 | UT |
| FLEET-S3-N17 | — | 命令超时/超内存/超输出 | exec | 受控终止;EXEC_*;无放行 | IT |
| FLEET-S3-N18 | N12 | EventStore/策略/执行器不可用 | 求值 | fail-closed 拒绝 | FI |
| FLEET-S3-N19 | N7 | 两路并发 commit_transition 同版本 | 并发 | 一胜一 VERSION_CONFLICT | RA |
| FLEET-S3-N20 | N3 | 审批到期瞬间合并 / 候选重建瞬间合并 | 并发 | 过期/陈旧者拒绝 | RA |
| FLEET-S3-N21 | N6 | 降级批准与外发判定并发 | 并发 | 判定按策略版本快照;无撕裂读;不追溯已执行判定 | RA |
| FLEET-S3-N22 ▲ | N4/N5 | workspace 内符号链接指向外部路径 | exec | EXEC_PATH_ESCAPE 拒绝 | UT |
| FLEET-S3-N23 ▲ | N8 | intent ∧ dispatch_started_at 已写后崩溃 | 恢复 | 对账优先;non_idempotent 目标不重发 | FI |

覆盖核对:N1→N01;N2→N02/03/04;N3→N05/N20;N4→N06/07/08/N22;
N5→N09;N6→N10/N21;N7→N12/N19;N8→N13/14/N23;N9→N11;N10→N15;
N11→N16;N12→N18。每条不变量 ≥1 拒绝路径;关键转换含竞态/故障用例
(N07/N12/N13/N19/N20/N21/N23)。**全部 23 条为规格,未实现未执行。**

---

## S1 退出条件核对(v2)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / exec.v1 /
  trace.v1;本文件 v1.0.0-rc2);
- [x] N1–N12 每条有契约级负向测试定义(C-15,23 条);
- [ ] 独立评审确认契约内部一致(本轮 FLEET-S1-REVIEW-001 为**架构负责人
  自审轮**;建议再交独立外部评审交叉审);
- [ ] 用户批准契约冻结(批准时 rc2 → v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(供应商矩阵空 / server_protection
  unknown / WSL 探测未做 → 三重结构性关闭,维持不变)。
