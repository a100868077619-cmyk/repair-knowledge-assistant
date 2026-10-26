# 舰队契约冻结稿(Fleet Contracts)v1.0.0-rc9

- 状态:**已批准冻结并收口(2026-10-25)**;RC7+RC9 已合并为单文件
  自包含 v1.0.0(`dev-fleet-orchestration-contracts-v1.0.0.md`,现行);
  本文件为增量修订历史稿,保留归档,不再作为现行契约阅读入口
- 日期:2026-10-24(终审阻断项定向修订:2026-10-25)
- 取代:v1.0.0-rc7(**RC1–RC7 均保留**;`rc8.md` 系 RC7 的重复副本,
  内容无增量且带同源缺陷,**不纳入版本链**,以本文件为唯一现行候选);
  基准:架构稿 v0.3.3 + roadmap v0.1(含 FLEET-S0-APPROVAL-001)
- 授权依据:FLEET-S0-APPROVAL-001(仅授权契约审查修订;不实现、不运行
  项目代码或测试、不提交推送、不改远端保护配置)
- 变更规则:semver;破坏性 = major;可选新增 = minor;文字 = patch;
  变更带版本与理由并人审;任何智能体不得放宽验收
- 约定:JSON Schema draft 2020-12,format 按断言;时间 RFC3339 UTC;
  Git 对象名 = 40 位小写 hex(sha1,实测);内容摘要/链值 = 64 位小写
  hex(SHA-256);UUID = UUIDv4 正则;规范化 = RFC 8785(JCS);错误码
  见 C-14
- **文档形态(诚实声明)**:本文件是 **RC7 的增量修订稿**,未内联复制
  RC7 的全文 Schema/表格;**必须与 RC7(base)配套阅读**。未修改的
  契约内容以 RC7 为准,本文件仅承载修订与新增。冻结批准时将把
  RC7 + RC9 合并为**单文件自包含的 v1.0.0**(该合并为 S1 收口的机械
  步骤,列入退出条件)

## 现有限制(维持不变)

供应商矩阵空(DEC-002)→ 模型外发关;server_protection unknown → 真实
合并拒;WSL 探测未执行 → 执行层 dry-run;**BreakGlass S1 默认关闭**
(C-02 §DEC-101)。本修订不改变上述限制。

---

## 0. 自 RC7 的修订记录(FLEET-S1-REVIEW-006 复审闭合)

**修订来源**:全新上下文独立评审代理对 RC7 的冻结前复审(只读)发现
**1 项 P0 + 2 项 P1 + 11 项 P2**;本版逐项闭合。向量重算仅为 Checkpoint
一处的**必要**重算(Span/Event 规则与值不变);不构成测试执行。

### P0(复审阻断项)

| ID | RC7 位置(行号) | 修改前问题 | 修改后规则(RC9) | 交叉引用 |
|----|----------------|-----------|-----------------|---------|
| P0-1 | L867–869 vs L250 | **Checkpoint 向量 canonical 缺 `checkpoint_id`**(6 键),而 C-01 required − {checkpoint_hash} = 7 键——该串不可能是任何合法 Checkpoint 的规范化形态,N24"从合法对象重算必一致"不成立 | 向量补 `checkpoint_id = 3f2a9c1e-…3c12` 并重算:canonical 7 键,checkpoint_hash = **f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7**;旧值 b1ec…2c86 作废注明(系按缺字段串计算,哈希本身无误、对象非法) | C-01↔C-12↔C-15 N24 |
| P0-2 | L723 | commit_transition 伪码 `prev_hash: chain_head`,但 **chain_head 无初始化、循环内无推进**——按字面实现同事务全部事件共享同一 prev_hash,重放断言必失败(写入/重放不对称) | 伪码补:链尾初始化(空库 = SHA256("fleet.events.genesis"))+ 循环内 `chain_head := record.hash` 推进;与重放侧 `prev := e.hash` 对称 | C-10↔C-12 |
| P0-3 | L717–718/727/733 vs L792 | **keyless 组 operation_result 写/重放冲突**:伪码无条件附 operation_result 并返回之;重放要求无幂等键组"无 operation_result"——span/checkpoint 等内部操作写入后重放即 fail-closed | operation_result **仅当 idempotency_key 存在时**写入组终事件;keyless 操作直接返回 `{final_version, event_ids}`,不写 operation_result、不建 idempotency 行;写入/重放全线一致 | C-10↔C-11 |

