# S2-P6 验收报告 — Trace Collector + Effect Reconciler(2026-10-26)

- 轨道:S2-P6(Wave D;登记表 §1.1 ready,插队开工,依赖 P1 已入库)
- 会话:S2-P6 接手会话(本会话);分支 `fleet/s2-p6`(worktree
  `/home/hj/projects/rka-s2-p6`),单笔提交,未推送
- 所有权内写入:仅 `packages/fleet_control/fleet_control/trace_collector.py`、
  `effect_reconciler.py` 及 `packages/fleet_control/tests/` 下本包新文件、
  `reports/` 本包报告与证据;未触碰任何既有文件与 §3 禁入区
- 契约基线:v1.0.0(含 v1.0.1/v1.1.0 修订,文件名未更名);S3 设计
  `fleet-s3-test-design-v0.1.md` §2.13/2.14/2.15/2.23/2.24/2.27/2.28

## 1. 统一前提核验(①–④,全部通过)

| # | 前提 | 核验证据 |
|---|------|---------|
| ① | 契约 v1.0.0 合并稿存在 | `docs/design/dev-fleet-orchestration-contracts-v1.0.0.md`(git 98efcbd) |
| ② | 路线图 §25 指针 → v1.0.0 且 §34 后记录含 DEC-101 裁决 | §25(行 890)指向 v1.0.0;DEC-101 = A(2026-10-25)见 §25 收口段与契约 C-02 §DEC-101 登记块 |
| ③ | DEC-003 已冻结 | 登记表 §6 行 `dec003-frozen`(2026-10-26,业务负责人直授) |
| ④ | 本会话已在登记表 §6 认领 S2-P6 | 本分支在 §6 追加 claimed 行(§6 无 P6 预登记行,按 §0 规则 1 自行认领)+ released 行 |

## 2. 交付物

### 2.1 `fleet_control/trace_collector.py`(§C-12)

- **span/checkpoint 记录**:`record_span` / `record_checkpoint`。seq 按
  trace 内 span 链头 +1 分配;prev_hash / prev_checkpoint_hash 链式链接,
  首元使用确定性起源摘要 `SHA256("fleet.traces.origin:{kind}:{trace_id}")`
  (契约对首元 prev 值不定义,向量均为外部供给;此处取确定性派生,仅
  链内链接受验证,不影响互操作);span_hash / checkpoint_hash 按 C-12
  排除表全记录复算;经 P1 EventStore 以 keyless
  `span_recorded`/`checkpoint_recorded` 操作落库(v1.1.0 实现期澄清③:
  null primary、不携幂等键;写路径由 P1 复验链与 UNIQUE(trace_id, seq))。
- **全记录哈希链**:事件层(层 1)复用 P1 的 `hash_event_record` 语义
  (seq/event_id/type/created_at/trace_id 全部入哈希)。
- **锚点三层**:层 1 事件全记录链;层 2 trace 内 span 链(prev 链接 +
  span_hash 复算 + UNIQUE 约束);层 3 checkpoint 链(prev 链接 +
  checkpoint_hash 复算 + `chain_head` 必须锚定 `last_seq` 处 span 的
  span_hash)。注:checkpoints DDL 无 `store` 列,行级复算按 C-01 常量
  `store="anchor"` 重建完整记录(测试 N24 腿印证)。
- **验证作业** `verify(store)`:只读(URI `mode=ro` 打开)三链重放,
  产出 `{valid, violations, checked, invalidated_evidence}`;违规统一
  `code=TRACE_CHAIN_INVALID`,`subcode ∈ {BROKEN, REORDERED, DUP_SEQ,
  TRUNCATED}`,判定优先级确定化:重复序号 → 结构断裂(中段断档)→
  重排(行序连续但内容链序不一致)→ 截断(存储行为事件证明链的严格
  前缀)→ 链接/哈希/跨层不一致(BROKEN)。截断检测依据三层冗余:
  append-only 事件流仍证明被删尾部(触发表已由 append-only 触发器
  保护)。`invalidated_evidence` 列出失效 trace,供 Gate Engine(P5)
  联动失效 GateRecord/Approval(本切片只报告,不越权改他模块对象)。
