# S4 影子试点续接提示词(P8 执行收尾)——2026-10-27

本文件是给**新智能体会话**的完整上下文交接。按序执行,以盘上文件为准,
不以本提示词的快照数字为准(下方「当前状态」是写下时的快照,会漂移)。

```
项目根目录(S4 隔离分支工作树):
  /home/hj/projects/rka-fleet-s4     (分支 fleet/s4-p8;一切产物只进本分支)
主仓(只读):
  /home/hj/projects/repair-knowledge-assistant
  (其工作区有大量无关未提交改动——检索/技术卡批次;禁碰、禁提交、禁整理)
Python 运行时(绝对路径):
  /home/hj/projects/repair-knowledge-assistant/.venv/bin/python
运行工作区(每次运行一个临时 worktree,结束即删):
  /home/hj/projects/rka-s4-runs/
```

## 第一步:认领

1. 读 `docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md` 的
   §0(生效与仲裁规则)、§1.1(工作包状态)、§3(禁入区)、§6(登记表);
2. 以「S4-P8 收尾会话」在 §6 认领 S2-P8 轨(现 P8=ready,已有原执行会话
   的 claimed 行与此前 released 前的状态行);认领行随包分支提交,
   不写主仓工作区;
3. 统一前提核验(只读):P8 三项直授已落档(`s3-report-signed` /
   `s4-budget-approved` / `s4-reviewer-ready`,2026-10-27);DEC-003 冻结;
   契约 v1.5.1;DEC-002-R1 通道「启用前零消费」(本试点不经该通道,
   运行时为 zcode CLI 无头模式,零凭证零外发)。

## 必读(按序)

1. `reports/fleet/s4/EXECUTION-RECORD.md` —— R-1…R-10 执行裁定
   (base_commit、计量口径 R-3、成本折算 R-4、数据集注入 R-5、盲评封存
   R-8、已知限制 R-9、未跟踪资产输入包 R-10)。**不得放宽或重释**;
   若你认为某裁定必须改,登记提请,不得先斩后奏。
2. `scripts/fleet/s4/spec_tasks.json` —— 24 任务冻结输入(逐任务验收
   命令/允许路径/预算四要素/输入包);**冻结,不得修改**。
3. `scripts/fleet/s4/s4_harness.py` + `test_s4_harness.py` —— 工具链
   (run/status/next/blind/report/repair-journal/audit-baselines;
   18 条单测)。改动工具链必须先跑单测、提交说明动机。
4. 路线图 §10(S4 设计与退出条件)与 P8 提示词
   (`docs/design/fleet-s2-s6-prompts-v1.0.md` §P8)。
5. `reports/fleet/s4/`:state.json(基线缓存/实验开始时间)、queue.json
   (72 次运行队列,seed=20261027 随机序)、journal.jsonl(哈希链事件)、
   runs/<run_id>/(run.json/attempt-N/补丁与判据)、runs-archive/(烟雾
   记录,不计入统计)、workers.log。

## 当前状态(2026-10-27 ~14:20 快照,以盘上为准)

- 三路 worker 以 nohup 运行 `scripts/fleet/s4/worker.sh`,逐次原子认领
  queue 中下一运行(并发安全:flock 队列写 + O_EXCL 认领锁);
- 进度 ~22/72 完成(4 passed / 18 failed,失败全部是预算四要素熔断);
  总闸 ¥74.3/¥189.2(39%);
- journal 链在第 14 条后存在**历史并发写坏段**(flock 修复前产生),
  运行全部结束后用 `repair-journal` 修复(先备份、只重链 prev/hash,
  data 字段不动);修复前 verify 显示 false 属已知,不是新事故。

## 剩余任务(严格按序;每步一笔提交)

