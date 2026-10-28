# 实施计划:文档删除全链守卫测试(test_document_delete_chain)

规划阶段产出。只读分析已完成,以下为实施智能体的执行计划。

## 1. 任务理解

为 `/documents/delete` 的删除链补一组**守卫测试**,锁定四个不变量;基线若红,允许对
`services/api-query/src/api_query/app.py` 做**最小**修复(既有测试零新增失败)。

删除链入口 `_delete_document()`(app.py:4004),四条验收点与代码现状的映射:

| # | 验收点 | 代码现状 | 基线预期 |
|---|--------|----------|----------|
| ① | source_uri 优先解析:提供了不可靠 task id(非注册表 document_id)时以 source_uri 为准 | app.py:4016-4021:先查 `by_document_id`,未命中回退 `by_source_uri`,`resolved_document_id` 取注册表真实 id | **绿**(现有回退逻辑已满足,守卫测试防回退) |
| ② | 四类产物(registry、解析产物、单文档检索文件、合并索引)夹具演练后全部清理 | `_collect_document_delete_state`(app.py:4078)+ 删除/重写逻辑(4034-4055) | **绿** |
| ③ | 清理后重建索引仍可查询余量 | `_load_chunk_index` / `_load_material_mapping_index` / `_load_retriever_with_registry`(app.py:1141-1213)+ `LocalRetriever.search` | **绿** |
| ④ | 伪造 task id↔registry 误配对被拒绝 | **缺口**:app.py:4016 只按 document_id 取 record,从不校验 source_uri 是否指向同一记录;两者指向不同记录时会静默删错文档 | **红** → 需 app.py 最小修复 |

四类产物的落点(夹具须逐一覆盖,断言"目标全删、余量全留"):

1. **registry**:`document_registry.jsonl`(经 env `DOCUMENT_REGISTRY_PATH` 注入),由
   `_rewrite_document_registry_without_document`(app.py:4263)重写;
2. **解析产物**:`root/data/web-parse-latest/<parsed_id>.normalized.json|.chunks.jsonl|.material-mappings.jsonl`
   及 `<task_id>.parse-status.json`(后缀白名单见 app.py:4130-4136);
3. **单文档检索文件**:`root/data/cloud-search/chunks/<parsed_id>.jsonl`、
   `root/data/cloud-search/material-mappings/<parsed_id>.jsonl`(app.py:4170-4176);
4. **合并索引**:`chunks_path`(combined_chunks.jsonl)+ env `MATERIAL_MAPPINGS_PATH`
   (combined_material_mappings.jsonl),由 `_filter_combined_chunk_index` /
   `_filter_combined_material_mapping_index`(app.py:4278/4299)过滤。

## 2. 新建/修改文件(逐个)

### 2.1 新建 夹具目录 `services/api-query/tests/fixtures/delete_chain_basic/`

纯合成、静态、可提交的夹具树;测试运行时**复制进临时目录**演练,绝不写回夹具本身、
绝不触碰真实 `data/`。目录内文件:

- `document_registry.jsonl` — 2 行:目标记录 `doc_dc_target`(document_id,
  title `删除链目标手册`,source_file `dc-target.pdf`,四个 oss uri 字段同值
  `oss://repair-knowledge-dev/raw/inbox/dc-target.pdf`)+ 余量记录 `doc_dc_keep`
  (`dc-keep.pdf`,`oss://repair-knowledge-dev/raw/brand/byd/.../dc-keep.pdf`,
  title/source_file 与目标**必须不同**,避免被同文件扫除逻辑误删,见 app.py:4105-4122);
- `combined_chunks.jsonl` — 2 行:目标块(document_id=`doc_dc_parsed_target`,
  source_uri=目标 uri,含 page_start、独特中文文本)+ 余量块(独特文本如
  "保留余量守卫样本 高压蓄电池检修规程",含 page_start,供③的 by_source_page 与检索断言);
