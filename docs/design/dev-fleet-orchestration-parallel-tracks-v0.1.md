# 舰队并行轨道登记表(Parallel Track Registry)v0.1

- 状态:**已批准生效(2026-10-26,业务负责人)**;作为路线图 §22
  (并行规则)的操作化附件约束一切舰队相关会话;路线图 §22 指针与 §36
  立项记录已就位
- 日期:2026-10-24(批准:2026-10-26)
- 基准:契约 RC7+RC9(当前候选)、架构稿 v0.3.3、路线图 v0.1
- 立项依据:2026-10-24 实测三次无结构并行碰撞(RC8 重复副本、路线图
  §34 编号冲突、S1 未冻结即写实现切片)——并行必须结构化

---

## 0. 生效与仲裁规则(批准后即约束一切舰队相关会话)

1. **认领**:会话在 §6 认领日志追加一行(`轨道 ID + 会话标识 + 时间 +
   预计产出`)即完成认领;先认领先得;**一会话一轨**;
2. **所有权**:写权限仅限本表"所有权路径(写)"列所列路径;跨轨对他人
   路径一律只读;
3. **释放**:任务完成/中止时在 §6 日志标注 `released`,并写明产出物
   去向;未释放不得认领新轨;
4. **冲突**:两轨写入同一路径 → 后写者无效并自行回滚,提交 T0 仲裁;
5. **集成**:各轨产出仅经"集成点"列指明的路径进入主线(T1 评审、用户
   批准或阶段关口),**禁止直改契约文档**;
6. **禁入区**:对一切轨道(含 T1,契约修订轮除外)只读,见 §3;
7. **仲裁**:T0(控制面,现阶段由 T1 会话兼任)负责轨道冲突仲裁;T0
   自身涉裁时上升至业务负责人;
8. **路线图写法**:各轨执行记录一律**追加在文件尾部新章节**(取下一个
   可用编号),禁止改写 §26–§35 既有历史记录;§25 当前候选指针由 T1
   独占维护。

## 1. 轨道总表

