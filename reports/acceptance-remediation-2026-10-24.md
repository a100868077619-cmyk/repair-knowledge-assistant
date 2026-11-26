# 独立验收整改记录：RC7、舰队事件存储与动态维修技术卡

日期：2026-10-24  
仓库：`/home/hj/projects/repair-knowledge-assistant`  
分支：`main`  
基线 HEAD：`8bb95e60f02bcdc217beb335855826db315ee35e`  
状态：整改已写入当前工作区；**未提交、未推送、未部署**。

## 1. 本轮修改

### 1.1 RC7 契约文档

- 修复补偿规则、checkpoint 重放伪代码、幂等终事件校验的粘连/缩进问题。
- Span、Event、Checkpoint 三个固定哈希向量独立复算均与文档声明一致。
- 4 个 JSON 代码块均可解析；3 个 JSON Schema 通过 Ajv 2020-12 编译；4 项 ToolRegistrySnapshot 注册表通过 Schema 校验。
- 路线图新增 §34，记录本轮整改和仍未闭合的范围。

### 1.2 动态维修技术卡来源访问

- 正常 `/technical-card` 不再直接调用旧的未授权卡片组装逻辑；该路径必须通过 `TECHNICAL_CARD_INTERNAL_TOKEN`，并委托 `_technical_card_authorized_content_payload` 执行候选版本、来源 allowlist 和授权内容检查。
- 新增 `/technical-card/demo`，仅用于明确标注的本机演示；默认关闭，必须通过 `--local-demo` 或显式设置 `TECHNICAL_CARD_DEMO_MODE=1` 启用，并且客户端和服务端绑定地址都必须是回环 IP。
- 原件、页图、手册/文档读取、chunk 阅读、raw-doc 查询及通用 query 路由在本机演示未显式启用时返回 fail-closed 错误。
- `server.py --local-demo` 拒绝 `0.0.0.0` 等非回环绑定；前端改用 `/technical-card/demo` 并显示未完成中台逐来源授权的警告。
- 本机演示启动示例：`.venv/bin/python services/api-query/src/api_query/server.py --host 127.0.0.1 --port 8080 --local-demo`。不要把本机演示端口暴露到公网或反向代理。
- 新增回归覆盖：未配置/错误内部令牌、正常技术卡路径委托授权内容闸门、候选版本过期、候选集不完整、空 allowlist、不完整来源候选、直接源内容路由默认关闭和非回环演示拒绝。

**资料权利状态仍为 BLOCKED / `not_recorded`。** 本轮没有真实合同、授权清单或供应商批准记录，因此没有把任何资料标记为已获得生产使用权。

### 1.3 多智能体舰队：真实可运行的最小事件存储切片

新增：

- `packages/fleet_control/fleet_control/event_store.py`
- `packages/fleet_control/fleet_control/__init__.py`
- `packages/fleet_control/tests/test_event_store.py`

此切片使用本地 SQLite，支持：

- 与 RC7 Task 字段约束相符的 Task 快照子集验证；
- append-only 事件行与数据库触发器；
- 显式状态迁移 allowlist 和乐观版本冲突拒绝；
- 幂等键同 digest 重放、不同 digest 冲突拒绝；
- 完整事件元数据哈希链校验和事件派生对象投影一致性检查；
- trace span 的 UUID、哈希链和序号唯一性校验；
- 两个并发同版本迁移中仅允许一个成功。

**这不是完整 RC7/C-10 运行时。** 该切片只支持 Task 对象和少量事件类型；Effect/outbox 派发、checkpoint 重放、完整多事件 operation 分组、审批/冻结/补偿控制面、沙箱、合并队列等均未实现。当前 11 条可执行测试也不等于 C-15 的完整 28 条负向测试矩阵；不得据此宣告舰队开发完成或批准 S1/S2。

### 1.4 检索基准契约与候选清单（2026-10-24）

- 新建 `scripts/tests/fixtures/retrieval_benchmark.jsonl`，保存 6 个检索场景的查询和验收期望；它位于非忽略目录，但当前仍未跟踪/暂存，因此尚未进入 Git 历史。该清单只保存查询/期望元数据，不包含维修手册内容。
- runner 在当前工作区默认读取新建的候选清单；旧 `data/benchmark/retrieval_benchmark.jsonl` 仍在被忽略的本地目录中，未强制添加或修改。新清单尚未纳入 Git 历史。
- 按真值政策明确优先级方向：1 最强、5 最弱。将错误且方向含混的 `source_priority_min` 替换为 `max_source_priority`，缺失/无效优先级失败，旧字段显式拒绝。
- 专用 DTC 来源期望改为 `b48-fault-codes`，依据仅为本地归一化文档的来源标识；不将它解释为 OEM 认证或生产授权。
- 将依赖被忽略本地语料的端到端验收移至 `scripts/acceptance/test_retrieval_benchmark_acceptance.py`；`scripts/tests` 只保留可复现的单元/清单校验，独立 acceptance gate 继续实际运行。
- 新增 `test_fault_code_document_beats_fault_code_fragment_in_general_manual`：修改前稳定复现 smoke 片段排名第一，修改后专用 DTC 文档排名第一。该改动仅提高检索意图相关性，不代表来源权威或授权。

## 2. 实际执行的验证

