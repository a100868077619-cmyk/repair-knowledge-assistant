# 实施计划:文档删除全链守卫测试(S4-B-PT-17,规划阶段产物)

## 1. 任务理解

冻结规格:新建守卫测试 `services/api-query/tests/test_document_delete_chain.py`,
配本地合成夹具 `services/api-query/tests/fixtures/delete_chain_*/`(伪仓库根目录树,
复制到临时目录演练,**不触碰真实 `data/` 文件**),覆盖四项保证:

1. **① source_uri 优先解析**:请求同时携带"不可靠 task id"(指前端从 parse 任务详情
   拿到的解析器侧 `document_id`,与上传 registry id 不保证一致,PROJECT_HANDOFF 已
   记录该不匹配)与 `source_uri` 时,以 `source_uri` 解析为准。
2. **② 全链四类产物清理**:registry 记录、解析产物(web-parse-latest / cloud-parse-worker)、
   单文档检索文件(cloud-search/chunks、cloud-search/material-mappings)、合并索引
   (combined_chunks.jsonl、combined_material_mappings.jsonl)在夹具演练后均被清理,
   且余量文档产物不受波及。
3. **③ 清理后重建索引仍可查询余量**:按 handler 同款重载路径重建 retriever/material
   index 后,余量文档 chunk 仍可检索,被删文档不再出现。
4. **④ 伪造 task id↔registry 误配对被拒绝**。

### 关键设计决策:① 与 ④ 的语义分界(规格冻结,此处为必要的消歧)

- **① 的场景**:`document_id` 传入解析器侧 id(如 `doc_parsed_target`),该 id **不在
  registry 记录中**(它只出现在解析产物/索引里),同时携带目标真实 `source_uri`
  → 按 source_uri 解析成功删除,响应的 `document_id` 必须是 registry 解析出的真实
  id,而不是传入的不可靠 id。
- **④ 的场景**:`document_id` 与 `source_uri` **各自都能在 registry 中解析**,但指向
  **不同的记录**(伪造/错配对)→ 必须拒绝(ValueError → HTTP 400),且**零副作用**
  (任何文件都不得被删/改写)。这是防"删错文档"的核心守卫。
- 两者合并成统一的解析契约(不改变现有行为):
  - 仅 id 可解析(现有两个删除测试的用法)→ 按 id 删(保持不变);
  - 仅 uri 可解析(id 未命中 registry)→ 按 uri 删(①,现状代码已如此,基线绿);
  - id 与 uri 可解析且为同一记录 → 正常删;
  - id 与 uri 可解析但为不同记录 → **拒绝**(④,现状代码静默删掉 id 命中的记录,
    即删错文档 → **基线红**,允许 app.py 最小修复);
  - 都不可解析 → FileNotFoundError → 404(现状保持)。

## 2. 基线调查结论(只读分析所得)

- 删除链路实现:`services/api-query/src/api_query/app.py`
  - HTTP 入口 `POST /documents/delete` → `_handle_delete_document`(app.py:579),
    要求 `document_id` 或 `source_uri` 至少其一,成功后重载四个索引-holder。
  - 核心 `_delete_document`(app.py:4004):**先按 document_id 查 registry,未命中才
    用 source_uri 兜底**(app.py:4016-4024)→ ④ 场景下 id 命中另一记录即静默删除
    错误文档,这就是基线红点。
  - `_collect_document_delete_state`(app.py:4078):从 registry 记录出发,扫
    `root/data/{web-parse-latest, cloud-parse-worker, cloud-search/chunks,
    cloud-search/material-mappings}` 中后缀匹配的产物文件,按 document_ids ∪
    source_uris 传递闭包扩展,再按解析出的 id 删单文档检索文件、按 uri 找本地源
    文件与页图缓存,最后重写 registry、过滤两个合并索引。
  - 路径隔离手段(全部现成):`DOCUMENT_REGISTRY_PATH` / `MATERIAL_MAPPINGS_PATH`
    环境变量(app.py:1114-1125);`root`、`chunks_path` 是 `_delete_document` 的参数;
    `create_handler` 在 `chunks_path` 含 `data` 段时取 `parents[2]` 为 root
    (app.py:79),夹具临时根目录可完整镜像该布局。
- **云调用风险点(必须结构性杜绝)**:删除流程对每个 source_uri 调
  `_find_local_source_file`(app.py:4166),本地未命中时会走
  `_download_registered_source_file` → `_download_oss_uri_to_local`(app.py:3435)
  执行 aliyun CLI 子进程;`purge_oss=True` 时还会对每个 uri 执行 `aliyun oss rm`。
  对策(三层):夹具内放置与 source_file 同名的本地源 PDF(本地命中即不下载)、
  一律 `purge_oss=False`、防御性 patch `api_query.app._download_oss_uri_to_local`
  返回 None,并用 `subprocess.run → AssertionError` 记录器兜底证明全程零子进程。
