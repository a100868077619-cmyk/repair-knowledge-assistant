# 舰队 S2–S6 剩余阶段 · 并行开发提示词集(v1.0)

- 用途:S1 冻结收口后,剩余阶段的并行开发提示词;每份供一个全新对话
  直接复制使用
- 前提核验:每份内含《统一前提》;任一不满足立即停止并报告业务负责人
- 工作包并行结构:P0 收口 →(P1 ‖ P3)→ P2 →(P4 ‖ P5)→ P6 → S3 → S4 → S5 → S6
- 模块包路径:`packages/fleet_control/fleet_control/<module>.py` + `tests/`

## 统一前提(所有 S2/S3 提示词内嵌;任一不满足即停)

```
① docs/design/dev-fleet-orchestration-contracts-v1.0.0.md 存在(S1 冻结合并稿,由 P0 产出)
② 路线图 §25 指针指向 v1.0.0,且 §34 后记录含 DEC-101 裁决结论
③ DEC-003 已冻结(试点 24 任务清单获业务负责人批准)
④ 本会话已在并行轨道登记表 §6 认领对应工作包
```

(各提示词正文见本文件下方章节;与对话中发放版本一致。)

---

## P0 · S1 收口(冻结执行,依赖:外部终审结论 + 业务负责人批准)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
角色:舰队 T1 收口会话。
前置核验(任一未满足 → 停止,仅在路线图登记当前状态并报告):
① 外部交叉评审对 RC7+RC9 的终审结论已出(通过,或带修订清单);
② 业务负责人已明确批准冻结(引用其原话/记录)。
任务:
1. 若终审带修订清单:逐项闭合(修契约 → 版本号递增 → 向量复算 → 路线图
   登记)后回外部评审复核,不得自行判定闭合;
2. 终审通过且已获批:将 RC7(base)与 RC9(增量)合并为单文件自包含的
   docs/design/dev-fleet-orchestration-contracts-v1.0.0.md —— 纯机械合并,
   不引入任何新语义,冲突即停;
3. 路线图:§25 指针指向 v1.0.0;新增"§37 S1 冻结记录"(终审结论、批准
   原文引用、N1–N12 达 C 声明、合并稿路径);
4. 并行轨道登记表:S2 各工作包状态改 ready。
纪律:不写实现代码;不改 RC1–RC9 历史文件;不提交不推送(按当轮指示)。
产出:v1.0.0 合并稿、§37 记录、登记表更新。
```

## P1 · S2-Wave A EventStore(关键路径第一包)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:读并行轨道登记表,认领 S2-P1(EventStore)。
必读:冻结契约 v1.0.0 §C-10 全文、§C-01、§C-12;路线图 §8;S3 测试设计中
N11/N12/N19/N25 对应设计条目。
所有权(写):packages/fleet_control/fleet_control/event_store.py 与
packages/fleet_control/tests/ 下本包测试文件。注意:仓库已有先行垂直切片
event_store.py,须按冻结契约逐条对照重构,不得沿用未经验证的假设。
任务:实现 EventStore 模块——七表 DDL 与迁移脚本;commit_transition
(幂等查找先于版本检查、单聚合断言、Effect 创建豁免、完整事件记录哈希链、
chain_head 初始化与逐事件推进、operation_result 仅组终事件);确定性重放
(事务分组校验、全量快照采纳、四表重建、投影一致性比对、临时库原子替换)。
DoD:模块单测 + N11/N12/N19/N25 对应契约测试全绿;全部 fail-closed 路径
有测试;崩溃注入重放一致性有证据;相关不变量标 I 态证据。
【统一前提核验】见 fleet-s2-s6-prompts-v1.0.md;任一不满足立即停止并报告。
纪律:独立分支 + worktree;只写所有权路径;发现契约矛盾 → 登记待决并停;
提交按业务负责人当轮指示,不推送。
```

## P3 · S2-Wave A Policy Engine + Budget Manager(可与 P1 并行)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P3。
必读:契约 §C-03(权限矩阵/求值序/五拒绝码/全判定审计)、§C-14;路线图 §8。
所有权(写):fleet_control/policy_engine.py、budget_manager.py + tests。
任务:Policy Engine——默认拒绝、deny>allow>默认、五拒绝码、每次判定
(allow/deny)追加审计;Budget Manager——四要素预算、扣减、熔断。
DoD:权限矩阵全表判定测试;审计断言;STORE/POLICY 不可用 fail-closed
测试;I 态证据。
【统一前提核验】同 P1。
```

## P2 · S2-Wave B Task Controller + Lease Manager(依赖 P1)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P2。
必读:契约 §C-01(Task/Lease Schema)、§C-02(全转换表)、§C-08(接管五步);
S3 设计 N06/N07/N08 条目。
所有权(写):fleet_control/task_controller.py、lease_manager.py + tests。
任务:Task FSM——全转换表逐行实现、expected_version 乐观并发、证据校验、
状态迁移定义(state 属性变更限定);Lease Manager——8 态机、generation
单调、心跳 TTL、接管五步顺序强制、证据束。
DoD:全转换表逐行测试(含全部非法转换拒绝);接管顺序与不可跳步测试;
LEASE_* 错误路径;I 态证据。
【统一前提核验】同 P1。
```

