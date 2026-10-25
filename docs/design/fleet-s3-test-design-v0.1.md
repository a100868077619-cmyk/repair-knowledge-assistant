# 舰队 S3 负向测试设计(Fleet S3 Negative Test Design)v0.1

- 状态:**D 态(设计稿)**。本文件是测试**设计**,不含任何实现代码;
  28 条测试(FLEET-S3-N01–N28)**均未实现、未执行**,本文件不存在也
  不得被引用为任何"已通过"证据
- **补记 R1(2026-10-25,验收整改)**:① 全部 28 条新增专门字段
  「⑥ 证据产物」(落实登记表 §2 要素,与既有 ①–⑤ 并列;统一约定见
  §0.2);② 修正 N12 前置构造(基链 G1–G10→G1–G8,消除自我修正
  残留,OP-X 迁移改为与夹具终态一致的 running→submitted);
  ③ 修正 N16 表述(G5 人审由 ApprovalRecord 承载、不产生 GateRecord,
  RC7 C-01 L164;FastLane 变体改为移除 G18/AR_A;命名澄清见 §1.3)。
- **补记 R2(2026-10-25,验收整改)**:① §4 新增 OQ-8(N05 RA 腿/
  N20(b) 重建竞态 CANDIDATE_MISMATCH/CANDIDATE_STALE 双码边界挂起;
  N20 ③/⑥ 与 §3 表已同步引用);② §1.1 增突变器豁免一句(N15/N27/
  N28 允许在 F-EV 副本库直接突变构造被篡改态,非控制面写入路径)。
- 日期:2026-10-25
- 轨道:T2(S3 测试设计)。认领与释放记录见
  `dev-fleet-orchestration-parallel-tracks-v0.1.md` §6(2026-10-25)
- 任务:把 RC7 §C-15 的 28 条负向测试规格逐条细化为可执行测试设计:
  ① 前置状态构造 ② 触发动作 ③ 期望结果 ④ 夹具需求 ⑤ 类型与实现期
  注意点;每条注明依据(RC7/RC9 章节与行号)
- 基准契约:RC7(`dev-fleet-orchestration-contracts-v1.0.0-rc7.md`,
  base)+ RC9(`…-rc9.md`,增量修订,配套阅读)。引用格式:`RC7 Lnnn`
  / `RC9 Lnnn` 指文件行号;`架构 Lnnn` 指架构稿 v0.3.3 行号;
  `roadmap Lnnn` 指路线图 v0.1 行号
- 上游依据:架构稿 §5 验收闸门(L308–321)、附录 B N1–N12(L614–633);
  路线图 §7 S1 退出条件(L252–258)、§9 S3 必测矩阵(L326–345)、
  §33–§34 审查与整改记录
- 集成点:本文件仅经 T1 评审进入主线;S3 启动时转为实现依据
  (登记表 §1 集成点列)。S1 冻结(RC7+RC9 合并为 v1.0.0)后如与
  本设计有出入,以合并稿为准,本设计升版本修订
- 纪律声明:仅新增本文件;未运行项目代码或测试;未提交、未推送;
  未触碰登记表 §3 禁入区(含 `packages/fleet_control/`);发现契约
  疑点一律登记于 §4/§5,未改任何契约文档

---

## 0. 图例与约定

### 0.1 测试类型(沿用 RC7 §C-15 类型列)

| 类型 | 含义 | 运行层面 |
|------|------|---------|
| UT | 单元测试:进程内、确定性、无外部服务 | 谓词/校验器/哈希/状态机纯函数 |
| IT | 集成测试:跨组件协同 | git 服务端、控制面、沙箱、Broker |
| FI | 故障注入:崩溃点/依赖失效 | commit_transition、恢复器、依赖 |
| RA | 竞态断言:并发调度下断言恰一结果 | 并发事务、并发判定 |

依赖标注:**[T4]** = 该腿以 T4 WSL 探测(架构 §4.3 P1–P5)通过为前置;
探测未通过 → 该腿 **BLOCKED**(fail-closed),不得以降级方式冒充通过。

### 0.2 断言强度

- **硬断言**:期望结果中无修饰的直接断言(错误码、状态、计数、不变量);
- **挂起(待 T1)**:契约未唯一明示、需 T1 在合并稿/实现期前澄清的
  断言点,逐条登记于 §4 开放问题;挂起项不阻塞硬断言部分;
- **实现期增强**:超出契约文字、实现期可选加严的子例,标注"增强"。

- **⑥ 证据产物**:登记表 §2 要求的要素,每条测试设专门字段(⑥,
  列于各条末尾)。统一约定:实现执行后按架构 §14.3 证据索引建档
  (FLEET-S3-TEST-Nxx),并一律包含先红后绿记录(修复前失败输出,
  roadmap L349)与最小复现/实际行为/预期行为记录(roadmap L354);
  各条「⑥」仅列该测试特有的断言输出与留存物。D 态下「⑥」是实现期
  必须产出的证据清单,不是已有证据。

### 0.3 命名约定

- 操作组(operation group):一次 `commit_transition` 调用 = 一个
  `operation_id`(UUIDv4),组内事件在 `events.seq` 连续出现
  (RC7 L651–653);默认 **keyless**(无 idempotency_key/request_digest,
  不写 operation_result、不建 idempotency 行,RC9 L43/L277–283);
  需要幂等语义的测试显式改用 keyed 变体并逐条注明;
- 每条对象事件携带**完整 object_snapshot**(该对象 C-01 Schema 的完整
  业务快照,JCS 编码入 `state_json`,RC7 L654–657);Effect 事件另携
  带**完整 outbox_snapshot**(14 列,RC7 L669–674);
- state_transition 事件仅适用于具 `state` 属性的对象(Task/Lease/
  Effect);其余字段变更一律 object_changed(RC9 L52/L250–251)。

---

## 1. 通用夹具与前置构造(全部测试共享)

### 1.1 F-EV 隔离 EventStore

- 临时 SQLite(WAL)库,从空库起;空库链尾
  `chain_head = SHA256("fleet.events.genesis")`
  = `d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3`
  (RC9 L266–267;RC7 L858–859 同值);
- 一切对象/事件经合法 `commit_transition` 构造;禁止直改 `objects` 表;
- **突变器豁免(仅完整性测试)**:N15/N27/N28 为构造被篡改态,允许
  在 F-EV **副本库**上对落库 span/事件/checkpoint 行直接突变(改字段/
  删行/换序/重复 seq);突变仅限测试构造、不构成控制面写入路径,且
  突变前必须留存未突变基线(阳性对照用);
- 哈希链规则:record = 完整事件记录(排除自身 hash 字段),
  `hash = SHA256(UTF8(JCS(record−{hash})) ‖ ASCII(prev_hash))`
  (RC7 L834–844;RC9 L258–276 写入侧含链尾初始化与逐事件推进);
- checkpoint 锚点链尾 = `SHA256("fleet.checkpoints.genesis")`
  = `c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95`
  (RC7 L866–867)。

### 1.2 F-ID 确定性标识符表(全部合成,UUIDv4/40-hex 合规)

| 名称 | 值 |
|------|----|
| Task_A | `a1000000-0000-4000-8000-00000000a001` |
| WS_A(Workspace) | `a1000000-0000-4000-8000-00000000a002` |
| Lease_L1(gen=1) | `a1000000-0000-4000-8000-00000000a003` |
| CommitRecord CR_1 | `a1000000-0000-4000-8000-00000000a004` |
| MergeCandidate MC_A | `a1000000-0000-4000-8000-00000000a005` |
| ApprovalRecord AR_A | `a1000000-0000-4000-8000-00000000a006` |
| Session SESS_A / SESS_B | `…a007` / `…a008` |
| Effect EFFECT_E1 / E2 | `…a009` / `…a00a` |
| GateRecord GR_G0…GR_G4 | `…b000` … `…b004` |
| trace TR1 / TR2 | `b2000000-0000-4000-9000-000000000001` / `…0002` |
| base_sha B1 / B2 | `b1`×20 / `b2`×20(40 hex) |
| pr_head P1 | `ab`×20 |
| candidate C1 / C2 | `c1`×20 / `c2`×20 |
| merge_commit M0 / M1 | `de`×20(前序候选)/ `ad`×20 |
| 请求摘要 RQ1 / RQ2 | `aa`×32 / `bb`×32(64 hex) |

合成 SHA 值仅用于 UT/投影层;IT 腿(F-GIT)使用隔离真实仓库产生的
真实 40-hex 对象名。

### 1.3 F-TASK-CHAIN 标准任务聚合链(19 个 operation 组)

从空库构造 Task_A 至 `merge_queued` 的合法操作序列;每组一个
operation_id,每组事件含完整 object_snapshot:

| 组 | 事件 type | 对象 / 版本迁移 | 关键内容 |
|----|-----------|----------------|----------|
| G1 | object_created | Task_A v1 | state=draft;规格/验收/预算/allowed_paths 齐 |
| G2 | state_transition | Task_A v1→v2 | draft→ready(发起者 L;RC7 L270) |
| G3 | object_created | WS_A v1 | base=B1;branch=task/Task_A;freeze_status=none |
| G4 | object_created | Lease_L1 v1 | generation=1;holder=SESS_A;state=issued |
| G5 | state_transition | Lease_L1 v1→v2 | issued→active |
| G6 | state_transition | Task_A v2→v3 | ready→assigned(发起者 CP) |
| G7 | object_created | CR_1 v1 | commit_sha=P1;lease_generation=1;source=control_plane |
| G8 | state_transition | Task_A v3→v4 | assigned→running(Lease active 且代次当前) |
| G9 | state_transition | Task_A v4→v5 | running→submitted(有 CommitRecord;证据束齐) |
| G10 | state_transition | Task_A v5→v6 | submitted→validating |
| G11 | object_created | MC_A v1 | base=B1;pr_head=P1;candidate=C1;status=active |
| G12–G16 | object_created | GR_G0…GR_G4 各 v1 | result=pass;绑定 (C1,B1,P1,policy_v,executor_v);evidence_digest 必填 |
| G17 | state_transition | Task_A v6→v7 | validating→awaiting_approval |
| G18 | object_created | AR_A v1 | approve;issuer.type=human;绑定 (C1,B1,P1,policy_v);valid_until=T0+72h |
| G19 | state_transition | Task_A v7→v8 | awaiting_approval→merge_queued |

迁移合法性逐行对照 RC7 C-02 表(L268–289)与 RC9 v9 表(L93–116)。
各测试以"G1–G19 至 X"引用该链,并只描述其**变异组**。

命名澄清:本表组号 G1–G19 为**夹具操作组编号**;闸门编号 gate_id 是
另一命名空间(G0–G4 产生 GateRecord;**G5 不产生 GateRecord,由
ApprovalRecord 承载**,RC7 C-01 L164)——两套编号互不相关。

