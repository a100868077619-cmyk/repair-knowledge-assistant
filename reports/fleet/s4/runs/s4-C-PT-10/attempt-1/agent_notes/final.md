# final:收紧 /mini/query 响应字段(mini 契约去内部化)+ 小程序展示层同步——收尾版

修复收尾阶段结论:`.s4/review.md` 复核为**全部通过、无缺陷、无修复项**,
按收尾规则本阶段**未做任何代码改动**;仅独立重跑全部验收命令(结果与
review 一致)并更新本文件。实现细节见 `.s4/implement.md`,审查记录见
`.s4/review.md`。

## 一、改动清单(与 review 核对一致)

| 文件 | 类型 | 说明 |
|---|---|---|
| `services/api-query/src/api_query/app.py` | 修改(-2 行) | 仅动 `_mini_evidence_item`(app.py:1454 起):删顶层 `source_uri` 键、document 子字典 `manual_link` 键。收紧后 evidence item 键集合 = `{title, source_file, page_start, page_end, text, page_image_notice, page_images, document}`;document 子字典 = `{title, source_file, brand, model, year, system, doc_type}`。`_mini_query_response` 顶层本就无内部字段,零改动。 |
| `services/api-query/tests/test_mini_response_shape.py` | 新增(212 行,已 git add 暂存,未 commit) | 9 个用例,纯合成夹具(埋 `oss://` 于 `source_uri`/`manual_link`/`canonical_source_uri`/`original_source_uri`,塞 `chunk_id`/`material_unit_id` 等内部键),不启服务、不读 `data/`。 |
| `apps/wechat-mini-repair/lib/format.js` | 修改(-2/+1 行) | 删 `manualLink` 字段(全库无渲染点);`clarification` 取值键 `data.query_clarification` → `data.clarification`(mini 实际顶层键,顺带修复了修复前永不渲染的真缺陷)。 |

边界合规:`git status --porcelain` 仅上述三个允许路径(`M`/`M`/`A `),
HEAD 仍为 `3682f2c`(detached)无新 commit;未触碰 docs/design/**、
packages/fleet_control/**、reports/**、登记表;未联网/装依赖/触发云服务。

## 二、新增/修改的测试

新增 `services/api-query/tests/test_mini_response_shape.py`
(`MiniResponseShapeTest`,全经由 `_mini_query_response` 构造):

1. 顶层键集合精确 = `{question, trace_id, answer_mode, verification, clarification, evidence}`
2. verification 键集合精确 = `{status, confidence, evidence_count, issues}`
3. evidence item 键集合精确;禁含清单逐个 assertNotIn(`source_uri`、`material_unit_id`、`material_unit`、`chunk_id`、`document_id`、`score`、`matched_terms`)
4. document 子字典键集合精确;禁含 `manual_link`、`canonical_source_uri`、`original_source_uri`、`source_uri`、`document_id`
5. page_images 条目键 = `{page, label, url}`,url 保持 `/page-images/...` 相对预览地址
6. 值级扫描:`json.dumps(resp)` 不含 `"oss://"`
7. 保留内容逐值断言:page_start/page_end/手册标题/text 原文/page_image_notice/source_file
8. 无 document 回退:`document.title == "tang-chassis"`(Path stem 兼容既有行为)
9. 空 evidence 分支:answer_mode == "insufficient_evidence"、evidence == []、clarification 原样透传

未修改任何既有测试。review 阶段另做过先红验证:同一测试对 HEAD 版 app.py
红 3 例(恰为泄漏点 3/4/6),对工作树版绿 9 例,证明断言与实现精确互锁。

## 三、验收命令及结果(收尾阶段独立重跑,逐条)

| # | 命令 | 结果 | 退出码 | 判定 |
|---|---|---|---|---|
| 1 | `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_mini_response_shape.py" -v` | `Ran 9 tests / OK`,9 例全绿 | 0 | ✅ 通过 |
| 2 | `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"`(全套件) | `Ran 62 tests / FAILED (errors=1)`;唯一 error 为 `test_api_query` **模块导入期** `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(git-ignore fixture 本工作树不存在,与改动前基线逐 error 一致;error 早于任何 app.py 逻辑执行,因果无关) | 1 | ✅ 零新增失败 |
| 3 | `node --check apps/wechat-mini-repair/lib/format.js` | 语法通过(`SYNTAX_OK`) | 0 | ✅ 通过 |
| 4 | `grep -rn "manual_link\|manualLink\|source_uri\|sourceUri\|query_clarification\|chunkId\|chunk_id\|materialUnit\|material_unit\|document_id" apps/wechat-mini-repair/`(全文件类型) | 零匹配 | 1(grep 无匹配的正常码) | ✅ 展示层无内部字段/被删字段残留 |
| 5 | `git status --porcelain -- services/ apps/wechat-mini-repair/` + `git diff` 人工核对 | 仅三个允许路径;app.py diff 全部位于 `_mini_evidence_item`;新文件已 add 未 commit | 0 | ✅ 边界合规 |

结论:验收通过。实现阶段先红(3 例)→ 后绿(9/9);全套件 62 例唯一
error 与基线完全一致,零新增失败;review 阶段独立复核无缺陷;收尾阶段
重跑全部命令结果一致。

## 四、未尽事项

- `test_api_query.py` 在本工作树因缺 git-ignore fixture 无法导入(任务前
  即如此,fixture 路径不在允许改动范围);其 mini 相关断言已由新测试
  用例 5/7/8 等价覆盖。
- 小程序无 JS 测试设施,展示层以 `node --check` + 全量 grep 残留扫描收口。
- review 备注(非缺陷):无 document 回退时 `_document_summary_from_evidence`
  仍从内部 OSS URI 解析派生 brand/model/system 元数据;派生值非内部路径,
  URI 已不再暴露,属既有行为且在规格边界内。
