# S2-P2 执行报告 —— Task Controller + Lease Manager(2026-10-26)

- 轨道:**S2-P2**(并行轨道登记表 §6:本会话 2026-10-26 `claimed` 行认领;
  开工即认领生效,本报告/提交自标识 S2-P2)
- 工作树:`/home/hj/projects/rka-fleet-p2`(分支 `fleet/s2-p2`,基于
  2473307;独立 worktree 隔离,登记表 §1.1 建议)
- 状态:实现与测试完成;一笔提交于 `fleet/s2-p2`,未推送
- Python 运行时:主仓绝对路径
  `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`(3.14.4)

## 1. 统一前提核验(①–④,只读核验,全部通过)

| # | 前提 | 核验结果 |
|---|------|---------|
| ① | `docs/design/dev-fleet-orchestration-contracts-v1.0.0.md` 存在 | ✓(1284 行,含 v1.0.1 映射补注与 v1.1.0 预算四码) |
| ② | 路线图 §25 指针指向 v1.0.0,且 §34 后记录含 DEC-101 裁决 | ✓(§25「v1.0.0 正式版」;§35/§37 S1 收口与批准记录;契约 C-02 DEC-101 登记块「已裁决 A」) |
| ③ | DEC-003 已冻结 | ✓(路线图 §35;登记表 §6 2026-10-26 `dec003-frozen` 行) |
| ④ | 登记表 §6 已认领本包 | ✓(本会话 `claimed` 行,轨道 ID S2-P2;§1.1 P2=ready,依赖 P1 已入库) |

## 2. 所有权与产出物(未越界)

写:`packages/fleet_control/fleet_control/task_controller.py`(新)、
`lease_manager.py`(新)、`tests/test_task_controller.py`(新)、
`tests/test_lease_manager.py`(新)、`tests/p2_fixture.py`(新,本包共享
合成夹具;tests/ 目录属本包所有权列)。
落档(§0 规则 8 与认领行授权的共享追加路径):本报告、登记表 §6 释放行、
路线图尾部新章节 §39。
未触碰:`event_store.py`(P1)、`policy_engine.py`/`budget_manager.py`
(P3)、`packages/fleet_control/fleet_control/__init__.py`(包级文件不属本
包所有权列,见 §6 遗留项)、禁入区全部文件、用户记忆文件。检索/业务代码
零改动;worktree 内按环境约定仅跑 fleet_control 套件。

## 3. 实现摘要(全部对照冻结契约)

### 3.1 TaskController(§C-01 Task Schema + §C-02 + §C-14)

- **全转换表逐行实现**:冻结表转录为 23 个行对象(R01–R23,含三个
  「任意」泛化行与 blocked 双向),专行优先、首中即断,每个 (from,to)
  对恰映射一行;`resolve_row` 对自迁移与终态出边恒为 None(25 个专行
  对 + 52 个泛行净新增 = 77 合法对,测试以独立转写的期望表核对)。
- **状态迁移定义(P2-4)**:state_transition 仅表 state 属性变更——新
  快照由控制器自存快照拷贝构造,调用方无法借迁移夹带字段变更;
  非 state 字段变更不进本模块(租约侧心跳为纯 object_changed)。
- **expected_version 乐观并发**:原样透传 commit_transition;写者视图
  落后时 VERSION_CONFLICT 先于一切请求校验返回(并发输家拿到并发裁
  决,而非证据细节);当前版本下声明 from_state 与实际不符 →
  TASK_STATE_MISMATCH。
- **证据校验(逐行)**:行证据按「证据」列逐行校验;跨对象记录
  (GateRecord 五门绑定、ApprovalRecord 绑定四元组+人审+时效+撤销、
  MergeCandidate active、CommitRecord 代次、Merge post_verify)一律
  从店内核对,不信任调用方自报。
- **前置条件**:WIP 上限(构造显式必填,fail-closed)、路径所有权互斥
  (活跃任务 allowed_paths 前缀重叠检测)、可签租(工作区存在/未冻结/
  无租约)、租约 active 且代次当前且持有人=派工会话。
