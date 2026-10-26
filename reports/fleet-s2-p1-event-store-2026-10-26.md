# S2-P1 EventStore 交付验收报告(2026-10-26)

- 轨道:**S2-P1(EventStore,关键路径第一包)**;会话自标识:S2-P1 接手会话
  (登记表 §6 2026-10-26 T0 预登记行,开工即认领生效,本报告为交付证明)
- 工作目录:`/home/hj/projects/rka-fleet-p1`(独立 worktree,分支 `fleet/s2-p1`)
- 所有权(写)遵守:`packages/fleet_control/fleet_control/event_store.py` +
  `packages/fleet_control/tests/` 下本包测试文件;另按 DoD 产出
  `reports/fleet-s2-p1-n12-crash-injection-evidence.json`(证据产物)与本报告
- 结论:**DoD 全部满足**;65/65 测试全绿;崩溃注入六点证据齐;未发现需要
  停工的契约矛盾(三处实现期解释已登记于 §4,待 T1 复核,均不阻塞)

---

## 1. 统一前提核验(开工前只读完成)

| 前提 | 结果 |
|------|------|
| ① `dev-fleet-orchestration-contracts-v1.0.0.md` 存在 | ✓(1237 行合并稿) |
| ② 路线图 §25 指向 v1.0.0 且 §34 后记录含 DEC-101 裁决 | ✓(§25 L890;§35「DEC-101 裁决:选 A」) |
| ③ DEC-003 已冻结 | ✓(试点清单头「已冻结(DEC-003,2026-10-26)」;登记表 §6 dec003-frozen 行) |
| ④ 本会话已在登记表 §6 认领 | ✓(S2-P1 预登记行;按行内指示未重复追加认领行) |

必读完成:契约 §C-10 全文、§C-01、§C-12(含三固定向量)、C-14 错误目录、
路线图 §8、S3 测试设计 N11/N12/N19/N25 条目与 F-TASK-CHAIN/F-EFFECT/F-INJECT 夹具定义。

## 2. 交付物

| 文件 | 内容 |
|------|------|
| `packages/fleet_control/fleet_control/event_store.py` | 按冻结契约逐条重构的 EventStore(全量替换 S1 垂直切片) |
| `packages/fleet_control/tests/fleet_fixture.py` | 合成夹具(契约向量命名空间) |
| `packages/fleet_control/tests/test_event_store.py` | 模块单测 36 例(重写) |
| `packages/fleet_control/tests/test_contract_n11_idempotency.py` | N11 契约测试 4 例(a–d 四腿) |
| `packages/fleet_control/tests/test_contract_n12_crash_injection.py` | N12 契约测试 3 例(六注入点) |
| `packages/fleet_control/tests/test_contract_n19_concurrency.py` | N19 契约测试 3 例(≥100 轮双方向) |
| `packages/fleet_control/tests/test_contract_n25_single_aggregate.py` | N25 契约测试 4 例(主腿+豁免腿) |
| `packages/fleet_control/tests/test_negative_subset_c10_c12.py` | N15/N24/N27/N28 子集 15 例(重写至契约 API) |
| `packages/fleet_control/tests/n12_crash_child.py` | N12 崩溃子进程(真 SIGKILL) |
| `packages/fleet_control/tests/evidence_n12_crash_injection.py` | 证据生成脚本 |
| `reports/fleet-s2-p1-n12-crash-injection-evidence.json` | 崩溃注入证据产物 |

## 3. 实现对照(冻结契约逐条)

- **七表 DDL 与迁移**:精确 C-10 DDL(objects/events/idempotency/outbox/
  trace_spans/checkpoints/audit_log,含 `UNIQUE(trace_id,seq)` 与四条
  append-only 触发器),WAL;`migrate_database()` + CLI
  `python -m fleet_control.event_store migrate|verify <db>`;`PRAGMA
  user_version=1`;既有切片库经白名单文本比对后原位升级,异物 Schema
  fail-closed(STORE_SCHEMA_INVALID)。
