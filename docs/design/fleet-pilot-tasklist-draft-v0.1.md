# 试点任务清单草案(Pilot Tasklist Draft)v0.1

- 状态:**已冻结(DEC-003,2026-10-26,业务负责人批准)**。24 个试点
  任务(PT-01…PT-24,含预裁 R1/R2/R3 生效)随冻结整体生效为 S2 试点
  依据;业务负责人保留对逐任务的推翻权。冻结前为 D 态草案,冻结时点
  前的补记(R1/R2)见下。
- **补记 R1(2026-10-25 13:25,复审整改,发生在 released 之后)**:§4.2
  配额归因改写——「高风险 ≥2、中风险 ≥6」由"满足架构 §12 / 路线图
  §10.2 分层要求"更正为 T3 任务书(开工提示词)自设目标、待业务负责人
  冻结时追认;两份被引文档原文无该数字配额。复审范围仅此一项。
- **补记 R2(2026-10-25,DEC-003 预裁落地,业务负责人直授)**:三项
  预裁生效(详见 `fleet-dec003-prerulings-2026-10-25.md`)——R1 配额
  追认(high≥2/medium≥6 为冻结口径;低难×高险接受为空);R2 维护项
  6 任务资格确认;R3 PT-01 无条件撤换(T5 已交付同内容,不重复计样),
  替换为「来源登记前置校验门禁」(中/low),§4 分层统计同步。DEC-003
  正式冻结时随任务逐项确认;业务负责人保留推翻权。
- 日期:2026-10-25
- 编制轨:T3(试点任务清单草案),登记表
  `dev-fleet-orchestration-parallel-tracks-v0.1.md` §6 已登记 claimed
- 依据(只读):登记表全文;架构稿 §12(最小实证试点);路线图 §10(S4
  小规模影子试点)、§25(当前状态);`NEXT_STEPS.md`;仓库模块结构
  (packages / services / apps / infra / scripts / config,均只读浏览)
- 产出:24 个试点任务草案(PT-01…PT-24),逐任务含:①唯一 Task ID 与
  来源;②可判定验收标准;③难度分层与风险级;④预算四要素;
  ⑤允许修改路径(glob);⑥依赖与三臂可执行性检查。

---

## 1. 范围与入选/排除规则

### 1.1 试点任务定义

试点任务是 S4 影子试点中由三个实验臂独立执行的最小可验收工作单元:

- 从**同一 base_commit** 出发(S2 冻结时固定),同输入、同验收标准;
- 产物只进入隔离分支/补丁包,不发生真实主干合并、不产生真实写副作用;
- 超预算、超时限或未满足验收条件一律计失败,不放宽(路线图 §10.2)。

### 1.2 入选规则

1. 来源可追溯:NEXT_STEPS.md 条目,或由仓库维护纪律推导的维护项
   (推导项已在 §5 登记待业务负责人确认);
2. 验收可判定:机器可判(指定命令退出码 + 断言)或明确人工金标准;
3. 三臂可独立复现:输入仅依赖 base_commit 已跟踪文件 + 任务内新增的
   合成夹具;臂间隔离可行(独立 worktree、可注入端口、禁止共享状态);
4. 无真实外部副作用:不触发真实云调用、真实摄取、真实部署、真机验证;
5. 不依赖其他任务的产出:24 个任务互为独立样本,无任务间依赖。

### 1.3 排除登记(高价值但不可入列的来源)

以下 NEXT_STEPS 高优先级项**不得**列为独立样本,理由如下:

| 排除项 | 理由 |
|--------|------|
| 本地检索基准 0/6 修复 | 6 例中 4 例(F10/EPB-C1/R1/G104)NEXT_STEPS 明示 BLOCKED 于获授权、可追溯的电路资料;且基准夹具/数据集位于未跟踪路径,不满足"同 base_commit 可复现" |
| AION V 解析批次决策(197 originals) | 需用户显式授权;真实摄取副作用违反影子试点约束 |
| 中台融合 DTC-01 契约定稿及后续批次 | 属 `repair-ai-middle-platform` 仓库,受其 AGENTS.md/CURRENT_SPRINT/G1 门禁,非本仓任务 |
| ECS `USE_OSS_CATALOG` 启用、HTTPS、部署类任务 | 真实基础设施变更,非影子任务 |
| FC 云端查询提速(~23s/查询) | 需真实云调用与真实成本,三臂无法隔离计量 |
| 燃油品牌真实基准用例(大众/宝马/丰田) | 前置条件"燃油手册已摄取"未满足 |
| 微信真机验证 | 物理设备环节,三臂不可隔离复现 |
| P2 auth + tenant console | 前置为"P1 hardening 后",且范围过大不成单任务 |
| V-01–V-04 / R-01–R-04 / I-01 等 BLOCKED 链 | 等待责任方书面依据,验收不可判定 |

---

## 2. 通用冻结字段口径(冻结时逐任务照此确认)

### 2.1 预算四要素(D 态占位,按难度分档;DEC-003 冻结时确认)

| 难度 | max_tokens | max_cost | max_wall_ms | max_attempts |
|------|-----------|----------|-------------|--------------|
| 低 | 80,000 | ¥3 | 1,800,000(30 min) | 2 |
| 中 | 200,000 | ¥8 | 3,600,000(60 min) | 3 |
| 高 | 450,000 | ¥18 | 7,200,000(120 min) | 3 |

- max_cost 为占位值;折算基准(模型价目表)须在 DEC-003 冻结时一并确认;
- 24 个任务均按所属难度档取值,无单任务覆写(冻结时如需覆写须给理由);
- 超任一要素即计失败,不放宽。