| 轨道 ID | 名称 | 负责会话 | 所有权路径(写) | 只读依赖 | 产出物 | 集成点 | 关口依赖 | 状态 |
|---------|------|---------|----------------|---------|--------|--------|---------|------|
| **T1** | S1 收口主线 | 架构负责人会话(已认领) | RC 系列契约文件、fleet-s1-review-package、路线图 §25 指针与新增记录章节 | 全部 | RC 终版;冻结时 RC7+RC9 合并稿 v1.0.0 | 用户批准冻结 | 外部评审终审 + 用户批准(均已达成) | **released**(S1 收口完成;S2 由舰队主线会话延续,舰队文件所有权不变;登记表升 v0.2 的 S2 模块分片待设计后修订) |
| **T2** | S3 测试设计 | 未认领 | `docs/design/fleet-s3-test-design-v0.1.md`(新建,独占) | RC7+RC9、架构 §5/附录 B | 28 条负向测试的**可执行设计**(步骤/夹具/断言/判据;不含实现代码) | T1 评审 → S3 启动时转为实现依据 | 无(可立即开工);执行属 S3 | open |
| **T3** | 试点任务清单草案 | 未认领 | `docs/design/fleet-pilot-tasklist-draft-v0.1.md`(新建,独占) | NEXT_STEPS.md、仓库 backlog、架构 §12(均只读) | 24 任务草案:逐任务来源/验收标准/预算/时限/风险级 | 用户批准 → DEC-003 冻结(S2 门) | 无(可立即开工) | open |
| **T4** | WSL 探测方案设计 | 未认领 | `docs/design/fleet-wsl-probe-plan-v0.1.md`(新建,独占) | 架构 §4.3(P1–P5)、契约 C-04/C-08 | P1–P5 探测步骤/判据/**脚本设计**(S3 前不执行) | S3 执行依据 | 无(可立即开工) | open |
| **T5** | 业务仓开发 | 业务会话(任一,自行登记) | 业务代码区(apps/services/packages 业务部分) | NEXT_STEPS.md | 按 NEXT_STEPS 待办(PWA/目录缓存/OCR 标题等) | 业务仓自身流程 | **与舰队阶段无关口依赖,天然并行**;禁入舰队文件 | open |
| **T0** | 控制面仲裁 | T1 兼任(满编后独立) | 本登记表 §6 日志与状态列 | 全部(读) | 冲突仲裁、登记维护 | — | — | active |

### 1.1 S2 工作包状态(P0 步骤 4 落档;提示词集 fleet-s2-s6-prompts-v1.0.md)

结构:P0 →(P1 ‖ P3)→ P2 →(P4 ‖ P5)→ P6 → S3(P7)→ S4(P8)→
S5(P9)。认领仍走 §6(轨道 ID 填 S2-Pn);所有权按各提示词"所有权
(写)"列;同包多会话建议各自 git worktree 隔离,提交每包一笔。

| 包 | 状态(2026-10-27) |
|----|------------------|
| P0 S1 收口 | **done**(路线图 §37/§35) |
| P1 EventStore(关键路径) | **done**(6fa86b4 已合入 main(1c71c11);DoD 全满足:65 测试、N11/N12/N19/N25、三向量、SIGKILL 崩溃注入证据;三处实现期澄清已落字契约 v1.1.0) |
| P3 Policy Engine + Budget Manager | **done**(1e31cc8 已合入 main;52 测试;BUDGET_* 四码已登记 v1.1.0) |
| P2 Task Controller + Lease Manager | **done**(ea152fb 合入 main(bb274aa);65 测试、182/182 亲测;19 新码已登记 v1.2.0) |
| P4 Workspace/Exec/Broker | **done**(cc9beea 合入 main;73 测试、320/320 亲测;9 新码已登记 v1.3.0) |
| P5 Gate/Merge | **done**(3086aa3 合入 main(f3af19c);74 测试、321/321 亲测;3 新码已登记 v1.4.0;§42 执行记录由 T0 代补) |
| P6 Trace/Reconciler | **done**(6fc4b39 合入 main(e6c2387,§40 重编号);五窗口 SIGKILL 证据 all_pass;2 新码已登记 v1.2.0) |
| P7 S3 测试 + 探测执行 | **done**(初验 N20 驳回→返工 CAS 原子化→复验通过合入;28/28 稳定绿(集成三连跑)、探测 P1/P2/P3/P5 pass、P4 inconclusive 待 nftables 复测、N07/N12/N13 故障注入全过;merging 枚举登记 v1.5.0;执行层维持 BLOCKED 至 P4 复测通过) |
| P8 S4 影子试点 | **done**(72/72 可追溯;机器 12/60 如实 + 金标准盲评完成;三臂 4/22 CI 完全重叠不证优越;超闸按规收口;验收通过=测量性结论;详见 reports/fleet/s4/) |
| P9 S5 受控试点 | **cancelled**(2026-11-17 业务负责人确认弃用舰队,2026-10-28「S5 暂缓」及其恢复触发(日常并发 >8 会话或人审/合并成为瓶颈)作废;重启须全新提案,不自动恢复;原 S4 三教训预置(串行/低并发+退避、预算按实测重定、恢复口径计量)留 git 历史) |

## 2. 轨道详情与验收

- **T1**:产出 = 外部评审终审通过记录 + 用户批准 + v1.0.0 合并稿
  (RC7 base + RC9 增量合并为单文件自包含);完成即 S1 收口;
- **T2**:每条测试设计必须含:前置状态构造、触发动作、期望错误码或
  状态(对照 C-14/状态机)、证据产物;覆盖 N01–N28 逐条;P0 = 覆盖
  缺条或与契约矛盾;
- **T3**:24 任务须覆盖架构 §12 要求(难度/风险分层、逐任务冻结
  字段);P0 = 缺验收标准或预算的任务入列;
- **T4**:每个探测项(P1–P5)须含:命令级步骤、通过/失败判据、
  失败时的 BLOCKED 处置;P0 = 判据不可机判;
- **T5**:遵守仓库 AGENTS.md 与业务边界;与舰队唯一交点 = 不碰
  `docs/design` 舰队文件与 packages/fleet_control。

## 3. 冲突禁入区(一切轨道只读;违规 = 立即回滚 + T0 仲裁)

| 路径 | 说明 |
|------|------|
| `dev-fleet-orchestration-contracts-v1.0.0-rc{1..9}.md` | 契约版本链;仅 T1 在契约修订轮可写 |
| `dev-fleet-orchestration-architecture*.md` | 架构基准;变更须经用户批准的修订轮 |
| `fleet-s1-review-package-rc7.md` | 评审准入包 |
| 路线图 §0–§35 既有内容 | 历史记录 append-only;新记录追加尾部新章节 |
| `AGENTS.md`、`PROJECT_HANDOFF.md`、`NEXT_STEPS.md`、`README.md`、`CONTINUE_PROMPT.txt` | 用户文件(工作区有用户改动) |
| `packages/fleet_control/` | S1 冻结前禁改(既有垂直切片待用户定性) |

## 4. 与阶段关口的映射

| 关口 | 串行约束 | 并行机会 |
|------|---------|---------|
| S1 冻结 | T1 主线;外部评审 + 用户批准 | T2/T3/T4 设计轨、T5 业务轨同时进行 |
| S2 启动 | 冻结生效 + DEC-003 冻结 + DEC-101 裁决 + 保护配置授权 | 12 模块按所有权分片并行(届时升版本表) |
| S3 执行 | 测试实现 + WSL 探测执行 | 测试实现按 N01–N28 分片 |
| S4/S5 | 试点/运行 | 按臂/按环境分片 |

## 5. 今日碰撞登记(立项证据)

① RC8 = RC7 重复副本(并行写同一逻辑产物);② 路线图 §34 编号冲突
(两会话同日各写一个 §34);③ S1 未冻结即产出实现切片
(packages/fleet_control)。三者均未造成不可逆损失(发现即登记),
但证明无登记并行不可持续。

## 6. 认领/释放日志

| 时间 | 轨道 | 会话标识 | 动作 | 备注 |
|------|------|---------|------|------|
| 2026-10-24 | T1 | 架构负责人会话(本会话) | claimed | S1 收口主线,开工于 S0 |
| 2026-10-24 | T0 | 架构负责人会话(本会话) | claimed(兼) | 仲裁职能 |
| 2026-10-25 | T2 | ZCode 测试设计会话(本会话) | claimed → released | 产出 `fleet-s3-test-design-v0.1.md`(N01–N28 逐条设计:①前置构造含 operation_id 分组与快照 ②触发动作 ③期望错误码/状态 ④夹具 ⑤类型实现期注意点;覆盖核对 28/28 ✓;开放问题 7 项;契约矛盾登记 3 项;D 态,未实现未执行,未提交未推送)。去向:T1 评审 → S3 启动时转为实现依据 |
| 2026-10-25 | T2 | ZCode 测试设计会话(本会话) | released 补记(R1,验收整改) | 三项:28 条全部补齐「⑥ 证据产物」专门字段(§2 要素,机核 28/28);N12 前置构造修正(基链 G1–G10→G1–G8,消除自我修正残留,OP-X=running→submitted 与夹具终态一致);N16 修正(G5 人审由 ApprovalRecord 承载、不产生 GateRecord,RC7 C-01 L164;变体改移除 G18/AR_A)。补记两处:文档头修订记录 + 本行;另 §1.3 增操作组编号/gate_id 命名澄清。文件不变,D 态,未实现未执行,未提交未推送 |
| 2026-10-25 | T2 | ZCode 测试设计会话(本会话) | released 补记(R2,验收整改) | 两项一行修订(R1 范围遗漏):① §4 新增 OQ-8——N05(RA 腿)/N20(b) 重建竞态 CANDIDATE_MISMATCH/CANDIDATE_STALE 双码适用边界未明示,硬断言=码 ∈ 双集且必拒,N20 ③/⑥ 与 §3 覆盖表已同步引用;② §1.1 增突变器豁免一句——N15/N27/N28 允许在 F-EV 副本库直接突变构造被篡改态(非控制面写入路径,突变前留未突变基线)。文件不变,D 态,未实现未执行,未提交未推送 |
| 2026-10-25 | T3 | ZCode 试点任务清单会话(本会话) | claimed | 产出 `fleet-pilot-tasklist-draft-v0.1.md`:24 试点任务草案(来源/验收标准/难度风险分层/预算/路径 glob/三臂可执行性) |
| 2026-10-25 | T4 | ZCode WSL 探测方案会话(本会话) | claimed | 产出 `fleet-wsl-probe-plan-v0.1.md`:P1–P5 探测步骤/机判判据/BLOCKED 处置/指纹格式 + 总控流程 + SandboxAdapter/CredentialBroker 映射表(仅设计,不执行) |
| — | T5 | (空) | — | 待其他对话按 §0 规则认领 |
| 2026-10-25 | T5 | ZCode 业务开发会话(本会话) | claimed | 按 NEXT_STEPS 当前优先任务(2026-10-24)第 1 项开工:`source_type`/`source_priority` 来源权威元数据契约草案 + 离线校验(仅合成数据、fail-closed、不把 demo 资料自动升级为已验证/已授权来源);遵守禁入区,不碰舰队文件/fleet_control/路线图/契约 RC |
| 2026-10-25 | T3 | ZCode 试点任务清单会话(本会话) | released | 产出 `fleet-pilot-tasklist-draft-v0.1.md`(24 任务 D 态草案:逐任务六字段 + 分层统计 + 排除登记 + 开放问题 9 项);待用户批准 → DEC-003 冻结(S2 门);未提交未推送 |
| 2026-10-25 | T4 | ZCode WSL 探测方案会话(本会话) | released | 产出 `fleet-wsl-probe-plan-v0.1.md`(D 态:P1–P5 命令级步骤/机判判据/失败处置/指纹 Schema + 总控流程 + SandboxAdapter/CredentialBroker 启用映射 + 机判性自查表 + 开放问题 Q1–Q7);未运行任何探测命令,未提交未推送;执行归 S3,Q1–Q7 待 T1/用户裁决 |
| 2026-10-25 | T5 | ZCode 业务开发会话(本会话) | conflict-registered | 验收发现:T5 曾向 §3 禁入区用户文件(NEXT_STEPS.md/PROJECT_HANDOFF.md)顶部追加已验证事实,与 NEXT_STEPS 该任务第 4 步「更新…本文件」要求构成规则冲突;两处追加已自行回滚,文件恢复为本会话编辑前状态(用户既有在途改动未动);请 T0 仲裁「业务轨在何条件下可更新用户记忆文件」的豁免口径;仲裁前 T5 默认遵守 §3 只读。详见 `reports/source-authority-metadata-contract-2026-10-25.md` 验收修正一节 |
| 2026-10-25 | T5 | ZCode 业务开发会话(本会话) | released | 产出物去向:`source-authority-metadata` draft-0.1 契约(Schema/未填充示例/合成夹具/说明 md,均在 `docs/contracts/`)、`assess_source_authority` + example/schema 守卫(`scripts/contract_draft_validation.py`)、18 项新测试(`scripts/tests/test_contract_draft_validation.py`,该文件 94/94)、矩阵 AUTH-01…15/AUTG-01…08(`docs/contracts/offline-contract-test-matrix.md`)、验收报告(`reports/source-authority-metadata-contract-2026-10-25.md`);经 T5 集成点=业务仓自身流程,未直改舰队契约文档;验证:scripts/tests 108/108、检索器 24/24、基准清单 4/4、守卫脚本 PASS、`git diff --check` 干净、独立 acceptance gate 维持既有 0/6 BLOCKED;未提交、未推送、未部署 |
| 2026-10-25 | T3 | ZCode 试点任务清单会话(本会话) | released 补记(R1,复审整改) | §4.2 配额归因改写:「高风险 ≥2、中风险 ≥6」由"满足架构 §12/路线图 §10.2 分层要求"更正为 T3 任务书自设目标、待业务负责人冻结时追认(被引文档原文无该数字配额;配额数字仅见于 T3 开工提示词)。补记两处:文档头修订记录 + 本行;单处修订,复审仅查此项。文件仍 D 态,未提交未推送 |
| 2026-10-25 | T0 | 业务负责人直授(验收会话代书) | arbitration(ARB-001) | 裁定「舰队会话更新用户记忆文件」豁免口径:NEXT_STEPS.md / PROJECT_HANDOFF.md 在 ①用户显式任务条目要求更新 ②追加式/状态段式且不改写既有段落 ③仅陈述已验证事实并附报告指针 ④当轨 §6 行登记 touched files 四条件同时满足时方可写入;违反任一 → 回滚 + conflict 登记;基线(用户既有内容只读)与 §3 其余禁入区不变;本裁定为 §3 适用解释,不改 §3 表体。T5 conflict-registered 项就此闭合(其回滚维持,不按新口径重放)。详见 `fleet-t0-arbitration-001-user-memory-files-2026-10-25.md` |
| 2026-10-25 | T1 | 业务负责人直授(验收会话代书) | handover-registered | 契约修订轮输入包送达并登记:`fleet-t1-revision-round-inputs-2026-10-25.md`——T2 侧 OQ-1…OQ-8 + CT-1/CT-2/CT-3(逐项附设计方建议处置),T4 侧 Q5/Q6;其中 CT-1(七类计数)、CT-2(events DDL 二选一)、CT-3+OQ-1/2/5(三处缺码映射)为 v1.0.0 合并稿必闭合项,OQ-6 需用户会签。本登记仅为转交完成,不构成定案;定案动作属 T1 契约修订轮,定案后由 T1 回填 T2 §4/§5 与 T4 §11 状态 |
| 2026-10-25 | T3 | 业务负责人直授(验收会话代书) | released 补记(R2,DEC-003 预裁落地) | 三项预裁生效(详见 `fleet-dec003-prerulings-2026-10-25.md`):R1 配额追认(high≥2/medium≥6 为冻结口径;低难×高险接受为空,清单 §6 OQ-3 同步标注);R2 维护项 6 任务资格确认(PT-13/14/15/16/17/19,清单 §6 OQ-1 同步标注);R3 PT-01 无条件撤换(T5 已交付同内容,不重复计样;清单 §6 OQ-9 同步标注),替换任务「来源登记前置校验门禁」(中/low,六字段齐备)已入 §3,分层统计同步为高 3/中 11/低 10、medium 6/low 16、预算档 3/11/10。补记两处:文档头修订记录 + 本行;DEC-003 冻结时随任务逐项确认生效,业务负责人保留推翻权。文件仍 D 态,未提交未推送 |
| 2026-10-26 | T0 | 业务负责人直授(舰队主线会话代书) | registry-approved | 登记表 v0.1 经业务负责人批准生效(指令原文「批准登记表」);§0 规则即时约束一切舰队相关会话;§1 T1 行状态同步 released,§7 指针更正为 `fleet-s2-s6-prompts-v1.0.md` |
| 2026-10-26 | T1 | 舰队主线会话 | released | S1 收口主线完成(评审链闭合 → 冻结批准 → v1.0.0 合并入库,提交 fcf8a89/4f290da);S2 开发由本会话延续,舰队文件(契约/fleet_control/路线图新章节)所有权不变;S2 首增量已完成(EventStore 对齐 v1.0.0 + 负向子集,28/28) |
| 2026-10-26 | T0 | 业务负责人直授(舰队主线会话代书) | dec003-frozen | DEC-003 冻结(指令原文「DEC-003 冻结」):试点任务清单 v0.1 的 24 任务(含预裁 R1/R2/R3)整体生效为 S2 试点依据,清单头状态同步,业务负责人保留逐任务推翻权;S2 试点侧剩余门 = 保护配置授权(server_protection) |
| 2026-10-26 | T1 | 舰队主线会话 | revision(patch v1.0.1) | CT-3 组闭合:CT-1/CT-2 复核确认已闭;CT-3+OQ-1/2/5 三处缺码映射落字于 v1.0.1 C-14 映射补注(GATE_MISSING / PERM_RESOURCE / EXEC_LIMIT_EXCEEDED,均映射既有序码并含截断保留与标记规则);OQ-6 经业务负责人会签(测试 op 限测试夹具,不入生产配置);OQ-3/OQ-8 复核判定已被 v1.0.0 既有文字闭合;OQ-4/OQ-7/Q5/Q6 deferred(属主见输入包 §5 回执)。定案回执:`fleet-t1-revision-round-inputs-2026-10-25.md` §5 |
| 2026-10-26 | T0 | 舰队主线会话(代书) | p0-closeout | P0 两项收尾落档:①路线图新增 §37 S1 冻结记录(终审链/批准原文/N1–N12 达 C/合并稿路径,§36"草案待批准"状态由批准解除、原文不改写);②本表新增 §1.1 S2 工作包状态(P0 done;P1/P3 ready;P2/P4/P5/P6 waiting;P7/P8/P9 gated 如表)。P0 至此完整闭合,当前可并行开工 = P1 + P3 |
| 2026-10-26 | S2-P1 | S2-P1 接手会话(T0 预登记) | pre-registered | 预计产出:EventStore 契约级实现(多事件 commit_transition、确定性重放、N19/N25、崩溃注入证据;S2 首增量已完成对齐 + 6 条负向测试)。接手会话开工即视为认领生效:第一步只读核验统一前提①–④与本行存在,在自身报告/提交中自标识 S2-P1;不重复追加认领行,released 时追加释放行 |
| 2026-10-26 | S2-P3 | S2-P3 接手会话(T0 预登记) | pre-registered | 预计产出:policy_engine.py + budget_manager.py + 测试(默认拒绝求值序、五拒绝码、全判定审计、预算四要素与熔断、STORE/POLICY 不可用 fail-closed)。接手会话开工即视为认领生效:第一步只读核验统一前提①–④与本行存在,在自身报告/提交中自标识 S2-P3;不重复追加认领行,released 时追加释放行 |
| 2026-10-26 | S2-P3 | S2-P3 接手会话(本会话) | released | 前提①–④核验通过(契约 v1.0.0 在/§25 指针/DEC-101=A/DEC-003 冻结)。产出:`packages/fleet_control/fleet_control/policy_engine.py`(§C-03 默认拒绝求值序七步、架构 §2.2 矩阵逐格转录、五拒绝码、每次判定同事务 append-only 审计、deny>allow>默认、冲突从严登记、control_plane 别名、FastLane 同谓词、BG 身份门≤4h 钳制/强制理由/禁自审)+ `budget_manager.py`(§C-01 四要素、全有或全无扣减、确定性溢出子码、熔断 trip、展期须 PolicyEngine budget.adjust allow 且 lead ±20% 封顶)+ 测试 52 条(新增;含 118 行全表判定、审计断言、STORE/POLICY fail-closed 8 条)。fleet 套件 80/80(含 P1 既有 28 条无回归);检索回归对照主仓 24/24 OK(p3 工作树缺未跟踪 demo 数据目录,既有环境缺口,详见报告 §6)。I 态:N11/N12 于本切片判定函数范围(证据映射见报告 §4.4)。报告:`reports/fleet-s2-p3-policy-budget-2026-10-26.md`;一笔提交于 fleet/s2-p3,未推送。遗留提请:`__init__.py` docstring 待主线更新;双审计存储归一建议 P2/P6 裁决 |
| 2026-10-26 | S2-P1 | S2-P1 接手会话 | released | EventStore 契约级实现交付:七表 DDL+迁移(CLI)重构全量替换先行切片;多事件 commit_transition(幂等先查/单聚合断言/Effect 豁免/R4R5 版本干跑与交叉核验/组终 operation_result/P0-2 哈希链);确定性重放(临时库重建+五投影逐字段比对+原子替换);N11/N12/N19/N25 契约测试 + 模块单测 + N15/N24/N27/N28 子集共 65/65 绿;崩溃注入 I1–I6 真 SIGKILL 证据入 `reports/fleet-s2-p1-n12-crash-injection-evidence.json`;验收报告 `reports/fleet-s2-p1-event-store-2026-10-26.md`(含三处实现期解释登记待 T1 复核:创建操作 expected_version、effect_created 1:1 形态、无对象操作形态)。单笔提交于 `fleet/s2-p1`,未推送;所有权内写入,未触禁入区 |
| 2026-10-26 | T0 | 业务负责人直授(本会话代书) | contract-minor-v1.1.0 | 预算四码(BUDGET_INVALID / BUDGET_EXHAUSTED / BUDGET_TRIPPED / BUDGET_AUTHORITY_REQUIRED)按业务负责人当日指令登记入契约 §C-14 全量目录(冻结后修订 No.2,minor;仅新增主码,不改既有码语义);文件名暂保留 v1.0.0,更名留待 T1 择机;S2-P3 报告 §5 更正句与路线图 §38 补记同步落档(提交 9f0ca1b) |
| 2026-10-26 | T0 | 业务负责人直授(本会话代书) | followups-convention | 两项跟进落档:① `packages/fleet_control/fleet_control/__init__.py` docstring 更新为三模块现状(S2-P3 报告 §6 提请项闭合);② **fleet worktree 环境约定**:主仓未跟踪数据目录(如 `data/local-pipeline-demo/`)不随 worktree 复制——检索/业务类回归一律以主仓为准,fleet worktree 仅跑 fleet_control 套件(S2-P3 报告 §6 环境注记就此闭合,口径对一切 fleet worktree 生效,后续如需在 worktree 跑检索类回归须先显式同步数据) |
| 2026-10-26 | S2-P2 | S2-P2 开发会话(ZCode,本会话) | claimed | 预计产出:`packages/fleet_control/fleet_control/task_controller.py` + `lease_manager.py` + tests——Task FSM 全转换表逐行实现(expected_version 乐观并发、逐行证据校验、state 属性变更限定)、Lease 8 态机(generation 单调禁复用、心跳 30s/TTL 120s、连续 2 次缺失撤销、接管五步顺序强制与不可跳步、证据束);DoD:全转换表逐行测试含全部非法转换拒绝、接管顺序测试、LEASE_* 错误路径、I 态证据 |
| 2026-10-26 | S2-P2 | S2-P2 开发会话(本会话) | released | 前提①–④核验通过(契约 v1.0.0 在库/§25 指针/DEC-101=A/DEC-003 冻结;P1 已入库 P2 解锁)。产出:`packages/fleet_control/fleet_control/task_controller.py`(§C-02 全转换表 23 行逐行实现、77 合法对/179 非法对全拒、expected_version 乐观并发、逐行证据校验、P2-4 state 属性变更限定、completed 六条件/PV 矩阵/恢复专用转换、C-14 编目码+TASK_* 本地码、拒绝 append-only 审计)+ `lease_manager.py`(8 态机、generation 单调禁复用、心跳 30s/TTL 120s 连续 2 缺撤销、接管五步顺序强制可续跑不可跳步、③无法确认 LEASE_UNCONFIRMED→任务 recovery_required+永久停机、证据束 sha256、⑤原子双迁移、LEASE_*/PERM_RESOURCE/EXECUTOR_UNAVAILABLE 路径)+ 测试 65 条;fleet 套件 182/182(P1 65+P3 52 无回归)。I 态:N4/N7/N9/N12 切片证据(映射见报告 §4.4)。报告:`reports/fleet-s2-p2-task-lease-2026-10-26.md`;一笔提交于 fleet/s2-p2,未推送。实现取舍提请:租约 8 态转移表解释/耦合字段/双辅助存储归一(承 P3)/attempts 计量归属/接管停机后出口 |