### P1(复审非阻断项,本轮一并闭合)

| ID | RC7 位置 | 问题 | 修复 |
|----|----------|------|------|
| P2-1 | L303 | "PV 矩阵三行"计数错误(实为四行进入 recovery_required) | 改"四行" |
| P2-2 | L351/L358 | 引用"架构稿 §4.5 BreakGlass/FastLane"——§4.5 实为候选漂移矩阵,BG/FastLane 在 §4.6 | 两处改 §4.6 |
| P2-3 | L349 | DEC-101 块标注 "(P1-04,…)" 悬空(本版 P1 表仅 P1-1~3) | 改 "(P1-3,…)" |
| P2-4 | L268–289 vs L663 | "状态迁移"未限定为 state 属性变更,非 state 枚举字段(Session.status 等)归类有解释空间 | 增定义:**状态迁移 = 对象 `state` 属性变更;state_transition 仅适用于具 state 属性的对象(Task/Lease/Effect);其余字段变更一律 object_changed** |
| P2-5 | L625 vs L773 | trace_spans.created_at 来源未指明 | 明确 created_at = e.created_at |
| P2-6 | L966/N25 vs 伪码 | 单聚合断言未出现在写入伪码 | 伪码补显式断言(Effect 创建豁免) |
| P2-7 | L1013 | 覆盖核对漏 N28 | N10→N15/N24/N27/N28 |
| P2-8 | L861 vs C-03 | 事件 actor="control_plane" 不在 C-03 subject 词表 | C-10 增:actor 词表 = C-03 subject;**control_plane 为 platform_service 的执行别名** |
| P2-9 | L268–289 | quarantined 无出边;审批**撤销**(非过期)回退未定义 | 补两行:quarantined→merge_queued/failed/escalated(H 澄清后);awaiting_approval→validating(审批撤销) |
| P2-10 | C-14 三码 | GATE_STALE_RECORD/CANDIDATE_MISMATCH/BROKER_RATE_LIMITED 无正文触发出处 | C-06/C-09/C-05 分别补触发语义 |
| P2-11 | L614 vs L190 | attempts/next_action_at 仅在 outbox DDL,Effect Schema 无此字段,变更事件化关系未明示 | C-10/C-11 明示:retry 调度字段变更经 effect_dispatch_marked/object_changed 事件 + outbox_snapshot 全列承载 |

**登记**:`rc8.md` 为 RC7 重复副本(创建于 18:29,标题仍为 rc7,含同源
缺陷),不纳入版本链;冻结候选以本文件为唯一现行版。

### 0.1 终审阻断项定向修订(2026-10-25)

S1 冻结前定向终审对 RC9 初稿开出 P0×1 + P1×1 + P2-11 澄清;以下为
定向修复记录。RC7 基线文本未改动;三个固定向量声明值不变(§C-12)。

- **P0(终审)**:C-10 初稿 DDL 摘要误列 events 独立列(operation_id/
  version_*/object_snapshot/outbox_snapshot/operation_result_json),写入
  伪码把业务字段置于记录顶层(无 payload 封套),且遗漏
  primary_object_type/primary_object_id——已恢复 RC7 结构:events 列集
  不变,业务字段全部入 payload_json;哈希封套 {seq, event_id, trace_id,
  type, payload, created_at, prev_hash} 不变;补 payload↔payload_json
  规范化/往返规则;重申 operation_id 连续分组、版本链、operation_result
  组终唯一、effect_created↔outbox 一一对应、
  first_result_json=JCS(终事件 operation_result);事件目录计数
  "六类"更正为"七类"(RC7 目录实数)。
- **P1(终审)**:C-04 新增注册表快照版本绑定补充条款:单一版本不变量、
  策略-执行版本一致、版本-内容摘要绑定、失败关闭清单与正反例;
  RC7 载入算法与 ParamField.allOf 强度不变,只收紧不放宽。
- **P2-11(终审重写)**:attempts/next_action_at 明确为 outbox 调度投影
  列(非 Effect Schema 字段);调度更新必须经携带完整 outbox_snapshot
  的持久化事件表达;effect_dispatch_marked 专用于派发前写
  dispatch_started_at;不新增 Effect Schema 字段,append-only 不变。
  按终审口径登记为冻结后 minor 修订,不单独升级为阻断项。

### 0.2 复审阻断项补修(2026-10-25,第二轮)