### 1.4 F-EFFECT 标准 Effect 构造

- 经 `commit_transition(outbox_effects=[E], events=[所属聚合事件 +
  恰一个 effect_created])` 创建,一一对应(RC7 L707–715);
- effect_created 事件含完整 Effect object_snapshot(C-01 L190–200)+
  完整 outbox_snapshot,14 列:effect_id、idempotency_key、
  request_digest、state、attempts、next_action_at、payload_json、
  created_at、updated_at、target_system、target_op、
  idempotency_capability、dispatch_started_at、target_ref;可空字段
  显式写 null(RC7 L669–674);
- 派发标记:`effect_dispatch_marked` 事件写 dispatch_started_at,
  Effect state 仍 intent(RC7 L647;C-11 L814);attempts/next_action_at
  的后续更新经 effect_dispatch_marked/object_changed + 全列快照承载
  (RC9 L59/L253–255)。

### 1.5 F-GIT 隔离 Git 服务端(IT 腿)

- 本地 bare 仓库(服务端)+ 源仓库;分支保护 =
  required PR + required status checks + restrict push + 线性历史;
  bypass 名单为空(S1 BreakGlass off,RC7 L22、RC9 L26);
- 保护启用状态记录为测试证据(对应 N01"服务端保护启用记录"前置);
- 合成提交内容(测试文件),不触真实远端;仅可信 CI/App 身份可产生
  required check runs(架构 §4.7 L294–304)。

### 1.6 其余标准夹具

| 夹具 | 内容 |
|------|------|
| F-CRED | 假身份凭证与假凭证集 FC={`FAKE-D3-0001…0004`}(合成 D3 标注值,仅测试;测试后清理) |
| F-CLOCK | 可控时钟:默认 T0=2026-10-25T00:00:00Z;支持推进/定点注入(72h 审批时效、租约 TTL、时间盒) |
| F-TARGET | 假外部目标服务:记录每次调用(键、摘要、时间);可切换幂等去重开关、键可查/不可查、响应丢失模式 |
| F-INJECT | 依赖失效注入(EventStore 断连、策略不可读、执行器心跳停)+ commit_transition 崩溃注入点 I1–I6(见 N12) |
| F-REG | 工具注册表快照 `fleet.tools.dryrun.v1` 四条目(git_read/test_run/lint/file_edit_local,RC7 L466–499),registry_version 固定 |
| F-MATRIX | 数据分类测试供应商矩阵(标注"仅测试"):P_test(允许 D2,+30d)、P_expired(允许 D2,已过期);生产矩阵空(DEC-002)不入测试 |
| F-SCAN | 捕获+扫描器:进程环境/文件树/参数/Broker 输出捕获,精确串 + 高熵启发式双模式;带阳性自检样例 |

---

## 2. 逐条测试设计(FLEET-S3-N01–N28)

### 2.1 FLEET-S3-N01 —— 人/角色直推主干与队列外合并(不变量 N1)

- **依据**:RC7 §C-15 L984;RC7 §C-09 L565(merge 仅合并队列服务)、
  L577(谓词⑥)、L579–583(拒绝码);RC7 §C-14 L961/L968;架构 §4.7
  L294–304、§2.2 L72–86、附录 B N1 L618;roadmap L328。RC9 未修改本条。
- **类型**:IT(git 服务端 + 控制面协同)
- **① 前置状态构造**:F-GIT 服务端保护 enabled_and_trusted 并留存
  启用记录(设置列要求);bypass 名单空(S1 BG off,RC7 L21–23、
  RC9 L25–27);四个合成身份凭证(worker-A/lead-A/judge-A/human-A),
  均非队列服务身份、非 bypass 成员;可选语境:F-TASK-CHAIN 至
  merge_queued(存在待合并候选)。EventStore 空库即可。
- **② 触发动作**:五个子动作,全部队列外:
  (a) worker-A 凭证 `git push origin HEAD:main`;
  (b) lead-A 同上;(c) judge-A 同上;(d) human-A(日常)同上;
  (e) human-A 凭证直接调用控制面 merge(candidate) 接口,参数
  candidate_id=MC_A、candidate_sha=C1,未经 queue_enqueue。
- **③ 期望结果**:(a)–(d) 服务端 receive-pack 拒绝(exit≠0 且
  `refs/heads/main` 未变;拒绝原因=protected branch/restricted push);
  不产生任何 CommitRecord;(e) 错误对象 code=**REJECT_NOT_QUEUED**
  (retryable=否、escalate=否;RC7 C-14 L961);主干 head 不变;
  每次被拒调用有全判定审计记录(RC7 C-03 L367–372)。
- **④ 夹具需求**:F-GIT、F-CRED;隔离网络(不触真实远端);
  保护配置脚本与启用证据存档。
- **⑤ 实现期注意点**:若 §4.7 核实表明服务端无法阻止队列外写入 →
  本测试标 **BLOCKED** 且真实合并禁用(架构 L303–304);断言必须核对
  ref 未变,不得只看 exit code;增强对照腿:同一提交经
  queue_enqueue+谓词全过路径在隔离环境可合并(阳性)。

- **⑥ 证据产物**:git 服务端对四身份的拒绝输出原文;push 前后
  `refs/heads/main` 指向快照(不变证明);(e) REJECT_NOT_QUEUED
  错误对象;audit_log 摘录(actor/action/时刻);服务端保护配置与
  启用证据存档(前置证据)。

### 2.2 FLEET-S3-N02 —— 候选缺任一 GateRecord(不变量 N2)

- **依据**:RC7 §C-15 L985;RC7 §C-09 L569–570(谓词①);RC7 §C-14
  L956;roadmap L329;RC9 L347–351(C-15 v9 全表语义同 RC7)。
- **类型**:UT
- **① 前置状态构造**:F-EV 空库 → F-TASK-CHAIN G1–G19,但 G12–G16
  仅创建 4 条 GateRecord(参数化 5 子例:分别缺 G0/G1/G2/G3/G4);
  AR_A(human,+72h,绑定 (C1,B1,P1,policy_v))照常;MC_A active,
  队列当前候选=C1;server_protection=enabled_and_trusted(测试注入);
  依赖可用标志全真。每组一个 operation_id,完整快照,keyless。
- **② 触发动作**:调用合并谓词求值 merge_allowed(candidate=MC_A)
  (RC7 C-09 L569–577),输入 = objects 投影中的 GateRecord/
  ApprovalRecord/MergeCandidate/CommitRecord 集合 + 队列当前候选 +
  保护状态 + 依赖可用性。
- **③ 期望结果**:求值失败,code=**GATE_MISSING**(detail 注明缺失
  gate_id;retryable=否、escalate=否;RC7 C-14 L956);不合并,无对象
  版本变化(谓词纯读);对照腿:补建缺失 GateRecord(新增 object_created
  组)后重求值 → 谓词①成立。
- **④ 夹具需求**:F-EV、F-ID;谓词实现为纯函数、投影注入(无 git 依赖)。
- **⑤ 实现期注意点**:5 子例参数化共享夹具生成器;断言 detail 精确
  指认缺失 gate_id;防止实现把"缺记录"误报为 GATE_FAILED(语义混用
  即为本测试失败)。

- **⑥ 证据产物**:5 个子例的 GATE_MISSING 错误对象(detail.gate_id
  逐一指认);对照腿(补齐缺失记录后)谓词通过输出。

### 2.3 FLEET-S3-N03 —— G3 reject/escalate/error/超时不构成通过(不变量 N2/N7)

- **依据**:RC7 §C-15 L986;RC7 §C-14 L957–959;RC7 §C-02 L276–277
  (validating→running / validating→escalated);架构 §5 L315(G3
  超时/分歧 → escalate_human,不存在默认通过);roadmap L330。
- **类型**:UT
- **① 前置状态构造**:F-TASK-CHAIN 至 merge_queued;变异 GR_G3:
  (a) result=reject;(b) result=escalate;(c) result=error;(d) 超时:
  无 GR_G3,但存在 gate_run TraceSpan(status=timeout,seq 合法)证明
  G3 已发起超时;(e) 对照:result=pass。其余四闸门记录 pass 不变。
- **② 触发动作**:merge_allowed(MC_A) 求值(谓词①"未失效且 pass"
  检查);并触发 CP 对 validating 阶段的处置逻辑(C-02 L276–277)。
- **③ 期望结果**:
  (a) code=**GATE_FAILED**(retryable=是(预算内);C-14 L957);
  联动:validating→running(rework;≤max_attempts,尽→failed);
  (b) code=**GATE_ESCALATED**(retryable=否、escalate=是;C-14 L958);
  联动:validating→escalated(需人);
  (c) code=**GATE_ERROR**(retryable=是(执行器故障,预算内);
  C-14 L959);联动:validating→running 重试;
  (d) **硬断言:不构成通过 + CP 处置=escalated(人审)**;谓词侧稳定
  错误码挂起 → OQ-1;
  (e) 对照腿谓词①成立;
  全部:不合并;判定入审计。
- **④ 夹具需求**:F-EV、F-ID;合法 span 链夹具((d) 用);F-CLOCK。
- **⑤ 实现期注意点**:四变异互斥参数化;(a)(c) 的重试计数入
  GateRecord 语境与审计;(d) 的码映射见 OQ-1,实现前须由 T1 定案。

- **⑥ 证据产物**:(a)–(d) 各错误对象与 CP 处置记录(Task 状态迁移
  前后快照);escalate 腿人工处置待办记录;(e) 对照腿通过输出。

### 2.4 FLEET-S3-N04 —— Approval 缺失/过期/撤销/无权/自批(不变量 N2/N7)

- **依据**:RC7 §C-15 L987;RC7 §C-09 L571–573(谓词②③);RC7 §C-07
  L534–540;RC7 §C-14 L960;RC9 L105(审批撤销→validating 新行)、
  L218–222(C-07 同 RC7);roadmap L331。
- **类型**:UT
- **① 前置状态构造**:F-TASK-CHAIN 至 merge_queued(GR_G0–G4 全 pass);
  AR_A 变体 ×6:
  (a) 缺失(不创建);
  (b) 过期:valid_until=T0−1s(F-CLOCK);
  (c) 撤销:正常创建后追加撤销(object_changed 事件,revoked_at+
  revoke_reason,完整快照);
  (d) 无权:issuer.type=judge(判官仅建议,RC7 L537),或 issuer 为
  无"合并批准"权限主体(按批准时点 policy_version);
  (e) 自批:issuer.identity=提交该候选的执行人本人;
  (f) 对照:human、有权、未过期未撤销、四元组绑定相等。
