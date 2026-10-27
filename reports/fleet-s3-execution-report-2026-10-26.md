# 舰队 S3 执行报告(Fleet S3 Execution Report)——S2-P7

- 轨道:**S2-P7(S3 测试 + 探测执行)**;执行会话:ZCode S3 执行会话
  (登记表 §6 认领行 2026-10-26,随本分支提交)
- 授权:业务负责人 2026-10-26「授权」(登记表 §6 s3-authorized 行)——
  28 条负向测试全量实现执行 + WSL P1–P5 探测执行 + 故障注入 N07/N12/N13
- 日期:2026-10-26(执行);报告落档 2026-10-26 UTC
- 实现依据:`docs/design/fleet-s3-test-design-v0.1.md`(R1/R2 已批准)+
  契约 v1.0.0(含 v1.0.1/v1.1.0–v1.4.0 码表增量)+ 架构稿 v0.3.3 §4.3/§5/
  附录 B + `fleet-wsl-probe-plan-v0.1.md`
- 工作树:`../rka-fleet-p7`(分支 `fleet/s2-p7`);所有写入在所有权内
  (`packages/fleet_control/tests/integration/`、探测执行记录、S3 报告),
  唯一例外见 §4 D-01/D-01b(合并面缺陷修复,`merge_controller.py`,
  按 DoD「登记并修复复验」执行,逐字标注出处,请求 T0/P5 复核)

---

## 1. 执行总览(DoD 核对)

| DoD 项 | 结果 | 证据 |
|---|---|---|
| 28/28 实现且通过 | **✅ 28/28**(140 条子测试,单命令复跑 3 次全绿) | `packages/fleet_control/tests/integration/test_s3_full_suite.py`(映射 N01–N28 精确全覆盖,含映射自检测试) |
| 探测结果登记 | **✅ P1/P2/P3/P5 pass;P4 inconclusive;overall BLOCKED** | `reports/fleet/probes/2026-10-26/`(P1–P5 指纹 fleet.probe.fp.v1 + raw 日志 + manifest,sha256 束) |
| 故障注入 N07/N12/N13 | **✅ 全部 legs/points 无失败** | §3 证据文件(3 份 JSON) |
| N1–N12 全部 I 态 | **✅ 11 项 I;N6 I(限定,见 §5 G-01)** | §5 四态表逐条指针 |
| 测试失败 → 登记修复复验,不放宽断言 | **✅ D-01/D-01b 先红后绿**;P5-A2 记录环境怪癖并以**更强的状态断言**替代 | `reports/fleet-s3-d01-red-evidence.json` / `...-green-evidence.json`;§4 |

**回归**:S2 全量舰队套件(discover tests/)394/394 通过(在 merge_controller
修复之后运行,零回归)。全部测试命令使用
`/home/hj/projects/repair-knowledge-assistant/.venv/bin/python`(WSL 仓库
运行时约定;worktree 无独立 venv)。

**28 条分布**:17 条为本次新增实现(`tests/integration/`,本次交付);
11 条(N11/N12/N13/N14/N15/N19/N23/N24/N25/N27/N28)已由 S2 各包按同一
S3 设计交付于 `packages/fleet_control/tests/` 根(所有权不转移、不复制),
由套件索引按路径原位装载复跑——28/28 一次命令全绿。

---

## 2. WSL P1–P5 探测(结果登记)

指纹目录:`reports/fleet/probes/2026-10-26/`(manifest.json 含五指纹
sha256 汇总 bundle)。执行身份:无 passwordless sudo(`sudo -n true` 失败,
按计划 §1 如实记录),root 命令经 **WSL root 桥**(`wsl.exe -d Ubuntu -u root`,
本环境的标准 root 机制)执行;判定式不变,机制偏离逐项记入各指纹 notes。

| 探测 | 判定 | 关键断言 | 备注 |
|---|---|---|---|
| P1 任务级 uid 隔离 | **pass** | A1–A6 全过:三系统身份创建、四目录 0700 属主、跨 uid 读/写/列目录全拒、正控可写、清理净 | fleet-u01/u02/cp 探测后统一销毁(§6 清理) |
| P2 namespace 与 kill-init | **pass** | A1 探测树 ≥4 成员(inner pid==1/uid==0/孤立 /proc);A2 nsenter(-m)仅 lo、仅 ns 内进程;A3 kill-init 后 T_obs≤5s 全灭(含 setsid 孤儿);A4 复检无复现;A5 宿主正控不受影响;A6 清理净 | 机制偏离见 §4 D-ENV-2(reader-relative ns 语义);本轮实测:**杀 fork 出的子进程(真 init)→ 全树即灭** |
| P3 cgroup v2 限额 | **pass** | A0 cgroup2fs+三控制器;A1 pids.max=5 下采样全≤5+fork 报错+归零;A2 128M 分配器 SIGKILL(137)+oom_kill≥1;A3 nr_throttled 增量≥1;A4 组删除+subtree_control 恢复初值 | Q2 根路径;systemd 委托路径另由 N17(b) 独立证实 |
| P4 仅代理可达 | **inconclusive** | S0:nft 与 iptables 均缺失、代理夹具缺位;计划 §0.4 禁现场安装 → 不降级执行 | 升级路径见 §4 D-02;inconclusive≠通过(计划 §0.8) |
| P5 受控 git 入口 | **pass** | A0 HEAD+0700 锁;A1 任务直推被拒且 HEAD/对象库不变;A2 chmod 拒+属主不变;A3 直读拒;A4 外推失败;A5 受控身份正控通;A6 清理净 | 见 §4 D-ENV-1(chown 怪癖)与硬链接修复记录 |