对 §0.1 修订后 RC9 的定向复审唯一阻断项:commit_transition 写入伪码
在恢复记录结构时遗漏了 RC7 写入侧的事务校验语句。已逐条恢复(对照
RC7 L697/L698/L699–704/L705/L710–711/L719/L720/L727):events.length
≥1;key/digest 同在或同缺;幂等查找显式化(SELECT + deduplicated /
IDEMPOTENCY_CONFLICT 两分支 ROLLBACK,先于版本检查);主对象存在且
version == expected_version(VERSION_CONFLICT);outbox_effects↔
effect_created 一一对应显式 require;循环内 event type/payload schema
校验与事务内最新快照的版本/状态校验;幂等组终事件 new_version ==
最终主对象版本断言。记录结构与哈希封套维持 §0.1 恢复的 RC7 形态,
C-12 与三个固定向量未触碰,RC7 基线未改动。待再次定向复审。

---

## BLOCKED 登记册 / 待确认

| 项 | 状态 | 影响 |
|----|------|------|
| 供应商矩阵 | 空 = DEC-002 待决 | 外发结构性关闭 |
| server_protection | unknown | 真实合并拒绝 |
| WSL 能力探测 | 未执行(S3) | 执行层 dry-run |
| 远端 Git 对象格式 | 本地实测 sha1;sha256 场景待确认 | 届时 major 升级 |
| FLEET-S1-DEC-101 | 待决(C-02 §DEC-101;业务负责人 S2 前裁决) | BreakGlass 启用评估属 S2 门 |
| 默认参数 | 审批 72h/心跳 30s/TTL 120s/退避 30s×2^n≤1h/Trace 180d | 冻结于批准时 |

---

## C-01(S1-001)核心对象 Schema(v7,全文内联;与 RC7 逐字一致)

fleet.objects.v1 全量 $defs **以 RC7 §C-01 为准**(本版未修改任何
C-01 定义;唯一相关变更在 C-12 Checkpoint 向量,P0-1)。

---

## C-02(S1-002)Task 状态机(v9,P2-1/4/9 修订)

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

### FLEET-S1-DEC-101 登记块(P1-3;**仍待决,RC9 未解决本项**)

- **待决描述**:N1"主干唯一写者(日常含人)"与架构稿 §4.6 BreakGlass
  队列外直写例外并存——有意设计但构成表述张力,需业务负责人裁定;
- **裁定选项**:A 维持(BG = N1 显式受控例外)/ B 修订(取消 BG 直写,
  一切修复经 FastLane,架构 §2.2/§4.6/N1 人审修订 + 契约 minor);
- **决策责任**:业务负责人(用户);外部评审仅建议;**任何智能体不得
  代选 A 或 B**;
- **决策时点**:S2 启动前;
- **当前处置**:S1 BG = off,关闭期无冲突行为;契约对关闭/启用两形态
  均有完整定义,裁决不阻塞 S1;不因该决策未决而修改既有架构基线。

---

## C-03(S1-003)权限策略(自包含,同 RC7)

subject ∈ `worker | lead | judge | platform_service | human | breakglass`
(control_plane 为 platform_service 的执行别名,C-10);资源枚举/默认
拒绝求值序/拒绝码五枚举/全判定审计/data_downgrade 限 human 数据责任
角色;规范矩阵 = 架构稿 §2.2(权威),冲突从严并登记。

---

## C-04(S1-004)ExecSpec 与工具注册表(自包含;RC7 全文 + RC9 终审补充)

fleet.exec.v1 全量 $defs(ExecSpec / ParamField 含 allOf 跨字段约束 /
ToolRegistryEntry / ToolRegistrySnapshot)与四工具正式 param_schema
(git_read/test_run/lint/file_edit_local,含 CAS 写守卫)、注册表绑定
规则、载入算法五步、六步前置校验序——RC7 §C-04 基线文本不变,仍逐字
有效。要点重申:全部校验在任何进程派生之前完成(先拒后执行)。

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

## C-05(S1-005)CredentialBroker(自包含;P2-10 补触发语义)

注册表条目与 request_op API 同 RC7;**BROKER_RATE_LIMITED 触发语义**:
Broker 限流器对超频 request_op 拒绝(退避后重试)。永不返回原始凭证;
每次 op 审计。BLOCKED:外部凭证类 op 因 DEC-002 结构性不存在。

---

