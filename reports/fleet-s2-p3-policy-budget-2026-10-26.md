# S2-P3 执行报告 —— Policy Engine + Budget Manager(2026-10-26)

- 轨道:**S2-P3**(并行轨道登记表 §6 第 129 行预登记;开工即认领生效,
  本报告/提交自标识 S2-P3)
- 工作树:`/home/hj/projects/rka-fleet-p3`(分支 `fleet/s2-p3`,基于
  a715826;独立 worktree 隔离,符合登记表 §1.1 建议)
- 状态:实现与测试完成;一笔提交于 `fleet/s2-p3`,未推送
- Python 运行时:主仓绝对路径 `/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`(3.14.4)

## 1. 统一前提核验(①–④,只读核验,全部通过)

| # | 前提 | 核验结果 |
|---|------|---------|
| ① | `docs/design/dev-fleet-orchestration-contracts-v1.0.0.md` 存在 | ✓(1237 行,含 v1.0.1 patch 补注) |
| ② | 路线图 §25 指针指向 v1.0.0,且 §34 后记录含 DEC-101 裁决 | ✓(§25「现行契约见 …v1.0.0.md(v1.0.0 正式版…)」;§35 登记批准与 DEC-101=A;契约 C-02 DEC-101 登记块「已裁决 A」) |
| ③ | DEC-003 已冻结 | ✓(路线图 §35「DEC-003 冻结——试点任务清单 24 任务…整体生效」;登记表 §6 2026-10-26 `dec003-frozen` 行) |
| ④ | 登记表 §6 已有本包登记 | ✓(§6 末行 S2-P3 `pre-registered`,预计产出与本次一致) |

## 2. 所有权与产出物(未越界)

写:`packages/fleet_control/fleet_control/policy_engine.py`(新)、
`budget_manager.py`(新)、`tests/test_policy_engine.py`(新)、
`tests/test_budget_manager.py`(新)。
落档(§0 规则 8 与预登记授权的共享追加路径):本报告、登记表 §6 released
行、路线图尾部新章节 §38。
未触碰:`event_store.py`(P1 所有权)、`fleet_control/__init__.py`(包级
文件不属本包所有权列,见 §6 遗留项)、禁入区全部文件、用户记忆文件。

## 3. 实现摘要(全部对照冻结契约)

### 3.1 PolicyEngine(§C-03 + 架构 §2.2 权威矩阵)

- **默认拒绝求值序**(模块 docstring 与实现一致,逐步可测):
  ① 可用性(STORE/POLICY 不可用 → fail-closed,无任何 allow 可能)
  → ② 请求校验(未知主体 PERM_ROLE / 未知资源 PERM_RESOURCE / 畸形
  operation 或 context PERM_CONDITION)→ ③ §2.2 硬禁令(自批准、改自身
  权限、放宽验收、FastLane 绕谓词、BG 自审;一律 PERM_CONDITION+告警,
  压倒一切规则与授权)→ ④ BG 身份门(启用→时间盒(≤4h,超长声明钳制
  从严)→强制理由;PERM_ENV/PERM_EXPIRED/PERM_CONDITION+告警)→
  ⑤ 显式 deny 规则(deny > allow > 默认)→ ⑥ allow 候选(矩阵格优先,
  规则按 rule_id;allow 规则落在 ✗/— 格 = 冲突,从严拒绝并登记)→
  ⑦ 默认拒绝 PERM_ROLE(唯一候选为过期规则时报 PERM_EXPIRED)。
- **五拒绝码**全覆盖:PERM_ROLE(角色无此授权)、PERM_RESOURCE(范围
  不符:非本 worktree/非合并队列/越 Squad/无 job 授权)、PERM_ENV
  (环境:出口白名单不匹配、模型外发结构性关闭[DEC-002 默认]、BG 未
  启用、冻结策略不允许)、PERM_EXPIRED(BG 时间盒过期、规则 ttl 过期)、
  PERM_CONDITION(缺理由、自批准/自审/自改权限/放宽验收、FastLane 绕
  谓词、非事后核验期)。
- **全判定审计**:每次判定(allow/deny)在同一事务追加恰好一条
  append-only 审计(actor/action/detail/policy_version;UPDATE/DELETE 由
  触发器 ABORT);审计写失败 → STORE_UNAVAILABLE,判定结果**不予返回**
  (无审计不判定)。POLICY_UNAVAILABLE 的拒绝本身也入审计;STORE 不可
  用时无从记录(docstring 已声明)。