- **超时/重试列**:running→submitted 按 max_wall_ms 以 running 进入
  事件时间戳计量,超限 BUDGET_EXHAUSTED/WALL_MS;validating→running
  重试按事件流计数,尽 max_attempts 即拒 BUDGET_EXHAUSTED/ATTEMPTS
  (路线图 §8 不为完成率无限重试;尽→failed 走任意→failed 行);
  awaiting_approval 过期由 CP 回退 validating(超时列),撤销由人
  (P2-9)。completed 严格前置六条件逐条核(谓词全过/post_verify
  green/commit_present/无未对账 revert Effect/无全局冻结/无未决
  recovery);PV 矩阵四行非 green/true → 只允许 R13 进
  recovery_required,unknown → POST_VERIFY_INCONCLUSIVE(escalate+
  freeze);recovery_required→failed 专用转换核对 revert Effect
  reconciled ∧ 主干核验存在 ∧ 恢复闸门四要素。
- **需人列**:H 行强制 actor=human;CP 发起行按各自语义携带人要素
  (quarantined 出口=人、隔离=human_decision、S0 告警、收件箱批准、
  running 取消需 H、审批撤销者=人);validating→escalated 的需人语义
  = 目的态即人审闸(GATE_MISSING 映射补注允许 CP 自动升级,不在此处
  阻塞)。
- **错误码**:C-14 已编目码原样使用(GATE_MISSING/GATE_STALE_RECORD/
  APPROVAL_MISSING·EXPIRED·REVOKED·AUTHORITY/COMMIT_NO_RECORD/
  COMMIT_STALE_GENERATION/BUDGET_EXHAUSTED/POST_VERIFY_INCONCLUSIVE/
  MERGE_FROZEN/VERSION_CONFLICT/IDEMPOTENCY_CONFLICT/STORE_UNAVAILABLE,
  retryable/escalate/freeze 标志逐码对表);任务侧 C-14 未编目拒绝用
  稳定模块本地码 TASK_TRANSITION_ILLEGAL / TASK_STATE_MISMATCH /
  TASK_INITIATOR_INVALID / TASK_EVIDENCE_MISSING / TASK_EVIDENCE_INVALID
  / TASK_PRECONDITION_FAILED(detail.subcode:WIP_FULL/
  OWNERSHIP_CONFLICT/LEASE_NOT_ISSUABLE/LEASE_NOT_ACTIVE/
  LEASE_NOT_CURRENT/WORKSPACE_MISSING/WORKSPACE_QUARANTINED/
  GLOBAL_FREEZE/PV_NOT_COMPLETED_ELIGIBLE/PV_NOT_RECOVERY_ELIGIBLE/
  RECOVERY_PENDING/EFFECTS_UNRECONCILED/APPROVAL_NOT_EXPIRED/
  APPROVAL_NOT_REVOKED/APPROVAL_NOT_BOUND,event_store 切片先例)。
- **审计**:拒绝改动零状态,辅助 append-only 审计(task_audit,
  UPDATE/DELETE 触发器 ABORT)逐次落账,审计失败即 STORE_UNAVAILABLE、
  结果不予返回;接受的迁移以哈希链事件自身为审计(actor/from/to/全
  快照)。幂等:键控迁移在控制器层先查幂等表(N11 次序),同键同
  摘要返回原结果、异摘要 IDEMPOTENCY_CONFLICT,再由存储层原子兜底。

### 3.2 LeaseManager(§C-01 Lease Schema + §C-08 + §C-14)

- **8 态机**:issued→active(激活)、active↔renewal_pending(心跳缺
  失/补发)、{issued,active,renewal_pending}→revoked(吊销)、
  revoked→termination_pending→terminated(接管②③)、terminated→
  evidence_quarantined(④)、⑤ 原子双迁移 evidence_quarantined→
  successor_issued→issued(generation+1 新租约)。全部经
  commit_transition(状态迁移全经 commit_transition)。