### 2.2 三臂可执行性通用前提(逐任务仅写增量条件)

- 同一 base_commit;输入 = 仓库已跟踪文件 + 任务内新增合成夹具;
- 每臂独立 worktree,臂间不共享端口、数据目录、缓存;
- 禁止真实云/OSS/真机调用;云边界一律 mock(沿用 2026-10-18 批次确立
  的隔离口径:广泛测试运行不得默认只读);
- 本地回环任务端口必须可注入(`run_web_acceptance_cases.py` 已支持
  `--api-base`;本地回路备选端口 8010/8081 见 NEXT_STEPS);
- `node_modules` / `.venv` 为环境前置条件,不计入任务输入;
- 既有套件口径 = "相对 base_commit 零新增失败",不冻结具体通过数
  (数字随会话漂移,冻结时如需可改为绝对数)。

### 2.3 难度与风险分级口径

- 难度(低/中/高):按触及模块数、语义设计量、先红后绿难度评估;
- 风险(low/medium/high):按做错时的爆炸半径评估(核心检索链、
  公开 API 形状、删除链、公开回路缓存为高危面;纯增量测试/脚本为低危)。

---

## 3. 任务清单(24 项,草案)

### A. 契约与数据守护

#### PT-01 来源登记前置校验门禁(真实来源登记的工具前置)

- **来源**:NEXT_STEPS「当前优先任务:来源权威元数据证据链(2026-10-24)」
  严格顺序第 2 条(真实来源登记)的工具前置;原 PT-01(契约草案 +
  离线校验器)已由 T5 业务轨于 2026-10-25 交付(登记表 §6 released),
  依 DEC-003 预裁 R3 无条件撤换,不重复计为试点样本。
- **内容**:为来源登记提供写入前 fail-closed 门禁入口(新建
  `scripts/check_source_registration.py --check`):逐条运行
  source-authority 契约校验(复用 T5 已交付 Schema 与
  `assess_source_authority` 或臂内等效实现),任一 blocker 即拒绝
  并输出稳定排序的 blockers 清单;仅离线、仅合成夹具、零云调用、
  不自动登记任何真实来源、不把 demo 资料升级为已验证来源。
- **验收标准(机器可判)**:新测试全绿——① 合成夹具全集(覆盖
  AUTH-01…15 等价判定矩阵,夹具由输入包附带)预期 blockers 逐条
  命中;② demo 风格无审核证据记录恒拒(fail-closed);③ 退出码:
  通过=0、拒绝=1、用法错误=2;④ 先红:基线(无门禁入口)对夹具
  全集运行失败,转绿后通过;⑤ 既有套件零新增失败。命令:
  `.venv/bin/python -m unittest scripts/tests/test_source_registration_gate.py`。
- **难度**:中;**风险**:low(离线工具;错误方向只会多拒不会漏放;
  不触及检索运行时与登记数据)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`scripts/check_source_registration.py`(新)、
  `scripts/tests/test_source_registration_gate.py`(新)、
  `scripts/tests/fixtures/source-registration-*.json`(新);
  `docs/contracts/source-authority*` 一律只读(base_commit 未含 T5
  契约时由输入包附带,不得重写)。
- **依赖与三臂可执行性**:无任务间依赖;输入 = base_commit 已跟踪
  文件 + 合成夹具;臂间隔离无共享状态;**独立样本**。

#### PT-02 秦系四查询基准用例固化(合成语料 + 排序断言)

- **来源**:NEXT_STEPS「Catalog Architecture Follow-Up」真实查询案例列表:
  2018 比亚迪秦防盗系统 ECU 端子图 / 秦行李箱盖调整 / 比亚迪秦窗控系统 /
  窗控系统故障症状表。
- **内容**:为四查询建立可复现基准用例:合成 chunk 语料(含正确证据
  chunk 与干扰 chunk)+ 期望命中与排序断言(专用证据必须排在泛匹配弱
  token 命中之前);夹具纳入版本控制;真实数据集运行仅作人工附加证据,
  不作为判据;不修改检索器。
- **验收标准(机器可判)**:`.venv/bin/python -m unittest
  scripts/tests/test_retrieval_benchmark.py` 全绿(含新增 4 用例);
  `scripts/run_retrieval_benchmark.py` 以新夹具运行退出码 0;注入干扰
  chunk 后排序断言仍稳定;夹具文件 `git ls-files` 可见(已跟踪)。
- **难度**:中;**风险**:low(只增夹具与断言,不改检索行为)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`scripts/tests/fixtures/*qin*.jsonl`(新)、
  `scripts/tests/test_retrieval_benchmark.py`、
  `scripts/run_retrieval_benchmark.py`(如需只读参数支持)。
- **依赖与三臂可执行性**:无依赖;全合成夹具入库后任意臂可复现;
  **独立样本**。

#### PT-13 全市场目录种子一致性校验器

- **来源**:维护项(AGENTS.md「Current Architecture Direction」目录数据
  守护推导;种子/词汇/树/映射四类 config 的闭环校验目前散在测试中)。
- **内容**:新校验器:`vehicle_catalog.cn.full.seed.json` 对
  `vehicle_catalog.schema.json` 合法;`brand.initial`/`drill_config`/
  `doc_types.cn.json` 词汇引用闭合;注入损坏(坏枚举、断链引用、重复 id)
  全部被拒。
- **验收标准(机器可判)**:校验器对干净种子退出码 0;对每类注入损坏
  夹具非零退出并给出可读原因;`.venv/bin/python -m unittest
  scripts/tests/test_validate_vehicle_catalog_seed.py` 全绿;既有
  `packages/catalog/tests` 零新增失败。
