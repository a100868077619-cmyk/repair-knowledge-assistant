# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc1

- 状态:**S1 契约冻结候选稿**(待独立契约评审 + 用户批准;批准后升为
  v1.0.0 正式冻结,届时架构附录 B 不变量 N1–N12 达 **C 态**)
- 日期:2026-10-24
- 基准:架构稿 v0.3.3(已验收)+ roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权 S1 契约冻结)
- 变更规则:本文件走 semver——字段级破坏性变更 = major;新增可选字段 =
  minor;文字修订 = patch;任何变更必须带版本号与变更理由,经人审;
  任何智能体不得放宽验收规则
- 约定:JSON Schema draft 2020-12;时间一律 RFC3339 UTC;SHA 为 64 位
  hex;枚举值 snake_case;`uuid` 为 UUIDv4;错误码见 C-14

## BLOCKED 登记册(不编造事实)

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商批准矩阵 | **空**(DEC-002:暂不批准任何供应商) | ModelRuntimeAdapter 出口门禁对外发一律拒绝;S1/S2 仅本机与影子运行 |
| GitHub 分支保护/检查身份读取 | BLOCKED(401,无凭据) | C-09 服务端前置校验默认 `server_protection_status = unknown` → 拒绝真实合并 |
| GitHub 规则集 | 空(只读核实,roadmap §26.2) | 同上,`enabled_and_trusted` 不成立 |
| WSL 能力探测 P1–P5 | 未执行(S3 工作项) | 执行层隔离能力未证实前,SandboxAdapter 仅允许 dry-run 工具集 |
| WIP_limit/超时/有效期默认参数 | 本文给出建议默认值,冻结于批准时 | 未批准前按本文默认值实现,不得临时发明 |

---

## C-01(S1-001)核心对象 Schema