| 验证命令/操作 | 结果 |
|---|---|
| `.venv/bin/python -m unittest discover -s services/api-query/tests -v` | **178/178 通过** |
| `.venv/bin/python -m unittest discover -s packages/fleet_control/tests -p 'test_*.py' -v` | **11/11 通过** |
| `cd apps/client-web && npm test` | **21/21 通过** |
| `cd apps/client-web && npm run build` | 通过，Vite 构建 44 个模块 |
| `.venv/bin/python -m unittest discover -s scripts/tests -v` | **78/78 通过** |
| `.venv/bin/python -m unittest discover -s packages/retriever/tests -p 'test_local_retriever.py' -v` | **24/24 通过** |
| `.venv/bin/python -m unittest discover -s scripts/acceptance -p 'test_retrieval_benchmark_acceptance.py' -v` | **1/1 acceptance test 失败；基准 0/6，继续 BLOCKED** |
| `.venv/bin/python -m py_compile services/api-query/src/api_query/app.py services/api-query/src/api_query/server.py packages/fleet_control/fleet_control/event_store.py packages/fleet_control/tests/test_event_store.py packages/retriever/retriever/local_retriever.py packages/retriever/tests/test_local_retriever.py scripts/run_retrieval_benchmark.py scripts/tests/test_retrieval_benchmark.py scripts/acceptance/test_retrieval_benchmark_acceptance.py` | 通过 |
| `git diff --check` | 通过 |
| RC7 JSON/Schema/注册表校验 | 4 个 JSON 块解析通过；3 个 Schema 编译通过；4 项工具注册表校验通过 |
| RC7 固定向量 | Span/Event/Checkpoint 三个 SHA-256 向量复算一致 |
| `server.py --local-demo --host 0.0.0.0 --port 0` | 按预期在启动前拒绝非回环绑定 |

测试没有连接生产服务、真实 OSS、真实 AI、支付或通知服务，也没有修改生产数据。

## 3. 检索基准当前状态：候选清单已创建，质量验收仍 BLOCKED

默认执行命令：`.venv/bin/python scripts/run_retrieval_benchmark.py`。runner 现在默认读取 `scripts/tests/fixtures/retrieval_benchmark.jsonl`。该文件位于非忽略路径，但仍未跟踪/暂存，尚未进入 Git 历史；被 `.gitignore` 排除的旧本地 `data/benchmark/retrieval_benchmark.jsonl` 未被强制加入版本控制，也未被修改。

来源优先级语义已按 `docs/retrieval-truth-policy.md` 对齐：数值 1 最强、5 最弱，因此使用 `max_source_priority` 表示允许的最弱等级；缺失优先级失败，旧字段 `source_priority_min` 显式拒绝，避免旧语义被静默忽略或反向解释。

当前本地 chunk 语料的基准结果为 **0/6 通过**：

- `bmw_b48_oil_capacity_2020`：结果片段包含预期内容，但缺少 `source_priority`，以 `source_priority_missing_or_invalid` 失败。当前归一化文档和 chunk 没有 `source_type` / `source_priority`，不能仅凭路径或文本内容将其标为 OEM。
- 权威来源登记核查：`data/registry/document_registry.jsonl` 有 67 条记录，但没有 `source_type`、`source_priority`、`rights_status` 或 `license_status` 字段；307 条 `data/raw-docs/index.jsonl` 也没有这些字段。两份索引均没有匹配本地 BMW demo 资料的来源标识，因此目前没有可据以赋予来源等级的权威记录。唯一 `manual_verified` 登记项是另一份比亚迪 EPB 资料，不能用于证明 BMW demo 来源。
- `bmw_b48_fault_code_p0171`：增加检索意图一致性 bonus 后，排名第一已改为专用 `b48-fault-codes` chunk（分数 16.6966，高于 smoke 片段 16.542）；但仍以 `source_priority_missing_or_invalid` 失败，因为两份来源均没有可追溯的优先级记录。该期望是检索来源标识，不代表来源已被认证为 OEM 或获得生产授权。
- `electrical_fuse_reference_f10`、`electrical_connector_reference_epbc1`、`electrical_relay_reference_r1`、`electrical_ground_point_g104`：当前排名第一的结果分别未满足 F10、EPB-C1、R1、G104 的精确实体要求；本地语料没有足以支持这些目标引用的已确认、可追溯车辆专属资料。

已新增 `scripts/tests/fixtures/README.md`，说明基准清单的用途、优先级数值方向和资料权利边界。清单、README 和独立 acceptance 测试当前均为未跟踪文件；本轮未执行 `git add`/commit/push。普通单元测试 `scripts/tests` 为 78/78，检索器为 24/24；独立检索 acceptance 仍为 0/6，质量验收继续 **BLOCKED**。没有为现有 chunk 补写未经证实的来源优先级，没有伪造电路资料，也没有放宽断言。

## 4. 剩余验收阻塞

1. C-15 的完整 28 条负向测试尚未实现和执行；本轮事件存储只是最小垂直切片。
2. Effect/outbox、checkpoint、审批/冻结/补偿、沙箱、合并队列及完整原子重放尚未实现，不能进行完整舰队运行时验收。
3. 检索基准候选清单已创建但尚未纳入 Git 历史，DTC 检索排序已修复；本地验收仍为 0/6。主要阻塞是来源登记中没有可追溯 `source_type`/`source_priority` 及权利依据，以及缺少 F10/EPB-C1/R1/G104 的授权、车型适用性明确的真实电路资料。
4. 真实供应商合同、资料授权依据、许可范围和地区处理记录尚未提供；权利门禁不得解除。
5. 独立外部交叉评审、用户对 RC7 的正式冻结批准及 DEC-101 业务裁决仍待完成。

## 5. Git 与变更保护

- 没有执行 `git add`、commit、push、reset、clean 或部署。
- 当前仓库本来就有大量未提交修改和未跟踪文件；本报告只记录本轮验收整改，不能将整个工作区差异都归因于本轮。
- 已保留所有既有改动和历史证据。后续应在单独复核完整差异后再决定是否分批提交。