- `combined_material_mappings.jsonl` — 2 行:目标映射(source_document_id=
  `doc_dc_parsed_target`)+ 余量映射(`mu_dc_keep`,有 material_unit_id);
- `web-parse-latest/doc_dc_parsed_target.normalized.json` —
  `{document_id, source_uri, source_file}`(元数据提取走 `_document_artifact_metadata` app.py:4205);
- `web-parse-latest/doc_dc_parsed_target.chunks.jsonl` — 1 行,含 document_id/source_uri;
- `web-parse-latest/doc_dc_parsed_target.material-mappings.jsonl` — 1 行,含 source_document_id/source_uri;
- `web-parse-latest/task_dc_20261027_9d3f01.parse-status.json` —
  `{task_id: "task_dc_20261027_9d3f01", document_id: doc_dc_parsed_target, source_uri: 目标 uri}`,
  验证 task_id 收集与 OSS 报表 uri 联动(app.py:4160-4161、4194-4195);
- `cloud-search/chunks/doc_dc_parsed_target.jsonl`、
  `cloud-search/material-mappings/doc_dc_parsed_target.jsonl` — 占位单文档文件。

### 2.2 新建 `services/api-query/tests/test_document_delete_chain.py`

沿用 `test_api_query.py` 的既有范式:文件头 `sys.path.insert` 引导
(`packages/retriever` + `services/api-query/src`,参照 test_api_query.py:18-20),
直连调用 `_delete_document(document_id=…, source_uri=…, chunks_path=…, root=…, purge_oss=…)`。

公共 helper `_build_chain_root(tmpdir)`:把夹具树复制到
`temp_root/data/web-parse-latest/`、`temp_root/data/cloud-search/…`,
registry 与两个 combined 文件复制到 `temp_root` 顶层,返回各路径。