- **control_plane 别名**:按 §C-10 解析为 platform_service 求值,审计
  actor 保留原名;**FastLane** = human + lane=fastlane(§4.6:同队列同
  谓词、仅人审加急,`expedited` 入审计,不新增任何授权)。
- **规则层**:规则对象 `{rule_id, policy_version, subject, resource,
  operation, effect, conditions[], reason_code?, valid_until?}`(RC1/RC2
  C-03);装载时全量再校验(未知 subject/resource/条件旗标/坏 JSON →
  POLICY_UNAVAILABLE);每次判定事务内读策略快照,无缓存(N21 无撕裂读)。
- 权限矩阵为架构 §2.2 的逐格转录(常量表),资源枚举 11 项与 §C-03 一致。

### 3.2 BudgetManager(§C-01 budget + 路线图 §8)

- **四要素**:`max_tokens / max_cost{amount,currency} / max_wall_ms /
  max_attempts(1..10)`,校验与 C-01 JSON Schema 约束逐条一致。
- **扣减**:`charge`/`begin_attempt` 全有或全无(先全要素校验后入账,
  溢出则零入账);成本用 Decimal 累计,无浮点漂移;确定性溢出子码
  TOKENS/COST/WALL_MS/ATTEMPTS(detail.subcode 约定,§C-14 风格)。
- **熔断**:任一溢出 → 断路器打开(trip 入账),此后一切花费请求
  BUDGET_TRIPPED 拒绝(路线图 §8「不为完成率无限重试」;§C-02 预算尽
  → failed 由 Task Controller 消费本状态)。
- **展期**:仅接受 PolicyEngine 对 `budget.adjust` 的 allow 判定对象
  (policy_version 匹配、subject==actor);lead 受 §2.2「Squad 内 ±20%」
  逐要素封顶(恰 20% 通过,20.01% 拒绝);币种变更拒绝(非调整,需新
  预算);展期清除熔断并留痕(ledger:charge/reject/trip/extend 全记录)。
- 切片限制(明示,无伪装持久化):状态仅在实例内存;持久预算台账属
  Task Controller / EventStore 范围(P1/P2)。

## 4. DoD 证据

### 4.1 权限矩阵全表判定测试

`test_policy_engine.py::MatrixTableTest.test_full_matrix_judgments_with_audit`:
**118 行**期望表(50 allow / 68 deny)逐行断言 decision+code,覆盖 §2.2
全部 10 行能力 × 6 主体 × 各限定词路径 + control_plane 别名 3 行 + 未知
主体/资源/畸形输入 4 行;同测试内断言审计行数 == 判定数(每次判定恰好
一条)且逐行核对 actor/action/policy_version/resource/operation/decision。
五拒绝码在表中全部出现
(`test_every_rejection_code_exercised`)。

### 4.2 审计断言

- 恰一条/判定:`AuditTest.test_every_judgment_appends_exactly_one_record`;
- 记录形状(含 trace_id、seq):`test_audit_record_shape`;
- append-only(UPDATE/DELETE 均 IntegrityError):
  `test_audit_log_is_append_only`;
- control_plane 别名留原名:`test_control_plane_alias_audited_under_original_name`;
- deny>allow、冲突登记、ttl 过期、条件不满足不触发、逐判定策略快照:
  `PrecedenceTest` 5 条;
- FastLane 告警/加急属性入审计:`HardProhibitionTest`、
  `MatrixTableTest.test_fastlane_expedite_is_recorded_but_grants_nothing_new`。

### 4.3 STORE/POLICY 不可用 fail-closed(N12 / §C-14 / S3 设计 §2.18 切片版)

`FailClosedTest` 7 条 + `AuditTest.test_policy_unavailable_judgment_is_itself_audited`:
无策略安装 / 活动版本未知 / 规则 JSON 损坏 / 规则引用未知资源 →
POLICY_UNAVAILABLE(retryable=是、freeze=是,属性断言);库文件构造期
损坏、初始化后损坏、审计表被删 → STORE_UNAVAILABLE;断言不可用期间
**不产生任何 allow 审计记录**(无降级放行)。错误对象语义按 §C-14
三码行(retryable=是(退避)、触发全局冻结=是)实现于
`PolicyUnavailableError.retryable/.freeze`。

### 4.4 I 态证据(不变量 D/C → I:本切片范围内已实现并有负向测试)

