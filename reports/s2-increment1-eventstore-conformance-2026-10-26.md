# S2 首增量报告:EventStore 对照 v1.0.0 符合性重审 + 负向测试子集(2026-10-26)

- 授权依据:业务负责人 2026-10-25 三项裁决(DEC-101 = A;冻结前切片补授权、以对照 v1.0.0 重审为前提;S2 首增量 = EventStore 对齐 v1.0.0 + 负向测试)
- 对象:`packages/fleet_control/fleet_control/event_store.py`(冻结前切片,783 行)+ 其 11 条单元测试
- 结论:切片在已实现子集内与 v1.0.0 一致;2 处差距已修复;6/28 条负向测试以切片级实现落地;未实现范围如实登记为 S2 后续增量

---

## 1. 符合性重审结果(对照 v1.0.0 C-10/C-12)

**一致(无需修改)**:

| 切面 | 证据 |
|------|------|
| DDL 七表 | 与 v1.0.0 逐字一致(events 八列、UNIQUE(trace_id,seq) 等);另有 append-only 触发器(收紧,允许) |
| 哈希封套 | record = {seq,event_id,trace_id,type,payload,created_at,prev_hash},SHA256(UTF8(JCS)‖ASCII(prev));Event 固定向量运行时复算一致 |
| payload 入 payload_json | 写入端 payload_json = canonical_json(payload),业务字段(operation_id/版本对/快照/幂等键/终事件结果)全部嵌套 payload,events 无独立业务列 |
| 幂等语义 | key/digest 同在或同缺;查找先于版本检查;同键同摘要 → 原结果+deduplicated;异摘要 → IDEMPOTENCY_CONFLICT;first_result_json = JCS(operation_result);created_at = 终事件时间 |
| 终事件/组规则(单事件组) | operation_result + primary_object_type/id 仅幂等事件携带;event_ids = 完整有序列表;keyless 不携带、不建幂等行 |
| 版本围栏 | expected_version 失配 → VERSION_CONFLICT;创建 = null/1;object_changed 禁改 state;state_transition 校验 from/to 与快照一致 + 策略白名单(收紧) |
| span 链 | 每 trace seq 连续、prev_hash 链接、span_hash 全记录规则、重复 seq 拒绝 |

**已修复差距(2 项)**:

| ID | 差距 | 修复 |
|----|------|------|
| G1 | verify_integrity 解析 payload_json 后未按 v1.0.0 C-10 往返规则复算 JCS 并与落库串逐字节比对(非 JCS 存储会被静默重规范化接受) | event_store.py verify_integrity 增加 `canonical_json(payload) != row["payload_json"] → TRACE_CHAIN_INVALID` 校验 |
| G2 | N24 仅覆盖 Event 向量,且测试读取 RC7 而非现行契约 | 原 11 条测试的向量腿改读 v1.0.0;负向子集补齐 Span/Checkpoint 两向量(共三向量双实现复算) |

**API 形态差异(记录,不改)**:keyed 成功路径返回 `{result, deduplicated:false}` 包一层(契约伪码直接返回 operation_result);内容等价,保持兼容,留待多事件接口落地时统一。

## 2. 未实现范围(切片已声明 fail-closed,列为 S2 后续增量)

多事件 operation 组(events[] + R3 组一致性)、effect_created/effect_dispatch_marked + outbox 投影、checkpoint_recorded + checkpoint 链、R4/R5 版本表干跑与交叉核验的多事件形态(单事件路径的版本/状态校验语义等价)、N12 的真实崩溃注入(单事件事务由 SQLite 原子性覆盖,现以撕裂投影检测 + 新连接重放实现)。验证器遇上述投影/类型一律 fail-closed(UNSUPPORTED_*),不静默忽略。

## 3. 负向测试子集(切片级实现,17 个用例)

文件:`packages/fleet_control/tests/test_negative_subset_c10_c12.py`

| 规格条目 | 切片级实现 | 结果 |
|----------|-----------|------|
| N11 幂等同键同/异摘要 | 2 用例(deduplicated 原结果 / IDEMPOTENCY_CONFLICT) | ✅ |
| N12 提交点崩溃 → 重放一致 | 3 用例(健康库新连接重放恢复;objects/idempotency 撕裂投影被拒) | ✅(切片级) |
| N15 span 篡改/删除链检 | 3 用例(行篡改/行删除 → 投影不一致拒;事件内 span 载荷篡改 → 链断) | ✅(切片级) |
| N24 三向量双实现复算 | 3 用例(Span/Event/Checkpoint,自 v1.0.0 原文提取声明值,运行时独立复算) | ✅ |
| N27 事件元数据篡改必检 | 4 用例(created_at/type/trace_id/event_id 各自篡改 → TRACE_CHAIN_INVALID) | ✅ |
| N28 重复 span seq | 2 用例(API 拒绝 + DDL UNIQUE(trace_id,seq) 存在性) | ✅ |

切片以本地错误码近似契约的 TRACE_CHAIN_INVALID 子码分类;28 条中其余 22 条仍为规格(S3/后续增量),不因本子集视为全部实现。

## 4. 测试结果

- `.venv/bin/python -m unittest discover -s packages/fleet_control/tests -p 'test_*.py'`:**28/28 通过**(原 11 + 新 17)
- `.venv/bin/python -m unittest scripts.tests.test_fleet_orchestration_docs`:**6/6 通过**(治理记录更新未破坏文档回归断言)

## 5. 变更文件

| 文件 | 变更 |
|------|------|
| `packages/fleet_control/fleet_control/event_store.py` | verify_integrity 补 payload_json 规范化往返逐字节校验(G1) |
| `packages/fleet_control/tests/test_event_store.py` | 向量测试改读 v1.0.0(G2) |
| `packages/fleet_control/tests/test_negative_subset_c10_c12.py` | 新增,17 用例负向子集 |
| 治理记录(同日早前):v1.0.0(DEC-101 裁决落档)、路线图 §35(S2 启动裁决)、fleet 交接稿 | 见 S1 收口与裁决记录 |

## 6. 下一步(S2 第二增量建议)

多事件 `commit_transition`(events[] + outbox_effects,实现 R2–R5 组一致性/版本表干跑/交叉核验)+ effect/outbox 投影与重放分支 + N25(AGGREGATE_MISMATCH)等剩余 C-10 相关负向测试;之后 Effect 派发对账闭环(C-11)。