- **commit_transition**(C-10 伪码顺序逐步实现):
  BEGIN IMMEDIATE → I1 → 幂等查找先于版本检查(同键同摘要 ROLLBACK 返回
  first_result+deduplicated;同键异摘要 IDEMPOTENCY_CONFLICT)→ I2 → 单聚合
  断言(P2-6,写前评估,effect_created 豁免,违反 AGGREGATE_MISMATCH)→
  operation_id uuid4 → 事件 ID 预分配(顺序=组内写入序)→ R5 版本表初始化
  (库中不存在=absent)→ R4 干跑(仅推版本,调用方版本对双向校验)→
  new_version 预计算 → 主写循环(七类目录校验、C-01 Schema 校验、
  version_before==事务内最新版本、from/to_state 匹配、I3 逐事件钩子、
  全记录哈希链 genesis 初始化+逐事件推进)→ R5 终交叉核验(干跑 vs 写入
  投影逐对象终值、主对象终值==new_version)→ 组一致性(operation_result
  仅组终事件且全组唯一、event_ids 有序全等)→ I4 → 投影/幂等落库 → I5 →
  COMMIT → I6。
- **Effect/outbox**:effect_created 与 outbox_effects 1:1(连续后缀);
  快照 14 列精确(effect_id/键/摘要/目标/状态五重绑定一致);Effect 更新
  created_at 保留首次值、updated_at==事件时间;effect_dispatch_marked 仅限
  首次 dispatch_started_at 写入且 state=intent(C-10 ③ 专用语义);Effect
  事件一律携带完整 outbox_snapshot;object_created 禁建 Effect。
- **确定性重放**(C-10 重放算法):seq 从 1 连续、prev_hash 链、全记录哈希
  逐字节复算、payload JCS 往返比对、七类目录、C-01 Schema、版本/状态/创建
  不变量、operation_id 组连续且不复用、组闭合校验(keyed 全组同键同摘要、
  operation_result 恰一次且仅组终、event_ids 全等、new_version==投影终值;
  keyless 组零幂等字段)、span UNIQUE(trace_id,seq)+seq 连续+span 链复算、
  checkpoint 链复算+last_seq 锚定 span;事件日志与 audit_log 原样复制入
  临时库;五投影与活动库逐字段比较;全部通过后 checkpoint→原子
  `os.replace`;失败 abort 且活动文件逐字节不动;重复重放 digest 一致。
- **错误映射**:VERSION_CONFLICT / IDEMPOTENCY_CONFLICT /
  AGGREGATE_MISMATCH / STORE_UNAVAILABLE / TRACE_CHAIN_INVALID(含
  detail.subcode=BROKEN/DUP_SEQ)按 C-14;连接/锁超时一律映射
  STORE_UNAVAILABLE,不裸泄漏 SQLITE_BUSY(N19 ⑤)。

**切片移除项**(契约无据,不沿用):C-02 迁移白名单策略(属 P2 Task
Controller;C-10 写循环仅校验版本与 from/to_state)、单事件操作 API、
仅 Task 对象限制。`allowed_transitions` 参数与 STATE_POLICY_UNCONFIGURED/
STATE_TRANSITION_DENIED 两个契约外错误码随之移除。

## 4. 实现期解释登记(非矛盾,待 T1 复核;均不阻塞)

1. **创建操作的 expected_version**:伪码「ASSERT primary object exists AND
   version == expected_version」与 S3 设计 N11 首操作(空库
   object_created,expected_version=1,期望成功)按字面相抵。实现取:
   既有对象按 pre-state 断言;主对象不存在时要求 expected_version==1 且
   首个触达主对象的事件为创建事件,否则 VERSION_CONFLICT。依据:N11/N12/
   N19 三条已批准设计可同时满足,别无一致读法。
2. **effect_created 与 outbox_effects 的 1:1 形态**:caller 在 `events[]`
   内携带 effect_created(连续后缀)并传 `outbox_effects` 逐条等于其
   outbox_snapshot。依据:N12/N25 设计行文「events=[…+ effect_created,
   outbox_effects 1:1]」。
3. **无对象操作(span/checkpoint 批)**:primary 必须为 null 且不得携带
   幂等键(operation_result.new_version 无指涉);返回 `{event_ids}`。
   依据:N11(d) keyless 内部写;契约伪码未定义该形态,此为最小封闭读法。

另两处从严解释(已在代码 docstring 登记):checkpoint 首个 prev 值接受为
不透明摘要、后续须链接前一 checkpoint_hash,last_seq 须锚定存在 span 且
chain_head==该 span_hash(C-01 字段语义+向量 3 互锁,N24 interlock 测试
证明三向量同源);Effect 事件 outbox.created_at==创建快照值、
updated_at==事件时间按 C-10 payload 契约执行。

