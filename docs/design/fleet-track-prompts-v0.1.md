# 舰队并行轨道 · 开工提示词集(v0.1)

- 用途:配合 `dev-fleet-orchestration-parallel-tracks-v0.1.md` 使用;
  每份提示词供一个**全新对话**直接复制使用,自包含、零上下文可开工
- 前提:登记表已获业务负责人批准生效(若仍为草案,先取得批准)
- 通用纪律(四份提示词均已内含,此处为母本):认领先行、一会话一轨、
  只写所有权路径、禁入区只读、产出标 D 态、不提交不推送、不运行项目
  代码或测试、不把设计说成实现

---

## T2 · S3 测试设计轨

> 项目根目录:`/home/hj/projects/repair-knowledge-assistant`
>
> 第一步(认领轨道):读 `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md`,
> 按其 §0 规则在 §6 认领日志追加一行认领 **T2**(先认领先得;若已被认领,
> 停止并报告,不得重复认领或占用他人轨道)。
>
> 必读(按序):登记表全文;`docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc7.md`(契约 base)
> 与 `docs/design/dev-fleet-orchestration-contracts-v1.0.0-rc9.md`(增量修订,配套阅读);
> `docs/design/dev-fleet-orchestration-architecture.md`(§5 验收闸门、附录 B 不变量);
> 路线图 §7(S1 退出条件)、§33–§34。
>
> **当前只执行 T2:产出 `docs/design/fleet-s3-test-design-v0.1.md`。**
>
> 目标:把 RC7 §C-15 的 28 条负向测试规格(FLEET-S3-N01–N28)逐条细化为
> **可执行的测试设计**(不含任何实现代码)。每条必须包含:
> ① 前置状态构造(对象/事件/数据库初始态,按 C-10 事件目录与 C-01 Schema 构造,
>    注明所需 operation_id 分组与快照);
> ② 触发动作(调用哪个契约接口、精确参数,对照 C-10 伪码/C-09 谓词/C-04 校验序);
> ③ 期望结果(精确错误码对照 C-14,或精确状态迁移对照 C-02/C-11);
> ④ 夹具需求(合成数据、假凭证、隔离仓库等);
> ⑤ 类型(UT/IT/FI/RA)对应的实现期注意点。
> 每条注明依据(RC7/RC9 章节与行号);设计中发现契约矛盾时登记为待决,
> 不得擅自改契约。
>
> 纪律:只写上述一个新文件;不写实现代码;不运行项目代码或测试;不提交
> 不推送;禁入区见登记表 §3;设计为 D 态,不得声称任何测试已通过。
>
> 验收输出:设计文件 + 覆盖核对表(N01–N28 逐条 ✓)+ 开放问题清单 +
> 契约矛盾登记(如有)。完成后在登记表 §6 标注 released 并写明去向。

---

## T3 · 试点任务清单草案轨

> 项目根目录:`/home/hj/projects/repair-knowledge-assistant`
>
> 第一步(认领轨道):读 `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md`,
> 按 §0 规则认领 **T3**(已被认领则停止并报告)。
>
> 必读(按序):登记表全文;`docs/design/dev-fleet-orchestration-architecture.md`
> §12(试点设计);路线图 §10(S4)、§25;`NEXT_STEPS.md`(只读,取任务来源);
> 仓库 backlog 只读浏览(业务模块目录结构)。
>
> **当前只执行 T3:产出 `docs/design/fleet-pilot-tasklist-draft-v0.1.md`。**
>
> 目标:编制 24 个试点任务的**草案清单**(冻结是业务负责人在 S2 门前的
> 动作,本轨只产草案,不得自行标注"已冻结")。每任务必须含:
> ① 唯一 Task ID 与来源(NEXT_STEPS 条目或维护项);
> ② 可判定的验收标准(机器可判或明确人工金标准);
> ③ 难度分层(低/中/高)与风险级(low/medium/high);
> ④ 预算四要素(max_tokens / max_cost / max_wall_ms / max_attempts);
> ⑤ 允许修改路径(glob);
> ⑥ 依赖与三臂可执行性检查(同 base_commit 可复现、臂间隔离可行;
>    不能独立复现的不得列为独立样本)。
> 分层要求:24 任务须覆盖难度与风险的高中低组合;至少含 2 个高风险、
> 6 个中风险量级(比例可按仓库实际调整并说明理由)。
>
> 纪律:只读 NEXT_STEPS 与仓库结构,不改业务代码;只写上述一个新文件;
> 不提交不推送。清单为草案(D 态),DEC-003 冻结属业务负责人 S2 门动作。
>
> 验收输出:草案文件 + 分层统计表 + 开放问题(如任务来源不足、验收
> 不可机判项)。完成后在登记表 §6 标注 released。

---

## T4 · WSL 探测方案设计轨

> 项目根目录:`/home/hj/projects/repair-knowledge-assistant`
>
> 第一步(认领轨道):读 `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md`,
> 按 §0 规则认领 **T4**(已被认领则停止并报告)。
>
> 必读(按序):登记表全文;架构稿 §4.3(P1–P5 探测项定义);
> 契约 RC7 §C-04(ExecSpec/路径限定)、§C-08(接管五步)、C-14 错误码;路线图 §9。
>
> **当前只执行 T4:产出 `docs/design/fleet-wsl-probe-plan-v0.1.md`。**
>
> 目标:把 P1–P5 五个探测项细化为**可执行的探测方案**(本轮只设计,
> 不执行任何探测命令——执行属 S3 且需届时授权确认)。每项必须含:
> ① 探测目的(对应架构哪条不变式);
> ② 命令级步骤(具体到命令与参数;只设计文本,本轮不运行);
> ③ 通过/失败判据(可机判:退出码/输出匹配/权限断言);
> ④ 失败处置(必需能力缺失 → 执行层 BLOCKED 的登记与告警路径);
> ⑤ 环境指纹记录格式(字段清单)。
> 探测项:P1 任务级 uid 隔离;P2 user+pid+net namespace 与 kill-init
> 全树终止;P3 cgroup v2 限额生效;P4 网络仅经代理可达;P5 受控 git
> 入口不可绕过。另须含:探测总控流程(任一失败 → 整体 BLOCKED)、
> 探测结果与 SandboxAdapter/CredentialBroker 启用的映射表。
>
> 纪律:只写上述一个新文件;本轮不运行任何探测命令;不提交不推送;
> 设计为 D 态。
>
> 验收输出:方案文件 + P1–P5 判据可机判性自查表 + 开放问题。完成后在
> 登记表 §6 标注 released。

---

## T5 · 业务仓开发轨(简版)

> 项目根目录:`/home/hj/projects/repair-knowledge-assistant`
>
> 第一步:读 `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md`,
> 按 §0 认领 **T5**。
>
> 边界:遵守仓库 AGENTS.md 与业务边界;按 NEXT_STEPS 待办正常开发;
> **禁入**:`docs/design` 下舰队文件、`packages/fleet_control/`、
> 路线图与契约文档;舰队阶段关口与业务开发无关。
>
> 纪律:与仓库既有流程一致(提交聚焦、不混改动、测试先行);涉及
> 删除/远端操作先请示业务负责人。