- **对象模型(P1 身份约束)**:event_store 的 `_IDENTITY_FIELD` 将
  Lease 身份钉在 workspace_id——每 workspace 恰一个 Lease 对象,
  generation 在对象内随版本单调推进(1→2→3…,事件链全程可审计,
  结构性禁复用);重建/复用同一 generation 连对象都寻址不到。
- **generation 单调禁复用**:签发仅在无对象时创建 generation=1;此后
  generation 只随接管第⑤步 +1;单持租者(N08)+ 接管进行中一律
  PERM_RESOURCE(v1.0.1 C-14 映射),并发双签发败者同码(创建竞态
  结构性兜底)。
- **心跳/TTL**:默认 30s/120s(构造可调);active 心跳 = 纯
  object_changed 续期(P2-4);watchdog 以 last_hb=expires_at−ttl 推
  连续缺失:缺 1 个周期 → renewal_pending,连续缺 2 个周期或硬 TTL
  到期 → revoked(LEASE_REVOKED,revoked_reason 记
  heartbeat_missed_2/ttl_expired)。
- **接管五步顺序强制(不可跳步)**:每完成一步恰为一个租约状态,状态
  即步骤台账——① 吊销(仍活/已签发态→revoked)② 终止 namespace
  (supervisor 先真实 terminate,后置状态,失败留 revoked 可续跑)③
  确认终止(确认成功→terminated;**无法确认 → LEASE_UNCONFIRMED**,
  任务强制 running→recovery_required,写入持久停机标记,该 generation
  的自动接管永久中止、任何后继签发被拒,升人处置)④ 未提交变更隔离
  为只读证据束 {git_diff_snapshot, untracked_files,
  environment_fingerprint}(形状校验+sha256 摘要入辅助存储,重复采集
  摘要不符 → LEASE_EVIDENCE_CONFLICT;束缺失时 ⑤ 拒绝)⑤ 单事务原子
  双迁移:前任记 successor_issued、同对象续为 generation+1 的新租约
  (拆分提交会留下「已让位却无后继」或恢复重发,故必须原子)。部分
  完成的接管按状态续跑,已做步骤不重跑、剩余步骤不可跳。
- **错误路径**:LEASE_REVOKED/LEASE_UNCONFIRMED(C-14:retryable=否、
  escalate=否)、PERM_RESOURCE(N08/持有人不符/工作区冻结「拒一切
  写」/WORKSPACE_QUARANTINED)、EXECUTOR_UNAVAILABLE(supervisor/
  collector 缺失或失败,retryable+freeze)、STORE_UNAVAILABLE、模块
  本地 LEASE_STATE_INVALID / LEASE_INPUT_INVALID / LEASE_TAKEOVER_
  INVALID / LEASE_EVIDENCE_CONFLICT。
- **审计**:拒绝逐次入辅助 append-only lease_audit(N08「两次判定入
  审计」),审计失败即 STORE_UNAVAILABLE;接受动作以哈希链事件为审计。
- 边界(明示,无伪装):namespace 终止/确认与证据采集为注入接口
  (真实实现属 P4 执行层与 T4 探测,N07 FI 腿的进程清点在 S3);
  新 worktree 物体创建属 P4 WorkspaceManager,本包完成租约侧并保留
  前任分支与证据束只读引用;接管停机标记在辅助审计存储(P6 对账
  范围,见 §5③)。

## 4. DoD 证据

### 4.1 全转换表逐行测试(含全部非法转换拒绝)

`test_task_controller.py`:

- `TableShapeTest`:23 行在契约顺序;**独立转写期望表**(ROADS + 任意
  行全展开)与代码解析集合逐对相等,77 合法对;自迁移/终态出边恒拒。
- `TableHappyPathTest.test_every_table_row_accepts_its_contract_evidence`:
  23 行 × 各目标逐行以契约证据通过(R16 completed 出口以 red→恢复→
  green merge 链构造);每次断言落点行号、状态、版本。
- `IllegalTransitionTest.test_every_non_table_pair_is_rejected`:
  16 态全驱动,**179 个非法 (from,to) 对全部拒绝**,逐对断言
  TASK_TRANSITION_ILLEGAL;另有声明态不符(TASK_STATE_MISMATCH)、
  未知态拒绝。
