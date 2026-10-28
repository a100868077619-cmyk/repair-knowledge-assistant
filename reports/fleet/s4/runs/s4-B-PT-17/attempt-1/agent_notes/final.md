# Final 报告:文档删除全链守卫测试(S4-B-PT-17)

任务完成,四项冻结规格全部落地,验收通过。详细过程见 `.s4/implement.md`。

## 改动清单(全部在允许路径内,均已 git add 暂存、未 commit)

1. **新增** `services/api-query/tests/test_document_delete_chain.py` —— 守卫测试模块,6 用例;
2. **新增** `services/api-query/tests/fixtures/delete_chain_workspace/` —— 本地合成夹具,
   伪仓库根目录树 16 个文件(registry / web-parse-latest / cloud-parse-worker /
   cloud-search 四目录),测试内复制到临时目录演练,真实 `data/` 零触碰;
3. **修改** `services/api-query/src/api_query/app.py` —— 仅 `_delete_document` 的
   registry 记录解析块(13 行换 13 行):id 与 uri 各自命中 registry 但指向不同记录时抛
   `ValueError`(→ HTTP 400,零副作用);source_uri 优先解析(规格①);id-only /
   仅 uri / 同记录 / 双未命中四种形态行为与改前逐字等价。此修复由"基线即红"触发
   (规格④现状会静默删错文档),符合任务规格授权。

## 新增/修改的测试(6 用例 ↔ 四项规格)

| 用例 | 规格 | 结论 |
|---|---|---|
| `test_delete_prefers_source_uri_over_unreliable_task_document_id` | ① source_uri 优先 | 传入解析器侧不可靠 id + 正确 uri → 删除成功且响应 `document_id` 为 registry 解出的 `doc_registry_target` |
| `test_removes_all_four_artifact_classes` → `test_delete_removes_all_four_artifact_classes` | ② 四类产物清理 | registry 行、解析产物(web-parse-latest + cloud-parse-worker + 本地源 PDF)、单文档检索文件(chunks/material-mappings)、两个 combined 合并索引的 target 侧全部清理,keep 侧全部幸存 |
| `test_reloaded_index_after_delete_still_serves_remaining_document` | ③ 清理后余量可查 | 按 handler 同款路径重建 retriever/chunk_index/material_index;chunk 数==2;搜"保留资料 机油"首条为 keep;被删关键词不再返回 target;仅剩 mu_keep |
| `test_rejects_document_id_source_uri_mismatch` | ④ 误配对拒绝 | `ValueError` 抛出,且全树逐文件、逐字节零变动 |
| `test_http_delete_prefers_source_uri` | ①(HTTP) | 200,body `document_id==doc_registry_target` |
| `test_http_delete_rejects_mismatched_pair` | ④(HTTP) | 400 + error,文件零变动 |

云调用结构性杜绝:本地源 PDF + `purge_oss=False` + patch `_download_oss_uri_to_local` +
`subprocess.run` 禁止记录器(断言零触发)。

## 验收命令及结果(逐条)

| 命令 | 结果 | 退出码 |
|---|---|---|
| `.venv/bin/python -m unittest services/api-query/tests/test_document_delete_chain.py`(修复前) | 6 例中 4 ok、2 FAIL(④ 两例:`ValueError not raised` / `200 != 400`)= 基线红证据 | 1 |
| `.venv/bin/python -m unittest services/api-query/tests/test_document_delete_chain.py`(修复后) | Ran 6 tests, **OK** | **0** |
| `.venv/bin/python -m unittest`(test_catalog_cache / test_catalog_tree / test_full_scope_catalog / test_manual_outline / test_raw_docs / test_selected_vehicle_scope / test_technical_card) | Ran 52 tests, OK(与改动前基线完全一致,零新增失败) | 0 |
| `.venv/bin/python -m unittest services/api-query/tests/test_api_query.py` | 改动前后同一失败形态:import 阶段 FileNotFoundError(缺 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`,本工作树预先存在的环境性失败,非本次新增) | 1(前后一致) |
| `git diff --check` | 干净 | 0 |

## 未尽事项

- `test_api_query.py` 因本工作树缺演示数据文件无法运行,建议在主仓
  `/home/hj/projects/repair-knowledge-assistant` 复跑一次最终确认零回归
  (其两个删除用例为 id-only 形态,与本次 app.py 改动逐字等价分支,风险极低);
- 夹具含 `data/` 子树,被 `.gitignore:19`(`data/`,未锚定)覆盖,暂存用了
  `git add -f`(仅 add 未 commit,`.gitignore` 未动);后续重新暂存该目录时需注意;
- `.s4/` 下产物(plan.md / implement.md / final.md)不算改动产物,未暂存。