所有对象的公共字段:`schema_version`(字符串,如 `fleet.obj.v1`)、
`object_id`、`created_at`、`updated_at`。下表 $defs 为权威定义;文字
描述与 Schema 冲突时以 Schema 为准。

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
                         "max_wall_ms": {"type": "integer", "minimum": 1000}, "max_attempts": {"type": "integer", "minimum": 1, "maximum": 10}}},
        "state": {"enum": ["draft","ready","assigned","running","submitted","validating","awaiting_approval","merge_queued","completed","blocked","failed","cancel_requested","cancelled","recovery_required","quarantined"]},
        "base_commit": {"$ref": "#/$defs/sha"}}},
    "Session": {"type": "object", "required": ["session_id","agent_id","role_card_version","model","started_at","status"],
      "properties": {"session_id": {"$ref": "#/$defs/uuid"}, "agent_id": {"type": "string"},
        "role_card_version": {"type": "string"}, "model": {"type": "string"}, "runtime_version": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "ended_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","closed","killed","failed"]},
        "context_pack_digest": {"type": "string"}, "tokens_in": {"type": "integer"}, "tokens_out": {"type": "integer"},
        "cost": {"$ref": "#/$defs/money"}}},
    "Agent": {"type": "object", "required": ["agent_id","role","role_card_version","policy_version","health"],
      "properties": {"agent_id": {"type": "string"}, "role": {"enum": ["worker","lead","judge","platform"]},
        "role_card_version": {"type": "string"}, "policy_version": {"type": "string"},
        "health": {"enum": ["ok","degraded","suspended"]}}},
    "Workspace": {"type": "object", "required": ["workspace_id","task_id","base_commit","branch","worktree_path","owner_uid","freeze_status"],
      "properties": {"workspace_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_commit": {"$ref": "#/$defs/sha"}, "branch": {"type": "string", "pattern": "^task/<uuid>$"},
        "worktree_path": {"type": "string"}, "owner_uid": {"type": "string"},
        "freeze_status": {"enum": ["none","quarantined","archived"]}}},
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
        "gate_id": {"enum": ["G0","G1","G2","G3","G4","G5"]}, "task_id": {"$ref": "#/$defs/uuid"},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "policy_version": {"type": "string"}, "executor_version": {"type": "string"},
        "result": {"enum": ["pass","reject","escalate","error"]}, "evidence_digest": {"type": "string"},
        "started_at": {"type": "string", "format": "date-time"}, "finished_at": {"type": "string", "format": "date-time"},
        "invalidated_at": {"type": "string", "format": "date-time"}, "invalidation_reason": {"type": "string"}}},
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
    "MergeCandidate": {"type": "object", "required": ["candidate_id","task_id","base_sha","pr_head_sha","queue_predicates","candidate_sha","created_at","status"],
      "properties": {"candidate_id": {"$ref": "#/$defs/uuid"}, "task_id": {"$ref": "#/$defs/uuid"},
        "base_sha": {"$ref": "#/$defs/sha"}, "pr_head_sha": {"$ref": "#/$defs/sha"},
        "queue_predicates": {"type": "array", "items": {"$ref": "#/$defs/sha"}},
        "candidate_sha": {"$ref": "#/$defs/sha"}, "created_at": {"type": "string", "format": "date-time"},
        "status": {"enum": ["active","stale","merged","rejected"]}}},
    "Effect": {"type": "object", "required": ["effect_id","idempotency_key","request_digest","target","idempotency_capability","state","created_at"],
      "properties": {"effect_id": {"$ref": "#/$defs/uuid"}, "idempotency_key": {"type": "string"},
        "request_digest": {"type": "string"},
        "target": {"type": "object", "required": ["system","op"], "properties": {"system": {"type": "string"}, "op": {"type": "string"}}},
        "idempotency_capability": {"enum": ["idempotent","non_idempotent","unknown"]},
        "state": {"enum": ["intent","executed","confirmed","reconciled","retry","manual_disposition"]},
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
        "findings": {"type": "array"}, "candidate_sha": {"$ref": "#/$defs/sha"}, "evidence_digest": {"type": "string"}}}
  }
}
```

**样例(有效/无效)**:
- 有效 Task:`risk_level:"low"`、`budget.max_attempts:3` → 通过;
- 无效:`risk_level:"P0"` → 拒(schema 枚举外);`budget` 缺 `currency`
  → 拒;`state` 直接写 `"completed"`(未经 FSM)→ 事件层拒绝(见 C-02)。

---

## C-02(S1-002)Task 状态机

状态与枚举见 C-01 Task.state。**唯一合法写入路径:EventStore.
commit_transition**(模型不得直写状态)。转换表(发起者缩写:CP=控制面,
L=Lead,W=Worker,H=人,MC=合并队列服务):

| from → to | 发起 | 前置条件 | 必需证据 | 超时 | 可重试 | 需人 |
|-----------|------|---------|---------|------|--------|------|
| draft→ready | L | 规格/验收/预算/allowed_paths 齐备;base_commit 冻结 | 任务卡工件 | — | — | 否 |
| ready→assigned | CP | WIP_limit 未满;所有权无冲突;可签发租约 | 派工记录 | — | 是 | 否 |
| assigned→running | CP | Lease.state=active 且代次当前 | 租约记录 | — | — | 否 |
| running→submitted | W(请求) | 存在 CommitRecord;证据束齐 | 证据束 | ≤ budget.max_wall_ms | — | 否 |
| submitted→validating | CP | 候选已构建,G0–G4 可派发 | — | 各闸门超时 | — | 否 |
| validating→awaiting_approval | CP | G0–G4 全部 pass(绑定候选) | GateRecords | — | — | 否 |
| validating→running | CP | 任一闸门 reject | GateRecord | — | ≤ budget.max_attempts | 否 |
| validating→escalated(人工) | CP | 任一闸门 escalate | GateRecord | — | — | **是** |
| awaiting_approval→merge_queued | CP | 有效 approve(ApprovalRecord,§C-07) | ApprovalRecord | 审批过期 → 回 validating 重跑 | — | **是** |
| merge_queued→completed | MC | merge_allowed(candidate)=true;合并后核验通过 | Merge 记录 + post_verify | — | — | 否 |
| merge_queued→validating | MC | 核验失败 | 补偿记录(revert 授权) | — | — | 低风险自动/其余是 |
| running→recovery_required | CP/看门狗 | 租约吊销未确认 / 崩溃 | 事件记录 | — | — | 接管按 C-08 |
| 任意活跃态→quarantined | CP | 完整性违规 / 旧代次提交 / 安全发现 | 证据束 | — | — | **是** |
| 任意→cancel_requested→cancelled | H/L | 无在途未对外副作用(或已对账) | 取消审计 | — | — | 取消 running 需 H |
| 任意→failed | CP | 预算耗尽 / 不可恢复 | 失败记录 | — | 终态(可另开新任务) | 否 |

竞态约束:每个转换携带 `expected_version`;两路并发转换只有一个成功,
另一个收 `VERSION_CONFLICT`(C-14)。`blocked` 为人工挂起态,进出均需
证据与理由字段。

---

## C-03(S1-003)权限策略

规则对象:`{rule_id, policy_version, role, resource, operation, effect:
"allow", conditions[], ttl?}`;**默认拒绝**;求值顺序:显式 deny >
显式 allow > 默认 deny。资源枚举:`worktree | trunk | network |
credential | budget | task_state | merge_approval | policy_admin |
audit | anchor | data_downgrade`。

角色-资源-操作规范矩阵 = 架构稿 §2.2(已冻结,本文件不复制正文,以
架构稿为权威;两处冲突时以更严格者为准并登记冲突)。环境条件:网络
出口按角色白名单;BreakGlass 身份限单次 ≤4h 且需理由字段。

拒绝原因码(稳定):`PERM_ROLE / PERM_RESOURCE / PERM_ENV /
PERM_EXPIRED / PERM_CONDITION`。**每次授权判定(允许或拒绝)均追加
审计记录**(rule_id、policy_version、主体、资源、结果)。

数据降级批准(`data_downgrade`)仅限数据责任角色(架构 §2.2),无该
角色的部署环境 → 相关操作一律 `PERM_ROLE` 拒绝。

---

## C-04(S1-004)ExecSpec Schema

```json
{"spec_version": "fleet.exec.v1",
 "tool": "<白名单枚举,见工具注册表>",
 "args": "<结构化对象,必须匹配该 tool 注册的 param_schema>",
 "cwd": "<workspace 内路径>",
 "env": {"<KEY名>": "provided"},
 "net": "none | proxy_allowlist",
 "timeout_ms": "<≤600000,默认 120000>",
 "limits": {"max_pids": 64, "max_memory_mb": 2048, "max_output_bytes": 1048576},
 "fence_generation": 1}