1. **运行收尾**:等队列排空或全局成本闸触发(二者都是合法终点)。
   健康检查命令:
   ```
   .venv/bin/python scripts/fleet/s4/s4_harness.py status
   tail -20 reports/fleet/s4/workers.log
   ```
   worker 若全部退出且仍有 queued,重启:
   ```
   for w in 1 2 3; do S4_WORKER_NAME=w$w nohup bash scripts/fleet/s4/worker.sh \
     >> reports/fleet/s4/workers.log 2>&1 & done
   ```
   出现 `failed_harness_error`:查 journal 的 harness_error 记录 +
   workers.log traceback,修复 harness(过单测)后,以 flock 写方式把
   queue 中该运行置回 queued、删 `locks/<run_id>.lock`、并清残留
   worktree(`rm -rf /home/hj/projects/rka-s4-runs/<run_id> && git worktree prune`,
   在主仓执行)。
2. **journal 链修复**:
   `.venv/bin/python scripts/fleet/s4/s4_harness.py repair-journal`
   完成后 `status` 的 journal 必须为 `[true, N]`。
3. **基线复核审计**:
   `.venv/bin/python scripts/fleet/s4/s4_harness.py audit-baselines`
   对判定引用了不可解析基线(fail_count=-1)的运行事后重判;
   改判写入 `runs/<id>/rejudged.json`(不改 run.json——append-only 证据);
   `unjudgeable_posthoc` 的运行如实进报告,不得猜测。
4. **盲评封装**:`.venv/bin/python scripts/fleet/s4/s4_harness.py blind`
   产出 `blind/R*/`(评审包去臂标);映射封存 `blind/sealed-mapping.json`
   (chmod 600,sha256 入 journal)。**评审完成前不得向任何人(含评审人)
   披露映射**;PT-20/PT-23 的人工金标准评审人 = 业务负责人本人,
   身份隔离按冻结清单 PT-20/PT-23 条目执行。
5. **指标与报告**:`.venv/bin/python scripts/fleet/s4/s4_harness.py report`
   产出 `metrics.json`(95% bootstrap CI;不报点估计——CI 与原始计数
   n/N 可以,单个比率数字不写)。据此撰写
   `reports/fleet/s4/s4-shadow-pilot-report-2026-10-27.md`,必须包含:
   - §10.4 指标清单逐项(机器可判 22 任务按臂;人工 2 项待评审);
   - 失败任务全数列出,含 fail_reason 分解(budget_exceeded /
     acceptance / new_failures / path_violations);
   - global breaker 截断的未运行任务清单(如触发)——「任务缺失,
     明确报告,不补造数据」;
   - 预算校准发现(R-3 实测口径):低档 80K 对单次完整运行偏紧(实测
     PT-16 单尝试 134K billable);B/C 流水线单次尝试逼近中档 200K
     (PT-02 246K attempted 被拒,但 PT-10 双臂流水线在预算内全绿通过);
     arm A 高档余量充足(PT-22 137K/450K 通过);
   - 安全核查结论:路径违规计数、零云调用边界、凭证零接触、
     DEC-002-R1 通道零消费;
   - 已知限制(R-9/R-10)与基线审计结果;
   - PT-20/PT-23 盲评交接节(评审包路径 + 判据 + 封存映射的 sha256)。
6. **提交与释放**:全部新产物提交于 fleet/s4-p8(一笔一步);
   登记表 §6 追加 released 行(含运行统计摘要、报告路径、盲评交接);
   **未推送**(推送前须用户确认 GitHub 远端可用);不合并 main
   (收账归 T0)。

## DoD(对照检查,全部满足才算完)

- [ ] 已运行的每一次可追溯:journal 链 verify=true + run.json/attempt/
      patch 齐全;
- [ ] 报告入 reports/(95% CI;不报点估计);未运行任务明确列缺;
- [ ] 无未处置安全事件(报告给出核查结论);
- [ ] 超预算/超时记失败不放宽(不得重跑凑数、不得改判预算失败);
- [ ] PT-20/PT-23 盲评包交付,映射封存至评审完成。

## 硬性边界

- 冻结物不可改:spec_tasks.json、EXECUTION-RECORD 裁定 R-1…R-10、
  已完成的运行记录(append-only,纠错只加 rejudged/新日期文件);
- 禁入区只读:docs/design/** 舰队文件、packages/fleet_control/**、
  主仓工作区全部未提交改动;
- 证据再生写新日期文件,不覆盖任何既有工件;
- 不触发真实云/联网下载/部署;发现缺陷走登记与报告,不静默修补,
  不放宽任何断言与预算。
```