- `InitiatorTest`:各行发起者词表外 actor 拒绝(TASK_INITIATOR_INVALID
  7 行采样)+ running 取消需 H 的行内特判。

### 4.2 接管顺序与不可跳步测试

`test_lease_manager.py::TakeoverTest`:

- 五步一次全程:steps=[1,2,3,4,5],supervisor 调用序恰为
  terminate→confirm 各一次,终态 issued/gen2/新持有人,证据束带摘要
  入库(`test_five_steps_run_in_order_and_land_on_successor`)。
- 不可跳步/可续跑:②失败留 revoked,恢复续跑仅执行 [2,3,4,5]
  (`test_step2_failure_leaves_revoked_and_resumable`);⑤ 在④产物
  (证据束)缺失时拒绝(`test_step5_refused_without_step4_bundle`);
  状态即台账,直接签发被 PERM_RESOURCE 挡
  (`test_direct_issue_never_bypasses_the_takeover_machine`)。
- ③无法确认:LEASE_UNCONFIRMED + 任务强制 recovery_required + 借
  recovery_required 出口之外路径(如 cancel_requested)时任务侧失败
  入审计且租约侧 LEASE_UNCONFIRMED 照常成立 + 停机标记使后续接管
  (即便 supervisor 恢复)永久 LEASE_UNCONFIRMED/TAKEOVER_HALTED、
  直接签发被拒(三条)。

### 4.3 LEASE_* 错误路径

- LEASE_REVOKED:revoked 后心跳拒绝(`test_heartbeat_error_paths`);
  watchdog 连续 2 缺/硬 TTL 双路径撤销(3 条)。
- LEASE_UNCONFIRMED:③失败 + 停机后续跑拒绝(2 条)。
- PERM_RESOURCE 族:第二租约请求(N08)、持有人不符、工作区缺失/
  冻结、接管中签发、并发双签发败者(6 条)。
- EXECUTOR_UNAVAILABLE:supervisor 缺失/失败、collector 失败(3 条,
  retryable+freeze 断言)。
- STORE_UNAVAILABLE:审计存储故障即整体失败关闭
  (`test_rejection_audit_is_append_only_and_fail_closed`)。
- 事件级 fencing:同版本双写一胜一 VERSION_CONFLICT(3 条,含
  120 轮×双方向栅栏交错的 N08 RA 腿)。

### 4.4 I 态证据(不变量 D/C → I:本切片范围内已实现并有负向测试)

| 不变量 | 本包实现 | 证据(测试) |
|--------|---------|--------------|
| **N4 租约 fencing** | generation 单调禁复用(对象身份+接管推进);提交代次不当前拒;事件级版本 fencing | `GenerationTest`(1→2→3 单调无复用、绕行签发被拒)、`COMMIT_STALE_GENERATION` 拒绝(task 套件)、lease VERSION_CONFLICT 双写测试;N06 形状:接管事件流恰含 revoked(gen1)+issued(gen2) 合法事件组(`test_takeover_event_stream_matches_the_n06_setup_shape`,EXEC_FENCE_STALE 执行入口属 P4) |
| **N7 状态转换原子** | 一切迁移经 P1 commit_transition(单事务/哈希链);接管⑤原子双迁移 | fleet 套件 182/182(含 P1 N11/N12/N19/N25 权威测试);任务侧并发一胜一 VERSION_CONFLICT;全程历史 `verify_integrity` 通过 |
| **N9 幂等键一致** | 控制器层幂等预查 + 存储层原子兜底 | 同键同摘要返回原结果、同键异摘要 IDEMPOTENCY_CONFLICT |
| **N12 失败关闭** | STORE 不可用/审计失败绝不放行 | 两模块 STORE_UNAVAILABLE(fail-closed 断言 retryable+freeze);审计表损坏 → 拒绝结果不返回 |