---

## 7. 轨道开工提示词(已备)

S2–S6 阶段并行开发提示词已备于 `fleet-s2-s6-prompts-v1.0.md`
(P0 收口 / P1–P6 S2 波次 / P7 S3 测试与探测 / P8–P9 试点,含门控依赖
与统一前提);原拟 T2/T3/T4/T5 单轨提示词未单独成档,新会话按本表
§0 规则认领后引用对应阶段提示词即可开工。
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | s2-wave-a-closed | 待办链收口:契约 v1.1.0 补全三澄清(98efcbd)→ S2-P1 合入 main(1c71c11,登记表冲突保序四行)→ §1.1 同步(P1/P3 done;P2/P6 解锁 ready)。Wave A(P1‖P3)完成;下一步可开 P2 与 P6(插队),P4/P5 待 P2 |
| 2026-10-26 | S2-P6 | S2-P6 接手会话(本会话) | claimed | 按 §0 规则 1 认领(§6 无 P6 预登记行;§1.1 P6=ready 可插队)。预计产出:trace_collector.py + effect_reconciler.py + 测试(C-12 三层链与验证作业、C-11 五窗口与对账、C-02 受限恢复六检查、退避、unknown 从严;N13/N14/N15/N23/N24/N27/N28 契约测试;五窗口 SIGKILL 证据)。统一前提①–④只读核验通过 |
| 2026-10-26 | S2-P6 | S2-P6 接手会话(本会话) | released | 交付:trace_collector.py(记录+锚点三层+只读验证作业,子码判定矩阵 BROKEN/REORDERED/DUP_SEQ/TRUNCATED,D3/凭证诚实边界)+ effect_reconciler.py(派发标记先行、五窗口恢复、对账判定表、unknown 先查后发查不到不发、退避 min(30s×2^n,1h)、调度投影全事件化、受限恢复六检查、单飞)+ 新增测试 65 条(N24 两实现 6 哈希逐字节、N15 六腿子码矩阵、N27 四腿+payload 位级不变、N13 五窗口真 SIGKILL、N14/N23 不重发与单飞)+ 证据 `reports/fleet-s2-p6-five-window-crash-evidence.json`(7 窗/腿 PASS)。fleet 套件 182/182(既有 117 零回归)。I 态:N8/N10 本切片模块+契约测试范围(映射报告 §4);七处实现期解释待 T1(报告 §5)。报告:`reports/fleet-s2-p6-trace-reconciler-2026-10-26.md`;一笔提交于 fleet/s2-p6,未推送;所有权内写入,未触禁入区;§1.1 同步待主线收账 |
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | s2-wave-b-closed | 待办链收口:契约 v1.2.0(21 码+随包登记立规,87b3827)→ S2-P2 合入(bb274aa,主仓误写重复登记行经比对丢弃)→ S2-P6 合入(e6c2387,§6 保序+路线图 §40 重编号)→ §1.1 同步(P2/P6 done;P4/P5 解锁 ready)。S2 波次结构 P0→(P1‖P3)→P2→(P4‖P5)→P6 完成至 P2/P6;下一步 P4+P5 并行,P7 待 S3 执行授权 |
| 2026-10-26 | S2-P4 | S2-P4 开发会话(ZCode,本会话) | claimed | 按 §0 规则 1 认领(§6 无 P4 预登记行;§1.1 P4=ready)。预计产出:workspace_manager.py + exec_gateway.py + credential_broker.py + 测试——Workspace Manager(worktree/分支/冻结/证据束,接管④证据收集器)、Exec Gateway(注册表载入五步+RC9 版本绑定、六步前置校验序、argv 直派不经 shell、fencing 代次、realpath、CAS 写守卫、限额/超时判定映射)、Credential Broker(op 注册表 DEC-002 空、脱敏、永不回原始凭证、限流);DoD:EXEC_* 全错误码路径、先拒后执行零派生、Broker 零泄漏、I 态证据;namespace/cgroup 生效依赖 WSL 探测,探测通过前执行层按 dry-run 工具集(fleet.tools.dryrun.v1)运行。统一前提①–④只读核验通过(契约 v1.0.0 在库/§25 指针/DEC-101=A/DEC-003 冻结) |
| 2026-10-26 | S2-P4 | S2-P4 开发会话(本会话) | released | 交付:workspace_manager.py(argv 形 git 分支/worktree/Workspace 对象 §C-01 七字段、冻结 none→quarantined→archived 逐步强制、冻结后拒一切写、未知归属数据不删除、接管④证据束 {git diff,untracked,环境指纹} 与 LeaseManager 证据收集器协议对接且摘要同配方、DryRunNamespaceSupervisor 诚实拒确认→LEASE_UNCONFIRMED 不降级)+ exec_gateway.py(注册表载入五步+RC9 单一版本/版本-摘要绑定/策略-执行一致、六步前置校验序冻结序、argv 直派不经 shell、fencing 代次、realpath/scope(EXEC_PATH_ESCAPE)、CAS 写守卫(EXEC_ARGS_INVALID/CAS_DIGEST_MISMATCH)、dry-run 工具集零派生、EXEC_TIMEOUT/EXEC_LIMIT_EXCEEDED 判定映射含 v1.0.1 截断保留规则)+ credential_broker.py(DEC-002 空生产注册表、OQ-6 测试/生产注册表构造互斥、校验序五步、双模式脱敏、永不回原始凭证、RC9 限流退避)。新增测试 73 条(EXEC_* 全错误码路径、spawn 哨兵零派生、N06 全流程含对照腿、N22 全负向腿+对照、CAS 三腿、Broker 零泄漏+扫描器阳性自检);fleet 套件全量 320/320(既有 247 零回归),连续 5 次复跑全绿。I 态:N4 执行入口 fencing 面/N5 Broker+env 面/N22 校验层(映射报告 §4.4);N07/N09/N17 真实进程腿 [T4] 探测门控。十处实现期解释待 T1(报告 §5)。报告:`reports/fleet-s2-p4-workspace-exec-broker-2026-10-26.md`;一笔提交于 fleet/s2-p4,未推送;所有权内写入,未触禁入区;§1.1 同步待主线收账 |
| 2026-10-26 | S2-P5 | S2-P5 开发会话(ZCode,本会话) | claimed | 按 §0 规则 1 认领(§6 无 P5 预登记行;§1.1 P5=ready)。预计产出:`packages/fleet_control/fleet_control/gate_engine.py` + `merge_controller.py` + tests——GateEngine(G0–G4 执行器编排、GateRecord 绑定五元组、架构 §4.5 失效矩阵)、MergeController(候选构建、C-09 谓词八项、merge/revert 唯一出口、revert 补偿 Effect 化、C-02 PV 五组合处置);DoD:谓词八项正反、PV 五组合、候选漂移矩阵、GATE_STALE_RECORD/CANDIDATE_MISMATCH 触发、server_protection=unknown fail-closed 拒绝真实合并。统一前提①–④只读核验通过(契约 v1.0.0 在/§25 指针 v1.0.0/DEC-101=A/DEC-003 冻结);worktree fleet/s2-p5 |
| 2026-10-26 | S2-P5 | S2-P5 开发会话(本会话) | released | 前提①–④核验通过。产出:`packages/fleet_control/fleet_control/gate_engine.py`(§C-06 G0–G4 编排:契约序执行、首个非 pass 即停并出记录、超时不出记录 N03(d)、执行器异常落 error 记录;五元组绑定引擎盖印;evidence_digest 必填;失效 append-only;§4.5 记录域五行失效矩阵执行器 + 七行声明表;latest-wins 记录选择;拒绝必审计)+ `merge_controller.py`(候选构建先失效后建;谓词八项求值序 ④→⑧→⑥→⑦→①→②③→⑤,纯读预览/强制执行分离;merge/revert 唯一出口、通道外 REJECT_NOT_QUEUED 先拒后执行;revert 补偿 Effect 化:未决即冻结、派发标记先行、P6 reconciler 对账 confirmed、主干核验后 complete_revert reconciled + reverted_by、C-02 终态映射;PV 五组合处置 + S0 告警/全局冻结联动;巡检 red/unknown 冻结、green+人确认解除)+ 测试 74 条(谓词八项逐项正反、PV 五组合逐格、候选漂移矩阵、GATE_STALE_RECORD/CANDIDATE_MISMATCH 触发、unknown 保护真实合并 fail-closed 且预览可用、与 P2 FSM R12/R13/R14 端到端)。fleet 套件 321/321 三连跑(既有 247 零回归)。I 态:N1/N2/N3 切片证据(映射报告 §4)。实现期解释七项提请 T1 复核(报告 §5)。报告:`reports/fleet-s2-p5-gate-merge-2026-10-26.md`;单笔提交 3086aa3 于 fleet/s2-p5,未推送;所有权内写入,未触禁入区;§1.1 同步待主线收账 |
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | ledger-recovery | P5 会话将其 claimed/released 行误写主仓登记表(未提交)且未入其分支;该两行经备份后由 T0 于 P4 合并后原样代登,内容未改。S2-P5 验收未开始,§1.1 状态待其验收后同步 |
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | s2-complete | 契约 v1.4.0(3 码,70fc9e3)→ S2-P5 合入(f3af19c)→ §1.1 P5 done + 路线图 §42 代补执行记录。**S2 六包全齐**:P1 6fa86b4/P3 1e31cc8/P2 ea152fb/P6 6fc4b39/P4 cc9beea/P5 3086aa3;全量回归见收账提交。纪律意见(二犯入账,P2/P5):认领/释放行与执行记录节必须随包分支提交,不得写主仓工作区。P7(S3)待业务负责人执行授权 |
| 2026-10-26 | T0 | 舰队主线会话(代书) | s3-authorized | 业务负责人授权 S3 执行(原文「授权」):28 条负向测试全量实现执行 + WSL P1–P5 探测执行 + 故障注入 N07/N12/N13;§1.1 P7 → ready;worktree ../rka-fleet-p7(分支 fleet/s2-p7)已备;交接稿同步。P7 纪律预置:认领/释放行与执行记录随包分支提交、新码随包登记、失败登记修复复验不放宽断言 |
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | s3-p7-partial-rulings | 三项裁决:① P4 重测**授权**(优先 stdlib 代理夹具零系统改动;nftables 路线需业务负责人 sudo 配合;原判据重测;通过前执行层维持 BLOCKED;契约 BLOCKED 行已更新);② G-01(C-13 出口门禁无运行时组件)**接受范围裁定**:DATA_EGRESS_DENIED 运行时组件随 ModelRuntimeAdapter 实现期落地,N6 I 态限定口径接受并列 S4/S5 前置检查(契约 BLOCKED 行补注);③ P6 五窗口证据文件被 P7 再生成覆盖(仅时间戳变化,未申报)——本例追认,**立规:证据再生必须写入新日期文件,不得覆盖他包工件** |
| 2026-10-26 | T0 | 舰队主线会话(验收代书) | s3-p7-rejected-n20 | **S2-P7 验收不通过(部分)**:独立复跑 N20(b2) 3 次发现式运行 2 次失败(1–2 例 STALE-LEAK),证实 D-01 修复存在剩余 TOCTOU(复检读与干线动作间非原子),报告「28/28 通过」不成立。返工要求:候选状态迁移(active→merging)以 expected_version 乐观 CAS 在与合并效果**同一事务**内完成,消灭读后写窗口;N20(b2) 连续 ≥50 轮 + 双 harness 200 轮稳定绿后重新交付;其余交付(探测/故障注入/其余 27 条/D-01 方向)预核通过 |
| 2026-10-26 | S2-P7 | S2-P7/S3 执行会话(ZCode,本会话) | claimed | 按 §0 规则 1 认领(§1.1 P7=ready,业务负责人 2026-10-26 已授权)。预计产出:`packages/fleet_control/tests/integration/`(FLEET-S3-N01–N28 按 `fleet-s3-test-design-v0.1.md` 实现;其中 N11/N12/N13/N14/N15/N19/N23/N24/N25/N27/N28 已由 S2 各包以契约测试交付于 `tests/` 根,本轨按同设计补齐其余 17 条并建立 28 条全套件索引复跑)、WSL P1–P5 探测执行记录(`reports/fleet/probes/`,指纹 fleet.probe.fp.v1)、S3 报告(N1–N12 四态 + 缺陷清单)。统一前提①–④只读核验通过(契约 v1.0.0 在库、§25 指针 v1.0.0、DEC-101=A、DEC-003 冻结);探测执行含本轮授权范围内的宿主级变更(P3 subtree_control / P1P5 系统身份,前后指纹记录并恢复;Q2 判据不变的实现路径按计划执行并如实记入指纹 notes)。所有权内写入,禁入区只读 |
| 2026-10-26 | S2-P7 | S2-P7/S3 执行会话(本会话) | released | 交付:①`packages/fleet_control/tests/integration/`——17 条新增负向测试(N01–N10、N16–N18、N20–N22、N26)+ `s3_fixture.py` + `test_s3_full_suite.py`(28/28 索引:11 条 S2 契约测试原位装载复跑 + 映射自检,140 条子测试单命令三次全绿)+ N07 证据生成器;②WSL 探测 `reports/fleet/probes/2026-10-26/`(fleet.probe.fp.v1 指纹×5 + raw 日志 + manifest):**P1/P2/P3/P5 pass,P4 inconclusive(nft/iptables 缺失,禁安装→不降级),overall BLOCKED = 执行层维持不启用**;③S3 报告 `reports/fleet-s3-execution-report-2026-10-26.md`(N1–N12 逐条 I 态证据,N6 限定口径见 G-01;探测后 8 身份/夹具全清);④故障注入 N07/N12/N13 证据 JSON(零失败)。**缺陷清单**:D-01/D-01b(已修复,先红后绿:execute_merge 无合并前复检的 stale∧merged 竞态窗口 1–9/200 轮 + 重建败者裸抛存储错误 → 合并前复检 + CAS 感知跳过;绿证据 0/200;修复触碰 merge_controller.py,超出本轨所有权,按 DoD「登记并修复复验」执行,请 T0/P5 复核);D-02(P4 缺 nft,待用户批准后同判据重测);G-01(C-13 出口门禁无运行时组件,N10/N21 以测试内契约判定表锁定语义,N6 I 态限定);D-ENV-1(WSL2 chown 对无特权非属主"成功但无效",P5-A2 以属主不变状态断言覆盖);D-ENV-2(ns 链接读取者相对语义 + unshare fork,P2 机制记录);偏差 OQ-4/OQ-8/N-01 登记。回归:S2 全量 394/394。纪律:认领/释放行、路线图 §43 随本分支提交;所有权内写入 + D-01 修复单点说明;未推送 |
| 2026-10-27 | S2-P7 | S2-P7/S3 执行会话(本会话) | rework(验收驳回 N20,其余预核通过) | 按 T0 `s3-p7-rejected-n20` 行返工。**根因确认**:首轮 D-01 修复是"干线动作前复检**读**",读与动作间仍非原子。**修复(D-01 v2)**:候选状态 `active→merging` 以 expected_version 乐观 CAS 在单事务内完成合并决策(BEGIN IMMEDIATE 序列化;重建在 CAS 前落下→版本已变→VERSION_CONFLICT→拒绝;在 CAS 后落下→其 stale-mark CAS 撞 merging→跳过);T2 将 Merge 对象创建与 `merging→merged` 合入同一事务(单聚合断言合法:Merge 新建、候选为主聚合);vcs.merge 失败回滚 merging→active(丢失则 MERGE_FROZEN+S0 冻结升人);T1 keyed(idempotency_key=fleet.merge.candidate.<id>)使中断恢复自动 dedup;C-01 MergeCandidate 状态枚举增 `merging`(T0 裁决授权,T1 随包登记);evaluate_merge 对 merging 态拒 REJECT_NOT_QUEUED。**复验**:N20 两方向各 200 轮全绿 + 独立应力生成器双方向各 200 轮全绿(0 泄漏/0 撕裂/0 裸错/0 卡 merging,新日期证据 `reports/fleet-s3-n20-cas-recheck-evidence-2026-10-27.json`,不覆盖旧工件);28/28 套件 140/140 + S2 全量 394/394 复验绿。**立规遵从**:证据再生一律写新日期文件;P6 五窗口证据未再触碰。**P4 重测准备**:按裁决授权,Q3"届时授权"落为 runner 入库 `scripts/fleet/probes/run_probes.py`(v1 /tmp 版被 tmp 清理丢失,全部命令已存于 2026-10-26 指纹);stdlib 白名单代理夹具(零系统改动)已物料化,P4 完整序列(§6 判据 A1–A7)就绪,待 nftables 安装(需 sudo 配合)后执行。未推送 |
| 2026-10-27 | T0 | 舰队主线会话(验收代书) | s3-p7-accepted | 复验通过并合入:集成三连跑 OK、S2 394/394、N20 双 harness 零泄漏、立规遵从(P6 工件未触碰、补充报告新文件);merging 枚举随包登记为契约 v1.5.0(f012321);event_store 一处枚举行越界写入经复核为最小必要,追认。S3 收口余一项:**P4 复测待 nftables 安装(需业务负责人 sudo)**,通过前执行层 BLOCKED。P8 前置余:S3 报告签收、预算批准、金标准评审人 |
| 2026-10-27 | T0 | 舰队主线会话(复测代执) | p4-retest-pass | 业务负责人安装 nftables 后由 T0 代跑 P4 复测(scripts/fleet/probes/run_probes.py P4):A1–A7 全过,verdict=pass,探测 P1–P5 全 pass(2026-10-26 束 P1/P2/P3/P5 + 2026-10-27 束 P4 复测)。复测中修复 P7 runner 三缺陷并披露:①REPO 硬编码已删 worktree 路径(致输出写入僵尸目录,已清理)→改由 __file__ 推导;②内嵌代理夹具三引号过度转义(生成脚本语法错误,代理即崩)→修正转义;③A3 断言不可机判(HTTPS CONNECT 被拒时 %{http_code} 恒 000,403 仅 HTTP 绝对形态可观测)→改双腿断言(HTTP 403 ∧ HTTPS tunnel-refused-403),判据强度不减。契约 BLOCKED 行已更新:探测前置解除,执行层切换随 S4/S5 配置。**S3 至此全部收口** |
| 2026-10-27 | T0 | 舰队主线会话(代书) | dec002-r1-approved | 业务负责人裁定「选 2」:DEC-002 试点期最小批准 FLEET-DEC-002-R1——zhipu-bigmodel/D1/D2/models=[glm-5.3]/硬过期 2026-12-31,矩阵落 config/fleet/provider_matrix.json(无密钥,C-13 约束离线校验通过);契约 v1.5.1 patch(§0 No.7 + C-13 描述同步 + BLOCKED 行);续期/增列=重新批准,通道随 ModelRuntimeAdapter 实现启用,启用前零消费 |
| 2026-10-27 | T0 | 舰队主线会话(代书) | s3-report-signed | 业务负责人直授 S3 报告签收,指令原文「S3 报告签收(含 2026-10-27 补充报告)」。S3 阶段签收落成(路线图 §21 口径;主报告 `reports/fleet-s3-execution-report-2026-10-26.md` + 补充 `reports/fleet-s3-execution-report-addendum-2026-10-27.md`,原文不改写)。P8 前置①解除 |
| 2026-10-27 | T0 | 舰队主线会话(代书) | s4-budget-approved | 业务负责人直授试点预算批准,指令原文「试点预算批准——72 次运行按 DEC-003 冻结清单的逐任务预算四要素执行;总闸:成本 ≤ 清单合计×1.1,墙钟 ≤ 7 天,超限即停并记失败,不放宽」。逐任务预算按冻结清单 §2.1 分档取值;总闸「清单合计」计量口径与折算基准(任务清单 §6 OQ-4 冻结时未决项)由 S4 执行记录显式登记,留 T0/业务负责人复核,不径行定案。P8 前置②解除 |
| 2026-10-27 | T0 | 舰队主线会话(代书) | s4-reviewer-ready | 业务负责人直授金标准评审人就绪,指令原文「金标准评审人就绪 = 本人(盲评身份隔离按 PT-20/PT-23 要求执行)」。评审人=业务负责人本人;盲评身份隔离由执行侧落实:评审包去臂标、run-id↔臂映射封存(哈希登记)至评审完成。P8 前置③解除;至此 P8 前置全齐 |
| 2026-10-27 | S2-P8 | S4 影子试点执行会话(ZCode,本会话) | claimed | 按 §0 规则 1 认领(§1.1 P8=ready,三项直授 2026-10-27 落档)。产出:S4 运行规格 `scripts/fleet/s4/spec_tasks.json`(24 任务冻结输入操作化:逐任务验收命令/允许路径/预算四要素;分层 10/11/3 与冻结清单一致)、`scripts/fleet/s4/s4_harness.py`(隔离 worktree 工厂/BudgetManager 四要素强制/基线零新增失败比较/路径合规/哈希链 journal/72 次随机序队列 seed=20261027)+ 18 条单测 + PT-01 输入包(AUTH-01…15 夹具,经真实 assess_source_authority 逐条校验 15/15 一致)。执行裁定 9 项(base_commit=3682f2c S2 收官、zcode 无头运行时零凭证零 C-13 外发、token 计量/成本折算 OQ-4 临时口径、OQ-2 数据集运行内副本注入、端口注入、盲评映射封存、已知限制如实登记)详见 `reports/fleet/s4/EXECUTION-RECORD.md`,留 T0/业务负责人复核。前提①–④+P8 三直授只读核验通过;产物只进本分支;未推送 |
| 2026-10-27 | S2-P8 | S4 影子试点执行会话(ZCode,本会话) | released | 72/72 运行完成且全部可追溯(journal 哈希链 verify=true,665 条历史坏段已 repair 并备份;逐运行 run.json/attempt/补丁/判据五件套齐)。**结果:12 passed / 60 failed;三臂机器最终验收各 4/22,95% CI [0.045, 0.364]**(bootstrap;区间完全重叠,不能证明任何一臂普遍优越)。**执行类别(用量自 CLI DB 全量恢复,append-only):完整 22 / 部分受限流 10 / 从未执行 40**(三路并发触发供应商 rate_limited,如实重分类为基础设施截断,不计能力失败)。**全局成本总闸突破(恢复口径 ¥198.08 > ¥189.20)**——运行时熔断因扣减口径(¥91.02)未触发,计量缺陷如实披露;按直授原文"超限即停并记失败,不放宽"实验就此收口,未执行运行不重跑。失败构成:纯验收 34/纯预算 17/预算+验收 5/尝试前耗尽 4;数据/权限违规 0(路径 0、提交 0、零云调用、凭证零接触、DEC-002-R1 通道零消费)。预算校准发现:低档 80K 系统性偏紧、中档对流水线一次尝试即逼近、高档余量足、流水线成本约单智能体 2–3 倍(全部原始分项留档可重算)。报告:`reports/fleet/s4/s4-shadow-pilot-report-2026-10-27.md`;指标 `metrics.json`;盲评包 `blind/R001–R072`(去臂标),映射封存 `blind/sealed-mapping.json`(不入库,sha256 b79de53b… 入 journal blind_sealed 事件);PT-20/PT-23 人工金标准待评审人(业务负责人本人)盲评,评审完成后开启映射补记人工判据列。**P8 机器侧交付完毕;S4 出口待人工评审 + 业务负责人审阅报告决定是否进入 S5(P9)**。未推送;未合并 main(收账归 T0) |
| 2026-10-28 | T0 | 舰队主线会话(评审+验收代书,业务负责人授权) | s4-gold-review-done | 金标准盲评完成并揭盲:协议事故(原封存哈希系流程缺陷,尽度判非篡改)经补封 seq651 修复,盲性完整;结论 PT-23 A(R005)/C(R025) PASS、B(R055) FAIL,PT-20 三臂 FAIL(零产出);CI/成本闸/失败构成独立复算全吻合;S4 验收通过(测量性)。收账:分支合入 main,§1.1 P8 done |
| 2026-10-28 | T0 | 业务负责人直授(主线会话代书) | s4-signed-s5-deferred | 业务负责人签收 S4 报告并裁定 S5 暂缓(原文引用「S4 签收,S5 暂缓」);恢复触发条件与 S4 三教训预置同 §1.1 P9 行;舰队保持轻量治理(登记表/worktree/验收)持续服务一切后续工作;DEC-004(分支保护)独立执行,不随 S5 暂缓 |
| 2026-10-29 | T0 | 舰队主线会话(核验+代书) | dec004-probe-pass | DEC-004 落地核验通过:业务负责人经 Web UI 配置 ruleset `main-protection`(id 26087907,Enforcement=Active,目标=main,Block force pushes + Restrict deletions 均启用;Require PR 未启用保留直推工作流),三张截图逐项核对通过(名称/目标/两规则/Active/已保存)。T0 执行行为负测:孪生提交(与远端 main 168281d 同树同父、仅 SHA 不同 a749b2d)非快进 force push 被拒——GH013 "Cannot force-push to this branch",远端 SHA 事前事后均 168281d 零改动,规则对仓库所有者本人同样强制(方法注记:原拟"同 SHA force push"为无效测试,git 对相同 SHA 报 Everything up-to-date 不触发服务端规则,故改孪生提交法)。契约 v1.5.2 patch(§0 No.8 + BLOCKED 行 server_protection→enabled_and_trusted + C-07 谓词⑥括注);P9 前提「rulesets 非空已核验」达成,S5 仍暂缓 |
| 2026-11-17 | T0 | 业务负责人直授(主线会话代书) | fleet-decommissioned | 业务负责人确认弃用智谱开发舰队,方案「文档封存、零删除」(登记:handoff §0;本会话运行时核验:无 worker/harness 进程、无 cron/systemd/tmux 舰队条目、rka-fleet-s4 工作区已不存在;DEC-002-R1 通道从未启用零消费,硬过期 2026-12-31 自然失效;智谱 API key 为 zcode CLI 日常编码共用,不随舰队撤销)。S5 恢复触发作废(§1.1 P9 改 cancelled),重启须全新提案;S4 证据(reports/fleet/s4/,只追加不覆盖)、scripts/fleet/、packages/fleet_control/ 与契约/架构/路线图文档全部保留;DEC-004 远端分支保护留置不动;遗留:worktree fleet-adapter-offline 未提交修改去留待业务负责人裁定,未裁定期保持原样 |
| 2026-11-17 | T0 | 业务负责人直授(主线会话代书) | fleet-adapter-discarded | 业务负责人裁定「丢弃」:worktree fleet-adapter-offline(分支 fleet/offline-model-runtime-adapter)内全部未提交内容丢弃——3 个修改文件(event_store.py/workspace_manager.py/test_event_store.py)+ 17 个未跟踪文件(controlled_commit/isolated_worker/model_runtime_adapter/model_runtime_entrypoint/runtime_ledger/session_lifecycle/single_task_orchestrator 七模块、四测试、三份 2026-10-29 离线验证报告)。清理前核验:分支无独立提交(1a2a1fe 已含于 main)、无远端跟踪分支;worktree 已 remove --force,分支已 -d 删除;主仓与其他 worktree 不受影响。会话级临时备份在 /tmp/fleet-adapter-offline-discard-2026-11-17/(重启即失,仓库不留档);弃用封存的遗留项至此全部闭环 |
