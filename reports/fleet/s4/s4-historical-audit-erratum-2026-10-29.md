# S4 历史审计勘误报告（2026-10-29）

- 状态：独立历史审计勘误；不覆盖、不撤销原始运行记录或既有报告。
- 范围：仅复核 2026-10-27 S4/P8 影子试点的执行分类、机器通过真实性、用量账本、预算、日志完整性与实验可比性。
- 本报告不是重新运行实验，也不构成新的能力对比结论。
- 基线：仓库 `repair-knowledge-assistant`，分支 `main`，HEAD `1a2a1fe81f7a4d7f2d8b134606e5da74fc42def1`。开始写入前 `git status --short` 有 54 项，SHA-256 为 `781afa80415650a43fae224f0facee9dbb0cbe02ec151596585f954d6eaf6d17`；本轮仅新增本文件，不处理这些既有改动。

## 1. 审计结论摘要

1. 72 次运行的恢复分类可复现：**22 次完整执行、10 次部分执行、40 次从未成功执行模型请求**。
2. 原报告记录的 A/B/C 机器通过率均为 4/22，但 12 次名义通过中，**8 次没有有效目标交付差异**：7 次没有成功的模型请求且无目标改动，另有 `s4-A-PT-18` 存在非零恢复用量但没有目标改动。
3. 其余 **4 次是有效目标改动候选**，不是已经完成人工独立质量审查的最终交付：`s4-A-PT-11`、`s4-A-PT-22`、`s4-B-PT-10`、`s4-C-PT-10`。其中 `s4-A-PT-22` 属于部分执行；要求完整执行时，A/B/C 各只有 1 个候选。
4. 运行记录的执行类别分布不平衡：A 为 4/4/16、B 为 11/3/10、C 为 7/3/14（顺序均为 full / partial_provider_errors / never_executed_provider_errors）。只有 PT-11 在三个实验臂都完整执行。现有数据不支持将通过率差异归因于编排形态。
5. 只读核对 CLI 原始 SQLite 用量账本，72/72 个运行会话均匹配成功，共 1,527 条模型请求（1,251 条 completed、276 条错误）。恢复记录与原始账本的成功请求用量分项一致；但成本金额是临时线性估算，不是已核实的提供商实际账单。
6. 按当前临时成本口径，估算总成本为 **¥198.076**，高于总闸 ¥189.20 **¥8.876**。运行时 `state.json` 约记录 ¥91.0243，低报差约 ¥107.0517；原有全局熔断没有反映被拒绝扣减但已经发出的模型请求成本。
7. 日志 670 条非空记录的哈希链复算通过，但存在重复启动/终结事件和 4 条 harness 错误。72 份运行记录没有固定 harness commit 或脚本 SHA，实验期间 harness 有多次提交，无法仅凭每条 run.json 精确确定该次运行所用的 harness 版本。

**总判断：S4 是有价值的工程测量与故障暴露实验，但原始 4/22 机器通过率不是可靠的真实交付率，也不能用来证明 A、B、C 哪种编排更优。**

## 2. 证据范围与复核方法

主要证据：

- 冻结任务和预算规格：`scripts/fleet/s4/spec_tasks.json`
- 运行队列：`reports/fleet/s4/queue.json`
- 原始逐运行记录：`reports/fleet/s4/runs/<run_id>/run.json`
- 逐运行恢复用量：`reports/fleet/s4/runs/<run_id>/usage-recovered.json`
- 指标：`reports/fleet/s4/metrics.json`
- 追加日志：`reports/fleet/s4/journal.jsonl`
- 原执行裁定：`reports/fleet/s4/EXECUTION-RECORD.md`
- 原实验报告：`reports/fleet/s4/s4-shadow-pilot-report-2026-10-27.md`
- 人工金标准记录：`reports/fleet/s4/blind-review-verdicts-2026-10-28.md`
- 验收判定实现：`scripts/fleet/s4/s4_harness.py`
- 用量恢复实现：`scripts/fleet/s4/recover_usage.py`
- 原始 CLI 账本：`~/.zcode/cli/db/db.sqlite`（只读连接；查询设置 `PRAGMA query_only=ON`）

用量账本通过 `session.directory = '/home/hj/projects/rka-s4-runs/<run_id>'` 精确匹配运行会话。对 72 个会话汇总请求数、状态、模型和成功请求的 Token 分项，与对应 `usage-recovered.json` 对照。没有重发模型请求，没有重跑应用测试或实验。

