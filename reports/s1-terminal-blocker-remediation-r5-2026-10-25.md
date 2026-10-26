# S1 定向修订证据报告(RC9 第五轮:版本表初始化/推进/交叉核验语义)

- 日期:2026-10-25
- 任务:仅补充 RC9 `commit_transition` 写入伪码中版本表初始化、逐事件推进及最终交叉核验的明确语义;不改 RC7、其他章节或业务代码
- 结论:修订完成,静态核验通过;**不宣告终审通过,不宣告 S1 冻结,待独立只读定向复审**

---

## 1. 实际修改行号

唯一修改文件:`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md`(565 行 → 581 行;修订前 SHA-256 `ca832f19…350fb`,修订后 `d071c63f49cc8b682b14f26505cc380b4fe9548055979135ecb06aa7ae13f36e`)。diff hunk 全部位于 C-10 伪码块内:

| 旧行 → 新行 | 修改 |
|------|------|
| 368 → 368 | 块引言补注「;R5 版本表语义」 |
| 398–404 → 398–413 | R4 干跑段扩展为 R4/R5:**初始化**(L400–402:`version_table := {events[] 引用的每个 (object_type, object_id)}`,逐对象从 objects 表读取当前版本为初值;库中不存在 → absent;主对象表项必须存在且 == expected_version)+ **逐事件推进**(L404–412:created 类须 absent 且版本对 (null,1) 置 1、表项非 absent = 重复创建拒绝;变更类须为 v 且版本对 (v,v+1) 置 v+1;span/checkpoint 不改表;调用方版本对与规则值不等即拒绝、不得改写)+ `new_version := 干跑终值`(L413,保持) |
| 429 → 438–439 | 主写循环版本校验注释绑定术语:「事务内最新版本 = version_table 当前表项(R5;主写循环按同一规则继续推进)」 |
| — → 455–460 | 组一致性验证块插入**最终交叉核验**(见下) |

未修改:RC7(校验和 `4eb3a2fa…a2acb` 六轮不变)、送审书、路线图、RC9 其他章节。

## 2. 三处语义的明确内容与 RC7 对照依据

**① 初始化(L400–402)**:版本表按 events[] 引用的对象集合建立;初值逐对象读自 objects 表当前版本;不存在 → absent(本事务只能以创建事件出现);主对象条目必须存在且 == expected_version。
依据:RC7 L705(主对象 exists + version 断言)、payload 契约 L658–660(创建 null/1、变更 v/v+1);与重放侧 L760–764 对称(creation 要求对象 absent + null/1,否则要求投影中存在且 current.version == version_before)——写入侧从 objects 表读,重放侧从投影读,同源同规则。

**② 逐事件推进(L404–412)**:按输入顺序,created 类(object_created/effect_created)表项须 absent、payload 版本对须 (null,1)、置 1,非 absent 即重复创建拒绝;变更类(state_transition/object_changed/effect_dispatch_marked)表项须为 v、版本对须 (v,v+1)、置 v+1;span_recorded/checkpoint_recorded 不改版本表;调用方版本对与规则值不等 → 拒绝,不得反向改写。
依据:RC7 L713(「对每个对象事件依输入顺序维护当前版本;每条事件版本只增 1」);重放 L760–769 同规则。事件类型分派与 RC7 目录七类一一对应。

**③ 最终交叉核验(L455–460,提交前)**:三条 require——干跑 version_table 与主写循环推进后的投影表**逐对象终值相等**;每个对象终值 == 该对象**末条已写事件** payload.version_after;主对象终值 == 预计算 new_version。任一不等 = 内部错误(预计算/装载/写入三者不同源)→ 拒绝提交。此后「final primary object version」一语即指此交叉核验后的主对象终值;幂等组另由既有断言(L467–470)核对 operation_result.new_version。
依据:RC7 L727 写入侧断言 + 重放 L789(operation_result.new_version equals final projected primary-object version)+ L793–794(重放终检「verify all object/outbox/schema invariants … projection completeness」)——①② 的全表等价是重放逐字段比较的写入侧显式化,只收紧不放宽。

## 3. 静态文本核验结果

| 核验项 | grep 命中 | 结果 |
|--------|-----------|------|
| 初始化语义存在(表建立/初值来源/absent/主对象同源断言) | L400–402 | ✅ |
| 推进语义存在(created/变更/非对象事件三分 + 拒绝改写) | L404–412 | ✅ |
| 交叉核验语义存在(三条 require + 术语绑定) | L455–460;循环内绑定 L438–439 | ✅ |
| 顺序链完整:初始化(400)→ 干跑推进(404–412)→ new_version(413)→ 装载(FOR 417 起)→ 主写循环推进(433 起)→ 交叉核验(455–458)→ 幂等断言(467–470) | grep 行号单调递增 | ✅ |
| 既有修复保留(R2–R4、P0-2/P0-3、封套、payload_json、快照) | R4 注释保留于 L398–399;组一致性块 L453 起完整;chain_head L431/450;封套 L438 附近未变 | ✅ |
| 变更范围仅伪码块 | diff hunk 全部在 L368–460 内 | ✅ |
| 向量未触碰 | python3 标准库复算 `ALL CURRENT VECTORS PASS: True`(Span `7f09…42f91`、Event `a7da…c2f95`、Checkpoint `f713…b2cd7`) | ✅ |

## 4. 治理状态(如实,不扩大)

- 按用户通报口径:S1 技术终审已通过,可提交业务负责人进行冻结批准。
- 该口径**不等于**冻结已批准,**不等于** S2 开发授权。按路线图 §35 L1299–1306,闭环剩余两道关口:① 外部交叉评审终审确认(本轮 R5 补充待用户安排的独立只读定向复审确认);② 业务负责人批准冻结,并将 RC7 基线与 RC9 增量合并为 v1.0.0(N1–N12 达 C)。
- 在批准完成前:S1 保持未冻结、S2 保持未授权;**本轮未执行 v1.0.0 合并**(该合并属关口②批准后的收口动作)。

## 5. 边界声明

未修改 RC7、其他章节或业务实现代码;未运行项目代码或测试(仅 python3 标准库复算哈希);未执行 Git 操作;未创建 v1.0.0。本轮不构成终审通过或 S1 冻结宣告,待独立只读定向复审判定。