## C-06(S1-006)GateRecord 生命周期(自包含;P2-10 补触发语义)

仅 GateEngine 真实执行后创建;绑定五元组;失效 append-only;
gate_id=G0–G4;G5 → ApprovalRecord;创建/失效发事件。
**GATE_STALE_RECORD 触发语义**:失效后的 GateRecord 在合并求值中被
引用时返回该码(C-09 谓词①"未失效"检查)。

---

## C-07(S1-007)G5 审批契约(自包含,同 RC7)

judge approve 仅建议;谓词要求的 approve 必须 human;权限核验;自批
禁止;72h 时效;撤销;四元组绑定变化自动失效;试点期免审无效;创建/
撤销发事件。

---

## C-08(S1-008)Lease / Workspace 契约(自包含,同 RC7)

8 态租约机;generation 单调;心跳 30s/TTL 120s,2 次缺失 → revoked;
接管五步(吊销→终止 namespace→确认→证据束→新租约);冻结后拒写;
未知归属数据不删除;证据束试点期永久保留。

---

## C-09(S1-009)VCS 契约(自包含;P2-10 补触发语义)

七操作授权表;合并谓词八项(⑧ 无未解除全局冻结);revert 授权与通道
正交(唯一出口 = 合并队列服务);revert 未决 ⇒ 全局冻结。
**CANDIDATE_MISMATCH 触发语义**:求值时发现 candidate_sha 与队列当前
实际候选不一致(重建竞态)即返回,拒绝沿用旧证据。拒绝码七枚举;合并
后处置按 C-02 PV 矩阵;BreakGlass 见 C-02(S1 关闭)。

---

## C-10(S1-010)EventStore DDL / API / 事件目录 / 重放(v9.2,终审 P0 结构修复 + 复审事务校验补全)

**DDL 与 RC7 完全一致,events 列集不变**:`events(seq, event_id,
trace_id, type, payload_json, prev_hash, hash, created_at)`;objects/
idempotency/outbox/trace_spans/checkpoints/audit_log 同 RC7;trace_spans
含 UNIQUE(trace_id, seq);全部主键列 NOT NULL。RC9 初稿 DDL 摘要曾误列
operation_id/version_*/object_snapshot/outbox_snapshot/operation_result_json
为 events 独立列,作废注明——events 表**没有**这些列。事件全部业务字段
(operation_id、object_type/object_id、actor、version_before/version_after、
from_state/to_state、完整 object_snapshot、适用时完整 outbox_snapshot、
idempotency_key/request_digest、span/checkpoint、终事件 operation_result
与 primary_object_type/primary_object_id)一律构成 payload 对象,规范化
后存入 payload_json。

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

**事件类型目录(七类,同 RC7)与 payload 契约**:同 RC7,增补
(P2-4/8/11;③ 为终审重写;初稿"六类"计数有误,RC7 目录实为七类):
① state_transition 仅适用于具 state 属性的对象(Task/Lease/Effect);
② actor 词表 = C-03 subject 枚举,control_plane 为 platform_service 的
执行别名;③ retry 调度事件语义见下段。S1 禁止物理删除对象行;退役 =
object_changed + 完整快照。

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

**重放算法**:与 RC7 一致——记录结构与哈希封套、全量快照采纳、
operation_id 连续分组校验、keyless 组"无 operation_result"(现与写入侧
对称一致);payload_json 按上文往返规则复验;trace_spans.created_at =
e.created_at(P2-5);其余(临时库原子替换、逐字段比较、禁静默重建)
同 RC7。

---

## C-11(S1-011)Effect 状态机(自包含;P2-11 终审重写)

状态机/派发标记/五窗口/对账规则/受限恢复六检查/终态映射同 RC7 与
C-02 权威表。**P2-11**:attempts/next_action_at 是 outbox 调度投影列
(非 Effect Schema 字段);普通重试调度 = Effect 的 state_transition/
object_changed 事件携带完整 outbox_snapshot 全列表达,禁止绕过事件直写
outbox,重放按快照逐列恢复、与写入投影一致;effect_dispatch_marked
专用于外呼前写 dispatch_started_at(状态仍 intent),与普通调度更新
语义不同、不得混用。confirmed 仅证明已执行,不等于补偿完成;补偿
完成 = reconciled 且主干核验存在。

---

## C-12(S1-012)Trace / 规范化 / 哈希链与固定向量(v9,P0-1)

