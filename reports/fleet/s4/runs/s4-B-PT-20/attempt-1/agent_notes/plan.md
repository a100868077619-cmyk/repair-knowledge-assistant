# 实施计划:docs/project-system/data-flow-overview.md(六环节数据流总览)

> 规划阶段产物。基于 2026-10-27 对工作树 `/home/hj/projects/rka-s4-runs/s4-B-PT-20`
> (detached HEAD 3682f2c)的只读勘察。执行阶段可直接按此计划施工,关键命名已逐条
> 对到代码行,执行时只需廉价复核,不必重新全量勘察。

## 1. 任务理解(冻结规格,不得重释)

- **唯一允许改动的产物路径**:`docs/project-system/data-flow-overview.md`(新建)。
  该文件当前不存在(已确认 `docs/project-system/` 下仅有 PROJECT_CONSTITUTION.md、
  README.md、rag-architecture-principles.md、small-loop-data-flow.md)。
- **内容要求**:含**一张**(恰好一个 mermaid 代码块)覆盖六环节的 Mermaid 图:
  `web upload → OSS/ingest → parse → chunk → sync/search → query/evidence`。
  六环节必须与 `docs/project-system/README.md`、`AGENTS.md` 架构方向一致,
  **无虚构组件**;关键产物/存储位置名称必须与仓库真实路径一致
  (如 `combined_chunks.jsonl`、`data/registry/document_registry.jsonl`)。
- **机器辅助判据**(评审器核验):① 文件存在;② 含 mermaid 代码块;
  ③ manual links 检查零新增失败(`scripts/check_manual_links.py`,需本地 API)。
- **三条人工判据**:评审人盲评(合理推断为:六环节覆盖且顺序正确、组件真实、
  产物/存储命名真实——内容设计以此为纲)。
- **硬边界**:不改 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、
  登记表;不 commit/push/联网/装依赖/触发真实云服务;新文件只 `git add` 不 commit;
  完成后写 `.s4/final.md`(逐条贴验收命令与退出码/结论)。
