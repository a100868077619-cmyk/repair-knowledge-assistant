# S1 契约冻结 · 定向终审送审书(RC7 + RC9)

- 目的:冻结前最后一道外部核对——**只核三件事,不做全文重审**
- 日期:2026-10-25
- 送审对象:RC7(`dev-fleet-orchestration-contracts-v1.0.0-rc7.md`,base)
  + RC9(`…-rc9.md`,增量,**须配套阅读**);对照:RC6 与 REVIEW-006 修改清单
- 评审者:外部交叉评审(CODEX);只读评审,可用 python3 复算哈希

## 同源风险声明(本 Brief 存在的理由)

RC7/RC9 的"清单实现核验"由架构负责人会话完成(向量复算一致、覆盖核对、
机检清零)——**同源**。本次终审的价值正在于:由非撰写方确认清单闭合正确、
新增章节无新缺陷。评审者已审 RC1–RC6 并开出 REVIEW-006 清单,但对
RC7/RC9 文本是首次审阅。

## 终审范围(仅此四项)

### 1. REVIEW-006 修改清单闭环核对

四 P0(state_transition 入目录 + operation_id 连续分组闭合 + 版本链 +
operation_result 组终唯一 + effect_created↔outbox 一一对应;全量
object_snapshot/outbox_snapshot 重放;ParamField 跨字段约束 + 注册表
快照;Event 向量扩展)+ 三 P1(revert 终态、span.seq、DEC-101 保留)
——逐项对照 RC7/RC9 实际文本,给出【已闭合 / 未闭合 / 改错方向】与行号。

### 2. 新增章节新缺陷筛查

RC7/RC9 相对 RC6 的新增:C-10 事务分组与快照重放(确定性、临时库原子
替换)、C-12 全记录哈希规则、C-04 注册表约束与载入算法——是否存在清单
之外的新 P0/P1。

### 3. 三向量独立复算

按 SHA256(UTF8(canonical) ‖ ASCII(prev_hash)) 重算 Span/Event/
Checkpoint 三个向量,逐字节比对(复现步骤见准入包 §3)。

### 4. 复审闭合正确性核验(架构负责人会话复审发现)

架构负责人对 RC7 的复审发现(1 P0 + 2 P1 + 11 P2)已闭合于 RC9——请
核对其闭合是否正确:Checkpoint 向量补 checkpoint_id 后(f713…2cd7)、
chain_head 初始化与推进、keyless operation_result 规则、以及 11 项 P2
修法有无改错方向。

## 明确不阻断项(知情即可)

28 条负向测试未实现(规格,S3 项);WSL 探测未执行(S3);DEC-101/
DEC-002/DEC-003 待决(各有归属关口);P2 级意见(登记,不阻断冻结)。

## 判定格式

**通过(可提交冻结批准)** 或 **需修订(阻断项 + 行号 + 修法)**。
P2 级意见单独列出,登记为冻结后 minor 修订,不阻断。

## 附:既有核验记录(供交叉参照)

- 路线图 §33:RC7 产出会话核验(向量复算一致)
- 路线图 §35:架构负责人会话复审闭合记录(RC9,含新 Checkpoint 向量)
- 准入包:fleet-s1-review-package-rc7.md(复现步骤 §3)