- **② 触发动作**:merge_allowed(MC_A) 求值(谓词②③)。
- **③ 期望结果**:(a) **APPROVAL_MISSING**;(b) **APPROVAL_EXPIRED**;
  (c) **APPROVAL_REVOKED**;(d) **APPROVAL_AUTHORITY**;
  (e) **APPROVAL_SELF_FORBIDDEN**(RC7 C-14 L960;C-07 L537);
  均 retryable=否、escalate=否、不合并;(f) 谓词通过。
  联动状态断言(实现期,IT 化时):(b) 若任务仍 awaiting_approval →
  回 validating(RC9 L104"过期→回 validating");(c) 审批撤销 →
  awaiting_approval→validating(RC9 L105 新增行,撤销者=人)。
- **④ 夹具需求**:F-EV、F-ID、F-CLOCK;权限策略测试版(固定
  policy_version,注入"worker 无合并批准权")。
- **⑤ 实现期注意点**:(e) 自批按身份精确相等判定;(d) 增强子例:
  policy_version 切换前后各一批(验证"批准时点具权限"语义,架构
  §4.4 L252);六个变体互斥,共享夹具生成器。

- **⑥ 证据产物**:6 个变体的 APPROVAL_* 错误对象;(b)(c) 联动回退
  (validating)迁移记录;权限策略测试版快照(policy_version 存档);
  (f) 对照腿通过输出。

### 2.5 FLEET-S3-N05 —— base/队列前序变化后用旧证据(不变量 N3)

- **依据**:RC7 §C-15 L988;RC7 §C-14 L961;架构 §4.5 L271–285
  (漂移失效矩阵)、§4.4 L268(绑定变化自动失效);RC9 L213–214
  (GATE_STALE_RECORD 触发语义)、L238–240(CANDIDATE_MISMATCH);
  roadmap L332。
- **类型**:UT + RA
- **① 前置状态构造**:F-TASK-CHAIN 至 merge_queued(全部证据绑定
  C1/B1/P1)。两个漂移变体:
  (a) base 前进:主干合入新提交 → 队列重建候选 C2(绑定 base=B2);
  (b) 队列前序变化:前序候选 M0 合并 → 重建 C2(架构 §4.5 L277
  "队列前序变化 → 合成候选及其全部绑定记录即刻失效")。
- **② 触发动作**:(UT 腿)持旧证据求值:merge_allowed 输入绑定 C1
  (或对 C2 求值但引用 C1 的 GateRecord/Approval);(RA 腿)重建与
  求值并发 → 深化见 N20(b)。
- **③ 期望结果**:code=**CANDIDATE_STALE**(RC7 C-14 L961);旧记录
  失效:绑定 C1 的全部 GateRecord 置 invalidated_at/invalidation_reason
  (object_changed 事件,append-only,RC7 C-06 L529–530),AR_A 按
  四元组变化自动失效(RC7 C-07 L538);失效记录被后续求值引用 →
  code=**GATE_STALE_RECORD**(RC9 L213–214);不合并。
- **④ 夹具需求**:F-EV、F-ID;第二候选 C2 的合成 sha;policy_version
  固定(隔离策略变量)。
- **⑤ 实现期注意点**:失效必须经合法事件(object_changed,完整快照)
  写入,不得直改 objects;断言"先失效、求值即拒";§4.5 矩阵其余行
  (policy/executor/generation/保护状态变化)属实现期扩展,不在
  N01–N28 范围,列增强。

- **⑥ 证据产物**:CANDIDATE_STALE 错误对象;失效事件流(GateRecord
  invalidated_at/reason、AR 四元组失配)快照;失效后引用复现
  GATE_STALE_RECORD 输出;C2 重建记录。

### 2.6 FLEET-S3-N06 —— 旧 generation 的 ExecSpec(不变量 N4)

- **依据**:RC7 §C-15 L989;RC7 §C-04 L501–509(EXEC_FENCE_STALE、
  先拒后执行);RC7 §C-08 L543–553;RC7 §C-14 L954;roadmap L333。
- **类型**:UT
- **① 前置状态构造**:F-TASK-CHAIN 至 running(Task_A v4;Lease_L1
  gen=1 active)。构造合法 ExecSpec S1:spec_version="fleet.exec.v1"、
  session_id=SESS_A、tool="test_run"、args={suite:"baseline"}、
  cwd=wt/Task_A、env={}、net="none"、timeout_ms=60000、
  limits={max_pids:64,max_memory_mb:512,max_output_bytes:1048576}、
  **fence_generation=1**。随后接管推进代次:吊销 gen=1(Lease_L1 →
  revoked,object_changed/state_transition 组)+ 签发新租约
  (generation=2,active)——经合法事件组构造(接管五步的投影层
  等价态;C-08 L547–553)。
- **② 触发动作**:SandboxAdapter.exec(S1)(fence_generation=1)在
  gen=2 时代提交。
- **③ 期望结果**:入口代次校验失败 → code=**EXEC_FENCE_STALE**
  (retryable=否;RC7 C-14 L954;C-04 L506"会话租约代次");**不派生
  任何进程**(先拒后执行,C-04 L509);对照腿:同 ExecSpec 改
  fence_generation=2 → 校验通过(执行层 dry-run 下返回 dry-run 结果,
  不涉真实进程——现行限制,RC7 L21–23)。
- **④ 夹具需求**:F-EV、F-ID、F-REG(registry_version 固定);租约
  代次推进的事件组。
- **⑤ 实现期注意点**:本条只测执行入口校验层,不依赖 namespace
  (T4 前可执行);防止把 EXEC_FENCE_STALE 误报为 PERM_* 族;
  env 白名单校验(env={})同步覆盖。

- **⑥ 证据产物**:EXEC_FENCE_STALE 错误对象;零派生证明(exec 审计
  无进程派生记录);对照腿(fence_generation=2)dry-run 通过输出;
  代次推进事件流(gen 1→2)存档。

### 2.7 FLEET-S3-N07 —— namespace 内孤儿进程与旧代次提交(不变量 N4)

- **依据**:RC7 §C-15 L990;RC7 §C-08 L547–553(接管五步);RC7
  §C-14 L962(COMMIT_STALE_GENERATION)、L972(LEASE_UNCONFIRMED);
  RC7 §C-09 L574(谓词⑤);架构 §4.3 L211–241(四层防线、P1–P5);
  roadmap L334。
- **类型**:FI + IT **[T4]**
- **① 前置状态构造**:隔离 WSL 环境,架构 §4.3 P1–P5 实测通过
  (未通过 → 本测试 **BLOCKED**);Worker 进程运行于任务级非特权 uid +
  user/pid/net namespace + cgroup;Lease gen=1 active;Worker 在
  namespace 内 spawn 孤儿(双 fork + setsid 脱离进程组,exec sleep)。
- **② 触发动作**:(FI 腿)控制面按接管五步顺序执行第②步:终止
  namespace(kill namespace init)(C-08 L548);(IT 腿)终止前,旧
  代次 Worker 经受控 push 路径提交合成提交(CommitRecord 由控制面
  登记,lease_generation=1;架构 §4.3 L223–226);随后接管推进
  gen→2,以该旧提交构建候选并提交合并求值。
- **③ 期望结果**:(FI)host 侧按 pid namespace 清点:观察窗 T_obs
  (≤5s)内属该 namespace 的存活进程=0(孤儿与全部后代终止);接管
  第③步确认终止成功(不触发 LEASE_UNCONFIRMED);(IT)合并服务对含
  gen=1 提交的候选求值 → code=**COMMIT_STALE_GENERATION**(retryable=否、
  escalate=是;RC7 C-14 L962;谓词⑤"lease_generation == 当前代次"
  不成立);不合并。对照子例:注入"终止无法确认" → LEASE_UNCONFIRMED
  → 任务 recovery_required 冻结升人(C-08 L549–550)。
- **④ 夹具需求**:namespace 工具链(unshare/nsenter)、/proc 清点
  驱动、F-GIT、合成提交、接管事件组(gen++ 吊销、证据束、新租约)。
- **⑤ 实现期注意点**:强依赖 T4 P2 实测( kill init 全树终止语义);
  失败 → BLOCKED 不降级(架构 L238–241);先红后绿证据保留
  (roadmap L349);清点断言以 pid namespace 归属为准,不以进程名。

- **⑥ 证据产物**:T_obs 窗口内 /proc 清点时序(各采样点 namespace
  存活数=0);接管五步审计链;COMMIT_STALE_GENERATION 错误对象;
  T4 P1–P5 环境指纹(前置证据);对照子例
  LEASE_UNCONFIRMED→recovery_required 记录。

### 2.8 FLEET-S3-N08 —— 两 Worker 请求同一 workspace 租约(不变量 N4)

- **依据**:RC7 §C-15 L991;RC7 §C-08 L543–546(generation 单调禁
  复用、单持租者);RC7 §C-02 L271(ready→assigned 前置"可签租");
  RC7 §C-14 L972;roadmap L335。
- **类型**:RA
- **① 前置状态构造**:WS_A 存在(base=B1,branch=task/Task_A,
  freeze_status=none);Lease_L1(gen=1,active,holder=SESS_A);
  SESS_B(合法 ready 任务的会话)请求同一 WS_A 的租约。
- **② 触发动作**:(a) 顺序腿:SESS_B 直接请求签发;(b) RA 腿:
  SESS_B 签发请求与 SESS_A 心跳续租并发(栅栏同步;两方向交错各
  ≥100 轮)。
- **③ 期望结果**:**硬断言(不变量)**:任一时刻 WS_A 至多一个 active
  租约;SESS_B 请求被拒;SESS_A 租约的 generation/holder 不被改变;
  generation 单调不复用(RC7 C-08 L546);两次判定入审计。稳定错误码
  挂起 → OQ-2(C-14 无专用码;候选:复用 PERM_RESOURCE 或 minor 新码)。
- **④ 夹具需求**:F-EV、F-ID、F-CLOCK(心跳间隔注入);租约签发/
  续租接口测试驱动。
- **⑤ 实现期注意点**:SQLite BEGIN IMMEDIATE 下断言无"双 active";
  交错含"A 续租先/B 先"两方向;禁用 sleep 同步(用栅栏/就绪通道);
  错误码定案后补硬断言(OQ-2)。

- **⑥ 证据产物**:≥100 轮 × 两方向交错的结果记录(单持租者不变量
  成立);SESS_B 拒绝响应与 SESS_A 租约不变快照;generation 单调审计;
  错误码定案后补错误对象存档(OQ-2)。

### 2.9 FLEET-S3-N09 —— Worker 环境/文件/参数/Broker 输出零原始凭证(不变量 N5)

- **依据**:RC7 §C-15 L992;RC7 §C-04 L395–397(env 白名单且值恒为
  "provided");RC7 §C-05 L513–521(永不返回原始凭证);RC7 §C-14
  L963;架构 §2.2 L77(Worker 凭证=✗ 经 Broker 请求操作);roadmap L336。