- **诚实边界**:拒绝 `payload_class="D3"` 的 span;拒绝凭证形内容
  (PEM 块标记、`api_key/secret/password/token/credential =` 赋值模式)
  出现在 `error`/`artifact_refs`(模块码 `TRACE_D3_FORBIDDEN`);
  访问(追加仅控制面)与保留(默认 180d)属控制面职责,不在本模块。

### 2.2 `fleet_control/effect_reconciler.py`(§C-11 + §C-02)

- **派发标记**:外呼前经专用 `effect_dispatch_marked` 事件持久化
  `dispatch_started_at`(状态仍 intent;该事件类型仅限首次标记写,
  由 P1 写路径强制)。
- **五窗口语义与恢复**(C-11 W1–W5):
  - W1(事务提交前):无 Effect 记录、无副作用,扫描无事可做;
  - W2(intent 无标记):按原键安全首次派发;
  - W3/W4(标记后结果未知 / 成功未记录):对账优先——查得成功证据 →
    `confirmed`(记录 executed→confirmed;intent/retry 态则
    executed→confirmed 双迁移一次完成);idempotent 查不到 → 按原键
    受控重派一次(S3 设计 N23 对照腿,目标侧去重);non_idempotent /
    unknown 查不到或不确定 → **不重发**,`manual_disposition` + S1 告警;
  - W5(executed 未确认):对账 → confirmed / retry / manual_disposition。
- **unknown 从严**:unknown 一律按「先查后发,查不到不发」——含 W2
  首派也先查;查得成功证据 → 直接补 executed→confirmed(零发送);
  查不到/不确定 → manual_disposition + S1 告警,零外呼。
- **对账判定表**:目标查询只有 `found_success/not_found/unknown`,执行
  只有 `success/definite_failure/unknown`;confirmed 仅认目标侧查询证据,
  不认自身发送响应(注册解释,见 §5);adapter 异常 = 结果未知 → 进入
  对账车道,绝不虚构结果。`confirmed` 免疫重放(再扫描零接触、零查询)。
- **退避**:`next_action_at = now + min(30s × 2^attempts, 1h)`,attempts
  取自增后的投影值(字面读法,首次重试等 60s;见 §5)。重试预算
  `max_scheduled_retries`(构造参数,默认 5;C-11 将 Effect 重试预算
  留给控制面)耗尽 → manual_disposition + S1 告警,不静默放弃。
- **调度投影事件化(C-10 ③)**:attempts/next_action_at 的每次变更随
  Effect 的 state_transition(object_changed 承载不确定态标记)携带
  14 列完整 `outbox_snapshot`,零直写 outbox 表;重放逐字段一致由
  `verify_integrity` 断言。无 `retry→retry` 边:重试态再失败按
  `retry→executed→retry` 双迁移记录;executed 态受控重派的补证据走
  `object_changed`(禁止伪造 executed→executed 状态迁移)。
- **受限恢复六检查(C-02 冻结期)**:`restricted_recovery(effect_id,
  authorization)`——①目标核验(adapter 必须 declares 该 target,否则
  `RECONCILE_TARGET_MISMATCH`);②授权核验(authorization 形态完整 +
  effect 在列 + created_at 早于 freeze_started_at,否则
  `RECONCILE_NOT_AUTHORIZED`,拒绝亦留审计);③租约/代次核验
  (authorization 的 workspace_id/lease_generation 必须与 effect payload
  记账字段一致,否则 `RECONCILE_GENERATION_STALE`——旧代次不得执行);
  ④单飞(进程级按 (store, effect) 锁注册表,所有实例共享;并发者得
  `skipped_in_flight`);⑤审计(准入/拒绝/结果均入 audit_log);
  ⑥派发前对账(受限路径强制对账优先;未标记 intent 的补偿 Effect
  永不首发)。`scan(recovery_mode=True)` 暂停一切普通派发。