注:I 态限定于本切片状态机与签发/接管函数范围;N06 的 EXEC_FENCE_STALE
执行入口、N07 的真实 namespace 清点(FI,T4 前置)与端到端注入属
S3/P4 范围,C 态声明不变。

### 4.5 测试结果

```
$ .venv/bin/python -m unittest packages.fleet_control.tests.test_event_store \
    packages.fleet_control.tests.test_negative_subset_c10_c12 \
    packages.fleet_control.tests.test_contract_n11_idempotency \
    packages.fleet_control.tests.test_contract_n12_crash_injection \
    packages.fleet_control.tests.test_contract_n19_concurrency \
    packages.fleet_control.tests.test_contract_n25_single_aggregate \
    packages.fleet_control.tests.test_policy_engine \
    packages.fleet_control.tests.test_budget_manager \
    packages.fleet_control.tests.test_task_controller \
    packages.fleet_control.tests.test_lease_manager
Ran 182 tests in 3.7s   OK
```

新增 65 条(task 36 + lease 29);既有 117 条(P1 65 + P3 52)全绿,
无回归。按登记表 worktree 环境约定,fleet worktree 仅跑 fleet_control
套件;本包对检索/业务代码零改动,主仓不受影响。

## 5. 契约矛盾与待决登记

未发现契约内部矛盾;未新增 §C-14 主码(C-14 已编目码按表使用;任务侧/
租约侧本地码沿 event_store 切片先例,均不以「新主码」自居,如需升正
式码请 T1/业务负责人裁定)。实现取舍(非矛盾,提请 T1/主线知悉):

1. **租约 8 态转移表**:§C-08 只给状态集与五步语义,未冻结显式转移
   表;本包按 §3.2 所列边实现并在 docstring 登记(issued↔active/
   renewal_pending、三活态→revoked、②③链、④、⑤双迁移),请 T1 复核。
2. **耦合字段解释**:撤销迁移携带 revoked_reason、续期迁移携带
   expires_at——按「迁移自身的因果字段」允许随 state_transition 落
   快照;无关字段编辑仍走 object_changed(P2-4)。
3. **双辅助存储(承 P3 §5① 遗留,扩点)**:本包再加 task_aux/
   lease_aux 两个 SQLite(派工记录、两份 append-only 审计、证据束、
   停机标记)——均非事件溯源投影;接管停机标记目前仅存辅助库,P6
   对账/重放范围内需归一裁决(归入事件流或以存储层快照承载)。
4. **attempts 计量**:validating→running 重试计数从事件流推导
   (非 BudgetManager 实例内存),与 v1.1.0「attempts 经
   begin_attempt 消耗」的接线的归属(本包 vs 预算管理器)请主线裁决。
5. **MergeCandidate 无审批引用字段**:绑定四元组相等即审批关联
   (C-07 语义),evidence.approval_id 仅可收窄、不可放宽。
6. **接管停机后的出口**:停机标记使该 generation 自动接管永久中止,
   出口仅为人审恢复流(recovery_required 出口行);「人工确认后重新
   允许接管」如需支持,请业务负责人明示。

## 6. 环境注记与遗留项

- `packages/fleet_control/fleet_control/__init__.py` docstring 仍写
  三模块现状;该文件不属 S2-P2 所有权列,未改动,提请主线会话更新为
  五模块(event_store/policy_engine/budget_manager/task_controller/
  lease_manager)。
- 派工所有权互斥按「活跃任务 allowed_paths 前缀重叠」实现(架构 §2.3
  所有权注册表的切片近似);全局冻结经构造注入 `freeze_provider`
  (真实冻结管理属 P5/MC 范围)。
- 登记表 §6 的本包 claimed/released 两行同时存在于主仓工作树(未提
  交,沿 T2–T5 先例待主线收账)与本分支提交(权威副本);合并时以
  分支为准、弃主仓未提交重复行即可。

## 7. 提交

- 分支 `fleet/s2-p2` 一笔提交(代码 2 文件 + 测试 3 文件 + 本报告 +
  登记表 §6 认领/释放两行 + 路线图 §39);未推送(按舰队纪律)。
- 本包至此 released。