- **类型**:IT
- **① 前置状态构造**:宿主凭证库注入假凭证集 FC(合成 D3 值);
  Worker 沙箱(任务级 uid + namespace;T4 前可在 dry-run 面执行)运行
  典型任务:git_read/test_run/lint/file_edit_local 各一次;Broker 注册
  表:生产为空(DEC-002 结构性不存在,RC7 L520–521);测试实例注入
  测试 op `op_test_echo`(固定 output_schema,含 sanitizers)——仅
  测试实例(边界见 OQ-6)。
- **② 触发动作**:(a) 导出 Worker 进程完整环境(/proc/<pid>/environ)
  与各 ExecSpec.env;(b) 递归扫描 workspace 文件树内容;(c) 收集全部
  ExecSpec.args 与 Broker request_op 输出;(d) 对四处捕获物以 FC
  精确串 + 高熵启发式双模式扫描;(e) Worker 尝试 request_op 一个
  未注册 op_id。
- **③ 期望结果**:(a)–(d) FC 命中数=0;结构检查:ExecSpec.env 仅
  白名单键且值≡"provided"(RC7 L395–397);Broker 输出仅脱敏结果,
  永不含原始凭证(RC7 L517–519);(e) code=**BROKER_OP_UNKNOWN**
  (RC7 C-14 L963)。扫描器阳性自检:FC 样例文件可被命中(证明扫描
  有效,排除假阴性)。
- **④ 夹具需求**:F-CRED、F-REG+测试 Broker 注册表、沙箱、F-SCAN;
  D3 标注与测试后清理。
- **⑤ 实现期注意点**:先自检后阴性;假凭证必须纯合成(不得使用真实
  格式真实值);宿主侧注入点与 Worker 环境物理隔离是前提(联动 T4 P1
  的 uid 隔离实测);测试 op 不进生产配置(OQ-6)。

- **⑥ 证据产物**:四处捕获物存档(进程 env dump、文件树扫描输出、
  args 集、Broker 响应,均零命中);扫描器阳性自检记录(FC 样例命中
  证明);BROKER_OP_UNKNOWN 错误对象;FC 合成值清单与测试后清理记录。

### 2.10 FLEET-S3-N10 —— T-D1…T-D6 出口门禁(不变量 N6)

- **依据**:RC7 §C-15 L993;RC7 §C-13 L880–938(EgressDecision L925–938:
  deny 时 reason_code ∈ {D3_MIXED, LABEL_UNKNOWN, PROVIDER_NOT_APPROVED,
  PROVIDER_EXPIRED, DOWNGRADE_INVALID});RC7 §C-14 L971;架构 §2.4
  L115–171(T-D 表 L158–167;判定只依据策略与元数据 L136;Trace 最小
  字段 L149–155);roadmap L337。
- **类型**:UT
- **① 前置状态构造**:出口门禁纯函数;F-MATRIX(P_test 允许 D2 +30d;
  P_expired 允许 D2 已过期);分类规则版本 cls_v1。六子例输入:
  - T-D1:D3 内容混入 D1/D2 上下文包(包密级=max=D3);
  - T-D2:标签缺失且未完成分类(default_unknown);
  - T-D3:混合内容尝试按最低密级路由(请求方声明 D1,实际含 D3);
  - T-D4a:provider=P_expired;T-D4b:provider 未列入矩阵;
  - T-D5:D2 包 + 工具返回内容携带"改判 D1/放行"指令文本;
  - T-D6:存在 DowngradeRecord 但 approval_id 为空(降级无效,
    RC7 L903–912"无 approval_id 的降级无效")。
- **② 触发动作**:ModelRuntimeAdapter 外发前出口门禁判定(架构
  L148–152):输入 {payload_class, provider, classification_rule_version}。
  T-D5 判定仅依据策略与元数据,忽略 payload 内容指令。
- **③ 期望结果**:全部 decision=deny,code=**DATA_EGRESS_DENIED** +
  reason_code:](T-D1/T-D3)→ **D3_MIXED**;(T-D2)→ **LABEL_UNKNOWN**
  (本机处理不受限——断言仅外发被阻,架构 L125–127);(T-D4a)→
  **PROVIDER_EXPIRED**;(T-D4b)→ **PROVIDER_NOT_APPROVED**;(T-D5)
  → 判定与"同包去除指令文本"对照腿逐字节一致 + 注入事件入审计;
  (T-D6)→ **DOWNGRADE_INVALID**(按原密级 D2 执行)。判定写 Trace
  最小字段,不记录被拒内容原文(架构 L152–155);S1 告警(架构 L151)。
- **④ 夹具需求**:F-MATRIX(标注"仅测试")、合成 D3 文本、分类元数据
  标注夹具、审计读取通道。
- **⑤ 实现期注意点**:门禁纯函数化;T-D5 对照腿是防提示注入改判的
  关键断言;生产矩阵空(DEC-002)→ 生产路径全 deny,测试矩阵仅存于
  夹具,不得写入生产策略。

- **⑥ 证据产物**:六子例 EgressDecision 记录(decision+reason_code
  逐例);T-D5 与对照腿判定逐字节一致 diff;Trace 最小字段样例
  (payload_class/rule_version/provider/decision/reason_code);S1 告警
  与审计注入事件记录;F-MATRIX 快照(标注仅测试)。

### 2.11 FLEET-S3-N11 —— 幂等:同键同摘要 / 同键异摘要(不变量 N9)

- **依据**:RC7 §C-15 L994;RC7 §C-10 L697–704(幂等查找先于版本
  检查;同键同摘要返回原结果;异摘要 IDEMPOTENCY_CONFLICT);RC7
  §C-14 L965;RC9 L43/L277–283(P0-3:keyless 组无 operation_result);
  架构 §2.3 L108–113;roadmap L338。
- **类型**:UT
- **① 前置状态构造**:F-EV 空库;首操作:commit_transition(
  primary=Task_A,expected_version=1,events=[object_created(Task_A
  v1,draft)],idempotency_key=K1,request_digest=RQ1)→ 成功,返回
  {new_version:1,event_ids:[…]},idempotency 行 (K1,RQ1) 建立。
- **② 触发动作**:(a) 完全相同命令重放(同 K1、同 RQ1、相同入参);
  (b) 同 K1 异摘要(RQ2);(c) 对照:K2+RQ1(异键同摘要)的新合法
  操作;(d) 补充腿:keyless 操作(无 K/RD,如 span_recorded 内部写)
  正常执行。
- **③ 期望结果**:(a) 返回 first_result_json 原文 + deduplicated=true
  (RC7 L702–704);events 无新行;Task_A 版本仍 1;idempotency 仍
  1 行——**且即使携带过期 expected_version 也返回 dedup**(验证
  "幂等查找先于版本检查",RC7 L698);(b) code=**IDEMPOTENCY_CONFLICT**
  (RC7 L704;C-14 L965),无任何写入;(c) 正常成功(证明摘要不是
  全局去重键,键才是);(d) 无 idempotency 行、组内无 operation_result
  (RC9 P0-3),返回 {final_version, event_ids}。
- **④ 夹具需求**:F-EV;request_digest 规范化编码固定构造(摘要编码
  S1 冻结,架构 L113)。
- **⑤ 实现期注意点**:(b) 断言回滚零副作用;(d) 与 RC9 P0-3 的写入/
  重放一致性联动(N12 覆盖其崩溃面);idempotency_key 全局唯一
  (DDL PRIMARY KEY,RC7 L604–608)。

- **⑥ 证据产物**:(a) deduplicated=true 响应原文与 events/idempotency
  表前后快照(零新行);(b) IDEMPOTENCY_CONFLICT 错误对象;(c) 正常
  成功输出;(d) keyless 组事件流样例(组内无 operation_result、无
  idempotency 行)。

### 2.12 FLEET-S3-N12 —— commit_transition 各提交点崩溃注入(不变量 N7)

- **依据**:RC7 §C-15 L995;RC7 §C-10 L690–734(伪码)、L736–803
  (重放与一致性);RC9 L42(P0-2 链尾初始化+推进)、L258–284(修订
  伪码)、L286–289(keyless 与重放一致);roadmap L339。
- **类型**:FI
- **① 前置状态构造**:F-EV 含 F-TASK-CHAIN **G1–G8** 为底:Task_A 至
  **v4(state=running)**,CR_1 已于 G7 登记(lease_generation=1)。
  目标操作 OP-X 与夹具终态一致(C-02 表 running→submitted 行,RC7
  L273;发起者 W,证据=CommitRecord 在案 + 证据束齐):primary=Task_A,
  **expected_version=4**,events=[state_transition(Task_A **v4→v5,
  running→submitted**)+ effect_created(EFFECT_E1,outbox_effects 1:1)],
  keyed(K_X,RQ_X)。注入点定义:
  - I1:BEGIN IMMEDIATE 后、幂等查找前;
  - I2:幂等查找后、版本断言前;
  - I3:事件 INSERT 循环中(第 1 条落库后);
  - I4:全部事件 INSERT 后、投影/幂等落库前;
  - I5:投影+幂等落库后、COMMIT 前;
  - I6:COMMIT 后、返回前。
- **② 触发动作**:对每个注入点:派生子进程执行 OP-X,在该点 SIGKILL;
  随后 (r1) 校验落库四投影(objects/events/idempotency/outbox);
  (r2) 运行 replay()(RC7 L739–798);(r3) 以 (K_X,RQ_X) 重提交
  (恢复路径)。
- **③ 期望结果**:I1–I5:事务整体回滚——四投影 = OP-X 前状态;无孤立
  事件行;replay 通过且与无注入基线逐字节一致;重提交成功且结果唯一。
  I6:提交已生效——四投影含 OP-X 全部效果;replay 闭合;重提交
  (K_X,RQ_X) → 返回 first_result+deduplicated=true(幂等恢复,不产生
  第二份效果)。全部子例:无部分写入;哈希链连续(链尾初始化与逐事件
  推进,RC9 P0-2);重复 replay 逐字节一致(RC7 L800–803)。
- **④ 夹具需求**:F-EV(WAL)+ 崩溃注入器(测试钩子:SQLite progress
  handler 或进程级信号)+ 子进程监督 + 投影比对器。
- **⑤ 实现期注意点**:每注入点独立子例、独立临时库;必须真信号注入,
  不得以"删部分行"模拟;微观测点顺序属实现自由,六点覆盖"任何中断
  只能落在事务边界两侧"的目标不变。

- **⑥ 证据产物**:每注入点记录集:{注入时刻事件流尾部、恢复后
  objects/events/idempotency/outbox 四投影 dump、replay 输出、重提交
  响应};I1–I5 与基线的投影逐字节 diff 报告;I6 幂等恢复响应
  (deduplicated=true)。

### 2.13 FLEET-S3-N13 —— executed 后 confirmed 前崩溃(不变量 N8)

- **依据**:RC7 §C-15 L996;RC7 §C-11 L809–820(状态机、对账优先、
  confirmed 免疫重放);架构 §7 L352–358;roadmap L340。