## 3. 72 次运行分类

| 实验臂 | 完整执行 | 部分执行 | 从未成功执行模型请求 | 合计 |
|---|---:|---:|---:|---:|
| A：单智能体 | 4 | 4 | 16 | 24 |
| B：结构化流水线 | 11 | 3 | 10 | 24 |
| C：流水线 + 协调层 | 7 | 3 | 14 | 24 |
| **总计** | **22** | **10** | **40** | **72** |

分类依据是每次运行的 `usage-recovered.json.execution_class`，不是只读 `run.json.status`。`never_executed_provider_errors` 表示该运行没有成功的模型请求；它不应被当作模型能力失败。部分执行同样不能静默并入完整执行样本。

原实验报告把供应商限流作为主要原因。日志中确有两条事件包含 `429` 字样，且运行记录存在提供商错误；但并非所有错误请求都保留了可独立核验的限流响应正文。因此，**40 次从未成功执行的分类有用量记录支持；“全部错误请求均由限流导致”则未能从现存日志逐项证明**。

配对比较受限：24 个任务重复分配给三个实验臂，但仅 PT-11 在 A/B/C 三臂都完整执行。各臂完整执行数分别为 4、11、7，样本机会不平衡。不能将三臂表面通过率相同解释为能力等价，也不能把差异解释为编排方式的因果效果。

## 4. 机器通过真实性勘误

### 4.1 原机器指标

原 `metrics.json` 和原报告给出每臂 4/22 机器通过，即 12 次名义通过。每臂分母 22 是机器可判任务数；每臂队列实际有 24 次运行，另 2 个任务用于人工金标准。

### 4.2 12 次名义通过逐项复核

**没有成功模型请求且没有有效目标改动的 7 次：**

- `s4-A-PT-06`
- `s4-B-PT-06`
- `s4-B-PT-18`
- `s4-C-PT-18`
- `s4-C-PT-19`
- `s4-B-PT-22`
- `s4-C-PT-22`

**有非零恢复用量但没有有效目标改动的 1 次：**

- `s4-A-PT-18`

PT-22 的 B/C 两次运行中，预置到 worktree 的既有测试资产 `apps/client-web/tests/contract-schema.test.mjs` 不能算作任务自身的交付差异。

**存在有效目标改动的 4 次候选：**

| run_id | 任务 | 执行类别 | 成功/错误请求 | 有效目标差异路径 | 解释 |
|---|---|---|---:|---|---|
| `s4-A-PT-11` | PT-11 | 完整 | 37/0 | `config/taxonomy/fuel.cn.json`; `infra/aliyun/TAXONOMY_FUEL_DECISION.md`; `infra/aliyun/cloud_parse_worker.py`; `infra/aliyun/tests/test_cloud_parse_worker.py` | 有效候选 |
| `s4-A-PT-22` | PT-22 | 部分执行 | 46/1 | `docs/contracts/source-authority-structural-drift.synthetic.test.json`; `docs/contracts/source-rights-structural-drift.synthetic.test.json`; `scripts/contract_draft_validation.py`; `scripts/tests/test_contract_draft_validation.py` | 有效候选，但发生提供商错误；预置的 `apps/client-web/tests/contract-schema.test.mjs` 按 R-10 排除 |
| `s4-B-PT-10` | PT-10 | 完整 | 74/0 | `apps/wechat-mini-repair/lib/format.js`; `services/api-query/src/api_query/app.py`; `services/api-query/tests/test_mini_response_shape.py` | 有效候选 |
| `s4-C-PT-10` | PT-10 | 完整 | 66/0 | `apps/wechat-mini-repair/lib/format.js`; `services/api-query/src/api_query/app.py`; `services/api-query/tests/test_mini_response_shape.py` | 有效候选 |

以上候选均有非空目标差异，路径符合相应任务的 `allowed_globs`，且运行记录中的机器验收、既有套件和路径检查通过。复核脚本还检查了 `path_violations` 与 `commits_since_base`；72 次运行未发现路径违规或提交越界。

### 4.3 验收实现的误判机制

`scripts/fleet/s4/s4_harness.py` 第 674–699 行的终局判定主要依赖验收命令、既有测试和路径检查。通过条件没有强制要求：