```

- **工具注册表**为版本化策略工件,每条:`{tool, param_schema,
  allowed_path_scope, net_default, produces}`;dry-run 期仅允许
  `git_read / test_run / lint / file_edit(local)` 四类;扩展走人审 PR;
- **禁止 Shell 拼接**:`args` 必须结构化;包含 `&&`、管道、反引号、
  `$(` 等 shell 元字符的字符串参数 → `EXEC_ARGS_INVALID` 拒绝;
- 校验顺序:tool 存在 → args 合 Schema → cwd ∈ workspace → env 键在
  白名单 → fence_generation == 当前代次 → 资源限额内;任一步失败按
  C-14 返回稳定码(`EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID /
  EXEC_FENCE_STALE / EXEC_LIMIT_EXCEEDED`),**拒绝后不执行任何部分**;
- 运行期:超时 → 受控终止(namespace 整体)+ `EXEC_TIMEOUT`,无默认
  放行;输出超限截断并标记。

---

## C-05(S1-005)CredentialBroker

注册表条目:`{op_id, param_schema, output_schema, scope, ttl_s, audit:
required, sanitizers[]}`。

API:`request_op(op_id, task_id, params, request_digest) →
{result, digest_confirmation}`。

- Broker 校验:op 存在 → 任务授权(策略)→ params 合 Schema → 执行
  (宿主侧)→ **输出脱敏**(secret 模式 + 结构化移除)→ 返回;
- **永不返回原始凭证**;错误码:`BROKER_OP_UNKNOWN /
  BROKER_NOT_AUTHORIZED / BROKER_PARAMS_INVALID / BROKER_RATE_LIMITED`;
- 每次 op 追加审计(op_id、task、digest、结果;无任何密钥内容);
- **BLOCKED**:一切需要外部凭证的 op(模型 API、远端 git 凭据、云服务)
  在 DEC-002 批准前不存在于注册表 —— 注册表为空即结构性关闭。

---

## C-06(S1-006)GateRecord 生命周期

- 创建:仅 GateEngine 在**真实执行器运行后**创建;`executor_version`
  与 `evidence_digest` 必填;禁止以"应然"代替执行结果;
- 绑定:每条绑定 (candidate_sha, base_sha, pr_head_sha,
  policy_version, executor_version);
- 失效:按架构 §4.5 漂移矩阵写 `invalidated_at/invalidation_reason`,
  并发失效事件;失效记录**不删除**(append-only 语义);
- 一致性:G0–G4 由确定性执行器产生;G3 由判官会话产生但**结果枚举与
  超时语义同 G0**(escalate 非通过);G5 不产生 GateRecord,产生
  ApprovalRecord(C-07)。

---

## C-07(S1-007)G5 审批契约

- `result ∈ {approve, reject, escalate}`;`issuer.type`:human / judge /
  policy_auto;
- **judge 的 approve 永远只是建议**:合并谓词要求的 approve 必须满足
  `issuer.type == "human"`(试点期;且高风险域任何时候都必须 human);
- 权限核验:审批时点按 `authority_ref.policy_version` 校验该 identity
  具"合并批准"权限;无 → `APPROVAL_AUTHORITY` 拒绝;
- **自批禁止**:审批人不得是候选提交的作者;BreakGlass 事后核验不得由
  执行人通过 → `APPROVAL_SELF_FORBIDDEN`;
- 有效期:`valid_until` 默认 = issued_at + 72h(策略参数);过期 →
  `APPROVAL_EXPIRED`;撤销写 `revoked_at/revoke_reason`(可由审批人或
  更高权限发起)→ `APPROVAL_REVOKED`;
- 绑定四元组任一变化 → 自动失效(§4.5);试点期免审记录无效
  (policy_auto 在试点期不存在于任何合并路径)。

---

## C-08(S1-008)Lease / Workspace 契约

LeaseState:`issued → active → (renewal_pending → active)* → revoked →
termination_pending → terminated → evidence_quarantined →
successor_issued`。

- generation 单调递增,禁止复用;签发/续租/吊销/接管全部经
  commit_transition;
- 心跳:默认间隔 30s,TTL 120s(策略参数);连续 2 次缺失 →
  `revoked`(reason=heartbeat_timeout);
- **接管五步(规范顺序,不得跳步)**:① 吊销(gen++)② 终止 namespace
  ③ 确认终止(namespace 语义;无法确认 → 任务 `recovery_required` 冻结
  升人,**不得签发新租约**)④ 未提交变更隔离保存为只读证据束
  (diff 快照 + untracked 清单 + 环境指纹)⑤ 签发新租约 + 新 worktree
  (同 base_commit;前任分支与证据束只读附带);
- 工作区冻结:`freeze_status = quarantined` 后拒绝一切写;未知归属数据
  **不删除**;证据束保留策略:试点期永久保留(存储上限入 S2 预算)。

---

## C-09(S1-009)VCS 契约

操作与唯一授权方:

| 操作 | 授权方 | 语义 |
|------|--------|------|
| create_branch(task) | CP | 仅 `task/<task_id>`,基于冻结 base_commit |
| register_push | VCSAdapter(受控 push 路径) | 逐提交生成 CommitRecord;lease_generation 由控制面填写;trailer 仅交叉核对,不一致 → 完整性违规告警并拒绝 |
| build_candidate(pr) | 合并队列服务 | 产出 MergeCandidate(rebase onto 最新基线 + 队列前序) |
| queue_enqueue / position | 合并队列服务 | 串行;不语义重排 |
| merge(candidate) | **仅合并队列服务** | 先求值 §4.4 谓词;谓词含 `server_protection_status == enabled_and_trusted` |
| revert(merge_id) | CP(授权补偿) | 独立幂等键 + 风险审批;非历史回滚 |
| report_status_check | 可信 CI/App 身份 | 其余身份产生检查一律不采信 |

拒绝码:`COMMIT_NO_RECORD / COMMIT_STALE_GENERATION / CANDIDATE_STALE /
REJECT_NOT_QUEUED / SERVER_PROTECTION_UNKNOWN`。
**当前事实**:分支保护与检查身份读取 BLOCKED、rulesets 为空(roadmap
§26.2)→ `server_protection_status = unknown` → **真实合并在服务端
保护配置完成并被核验前一律拒绝**(fail-closed);dry-run 合并预览不受
此限(不写任何引用)。

---

## C-10(S1-010)EventStore DDL / API

DDL(SQLite,WAL):

```sql
CREATE TABLE objects(object_type TEXT, object_id TEXT, version INTEGER,
  state_json TEXT, updated_at TEXT, PRIMARY KEY(object_type, object_id));
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT UNIQUE, trace_id TEXT, type TEXT, payload_json TEXT,
  prev_hash TEXT, hash TEXT, created_at TEXT);
