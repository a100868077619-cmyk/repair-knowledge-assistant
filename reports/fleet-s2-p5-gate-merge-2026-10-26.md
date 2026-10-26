# S2-P5 验收报告 — Gate Engine + Merge Controller(2026-10-26)

- 轨道:S2-P5(并行轨道登记表 §6 已认领,worktree `fleet/s2-p5`,单笔提交)
- 依据契约:`docs/design/dev-fleet-orchestration-contracts-v1.0.0.md`(v1.0.0,
  含 v1.0.1 映射补注 / v1.1.0 / v1.2.0 码登记)§C-01/§C-02/§C-06/§C-07/
  §C-09/§C-10/§C-11/§C-14;架构稿 §4.5(漂移失效矩阵)/§4.7(服务端强制);
  S3 测试设计 N01–N05/N20/N26 条目;OQ-1/OQ-4/OQ-8 处置方向
- 所有权内写入:`packages/fleet_control/fleet_control/gate_engine.py`、
  `merge_controller.py`、`tests/p5_fixture.py`、`tests/test_gate_engine.py`、
  `tests/test_merge_controller.py`;未触禁入区,未改契约文档

## 0. 统一前提核验(只读,开工前完成)

| 前提 | 结论 |
|------|------|
| ① 契约 v1.0.0 在库 | ✓(86,983 字节,§25 指针指向 v1.0.0) |
| ② §25 指针 + DEC-101 | ✓(§25 第五次更新指向 v1.0.0;DEC-101 = A,2026-10-25 业务负责人裁决,§37 带记录) |
| ③ DEC-003 冻结 | ✓(2026-10-26,登记表 §6 dec003-frozen 行) |
| ④ 登记表认领 | ✓(§6 追加 S2-P5 claimed 行;§1.1 P5=ready) |

## 1. 交付物

| 文件 | 内容 |
|------|------|
| `fleet_control/gate_engine.py` | §C-06 GateRecord 生命周期:G0–G4 执行器编排(契约序、首个非 pass 即停并出记录)、五元组绑定由引擎从存储候选 + 引擎配置盖印(执行器报告不能自选绑定)、evidence_digest 必填(缺失/非法时以运行结果摘要兜底并降级 error 记录)、超时不出记录(N03(d))、append-only 失效(object_changed,双写拒)、§4.5 记录域五行的失效矩阵执行器 + 七行声明表、latest-wins 记录选择(谓词①输入)、aux 审计(拒绝必审计,审计失败 STORE_UNAVAILABLE fail-closed) |
| `fleet_control/merge_controller.py` | §C-09 合并队列服务切片:候选构建(rebuild 先失效后建、级联 stale)、谓词八项求值(纯读预览)/强制执行(唯一主干出口)、C-02 PV 五组合处置(S0 告警 + 全局冻结联动)、巡检 report/解除(green+人确认)、revert 补偿 Effect 化(request_revert 建一个 Effect + 未决即冻结;dispatch_revert 派发标记先行 + 唯一出口 vcs.revert + executed;P6 reconciler 对账 confirmed;complete_revert confirmed→reconciled + Merge.reverted_by)、C-02 revert 终态映射表、aux 审计 + cp_state + s0_alerts(append-only) |
| `tests/p5_fixture.py` | MergeWorld(P1 库 + P2 TaskWorld + P5 双引擎,单时钟单冻结源)、ScriptedGateExecutor、FakeVCS/FakeVerifier、RevertAdapter、queue_task 合法流水线(draft→merge_queued,MC 构建候选) |
| `tests/test_gate_engine.py` | 23 条 |
| `tests/test_merge_controller.py` | 51 条 |

## 2. 契约对照(实现要点)

- **§C-06**:仅 GateEngine 真实执行后创建 GateRecord;绑定五元组
  (candidate_sha/base_sha/pr_head_sha/policy_version/executor_version);
  创建/失效发 object_created/object_changed 事件入哈希链;G5 不产生
  GateRecord(P5 不涉 ApprovalRecord 写入);GATE_STALE_RECORD 触发语义 =
  失效记录被求值引用(C-09 谓词①"未失效"检查)。