**密闭性(硬性边界 #2)——每个测试必须同时 patch:**
- `api_query.app._download_registered_source_file` → `None`:本机存在
  `~/.local/bin/aliyun`(app.py:3673-3675 会命中),`_find_local_source_file` 找不到
  本地源文件时会发起**真实** `aliyun oss cp`。现有测试未 patch 此点属既有基线,不扩散修;
- `api_query.app._delete_oss_uri`(② 中用记录型 fake 以断言
  `oss://repair-knowledge-dev/reports/parse-status/task_dc_20261027_9d3f01.json`
  进入 removed_oss_uris;其余测试 `purge_oss=False` 即可完全绕开);
- env:`DOCUMENT_REGISTRY_PATH`、`MATERIAL_MAPPINGS_PATH`(patch.dict,clear=False)。

### 2.3 修改 `services/api-query/src/api_query/app.py`(仅当④基线红,最小修复)

在 `_delete_document` 解析段(app.py:4016-4021)插入互斥校验:当 `document_id`
命中记录 A **且** `source_uri` 也命中注册表记录 B、而 B 的 document_id ≠ A 的
document_id 时,`raise ValueError`(handler app.py:607 已将其映射为 400 拒绝),
且必须在任何文件删除/注册表重写**之前**抛出。语义:

- 两者指向同一记录(含 original/canonical/manual_link 变体,均映射同一记录)→ 放行;
- document_id 不可解析(task id 场景)→ 不触发校验,走①的 source_uri 回退——
  与验收点①零冲突;
- 兼容性核对:现有两个 delete 测试(test_api_query.py:355/417)均只传 document_id,
  不受影响;HTTP 层只有 payload 同时携带两者且互相矛盾才变为 400,即任务要求的拒绝。

### 2.4 阶段产物

- `git add` 上述全部新文件与修改(只 add,不 commit);
- 实施完成后写 `.s4/final.md`(改动清单、测试、逐条验收命令与退出码、未尽事项)。

## 3. 测试设计(先红后绿)

`DocumentDeleteChainTest(unittest.TestCase)`,4 个用例对齐 4 条验收点:

1. **test_source_uri_wins_over_unreliable_task_id**(基线绿)
   以 `document_id="task_dc_20261027_9d3f01"`(夹具 task id,非注册表 id)+
   目标 source_uri 调用。断言:`result["status"]=="deleted"`、
   `result["document_id"]=="doc_dc_target"`(以注册表真实 id 为准)、
   余量记录与余量块完好。
2. **test_delete_chain_removes_all_four_artifact_classes**(基线绿,purge_oss=True +
   记录型 `_delete_oss_uri` fake)
   以目标 source_uri 调用。四类断言:
   registry 无 `doc_dc_target` 行、余量行仍在;web-parse-latest 四个解析产物文件
   全部消失;cloud-search 两个单文档文件消失;两个 combined 索引中目标行消失、
   余量行保留。另断言 `removed_oss_uris` 含 parse-status 报表 uri(task_id 联动)。
3. **test_rebuilt_index_still_serves_remaining_documents**(基线绿, purge_oss=False)
   删除后重建:`_load_chunk_index(chunks_path)`(by_source_page 含
   (keep_uri, page)、不含目标键)、`_load_material_mapping_index`(仅余量 unit)、
   `_load_retriever_with_registry(chunks_path, _load_document_registry(registry_path))`
   后 `search("余量守卫")` 命中余量块,且全部返回块不含已删 document_id/source_uri。
4. **test_forged_task_id_registry_pairing_rejected**(基线红 → app.py 修复后绿)
   `document_id="doc_dc_keep"`(真实存在但属另一文档)+ 目标 source_uri:
   `assertRaises(ValueError)`;随后断言**零副作用**:registry 两行原样、
   四类产物文件全部原样存在。防"静默删错文档"。

红绿执行序:先写全部 4 用例跑一次(预期 1-3 绿、4 红,若 4 意外绿则如实记录、
不改动 app.py);再做 app.py 最小修复使 4 转绿;最后全量回归确认零新增失败。

## 4. 验收命令

```bash
cd /home/hj/projects/rka-s4-runs/s4-C-PT-17
.venv/bin/python -m unittest services/api-query/tests/test_document_delete_chain.py -v
.venv/bin/python -m unittest services/api-query/tests/test_api_query.py
.venv/bin/python -m unittest \
  packages/catalog/tests/test_vehicle_catalog.py \
  packages/catalog/tests/test_repair_catalog.py \
  packages/catalog/tests/test_query_intent.py \
  packages/chunker/tests/test_repair_chunker.py \
  packages/retriever/tests/test_local_retriever.py \
  packages/verification/tests/test_evidence_verifier.py \
  infra/aliyun/tests/test_cloud_parse_worker.py \
  services/api-query/tests/test_api_query.py \
  services/fc-oss-ingest/tests/test_handler.py
```

## 5. 风险与顺序

风险:
- **真实云调用**:本机有 `~/.local/bin/aliyun`,未 patch `_download_registered_source_file`
  会触发真实 `aliyun oss cp` → 每个 delete 用例必须 patch(见 2.2);
- **同文件扫除误伤**:`_collect_document_delete_state` 会按 source_file/title 横向扩集
  (app.py:4105-4122),夹具中目标/余量记录的 title 与 source_file 必须互不相同;
- **app.py 修复扩大化**:只加"双命中且不同记录→ValueError"一段,不动解析顺序、
  不动删除逻辑;改完全量回归,若任何既有测试新增失败即回退重审;
- **夹具被测试污染**:所有断言针对临时副本,只读夹具原文件。

执行顺序:
1. 建夹具目录(2.1)→ `git add`;
2. 写测试文件(2.2)→ 首跑记录红绿基线 → `git add`;
3. ④红则做 app.py 最小修复(2.3)→ 复跑新文件全绿;
4. 全量回归(§4)零新增失败;
5. `git add` 全部改动(不 commit),写 `.s4/final.md`。