## P4 · S2-Wave C Workspace + Exec Gateway + Credential Broker(依赖 P2)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P4。
必读:契约 §C-04(ExecSpec/ParamField/注册表载入五步)、§C-05、§C-08;
S3 设计 N06/N07/N09/N17/N22 条目;fleet-wsl-probe-plan-v0.1.md(P1–P5)。
所有权(写):fleet_control/workspace_manager.py、exec_gateway.py、
credential_broker.py + tests。
任务:Workspace Manager(worktree/分支/冻结/证据束);Exec Gateway——
六步前置校验序、argv 直派不经 shell、namespace、fencing 代次、realpath、
CAS 写守卫;Credential Broker——op 注册表、脱敏、永不回原始凭证。
DoD:EXEC_* 全错误码路径测试;先拒后执行断言(拒绝时零进程派生);
Broker 零泄漏测试;I 态证据。注:namespace/cgroup 实际生效依赖 WSL 探测
结果,探测通过前执行层按 dry-run 工具集运行。
【统一前提核验】同 P1。
```

## P5 · S2-Wave C Gate Engine + Merge Controller(依赖 P2)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P5。
必读:契约 §C-06/C-07/C-09(谓词八项)、§C-02(PV 矩阵/专用转换);
S3 设计 N01–N05/N20/N26 条目。
所有权(写):fleet_control/gate_engine.py、merge_controller.py + tests。
任务:GateEngine(G0–G4 执行器编排、GateRecord 绑定五元组、失效矩阵);
MergeController(候选构建、谓词八项求值、唯一主干出口、revert 补偿
Effect 化、PV 五组合处置)。
DoD:谓词八项逐项正反测试;PV 五组合处置测试;候选漂移矩阵测试;
GATE_STALE_RECORD/CANDIDATE_MISMATCH 触发测试;I 态证据。注:
server_protection=unknown 期间真实合并必须 fail-closed 拒绝(dry-run
预览除外)——该行为本身是测试项。
【统一前提核验】同 P1。
```

## P6 · S2-Wave D Trace Collector + Effect Reconciler(依赖 P1)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P6。
必读:契约 §C-11/C-12/C-13;S3 设计 N13/N14/N15/N23/N24/N27/N28 条目。
所有权(写):fleet_control/trace_collector.py、effect_reconciler.py + tests。
任务:Trace Collector(span/checkpoint 记录、全记录哈希链、锚点三层、
验证作业);Effect Reconciler(派发标记、五窗口对账、受限恢复六检查、
退避 min(30s×2^n,1h)、unknown 从严)。
DoD:三向量复算测试(N24,逐字节);链篡改检测(含 N27 元数据篡改);
五窗口崩溃注入;unknown 不重发测试;I 态证据。
【统一前提核验】同 P1。
```

## P7 · S3 测试实现与探测执行(依赖 P1–P6 全部完成)

```
项目根目录:/home/hj/projects/repair-knowledge-assistant
第一步:登记表认领 S2-P7/S3。
必读:冻结契约全量;fleet-s3-test-design-v0.1.md(28 条设计);
fleet-wsl-probe-plan-v0.1.md(P1–P5);路线图 §9。
所有权(写):packages/fleet_control/tests/integration/、探测执行记录、
S3 报告。
任务:按设计实现 28 条负向测试并全部执行;执行 WSL P1–P5 探测(本轮
获授权执行,结果入环境指纹);故障注入(N07/N12/N13);产出 S3 报告
(N1–N12 → I 态逐条证据 + 缺陷清单)。
DoD:28/28 实现且通过;探测结果登记;N1–N12 全部 I 态;报告入 reports/;
任何测试失败 → 登记并修复复验,不得放宽断言。
```

## P8 · S4 影子试点执行(门控:依赖 P7 出口 + DEC-003 冻结 + 预算批准)

```
前提核验(任一缺 → 停):S3 报告经签收;DEC-003 冻结记录;试点预算获
批准;金标准评审人就绪。
任务:按路线图 §10 与已冻结的 24 任务清单执行 72 次运行(三臂、同
base_commit、臂间隔离、随机序、盲评);产物只进隔离分支;全量人工审查;
按 §10 指标清单记录并出报告(95% 置信区间;不报点估计)。
DoD:72 次运行全部可追溯;报告入 reports/;无未处置安全事件;超预算/
超时记失败不放宽。
```

## P9 · S5 受控试点执行(门控:依赖 P8 报告签收 + DEC-004 配置授权)

```
前提核验(任一缺 → 停):S4 报告经业务负责人签收;DEC-004 授权并完成
分支保护配置(rulesets 非空已核验);WIP_limit 与预算冻结;非生产仓库
就绪。
任务:按路线图 §11 执行受控试点(≤10 会话、WIP 6–8、100% 人审、G0–G5
全开);完成四类演练(进程中断/控制面重启/SQLite 恢复/outbox 对账);
验证服务端拒绝队列外写入;出运行验收报告。
DoD:不变量 A 态或书面接受剩余风险;§11 六项验收全过;S6 由业务负责人
逐级另行批准(无开发提示词,S6 是决策流程:六面板报告 → 逐级批准 →
可停可退)。
```
