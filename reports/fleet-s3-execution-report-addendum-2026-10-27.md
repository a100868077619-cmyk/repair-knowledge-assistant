# S3 执行报告补充(S3-P7 Rework Addendum)——2026-10-27

- 性质:对 `fleet-s3-execution-report-2026-10-26.md` 的**返工补充**(按登记表
  T0 `s3-p7-rejected-n20` 行;原报告保留不改,本文件按 2026-10-27 立规
  "证据再生写新日期文件" 以新文件落档)
- 驳回项:N20(b2) 剩余竞态窗口——首轮 D-01 修复的"干线动作前复检"是
  **读**,与动作之间仍非原子;验收方独立复跑(集成套件 216 例 1 失败,
  定向复跑失败/通过/失败)证实概率性泄漏确定性存在
- 其余交付(探测、故障注入、27/28、D-01 修复方向)预核通过;三项裁决
  (越界追认+立规、P4 重测授权、G-01 范围)已由 T0 落档(6701a69)

## 1. D-01 v2 修复(atomic merge decision)

**机制**(T0 处方:候选状态迁移以 expected_version 乐观 CAS 在与合并效果
同一事务内完成):

1. **T1(原子决策)**:`execute_merge` 在谓词通过后,将候选
   `active→merging` 以 `object_changed` + expected_version 提交——
   单个 BEGIN IMMEDIATE 事务,内嵌版本 CAS。
   - §4.5 重建落在 CAS **前** → 版本已变 → `VERSION_CONFLICT` →
     以 `CANDIDATE_STALE` 拒绝(零副作用);
   - 重建落在 CAS **后** → 其 stale-mark 自身的 CAS 撞上 `merging` 态
     (版本已变)→ VERSION_CONFLICT → 重读 → 非 active → 跳过
     (D-01b 路径);
   - 读后写窗口不复存在:决策点即 CAS 本身。
2. **T1 keyed**:`idempotency_key = fleet.merge.candidate.<candidate_id>`,
   digest = 合并请求规范化摘要。中断后重入自动 dedup 恢复;同候选不同
   合并请求 → `IDEMPOTENCY_CONFLICT`。
3. **T2(合并效果落档)**:Merge 对象创建 + 候选 `merging→merged`
   **同一事务**(单聚合断言合法:Merge 新建、候选为主聚合自带 CAS)。
4. **失败回滚**:vcs.merge 异常 → `merging→active`(CAS);回滚也丢失 →
   `MERGE_FROZEN` + S0 告警,队列冻结升人(绝不半合并)。
5. **状态机口径**:C-01 MergeCandidate status 枚举增 `merging`
   (T0 裁决授权;**请 T1 随包登记**,minor);`evaluate_merge` 对
   `merging` 态拒 `REJECT_NOT_QUEUED`(在途合并不可求值)。

**为何窗口闭合(构造性论证)**:重建只能影响候选版本的三个时点——
CAS 前(版本变 → CAS 拒)、CAS 事务内(BEGIN IMMEDIATE 串行化,不存在
交错)、CAS 后(候选非 active,重建根本不将其列入 stale-mark 目标集;
即便并发撞版本,其 CAS 也败)。合并的 trunk 动作发生在 CAS 提交之后,
此后不存在任何能让候选回到"可被标记 stale"的路径。

## 2. 复验证据(全部新日期文件,未覆盖任何既有工件)

| 项 | 文件 | 结果 |
|---|---|---|
| N20 测试 harness(双方向各 **200** 轮) | `packages/fleet_control/tests/integration/test_n20_expiry_rebuild_race.py` | 3 tests OK(b2=重建先发连续 200 轮 ≥50 ✓) |
| 独立应力 harness(双方向各 200 轮,含重建先发加权) | `reports/fleet-s3-n20-cas-recheck-evidence-2026-10-27.json`(生成器 `tests/integration/evidence_n20_race_stress.py`) | **0 泄漏 / 0 撕裂 / 0 裸存储错误 / 0 卡 merging**;结果码 {GATE_STALE_RECORD:194, MERGED:5, CANDIDATE_STALE:1}×两方向 |
| 28/28 全套件 | `test_s3_full_suite.py` | 140/140 OK |
| S2 全量回归 | discover tests/ | 394/394 OK |

运行命令:
`.venv/bin/python -m unittest packages/fleet_control/tests/integration/test_s3_full_suite.py`

## 3. 立规遵从与修正

- **证据再生**:本补充与 N20 证据均为新日期文件;`reports/fleet-s3-d01-*.json`
  (2026-10-26)原样保留为历史。P6 五窗口证据未再触碰。
- **runner 入库**:v1 探测 runner 仅存 /tmp,被系统 tmp 清理丢失(Q3 遗留
  风险成真);按 P4 重测授权落为 **`scripts/fleet/probes/run_probes.py`**
  (v2:修复 v1 的 raw 日志跨探针串写缺陷,新增 P4 完整序列)。2026-10-26
  指纹中的逐字命令记录仍是当日执行的完整证据。

## 4. P4 重测状态(授权已领,待 sudo 配合)

- 已就绪:stdlib 白名单代理夹具(零系统改动,Q1 选项 3)、nft 规则集、
  完整 A1–A7 判据序列(P4-S0 依赖检查通过后自动执行);
- 待办:**nftables 安装需要 sudo**——请在 P7 会话配合执行
  `sudo apt-get install -y nftables`(或告知已装),随后本会话运行
  `python scripts/fleet/probes/run_probes.py P4`,按原判据出指纹;
  通过前执行层维持 BLOCKED(契约 BLOCKED 登记册行已由 T0 更新)。
- 2026-10-27 S0 指纹(nft 仍缺时的 inconclusive 现状)已落
  `reports/fleet/probes/2026-10-27/`。

## 5. 请求复核

1. D-01 v2 的构造性论证与实现(merge_controller.py 两处 + event_store.py
   枚举一行;后者请 T1 随包登记);
2. `merging` 态引入对 C-01/C-02 的 minor 登记;
3. 复验通过后按主线流程收账(§1.1 P7、S4 门)。