- **难度**:中;**风险**:low(新增校验,不改数据与运行时)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`scripts/validate_vehicle_catalog_seed.py`(新)、
  `scripts/tests/test_validate_vehicle_catalog_seed.py`(新)、
  `scripts/tests/fixtures/catalog_seed_*.json`(新)。
- **依赖与三臂可执行性**:无依赖;种子文件已跟踪,合成损坏夹具任务内
  生成;**独立样本**。

#### PT-14 失败用例登记 schema 校验入口

- **来源**:NEXT_STEPS「Current Priority」#3 维护口径("benchmark/failure-case
  schema is now in place; keep adding real cases")。
- **内容**:登记入口校验脚本:`data/failure-cases/*.jsonl` 与基准用例对
  `config/eval/benchmark_case.schema.json` 合法性校验;非法条目拒绝并
  指出字段;测试用受控夹具(校验器接受路径参数,测试不触碰未跟踪的
  真实 data 文件)。
- **验收标准(机器可判)**:合法夹具通过、注入非法夹具(缺字段/错类型/
  未知枚举)被拒;`.venv/bin/python -m unittest
  scripts/tests/test_validate_failure_cases.py` 全绿;不联网。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`scripts/validate_failure_cases.py`(新)、
  `scripts/tests/test_validate_failure_cases.py`(新)、
  `scripts/tests/fixtures/failure_cases_*.jsonl`(新)。
- **依赖与三臂可执行性**:无依赖;夹具全部任务内合成;**独立样本**。

#### PT-15 材料映射与搜索数据集同步一致性检查

- **来源**:NEXT_STEPS「Current Priority」#4 维护口径("Material mappings
  now sync into the local search dataset")。
- **内容**:一致性检查脚本:给定映射源 JSON 与同步后数据集夹具,校验
  material-unit id 集合一致、单位/摘要字段未漂移;注入漂移(删 id、
  改单位、改摘要)必须被检出。
- **验收标准(机器可判)**:干净夹具零误报;三类注入漂移全检出;
  `.venv/bin/python -m unittest scripts/tests/test_check_material_mapping_sync.py`
  全绿;既有 `test_material_mapping_builder.py` 零新增失败。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`scripts/check_material_mapping_sync.py`(新)、
  `scripts/tests/test_check_material_mapping_sync.py`(新)、
  `scripts/tests/fixtures/material_sync_*.json`(新)。
- **依赖与三臂可执行性**:无依赖;全夹具化;**独立样本**。

#### PT-16 静态密钥扫描门

- **来源**:NEXT_STEPS「Current Priority」#8 维护口径(docs/security
  guardrails:dependency/secret/injection/fallback 检查落位)。
- **内容**:本地静态扫描脚本:对指定路径集检测常见密钥/凭证模式
  (AK/SK 形态、token 赋值、私钥块等);只检测不删除、不联网、支持
  `--paths` 与退出码语义(0 干净 / 1 命中)。测试样例必须为自造假值,
  不得复制真实密钥形态以外的真实凭证。
- **验收标准(机器可判)**:自造假密钥夹具全部命中;干净树零误报;
  `.venv/bin/python -m unittest scripts/tests/test_check_secrets_static.py`
  全绿。
- **难度**:低;**风险**:low(纯增量工具)。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`scripts/check_secrets_static.py`(新)、
  `scripts/tests/test_check_secrets_static.py`(新)、
  `scripts/tests/fixtures/secrets_scan_*/**`(新)。
- **依赖与三臂可执行性**:无依赖;夹具任务内生成;**独立样本**。

#### PT-17 文档删除链 source_uri-first 全链清理守卫

- **来源**:NEXT_STEPS「Current Priority」#15 维护口径:删除契约必须保持
  `POST /documents/delete` 与 source_uri-first;全链清理 = registry +
  解析产物 + 单文档检索文件 + 合并索引;task id 与 registry id 非安全
  1:1 映射。
- **内容**:新守卫测试文件:①source_uri 优先解析(提供了不可靠 task id
  时以 source_uri 为准);②全链四类产物在夹具演练后均被清理;
  ③清理后重建索引仍可查询余量;④伪造 task id↔registry 误配对被拒绝。
  若基线即红,允许在 app.py 做最小修复(保持既有测试零新增失败)。
- **验收标准(机器可判)**:新测试全绿;本地夹具演练,不触碰真实
  data/ 文件;`.venv/bin/python -m unittest
  services/api-query/tests/test_document_delete_chain.py` 全绿。
- **难度**:中;**风险**:high(删除链做错=真实数据丢失;守卫本身是
  防护,但修复动作触及删除路径)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`services/api-query/tests/test_document_delete_chain.py`(新)、
  `services/api-query/tests/fixtures/delete_chain_*/**`(新)、
  `services/api-query/src/api_query/app.py`(仅当测试先红的最小修复)。
- **依赖与三臂可执行性**:无依赖;本地合成夹具,不触真实数据;
  **独立样本**。

#### PT-22 Schema 守卫结构漂移覆盖扩展(双引擎)

- **来源**:NEXT_STEPS 2026-10-23 第十三/十四批「当前下一步(严格顺序)」
  第 1 条:继续只用合成数据核对 Schema 守卫与实际 Schema 的嵌套约束
  (required / additionalProperties / items+ref 漂移),只修复有测试
  证据的缺口。
- **内容**:为剩余契约文件补齐三类漂移变异的合成候选:每类变异先证
  守卫(或 Ajv)漏报(先红),再补守卫使其报警(后绿);Python 守卫
  (`scripts/contract_draft_validation.py`)与客户端 Ajv
  (`apps/client-web/tests/contract-schema.test.mjs`)双侧覆盖。