**overall = BLOCKED(P4 一项)** → 按计划 §9 启用判据:
SandboxAdapter / CredentialBroker 维持不启用(现状即 dry-run 工具集
`fleet.tools.dryrun.v1`,无行为变化);BLOCKED 登记册行更新属 T1 集成点,
本报告提请更新:"WSL 能力探测:未执行(S3)" → "P1/P2/P3/P5 pass(2026-10-26
指纹);P4 inconclusive(nft/iptables 缺失,夹具修复后重测)"。
inconclusive 类按计划 §2.1 修复夹具后可直接重测。

**探测后清理**:8 个探测身份(fleet-u01/u02/cp、fleet-n01-*)userdel 移除;
/srv/fleet、/tmp 夹具全清;残留检查为空(§6)。

---

## 3. 故障注入证据(N07/N12/N13)

| 项 | 证据文件 | 结果 |
|---|---|---|
| N07 进程终止/旧代次 | `reports/fleet-s3-n07-namespace-takeover-evidence.json` | FI(杀 init 全树灭+正控存活)/ IT(gen1 提交→COMMIT_STALE_GENERATION,escalate=是,零合并)/ CTR(不可确认→LEASE_UNCONFIRMED→recovery_required)全部 leg_ok |
| N12 提交点崩溃 | `reports/fleet-s3-n12-crash-injection-evidence.json` | I1–I5:回滚至基线+重放闭合+重提交新成功;I6:提交存活+deduplicated 恢复;无失败点 |
| N13 五窗口崩溃 | `reports/fleet-s3-n13-five-windows-evidence.json` | W1–W5 全 PASS(S2-P6 生成器原位复跑,输出同写入 `reports/fleet-s2-p6-five-window-crash-evidence.json`) |

---

## 4. 缺陷清单(本次发现与处置)

### D-01(已修复,先红后绿):合并对 §4.5 重建竞态的"先查后失效仍放行"窗口
- **位置**:`merge_controller.py execute_merge` —— 谓词求值与 trunk 动作之间
  无候选状态/队列头复检。
- **最小复现**:`execute_merge(C1)` 与 `build_candidate`(base 前进→C2)
  并发(栅栏同步,两方向)。红证据:200 轮、重建先启方向,
  **stale∧merged 端态 1/200 轮**(此前探索性测量最高 9/200)、合并方胜出时
  重建方**裸抛 FleetStoreError(VERSION_CONFLICT)**(= D-01b)。
  `reports/fleet-s3-d01-red-evidence.json`。
- **违反**:设计 §2.20 ③(b)"无先查后失效仍放行窗口";C-09 ④;§4.5。
- **修复**(逐字标注 D-01/D-01b 出处,语义均映射既有码、无新码):
  1. `execute_merge`:谓词通过后、trunk 动作前,重读候选+队列头,
     失效 → `CANDIDATE_STALE`、非队列头 → `CANDIDATE_MISMATCH`(均审计);
  2. `build_candidate` 的 stale 标记遇 VERSION_CONFLICT 时重读:候选已
     merged/reverted → 跳过(合并方公平胜出)并审计;仍 active → 原样
     抛出(不再裸泄存储错误)。
- **复验**:同场景 200 轮绿证据 `reports/fleet-s3-d01-green-evidence.json`
  ——stale∧merged **0**、队列撕裂 **0**、裸存储错误 **0**、结果码
  {GATE_STALE_RECORD:195, MERGED:4(公平胜出), CANDIDATE_STALE:1};
  `test_n20` 两个方向 120 轮回归绿;S2 全量 394/394。
- **请 T0/P5 复核**:该修复触碰 `merge_controller.py`(S2-P5 交付面),
  超出本轨所有权,按 DoD"登记并修复复验"授权执行;验收时请重点复核
  两处改动的语义与注释。
