# 多助手开发舰队编排｜当前状态与续接门禁

- 更新日期：2026-11-17（舰队弃用封存登记）
- 唯一工作流：智谱开发的“多助手开发舰队编排架构 · 一人管理百会话”
- 项目根目录：`/home/hj/projects/repair-knowledge-assistant`
- 当前阶段：**舰队已弃用封存（2026-11-17 业务负责人确认；S5 恢复触发作废）；S4 证据与治理文档保留归档；工作重心回归汽修知识主线**
- 现行契约：`docs/design/dev-fleet-orchestration-contracts-v1.0.0.md`（v1.0.0 正式版，单文件自包含；由 RC7 基线 + RC9 增量合并）
- 阶段路线：`docs/design/dev-fleet-orchestration-development-roadmap-v0.1.md`（批准记录见 §35）
- 架构基线：`docs/design/dev-fleet-orchestration-architecture.md`（v0.3.3）

## 0. 弃用封存登记（2026-11-17）

- 业务负责人于 2026-11-17 确认弃用智谱开发舰队，方案为「文档封存、零删除」。
- 原 S5 暂缓的恢复触发条件（日常并发 >8 会话或人审/合并成为瓶颈）自此作废；如未来重启舰队，须按全新提案重新立项，不再沿用本路线图自动恢复。
- 运行时核验（2026-11-17）：无 worker/harness 进程，无 cron/systemd/tmux 舰队条目，舰队工作区 `rka-fleet-s4` 已不存在；DEC-002-R1 受控通道从未启用、零消费，硬过期 2026-12-31 自然失效；智谱 API key 为 zcode CLI 日常编码共用，不随舰队撤销。
- 保留不删：`reports/fleet/s4/` 全部证据（只追加不覆盖）、`scripts/fleet/`、`packages/fleet_control/`、契约 v1.x、架构/路线图/登记表文档。
- 遗留已闭环（2026-11-17）：业务负责人裁定丢弃 worktree `repair-knowledge-assistant-fleet-adapter-offline`（分支 `fleet/offline-model-runtime-adapter`）内全部未提交内容（3 个修改文件 + 17 个未跟踪文件，ModelRuntimeAdapter 离线验证产物）；worktree 已移除、分支已删除（无独立提交，原指向 1a2a1fe 已含于 main）。会话级临时备份在 `/tmp/fleet-adapter-offline-discard-2026-11-17/`（重启即失，仓库不留档）。DEC-004 远端分支保护留置不动。
- 登记行：`dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 `fleet-decommissioned` 行。

## 1. 已核实状态

1. S0 已于 2026-10-24 由业务负责人正式验收并批准进入 S1，证据编号为 `FLEET-S0-APPROVAL-001`，见路线图 §26.1。
2. **S1 于 2026-10-25 冻结收口**：业务负责人批准冻结（原文「授权冻结批准、S2 可以开发」）；RC7+RC9 合并为 v1.0.0（1204 行）；N1–N12 达 C 态；RC1–RC7、RC9 保留归档，rc8 为重复副本不纳入版本链。
3. 独立评审链已闭合：全新上下文复审 → RC9；定向终审 + 五轮定向修订（R1 记录结构恢复 / R2 事务校验 / R3 组一致性 / R4 new_version 预计算顺序 / R5 版本表语义），每轮附独立复算证据（`reports/s1-terminal-blocker-remediation-*.md`）；三个固定向量独立复算一致（Span 7f09…42f91 / Event a7da…c2f95 / Checkpoint f713…b2cd7）。
4. 当前只存在 `packages/fleet_control/fleet_control/event_store.py` 的本地 SQLite EventStore 垂直切片及其 11 条单元测试，不是完整控制面；其发生在冻结前的定性仍待业务负责人裁定（路线图 §35 治理提示）。
5. 尚未实现：Effect/outbox 派发、checkpoint 重放、完整多事件 operation 分组、审批/冻结/补偿控制面、沙箱、合并队列，以及 C-15 的 28 条负向测试矩阵（28 条仍为规格，属 S3）。
6. 本工作区有其他汽修知识检索/动态技术卡改动。舰队任务不得修改、覆盖或整理这些无关改动。

## 2. S2 启动前置与持续限制

- **DEC-101 已裁决 A（2026-10-25，业务负责人）**：BG = N1 显式受控例外（预标记 + 自动全局冻结 + 归因 + 禁自审），默认关闭；启用评估属 S2 门，N16 实现并通过为就绪前提（契约 C-02 §DEC-101 登记块）。
- **冻结前 event_store 切片已补授权定性为 S2 提前切片**，前提是先完成对照 v1.0.0 的符合性重审并修复差距，方可计入 S2 进展；其 11 条测试与 C-15 的 28 条负向测试分开记账。
- **DEC-002 已最小批准(FLEET-DEC-002-R1,2026-10-27)**:zhipu-bigmodel/D1/D2/glm-5.3,硬过期 2026-12-31(config/fleet/provider_matrix.json);受控通道随 ModelRuntimeAdapter 实现启用,启用前零消费;D3 仍禁入。server_protection unknown → 真实合并拒绝;执行层探测前置已解除(切换随 S4/S5 配置);BreakGlass 默认关闭。
- **并行轨道登记表已批准生效（2026-10-26）**：新会话按 §0 规则认领轨道开工；**DEC-003 已冻结（2026-10-26）**：试点任务清单 24 任务（含预裁）生效，S2 试点侧剩余门 = 保护配置授权；契约现为 **v1.0.1**（patch：C-14 错误码映射补注）。
- **S3 执行授权已授予（2026-10-26，业务负责人「授权」）**：28 条负向测试全量实现执行 + WSL P1–P5 探测执行 + 故障注入（N07/N12/N13）；契约现为 **v1.4.0**（S2 六包 37 个新码已全部登记入 C-14）。
- 28 条负向测试与 WSL 能力探测属 S3 任务（C-10/C-12 子集按 S2 首增量提前实现）。
- 契约冻结后修改一律走 minor/patch 并登记修订记录，任何智能体不得放宽验收。

## 3. S1 退出清单（已收口）

- [x] S0 正式批准进入 S1；批准证据可追溯。
- [x] 契约经独立评审链闭合（独立外部交叉评审 + 定向终审 + 五轮定向复审，逐项证据留档）。
- [x] **用户正式批准契约冻结**（2026-10-25）；rc7 + rc9 合并升 v1.0.0，N1–N12 达 C 态。
- [x] Schema/状态机有版本标识；28 条负向测试规格已写入契约（实现/执行属 S3）。
- [x] 未批准的模型外发保持关闭；真实合并在保护状态未知时 fail-closed；BreakGlass 默认关闭。
- 备注：此前「S1 两项硬门禁未全部满足前不得进入 S2」的禁令已随两道门禁满足而解除；S2 开发已获授权（前置 DEC-101 裁决）。

## 4. 下一步优先任务（S4 / P8，前置已齐）

1. **S3/P7 已收口并签收**（2026-10-27）：返工 CAS 原子化复验通过合入；P4 复测 pass，探测 P1–P5 全 pass；S3 报告经业务负责人签收（含 2026-10-27 补充报告，登记行 `s3-report-signed`）。
2. **P8（S4 影子试点）三项前置已由业务负责人直授落档（2026-10-27）**：S3 报告签收 + 试点预算批准（逐任务按 DEC-003 冻结清单预算四要素；总闸 成本 ≤ 清单合计×1.1、墙钟 ≤ 7 天，超限即停并记失败不放宽）+ 金标准评审人就绪（= 业务负责人本人，盲评身份隔离按 PT-20/PT-23）。按 `fleet-s2-s6-prompts-v1.0.md` P8 提示词开工；产物只进隔离分支。
3. 集成裁决待办：policy_audit 与 audit_log 归一（P3 提请）、P2 五项实现取舍、ModelRuntimeAdapter 实现期解释复核（DEC-002-R1 通道启用前零消费）、任务清单 §6 未决开放问题（OQ-2/OQ-4/OQ-5 等）在 S4 执行记录中显式登记。
4. P9（S5 受控试点）门控：P8 报告签收 + DEC-004 配置授权 + 分支保护核验。
5. 纪律提醒（两犯教训）：认领/释放行与执行记录节**必须随包分支提交**，不得写主仓工作区；新增错误码须随包登记（v1.2.0 立规）。

## 5. 验证命令

在项目根目录执行：

```bash
.venv/bin/python -m unittest discover -s packages/fleet_control/tests -p 'test_*.py' -v
.venv/bin/python -m unittest discover -s scripts/tests -p 'test_fleet_orchestration_docs.py' -v
git diff --check
```

以上命令的通过只能证明相应本地检查通过，不等于 S2 阶段验收通过。

## 6. 操作边界

保留现有所有工作区改动；不暂存、不提交、不推送、不部署、不修改生产、不更改远端仓库保护、不启用供应商外发，也不执行真实合并（除非业务负责人在 S2 明确授权对应操作）。