- **目标接缝**:`TargetAdapter`(declares/query/execute)注入;DEC-002
  供应商矩阵为空,本模块不附带任何真实目标,测试 adapter 仅存测试
  夹具(OQ-6 会签口径)。

## 3. DoD 证据(逐项)

| DoD 项 | 证据 | 结果 |
|--------|------|------|
| 三向量复算(N24,逐字节) | `test_contract_n24_three_vectors.py`:两独立实现(模块 canonical_json+hash_* 与测试内 `independent_jcs`/`independent_hash`,不共享规范化代码)× 三向量 = 6 哈希与 6 规范串全部与契约**逐字节**一致(UTF-8 比较);反向腿(trace_id 单字符翻转)两实现哈希必变;专项腿:RC7 六键旧 Checkpoint 串缺 `checkpoint_id`,非合法规范化形态(合法 canonical 需 7 键)且哈希异于修复值;三向量互锁腿(V3 chain_head 锚定 V1 复算 span_hash、同 trace、V2 prev = genesis) | 4/4 绿 |
| 链篡改检测(含 N27 元数据篡改) | `test_contract_n15_chain_tamper.py`:六腿判定矩阵——(a) 篡改 payload→BROKEN;(b) 中段删行→BROKEN;(c) seq 互换内容随行→REORDERED;(d) 删尾 span+checkpoint→TRUNCATED(span/checkpoint 双层);(e) DDL UNIQUE 拒绝重复 seq + 事件流重链腿→DUP_SEQ;证据保留不重建。`test_contract_n27_metadata_tamper.py`:四腿(event_id/type/created_at/trace_id)单独篡改、payload 位级不变(SHA-256 前后一致)、全部 TRACE_CHAIN_INVALID/BROKEN、验证作业只读、invalidated_evidence 在册 | 7/6 全绿 |
| 五窗口崩溃注入 | `test_contract_n13_windows_crash.py`:W1–W5 子进程真 SIGKILL(returncode −9),恢复后目标侧计数断言——W1 零行零调用;W2 恰一次首发;W3 idempotent 受控重派计数 1 / non_idempotent 零重发+manual_disposition+S1;W4 零二次调用确认;W5 确认后再扫描 immune(零接触)。全窗口恢复后 `verify_integrity` + 三链 `verify` 双证 | 7/7 绿 |
| unknown 不重发测试 | `test_contract_n14_n23_repeat_delivery.py`:`unknown_not_found_never_sends_and_dispositions`(零 execute 接触)、`unknown_found_success_confirms_without_send`(零新发送即确认)、`unknown_marked_w3_is_never_resent`;N23 non_idempotent 丢响应腿(计数保持 1)与 idempotent 对照腿(受控恢复计数 1);N14 (a) 幂等重复投递业务计数 1 + 响应回声、(b) 标记态 non_idempotent 走对账不重发(守卫钩子断言不进首发路径)、(c) 四线程并发单飞 ≤1 次外呼 | 9/9 绿 |
| I 态证据 | §4 不变量映射;五窗口机器可核证据 `reports/fleet-s2-p6-five-window-crash-evidence.json`(7 窗/腿全 PASS,真实 SIGKILL + fsync 目标日志) | 在档 |

## 4. I 态证据映射(本切片范围)

| 不变量 | 语义 | 本切片证据 |
|--------|------|-----------|
| N8 副作用可对账 | 至少一次投递下不重不漏 | N13 五窗口 7 测试 + N14 三腿 + N23 双能力腿 + 证据 JSON;全部以 fsync 目标日志计数为准 |
| N10 Trace 可验 | 三链可复算,篡改必检、分类精确 | N15 六腿子码矩阵 + N24 六哈希逐字节 + N27 四腿元数据必检;验证作业只读、证据保留 |
| (辅助)N7 原子性 | Effect 调度投影事件化 | 全部 reconciler 流程后 `verify_integrity()` 通过(182 套件内嵌断言) |