- **验收标准(机器可判)**:三类变异 × 至少一个未覆盖契约文件的合成
  夹具,守卫全部拒绝;`.venv/bin/python -m unittest
  scripts/tests/test_contract_draft_validation.py` 全绿;
  `node --test tests/contract-schema.test.mjs`(apps/client-web)全绿;
  契约 JSON 本体仅在先红证据下允许最小修订。
- **难度**:高;**风险**:low(守卫只增,不改业务语义)。
- **预算**:max_tokens 450,000 / max_cost ¥18 / max_wall_ms 7,200,000 /
  max_attempts 3。
- **允许修改路径**:`scripts/contract_draft_validation.py`、
  `scripts/tests/test_contract_draft_validation.py`、
  `docs/contracts/*drift*.synthetic*.json`(新)、
  `docs/contracts/*.json`(仅先红证据下的最小修订)、
  `apps/client-web/tests/contract-schema.test.mjs`。
- **依赖与三臂可执行性**:无任务间依赖;与 PT-24 共享守卫文件属已知
  受控重叠(见 §6);合成夹具可复现;**独立样本**。

#### PT-24 来源元数据时间/类型边界合成扩展

- **来源**:NEXT_STEPS 2026-10-23 第十二批「当前下一步(严格顺序)」
  第 1 条:继续只用合成数据覆盖缺失/错误类型、时间戳格式和边界、
  catalog_version 证据一致性及来源版本变化。
- **内容**:新测试文件 + 合成夹具:naive 与带时区时间戳边界、
  source_system/source_record_id/source_version 的数字/布尔/数组/空串
  类型拒绝、catalog_version 漂移矩阵、source_version 跨记录比较保持
  BLOCKED 语义(不擅自设定政策)。
- **验收标准(机器可判)**:新边界夹具全绿;`.venv/bin/python -m
  unittest scripts/tests/test_contract_draft_validation_time_boundary.py`
  全绿;既有契约守卫与客户端契约测试零新增失败。
- **难度**:中;**风险**:low(测试强化,不改政策)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:
  `scripts/tests/test_contract_draft_validation_time_boundary.py`(新)、
  `docs/contracts/*time-boundary*.synthetic*.json`(新)、
  `scripts/contract_draft_validation.py`(仅当边界用例先红)。
- **依赖与三臂可执行性**:无任务间依赖;与 PT-22 的受控重叠见 §6;
  **独立样本**。

### B. 检索与证据质量

#### PT-03 持久化实体索引 v0

- **来源**:NEXT_STEPS「Current Priority」#10(exact-entity 检索基础:
  "next build a persisted entity index and add real failure cases")。
- **内容**:从 chunk 元数据构建持久化实体索引 v0,实体族限定
  DTC/端子 ID/连接器 ID/保险丝 ID/继电器 ID/搭铁点(既有 extractor 已
  记录的家族子集);构建确定性(两次构建哈希一致);提供按实体查询
  返回精确 chunk 的只读接口;不改变默认搜索行为。
- **验收标准(机器可判)**:新测试:确定性(哈希一致)、按实体查询
  命中精确 chunk id 集、无实体时返回空而不回退模糊匹配;既有检索器
  套件(`packages/retriever/tests/test_local_retriever.py`)零新增失败。
  命令:`.venv/bin/python -m unittest packages/retriever/tests/`。
- **难度**:高;**风险**:high(核心检索路径,实现错误会污染后续检索
  质量基线)。
- **预算**:max_tokens 450,000 / max_cost ¥18 / max_wall_ms 7,200,000 /
  max_attempts 3。
- **允许修改路径**:`packages/retriever/retriever/entity_index.py`(新)、
  `packages/retriever/tests/test_entity_index.py`(新)、
  `scripts/build_entity_index.py`(新)、
  `packages/retriever/retriever/local_retriever.py`(仅新增只读查询入口,
  不得改默认 search 行为)。
- **依赖与三臂可执行性**:无依赖;输入为任务内合成 chunk 夹具(复用
  既有实体元数据字段规范);**独立样本**。

#### PT-04 core-entity 门禁 web 验收用例自动化

- **来源**:NEXT_STEPS「Current Priority」#13(2026-06-08 验证注记:
  下一优先级 = browser-visible benchmark proof on the locked MVP loop)。
- **内容**:在已跟踪的 web 验收用例文件追加 core-entity 门禁可见性
  用例:起动型铁电池 / CAN通信 / 高压互锁 / ECU端子图 在 web 结果中
  表现为 `insufficient_evidence`+澄清或精确证据,弱匹配不出现在
  mechanic 可见面;臂内以 `--api-base` 注入端口运行本地回环。
- **验收标准(机器可判)**:`scripts/run_web_acceptance_cases.py --api-base
  http://127.0.0.1:<臂内端口>` 退出码 0 且含 4 条新用例;新用例写入
  `data/benchmark/web_repair_acceptance_cases.jsonl`(已跟踪文件追加);
  不修改检索器与门禁逻辑。
- **难度**:中;**风险**:medium(验收面直接对 mechanic 可见;用例写错
  会造成验收假阳性)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`data/benchmark/web_repair_acceptance_cases.jsonl`、
  `scripts/run_web_acceptance_cases.py`(如需用例类型支持,只增不改)。
- **依赖与三臂可执行性**:无依赖;输入为已跟踪用例文件 + 仓库内本地
  数据集(见 §6 端口与数据集前提);**独立样本**(回环端口按臂注入)。

#### PT-19 检索 trace 增加实体门禁决策字段

