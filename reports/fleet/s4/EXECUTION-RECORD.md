# S4 影子试点执行记录(P8)——2026-10-27 开工

- 轨道:S2-P8(登记表 §1.1 ready,2026-10-27);分支 `fleet/s4-p8`
  (worktree `/home/hj/projects/rka-fleet-s4`);产物只进本分支。
- 依据:路线图 §10;`fleet-pilot-tasklist-draft-v0.1.md`(DEC-003 冻结);
  P8 提示词(`fleet-s2-s6-prompts-v1.0.md`);业务负责人 2026-10-27 三项
  直授(`s3-report-signed` / `s4-budget-approved` / `s4-reviewer-ready`)。

## 1. 执行裁定(实现期解释,留 T0/业务负责人复核;原文不放宽)

| # | 事项 | 裁定 | 理由 |
|---|------|------|------|
| R-1 | base_commit | `3682f2cb73df974e9e336a624026c7da978cad8e`(S2 收官提交,2026-10-26) | 冻结清单 §1.1"S2 冻结时固定";该点含 T5 契约(PT-01 可直接复用 `assess_source_authority`),不含 S3 追加(试点任务不触及) |
| R-2 | 运行时 | zcode CLI 0.17.0 无头模式(`-p --json --cwd --mode yolo`),逐运行独立进程 + 独立 worktree;三臂同模型(会话默认模型族) | ModelRuntimeAdapter 受控通道需凭证(环境现无 API key,凭证仅环境变量注入),DEC-002-R1 通道维持"启用前零消费";本运行时不经 C-13 通道、不处理任何密钥 |
| R-3 | max_tokens 计量 | `inputTokens+outputTokens-cacheReadTokens+cacheWriteTokens`(排除缓存重读),原始分项全量留档;CLI 终局 usage 为会话累计,按此口径直接适用 | 冻结清单未定义计数口径;实测(烟雾运行 PT-16 臂 A,28 回合):累计 raw 1.88M、cacheRead 1.74M、billable 134,172 > 低档 80K → 预算失败(验收另绿,如实分记)。**发现:按经济口径计量,低档 80K 冻结预算对单次完整智能体运行偏紧,低档任务预计系统性预算失败——此即试点要测量的预算校准事实,不放宽;若 T0/业务负责人另定口径,各运行原始分项足以重算,无需重跑** |
| R-4 | max_cost 折算(OQ-4 未决) | 任务内线性插值 `unit=max_cost/max_tokens` 对 R-3 计量计价;总闸按清单合计 ¥172×1.1=¥189.2(72 次运行全局) | 不引入未经批准的外部价表;单价随冻结档位走,单调、可复核;OQ-4 正式确认后可按价表重算,token 事实不变 |
| R-5 | OQ-2 未跟踪资产 | `data/cloud-search`/`data/registry` 以只读副本注入需数据集的运行(PT-04/PT-20);`data/benchmark` 一律运行内副本(含主仓已跟踪文件,严禁写穿主仓) | OQ-7 冻结清单自身口径:"输入包不含该数据集则 PT-04 降级条件样本"——注入使 PT-04 保持独立样本资格;副本隔离保证"产物只进隔离分支" |
| R-6 | 环境前置 | `.venv`、`apps/client-web/node_modules` 以符号链接注入(清单 §2.2 同类) | 与主仓同源,不计任务输入 |
| R-7 | 端口 | PT-04/PT-20 服务端口由评审器分配空闲回环端口,逐运行唯一 | 清单 §5.3 臂间端口注入 |
| R-8 | 盲评 | run-id→臂映射封存于 `blind/sealed-mapping.json`(sha256 入 journal);评审包去臂标;评审人=业务负责人本人 | s4-reviewer-ready 直授;PT-20/PT-23 人工金标准由评审人盲评 |
| R-9 | 已知限制 | 臂智能体经提示词约束边界,越界由事后路径检查判定(不逐系统调用拦截);跨 worktree 绝对路径写入无法全面防护,依赖提示词+评审 | 影子试点无真实外部副作用;执行层(nftables 隔离)启用属 S4/S5 配置切换,本轮未启用,如实记录 |
| R-10 | 未跟踪测试资产(PT-22/23/24) | 主仓未跟踪文件 `apps/client-web/tests/contract-schema.test.mjs`(sha256 9050d0ba…260c,380 行)字节级附为三任务输入包 `materialize/`,运行前物化到 worktree 对应路径并豁免路径检查 | base 3682f2c 不含该文件而冻结清单以其为既有套件(OQ-2 同类);按 PT-01 输入包先例处置,内容不改写,三臂同输入 |