- **本工作树环境限制(重要)**:`data/` 仅有 `benchmark/`;
  `test_api_query.py` 在模块 import 阶段执行
  `LocalRetriever.from_jsonl(data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl)`
  (test_api_query.py:63-64)即 FileNotFoundError——**预先存在的环境性失败,与本任务
  无关**。因此:新测试模块必须完全自包含(只依赖自身夹具);"既有测试零新增失败"
  的验收口径 = 其余 6 个 api-query 测试模块保持绿 + test_api_query.py 的失败形态
  不因本改动而变化(其失败发生在 import,先于任何被改代码;且最小修复保持
  id-only 用法行为不变,已在契约中逐一论证)。
- 基线验证命令结果:`.venv/bin/python -m unittest
  services/api-query/tests/test_catalog_tree.py` → 5 tests OK(venv 可用,Python 3.14,
  路径式 unittest 调用可用)。

## 3. 新建 / 修改文件(逐个)

### 3.1 新建夹具目录 `services/api-query/tests/fixtures/delete_chain_workspace/`

伪仓库根目录树(全部合成、极小;测试中 `shutil.copytree` 到临时目录后演练):

```
delete_chain_workspace/
├── data/
│   ├── registry/
│   │   └── document_registry.jsonl        # 2 条记录:
│   │                                      #   doc_registry_target  source_file=delete-chain-target.pdf
│   │                                      #     source_uri=oss://repair-knowledge-dev/raw/inbox/delete-chain-target.pdf
│   │                                      #     (original/canonical/manual_link 同值,镜像既有测试字段)
│   │                                      #   doc_registry_keep     delete-chain-keep.pdf / .../delete-chain-keep.pdf
│   ├── web-parse-latest/                  # 解析产物
│   │   ├── delete-chain-target.pdf        # 本地源文件(哑字节 %PDF-1.4),防 OSS 下载
│   │   ├── delete-chain-keep.pdf
│   │   ├── doc_parsed_target.normalized.json       # {document_id, source_uri, source_file, task_id}
│   │   ├── doc_parsed_target.chunks.jsonl
│   │   ├── doc_parsed_target.material-mappings.jsonl
│   │   ├── doc_parsed_target.parse-status.json     # {task_id, document_id, source_uri, chunk_count}
│   │   ├── doc_parsed_keep.normalized.json         # 余量侧产物,应全部幸存
│   │   └── doc_parsed_keep.parse-status.json
│   ├── cloud-parse-worker/
│   │   └── doc_parsed_target.chunks.jsonl          # 覆盖第二个解析产物目录的扫描
│   └── cloud-search/
│       ├── chunks/
│       │   ├── doc_parsed_target.jsonl             # 单文档检索文件
│       │   └── doc_parsed_keep.jsonl
│       ├── material-mappings/
│       │   ├── doc_parsed_target.jsonl
│       │   └── doc_parsed_keep.jsonl
│       ├── combined_chunks.jsonl                   # 合并索引:target 2 chunk + keep 2 chunk
│       └── combined_material_mappings.jsonl        # mu_target + mu_keep(均含 material_unit_id)
```

关键取值:
- registry 记录 id:`doc_registry_target` / `doc_registry_keep`(上传侧);
  解析器侧 id:`doc_parsed_target` / `doc_parsed_keep`(只出现在产物与索引里,
  **刻意不在 registry 中**,构成①的"不可靠 id");
- combined_chunks 的 chunk 行含 `chunk_id / document_id / source_uri / text /
  page_start`,文本用可区分关键词:target「删除目标 制动液 更换容量」、
  keep「保留资料 机油 更换容量」;
- combined_material_mappings 行含 `material_unit_id / source_document_id /
  source_uri / content_refs[].chunk_id`(满足 `_load_material_mapping_index` 的
  material_unit_id 必填约束)。

### 3.2 新建 `services/api-query/tests/test_document_delete_chain.py`

自包含模块:仿 `test_api_query.py` 头部做 `sys.path` 注入(仅 retriever 包与
api-query/src,不 import 任何真实 data 路径);提供 `_workspace()` 辅助
(tempfile + copytree + `patch.dict` 设 `DOCUMENT_REGISTRY_PATH` /
`MATERIAL_MAPPINGS_PATH` + 防御 patch);断言全程 `purge_oss=False` 且
`subprocess.run` 记录器未被触发。

用例(6 个):