- **来源**:维护项(`packages/observability` 既有 trace 能力 +
  NEXT_STEPS #13 门禁的失败取证需求推导)。
- **内容**:`retrieval_trace.py` 增加 core-entity 门禁决策字段
  (gate_hits/gate_blocked/触发实体族),支持失败用例事后归因;
  retriever 仅当 trace 用例先红才允许最小改动(登记受控重叠)。
- **验收标准(机器可判)**:trace 输出含新字段且类型有测试;
  `.venv/bin/python -m unittest packages/observability/tests/test_retrieval_trace.py`
  全绿;检索器既有套件零新增失败。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`packages/observability/observability/retrieval_trace.py`、
  `packages/observability/tests/test_retrieval_trace.py`、
  `packages/retriever/retriever/local_retriever.py`(仅当先红)。
- **依赖与三臂可执行性**:无依赖;合成 trace 夹具;**独立样本**。

### C. 技术卡与 API 行为

#### PT-05 技术卡五状态诚实性回归加固

- **来源**:NEXT_STEPS「Dynamic Technical Card Next Steps (2026-10-09)」#4
  (any new failure cause must map to restricted/error, never to missing)。
- **内容**:新回归测试文件固化映射矩阵:索引缺失/不可读 → error(HTTP 500,
  不得伪报 missing);索引损坏恢复无需重启;OSS 授权失败 → restricted;
  无匹配 → missing;严格车型 scope 不放宽(保持 2026-10-18 批次不变量)。
  若基线即红,允许 app.py 最小修复。
- **验收标准(机器可判)**:新测试全绿;`.venv/bin/python -m unittest
  services/api-query/tests/test_technical_card_failure_semantics.py` 全绿;
  既有 api-query 套件零新增失败。
- **难度**:低;**风险**:medium(诚实性是技术卡核心不变量;修复动作
  触及失败映射路径)。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:
  `services/api-query/tests/test_technical_card_failure_semantics.py`(新)、
  `services/api-query/src/api_query/app.py`(仅当先红的最小修复)。
- **依赖与三臂可执行性**:无依赖;夹具合成;**独立样本**。

#### PT-06 技术卡材料单元类型卡节

- **来源**:NEXT_STEPS「Dynamic Technical Card Next Steps (2026-10-09)」#3
  (Optional: surface material-unit type as a card section)。
- **内容**:技术卡新增可选"材料单元类型"节:tree material mapping 已在
  evidence items 返回单元摘要,卡节按五态语义呈现(有类型 → ready;
  无 → missing,不虚构);客户端 `/card` 视图同步渲染。
- **验收标准(机器可判)**:`services/api-query/tests/test_technical_card.py`
  新增用例全绿(含 missing 态);`apps/client-web` 下
  `node --test tests/technical-card.test.mjs` 全绿(新增渲染节点断言);
  既有双端套件零新增失败。
- **难度**:中;**风险**:low(增量可选节,诚实五态受 PT-05 类测试约束)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`services/api-query/src/api_query/app.py`、
  `services/api-query/tests/test_technical_card.py`、
  `apps/client-web/src/views/TechnicalCardView.vue`、
  `apps/client-web/tests/technical-card.test.mjs`。
- **依赖与三臂可执行性**:无依赖;合成夹具;与 PT-05/PT-18 共享
  app.py 属已知受控重叠(§6);**独立样本**。

#### PT-07 originals-ready 证据缺口诚实性守卫

- **来源**:NEXT_STEPS「Dynamic Technical Card Next Steps (2026-10-09)」#2
  的非摄取部分(AION V 卡保持 evidence-missing/originals-ready by
  design;摄取决策本身被排除,见 §1.3)。
- **内容**:合成 registry 夹具(以 AION V 结构为模板):仅有原始件就绪、
  无解析文本时,卡节必须为 missing 且 originals_ready 计数正确;测试内
  断言零云子进程(沿用 2026-10-18 隔离口径)。
- **验收标准(机器可判)**:新集成测试全绿;`.venv/bin/python -m unittest
  services/api-query/tests/test_originals_ready_gap.py` 全绿;测试运行
  期无真实云调用(测试内 mock 断言)。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:
  `services/api-query/tests/test_originals_ready_gap.py`(新)、
  `services/api-query/tests/fixtures/originals_ready_*.json`(新)、
  `services/api-query/src/api_query/app.py`(仅当先红的最小修复)。
- **依赖与三臂可执行性**:无依赖;全合成夹具,不依赖本地未跟踪数据;
  **独立样本**。

#### PT-10 /mini/query 响应瘦身

- **来源**:NEXT_STEPS「Current Priority」#5(内部 material-unit id 与
  OSS page-image 路径应隐藏/折叠)+「Current Aliyun mobile-web test
  priority」result-shape slimming。
- **内容**:收紧 `_mini_query_response`/`_mini_evidence_item`:mini 响应
  不含内部单元 id、OSS 内部路径等字段;保留页码、来源/手册标题、证据
  原文与页面预览可用性;`apps/wechat-mini-repair` 展示层同步。
- **验收标准(机器可判)**:新测试文件断言响应键集合(禁含/必含清单);
  `.venv/bin/python -m unittest
  services/api-query/tests/test_mini_response_shape.py` 全绿;既有
  api-query 套件零新增失败。
- **难度**:中;**风险**:medium(公开 API 形状变更,需兼容既有 mini
  端消费)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`services/api-query/src/api_query/app.py`(仅
  `_mini_*` 函数族)、`services/api-query/tests/test_mini_response_shape.py`(新)、
  `apps/wechat-mini-repair/**`。
- **依赖与三臂可执行性**:无依赖;合成响应夹具;**独立样本**。

#### PT-18 查询路径 mtime 键控缓存扩展

