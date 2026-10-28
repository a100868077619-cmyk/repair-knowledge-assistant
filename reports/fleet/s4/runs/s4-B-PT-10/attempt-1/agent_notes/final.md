# final.md — 收紧 mini 响应形状(_mini_* 函数族 + 小程序展示层同步)· 最终状态

执行日期:2026-10-27。流程:实现 → 验证审查(`.s4/review.md`)→ 修复收尾(本文件)。
HEAD=`3682f2c`(全程未移动,无 commit/push)。规格冻结,未越界。

## 〇、修复收尾阶段动作

读 `.s4/review.md`:复核总结论**"通过,未发现需修复的缺陷"**,第四节明确
**"无阻塞性缺陷,无修复项"**(仅 3 条记录性观察,均标注非缺陷、不要求处理)。
→ 按指令,**收尾阶段未做任何代码改动**;重跑前核对 `git status --porcelain`
与 review 快照完全一致(HEAD、暂存区、工作树改动均未变),随后全部验收命令独立重跑,
结果与 review 及实现阶段自验一致(见第三节)。

## 一、改动清单

| 文件 | 状态 | 改动 |
| --- | --- | --- |
| `services/api-query/src/api_query/app.py` | 修改(-2 行) | 仅 `_mini_evidence_item` 内两处删除:证据项顶层 `source_uri`(原 L1457);document 子字典 `manual_link`(原 L1471)。其余函数(含 `_mini_query_response`、`_handle_mini_query`、`/mini/health`、完整 `/query` 链路)未动。 |
| `services/api-query/tests/test_mini_response_shape.py` | 新增(已 `git add`,未 commit) | 8 个用例,合成管线夹具,断言 mini 响应键集合(禁含/必含清单、OSS 值深扫、保留语义、空 evidence 默认)。 |
| `apps/wechat-mini-repair/lib/format.js` | 修改(+1/-2 行) | ① `compactEvidenceItem` 删除 `manualLink` 行(消费被删的 `document.manual_link`/`item.source_uri`,js/wxml 无下游引用);② `compactQueryResult` 的 `clarification` 改读 `data.clarification`(原读 `data.query_clarification` 与 mini 响应实际输出键 app.py:1433 不符,是导致 result 页提示从不渲染的死读——属"展示层同步"要求内,非新功能)。 |

收紧后 `/mini/query` 响应形状(冻结):

- 顶层键:`question / trace_id / answer_mode / verification / clarification / evidence`
- `verification`:`status / confidence / evidence_count / issues`
- evidence 项:`title / source_file / page_start / page_end / text / page_image_notice / page_images / document`
- `document`:`title / source_file / brand / model / year / system / doc_type`
- `page_images` 项:`page / label / url`(空 url 项丢弃,label 缺省回退"第 N 页")

即:不再含 `source_uri`、`manual_link` 及任何 `oss://` 内部路径、内部 id
(document_id/chunk_id/material_unit_id 等)与检索内部字段(score/matched_terms/metadata 等);
页码、来源/手册标题、证据原文、页面预览可用性(page_images + page_image_notice)全部保留。

边界合规:`git status --porcelain` 仅上述三项(+豁免未跟踪项 `.s4/`、`.venv`、
`apps/client-web/node_modules`);`docs/design/**`、`packages/fleet_control/**`、
`reports/**`、登记表零改动;未联网、未安装依赖、未触发真实云服务。

## 二、新增/修改的测试

新增 `services/api-query/tests/test_mini_response_shape.py`(unittest,8 用例,合成响应夹具,
不起 HTTP 服务、不依赖 `data/local-pipeline-demo/*.chunks.jsonl`):

1. `test_top_level_key_set_is_frozen` — 顶层键集合相等断言(必含+禁含一体,禁含含
   `material_units/filters/query_intent/core_entities/suggested_filters/relaxed_from_filters/documents`)。
2. `test_verification_subtree_keys` — verification 子键冻结且值透传正确。
3. `test_evidence_item_key_set_is_frozen` — evidence 项键集合相等;显式断言不含
   `source_uri/chunk_id/material_unit_id/document_id/manual_link`。
4. `test_document_key_set_is_frozen` — document 子键冻结(天然禁含 manual_link/各 *_source_uri)。
5. `test_page_image_key_set_is_frozen` — page_images 项键冻结;空 url 项被丢弃;label 缺省回退。
6. `test_no_oss_internal_paths_anywhere` — 全树深扫:任何键不得属于禁含嵌套键清单(13 个内部键);
   evidence 子树内任何 str 值不得含 `"oss://"`。