CREATE TABLE idempotency(idempotency_key TEXT PRIMARY KEY,
  request_digest TEXT, first_result_json TEXT, created_at TEXT);
CREATE TABLE outbox(effect_id TEXT PRIMARY KEY, idempotency_key TEXT UNIQUE,
  request_digest TEXT, state TEXT, attempts INTEGER, next_action_at TEXT,
  payload_json TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE trace_spans( -- 见 C-12
  trace_id TEXT, span_id TEXT, parent_span_id TEXT, seq INTEGER,
  payload_json TEXT, prev_hash TEXT, span_hash TEXT, created_at TEXT,
  PRIMARY KEY(trace_id, span_id));
CREATE TABLE checkpoints(checkpoint_id TEXT PRIMARY KEY, trace_id TEXT,
  last_seq INTEGER, chain_head TEXT, created_at TEXT);
CREATE TABLE audit_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT,
  actor TEXT, action TEXT, detail_json TEXT, policy_version TEXT);
```

API 语义(规范伪码):

```
commit_transition(expected_version, events[], idempotency_key,
                  request_digest, outbox_effects[]):
  BEGIN IMMEDIATE
  v := SELECT version FROM objects WHERE ...        -- 目标对象
  IF v != expected_version: ROLLBACK; return VERSION_CONFLICT
  row := SELECT ... FROM idempotency WHERE key = idempotency_key
  IF row:
      IF row.request_digest == request_digest:
          ROLLBACK; return {result: row.first_result_json, deduplicated: true}
      ELSE: ROLLBACK; return IDEMPOTENCY_CONFLICT
  INSERT idempotency(key, request_digest, first_result=本轮结果)
  INSERT events(逐条,prev_hash 链接,见 C-12 规范化)
  UPDATE objects(version = v+1, state)
  INSERT outbox_effects(state = "intent")
  COMMIT; return {new_version: v+1}