- 至少一次模型请求成功；
- 本任务产生非空且符合目标范围的有效差异。

因此，环境已有测试通过或预置文件存在，可能在没有任务交付的情况下产生 `passed`。这解释了为何 12 次名义通过中有 8 次不具备有效目标差异。

**勘误后的指标口径：**

- 原始名义机器通过：A/B/C 各 4/22（保留为历史字段，不覆盖原记录）。
- 存在有效目标改动且机器验收通过的候选：A 2 个、B 1 个、C 1 个。
- 要求完整执行且有有效目标差异：A/B/C 各 1 个候选。
- 以上仍不是独立人工质量验收后的最终成功率；本报告不为小样本计算或宣称编排优劣。

## 5. 用量恢复、计量缺口与成本勘误

### 5.1 原始账本核对

只读查询 `~/.zcode/cli/db/db.sqlite`，使用精确的 `session.directory` 映射，72/72 个运行会话全部匹配。聚合得到 1,527 条请求，其中 1,251 条 `completed`、276 条非成功状态。成功请求的输入、缓存读取、输出、缓存写入 Token 分项及模型/提供商，与恢复文件一致。

### 5.2 四个 Token 记录不一致

比较 `run.json.usage_attempted.billable_tokens` 与 `usage-recovered.json.billable_tokens`，发现以下四个运行不一致：

| run_id | run.json 原记录 | 恢复值 | 差异 |
|---|---:|---:|---:|
| `s4-A-PT-16` | 112,926 | 247,098 | +134,172 |
| `s4-A-PT-10` | 0 | 87,296 | +87,296 |
| `s4-C-PT-17` | 56,300 | 86,963 | +30,663 |
| `s4-A-PT-18` | 0 | 81,807 | +81,807 |
| **合计少记** | | | **333,938** |

原执行记录把 42/72 概括为 CLI JSON 用量提取失败。当前证据中，42 份记录的 `usage_attempted.billable_tokens` 确为零；但其中 40 次运行本身没有成功模型请求，另外 2 次存在非零恢复用量。因此，42 不能一概解释为“成功请求的 Token 解析失败”。另外两次（A-PT-16、C-PT-17）还存在非零值低报。

### 5.3 成本口径

当前成本不是实际提供商账单，而是冻结规格 R-4 采用的临时线性估算：

`估算成本 = 恢复后的 billable_tokens ×（任务 max_cost_yuan / 任务 max_tokens）`

| 项目 | 金额 |
|---|---:|
| A 臂恢复估算 | 约 ¥45.08 |
| B 臂恢复估算 | 约 ¥86.73 |
| C 臂恢复估算 | 约 ¥66.27 |
| 恢复记录未舍入合计 | **¥198.076** |
| 全局预算上限 | ¥189.20 |
| 超出金额 | **¥8.876** |
| `state.json` 中运行时全局记账 | 约 ¥91.0243 |
| 恢复估算与运行时记账差额 | 约 ¥107.0517 |

规格 `scripts/fleet/s4/spec_tasks.json` 中各任务单次预算上限合计 ¥172，乘以 1.1 得到 ¥189.20。但 A/B/C 三臂分别运行同一组任务；若目标是保障 72 次运行都可使用其单次任务预算，三个实验臂的单次预算上限合计为 ¥516。若 ¥189.20 是刻意设置的整个实验硬熔断线，则规格应明确说明它会提前阻止全部队列完成；现有配置没有在这两种含义之间消除歧义。

运行时全局记账从 `budget_used`/预算管理器接受的扣减重算。全有或全无的扣减在超限时可以被拒绝，但外部请求可能已经发出并产生用量；被拒扣减不进入运行时累计金额，导致运行时金额低于恢复后的估算，未能及时触发总闸。

因此，本报告采用以下表述：**按临时估算口径超预算 ¥8.876；实际提供商账单金额未核实。** OQ-4 正式价格口径仍未解决，不能将 ¥198.076 写成已核实的实际账单。

## 6. 日志、worktree 与版本可追溯性

### 6.1 日志完整性与重复事件

`reports/fleet/s4/journal.jsonl` 有 670 条非空记录。按每条记录的 `prev` 链接、去除本条 `hash` 后的规范化 JSON 及 SHA-256 进行复算，全部记录的哈希与前序链接均通过；这证明当前日志链自洽，但不代表每个运行事件只发生一次。

