# S1 契约冻结 · 独立评审准入包(RC7)

- 目的:为 FLEET-S1-REVIEW 的**独立外部评审**提供完整送审材料与可复核
  步骤;本包不改变任何契约语义。
- 日期:2026-10-24
- 送审对象:`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc7.md`
  (v1.0.0-rc7,1028 行;由并行会话按 REVIEW-006 指令成稿,架构负责人
  会话已做向量独立复算与标签修正)
- 基准文件:架构稿 v0.3.3(`dev-fleet-orchestration-architecture.md`)、
  路线图(`dev-fleet-orchestration-development-roadmap-v0.1.md`,
  S1 退出条件见其 §7,执行/审查记录见 §27–§33)

## 1. 评审通过标准(满足全部三条即判定"可提交冻结批准")

1. RC7 内部一致:Schema/状态机/错误码/事件目录/向量互相无矛盾;
2. 未发现新的 P0(发现 P1 可登记为冻结后 minor 修订,不阻断);
3. RC7 §"S1 退出条件核对"五项事实核对与外部评审结论一致。

评审产出要求:P0/P1 问题清单(ID、章节、行号、问题、建议)+ 总体结论
(可冻结 / 需 RC8 + 阻断项)。

## 2. 建议评审切面(逐项给结论与行号证据)

| # | 切面 | 核对要点 |
|---|------|---------|
| R1 | 事件目录完备性 | C-10 六类事件是否覆盖 C-01 全部对象、C-02 全部状态迁移与全部非状态字段变更(dispatch_started_at/invalidated_at/revoked_at)?有无"可能发生却无事件类型"的变更? |
| R2 | DDL ↔ 伪码 ↔ 重放逐字段对照 | events 表 18 列与 record 字段与重放引用三方一致;objects/outbox/idempotency/trace_spans/checkpoints 的写入列与 DDL 一致 |
| R3 | 事务分组与 operation_result | operation_id 连续、闭合不可再现、组终事件唯一携带 operation_result{new_version, event_ids}、effect_created 与 outbox 一一对应 |
| R4 | C-12 三向量独立复算 | 按 §2 复现步骤重算三个 SHA-256,逐字节比对 |
| R5 | C-04 ParamField/注册表可实现性 | allOf 跨字段约束可实现且无矛盾;四工具 param_schema 与载入算法五步一致;registry_digest 防同版本内容替换 |
| R6 | 合并/恢复闭环 | C-02 PV 矩阵(v7:红 → recovery_required 先核补偿)与 C-09 谓词、C-11 revert 终态映射、受限恢复六检查闭环 |
| R7 | 错误码与登记充分性 | C-14 目录与全文引用闭合;DEC-101 登记块(描述/影响/责任/时点)充分 |

## 3. 向量复现步骤(评审者可独立执行)

规范化 = RFC 8785(JCS:键 lexicographic、ES6 数字、无空白、UTF-8)。
拼接规则:input_bytes = UTF8(canonical(record − {自身哈希字段})) ‖
ASCII(prev 链接值);输出小写 hex。

```
# 以 python3 为参考实现(只读操作,不属项目测试):
# 向量 1 Span:对 RC7 C-12 向量 1 的 canonical 串 s1:
import hashlib
prev1="c92ae1ac85104b290e042f296abc40b6423666500075a601d38577cd05c86588"
hashlib.sha256(s1.encode()+prev1.encode()).hexdigest()
# 期望 7f09ead4ee9b2e3dd9f60ea86eeb58ed24dff266933113cd851c6a627e942f91
# 向量 2 Event:canonical 串 s2(RC7 L858 原样),prev=d19c…bf3:
# 期望 a7daa6482f3951705f2940144e57ea7fc6177df5ee12e5093bfb284fe86c2f95
# 向量 3 Checkpoint:canonical 串 s3,prev=c4d9…2d95:
# 期望 b1ec024c879243cf003c9daffa9efa6804368c129c061fa4f11d28aa609c2c86
# 常量:SHA256("fleet.events.genesis")=d19c…bf3
#       SHA256("fleet.checkpoints.genesis")=c4d9…2d95
```

架构负责人会话已于 2026-10-24 对三向量完成同法复算,结果一致(记录于
路线图 §33)。

## 4. 已知开放项(评审者知情,不视为 RC7 缺陷,除非评审认为构成阻断)

| 项 | 状态 |
|----|------|
| DEC-101(BreakGlass A/B) | 待业务负责人 S2 前裁决;S1 关闭态;契约双向定义 |
| DEC-002 供应商矩阵 | 空 = 待决;外发结构性关闭 |
| DEC-003 试点任务清单 | S2 前冻结 |
| DEC-004 GitHub 保护配置 | 只读核实完成(public/rulesets 空);启用需授权 |
| DEC-005 抽样参数 | 建议默认值在档,S2 前确认 |
| 28 条负向测试 | 仅规格,未实现未执行(S3 工作项) |
| WSL 能力探测 P1–P5 | 未执行(S3 工作项) |
| P2 样例完备性 | C-01 有正/反例;版本不兼容样例未单独枚举(semver 规则在头部)——请评审判定是否阻断 |

## 5. 版本链

RC1(RC6 缺口)→ RC2(七项)→ RC3(五 P0)→ RC4(五 P0)→
RC5(四 P0)→ RC6(四 P0)→ **RC7(四 P0 + 三 P1,当前候选)**。
RC1–RC6 原文件全部保留。六个版本合计修复 P0×36、P1×32(逐版台账见
各 §0)。