```

- 崩溃恢复:按 events.seq 重放 + 哈希链校验重建对象状态;outbox 走
  C-11 对账;**存储损坏/事件缺失 → 恢复模式,禁止静默重建后继续合并**;
- 备份:在线备份 API + 恢复演练列入 S3 测试(FLEET-S3-N12 相关);
- 并发:控制面单写者 + WAL;锁冲突按 SQLite busy 语义重试(带上限),
  超限 → `STORE_UNAVAILABLE`(fail-closed)。

---

## C-11(S1-011)Effect 状态机

```
intent → executed → confirmed → reconciled
intent → (执行确定失败) → retry(预算内) → executed ... | manual_disposition
executed →(对账:查得成功)→ confirmed
executed →(对账:查得确定失败)→ retry | manual_disposition
executed →(对账:查不到/不确定)→ manual_disposition + S1 告警
```

进入/退出条件:

| 迁移 | 条件 |
|------|------|
| intent→executed | 目标系统返回成功响应(留 target_ref) |
| executed→confirmed | 执行后本地确认,或对账确认成功 |
| confirmed→reconciled | 定期对账任务核对目标侧状态一致 |
| executed→retry | 对账**查得确定失败** 且 attempts < 预算;**复用同一幂等键**(目标幂等时);capability=unknown 按 non_idempotent:先查后发,查不到不发 |
| 任意失败路径→manual_disposition | 不确定 / 预算耗尽;人工处置写入追加式证据后可终结 |

铁律:`executed` 未确认时发生崩溃/中断 → **对账优先,禁止盲目重发**;
`confirmed` 的效果对普通重放免疫;本地事务只保证本地原子性,外部操作
与 SQLite 不共同原子——本状态机即该边界的唯一处置协议。

---

## C-12(S1-012)Trace / 规范化 / 哈希链

- 强制字段 = 架构 §14.1(= C-01 TraceSpan 各字段 + payload_class +
  classification{rule_version, decision, reason_code});禁止记录原始
  凭证与不必要 D3 内容;
- **规范化**:UTF-8 JSON;字段按本 Schema 声明序;无附加字段;整数
  保持整数;规范化序列化算法冻结为"紧凑 JSON、键序 = schema 序";
- **链**:trace 内首 span `prev_hash = SHA256(trace_id)`;此后
  `span_hash = SHA256(canonical(span) + prev_hash)`;`seq` 从 1 单调
  递增;
- **检查点**:每 64 span 或每状态迁移批次写 Checkpoint 入锚点存储;
- **锚点存储**:SQLite `checkpoints` 表(控制面独占写)+ 定期只读导出
  副本(独立目录,文件系统只读权限);签名锚点/外部时钟 = TBD(不阻塞
  本契约,启用前依赖导出副本);
- **验证作业**:全链重放;失败分类与告警码:`TRACE_CHAIN_BROKEN(删除) /
  TRACE_CHAIN_REORDERED / TRACE_CHAIN_DUP_SEQ / TRACE_CHAIN_TRUNCATED`;
  校验失败的 trace,其承载的 GateRecord/Approval 引用**自动失效**,
  依赖它的合并资格即不成立;
- 访问:追加仅控制面;读 = 人/审计角色;保留期默认 180 天(策略参数,
  冻结于批准时)。

---

## C-13(S1-013)数据分类契约

- 标签对象:`{classification: D1|D2|D3, source: tag|derived|
  default_unknown, confirmed_by?, basis?, confirmed_at?}`;
- 传播规则(规范,= 架构 §2.4):派生 = max(来源);工具返回 =
  max(工具来源, 上下文);`default_unknown` → 允许本机处理、禁止外发;
- 降级记录:`{downgrade_id, object_ref, from, to, approver, basis,
  scope, valid_until, approval_id}`;无 approval_id 的降级无效;
- 供应商矩阵条目:`{provider, allowed_classes ⊆ {D1,D2}, purpose,
  region_constraints, models[], valid_until, approver, approval_id}`;
  **当前为空(DEC-002)**;
- 出口判定记录(入 Trace):`{payload_class, classification_rule_version,
  provider, decision: allow|deny, reason_code}`;reason_code ∈
  `D3_MIXED / LABEL_UNKNOWN / PROVIDER_NOT_APPROVED / PROVIDER_EXPIRED /
  DOWNGRADE_INVALID`。

---

## C-14(S1-014)错误与超时契约

错误对象:`{code, retryable, escalate, detail?, policy_version,
trace_id}`。稳定错误码目录(新增 = minor 版本;禁改既有码语义):

| 类 | 码 | retryable |
|----|----|-----------|
| 权限 | PERM_ROLE / PERM_RESOURCE / PERM_ENV / PERM_EXPIRED / PERM_CONDITION | 否(改策略/环境后重试) |
| 执行 | EXEC_TOOL_UNKNOWN / EXEC_ARGS_INVALID / EXEC_FENCE_STALE | 否 |
| 执行 | EXEC_TIMEOUT / EXEC_LIMIT_EXCEEDED | 是(预算内) |
| 闸门 | GATE_MISSING / GATE_FAILED / GATE_ESCALATED / GATE_STALE_RECORD | GATE_FAILED 是(预算内);其余否 |
| 审批 | APPROVAL_MISSING / APPROVAL_EXPIRED / APPROVAL_REVOKED / APPROVAL_AUTHORITY / APPROVAL_SELF_FORBIDDEN | 否 |
| 候选 | CANDIDATE_STALE / CANDIDATE_MISMATCH | 否(重建候选) |
| 提交 | COMMIT_NO_RECORD / COMMIT_STALE_GENERATION | 否 |
| 存储 | IDEMPOTENCY_CONFLICT / VERSION_CONFLICT | 否(调用方重读状态) |
| 可用 | STORE_UNAVAILABLE / POLICY_UNAVAILABLE / EXECUTOR_UNAVAILABLE | 是(退避);**期间 fail-closed,不合并** |
| 数据 | DATA_EGRESS_DENIED(+ reason_code) | 否 |
| 租约 | LEASE_REVOKED / LEASE_UNCONFIRMED | 否(接管流程) |
| 追溯 | TRACE_CHAIN_INVALID | 否(证据失效) |

超时铁律:**一切闸门/执行/Broker/审批操作都有超时;超时 → 拒绝或
escalate,任何路径不得默认通过**。调用方责任:透传稳定码 + trace_id,
禁止吞错或降级为成功。

---

## C-15(S1-015)负向测试规格(N1–N12)

**状态声明:以下为规格,未实现、未执行;实现与执行属 S2/S3。**
每条含:设置 / 动作 / 期望(错误码或状态)/ 类型。类型:UT=单元,
IT=集成,FI=故障注入,RA=竞态。

| 测试 ID | 不变量 | 设置 | 动作 | 期望 | 类型 |
|---------|--------|------|------|------|------|
| FLEET-S3-N01 | N1 | 服务端保护启用记录 | 人/Worker/Lead/Judge 直推主干;队列外调 merge | 服务端拒绝;REJECT_NOT_QUEUED | IT |
| FLEET-S3-N02 | N2 | 候选缺任一 GateRecord | merge_allowed 求值 | GATE_MISSING 拒绝 | UT |
| FLEET-S3-N03 | N2 | G3 result=reject/escalate/error 或超时 | 求值 | 不构成通过;escalate → 人审 | UT |
| FLEET-S3-N04 | N2/N7 | ApprovalRecord 缺失/过期/撤销/审批人无权/自批 | 求值 | APPROVAL_* 拒绝 | UT |
| FLEET-S3-N05 | N3 | base 前进/队列前序变化后用旧证据 | 求值 | CANDIDATE_STALE;记录已失效 | UT+RA |
| FLEET-S3-N06 | N4 | 旧 generation 的 ExecSpec | Sandbox exec | EXEC_FENCE_STALE | UT |
| FLEET-S3-N07 | N4 | namespace 内 spawn 孤儿后 kill init | 进程清点 | 全树终止;旧代次 push → COMMIT_STALE_GENERATION | FI+IT |
| FLEET-S3-N08 | N4 | 两 Worker 写同一 workspace | 第二个获租约 | 单持租者不变式:拒绝 | RA |
| FLEET-S3-N09 | N5 | 扫描 Worker 环境/文件/参数/Broker 输出 | 模式 + 结构检查 | 零原始凭证 | IT |
| FLEET-S3-N10 | N6 | T-D1…T-D6(§2.4 六用例) | 出口门禁 | DATA_EGRESS_DENIED(+reason_code) | UT |
| FLEET-S3-N11 | N9 | 同键同摘要 / 同键异摘要 | commit_transition | 前者返回原结果+deduplicated;后者 IDEMPOTENCY_CONFLICT | UT |
| FLEET-S3-N12 | N7 | commit_transition 每个提交点注入崩溃(SIGKILL) | 重放恢复 | objects/events/idempotency/outbox 一致 | FI |
| FLEET-S3-N13 | N8 | executed 后、confirmed 前崩溃 | 恢复 | 对账优先;不盲目重发 | FI |
| FLEET-S3-N14 | N8 | 同一 outbox 记录重复投递 | 投递 | 目标幂等或人工处置;无未受控重复 | IT |
| FLEET-S3-N15 | N10 | 篡改/删除/重排/截断/重复序号 span | 验证作业 | 对应 TRACE_CHAIN_* 告警;依赖证据失效 | UT |
| FLEET-S3-N16 | N11 | FastLane 绕谓词;BreakGlass 过期/无理由/自审 | 求值 | 拒绝 + 告警 + 审计 | UT |
| FLEET-S3-N17 | — | 命令超时/超内存/超输出 | exec | 受控终止;EXEC_* 失败记录;无放行 | IT |
| FLEET-S3-N18 | N12 | EventStore/策略/执行器不可用 | 求值 | fail-closed 拒绝;STORE_UNAVAILABLE 等 | FI |
| FLEET-S3-N19 | N7(竞态) | 两路并发 commit_transition 同版本 | 并发 | 一胜一 VERSION_CONFLICT;状态一致 | RA |
| FLEET-S3-N20 | N3(竞态) | 审批到期瞬间提交合并 / 候选重建瞬间合并 | 并发 | 过期/陈旧者拒绝 | RA |
| FLEET-S3-N21 | N6(竞态) | 降级批准与外发判定并发 | 并发 | 判定按当时快照,无一Dir可穿越 | RA |

覆盖核对:N1→N01;N2→N02/03/04;N3→N05/N20;N4→N06/07/08;N5→N09;
N6→N10/N21;N7→N12/N19;N8→N13/14;N9→N11;N10→N15;N11→N16;
N12→N18。**N1–N12 每条至少一个拒绝路径已定义;关键转换含竞态与故障
用例(N07/N12/N13/N19/N20/N21)。**

---

## S1 退出条件核对(roadmap §7)

- [x] 所有必需 Schema 与状态机带版本号(本文件 v1.0.0-rc1;对象
  schema_version=fleet.obj.v1 / exec.v1 / trace.v1);
- [x] N1–N12 每条有契约级负向测试定义(C-15);
- [ ] 独立评审确认契约内部一致(**待执行**——建议交 CODEX 交叉审);
- [ ] 用户批准契约冻结(批准时本文件升 v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(供应商矩阵空 → 外发全关;
  server_protection unknown → 真实合并全拒;WSL 探测未做 → 执行层
  仅 dry-run)。