- **残余说明 N-01**:复检之后、trunk 动作之前的微观窗口(要求重建恰好
  插入复检与 vcs.merge 之间)只能由队列服务**自身内部**交错产生;
  队列服务操作按操作符契约单飞(single-flight),外部对手不可达。
  提请 T1 作为契约澄清候选(是否需要把合并标记与 Merge 对象写入并轨)。

### D-02(未闭合,BLOCKED 登记项):P4 环境支撑缺失
nft 与 iptables 均未安装、白名单代理夹具未物料化;计划禁止现场安装。
**影响**:P4 inconclusive → overall BLOCKED → 执行层维持不启用
(现状无变化)。**处置**:待用户批准安装 nftables(或批准 stdlib 代理
脚本 + 指定规则引擎)后,按同一判据重测 P4(计划 §2.1:inconclusive 类
修复夹具后可直接重测)。

### G-01(实现缺口,限定了 N6 的 I 态口径):C-13 出口门禁无运行时组件
`DATA_EGRESS_DENIED`/EgressDecision 全仓无 Python 实现——出口门禁属
ModelRuntimeAdapter(架构 §2.4),该组件尚未到实现阶段;DEC-002 下生产
矩阵为空、模型外发**结构性关闭**(PolicyEngine `network/egress` 对
model_api 恒拒,N10 结构腿已断言)。**处置**:N10/N21 以测试内
`EgressGateOracle`(逐条对应 C-13 EgressDecision Schema 与 T-D 表)锁定
契约判定语义(六向量+字节级对照+Trace 最小字段);N6 的 I 态声明限定为
"**判定语义已测试锁定 + 生产结构性关闭**"。ModelRuntimeAdapter 落地时
**必须复用该判定表并复跑本套件**;不阻塞当前(缺组件=缺外发路径=
fail-closed 默认成立),列为 S4/S5 前置检查项。

### D-ENV-1(环境怪癖,登记备查):WSL2 内核 chown(2) 对无特权非属主"成功但无效"
`runuser -u <user> -- chown <user> <fleet-cp 文件/目录>` 返回 exit=0
但属主不变(隔离实测:stat 前后一致;标准 Linux 应 EPERM)。影响计划
P5-A2 的 exit-code 判据形态。**处置**:P5-A2 断言强化为
"chmod 拒绝 ∧ **属主保持 fleet-cp 不变**"——状态断言比退出码更强,
不构成放宽;任务身份取得上游所有权的路径实测不存在。已记入 P5 指纹 notes。

### D-ENV-2(内核语义记录):/proc/<pid>/ns/* 链接对后代 ns 为读取者相对
祖先 ns 内读取后代进程的 ns 链接得到**读取者自身层级**的 inode,故
ns-inode 成员扫描无法区分探测树与宿主(P2 v3 走过此弯路,曾误杀目标——
目标为 unshare 父进程,未伤及树,已由 P2 pass 轮证实)。P2 改用
**pid 集差分 + 内视新鲜度(inner pid==1/uid==0/孤立 /proc)**判定,
判定性质不变(新鲜隔离 ns、全树终止、无复现)。另实测:本机
util-linux unshare 在 `--mount-proc` 的 pid ns 下 **fork**——
真 init 是后台任务的**子进程**($! 是父进程,杀父不死树);P2 已按
`pgrep -P` 取子进程为 kill 目标。均已记入 P2 指纹 notes。

### 偏差登记(非缺陷)
- **OQ-4(审批到期判定时点)**:实现取**求值入口单次时钟读数**;
  N20(a) 以"边界前 allowed / 边界后 APPROVAL_EXPIRED+拒绝合并"双向断言,
  并按设计指引登记:跨界的求值窗口理论上可用到期前读数通过
  (conservative"跨界即拒"未采用)。提请 T1 确认该口径与 fail-closed 的一致性。
- **OQ-8(重建竞态码)**:实测竞态拒绝码集合为
  {CANDIDATE_MISMATCH, CANDIDATE_STALE, GATE_STALE_RECORD}——三者均为
  C-09/C-06 语义对该场景的**指定拒绝码**(GATE_STALE_RECORD 出自
  失效记录引用,契约出处补注明载);硬断言"必拒"全轮成立。建议 T1 将
  码集边界按此三分定案。
- **N16(a) 形态**:通道层拒绝码实测为 REJECT_NOT_QUEUED
  (subcode CHANNEL_NOT_QUEUE_SERVICE),谓词层 FastLane 无豁免由
  ①策略判定(bypass_predicates+fastlane → PERM_CONDITION + S1 告警)与
  ②结构断言(evaluate_merge/execute_merge 签名无 lane/bypass 输入)共同
  证明;两条腿合计覆盖设计 ③(a) 的"拒绝+告警+审计+加急不改谓词输入集"。