- **需求来源**(证明任务是既有路线图项,非新造需求):
  `NEXT_STEPS.md:146`("Add a simple Mermaid data-flow diagram under
  docs/project-system/ ... upload to ingest, parse, chunk, sync/search, and
  evidence query")与 `NEXT_STEPS.md:320-323`、`PROJECT_HANDOFF.md` "Current Goal"
  的 1-7 步。六环节命名与这三处既有文字一一对应。
- **与既有文档的关系**:`docs/project-system/small-loop-data-flow.md` 已有一张
  MVP 小环节 Mermaid 图。新文档是**六环节总览**,不得与其矛盾:组件名、产物名、
  流向必须同源;新文档应显式引用它作"运行态细读"入口。本任务**不允许**改
  README.md 的 Fast System Maps 来登记新文档(越界),记入未尽事项。

## 2. 要新建/修改的文件(逐个)

| # | 文件 | 动作 | git 处理 |
|---|------|------|----------|
| 1 | `docs/project-system/data-flow-overview.md` | 新建(唯一任务产物) | `git add docs/project-system/data-flow-overview.md`(只 add 不 commit) |
| 2 | `.s4/final.md` | 新建(验收报告,非改动产物) | 不 add(`.s4/` 不算改动产物) |
| 3 | `.s4/plan.md` | 本文件(规划阶段已写) | 不 add |

**明确不动**(即使 AGENTS.md 的提交规则建议更新持久记忆,冻结边界优先):
`docs/project-system/README.md`、`PROJECT_HANDOFF.md`、`NEXT_STEPS.md`、
`small-loop-data-flow.md`、任何代码/测试/配置。git status 中预存的未跟踪项
(`.s4/`、`.venv` 符号链接、`apps/client-web/node_modules`)保持原样。

## 3. 文档内容设计(data-flow-overview.md)

语言与体裁:英文正文(与 small-loop-data-flow.md 等同目录文档一致),六环节名称
用冻结规格原文(web upload / OSS+ingest / parse / chunk / sync+search /
query+evidence)。篇幅约 120-160 行,不做范围扩张。

### 3.1 结构

1. 标题 + 一句定位(operational overview of the six-stage data flow,not aspirational
   ——沿用 small-loop 的措辞风格)。
2. **唯一一个 Mermaid 代码块**:` ```mermaid ` + `flowchart LR`(与
   small-loop-data-flow.md:8-26 完全同一语法族:带引号节点标签、`<br/>`、`-->`、
   末端回到 Web UI 的闭环边)。**不引入仓库未用过的 mermaid 语法**(无本地渲染器,
   只用已被验证可渲染的构造)。图为扁平主链 + 挂件:
   - 6 个环节锚点节点(S1..S6,标签如 `S1["1. web upload<br/>apps/web-repair"]`),
     主链 S1→S2→S3→S4→S5→S6;
   - 每环节下挂 2-4 个真实产物/组件节点(见 3.2 映射表,名称逐字照抄);
   - S6 → Web UI 回边(evidence response 回到 mechanic 页面),与 small-loop 的
     闭环一致。
3. 六环节逐段说明表/小节:每环节列 entry components、触发/动作、key artifacts(真实路径)。
4. "Consistency" 小节:声明与 small-loop-data-flow.md 同一环路(总览 vs 运行态细读)、
   与 PROJECT_CONSTITUTION.md §3 MVP boundary 六步一致、检索真理来自 chunk/manual
   证据(truth policy)。
5. "Architecture alignment" 小节:五契约脊柱(query_intent / vehicle_catalog /
   repair_system_tree / material_mapping / retrieval_truth_policy,全部真实路径,
   已确认存在:`config/catalog/query_intent.schema.json`、
   `config/catalog/vehicle_catalog.cn.nev.seed.json`(及 full seed)、
   `config/catalog/repair_system_tree.cn.json`、`config/catalog/material_mapping.schema.json`、
   `docs/retrieval-truth-policy.md`)。
6. 相关文档链接(相对链接,目标全部已确认存在):`small-loop-data-flow.md`、
   `PROJECT_CONSTITUTION.md`、`rag-architecture-principles.md`、
   `../architecture.md`、`../retrieval-truth-policy.md`。

### 3.2 六环节 ↔ 已核实组件/产物映射(执行时逐字照抄,勿凭记忆改写)

| 环节 | 真实组件(证据行) | 关键产物/存储(证据行) |
|------|------------------|------------------------|
| 1 web upload | `apps/web-repair` 页面;`services/api-query` `POST /upload`(`app.py:338` 路由,`_handle_upload` `app.py:410`) | 上传至 OSS `raw/...`(canonical 路径 `raw/brand/<brand>/series/<series>/system/<system>/doc_type/<doc_type>/...`);登记 `data/registry/document_registry.jsonl`(`app.py:51` `DOCUMENT_REGISTRY_PATH`,已存在 67 行) |
| 2 OSS/ingest | OSS bucket `repair-knowledge-dev`(cn-beijing);OSS ObjectCreated 触发;FC 服务 `repair-knowledge` 函数 `process-materials` = `services/fc-oss-ingest`(handler `index.handler`) | ingest 任务报告 `oss://repair-knowledge-dev/reports/ingest-tasks/`(`services/fc-oss-ingest/src/index.py:177` `REPORT_PREFIX`) |
| 3 parse | 解析 worker `infra/aliyun/cloud_parse_worker.py`(`services/worker-parser` 为 shell);PDF/OCR 抽取 `packages/document-parser` | `oss://repair-knowledge-dev/normalized/{document_id}.json`、`oss://repair-knowledge-dev/reports/parse-status/{task_id}.json`(`cloud_parse_worker.py:271,289-291`) |
| 4 chunk | 修复感知切块 `packages/chunker`;材料单元映射 `packages/catalog`(material_mapping_builder) | `oss://repair-knowledge-dev/chunks/{document_id}.jsonl`、`oss://repair-knowledge-dev/material-mappings/{document_id}.jsonl`(`cloud_parse_worker.py:272-273`) |
| 5 sync/search | `infra/aliyun/cloud_search_sync.py`;API `POST /sync`(`app.py:330`);本地检索 `packages/retriever` LocalRetriever | 下载合并到 `data/cloud-search/combined_chunks.jsonl` 与 `data/cloud-search/combined_material_mappings.jsonl`(`cloud_search_sync.py:106-115` 默认值;两文件均已在工作树存在,23565 行 chunks) |
| 6 query/evidence | `services/api-query` `POST /query`(`_run_query_pipeline` `app.py:951`);证据校验 `packages/verification`;页面图与手册路由 `/manual-viewer/` `/manuals/` `/manual-open/`(`app.py:293-308`);结果展示回 `apps/web-repair` | evidence 含 source file/page range/original text/`page_images`;页面图 `data/page-images/`;检索 trace 契约 `config/observability/retrieval_trace.schema.json`;示例查询 `2020 BMW B48 oil capacity → 5.25 L`(PROJECT_HANDOFF 已验证记录) |

图与表中**不得出现**上表之外的任何组件名/路径名(防虚构)。执行时用
`grep -r <名称>` 对每个名字做一次存在性复核(全部应命中源码/文档/数据)。

## 4. 测试设计(先红后绿)

纯文档任务:不新增单测;"测试"= 机器可复核的判据命令。红=建文件前逐条失败,
绿=建成后逐条通过;manual links 用"前后对照"证明零新增失败。

### 4.1 红(建文件前,逐条记录退出码)

```bash
cd /home/hj/projects/rka-s4-runs/s4-B-PT-20
git status --short                                   # 快照基线
test -f docs/project-system/data-flow-overview.md    # 期望 exit 1(文件不存在)
grep -c '```mermaid' docs/project-system/data-flow-overview.md   # 期望 exit 2(无文件)
```

### 4.2 manual links 基线(关键环境决策,见 §5 风险 R2)

本工作树无 `data/web-parse-latest/`(本地 PDF 缓存),而 manual 路由有 OSS 回源
下载兜底(`app.py:3373 _download_registered_source_file` → `aliyun oss cp`),
且本机 `~/.local/bin/aliyun` 已配置——**直接跑会触发真实云读取,违反硬边界**。
对策:`_aliyun_cli_path()`(`app.py`)优先读环境变量 `ALIYUN_CLI` 且非
`"aliyun"` 时原样返回;把 API 进程的 `ALIYUN_CLI=/bin/false` 即可让回源确定性地
失败且零云调用(仅影响本次验证进程,不改任何代码)。8080/8000 端口当前空闲
(已查);若被占,改用 `--port 18080` 并同步 `--api-base`。

```bash
# 起 API(云端阻断;后台)
ALIYUN_CLI=/bin/false .venv/bin/python services/api-query/src/api_query/server.py \
  --host 127.0.0.1 --port 8080 --chunks data/cloud-search/combined_chunks.jsonl &
curl -s http://127.0.0.1:8080/health                  # 期望 status ok / chunk_count 23565
# 基线运行(预期:PDF 类 manual 链接因本地缓存缺失而 404 → exit 1,属环境既有失败)
.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080 \
  > .s4/manual_links_before.json; echo "exit=$?"
```

同一 API 进程保持运行,建文件后复跑,两次输出 JSON 的 passed/total 与失败 URL
集合完全一致 ⇒ "零新增失败"。若基线本就 14/14(理论上不会,因无本地 PDF)则
更简单:两次都需 14/14。

### 4.3 绿(建文件后)

```bash
test -f docs/project-system/data-flow-overview.md                          # exit 0
grep -q '```mermaid' docs/project-system/data-flow-overview.md             # exit 0
grep -c '```' docs/project-system/data-flow-overview.md                    # 偶数(围栏闭合)
# 六环节 token(每个均应 ≥1 命中)
for t in "web upload" "OSS" "ingest" "parse" "chunk" "sync" "search" "query" "evidence"; do
  grep -qi "$t" docs/project-system/data-flow-overview.md || echo "MISS $t"; done
# 真实路径 token(每个均应命中;对照 §3.2)
for p in "apps/web-repair" "services/api-query" "fc-oss-ingest" "process-materials" \
  "cloud_parse_worker.py" "packages/chunker" "cloud_search_sync.py" "packages/retriever" \
  "combined_chunks.jsonl" "data/cloud-search" "document_registry.jsonl" "data/registry" \
  "reports/ingest-tasks/" "normalized/" "material-mappings/" "manual-viewer" "page-images"; do
  grep -q "$p" docs/project-system/data-flow-overview.md || echo "MISS $p"; done
# 相对链接目标存在性(python 一行,或逐个 test -e)
# manual links 复跑并与基线 diff
.venv/bin/python scripts/check_manual_links.py --api-base http://127.0.0.1:8080 \
  > .s4/manual_links_after.json; echo "exit=$?"
diff <(python3 -c "import json;d=json.load(open('.s4/manual_links_before.json'));print(d['passed'],d['total'],sorted(c['url'] for c in d['checks'] if not c['ok']))") \
      <(python3 -c "import json;d=json.load(open('.s4/manual_links_after.json'));print(d['passed'],d['total'],sorted(c['url'] for c in d['checks'] if not c['ok']))")
# 期望无 diff(零新增失败)
# 边界自证
git add docs/project-system/data-flow-overview.md
git status --short    # 期望仅:A  docs/project-system/data-flow-overview.md + 预存未跟踪项
git diff --stat       # 期望空(无 tracked 文件被改)
kill %1               # 收掉本地 API
```

(可选)环境 sanity:`.venv/bin/python -m unittest services/fc-oss-ingest/tests/test_handler.py`
——与文档无因果,仅证明运行时可用;不做也不影响判据。

## 5. 风险与顺序

| # | 风险 | 缓解 |
|---|------|------|
| R1 | Mermaid 语法错误(本机无渲染器) | 只用 small-loop-data-flow.md 已验证的构造(引号标签/`<br/>`/`-->`);围栏配平检查;自查节点连线;恰好一个代码块 |
| R2 | manual links 检查触发真实 OSS 回源(本机 aliyun 已配置、本地 PDF 缓存缺失) | 验证进程 `ALIYUN_CLI=/bin/false` 阻断;基线/复跑同进程同条件对照;final.md 中如实说明判据为"前后一致=零新增" |
| R3 | 端口冲突(共享机器) | 起服务前 `ss -ltn` 查 8080;冲突则换端口并同步 `--api-base` |
| R4 | 虚构组件/路径(盲评扣分) | §3.2 映射表逐字照抄;建成后对图中每个名词跑存在性 grep |
| R5 | 与 small-loop-data-flow.md 矛盾 | 组件/产物同名同向;新文档显式定位为"总览",链接到小环节文档 |
| R6 | 越界(顺手改 README/handoff/测试) | 冻结边界优先于 AGENTS.md 惯例;结束时 `git status --short` + `git diff --stat` 自证 |
| R7 | 评审器对 "manual links 零新增失败" 口径不同(评审器自跑、环境含云) | 文档纯新增不可能影响 API 行为;final.md 记录我们的对照证据与阻断理由即可 |

**执行顺序**:① 红检查 + git 快照 → ② 起 API(云阻断)→ manual links 基线 →
③ 写 `docs/project-system/data-flow-overview.md`(按 §3)→ ④ 绿检查(存在性/
mermaid/token/链接目标)→ ⑤ manual links 复跑 + diff → ⑥ `git add` 产物 +
边界自证 → ⑦ 杀 API、写 `.s4/final.md`(改动清单/测试/逐条验收命令与退出码/
未尽事项:README Fast System Maps 未登记、PROJECT_HANDOFF/NEXT_STEPS 未更新、
manual links 环境性失败说明、mermaid 未本地渲染)。