- **来源**:NEXT_STEPS「Client UI And Tenant Design Next Steps (2026-10-07)」
  P1 remaining #2(技术卡路径已落地 ~0.4s→warm 缓存,查询路径待扩展)。
- **内容**:将既有 mtime 键控目录/upload-schema 缓存模式推广到通用查询
  路径:同 mtime 二次查询不重载;mtime 变化即重载;不缓存查询结果本身。
- **验收标准(机器可判)**:`services/api-query/tests/test_catalog_cache.py`
  扩展用例全绿(命中/失效/多文件);既有 api-query 套件零新增失败;
  不引入新依赖。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`services/api-query/src/api_query/app.py`、
  `services/api-query/tests/test_catalog_cache.py`。
- **依赖与三臂可执行性**:无依赖;与 PT-05/PT-06/PT-10 共享 app.py 属
  已知受控重叠(§6);**独立样本**。

#### PT-21 查询意图建议不篡改用户过滤器(集成测试)

- **来源**:NEXT_STEPS「Current Priority」#6(query intent suggests
  filters without silently changing user filters;browser proof 中的
  车型建议 + 材料单元证据,本任务以服务端集成测试固化为可复现判据)。
- **内容**:集成测试:带意图信号的查询响应中建议只出现在 suggestions
  字段;用户过滤器对象在请求处理前后不变;车型建议与材料单元证据
  共存的响应形状稳定。
- **验收标准(机器可判)**:新测试全绿;`.venv/bin/python -m unittest
  services/api-query/tests/test_query_intent_suggestions.py` 全绿;
  `config/catalog/query_intent.schema.json` 不修改。
- **难度**:中;**风险**:low(测试为主;如需实现修复仅限建议装配点)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:
  `services/api-query/tests/test_query_intent_suggestions.py`(新)、
  `services/api-query/src/api_query/app.py`(仅当先红的最小修复)。
- **依赖与三臂可执行性**:无依赖;合成请求夹具;**独立样本**。

#### PT-12 解析任务进度/状态反馈(多模块)

- **来源**:NEXT_STEPS「Current Priority」#16(AION Y 批次教训:若继续
  MVP 内解析工作,优先 progress/status UX 与操作者反馈)。
- **内容**:解析任务阶段化状态面:queued/parsing/done/failed 四态字段
  贯通摄取处理端与查询服务状态端点,前端任务卡显示状态;全程 mock 云,
  不触发真实云调用(沿用 2026-10-18 隔离口径)。
- **验收标准(机器可判)**:单测覆盖四态与字段完整性(mock);
  `.venv/bin/python -m unittest services/api-query/tests/test_parse_task_status.py
  services/fc-oss-ingest/tests/test_handler.py` 零新增失败且新增用例全绿;
  `apps/client-web` 任务卡状态渲染测试全绿。
- **难度**:高(跨 fc-oss-ingest / api-query / client-web 三模块);
  **风险**:medium(只增状态面,不动解析语义)。
- **预算**:max_tokens 450,000 / max_cost ¥18 / max_wall_ms 7,200,000 /
  max_attempts 3。
- **允许修改路径**:`services/fc-oss-ingest/**`、
  `services/api-query/src/api_query/app.py`、
  `services/api-query/tests/test_parse_task_status.py`(新)、
  `apps/client-web/src/**`、`apps/client-web/tests/*.test.mjs`(新增文件)。
- **依赖与三臂可执行性**:无依赖;mock 云边界;app.py 多点受控重叠
  见 §6;**独立样本**。

### D. 客户端 Web

#### PT-08 PWA Service Worker(shell 缓存,API/manual 动态)

- **来源**:NEXT_STEPS「Client UI And Tenant Design Next Steps (2026-10-07)」
  P1 remaining #1(PWA service worker:cache shell only;API/manual
  routes stay dynamic)。
- **内容**:手写 service worker(禁止新增 npm 依赖):precache 仅 shell
  静态资源;`/kb/api`、manual、query 路由一律 bypass;版本化缓存名 +
  activate 清理旧缓存;`src/main.js` 注册。
- **验收标准(机器可判)**:新测试 `node --test
  apps/client-web/tests/pwa-service-worker.test.mjs` 全绿:precache 清单
  断言(不含 API/manual 路由)、缓存版本策略、bypass 规则;
  `npm run build`(vite)通过;既有客户端测试零新增失败。
- **难度**:中;**风险**:medium(公开回路曾因前端缓存事故阻塞;
  2026-05-28 记录)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`apps/client-web/public/sw.js`(新)、
  `apps/client-web/src/main.js`、`apps/client-web/index.html`、
  `apps/client-web/tests/pwa-service-worker.test.mjs`(新)。
- **依赖与三臂可执行性**:无依赖;构建与测试臂内本地执行;**独立样本**。

#### PT-09 品牌字母索引浏览 + drill order

- **来源**:NEXT_STEPS「Full-Market Catalog Follow-Ups (2026-10-07)」#5
  (brand.initial 已在 full seed;drill_config 已支持)。
- **内容**:目录面板新增品牌字母索引分组与按 `drill_config` 的钻取顺序;
  缺 `initial` 的品牌归入 `#` 组不崩溃。
- **验收标准(机器可判)**:新组件测试 `node --test
  apps/client-web/tests/catalog-letter-index.test.mjs` 全绿;既有客户端
  套件零新增失败;不修改目录数据文件。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`apps/client-web/src/views/BrandsView.vue`、
  `apps/client-web/src/views/SeriesView.vue`、
  `apps/client-web/src/components/**`、
  `apps/client-web/tests/catalog-letter-index.test.mjs`(新)。