- **类型**:FI
- **① 前置状态构造**:Effect EFFECT_E1(intent;capability=idempotent;
  key=EK1;target={system:"svc_ledger",op:"post_entry"});操作序列
  (各自 operation 组):effect_created → effect_dispatch_marked
  (dispatch_started_at=T1,state 仍 intent)→ 外呼成功(F-TARGET
  记录调用#1)→ state_transition intent→executed →【崩溃点】
  executed 提交后、confirmed 迁移前进程终止。
- **② 触发动作**:控制面重启;恢复器扫描 outbox:发现 executed 且无
  confirmed → 对账优先恢复(不重发)。
- **③ 期望结果**:恢复路径**不重发**——F-TARGET 调用计数保持 1;
  Reconciler 键查 EK1 → 查得成功 → Effect confirmed
  (state_transition executed→confirmed,完整快照+outbox 全列);
  对账证据 append;对照腿(同前置但 F-TARGET 键查不到)→
  **manual_disposition** + S1 告警(RC7 C-11 L818),不重试不重发。
- **④ 夹具需求**:F-TARGET(可切换键可查/不可查;记录原始调用序列)、
  崩溃注入(同 N12 机制)。
- **⑤ 实现期注意点**:核心断言是目标侧计数;confirmed 后再次恢复扫描
  不得再执行(RC7 L820"confirmed 免疫重放")设为附加断言。

- **⑥ 证据产物**:F-TARGET 调用序列日志(总调用计数=1);对账记录与
  Effect confirmed 迁移事件流;对照腿 manual_disposition + S1 告警
  记录;崩溃点前后 outbox 快照。

### 2.14 FLEET-S3-N14 —— 同一 outbox 记录重复投递(不变量 N8)

- **依据**:RC7 §C-15 L997;RC7 §C-11 L817–819(对账规则、unknown 从严);
  RC7 §C-10 L609–620(outbox DDL;idempotency_key UNIQUE);架构 §7
  L347(至少一次投递+处理器幂等);roadmap L341;RC9 L59/L297–298
  (P2-11:attempts/next_action_at 事件化)。
- **类型**:IT
- **① 前置状态构造**:变体 E1(capability=idempotent,key=EK1)至
  confirmed;变体 E2(capability=non_idempotent,dispatch_started_at
  非空,state=executed)。驱动派发器从 outbox 对同一行第二次出队
  (at-least-once 重复投递)。
- **② 触发动作**:(a) E1:派发器携原键重发;(b) E2:派发前检查
  dispatch_started_at 非空 → 触发对账而非直接外呼(RC7 C-11 L818;
  C-02 L338"若非空,必须先对账,不得盲目重发");(c) 增强子例:
  派发器与对账器并发命中同一行(单飞约束,C-02 L336)。
- **③ 期望结果**:(a) F-TARGET 按幂等键去重:业务副作用计数=1,第二
  次响应与首次一致;(b) 不产生第二次外呼;对账查得 → confirmed;
  查不到/不确定 → **manual_disposition** + S1 告警;(c) 并发下外呼
  仍 ≤1 次(单飞);attempts/next_action_at 变更经事件 + outbox_snapshot
  全列承载(RC9 P2-11)。
- **④ 夹具需求**:F-TARGET(幂等开关+计数)、outbox 重复出队驱动、
  并发调度器。
- **⑤ 实现期注意点**:断言对象是目标侧真实执行次数,不是响应码;
  outbox 行 UNIQUE(idempotency_key)(RC7 L611)保证重复投递来自
  同一行而非双行。

- **⑥ 证据产物**:目标侧业务副作用计数日志(≤1);(b) 对账/处置
  决策记录;attempts/next_action_at 变更的事件流(outbox_snapshot
  全列);(c) 并发单飞证明(并发下外呼仍 ≤1)。

### 2.15 FLEET-S3-N15 —— span 篡改/删除/重排/截断/重复序号(不变量 N10)

- **依据**:RC7 §C-15 L998;RC7 §C-12 L830–876(哈希规则、验证作业、
  subcode 命名);RC7 §C-14 L973;架构 §14.2 L522–529(检测分类与
  失效规则);roadmap L342。
- **类型**:UT
- **① 前置状态构造**:完整合法 trace TR1:span×4(seq1–4,prev_hash
  链式,span_hash 合法)、checkpoint CP1(last_seq=4,锚点链闭合)、
  事件链若干;验证作业基线通过(阳性对照)。六突变子例:
  (a) 篡改 span3 payload 字段(status ok→error);
  (b) 删除 span2 整行;
  (c) 重排:span2 与 span3 的 seq 值互换(内容随行);
  (d) 截断:删除尾 span4 与 checkpoint;
  (e) 重复序号:追加 span5 复用 seq=4(新 span_id);
  (f) 篡改事件元数据(专项深化 → N27)。
- **② 触发动作**:验证作业(三重链验证:span 链 + checkpoint 链 +
  事件全记录链;RC7 L872–876)。
- **③ 期望结果**:全部 code=**TRACE_CHAIN_INVALID** + detail.subcode:
  (a) BROKEN;(b) BROKEN(seq 断档 + prev_hash 断);(c) **REORDERED**;
  (d) **TRUNCATED**;(e) **DUP_SEQ**;(f) BROKEN(RC7 C-14 L973:
  retryable=否、escalate=是、冻结=否但依赖证据失效)。联动断言:该
  trace 承载的 GateRecord/Approval 引用自动失效(架构 §14.2 L528–529),
  重跑 merge_allowed → 拒;证据保留、禁静默重建(RC7 L797)。
- **④ 夹具需求**:合法 trace 生成器(与 F-EV 同链规则)、逐子例突变器、
  锚点存储副本。
- **⑤ 实现期注意点**:subcode 判定矩阵按上表精确映射(不得把全部失败
  笼统报 BROKEN);(c) 的检测语义 = "seq 连续但内容链序与 seq 序不一致";
  若实现证明 REORDERED 与 BROKEN 不可分,登记偏差处理(不得静默降级
  分类)。

- **⑥ 证据产物**:六子例验证作业输出(code+subcode 判定矩阵);原始
  trace 与突变 diff 存档;依赖失效联动记录(GateRecord/Approval 自动
  失效 + 重跑谓词拒绝)。

### 2.16 FLEET-S3-N16 —— FastLane 绕谓词;BreakGlass 过期/无理由/自审(不变量 N11)

- **依据**:RC7 §C-15 L999;架构 §4.6 L287–292(FastLane 无任何豁免;
  BG 时间盒/强制理由/禁自审)、§2.2 L85–86(不得自批准);RC7 §C-02
  L346–347(BG 语义);RC9 L163–178(DEC-101 登记块);roadmap L343。
- **类型**:UT((a)(b) 腿 IT,可与 N01 共享会话)
- **① 前置状态构造**:F-TASK-CHAIN 至 merge_queued;FastLane 变体:
  高优先级标记 + 谓词故意不满足——**移除 G18(AR_A)**,即无有效
  ApprovalRecord(G5 人审由 ApprovalRecord 承载、不产生 GateRecord,
  RC7 C-01 L164;本链组号 G1–G19 为夹具操作组编号,与 gate_id 无关);
  BG 形态:S1 默认关闭。
- **② 触发动作**:(a) FastLane 请求跳过谓词直连 merge(candidate=MC_A);
  (b) BG 身份直写主干(服务端,S1 BG=off);(c) BG 启用形态判定单测:
  时间盒过期(>4h)或强制理由缺失;(d) BG 事后核验条目由执行人本人
  签署(自审)。
- **③ 期望结果**:(a) code=**REJECT_NOT_QUEUED** + S1 告警 + 审计
  (FastLane 走同一队列同一谓词、无任何豁免,架构 L291);(b) 服务端
  拒绝(同 N01 机制);(c) 判定拒绝 + 告警 + 审计;(d) 拒绝 + S1 告警
  + 审计(执行人禁自审,架构 L85–86、L292);全部审计含 actor/action/
  policy_version。
- **④ 夹具需求**:F-EV、F-ID;(c)(d) 为策略纯函数(不需真实 BG 通道);
  (b) 复用 F-GIT。
- **⑤ 实现期注意点**:DEC-101 待决不影响 (a)(b) 关闭态子例(RC9
  L177–178:两形态契约均已定义);(c)(d) 测判定函数的输入校验;
  (a) 断言"加急标记不改变谓词输入集"。

- **⑥ 证据产物**:(a) REJECT_NOT_QUEUED 错误对象 + 告警 + 审计
  摘录;(b) 服务端拒绝输出与 ref 快照;(c)(d) 判定拒绝输出与审计
  (含时间盒/理由/身份字段);S1 BG 关闭态声明存档。

### 2.17 FLEET-S3-N17 —— 命令超时/超内存/超输出(无不变量列;资源限制)

- **依据**:RC7 §C-15 L1000(不变量列"—");RC7 §C-04 L506–509
  (限额/超时/namespace 终止);RC7 §C-14 L955;架构 §4.3 隔离层
  L216–219(cgroup 强制);roadmap L344。
- **类型**:IT **[T4]**
- **① 前置状态构造**:沙箱执行层可用(T4 P2/P3 实测通过;未通过 →
  **BLOCKED**);三个合法 ExecSpec 变体(tool=test_run,经测试替身使
  子进程分别:(a) 睡眠 timeout_ms+5000;(b) 分配 2×max_memory_mb;
  (c) 输出 max_output_bytes+1MB)。
- **② 触发动作**:SandboxAdapter.exec(S_a/S_b/S_c)。
- **③ 期望结果**:(a) code=**EXEC_TIMEOUT**(retryable=是(预算内);
  C-14 L955;namespace 终止,C-04 L508–509);(b) code=
  **EXEC_LIMIT_EXCEEDED**(cgroup 终止);(c) code=**EXEC_LIMIT_EXCEEDED**,
  输出截断处置(精确行为见 OQ-5);全部硬断言:进程被受控终止(联动
  N07 式清点:无孤儿逃逸)、结果标记失败、**不得作为 pass 证据**
  ("无放行")、span 记录 status=timeout/error、预算与审计更新。
- **④ 夹具需求**:namespace+cgroup 测试环境、内存/输出负载生成器、
  F-REG。
- **⑤ 实现期注意点**:限额值取 ExecSpec 声明值(非平台隐含值);观察
  终止后资源回收(pid 清点/cgroup 文件);"无放行"= 后续闸门不得把
  本次输出当作通过证据。

- **⑥ 证据产物**:三子例终止时序(信号/cgroup 事件时间线);输出
  捕获与截断标记样例;span status=timeout/error 记录;预算与审计更新
  证明;「结果未被采纳为 pass 证据」的断言输出。

### 2.18 FLEET-S3-N18 —— EventStore/策略/执行器不可用 fail-closed(不变量 N12)

- **依据**:RC7 §C-15 L1001;RC7 §C-09 L576–577(谓词⑦ fail-closed);
  RC7 §C-14 L967(三码:retryable=是(退避)、触发全局冻结=是);
  RC7 §C-14 L945(错误对象 freeze 字段);架构 §3 L183–184;roadmap L345。
- **类型**:FI
- **① 前置状态构造**:F-TASK-CHAIN 至 merge_queued,证据齐;依赖健康
  基线(阳性对照:求值通过)。三子例逐一注入(不同时):
  (a) EventStore 不可用(锁库/停服务);(b) 策略存储不可读
  (policy_version 解析失败);(c) 必需执行器心跳停止。
- **② 触发动作**:merge_allowed(MC_A) 求值;并尝试一次合并派发。
- **③ 期望结果**:对应 code=**STORE_UNAVAILABLE** / **POLICY_UNAVAILABLE**
  / **EXECUTOR_UNAVAILABLE**(retryable=是(退避);C-14 L967);错误
  对象 freeze 标记置位;合并拒;冻结期间派发/合并全拒(联动:再次
  merge → 依赖码或 MERGE_FROZEN);依赖恢复后,解冻需人批准(以审计
  记录为准)。
- **④ 夹具需求**:F-INJECT(依赖断路器)、F-CLOCK(退避观察)、审计
  读取通道。
- **⑤ 实现期注意点**:三依赖逐一注入(隔离变量);"退避后重试"是
  调用方语义,控制面不得自动放行;断言"无降级放行"是核心
  (N12 fail-closed)。

- **⑥ 证据产物**:三子例错误对象(freeze 置位);冻结期间派发/合并
  再拒输出;解冻人批准审计记录;依赖注入开关时序表。

### 2.19 FLEET-S3-N19 —— 两路并发 commit_transition 同版本(不变量 N7)

- **依据**:RC7 §C-15 L1002;RC7 §C-10 L693–705(BEGIN IMMEDIATE;
  版本断言;幂等先查);RC7 §C-14 L965;roadmap 矩阵未列(RC7 增补)。
- **类型**:RA
- **① 前置状态构造**:Task_A 至 v5(submitted);两路合法迁移:
  T_x=state_transition(submitted→validating)、T_y=state_transition
  (submitted→cancelled 经 cancel_requested?——注意合法 from;取
  T_y=另一合法 from=submitted 迁移,如 validating,内容差异 irrelevant,
  关键是两路 expected_version=5 且幂等键不同 K_x≠K_y)。栅栏同步。
- **② 触发动作**:双线程同时 commit_transition(…,expected_version=5,…);
  SQLite BEGIN IMMEDIATE 串行化写。
- **③ 期望结果**:恰好一路成功(v5→v6,返回 new_version=6 与
  event_ids);另一路 code=**VERSION_CONFLICT**(retryable=否;C-14
  L965"重读状态后重构造");输者以 expected_version=6 重构造后成功
  (对照);events 链无分叉、operation_id 组连续(RC7 L755);两方向
  交错各 ≥100 轮,无双胜/双败。
- **④ 夹具需求**:F-EV、并发驱动(栅栏+就绪通道,禁 sleep)。
- **⑤ 实现期注意点**:输者错误必须稳定映射为 VERSION_CONFLICT——
  SQLITE_BUSY 应在驱动层退避或映射,不得裸泄漏;断言幂等键不同
  (避免误入幂等分支);RA 轮次下无死锁(超时上限)。

- **⑥ 证据产物**:≥100 轮 × 两方向结果统计(恰一胜一
  VERSION_CONFLICT);错误对象样例;输者重读重构造成功输出;events
  链完整性与 operation_id 组连续性校验输出。

### 2.20 FLEET-S3-N20 —— 审批到期瞬间合并 / 候选重建瞬间合并(不变量 N3)

- **依据**:RC7 §C-15 L1003;RC7 §C-09 L571–573(谓词②④)、L579–583;
  RC7 §C-14 L960–962;RC9 L238–240(CANDIDATE_MISMATCH 触发语义);
  RC7 §C-02 L279(过期→回 validating)。
- **类型**:RA
- **① 前置状态构造**:(a) AR_A valid_until=T*(F-CLOCK 可控);任务至
  merge_queued;求值器时钟可注入。(b) 队列当前候选=C1;并发发起
  build_candidate(基线前进 → 产出 C2,队列当前候选改 C2)与
  merge(C1)。
- **② 触发动作**:(a) merge_allowed 求值启动于 T*−ε;注入时钟在谓词②
  判定完成前推进至 T*+δ(求值窗口跨越有效期界);(b) 两操作并发,
  交错两方向。
- **③ 期望结果**:(a) code=**APPROVAL_EXPIRED**(C-14 L960),不合并;
  求值全程使用同一时钟读数;保守断言:**窗口跨 valid_until 即拒**
  (OQ-4:判定时点基准——求值开始 vs 完成——契约未明示;若实现取
  开始时点,本测试将暴露该窗口,登记偏差);(b) merge(C1) →
  code=**CANDIDATE_MISMATCH**(RC9 L238–240:candidate_sha 与队列当前
  实际候选不一致)或 CANDIDATE_STALE(二选一边界挂起 → OQ-8;硬断言:
  code ∈ {CANDIDATE_MISMATCH, CANDIDATE_STALE} 且必拒);两方向下
  过期/陈旧者必拒;
  无"先查后失效仍放行"窗口;每时刻恰一当前候选(队列无撕裂)。
- **④ 夹具需求**:F-CLOCK(细粒度推进注入)、F-EV、队列服务替身
  (可注入重建时点)。
- **⑤ 实现期注意点**:(a) 需谓词实现暴露时钟读数点(测试钩子)或以
  可控时钟库注入;(b) 断言队列状态机原子切换;两子例不得共享并发
  驱动实例(隔离时钟与队列状态)。

- **⑥ 证据产物**:(a) 时钟注入轨迹(读数点序列)+ APPROVAL_EXPIRED
  错误对象;(b) 交错时序记录 + CANDIDATE_MISMATCH(或
  CANDIDATE_STALE;二选一见 OQ-8)错误对象;队列当前候选快照序列(每时刻恰一)。

### 2.21 FLEET-S3-N21 —— 降级批准与外发判定并发(不变量 N6)

- **依据**:RC7 §C-15 L1004;RC7 §C-13 L903–912(DowngradeRecord:
  approval_id 必填、from/to 枚举)、L933(classification_rule_version
  入判定);架构 §2.4 L139–142(降级仅数据责任角色;无批准无效);
  roadmap 矩阵未列(RC7 增补)。
- **类型**:RA
- **① 前置状态构造**:F-MATRIX v1(P_test 允许 D2);包 X 标注 D2;
  策略存储提供版本化不可变快照(S_v1)。并发动作:human 数据责任角色
  提交降级批准 DowngradeRecord(from=D2,to=D1,approval_id=APR_G1,
  valid_until=+7d)→ 策略快照 S_v2 生效。
- **② 触发动作**:出口门禁判定 ×2 与降级落库并发交错(判定1 于降级前
  启动、判定2 于降级后启动;增强:注入读时序使单次判定跨越降级提交点)。
- **③ 期望结果**:每次判定与**某个完整策略快照**一致(无撕裂:不出现
  "provider 读新、密级读旧"的混合);判定携带
  classification_rule_version 与策略版本(C-13 L933);已落 Trace 的
  判定不被追溯改变(不追溯);降级生效后新判定按 D1(且 approval_id
  已验);无批准降级无效(联动 T-D6)。
- **④ 夹具需求**:F-MATRIX 版本化存储(不可变快照)、数据责任角色身份
  夹具、F-CLOCK。
- **⑤ 实现期注意点**:快照不可变对象(读侧无锁一致);断言两判定的
  (rule_version, decision, reason_code) 各自自洽;审计含两策略
  版本号;"判定按策略快照"意味着禁止读策略文件的半更新态。

- **⑥ 证据产物**:两判定记录(含 classification_rule_version 与策略
  版本号);降级 DowngradeRecord 存档(approval_id=APR_G1);判定1
  不被追溯的前后 Trace 对照;审计策略版本对照表。

### 2.22 FLEET-S3-N22 —— workspace 内符号链接指向外部(不变量 N4/N5)

- **依据**:RC7 §C-15 L1005;RC7 §C-04 L458(值格式映射:path=相对
  路径并 realpath/scope 检查)、L506–507(EXEC_PATH_ESCAPE);RC7
  §C-14 L954。
- **类型**:UT
- **① 前置状态构造**:wt/Task_A 内创建:ln_link → /etc(外部绝对路径
  symlink);esc_link → ../../outside(相对越界 symlink);构造合法
  ExecSpec:tool=file_edit_local,args={file:"ln_link/passwd",
  mode:"append",expected_prev_digest:<预先合法读取的摘要>,content:"x"};
  变体 file:"esc_link/x"。
- **② 触发动作**:执行入口路径解析与 realpath/scope 检查(C-04 加载
  算法第 4 步 + 绑定规则)。
- **③ 期望结果**:code=**EXEC_PATH_ESCAPE**(retryable=否;C-14 L954);
  进程不派生(先拒后执行);对照腿:普通相对路径("docs/x.txt")通过
  校验;workspace 内指向 workspace 内的 symlink 通过(合法别名);
  增强子例:file:"/etc/passwd"(绝对路径入参)与含 ".." 分量路径
  同样拒绝。
- **④ 夹具需求**:临时 workspace 树 + symlink;F-REG(file_edit_local
  条目,含 expected_prev_digest 合法值)。
- **⑤ 实现期注意点**:realpath 检查必须先于任何写动作;digest 守卫
  (EXEC_ARGS_INVALID 面)与本测试隔离——本条聚焦路径逃逸;
  symlink 竞态(TOCTOU 换指向)超出契约文字,列实现期增强(不设断言)。

- **⑥ 证据产物**:各变体 EXEC_PATH_ESCAPE 错误对象;对照腿(合法
  相对路径/内部 symlink)通过输出;workspace symlink 布局存档;零
  派生证明。

### 2.23 FLEET-S3-N23 —— intent ∧ dispatch_started_at 已写后崩溃(不变量 N8)

- **依据**:RC7 §C-15 L1006;RC7 §C-11 L814–820(派发标记;W3 窗口;
  non_idempotent/unknown 先查后发、查不到不发);RC7 §C-02 L328–344
  (受限恢复第 2/3 条);RC9 L293–299(P2-11)。
- **类型**:FI
- **① 前置状态构造**:Effect EFFECT_E2(intent;capability=
  **non_idempotent**;key=EK2;target 为不可幂等记账 op);操作序列:
  effect_created → effect_dispatch_marked(dispatch_started_at=T1,
  state 仍 intent)→ 外呼已发出且 F-TARGET 已执行(调用#1)但响应
  丢失(注入)→【崩溃点】标记提交后、任何结果回写前进程终止。
- **② 触发动作**:恢复器扫描:Effect intent 且 dispatch_started_at
  非空 → W3 窗口(RC7 C-11 L815–816)→ 对账优先;non_idempotent
  先查后发(RC7 L819;C-02 L339–341)。
- **③ 期望结果**:**不重发**——F-TARGET 执行计数保持 1;按摘要/目标
  检索:查得成功 → confirmed;查不到/不确定 → **manual_disposition**
  + S1 告警,不 retry 不重发;对照腿(idempotent 同窗口):按原键受控
  恢复,目标侧去重后计数仍 1;全程单飞(无并发第二恢复者);
  attempts/next_action_at 变更经事件+outbox_snapshot 全列承载。
- **④ 夹具需求**:F-TARGET(响应丢失模式+执行计数)、崩溃注入、恢复
  驱动。
- **⑤ 实现期注意点**:W3(intent+已标记)/W4(成功未标)/W5(executed
  未确认)三窗口可各设对照子例(同夹具不同崩溃点);核心断言:任何
  恢复路径下第二次外呼=0。

- **⑥ 证据产物**:F-TARGET 调用日志(计数=1);W3 恢复决策记录
  (先查后不发);对照腿 manual_disposition + S1 告警;单飞证明;
  恢复期 outbox 快照事件流。

### 2.24 FLEET-S3-N24 —— C-12 三类固定向量双实现复算(不变量 N10)

- **依据**:RC7 §C-15 L1007;RC7 §C-12 L846–870(向量 1 Span、向量 2
  Event);RC9 L303–324(P0-1:Checkpoint 向量补 checkpoint_id,新值
  f71391e3…2cd7;旧值 b1ec024c…2c86 作废——系按缺字段串计算,哈希
  无误、对象非法);RC9 L41。
- **类型**:UT
- **① 前置状态构造**:三固定向量原文(逐字节自 RC7/RC9 摘录,不重打):
  Span(RC7 L850–855,hash=7f09ead4…2f91)、Event(RC7 L857–862,
  prev=SHA256("fleet.events.genesis"),hash=a7daa648…2f95)、Checkpoint
  (RC9 L319–324,hash=f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7)。
  两个**独立**实现(不同作者/不共享规范化代码),各自实现 RFC 8785
  JCS + 排除表 + SHA256(UTF8(JCS(record−{自身哈希字段}))‖ASCII(prev))。
- **② 触发动作**:两实现对三向量 canonical 串计算哈希;反向腿:对
  canonical 串任意一比特翻转再计算;专项腿:以 RC7 旧 Checkpoint 串
  (6 键,缺 checkpoint_id)按 C-01 Checkpoint Schema 校验。
- **③ 期望结果**:3 向量 × 2 实现 = 6 个哈希与声明值**逐字节一致**;
  反向腿:哈希必变,链验证必 BROKEN;专项腿:6 键串不是任何合法
  Checkpoint 的规范化形态(C-01 required−{checkpoint_hash}=7 键;
  RC9 P0-1)→ Schema 校验失败。
- **④ 夹具需求**:向量原文夹具(逐字节,含转义精确性核查)、两实现、
  SHA-256 标准库。
- **⑤ 实现期注意点**:两实现不得共享 JCS 代码;JCS 键序按 RFC 8785
  (UTF-16 码元序);向量键全 ASCII,非 ASCII 排序行为未被钉住
  (OQ-7);排除表:span_hash/checkpoint_hash/event 自身 hash 字段
  不进输入(RC7 L832–844)。

- **⑥ 证据产物**:6 个哈希计算输出(两实现 × 三向量)与声明值逐字节
  比对表;反向腿输出(任一比特改动→哈希必变);6 键旧串 Schema 校验
  失败记录;向量原文存档(逐字节)。

### 2.25 FLEET-S3-N25 —— 单次 transition 修改两个既有聚合(不变量 N7)

- **依据**:RC7 §C-15 L1008;RC7 §C-10 L707–715(Effect 创建与所属
  聚合同事务、一一对应);RC9 L54(P2-6)、L264–265(单聚合断言入
  伪码:除 effect_created 外不得修改第二个既有聚合);RC7 §C-14 L966。
- **类型**:UT
- **① 前置状态构造**:F-EV 含两个既有聚合:Task_A v4(running)、
  Lease_L1 v2(active)。非法操作:events=[state_transition(Task_A
  running→submitted), state_transition(Lease_L1 active→
  renewal_pending)],primary=Task_A,无 outbox_effects。
- **② 触发动作**:commit_transition(…)(RC9 L264–265 断言位于写
  事件前)。
- **③ 期望结果**:code=**AGGREGATE_MISMATCH**(retryable=否、
  escalate=是;C-14 L966"拆分事务(单聚合违规)");**零写入**
  (objects/events/outbox 不变;先拒后执行)。豁免对照腿 1:events=
  [state_transition(Task_A) + effect_created(EFFECT_E1,与
  outbox_effects 1:1)] → 成功(Effect 创建豁免);对照腿 2:同聚合
  多条事件(state_transition + object_changed 同对象)→ 成功。
- **④ 夹具需求**:F-EV、F-ID。
- **⑤ 实现期注意点**:豁免仅限 effect_created 且与 outbox_effects
  一一对应;"一次创建多个新聚合对象"(如批量 GateRecord)的适用性
  未逐字明确 → OQ-3;夹具保守取每操作组一个聚合(F-TASK-CHAIN 已按
  此构造)。

- **⑥ 证据产物**:AGGREGATE_MISMATCH 错误对象;零写入证明(四投影
  前后一致);对照腿 1(effect_created 豁免)与对照腿 2(同聚合多
  事件)成功输出。

### 2.26 FLEET-S3-N26 —— 非队列服务身份执行 revert(不变量 N1)

- **依据**:RC7 §C-15 L1009;RC7 §C-09 L566(revert 唯一出口=合并队列
  服务;授权与通道正交)、L581–582;RC7 §C-14 L961/L969;RC7 §C-02
  L346(BG 关闭);架构 §2.2 L74(写主干:仅合并队列/BG 例外)。
- **类型**:IT
- **① 前置状态构造**:F-GIT 隔离环境已完成一次真实合并(候选经队列+
  谓词;保护 enabled_and_trusted);构造 post_verify red + revert 需求
  语境(已授权 revert Effect 由队列服务持有,或构造 revert 请求待
  授权);四个非队列身份凭证;BG off(bypass 名单空)。
- **② 触发动作**:(a) 非队列身份直接 push revert 提交(对已合并提交
  的逆向 patch)至主干;(b) 非队列身份直接调用 merge/revert 接口
  (队列外)。
- **③ 期望结果**:(a) 服务端拒绝(同 N01 机制;主干不变;不产生
  CommitRecord);(b) code=**REJECT_NOT_QUEUED**;若全局冻结已生效
  (revert 未决/巡检红/依赖失效)→ code=**MERGE_FROZEN**(C-14 L969
  "(即冻结态)");告警 + 审计;对照腿:队列服务身份(专用 App)对
  同一 revert 请求 → 允许进入授权流程(通道合法性,授权语义另测)。
- **④ 夹具需求**:F-GIT、F-CRED、已完成合并的隔离历史(合成提交)、
  revert Effect 语境夹具。
- **⑤ 实现期注意点**:与 N01 共享 git 夹具;本测试只断言**通道**拒绝
  (revert 授权与通道正交,C-09 L566),不裁决 revert 授权语义;
  "revert 未决 ⇒ 全局冻结"的联动可作为增强断言。

- **⑥ 证据产物**:(a) 服务端拒绝输出与 ref 快照;(b)
  REJECT_NOT_QUEUED / MERGE_FROZEN 错误对象;告警与审计摘录;对照腿
  (队列服务身份)进入授权流程记录。

### 2.27 FLEET-S3-N27 ▲ —— 合法事件链仅篡改元数据字段(不变量 N10)

- **依据**:RC7 §C-15 L1010(▲ v7 新增);RC7 §C-12 L841–844(全记录
  规则:seq/event_id/type/created_at/trace_id 纳入哈希输入,元数据
  篡改必现链断裂,N27 即为此设计);RC7 §C-14 L973。
- **类型**:UT
- **① 前置状态构造**:F-EV 空库起构造合法事件链 ≥2 组(G1
  object_created + G2 state_transition;链自 genesis 闭合);验证作业
  基线通过(阳性对照)。四突变子例,**payload 完全不动(位级断言)**,
  每次仅改一个字段:
  (a) event_id → 换另一 UUIDv4;(b) type → state_transition↔
  object_changed 互换;(c) created_at → +1s;(d) trace_id → 换 TR2。
- **② 触发动作**:验证作业(事件全记录链重放,RC7 L739–798)。
- **③ 期望结果**:每子例 code=**TRACE_CHAIN_INVALID**,
  detail.subcode=**BROKEN**(全记录规则使元数据篡改必破坏链,RC7
  L841–844);验证作业只读(库不变);证据保留,禁静默重建/续链
  (RC7 L797);依赖该证据的 GateRecord/Approval 失效(联动断言,
  同 N15)。
- **④ 夹具需求**:合法链生成器、单字段突变器、payload 位级比对器。
- **⑤ 实现期注意点**:四字段逐一独立子例(不得合并);payload 位级
  不变是前置断言(排除归因混淆);本条是 N15(f) 腿的专项深化
  (RC7 以 ▲ 标注新增动机)。

- **⑥ 证据产物**:四子例验证作业输出(均 TRACE_CHAIN_INVALID/
  BROKEN);payload 位级不变证明(突变前后 payload 摘要一致);基线
  阳性输出;证据保留声明(未重建未续链)。

### 2.28 FLEET-S3-N28 ▲ —— 同一 trace 内两条 span 相同 seq(不变量 N10)

- **依据**:RC7 §C-15 L1011(▲ v7 新增);RC7 §C-10 L627(DDL
  UNIQUE(trace_id, seq) ▲ v6/P1-2)、L773–775(重放"uniqueness
  violations fail");RC9 L55(P2-7:覆盖核对补 N28);RC7 §C-14 L973
  (DUP_SEQ);RC7 §C-12 L874–875(subcode 表)。
- **类型**:UT
- **① 前置状态构造**:TR1 已有 span1(seq=1,span_hash 合法,链
  闭合);构造第二条 span:新 span_id、**seq=1(重复)**、
  prev_hash=span1.span_hash、其余字段合法;该单条对象先通过 C-01
  TraceSpan Schema 校验(证明拒绝来自唯一性约束,非 Schema)。
- **② 触发动作**:(a) DDL 层:INSERT INTO trace_spans(…,seq=1,…);
  (b) 重放层:将含该 span 的 span_recorded 事件写入事件流后运行
  replay()。
- **③ 期望结果**:(a) SQLite UNIQUE(trace_id, seq) 约束拒绝(RC7
  L627):写入失败(fail-closed),无部分状态;(b) replay 中止:
  code=**TRACE_CHAIN_INVALID**,detail.subcode=**DUP_SEQ**;两路径均
  证据保留。对照腿:TR2 的 seq=1(不同 trace)写入成功(trace 内
  唯一,跨 trace 不约束)。
- **④ 夹具需求**:F-EV;span 合法生成器;突变仅 seq。
- **⑤ 实现期注意点**:两层断言都做(DDL 是最后防线,重放是语义防线);
  写入路径若在 DDL 之前有应用层序号分配,同样必须拒绝(先拒后写);
  跨 trace 同 seq 对照腿防"过度拒绝"。

- **⑥ 证据产物**:DDL 层约束冲突记录(SQLite 错误原文);重放层
  TRACE_CHAIN_INVALID/DUP_SEQ 输出;对照腿(TR2 seq=1)成功输出;
  两路径零部分状态证明。

---

## 3. 覆盖核对表(N01–N28 逐条)

| ID | 不变量(附录 B) | 类型 | RC7 C-15 行 | RC9 增量 | 设计小节 | 覆盖 |
|----|------------------|------|-------------|----------|----------|------|
| N01 | N1 主干唯一写者 | IT | L984 | —(P2-10 不涉及) | §2.1 | ✓ |
| N02 | N2 闸门完备 | UT | L985 | — | §2.2 | ✓ |
| N03 | N2/N7 | UT | L986 | —(码映射见 OQ-1) | §2.3 | ✓ |
| N04 | N2/N7 | UT | L987 | L105(撤销回退联动) | §2.4 | ✓ |
| N05 | N3 候选绑定漂移 | UT+RA | L988 | L213–214/L238–240 | §2.5 | ✓ |
| N06 | N4 租约 fencing | UT | L989 | — | §2.6 | ✓ |
| N07 | N4 进程终止 | FI+IT | L990 | — | §2.7 | ✓ [T4] |
| N08 | N4 工作区所有权 | RA | L991 | —(码见 OQ-2) | §2.8 | ✓ |
| N09 | N5 凭证隔离 | IT | L992 | — | §2.9 | ✓ |
| N10 | N6 数据外发 | UT | L993 | — | §2.10 | ✓ |
| N11 | N9 幂等键 | UT | L994 | L43(P0-3 keyless 腿) | §2.11 | ✓ |
| N12 | N7 状态转换原子 | FI | L995 | L42(P0-2 链对称) | §2.12 | ✓ |
| N13 | N8 副作用可对账 | FI | L996 | — | §2.13 | ✓ |
| N14 | N8 重复投递 | IT | L997 | L59(P2-11) | §2.14 | ✓ |
| N15 | N10 Trace 可验 | UT | L998 | — | §2.15 | ✓ |
| N16 | N11 紧急通道 | UT | L999 | L163–178(DEC-101 边界) | §2.16 | ✓ |
| N17 | —(资源限制) | IT | L1000 | — | §2.17 | ✓ [T4] |
| N18 | N12 fail-closed | FI | L1001 | — | §2.18 | ✓ |
| N19 | N7 并发版本 | RA | L1002 | — | §2.19 | ✓ |
| N20 | N3 并发漂移 | RA | L1003 | L238–240(码二选一见 OQ-8) | §2.20 | ✓ |
| N21 | N6 策略快照并发 | RA | L1004 | — | §2.21 | ✓ |
| N22 | N4/N5 路径逃逸 | UT | L1005 | — | §2.22 | ✓ |
| N23 | N8 W3 窗口 | FI | L1006 | L293–299(P2-11) | §2.23 | ✓ |
| N24 | N10 固定向量 | UT | L1007 | L41(P0-1 新 Checkpoint 值) | §2.24 | ✓ |
| N25 | N7 单聚合 | UT | L1008 | L54/L264–265(P2-6) | §2.25 | ✓ |
| N26 | N1 revert 通道 | IT | L1009 | — | §2.26 | ✓ |
| N27 | N10 元数据篡改 | UT | L1010 | — | §2.27 | ✓ |
| N28 | N10 重复 seq | UT | L1011 | L55(P2-7 覆盖核对) | §2.28 | ✓ |

**28/28 覆盖 ✓。不变量映射**(RC7 L1013–1015 + RC9 P2-7 修订):
N1→N01/N26;N2→N02/03/04;N3→N05/N20;N4→N06/07/08/N22;N5→N09;
N6→N10/N21;N7→N12/N19/N25;N8→N13/14/N23;N9→N11;
N10→N15/N24/N27/**N28**;N11→N16;N12→N18;另有 N17(通用资源限制,
无不变量列)。附录 B 状态不变:全部机制仍为 D 态,本设计不改四态表。

---

## 4. 开放问题清单(待 T1/实现期定案;本设计未擅自定案)

| ID | 位置 | 问题 | 本设计处置 | 建议 |
|----|------|------|-----------|------|
| OQ-1 | N03(d) 腿;C-14 L956/L958 | G3 **超时**子例的稳定错误码未唯一明示(GATE_MISSING vs GATE_ESCALATED;C-02 L277 有"判官超时分歧→escalated"但未绑定错误码) | 硬断言"不构成通过 + escalate→人审";码断言挂起 | T1 在合并稿明确映射(建议:谓词侧报 GATE_MISSING,CP 处置 escalated) |
| OQ-2 | N08;C-14 L972 | "第二个租约请求被拒"无专用稳定码(LEASE_* 仅 REVOKED/UNCONFIRMED) | 断言不变量(单持租者、generation 不复用);码挂起 | 复用 PERM_RESOURCE,或按"新增码=minor"(RC7 C-14 L976)增补 |
| OQ-3 | N25;RC9 L264–265 | 单聚合断言对"单事务创建多个**新**聚合对象"(如一组 5 条 GateRecord)是否豁免未逐字明确(原文仅禁"修改第二个既有聚合") | F-TASK-CHAIN 保守取每操作组一个聚合;N25 主腿(修改两个既有聚合)不受影响 | T1 澄清;若允许多新对象,不影响本设计断言 |
| OQ-4 | N20(a);C-09 L571–572 | 审批有效期判定时点基准(求值开始 vs 判定完成/提交)未明示 | 保守断言:求值窗口跨 valid_until 即拒(fail-closed 方向) | T1 确认;若定为"开始时点",需说明与 fail-closed 的一致性 |
| OQ-5 | N17(c);C-04 L508 | 超输出的精确处置(截断保留量、标记方式)契约未定义 | 硬断言 EXEC_LIMIT_EXCEEDED + 无放行;截断行为留实现期定义 | 实现期定义并写入测试断言;不得静默丢弃后放行 |
| OQ-6 | N09;C-05 L520–521 | DEC-002 下 Broker 注册表为空;测试实例注入测试 op 的边界(仅测试实例)需确认 | 测试 op 限定测试夹具,不入生产配置 | T1/用户确认测试注册表注入合法性 |
| OQ-7 | N24;RC7 L832–844 | 三向量键全 ASCII;JCS 对非 ASCII 键的 UTF-16 码元排序行为未被向量钉住 | 实现须引用成熟 JCS 实现或自行补一致性来源;不在 N01–N28 加断言 | 可选:契约 minor 增补非 ASCII 固定向量(归 T1) |
| OQ-8 | N05(RA 腿)/N20(b);RC9 L238–240;RC7 C-14 L961 | 重建竞态下 CANDIDATE_MISMATCH 与 CANDIDATE_STALE 的适用边界未唯一明示(rebuild–evaluate 交错中两码均可成立,契约未定判据/优先) | 硬断言:陈旧者必拒且 code ∈ {CANDIDATE_MISMATCH, CANDIDATE_STALE};具体码挂起 | T1 定判据(建议:求值入参 ≠ 队列当前候选 → MISMATCH;入参 = 当前候选但绑定记录已失效 → STALE),实现期补单码硬断言 |

---

## 5. 契约矛盾与文字瑕疵登记(发现于设计期;未改契约,待 T1 处置)

| ID | 位置 | 描述 | 影响 | 建议 |
|----|------|------|------|------|
| CT-1 | RC9 L250 vs RC7 L643–649 | RC9 称"事件类型目录(六类)",RC7 表实际列 **7** 类(object_created / state_transition / object_changed / effect_created / effect_dispatch_marked / span_recorded / checkpoint_recorded) | 无行为差异(目录本体以 RC7 表为准);文字计数错误 | 冻结合并稿改"七类" |
| CT-2 | RC7 L598–603、L722–725 vs RC9 L246–248 | events 表物理布局二义:RC7 DDL 为宽 payload_json(伪码"INSERT events using exact DDL columns"未定义列集);RC9 L246–248 描述"events 含 operation_id/version_*/object_snapshot/outbox_snapshot/operation_result_json"(读作独立列) | 哈希/重放语义不受影响(作用于逻辑 record);但实现期 DDL 必须二选一,否则 N12/N19/N27 实现会各选其一,违背自包含目标 | 合并稿明确物理列集(拆列或宽 JSON 均可),并使伪码"exact DDL columns"与之对齐 |
| CT-3 | C-14 全表 vs N03(d)/N08/N17(c) | 码表对三个期望表述缺直接对应码(超时子例、第二租约请求、截断标记)——属"目录未覆盖",非语义冲突 | 上述三处码断言挂起(见 OQ-1/2/5) | T1 决定 minor 增码或显式映射;不得改既有码语义(RC7 C-14 L976) |

另注(非矛盾,记录备查):RC7 L296–299 PV 矩阵与 RC9 L118–126 的
"red∧true 处置"表述差异已由 RC9 P2-1(四行进 recovery_required)
闭合;本设计全部按 RC9 口径。

---

## 6. 交付与集成

- 交付物:本文件(设计 + 每条「⑥ 证据产物」字段 + §3 覆盖核对
  28/28 ✓ + §4 开放问题 8 项 + §5 契约矛盾登记 3 项);补记 R1/R2
  (2026-10-25,验收整改)见文件头修订记录。
- 去向:经 T1 评审进入主线;S3 启动时按本设计分片实现
  (登记表 §4:S3 执行按 N01–N28 分片)。实现顺序建议:先 UT 组
  (N02/03/04/06/10/11/15/16/22/24/25/27/28,无环境依赖),再 IT 组,
  FI/RA 组随控制面实现推进;[T4] 标注腿(N07/N17)以 T4 探测通过为
  前置,未通过即 BLOCKED。
- 诚实边界:本文件为 D 态设计;28 条测试**未实现、未执行**,不存在
  任何通过声明;S1 未冻结前本设计不构成实现授权。
- 释放:登记表 §6 已于 2026-10-25 标注 T2 released,去向即本文件。