统一哈希规则与排除表同 RC7。**固定测试向量(三个)**:

```
── 向量 1:Span(不变;值同 RC5–RC7)──
prev_hash = c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588
canonical(span − {span_hash}) =
{"ended_at":"2026-10-24T00:00:01Z","evidence_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","parent_span_id":null,"prev_hash":"c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588","refs":{"lease_generation":1,"task_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c02"},"schema_version":"fleet.trace.v1","seq":1,"span_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c03","started_at":"2026-10-24T00:00:00Z","status":"ok","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01","type":"gate_run"}
span_hash = 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91

── 向量 2:Event(不变;v7 全记录规则,值同 RC7)──
prev_hash = d19c0a191901b03afc7b5ca8cb59f811c624c1297848189af43c0d1811d8bcf3
canonical(record − {hash}) 与 hash 同 RC7 向量 2
hash = a7daa6482f3951705f2940144e57ea7fc6177df5ee12e5093bfb284fe86c2f95

── 向量 3:Checkpoint(v9 修复:补 checkpoint_id;RC5–RC8 旧值
   b1ec…2c86 作废——系按缺字段串计算,哈希无误、对象非法)──
prev_checkpoint_hash = c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95
canonical(checkpoint − {checkpoint_hash}) =
{"chain_head":"7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91","checkpoint_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c12","created_at":"2026-10-24T00:00:02Z","last_seq":1,"prev_checkpoint_hash":"c4d9a25279a7ef264dac263229e8ee2c0b88514442b8381009bb5eaf45720d95","store":"anchor","trace_id":"3f2a9c1e-7b4d-4e8a-9c2f-1d5e7a9b3c01"}
checkpoint_hash = f71391e391a1eedded4e14c207ad3dfd0a3cc047f42757cb546ead18aadb2cd7
```

验证作业、命名规则、锚点三层、诚实边界、D3 限制、访问与保留同 RC7。

---

## C-13(S1-013)数据分类契约(自包含,同 RC6/RC7)

fleet.data.v1 四 $defs 与规则正文同 RC6/RC7(uuid 已内联);供应商
矩阵空 = DEC-002 待决。

---

## C-14(S1-014)错误与超时契约(自包含;P2-10 补三码出处)

全量目录同 RC7(21 组码 + 四特化码,每码 retryable/escalate/冻结触发/
调用方动作)。**出处补注**:GATE_STALE_RECORD 触发于 C-06 失效后求值
引用;CANDIDATE_MISMATCH 触发于 C-09 求值竞态;BROKER_RATE_LIMITED
触发于 C-05 限流。命名规则与超时铁律同 RC7。新增码 = minor。

---

## C-15(S1-015)负向测试规格(v9;**仅规格,未执行**)

28 条(N01–N28)全表同 RC7,语义有效;N24 之 Checkpoint 腿以本版
新向量(f713…2cd7)为准;覆盖核对 N10→N15/N24/N27/**N28**(P2-7)。
**全部 28 条为规格,未实现未执行。**

---

## 验收状态边界

1. RC9 的增量内容已于 2026-10-25 随冻结批准并入 v1.0.0(现行);
2. 28 条负向测试仍为规格,**未实现、未执行**(S3);
3. 独立评审链已闭合(全新上下文复审 → 定向终审 → 五轮定向复审,
  每轮附独立复算证据,reports/s1-terminal-blocker-remediation-*);
4. DEC-101 **仍待业务负责人裁决**(智能体不得代选;S2 启动前);
5. 业务负责人已于 2026-10-25 批准冻结并授权 S2 开发;本文件转为
  历史归档稿,以 v1.0.0 为唯一现行契约。

---

## S1 退出条件核对(v9)

- [x] 所有必需 Schema 与状态机带版本号(fleet.objects.v1 / fleet.exec.v1
  / fleet.data.v1 / trace.v1;本文件 v1.0.0-rc9);
- [x] N1–N12 每条有契约级负向测试定义(28 条);
- [x] 独立评审终审确认(复审 → 定向终审 → 五轮定向复审链闭合,
  每轮附独立复算证据);
- [x] 用户批准契约冻结(业务负责人 2026-10-25 批准;RC7+RC9 合并为
  v1.0.0,N1–N12 达 C);
- [x] 未决安全策略显式阻塞相关功能(外发关/真实合并拒/dry-run/
  BreakGlass 关闭)。
