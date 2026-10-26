# S1 定向修订证据报告(RC9 第四轮:new_version 预计算顺序明确)

- 日期:2026-10-25
- 任务:仅明确 RC9 `commit_transition` 写入伪码中终事件 `new_version` 的预计算顺序;不改 RC7、其他章节或业务代码
- 结论:修订完成,静态核验通过;**不宣告终审通过,不宣告 S1 冻结,待定向复审**

---

## 1. 实际修改行号

唯一修改文件:`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md`(553 行 → 565 行;修订前 SHA-256 `cc5cb6d2…75fa1`,修订后 `ca832f19847652308200a3161722b4fcb520542001e817fd88b75151608350fb`)。diff 与修订前副本(/tmp/rc9.before-r4.md)逐 hunk 比对,全部位于 C-10 伪码块内:

| 旧行 → 新行 | 修改 |
|------|------|
| 368 → 368 | 块引言补注「;R4 new_version 预计算顺序」 |
| — → 398–403 | **新增** `dry_run` 步骤:按同一输入顺序、全程不写库,在事务本地版本表逐事件推进(创建 = null→1;变更 = v→v+1,逐事件只增 1),并逐事件校验调用方 payload 的 version_before/version_after 与干跑结果相等,不等即拒绝且不得改写调用方版本对 |
| — → 404–407 | **新增** `new_version := 干跑结束时主对象在版本表中的最终版本`,注明依据与重放同序同果 |
| 407–408 → 417–418 | 组末事件 `operation_result := {new_version, event_ids: ids}`——new_version 显式取预计算值(记法与 RC7 L717 一致),消除原「主对象最终版本」在装载时点未定义的歧义 |
| 443 → 453–455 | 提交前断言注释补明:final 版本 = 主写循环推进后版本表终值,断言即「预计算值 == 写入投影终值」交叉核验,不一致 = 内部错误拒绝提交 |
| 452 → 464 | keyless 返回注释同步为「{final_version: 预计算 new_version, event_ids: ids}」 |

未修改:RC7(校验和 `4eb3a2fa…a2acb` 五轮不变)、送审书、路线图、RC9 其他章节。

## 2. 明确后的预计算顺序(RC7 对照依据)

完整顺序链(grep 锚点行号):

1. L395 `ids := events.map(_ => uuid4())`——预分配全部事件 ID(RC7 L712);
2. L398–403 `dry_run`——按输入顺序干跑版本链,建立事务本地版本表(RC7 L713「对每个对象事件依输入顺序维护当前版本;每条事件版本只增 1」;创建事件版本对规则 = RC7 payload 契约 L658–660);
3. L404 `new_version := 干跑终值`——此刻已知,与重放侧按 seq 逐事件投影后取终值(RC7 L766–769/L789)同序同果;
4. L408–421 payload 装载——组末事件 `operation_result := {new_version, event_ids: ids}` 使用预计算值(RC7 L717–718);
5. L424–442 主写循环——对同一版本表逐事件复核(版本/状态/Schema)并随写推进;
6. L452–455 提交前断言——`operation_result.new_version == final primary object version`(RC7 L727),即预计算值与写入投影终值的交叉核验;
7. keyless 组:L464/467 返回 `{final_version: 预计算 new_version, event_ids: ids}`(P0-3)。

要点:dry_run 仅推版本,状态/Schema 校验职责不变仍在主写循环(L399 显式声明);调用方版本对与干跑不一致时拒绝,不得反向改写——保持「调用方声明、写入端校验」的 RC7 语义。

## 3. 静态文本核验结果

| 核验项 | grep 命中 | 结果 |
|--------|-----------|------|
| 预计算顺序语句存在且位于装载循环之前 | L398(dry_run)、L404(new_version :=)均 < L408(FOR 装载) | ✅ |
| 组末事件 operation_result 取预计算值 | L417–418 | ✅ |
| 提交前断言含交叉核验语义 | L452–455 | ✅ |
| keyless 返回引用预计算值 | L464、L467 | ✅ |
| 既有修复保留(R3 组一致性、R2 事务校验、P0-2 链推进、封套、payload_json、快照) | R3 块 L445–459、R2 校验 L374–393/L425–434、chain_head L422/441、封套 L429–432、payload_json L437、投影 L442 均未变 | ✅ |
| 变更范围仅伪码块 | diff hunk 全部在 L368–464 内 | ✅ |
| 向量未触碰 | python3 标准库复算 `ALL CURRENT VECTORS PASS: True`(Span `7f09…42f91`、Event `a7da…c2f95`、Checkpoint `f713…b2cd7`) | ✅ |

## 4. 边界声明

未修改 RC7、其他章节或业务实现代码;未运行项目代码或测试(仅 python3 标准库复算哈希);未执行 Git 操作。本轮不构成终审通过或 S1 冻结宣告,待独立定向复审判定。