- **§C-09 谓词八项**(`evaluate_merge` 求值序 ④→⑧→⑥→⑦→①→②③→⑤,
  环境级 fail-closed 先于证据检查):
  ① G0–G4 各有 pass GateRecord 绑定五元组且未失效;
  ② ApprovalRecord approve 四元组相等 + 批准时点具权限(注入校验器,
  未接线 = fail-closed)+ 未过期未撤销;
  ③ 试点期 issuer.type=human(judge/policy_auto 仅建议 → APPROVAL_AUTHORITY);
  ④ candidate_sha == 队列当前实际候选(active 而非队头 → CANDIDATE_MISMATCH;
  stale → CANDIDATE_STALE;未入队/终态 → REJECT_NOT_QUEUED);
  ⑤ 候选全部提交有有效 CommitRecord 且代次 == 当前代次(Lease 最大代次);
  ⑥ server_protection == enabled_and_trusted(unknown/其余一律
  SERVER_PROTECTION_UNKNOWN,freeze=是);
  ⑦ 控制面/策略/存储/必需执行器可用(probe 注入,False →
  STORE/POLICY/EXECUTOR_UNAVAILABLE,freeze+retryable);
  ⑧ 无未解除全局冻结(控制态 ∨ 外部 provider ∨ revert 未决 ∨ 巡检红/unknown)。
- **§C-09 通道**:merge/revert/build 仅队列服务身份
  (platform_service/control_plane),其余 actor → REJECT_NOT_QUEUED
  (subcode=CHANNEL_NOT_QUEUE_SERVICE),先拒后执行零副作用(N01(e)/N26(b))。
- **§C-02 PV 五组合**:green+true→completed;green+false→recovery_required
  +S0(矛盾态);red+true→recovery_required+S0(先核补偿);red+false→
  recovery_required+S0+全局冻结;unknown→recovery_required+S0+全局冻结。
  pv_decision 为纯函数表,execute_merge 落副作用(S0 告警/冻结置位)。
- **§C-02 revert**:revert 未决 ⇒ 全局冻结;confirmed ≠ 补偿完成(保持
  recovery_required);reconciled(主干核验存在)= 补偿完成 → 满足恢复闸门
  后 failed 专用转换;manual_disposition 人裁决。终态映射以 REVERT_STATE_MAPPING
  落字并与 P2 的 R14 验证器组合贯通。
- **§4.5 失效矩阵**:七行声明表逐行落字;记录域五行(pr_head/base/队列前序/
  policy/executor)由 invalidate_for_drift 执行;generation/保护两行为谓词域
  (COMMIT_STALE_GENERATION / SERVER_PROTECTION_UNKNOWN),试图走记录失效
  即拒(DRIFT_ROW_NOT_RECORD_SCOPED)。
- **事件化**:全部写入经 P1 `commit_transition`(GateRecord/MergeCandidate/
  Merge/Effect 单聚合操作;Effect 携带 14 列全量 outbox_snapshot,可空列显式
  null;keyed 操作幂等键按 P6 惯例 `fx:<effect_id>:<purpose>:v<version>`)。

## 3. DoD 对照

| DoD 项 | 测试 |
|--------|------|
| 谓词八项逐项正反 | IdentityTests×4(④ 未入队/stale/mismatch/终态);GatePredicateTests×6(① 正例/版本失配 GATE_MISSING/超时缺记录/reject→GATE_FAILED/escalate→GATE_ESCALATED/error→GATE_ERROR/失效引用 GATE_STALE_RECORD);ApprovalPredicateTests×8(②③ 缺失/过期/撤销/judge/未接线权限/无权/自批/错绑忽略);CommitPredicateTests×3(⑤ 未声明/无记录/旧代次);EnvironmentPredicateTests×5(⑥ unknown/非 enabled、⑦ 三依赖、⑧ 外部冻结源);正例含全谓词 hold 断言 |
| PV 五组合处置 | PVDisposalTests×7:纯表 5 行 + freeze/s0 旗标逐格断言;green/true 全链路无冻结;green/false、red/true 有警无冻结;red/false、unknown(×commit_present 两腿)冻结并在续求值复现 MERGE_FROZEN |
| 候选漂移矩阵 | GateEngine 漂移组×8(矩阵行完整性、环境两行谓词域拒、三候选域行逐行失效 + 复用为空、policy 作用域、executor 兼容声明/默认全失效);MergeController 重建组×4(rebuild stale + 记录失效 + AR 免写、级联 stale + 求值 CANDIDATE_STALE) |
| GATE_STALE_RECORD 触发 | 失效记录被求值引用 → 码 + detail.gate_record_id 精确指认(C-06 RC9 语义) |
| CANDIDATE_MISMATCH 触发 | active 非队头(重建竞态)→ 码 + queue_candidate_sha 对照;stale/未入队/终态分码不混 |
| server_protection=unknown fail-closed(真实合并拒,dry-run 预览除外) | evaluate_merge(纯读预览)在 unknown 下返回 allowed=False 而非异常;execute_merge 抛 SERVER_PROTECTION_UNKNOWN(freeze=是)且 vcs.merges 为空、零对象写入、候选保持 active、拒绝入审计——先拒后执行本身即测试项 ✓ |

## 4. 不变量 I 态证据(本切片范围)