**契约开放项引用**(非本轨新开):OQ-3(单事务创建多个新聚合)按契约字面
放行非主新聚合创建、测试夹具保守不用;CT-2(events 物理列集)按合并稿
DDL 宽 payload_json 实现。

## 5. DoD 证据

### 5.1 测试全绿

```
.venv/bin/python -m unittest discover -s packages/fleet_control/tests -p "test_*.py"
Ran 65 tests in ~1.9s — OK
```

分文件:test_event_store 36;N11 4;N12 3;N19 3;N25 4;负向子集(N15/
N24/N27/N28)15。含 N19「两方向交错各 ≥100 轮,无双胜/双败」(100/100 恰
一胜一 VERSION_CONFLICT,输者重读 v6 重构造成功,链完整、组连续)。

### 5.2 fail-closed 路径覆盖(抽样列举)

IDEMPOTENCY_CONFLICT(零写入证明)、VERSION_CONFLICT(陈旧版本/缺对象/
版本对双向)、AGGREGATE_MISMATCH(keyed/keyless 双腿+零写入)、
UNKNOWN_EVENT_TYPE、EVENT_PAYLOAD_INVALID(spec/payload 未知字段、版本对、
from/to、state 借道 object_changed、非 state 对象迁移、operation_result
越位)、ACTOR_INVALID、OUTBOX_SNAPSHOT_INVALID(14 列/绑定/created_at
保留/updated_at 时点)、SPAN_INVALID/CHECKPOINT_INVALID、TRACE_SEQ_CONFLICT、
TRACE_CHAIN_INVALID(span_hash 伪造、prev 链断裂、checkpoint 链、非 JCS
payload、元数据篡改×5)、REPLAY_PROJECTION_INVALID(投影篡改/删除)、
STORE_SCHEMA_INVALID(异物 Schema)、STORE_UNAVAILABLE(锁超时)、
events/audit_log append-only 触发器。

### 5.3 崩溃注入重放一致性(证据:`reports/fleet-s2-p1-n12-crash-injection-evidence.json`)

机制 = 子进程 + 真 SIGKILL(N12 ⑤ 禁删行模拟),六注入点全覆盖:
- I1–I5:四投影 == OP-X 前基线(逐字节 dump 相等);replay 通过且
  replay_digest == 无注入基线 digest(同事件谱系逐字节一致);重提交
  (K_X,RQ_X) 全新成功(new_version=5,无 dedup);无孤立事件行。
- I6:提交已生效(events 6、outbox 1、Task v5、idempotency 含 K_X);
  replay 闭合;重提交 → deduplicated=true(幂等恢复,不产生第二份效果)。
- 同一 test 内六点各自独立子例/独立临时库(N12 ④)。

### 5.4 不变量 I 态证据对照(映射 = S3 设计 §3)

| 不变量 | 对应设计 | 本轨证据 |
|--------|---------|---------|
| N7 状态转换原子/乐观并发 | N12/N19/N25 | §5.3 六点崩溃证据;N19 100 轮×2 向;N25 主腿+零写入 |
| N9 幂等键语义 | N11 | 四腿全绿,含「幂等查找先于版本检查」(stale expected_version 仍 dedup) |
| N10 证据链/规范化 | N15/N24/N27/N28 | 三固定向量独立复算+互锁;篡改(行/事件 payload/元数据×5)必检;span 伪造拒绝 |
| N12 依赖不可用 fail-closed | N18(EventStore 腿) | STORE_UNAVAILABLE 映射 + 锁超时测试;N18 全条属 S3/P3 范围 |

(完整 I 态判定权在 S3/P7 出口;本表为 S2-P1 实现级证据贡献。)

## 6. 运行注记

- 全套(含 100 轮并发)~1.9s,可作回归常跑。
- `replay()` 按契约需在 ordinary dispatch 暂停(恢复态)下执行;返回
  `recovery_mode_required=true` 报告 C-02 人批恢复步骤属控制面(P2 后),
  本模块不伪装已管理(S2 影子模式无真实派发,当前无实际冲突)。
- 重复重放逐字节一致性以 replay_digest(全投影+事件日志规范转储 SHA256)
  为机判载体;文件级字节比较不作为断言(SQLite 页布局不做此承诺)。

## 7. 提交与移交

- 单笔提交(按登记表「提交每包一笔」),分支 `fleet/s2-p1`,**未推送**。
- 登记表 §6 已追加 released 行(产出物去向见该行)。
- 集成:经 T1 评审/用户批准后并入主线;本轨未改任何 §3 禁入区文件。
