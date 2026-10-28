# 实施记录:收紧 mini 响应形状(_mini_* 函数族 + 小程序展示层同步)

执行日期:2026-10-27。按 `.s4/plan.md` 的 TDD 顺序完成,全部验收通过。

## 实施步骤与结果

1. **录基线**:8 个既有 api-query 测试文件逐个运行。
   - `test_api_query.py`:导入期失败(`FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`),预先存在,超出允许路径,不改。
   - 其余 7 个文件全部 OK(exit=0)。
2. **写新测试 `services/api-query/tests/test_mini_response_shape.py`**(合成夹具,不起 HTTP、不依赖 chunks 数据文件;`git add` 已暂存)。
   - 先红:恰好 3 个用例失败,失败信息指认泄漏字段——
     `test_evidence_item_key_set_is_frozen`(多出 `source_uri`)、
     `test_document_key_set_is_frozen`(多出 `manual_link`)、
     `test_no_oss_internal_paths_anywhere`(深扫命中 `source_uri` 键)。
   - 其余 5 个用例(顶层键集合、verification 子树、page_images、保留语义、空 evidence 默认值)现状已绿,作为回归锁。
3. **改 `_mini_evidence_item`**(app.py,仅此函数,两处删除):
   - 删证据项顶层 `"source_uri"`。
   - 删 document 子字典 `"manual_link"`。
   - `_mini_query_response` 与完整 `/query` 响应链路(`_document_summary_from_evidence`、`_document_registry_summary`、`_handle_mini_query`)未动。
   - 改后新测试 8/8 OK(exit=0)。
4. **改 `apps/wechat-mini-repair/lib/format.js`**:
   - `compactEvidenceItem` 删除 `manualLink` 行(消费 `document.manual_link`/`item.source_uri`,且无下游引用,死字段)。
   - `compactQueryResult` 的 `clarification` 改读 `data.clarification`(原读 `data.query_clarification` 与 mini 响应真实键不符,导致 result 页提示永不渲染,属同步性修复)。
   - `node --check` 通过;node 冒烟通过(clarification 映射、无 manualLink、page_images url 拼接),exit=0。
5. **复跑既有套件**:与基线逐文件一致(仅 `test_api_query.py` 同一预先存在的导入失败),零新增失败。
   另:该文件无法在本工作树执行,其内两条 mini 断言(`test_mini_query_response_shapes_page_images` 的 url 与 document.title)已单独抽取、直调 `_mini_query_response` 验证通过。
6. **守卫与改动面**:`apps/wechat-mini-repair` 内 `source_uri|manual_link` 零引用(grep exit=1);
   `git diff` 确认 app.py 改动仅落在 `_mini_evidence_item` 函数体内;`git status` 仅 2 个修改文件 + 1 个已暂存新测试。

## 结论

任务完成:mini 响应不再泄漏内部 material-unit id、OSS 内部路径等字段(键集合冻结为
`question/trace_id/answer_mode/verification/clarification/evidence` + 冻结的
evidence/document/page_images 子键集),页码、来源/手册标题、证据原文、页面预览可用性全部保留;展示层同步。
验收命令逐条结果见 `.s4/final.md`。