- **依赖与三臂可执行性**:无依赖;种子已跟踪;**独立样本**。

### E. 解析链(离线部分)

#### PT-11 燃油车 taxonomy 推断扩展

- **来源**:NEXT_STEPS「Full-Market Catalog Follow-Ups (2026-10-07)」#2
  (extend parser taxonomy inference beyond NEV, or explicitly rely on
  upload-form fields; decide explicitly)。
- **内容**:扩展 `infra/aliyun/cloud_parse_worker.py` 的
  `_taxonomy_metadata`:新增燃油 taxonomy 词汇文件(NEV 文件禁改);
  燃油类型/ICE 字段 → taxonomy 元数据;字段缺失 → 显式 unresolved,
  不得猜测;upload-form 字段优先级策略以显式决策记录写入产出说明。
- **验收标准(机器可判)**:`infra/aliyun/tests/test_cloud_parse_worker.py`
  新增用例全绿(燃油映射、unresolved、NEV 行为零变化);NEV 既有用例
  零新增失败;决策记录文件存在且含两种方案的取舍结论。
- **难度**:中;**风险**:medium(解析元数据影响目录归属与检索过滤)。
- **预算**:max_tokens 200,000 / max_cost ¥8 / max_wall_ms 3,600,000 /
  max_attempts 3。
- **允许修改路径**:`infra/aliyun/cloud_parse_worker.py`、
  `infra/aliyun/tests/test_cloud_parse_worker.py`、
  `config/taxonomy/fuel*.json`(新)、
  `infra/aliyun/TAXONOMY_FUEL_DECISION.md`(新,决策记录)。
- **依赖与三臂可执行性**:无依赖;合成解析输出夹具;**独立样本**。

### F. 文档与金标准

#### PT-20 端到端数据流 Mermaid 图

- **来源**:NEXT_STEPS「Current Priority」#9 + WSL 段 onboarding 改进
  (add a Mermaid data-flow diagram: web upload → ingest → parse →
  chunk → sync/search → query/evidence)。
- **内容**:`docs/project-system/` 下新增数据流总览文档,含一张覆盖
  六环节的 Mermaid 图。
- **验收标准(人工金标准)**:评审人按三条判据判定:①六环节与既有
  `docs/project-system/README.md`、AGENTS.md 架构方向一致,无虚构组件;
  ②Mermaid 实际渲染通过(评审时渲染核对);③关键产物/存储位置名称与
  仓库一致。机器辅助项:markdown 含 mermaid 代码块;
  `check_manual_links.py` 类链接检查零新增失败。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`docs/project-system/data-flow-overview.md`(新)。
- **依赖与三臂可执行性**:无依赖;输入为已跟踪文档;**独立样本**。

#### PT-23 语义 vs 结构边界复核记录(第十四批收尾)

- **来源**:NEXT_STEPS 2026-10-23 第十四批「当前下一步(严格顺序)」
  第 1–2 条(复核离线矩阵、候选检查器说明和调用边界;不把
  `candidate_identity_complete` 解释为完整契约验证结果)。
- **内容**:产出复核记录:逐条核对 `assess_vehicle_context`
  (`scripts/contract_draft_validation.py`)候选语义规则与 JSON Schema
  关键字的对应/不对应关系;明确两层诊断不合并的调用边界;列出剩余
  未覆盖面清单(不实现)。
- **验收标准(人工金标准)**:评审人按三条判据判定:①每条规则给出
  代码行引用与 Schema 关键字对应关系;②文档明确声明语义通过≠结构通过
  且与函数行为一致;③未覆盖面清单完整覆盖第 1–2 条要求。机器辅助项:
  两套既有契约套件零新增失败。
- **难度**:低;**风险**:low。
- **预算**:max_tokens 80,000 / max_cost ¥3 / max_wall_ms 1,800,000 /
  max_attempts 2。
- **允许修改路径**:`docs/contracts/semantic-vs-structure-review-*.md`(新)。
- **依赖与三臂可执行性**:无依赖;纯只读分析 + 新记录文件;**独立样本**。

---

## 4. 分层统计(草案口径)

### 4.1 难度分布

| 难度 | 数量 | 任务 |
|------|------|------|
| 高 | 3 | PT-03、PT-12、PT-22 |
| 中 | 11 | PT-01、PT-02、PT-04、PT-06、PT-08、PT-10、PT-11、PT-13、PT-17、PT-21、PT-24 |
| 低 | 10 | PT-05、PT-07、PT-09、PT-14、PT-15、PT-16、PT-18、PT-19、PT-20、PT-23 |

### 4.2 风险分布

| 风险 | 数量 | 任务 |
|------|------|------|
| high | 2 | PT-03(核心检索链)、PT-17(删除链) |
| medium | 6 | PT-04、PT-05、PT-08、PT-10、PT-11、PT-12 |
| low | 16 | 其余 16 项 |

分层配额说明:「高风险 ≥2、中风险 ≥6」是 T3 任务书(开工提示词)的
自设目标,**不是**架构 §12 或路线图 §10.2 的要求——两处原文仅要求
"覆盖不同难度和风险类别"并逐任务冻结分层字段,未设具体数字。本清单
达到配额(high =2、medium =6,PT-01 撤换后口径),配额已于 2026-10-25
经业务负责人直授预裁追认为冻结口径(R1,见
`fleet-dec003-prerulings-2026-10-25.md`;DEC-003 冻结时随任务确认)。
比例理由:本仓高危面集中在检索核心链与删除链,守卫类任务只能"触及"
不能"扩散",故 high 取配额下限 2;medium 覆盖公开 API 形状、验收面、
失败语义与解析元数据四个真实回归面。