- **P2 探测计划判定形态偏离**:见 D-ENV-2(判定性质不变);另 P5 探测
  增补 0700 显式锁(计划 §7 ①"上游 bare 仓归 fleet-cp(0700)"的
  物料化补全)。

---

## 5. N1–N12 四态表(附录 B 跟踪;本次推进 C→I)

| # | 不变量 | I 态证据(测试文件/证据/探测) | 状态 |
|---|--------|------------------------------|------|
| N1 | 主干唯一写者 | N01(四身份直推全拒+ref 不变+REJECT_NOT_QUEUED 审计)、N26(revert 通道、pending revert→MERGE_FROZEN+S0 告警)、N16(b);P5 旁路四连拒 | **I** |
| N2 | 闸门完备 | N02(缺任一 GateRecord→GATE_MISSING 逐 gate)、N03(reject/escalate/error/超时→GATE_FAILED/ESCALATED/ERROR/GATE_MISSING+FSM 处置)、N04(六变体+R11 联动) | **I** |
| N3 | 候选绑定与漂移 | N05(重建失效+CANDIDATE_STALE+GATE_STALE_RECORD)、N20(a)(到期边界)、N20(b)(合并 vs 重建竞态,D-01 修复复验) | **I** |
| N4 | 租约 fencing | N06(EXEC_FENCE_STALE 两形态+零派生+对照)、N07(IT 腿 COMMIT_STALE_GENERATION)、N08(单持租者 2×100 轮+LEASE_ALREADY_HELD)、N22(EXEC_PATH_ESCAPE 四形态)、N07 FI(全树终止);P1/P2/P5 | **I** |
| N5 | Worker 零凭证 | N09(四捕获面零 FC 命中+阳性自检+BROKER_OP_UNKNOWN+env 白名单)、N22(路径逃逸拒);P1/P2 | **I** |
| N6 | 数据不降级、未知默认拒发 | N10(T-D1…T-D6 全码+T-D5 字节级+DEC-002 结构腿)、N21(快照并发无撕裂+不追溯) | **I(限定:判定语义已锁定;运行时组件缺口见 G-01)** |
| N7 | 状态转换原子 | N12(I1–I6,SIGKILL 注入)、N19(2×100 轮恰一胜)、N25(单聚合) | **I** |
| N8 | 副作用可对账 | N13(五窗口)、N14(a–c 重复投递/单飞)、N23(W3 双 capability) | **I** |
| N9 | 幂等键一致 | N11(同键同/异摘要+keyless) | **I** |
| N10 | Trace 可验 | N15(五突变+subcode 精确映射)、N24(三向量双实现逐字节)、N27(元数据篡改必检)、N28(DUP_SEQ 两层) | **I** |
| N11 | 紧急通道受控 | N16(FastLane 无豁免两腿+BG 过期/无理由/禁用/钳制/自审全拒+正控) | **I** |
| N12 | 失败关闭 | N18(三依赖逐一注入+freeze 标记+巡检冻结生命周期+POLICY/STORE 不可用) | **I** |

(每条的子测试级断言明细见各测试文件 docstring 及
`test_s3_full_suite.py` 映射;A 态仍按附录 B 语义保留给运行验收,
本次不主张。)

---

## 6. 交付物与去向

- **测试**:`packages/fleet_control/tests/integration/`——`s3_fixture.py`、
  17 个 `test_n*.py`、`test_s3_full_suite.py`(28/28 索引+映射自检)、
  `evidence_n07_namespace_takeover.py`。运行命令:
  `.venv/bin/python -m unittest packages/fleet_control/tests/integration/test_s3_full_suite.py`
- **探测记录**:`reports/fleet/probes/2026-10-26/`(5×fp.json + 5×raw.log
  + manifest.json)
- **证据**:4×`reports/fleet-s3-*.json`(D-01 红/绿、N07/N12/N13)
- **代码修复**:`packages/fleet_control/fleet_control/merge_controller.py`
  (D-01/D-01b,见 §4,请 T0/P5 复核)
- **登记**:`dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 认领/释放行
  (随本分支提交);路线图 §43 执行记录(本分支新章节)
- **清理**:探测身份与夹具已全清(§2),残留检查为空
- **未提交/未推送**:全部产物在本分支工作区,一笔提交

## 7. 遗留与移交

1. P4 重测(用户批准 nftables 或替代夹具后,同判据);
2. BLOCKED 登记册行更新(T1 集成点);
3. D-01/D-01b 修复复核(T0/P5);
4. G-01:ModelRuntimeAdapter 落地时复用 EgressGateOracle 判定表并复跑本套件;
5. OQ-4/OQ-8/N-01 契约澄清候选(T1);
6. §1.1 P7 状态翻转与 S4 门(P8)按主线收账流程由 T0 执行。