7. `test_keeps_page_numbers_text_title_and_notice` — 保留语义:页码/原文/标题/页图提示/clarification 透传。
8. `test_empty_evidence_defaults_answer_mode` — 空 evidence → `insufficient_evidence`,顶层键集合仍冻结。

既有测试零修改(含 `test_api_query.py`,未动)。

## 三、验收命令及结果(修复收尾阶段独立重跑,逐条)

工作目录:`/home/hj/projects/rka-s4-runs/s4-B-PT-10`。

1. **新增形状测试**
   `.venv/bin/python -m unittest services/api-query/tests/test_mini_response_shape.py -v`
   → `Ran 8 tests ... OK`,**exit=0**。(实现阶段先红后绿记录:改前 3 失败恰为
   `source_uri`/`manual_link`/oss 深扫用例,改后全绿。)
2. **既有 api-query 套件(逐文件,9 个 `test_*.py` 全量)**

   | 文件 | exit | 结论 |
   | --- | --- | --- |
   | test_catalog_cache.py | 0 | OK |
   | test_catalog_tree.py | 0 | OK |
   | test_full_scope_catalog.py | 0 | OK |
   | test_manual_outline.py | 0 | OK |
   | test_mini_response_shape.py | 0 | OK(新测试) |
   | test_raw_docs.py | 0 | OK |
   | test_selected_vehicle_scope.py | 0 | OK |
   | test_technical_card.py | 0 | OK |
   | test_api_query.py | **1** | **预存失败,非本改动引入(证据见下)** |

   `test_api_query.py` 失败点:模块导入期(test_api_query.py:63-64)
   `LocalRetriever.from_jsonl(data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl)`
   抛 `FileNotFoundError`——该文件既不在 git 跟踪内也不在磁盘上,超出允许改动路径。
   **基线对照(收尾阶段重做)**:`git archive HEAD` 解出未改动副本至 /tmp,同一 `.venv`
   运行同一命令 → 同样 `FileNotFoundError`,**exit=1**。导入期数据缺失与函数体内两行
   删除无因果;其余文件工作树与基线逐文件一致全绿。**既有套件零新增失败成立。**
3. **原 mini 断言兼容性直调**(test_api_query.py:518-542 无法导入,抽取其断言直调
   `_mini_query_response`,补 `packages/retriever` 路径)
   → `original mini assertions still pass`,**exit=0**;输出 evidence 项键为收紧后
   8 键白名单,无 `source_uri`/`manual_link`。
4. **展示层**
   `node --check apps/wechat-mini-repair/lib/format.js` → **exit=0**;
   `grep -rn "source_uri\|manual_link" apps/wechat-mini-repair --include="*.js" --include="*.wxml"`
   → 无匹配,**exit=1(无匹配即预期通过)**——被删字段在小程序内零引用。
   (实现/审查阶段另做过进程外 node 冒烟:compactQueryResult 全链,clarification 映射、
   pageImages 以 apiBase 拼接等断言全过,exit=0。)
5. **改动面复核**
   `git status --porcelain` → 仅 ` M apps/wechat-mini-repair/lib/format.js`、
   ` M services/api-query/src/api_query/app.py`、`A  services/api-query/tests/test_mini_response_shape.py`;
   `git diff --cached --name-status` → 仅 `A` 该测试文件;`git diff --stat` → 2 文件
   +1/-4。全部落在允许 glob 内。

## 四、未尽事项

1. `test_api_query.py` 因缺未跟踪数据文件 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
   在本工作树无法整体执行(预存环境问题;该路径超出允许改动范围,未越界补数据)。
   其 mini 断言已抽取直调复验兼容;后续会话补齐该文件后应能全绿。
2. 小程序包内无 JS 测试基建(且不宜在包内新增测试目录污染包),展示层验证方式为
   `node --check` + 进程外 node 冒烟 + grep 守卫。
3. 新测试为键集合相等断言(形状冻结语义):后续给 mini 响应合法新增字段会先红,
   属任务预期行为,提醒后续会话知悉。
4. `format.js` 的 `normalizePageImages` 未在客户端二次丢弃空 url 项——服务端已丢弃
   (`app.py` 内 `if not url: continue`),双重防御非规格要求,未加。
5. 按任务边界:未 commit、未 push;新测试文件仅 `git add` 暂存。

## 五、最终结论

**任务完成。** 复核(review.md)全通过、收尾阶段零代码改动;四项验收要求——
① mini 响应收紧(不含内部 id/OSS 内部路径,白名单式构造)②展示层同步
③新形状测试(键集合禁含/必含断言,合成夹具)④既有 api-query 套件零新增失败
(含基线对照证据)——全部满足;硬性边界(路径白名单、禁 commit/push/联网/装依赖/
触云、敏感目录零改动、新文件已暂存)全部合规。