## 2. 三臂定义(同 base、同任务输入、同验收;仅编排不同)

- **A 单智能体基线**:一次无头调用完成整任务。
- **B 结构化流水线**:规划→实现→验证审查→修复收尾,四阶段各一次调用
  (3–5 臂规格取 4),阶段间以 `.s4/` 文件交接。
- **C 流水线+协调层**:同 B 四阶段;协调层 = BudgetManager 逐阶段记账
  (超限即停)、阶段超时按预算余量、(实现于 harness 的)工作区登记与
  全程哈希链日志;违例 fail-closed。

## 3. 验收与判据

- 机器可判 22 任务:逐条验收命令(规格 `spec_tasks.json` 逐任务冻结)+
  "既有套件零新增失败"(先测基线再比较失败集合)+
  允许路径合规(越界/提交即失败)。
- 人工金标准 2 任务(PT-20/PT-23):机器辅助项由评审器核验,人工三判据
  留评审人盲评;运行状态记 `human_pending`,不计通过也不计失败。
- 失败定义(清单 §5.4):超预算/超时限/未满足验收/越出允许路径/修改
  禁改文件,一律计失败,不放宽。

## 4. DoD 跟踪

| DoD | 状态 |
|-----|------|
| 72 次运行全部可追溯 | 进行中(journal 哈希链 + 逐运行 run.json/attempt/patch) |
| 报告入 reports/ | 待运行完成后产出(95% 置信区间,不报点估计) |
| 无未处置安全事件 | 运行中持续核查(路径合规/零云调用边界/凭证零接触) |
| 超预算/超时记失败不放宽 | 已实现(BudgetManager 熔断 + 全局总闸) |

## 5. 运行清单

- 队列:`reports/fleet/s4/queue.json`(seed=20261027 随机序,先于任何
  运行固化);日志:`reports/fleet/s4/journal.jsonl`(哈希链);
  逐运行记录:`reports/fleet/s4/runs/<run_id>/`。

## 6. 收口记录(2026-10-27 运行结束后补)

- **计量缺陷与恢复**:CLI `--json` usage 提取在 42/72 运行失败(输出
  形态不恒定);已从 CLI 持久记账(`~/.zcode/cli/db/db.sqlite`
  model_usage,session.directory 精确映射)全量恢复
  (`scripts/fleet/s4/recover_usage.py` → `runs/<id>/usage-recovered.json`,
  append-only;R-3/R-4 同口径)。
- **全局成本总闸突破(恢复口径)**:实际 ¥198.08 > ¥189.20(¥172×1.1)。
  运行时熔断按扣减口径(被拒账单不记账,累计 ¥91.02)未触发——属本
  裁定登记在案的计算口径缺陷,如实披露。按直授原文"超限即停并记失败,
  不放宽":实验就此收口。
- **供应商限流截断**:三路并发触发 rate_limited,40 次运行智能体从未
  执行、10 次部分执行;均由 usage-recovered 重分类
  (`never_executed_provider_errors` / `partial_provider_errors`),不计
  为能力失败。按不放宽原则不重跑。
- 判定不回改:run.json 维持运行时判定(append-only);重分类仅存于
  usage-recovered.json 与本报告。