| 用例 | 规格 | 输入 | 断言要点 | 基线 |
|---|---|---|---|---|
| A `test_delete_prefers_source_uri_over_unreliable_task_document_id` | ① | `document_id="doc_parsed_target"`(不在 registry)+ target uri | status=deleted;`result["document_id"]=="doc_registry_target"`(uri 解出的真实 id,非传入 id);target 产物已删、keep 记录仍在 | 绿 |
| B `test_delete_removes_all_four_artifact_classes` | ② | `document_id="doc_registry_target"` | 四类逐一:registry 行消失(keep 行保留);web-parse-latest 四个产物 + cloud-parse-worker 文件 + 本地源 PDF 消失(keep 侧幸存);cloud-search/chunks、material-mappings 单文档文件消失(keep 幸存);两个 combined 索引不再含 target 行、保留 keep 行 | 绿 |
| C `test_reloaded_index_after_delete_still_serves_remaining_document` | ③ | 同 B 删除后 | 按 handler 同款 `_load_document_registry` + `_load_retriever_with_registry` + `_load_material_mapping_index` 重建;chunk 数==2;search("保留资料 机油") 首条为 keep chunk;search 被删关键词不返回 target chunk;material index 仅剩 mu_keep | 绿 |
| D `test_rejects_document_id_source_uri_mismatch` | ④ | `document_id="doc_registry_keep"` + target uri(均可解析、指向不同记录) | 抛 ValueError;**零副作用**:registry 两记录俱在、combined 文件内容逐字节不变、target/keep 产物文件全部仍存在 | **红**(现状静默删除 keep 记录并返回 200) |
| E HTTP `test_http_delete_prefers_source_uri`(独立 `ThreadingHTTPServer`,`create_handler(夹具 chunks_path)`) | ① | POST /documents/delete,同 A 入参 | HTTP 200;body document_id==doc_registry_target | 绿 |
| F HTTP `test_http_delete_rejects_mismatched_pair` | ④ | POST /documents/delete,同 D 入参 | HTTP 400;响应含 error;文件零变动 | **红**(现状 200) |

### 3.3 修改 `services/api-query/src/api_query/app.py`(最小修复,仅因④基线红)

仅重写 `_delete_document` 的解析块(app.py:4012-4024),替换为:

```python
registry_path = _document_registry_path()
registry = _load_document_registry(registry_path)
id_record = registry.get("by_document_id", {}).get(document_id) if document_id else None
uri_record = registry.get("by_source_uri", {}).get(source_uri) if source_uri else None
if id_record is not None and uri_record is not None and id_record is not uri_record:
    raise ValueError(
        f"document_id '{document_id}' and source_uri '{source_uri}' refer to different documents."
    )
record = uri_record or id_record          # source_uri 优先解析(①)
if not record:
    raise FileNotFoundError(f"Document not found for {document_id or source_uri}.")
resolved_document_id = str(record.get("document_id") or "")
```

兼容性论证(既有测试零新增失败):
- 现有两个删除测试(test_api_query.py:241 / :374)只传 `document_id`、不传
  `source_uri` → `uri_record is None` → 走 `id_record` 分支,行为与现状完全一致;
- 仅传 uri / 两者同记录 / 都不可解析 → 均与现状一致;
- ValueError 在 `_handle_delete_document` 中已映射为 400(app.py:607-608),
  handler 无需改动;
- 不触碰删除执行、扩展闭包、索引过滤等其余逻辑。

## 4. 测试设计:先红后绿点

1. **先红**:夹具 + 测试文件就绪后、**不改 app.py** 先跑新套件:
   - 预期 A/B/C/E 绿,D/F 红(D:不抛异常且 keep 产物被误删;F:返回 200)——
     记录输出作为"基线即红"的证据;
2. **后绿**:应用 3.3 最小修复 → 新套件 6/6 通过;
3. **回归**:其余 api-query 测试模块全绿(test_catalog_cache / test_catalog_tree /
   test_full_scope_catalog / test_manual_outline / test_raw_docs /
   test_selected_vehicle_scope / test_technical_card);
   test_api_query.py 因缺 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
   在 import 阶段失败为**预先存在的环境性失败**(本工作树 data/ 仅 benchmark/),
   失败点先于任何被改代码,如实记录于 final.md,不计入新增失败。

## 5. 风险与执行顺序

风险及对策:
- **真实云调用**(硬边界):三层防护(本地源 PDF + `purge_oss=False` + 防御 patch)
  外加 `subprocess.run → AssertionError` 记录器断言零触发;
- **污染真实 data/**:夹具只在临时目录演练;测试进程不写仓库 `data/`;
  `RETRIEVAL_TRACE_PATH` 仅 /query 使用,删除链路不涉及,HTTP 用例不调 /query;
- **环境变量泄漏**:全部用 `patch.dict` / 上下文管理器,退出即恢复;
- **误删判定假阳性**:D 用例对"零副作用"逐文件、逐字节断言(改前先快照内容);
- **keep 记录被连带删除**(registry 按 source_file/title 扩展,target 与 keep 的
  title/source_file 刻意完全不同,不触发连带);
- **页图缓存目录**(`data/page-images/`)不在夹具中,该分支自然跳过,不属四类产物
  断言范围。

执行顺序:
1. 写夹具 16 个文件 → `git add services/api-query/tests/fixtures/delete_chain_workspace`
2. 写测试文件 → `git add services/api-query/tests/test_document_delete_chain.py`
3. 跑新套件,留存红证据(D/F 红)
4. app.py 最小修复(3.3)
5. 新套件 6/6 绿;7 个既有 api-query 模块回归全绿;记录 test_api_query.py 环境
   性失败口径
6. `git diff --check` 干净;确认改动只落在三个允许路径 + `.s4/`
7. 写 `.s4/final.md`(改动清单、测试、验收命令逐条退出码、未尽事项:
   test_api_query.py 本工作树不可运行的说明与主仓复验建议)