事件计数发现：

- `run_start` 共 77 条，对应 72 个唯一 run_id。
- `s4-A-PT-16` 有 3 次 `run_start`；`s4-B-PT-20` 有 4 次。
- `run` 终结事件 73 条，对应 72 个唯一 run_id；`s4-A-PT-16` 有 2 条终结事件。
- 4 条 `harness_error`：A-PT-16 的 `NotADirectoryError`；B-PT-20 的 `FileExistsError` 及两次 worktree 注册残留错误。

队列中的 72 个 run_id 都能找到开始与终结事件，最终状态与 `run.json` 状态一致；重复事件仍应保留为执行协调缺陷证据，不应在汇总时静默抹平。

### 6.2 harness 版本无法逐运行锁定

72 份 `run.json` 均没有 harness commit、脚本 SHA 或版本字段。Git 历史显示，在运行开始时间窗口内存在以下 harness 变更：

- `68b3e17`：并发日志/队列/全局成本记账修复；
- `63be355`：数据集注入改为合并拷贝；
- `9c32618`：worktree 重建前清理注册；
- `0cec48c`：补齐日志修复与基线审计工具。

因此，尽管全部运行的业务 `base_commit` 一致，无法从每条运行记录证明其使用完全相同版本的执行 harness。原报告的“同 base commit”不等于“同 harness 版本”。

### 6.3 盲评映射的复核限制

`reports/fleet/s4/blind-review-verdicts-2026-10-28.md` 记录了 PT-20 的三个盲评包均 FAIL；PT-23 的 R005、R025 为 PASS，R055 为 FAIL。执行记录声称映射文件为 `reports/fleet/s4/blind/sealed-mapping.json`，并登记了哈希，但本次在该路径未找到映射文件。因此，可以引用现存的盲评判词，但无法独立复原 R005/R025/R055 与具体 run_id、实验臂的完整映射。该缺口不应被写成盲评结果已经被重新独立验证。

## 7. 保留有效证据与不确定性

以下结论有现存记录支持：

- 全部 72 次运行使用相同业务基线：`3682f2cb73df974e9e336a624026c7da978cad8e`。
- 72 份运行记录未发现 `path_violations`，也没有记录 `commits_since_base > 0`。
- 原始用量账本的成功请求分项与恢复文件一致。
- 日志哈希链当前可复算且完整。

以下结论仍不确定，不能扩展解释：

- ¥198.076 是临时估算，不是实际提供商账单。
- 错误请求共有 276 条，但现存日志不足以逐条证明全部都是限流。
- 四个有效目标改动是候选交付，不代表所有业务语义、回归风险和维护性均经独立审查。
- 只有 PT-11 有完整的三臂全执行配对，不能从现有实验判断三种编排形态谁更强。
- 盲评映射文件当前缺失，限制了盲评包与运行身份的独立映射复核。

## 8. 后续建议（本报告不授权执行）

1. 保留原始报告与原始运行记录不变；后续分析引用本勘误，不回写历史 `run.json`。
2. 在单独获批的下一项代码任务中，为机器通过条件增加“成功模型请求 + 非空有效目标差异 + 路径约束 + 验收测试”门禁，并对预置输入文件建立明确排除规则。
3. 在单独获批的预算修复任务中，区分“请求实际发生的成本估算”与“预算接受的扣减”，保证拒绝扣减不抹掉已发生用量；明确 ¥189.20 是实验硬上限还是 72 次运行的可用总预算。
4. 在下一次实验前固定 harness commit / 脚本 SHA，逐运行保存版本标识；处理重复 run_start、worktree 残留及盲评映射文件的可恢复性。
5. 若未来重做能力对比，先降低并发并使用退避策略，按任务成对比较，保证每个实验臂有足够且平衡的完整执行样本；任何预算超限仍应停止，不应通过重跑掩盖历史失败。

## 9. 本次变更边界

本轮只新增本勘误报告。未修改 `metrics.json`、`queue.json`、`journal.jsonl`、`EXECUTION-RECORD.md`、原实验报告、盲评文件、`run.json`、`usage-recovered.json`、任务规格或 harness 源码；未运行实验、模型请求或应用测试；未暂存、提交或推送。报告写入后应再次核验工作区状态，确认原有 54 项差异仍保留，且受保护证据文件哈希未变化。