| 不变量 | 本包实现 | 证据(测试) |
|--------|---------|--------------|
| **N11 紧急通道受控** | BG 身份门(启用/≤4h 钳制/强制理由/禁自审)+ FastLane 同谓词 | `BreakGlassTest` 8 条:disabled→PERM_ENV、无上下文→PERM_CONDITION、过期→PERM_EXPIRED、超 4h 钳制(过期/未过期两态)、缺理由→PERM_CONDITION、自审→PERM_CONDITION、三次拒绝均审计含告警;`HardProhibitionTest.test_fastlane_predicate_bypass_denied_with_alert`。S3 设计 §2.16 (c)(d) 纯函数路径已就位;((a)(b) 腿=REJECT_NOT_QUEUED/服务端拒绝,属合并队列/服务端强制范围,非本包) |
| **N12 失败关闭** | STORE/POLICY 不可用绝不放行 | §4.3 全部 8 条;错误不可复用时判定结果一并丢弃(审计失败→STORE_UNAVAILABLE) |
| N9(幂等)/N21(策略快照) | 逐判定事务内读策略,无缓存 | `PrecedenceTest.test_policy_snapshot_is_read_per_judgment`(判定间装规则,第二次判定即生效) |

注:I 态限定于本切片判定函数范围;端到端故障注入(N18 FI 型)、服务端
强制与真实 BG 通道属 S3/P4+ 范围,C 态声明不变。

### 4.5 测试结果

```
$ .venv/bin/python -m unittest packages.fleet_control.tests.test_event_store \
    packages.fleet_control.tests.test_negative_subset_c10_c12 \
    packages.fleet_control.tests.test_policy_engine \
    packages.fleet_control.tests.test_budget_manager
Ran 80 tests in 0.149s   OK
```

新增 52 条(policy 37 + budget 15);既有 28 条(event_store 11 +
负向子集 17)全绿,无回归。主仓对照:检索回归
`packages/retriever/tests/test_local_retriever` 24/24 OK(见 §6 环境注)。

## 5. 契约矛盾与待决登记

- 未发现契约内部矛盾;未新增 §C-14 主码(预算侧用切片本地码
  BUDGET_*,与 event_store 切片先例一致;UNAVAILABLE 三码沿用 §C-14)。
- 实现取舍(非矛盾,提请 T1/主线知悉):①本包自建 `policy_audit`
  append-only 存储而未复用 EventStore 的 `audit_log` 表——因 event_store
  归 P1 所有且其 audit_log 无写入 API;两审计存储的归一建议在 P2/P6
  集成时裁决。②§C-03 未明示「允许规则落在矩阵 ✗/— 格」的处置,按
  「冲突从严并登记」实现为拒绝+审计 conflict 标记。③BG 对 breakglass
  主体**全部**操作生效(从严解读 N11「越权身份均拒绝」),不止 trunk。

> **更正(2026-10-26,业务负责人指令)**:本节原记「未新增 §C-14
> 主码(预算侧用切片本地码 BUDGET_*)」为落档时点事实;四码
> BUDGET_INVALID / BUDGET_EXHAUSTED / BUDGET_TRIPPED /
> BUDGET_AUTHORITY_REQUIRED 已按指令以 minor 修订 **v1.1.0** 正式
> 登记入 §C-14 全量目录(契约 §0「冻结后修订 No.2」与 C-14「新增码
> 补注」),语义以契约为准,「切片本地码」表述自此作废。文件名按
> 头部约定 minor 应更名,本次暂保留 v1.0.0(理由与更名安排见 §0)。

## 6. 环境注记与遗留项

- p3 工作树缺未跟踪数据目录 `data/local-pipeline-demo/`(git 未跟踪,
  仅主仓存在)→ 工作树内检索类回归因缺数据失败,为**既有环境缺口**,
  与本包无关;主仓对照 24/24 OK。建议后续为 fleet worktree 补数据同步
  说明或符号链接约定(留 T0/主线裁决,本包不越权处理)。
- `packages/fleet_control/fleet_control/__init__.py` docstring 仍写
  "only the local SQLite event-store slice",已过时;该文件不属 S2-P3
  所有权列,未改动,提请主线会话更新。
- `model_egress_enabled` 构造参数默认 False,对应 DEC-002 供应商矩阵
  为空、模型外发结构性关闭;生产接线时由环境配置注入。

## 7. 提交

- 分支 `fleet/s2-p3` 一笔提交(代码 4 文件 + 本报告 + 登记表 released
  行 + 路线图 §38);未推送(按舰队纪律)。
- 登记表 §6 released 行已按预登记要求追加;本包至此 released。