| 不变量 | 证据(P5 测试) |
|--------|----------------|
| N1 主干唯一写者 | UniqueExitTests×6:通道外 actor merge → REJECT_NOT_QUEUED 且 vcs 零调用(N01(e)/N26(b) 通道语义);revert 派发/对账完成同样通道校验;reconciler 对 unknown revert 永不盲发(vcs.reverts 空);谓词⑥ unknown 真实合并全拒。服务端 receive-pack 拒绝(N01(a)–(d))依赖 F-GIT 环境,归 P7 IT |
| N2 闸门完备 + 审批绑定 | 谓词①六态(缺/失配/超时/reject/escalate/error/失效)逐码;谓词②③八变体逐码;GATE_MISSING 与 GATE_FAILED 语义不混(N02 注意点) |
| N3 候选绑定与漂移失效 | 重建 stale(先失效后建,无双可求值窗口)、级联 stale、旧证据求值 CANDIDATE_STALE、竞态 CANDIDATE_MISMATCH、失效引用 GATE_STALE_RECORD、五元组任一分量失配 → GATE_MISSING(N05 UT 腿全断言;RA 腿并发深化为 P7) |

## 5. 实现期解释登记(七项,待 T1 复核)

1. **求值序**:④→⑧→⑥→⑦→①→②③→⑤。契约未钉序;取"环境级 fail-closed
   先于证据",使 unknown 保护无论证据多全都先拒(P5 注记要求的行为)。
2. **CANDIDATE_MISMATCH/CANDIDATE_STALE 判据(OQ-8)**:采用 T2 建议方向——
   入参候选 status=stale → STALE;active 而非队头 → MISMATCH;两码必拒。
   单码硬断言已落测试,待 T1 定案后如需对调仅改判据一处。
3. **GATE_MISSING vs GATE_STALE_RECORD**:按五元组查无记录 → MISSING;
   latest-wins 命中记录但 invalidated_at 非空 → STALE_RECORD(C-06 字面)。
4. **latest-wins**:同 gate_id 多记录(重跑)按 objects.updated_at 取最新,
   id 全序破平;后到的 reject/error 压过先前的 pass。
5. **审批漂移失效免写**:GateRecord 有 invalidated_at(写),ApprovalRecord
   无该字段——§C-07"四元组绑定变化自动失效"实现为 §C-09② 求值期绑定相等,
   不产生撤销写(与人撤 APPROVAL_REVOKED 分码不混)。
6. **权限校验器未接线 = fail-closed**:谓词②"批准时点具权限"经注入校验器
   核验;未接线报 APPROVAL_AUTHORITY(不是放行)。生产由 CP 接线 PolicyEngine。
7. **revert 派发通道**:capability=unknown 按 C-11"先查后发、查不到不发"——
   自动 reconciler 对未派发 unknown Effect 只查不发(P6 语义,测试断言
   manual_disposition 且 vcs.reverts 空);首次外发仅经授权的队列服务通道
   (dispatch_revert:标记先行→外呼→executed),对账 confirmed 后由
   complete_revert 以主干核验证据推进 reconciled。

另两处 S2 切片口径(非契约歧义,列此备查):⑥ 保护 provider 未接线按
unknown(fail-closed,§4.7"未服务端强制");⑦ 可用性 probe 仅已接线者参与
表决(未接线 = 尚非依赖;存储层自身失败天然 fail-closed)。

## 6. 验证

- 套件:`.venv/bin/python -m unittest discover -s packages/fleet_control/tests`
  → **321/321,三连跑全绿**(P1 65 + P3 52 + P2 65 + P6 65 = 247 既有零回归;
  P5 新增 74 = 23 gate + 51 merge)。
- 按 §0 followups-convention(2026-10-26):fleet worktree 仅跑 fleet_control
  套件,检索/业务类回归以主仓为准——本包未跑检索回归,符合既定口径。
- 集成证据:P5 产物与 P2 FSM 贯通——merge_queued→completed(R12,六严格前置)
  与 merge_queued→recovery_required(R13)→ revert Effect 全生命周期 →
  recovery_required→failed(R14 专用转换)两条端到端链路在
  TaskFsmIntegrationTests 落地。

## 7. 遗留与提请

1. `packages/fleet_control/fleet_control/__init__.py` docstring(三模块现状)
   待主线收账时随 P5 一并更新(沿用 P2/P6 惯例,不在本包内改)。
2. 登记表 §1.1 P5 状态同步与 §6 released 行由主线收账(认领行已在主仓
   登记表 §6 追加,随主线提交收链)。
3. 候选完全原子换队的"每时刻恰一当前候选"完整实现归生产队列服务(S5);
   本切片以"先失效后建"消除双可求值窗口,窗口期求值 fail-closed 拒绝。
4. 第 5 节七项解释 + 两处切片口径提请 T1 复核;如对 OQ-8 判据另有裁定,
   实现仅 `evaluate_merge` 身份段一处需对调。