范围声明:N8/N10 于本切片为**模块与契约测试范围的 I 态**(判定函数、
恢复器、验证作业级);S3(P7)按设计在全量集成环境复验(N13/N23 的
IT 腿、故障注入全矩阵)后升 G。

## 5. 实现期解释(登记待 T1 复核;均不放宽契约)

1. **confirmed 判定**:confirmed 仅从目标侧查询证据到达(`found_success`
   → executed→confirmed);自身发送的成功响应只记 executed。依据 C-11
   「对账:…成功→confirmed」的字面(确认 = 对账成功)与 N13/W5 设计
   (恢复经对账确认)。
2. **退避基数**:delay = min(30s × 2^attempts, 1h) 中 attempts 取**自增
   后**投影值(首次重试 60s)。C-10 ③字面;若 T1 取自增前读法(30s),
   仅测试常数表与一处实现行需改,语义不变。
3. **Effect 重试预算**:`max_scheduled_retries` 构造参数(默认 5),耗尽
   → manual_disposition + S1 告警。C-11「retry(确定失败,预算内)」
   未定义 Effect 侧预算载体;Task.budget.max_attempts 属 Task 控制器
   (P2)接线,届时可由构造参数传入。
4. **受限恢复授权形态**:authorization = {approver, basis,
   freeze_started_at, workspace_id, lease_generation, effect_ids},为
   C-02 六检查的实现期具体化(契约未定 Schema);租约/代次核验取
   effect payload 记账字段与授权一致性(围栏语义:旧代次拒绝)。
5. **首元 prev_hash 起源摘要**:trace 首 span/checkpoint 的 prev 值契约
   不定义(向量外部供给);本实现取 `SHA256("fleet.traces.origin:…")`
   确定性派生,链内链接受全部验证,向量兼容不受影响。
6. **checkpoint 行 `store` 列**:DDL 无该列;验证按 C-01 常量
   `store="anchor"` 重建完整记录后复算(跨层比对含此字段)。
7. **trace_id 篡改的归属**:被篡改事件违规以**观测到的** trace_id 报告
   (原值在哈希内不可恢复);invalidated_evidence 仍非空,证据失效
   语义不变(N27 测试已按此断言)。

## 6. 验证与环境注记

- 套件:`.venv/bin/python -m unittest discover -s packages/fleet_control/tests
  -t packages/fleet_control/tests` → **182/182 绿**(P1 既有 65 + P3 既有
  52 零回归 + 本包新增 65)。
- 新增测试 65 条:collector 单测 12、N15 7、N24 4、N27 6、N13 五窗口 7、
  N14/N23 9、reconciler 单测 20。
- 证据:`reports/fleet-s2-p6-five-window-crash-evidence.json`(生成器
  `packages/fleet_control/tests/evidence_n13_five_windows.py`,7 窗/腿
  全 PASS)。
- 环境:fleet worktree 仅跑 fleet_control 套件(登记表 §6 followups-
  convention 口径);未运行检索/业务回归(本包零业务面改动)。
- 一处环境事故已即席纠正:证据脚本初版以目录路径误取仓库根,向仓库外
  `/home/hj/projects/reports/` 写出一份文件;已删除该目录并在脚本内
  改为 `parents[2]`(目录相对)修正。

## 7. 移交与提请

- 登记表 §6 已追加 claimed + released 两行;§1.1 P6 状态同步与 Wave B/C
  收账待主线(T0)按 2473307 先例执行。
- `packages/fleet_control/fleet_control/__init__.py` docstring 现为三模块
  现状;五模块现状更新沿 T0 followup 惯例留主线统一处理(所有权外)。
- GateRecord/Approval 联动失效接线(消费 `verify().invalidated_evidence`)
  归 P5 Gate Engine;建议 P5 以 `verify()` 报告为唯一失效信号源。
- P2(Task/Lease)落地后,Effect 重试预算建议从 Task.budget.max_attempts
  接线至 `max_scheduled_retries`。