### 4.3 难度 × 风险矩阵

| | low | medium | high |
|------|-----|--------|------|
| **高** | PT-22 | PT-12 | PT-03 |
| **中** | PT-01、PT-02、PT-06、PT-13、PT-21、PT-24 | PT-04、PT-08、PT-10、PT-11 | PT-17 |
| **低** | PT-07、PT-09、PT-14、PT-15、PT-16、PT-18、PT-19、PT-20、PT-23 | PT-05 | — |

低难度 × 高风险组合为空,理由与影响见 §6 开放问题 3(**已裁定接受
为空,预裁 R1,2026-10-25**)。

### 4.4 来源类型与预算档

| 口径 | 分布 |
|------|------|
| 来源类型 | NEXT_STEPS 条目 18 项;维护项推导 6 项(PT-13/14/15/16/17/19,资格已确认——预裁 R2,2026-10-25) |
| 预算档 | 低档 ×10、中档 ×11、高档 ×3(§2.1;PT-01 撤换后口径) |
| 样本资格 | 24/24 均按独立样本设计(同 base_commit + 合成夹具可复现);无任务间依赖 |
| 验收类型 | 机器可判 22 项;人工金标准 2 项(PT-20、PT-23,均附机器辅助项) |

---

## 5. 与 S4 运行约定的衔接(冻结时确认)

1. **执行顺序随机化、评审盲化、产物只进隔离分支**——沿用路线图 §10.3,
   本清单不设执行顺序;
2. **输入包**:三臂"同输入"要求把任务输入显式化。本清单 24 任务的输入
   均限定为 base_commit 已跟踪文件;但仓库存在未跟踪的本地资产
   (基准夹具、`data/failure-cases/`、本地检索数据集),冻结时须决定:
   纳入跟踪,或写入 S2 输入包清单;
3. **端口与回环**:PT-04 需臂内本地回环,端口经 `--api-base` 注入;
   臂间端口分配规则须在 S2 调度配置中冻结;
4. **失败定义**:超预算/超时限/未满足验收/越出允许路径/修改禁改文件
   (含 `docs/design/**` 舰队文件、`packages/fleet_control/`、登记表
   §3 禁入区)均计失败。

---

## 6. 开放问题(业务负责人 S2 冻结前须裁决)

1. **维护项任务资格**:**已裁定(2026-10-25 预裁 R2)——确认 6 项
   (PT-13/14/15/16/17/19)任务资格,24 任务满编维持**。原文:6/24
   任务由维护纪律推导而非 NEXT_STEPS 显式待办,是否承认其任务资格
   需业务负责人确认;不确认则清单缺口 6 项,需补充来源。
2. **基准资产未跟踪**:`scripts/tests/fixtures/retrieval_benchmark.jsonl`
   与 `data/failure-cases/` 当前未被 git 跟踪,三臂"同 base_commit 可
   复现"对依赖它们的任务(含被排除的 0/6 修复)不成立;冻结时须裁决
   入库或输入包方案。
3. **低难 × 高风险组合为空**:**已裁定(2026-10-25 预裁 R1)——接受
   为空,不为凑矩阵补任务或降低风险定级门槛**。原文理由——本仓低难度
   任务均设计为纯增量测试/脚本/文档,不触及高危爆炸半径。
4. **预算价格基准**:max_cost 为 D 态占位;DEC-003 冻结时须按当时模型
   价目表确认折算口径(三臂同模型配置,价表取一致版本)。
5. **燃油 taxonomy 方案未决**:NEXT_STEPS 对"扩展推断 vs 仅依赖
   upload-form 字段"要求显式决策;PT-11 把决策记录作为交付之一,
   但方案方向宜在冻结前由业务负责人倾斜定性,避免三臂各自决策漂移。
6. **受控文件重叠**:PT-05/06/10/12/18/21 共享
   `services/api-query/src/api_query/app.py`,PT-22/PT-24 共享契约守卫
   文件。三臂各自独立执行时无碍;若试点同时度量"任务间合并冲突率",
   这些重叠是已知来源,冻结时可选择接受或拆分文件归属。
7. **本地回环数据集**:PT-04 的验收运行依赖查询服务可加载的本地数据集
   (仓库内未跟踪资产);若输入包不含该数据集,PT-04 降级为条件样本
   并从独立样本统计中剔除。
8. **验收数字口径**:本清单以"既有套件零新增失败"表述回归判据,未冻结
   具体通过数;冻结时如需绝对数(如 103/103),须以冻结日实测为准。
9. **与 T5 业务轨的并行交叠**:**已裁定(2026-10-25 预裁 R3)——
   PT-01 无条件撤换(不以 T5 交付物合入 base_commit 为条件,T5 已
   交付同内容即不重复计样);替换任务「来源登记前置校验门禁」(中/
   low)已生效,分层统计已同步**。原文:登记表 §6 显示 T5 业务开发
   会话已认领"来源权威元数据契约草案 + 离线校验"(2026-10-25),与
   PT-01 内容对应,若先于 S2 冻结落地进入 base_commit 应撤换。

---

## 7. 草案状态与后续

- 本文件为 **D 态草案**:任务内容、分层与预算均为建议值;
- 冻结动作(DEC-003):业务负责人在 S2 关口前逐任务确认六字段并标注
  冻结;本轨不执行冻结;
- 冻结后本文件的建议值即成为 S4 三臂的唯一任务输入;冻结前对本文件的
  修订走登记表 §0 规则(T3 所有权期内由本轨修订,释放后仅 T0/业务
  负责人可改);
- T3 轨产出去向:本文件 + 登记表 §6 released 记录;不提交、不推送。
