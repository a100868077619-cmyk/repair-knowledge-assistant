# S1 终审后复审阻断项补修证据报告(RC9 第二轮)

- 日期:2026-10-25
- 任务:仅修复 RC9 `commit_transition` 写入伪码遗漏的事务校验;不重做已通过的哈希向量,不改 RC7 基线,不扩大到业务代码或 S2
- 结论:单项修复完成,向量复跑不变;**当前结论仍为【需修订→待重新定向复审】,不构成 S1 冻结批准**

---

## 1. 修改文件清单

| 文件 | 是否修改 | 修改前 SHA-256(第一轮后) | 修改后 SHA-256 |
|------|---------|--------------------------|----------------|
| `docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md` | **是**(487 行 → 525 行) | `fcbd1aa54e58096390d71763249d6842bdf4c31fa3818d4a85c6d00b5b800c39` | `4a9b32cf8cf88d5998b468ca2e0e3306e5e1e9392a18a709d6243342eae5d033` |
| `…-rc7.md` | 否(与最初基线一致) | `4eb3a2fa045ce01db0bd3f3b6ad390dc68ed5fc101e2a36daf928f5a732a2acb` | 同左 |
| `fleet-s1-terminal-review-brief-rc9.md` | 否 | `aa83c160882a971e311f503b482a6b9425af8239dc7dfd8fedff51e191973378` | 同左 |
| `…development-roadmap-v0.1.md` | 否 | `9b6f6a95a303600e2c435d3e57cd222334f4dc2c067724d6880185c815723877` | 同左 |

## 2. 修复内容:commit_transition 写入伪码事务校验逐条恢复

修订位置:RC9 §C-10 伪码块(原 L355–L392 → 新 L368–L424,38 行 → 57 行);C-10 标题升 v9.2(L314)。逐条对照 RC7 基线伪码(L693–L734):

| # | RC7 位置 | 恢复的校验语句 | RC9 新行号 | 说明 |
|---|----------|----------------|-----------|------|
| 1 | L697 | `ASSERT events.length >= 1` | L374 | 空事件事务拒绝 |
| 2 | L698 | `ASSERT idempotency_key and request_digest are both present or both absent` | L375–376 | 键/摘要同在性 |
| 3 | L699–704 | 幂等查找显式代码:`SELECT … WHERE idempotency_key = ?`;命中同键同摘要 → ROLLBACK 返回 `{result, deduplicated:true}`;同键异摘要 → ROLLBACK 返回 `IDEMPOTENCY_CONFLICT` | L377–384 | 原弱化为注释,恢复 RC7 代码形态;仍严格先于版本检查 |
| 4 | L705 | `ASSERT primary object exists AND version == expected_version` | L385–386 | 否则 VERSION_CONFLICT;置于幂等查找之后,次序与 RC7 一致 |
| 5 | L710–711 | `require one-to-one mapping between outbox_effects and effect_created events` | L389–390 | 原仅在注释中提及,恢复显式 require;P2-6 单聚合断言保留(L387–388) |
| 6 | L719 | 循环内 `validate event type and payload schema` | L398–400 | type 必属七类目录;payload 缺快照/缺版本对/缺必填/未知字段拒绝 |
| 7 | L720 | 循环内 `validate object version/state against the transaction-local latest snapshot` | L401–404 | version_before == 事务内最新版本且逐事件 +1;state_transition 另须 from_state/to_state 与快照一致 |
| 8 | L727 | `assert 幂等组终事件 payload.operation_result.new_version equals final primary object version` | L416–418 | RC7 无条件断言按 P0-3 收窄为幂等组(keyless 组无 operation_result,返回值 final_version 取自同一已校验版本,已注明) |

保持不变(第一轮成果,未重做):record 七键封套 + payload 嵌套结构;INSERT 精确 RC7 DDL 列集与 payload_json=JCS(payload);P0-2 链尾初始化与循环推进;P0-3 keyless 规则;first_result_json=JCS(终事件 operation_result)。

配套溯源:新增 §0.2 复审阻断项补修记录(新 L88–L104);验收状态边界第 3 条与 S1 退出条件第 3 项同步改为「复审遗漏事务校验已补全,待重新定向复审」。C-12 及三个固定向量、C-01–C-09、C-11、C-13–C-15、BLOCKED 登记册均未触碰。

## 3. 验收核对

| 核对项 | 结果 |
|--------|------|
| 写入侧校验与 RC7 写入伪码逐条对应 | 通过(8/8,见上表;P0-3 导致的唯一差异已显式注明理由) |
| 写入/重放对称 | 通过:循环内版本/状态校验、组终 new_version 断言与 RC7 重放算法的对应检查一致;幂等查找/dedup/IDEMPOTENCY_CONFLICT 行为与重放重建 idempotency 行一致 |
| 事务原子性 | 通过:校验失败即未到 COMMIT,事件/对象/outbox/idempotency 同事务提交(RC7 BEGIN IMMEDIATE…COMMIT 形态保留) |
| 哈希向量未重做 | 通过:C-12 一字未动;复跑复算脚本 `ALL CURRENT VECTORS PASS: True`(Span `7f09…42f91`、Event `a7da…c2f95`、Checkpoint `f713…b2cd7`,与第一轮通过值逐字符一致) |
| RC7 基线未改 | 通过:RC7 校验和三轮不变(`4eb3a2fa…a2acb`) |
| 范围控制 | 通过:仅 RC9 一个文件;无业务代码、无 S2 内容、无新增 Schema/错误码 |

## 4. 未解决项与边界

- 本轮为单项补修,**不构成终审通过**:按复审结论,需再次定向复审;在新的独立证据通过前,S1 冻结不获批准。
- 既有不阻断项维持原口径:28 条负向测试未实现未执行(S3)、WSL 探测未执行(S3)、DEC-101/002/003 待决、P2 级登记项为冻结后 minor 修订。
- keyless 组对 RC7 L727 断言的收窄(无 operation_result 可断言)是 P0-3 规则的逻辑必然,已在校验行内注明;如复审认为需另行显式断言 keyless 返回值版本,属文字补充,不改变语义。

## 5. 声明

1. **没有修改业务实现代码**(唯一修改文件为契约文档 rc9.md;RC7/送审书/路线图校验和不变为证)。
2. **没有运行项目代码或测试**(仅 python3 标准库复算哈希,未 import 项目代码;上一轮复审者的只读结论未受影响)。
3. **没有执行 Git 操作**(未 add/commit/push/部署)。
