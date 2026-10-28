# review:收紧 /mini/query 响应字段(mini 契约去内部化)——独立验证审查

审查阶段:只运行验收命令与只读核对,未改任何实现代码。
结论:**验收通过,无缺陷,无修复项。**

## 一、验收命令及结果(逐条,本阶段独立复跑)

| # | 命令 | 输出摘要 | 退出码 | 判定 |
|---|---|---|---|---|
| 1 | `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_mini_response_shape.py" -v` | `Ran 9 tests / OK`,9 例全绿 | 0 | ✅ 通过 |
| 2 | `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"`(全套件) | `Ran 62 tests / FAILED (errors=1)`,唯一 error 为 `test_api_query` 导入期 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` | 1 | ✅ 零新增失败(见二.3) |
| 3 | `node --check apps/wechat-mini-repair/lib/format.js` | 无输出,语法通过 | 0 | ✅ 通过 |
| 4 | `grep -rn "manual_link\|manualLink\|source_uri\|sourceUri\|query_clarification" apps/wechat-mini-repair/ --include="*.js" --include="*.wxml" --include="*.json" --include="*.wxss"` | 零匹配(grep 无匹配正常退出码 1) | 1 | ✅ 展示层无被删字段残留 |
| 5 | 补充全量扫描:`grep -rn "manualLink\|sourceUri\|chunkId\|materialUnit\|material_unit\|chunk_id" apps/wechat-mini-repair/`(含所有文件类型) | 零匹配 | 1 | ✅ 无任何内部标识残留 |
| 6 | 先红验证(本阶段补充,不触碰工作树):`git show HEAD:…app.py` 复制到 /tmp 镜像目录后运行新测试 | `Ran 9 tests / FAILED (failures=3)`,红点恰为 `test_evidence_item_key_set`(多 `source_uri`)、`test_evidence_document_key_set`(多 `manual_link`)、`test_no_oss_internal_uri_leak_in_values`(序列化含 `oss://`) | 1 | ✅ 测试实质钉住改动,非空洞通过 |

## 二、逐条核对任务规格(冻结版)

### 1. mini 响应不含内部字段 ✅

- `_mini_evidence_item`(app.py:1438)收紧后仅输出白名单 8 键:
  `{title, source_file, page_start, page_end, text, page_image_notice, page_images, document}`;
  document 子字典仅 7 键 `{title, source_file, brand, model, year, system, doc_type}`。
  diff 实际仅删 2 行:顶层 `source_uri` 键、document 内 `manual_link` 键。
- `_mini_query_response`(app.py:1416)顶层本就无内部字段,零改动符合"仅 `_mini_*` 函数族"边界。
- 回退路径安全:无 document 时走 `_document_summary_from_evidence`(app.py:1395,其返回值含
  `manual_link`/`canonical_source_uri`/`original_source_uri`),但 `_mini_evidence_item` 以白名单
  逐键构造新 dict,不透传该回退字典,故无泄漏(新测试用例 4/8 钉住)。
- 完整 `/query` 响应的 `_document_summary_from_evidence` 未动,内部字段在非 mini 契约中合法保留。

### 2. 保留页码、来源/手册标题、证据原文与页面预览可用性 ✅

- 页码 `page_start`/`page_end`、手册标题 `title`/`document.title`、来源文件 `source_file`、
  证据原文 `text`、预览提示 `page_image_notice` 均保留(测试用例 7 逐值断言)。
- `page_images` URL 为相对预览地址 `/page-images/{cache_key}/{name}`(生成于 app.py:3219,
  由 app.py:619 起的静态处理器映射到 `data/page-images/`),非 OSS 路径,透传安全;
  测试用例 5 断言条目键 `{page, label, url}` 及相对 URL 原样保留。

### 3. 既有 api-query 套件零新增失败 ✅

- 全套件 62 例(基线 53 + 新增 9,数目吻合),唯一 error 与开发方记录的基线完全一致:
  `test_api_query.py:64` 在**模块导入期**执行
  `LocalRetriever.from_jsonl(CHUNKS_PATH)`,读取本工作树不存在的 git-ignore fixture
  `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(`ls` 确认缺失)。
- 因果无关性:该 error 发生在测试模块导入期,早于任何 app.py 逻辑执行;本次 diff 仅删
  `_mini_evidence_item` 内 2 个 dict 键,不可能导致模块级文件读取失败。其余 8 个测试模块
  (含同样导入 `api_query.app` 的 technical_card 等)61 例全绿,证明 app.py 可正常导入运行。

### 4. 小程序展示层同步 ✅

- `format.js`:`manualLink` 字段删除(全库无渲染点,本次 grep 复核确认);`clarification`
  取值键 `data.query_clarification` → `data.clarification`,与 `_mini_query_response`
  实际顶层键(app.py:1433)对齐。旧代码读 `query_clarification` 恒为 `null`(mini 响应从未
  有该顶层键),属真缺陷修复:`pages/result/index.wxml:7` 绑定
  `result.clarification.message`,修复前永远不渲染,修复后可正常展示。
- 展示链完整:`pages/query/index.js:2,127` 经 `compactQueryResult` 消费,调用链闭合。
- `node --check` 通过;js/wxml/json/wxss 及全文件类型残留扫描零匹配。

### 5. 新测试断言响应键集合(禁含/必含清单,合成响应夹具)✅

- `services/api-query/tests/test_mini_response_shape.py`(已 `git add` 暂存,porcelain 状态
  `A `,未 commit):9 用例,必含清单以 `assertEqual(set(...))` 精确等值断言顶层/verification/
  evidence item/document/page_images 条目五级键集合;禁含清单以 `assertNotIn` 逐键断言
  (evidence 层 7 个内部键、document 层 5 个内部键)另有值级 `json.dumps` 全文 `"oss://"`
  扫描;夹具纯合成(埋入 `oss://` 于 `source_uri`/`manual_link`/`canonical_source_uri`/
  `original_source_uri`,塞入 `chunk_id`/`material_unit_id`/`material_unit`/`document_id`/
  `score`/`matched_terms`),不启服务、不读 `data/`。
- 本阶段 /tmp 复现:同一测试对 HEAD 版 app.py 红 3 例、对工作树版绿 9 例,红点与泄漏点
  一一对应,证明断言集合与实现收紧精确互锁。

## 三、边界合规核查 ✅

- `git status --porcelain`:改动仅 `M apps/wechat-mini-repair/lib/format.js`、
  `M services/api-query/src/api_query/app.py`、`A services/api-query/tests/test_mini_response_shape.py`,
  全部在允许 glob 内;新文件已 add 未 commit(规则 4)。
- 未触碰 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表(git status 佐证)。
- HEAD 仍为 `3682f2c`( detached),无新 commit;`.s4/`、`.venv`、`apps/client-web/node_modules`
  为非产物路径。审查阶段未 commit/push/联网/装依赖/触发云服务,/tmp 复现目录已清理。

## 四、缺陷与修复项

**无。** 全部验收要求满足,无精确修复项。

## 五、备注(非缺陷,供后续参考)

- `test_api_query.py` 因 git-ignore fixture 缺失在本工作树不可导入,属任务前即存在的环境
  限制(fixture 路径不在允许改动范围);其 mini 相关断言已由新测试 5/7/8 等价覆盖。
- 无 document 回退时 `_document_summary_from_evidence` 仍从内部 OSS URI 解析派生
  brand/model/system 等元数据(如 `brand`/`byd`/`tang`)。派生值本身非内部路径,URI 已不再
  暴露,属既有行为且在规格边界内,不构成缺陷。
