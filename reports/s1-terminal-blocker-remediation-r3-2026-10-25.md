# S1 定向修订证据报告(RC9 第三轮:commit_transition 组一致性显式化)

- 日期:2026-10-25
- 任务:仅修订 RC9 `commit_transition` 写入伪码,补齐六项契约要求;不改 RC7、其他章节或业务实现代码
- 结论:修订完成,静态核验通过;**不宣告终审通过,不宣告 S1 冻结**

---

## 1. 实际修改行号

唯一修改文件:`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md`(525 行 → 553 行;修订前 SHA-256 `4a9b32cf…5d033`,修订后 `cc5cb6d250e072cc29b94cffe3578bff2d369bf1f34ee8e644a2a61ba2975fa1`)。

diff hunk 对照(与修订前副本 /tmp/rc9.before-r3.md 逐行比对,全部落在伪码块内):

| 旧行 | 新行 | 内容 |
|------|------|------|
| 368 | 368 | 块引言补注「R3 组一致性显式化」 |
| — | 387–388 | **新增** `operation_id := uuid4()`(事务唯一 UUIDv4,RC7 L706) |
| — | 391–392 | **新增** `events := 聚合事件 + 每个 outbox_effect 恰好一条 effect_created`(RC7 L710) |
| 390–394 | 394–411 | 原「预分配…payload 装载」注释块替换为显式代码:`ids := events.map(_ => uuid4())` 预分配(L395,RC7 L712)+ payload 装载循环(L398–411):每条事件写同一 operation_id(L399);幂等命令将相同 idempotency_key/request_digest 写入全组每条事件(L402–405);仅组末事件附 `operation_result={new_version, event_ids: ids}` 与 primary_object_type/primary_object_id(L406–411) |
| 416–419 | 433–446 | 原单一 new_version 断言替换为**组一致性提交前验证块**:全组 payload.operation_id 同一(L434);keyed 组——键/摘要全组一致、operation_result 与主对象标识仅组末事件且恰一次、event_ids == ids 完整有序列表逐一相等、new_version == 最终主对象版本(L435–443);keyless 组——不含 key/digest/operation_result/主对象标识(L444–446) |
| 424 | 451–452 | keyless 注释补明返回 `{final_version, event_ids: ids}` |
| 427 | 455 | RETURN 行 event_ids 显式取 `ids`(预分配有序列表) |

未修改:RC7(校验和 `4eb3a2fa…a2acb` 四轮不变)、送审书与路线图(校验和不变)、RC9 其他章节(diff 确认无块外变更)。

## 2. RC7 对照依据

| 本轮补齐项 | RC7 依据(行号) |
|-----------|-----------------|
| `operation_id := uuid4()` 置于版本检查通过之后 | RC7 L705(版本断言)→ L706(uuid4) |
| 事件组成 + 一一对应 require | RC7 L708–711(「每个 outbox_effect 对应的唯一 effect_created…二者一一对应」+ `require one-to-one mapping`) |
| 预分配全部 event_id、确定终事件 event_ids | RC7 L707(注释)、L712(`ids := events.map(_ => uuid4())`) |
| 同一 operation_id 写入全部事件;幂等命令全组写相同 key/digest | RC7 L716 |
| operation_result={new_version, event_ids: ids} 与 primary_object_type/primary_object_id 仅终事件 | RC7 L717–718 |
| new_version == 最终主对象版本断言 | RC7 L727 |
| 组一致性提交前验证 | RC7 写入侧 L716–718/L727 + 重放侧 close_and_validate L781–792(key/digest 全组一致、operation_result 仅终事件恰一次、event_ids 与完整有序组内事件 ID 完全匹配、keyless 组无 key/digest/operation_result 且不建 idempotency 行)——写入/重放对称 |
| keyless 返回最终版本与事件 ID 列表 | RC9 P0-3(RC9 §0 P0-3 行,与重放 L792 对称) |

## 3. 六项要求静态文本核验结果

| # | 契约要求 | 核验(grep 命中行) | 结果 |
|---|---------|---------------------|------|
| 1 | 版本检查通过后生成唯一 UUIDv4 operation_id 并写入全部事件 | L387(全文件恰 1 处,位于版本断言 L385–386 之后)+ L399(`e.payload.operation_id := operation_id`,注释「同一值写入全部事件」)+ L434(提交前复验同一值) | ✅ |
| 2 | 预分配全部事件 ID;events[]↔outbox_effects[] 的 effect_created 一一对应 | L395(`ids := events.map(_ => uuid4())`)+ L391(组成语句)+ L393(`require one-to-one mapping`) | ✅ |
| 3 | key/digest 同在或同缺(L375–376);存在时相同值写入全组事件并在提交前验证一致性 | L402–405(装载)+ L435–437(提交前 require 全组逐条等于入参) | ✅ |
| 4 | 幂等组仅末事件携带 operation_result 与主对象标识;event_ids 与全部事件 ID 完整有序列表完全一致;new_version 与最终主对象版本一致 | L406–411(仅末事件装载,event_ids: ids)+ L438–441(仅组末事件、恰一次、逐一相等)+ L442(new_version 断言) | ✅ |
| 5 | keyless:不建幂等账本、不附 operation_result,返回最终版本与事件 ID 列表 | L444–446(不含三字段及主对象标识)+ L449–450(仅 keyed 组 INSERT idempotency)+ L451–452/L454–455(RETURN `{final_version, event_ids: ids}`) | ✅ |
| 6 | 保留既有修复:哈希封套、chain_head 初始化/推进、全量快照、payload_json 往返校验、Schema/状态/版本检查 | 封套 L422–425(record 七键 + payload 嵌套);chain_head L412(初始化)/L431(推进);快照投影 L432;payload_json=JCS L430(写入)与重放段往返复验(C-10 重放段,未触碰);type/payload 校验 L415–417、版本/状态校验 L418–421;DDL 精确列 L427–429 | ✅ |

向量复核(python3 标准库,未运行项目代码):`ALL CURRENT VECTORS PASS: True`(Span `7f09…42f91`、Event `a7da…c2f95`、Checkpoint `f713…b2cd7`——C-12 未触碰,与已通过值一致)。

## 4. 边界声明

未修改 RC7、其他章节或业务实现代码;未运行项目代码或测试(仅 python3 标准库复算哈希);未执行 Git 操作。本轮为定向修订,不构成终审通过或 S1 冻结宣告,待独立定向复审判定。
