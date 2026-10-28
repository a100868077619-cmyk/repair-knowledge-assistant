# review.md — 验证审查阶段独立复核(mini 响应收紧任务)

审查日期:2026-10-27。审查者:验证审查智能体(独立于实现阶段,未改动任何实现代码)。
工作目录:`/home/hj/projects/rka-s4-runs/s4-B-PT-10`,HEAD=`3682f2c`(未移动,未 commit/push)。

## 总结论

**通过,未发现需修复的缺陷。** 任务规格的四项验收要求(响应形状收紧、展示层同步、
新形状测试、既有套件零新增失败)全部满足;硬性边界(改动路径白名单、禁 commit/push/
联网/装依赖、禁触敏感目录、新文件须暂存)全部满足。唯一失败命令
(`test_api_query.py`,exit=1)经基线对照实验证明为预先存在的环境性失败,与本改动无关。

## 一、验收命令及结果(逐条,独立重跑)

### 1. 新增形状测试

```
.venv/bin/python -m unittest services/api-query/tests/test_mini_response_shape.py -v
```

- 结果:`Ran 8 tests ... OK`,**exit=0**。
- 8 个用例全绿,覆盖:顶层/verification/evidence 项/document/page_images 五层键集合
  相等断言;禁含清单(顶层 8 个管线内部键 + 嵌套 13 个内部键含
  `source_uri`/`manual_link`/`material_unit_id`/`chunk_id`/`document_id` 等);
  evidence 子树全量深扫任何 str 值不得含 `"oss://"`;保留语义(页码/原文/标题/
  page_image_notice/clarification 透传);空 evidence → `insufficient_evidence` 且
  顶层键集合仍冻结;page_images 空 url 项丢弃、label 缺省回退。
- 夹具为合成 `/query` 形状管线载荷(携带全部应删内部字段),不起 HTTP 服务、
  不依赖缺失的 `data/local-pipeline-demo/*.jsonl`,符合规格"合成响应夹具"要求。

### 2. 既有 api-query 套件(逐文件)

| 测试文件 | 工作树 exit | 结论 |
| --- | --- | --- |
| test_catalog_cache.py | 0 | OK |
| test_catalog_tree.py | 0 | OK |
| test_full_scope_catalog.py | 0 | OK |
| test_manual_outline.py | 0 | OK |
| test_raw_docs.py | 0 | OK |
| test_selected_vehicle_scope.py | 0 | OK |
| test_technical_card.py | 0 | OK |
| **test_api_query.py** | **1** | **失败——预先存在,证据见下** |

**test_api_query.py 失败原因分析与基线对照**:

- 失败点:模块导入期 `test_api_query.py:63-64`,
  `LocalRetriever.from_jsonl(ROOT/"data"/"local-pipeline-demo"/"doc_b48_oil_service.chunks.jsonl")`
  抛 `FileNotFoundError`。该目录既不在 git 跟踪内(`git ls-files` 为空)也不在工作树磁盘上。
- 基线实验:`git archive HEAD` 解出未改动的 HEAD 副本至 /tmp,用同一 `.venv` 运行同一命令
  → **同样的 FileNotFoundError,exit=1**。失败与本次两行删除(位于 `_mini_evidence_item`
  函数体内)在因果上不可能相关(导入期数据文件缺失)。
- 其余 7 个既有文件在基线副本上同样全部 exit=0,与工作树逐文件一致。
- 结论:**既有套件零新增失败**成立;`test_api_query.py` 属环境性缺数据文件,超出允许改动
  路径,实现阶段未处理是正确行为(规格禁止越界补数据)。

**补充:原 mini 断言兼容性直调复验**(因 test_api_query.py 无法导入,其内
`test_mini_query_response_shapes_page_images`(test_api_query.py:518-542)的断言
被抽取为独立脚本直调 `_mini_query_response`):

- 结果:`original mini assertions still pass`,**exit=0**。原断言只依赖
  `page_images[0].url` 与 `document.title` 回退(`"manual"`),不引用被删字段,
  与收紧后实现兼容。输出 evidence 项残留键为收紧后的 8 键白名单,无 `source_uri`。

### 3. 展示层(apps/wechat-mini-repair)

- `node --check apps/wechat-mini-repair/lib/format.js`:**exit=0**,语法通过。
- 被删字段引用守卫:
  `grep -rn "source_uri\|manual_link" apps/wechat-mini-repair --include="*.js" --include="*.wxml"`
  → 无匹配,**exit=1(无匹配即预期通过)**。小程序 js/wxml 内对 `source_uri`/`manual_link`
  (及驼峰 `manualLink`,已人工通读 format.js 全文确认)零引用,删除消费端字段不产生悬挂引用。
- 独立 node 冒烟(/tmp,仓库外):以收紧后 mini 响应形状驱动 `compactQueryResult` 全链,
  断言 clarification 正确映射(`data.clarification`)、evidence 项无 `manualLink`、
  pageImages url 以 apiBase 正确拼接、页码/原文/标题/notice 保留:全部通过,**exit=0**。

## 二、逐条核对验收要求

1. **mini 响应不含内部 material-unit id、OSS 内部路径等字段** ✅
   - `app.py` diff 仅两处删除,均在 `_mini_evidence_item` 内:证据项顶层 `source_uri`
     (原 L1457)、document 子字典 `manual_link`(原 L1471)。
   - 通读 `_mini_query_response`(app.py:1416-1435)与 `_mini_evidence_item`
     (app.py:1438-1471):输出为白名单式构造,不透传 `material_units`/`filters`/
     `query_intent`/`core_entities`/`documents` 等管线内部结构;evidence 项与
     document 子树均无任何 id/URI/score/matched_terms/metadata 键。
     `_document_summary_from_evidence` 虽仍生成 `manual_link`/`canonical_source_uri`
     (供完整 `/query` 响应使用,不在收紧范围),但 mini 侧仅按白名单键提取,不外泄。
2. **保留页码、来源/手册标题、证据原文、页面预览可用性** ✅
   - 页码:`page_start`/`page_end`(+ page_images 项内 `page`);来源/手册标题:
     `source_file`、`title`、`document.title`;证据原文:`text`;页面预览可用性:
     `page_images`(page/label/url,空 url 项丢弃)+ `page_image_notice`。测试第 7 用例
     逐项断言上述值透传。
3. **apps/wechat-mini-repair 展示层同步** ✅
   - `format.js` diff 两处:`compactEvidenceItem` 删除 `manualLink` 行(消费被删的
     `document.manual_link`/`item.source_uri`,全文无下游引用);`compactQueryResult`
     的 `clarification` 改读 `data.clarification`。后者经核对 app.py:1433,mini 响应
     实际输出键即 `clarification`,原读 `data.query_clarification` 是从未存在的键
     (result 页提示永不渲染的死读)——修正属"展示层同步"要求内,非范围外新功能。
4. **新测试断言响应键集合(禁含/必含清单,合成响应夹具)** ✅
   - `test_mini_response_shape.py` 8 用例,五层键集合相等断言 + 顶层/嵌套禁含清单 +
     oss:// 深扫,夹具为合成管线载荷(见第一节第 1 条)。文件已 `git add`
     (`git diff --cached --name-status` → `A services/api-query/tests/test_mini_response_shape.py`)。
5. **既有 api-query 套件零新增失败** ✅(证据见第一节第 2 条,含基线对照)

## 三、硬性边界审计

- `git status --porcelain` 仅有:` M apps/wechat-mini-repair/lib/format.js`、
  ` M services/api-query/src/api_query/app.py`、`A  services/api-query/tests/test_mini_response_shape.py`
  ——全部落在允许 glob 内。`.s4/`(本文件)、`.venv`、`apps/client-web/node_modules`
  为任务说明豁免/预先存在的未跟踪项。
- `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表:零改动(status 干净)。
- 未发生 commit/push:HEAD 仍为 `3682f2c`,改动全部停留在工作树/暂存区。
- 未联网、未安装依赖、未触发云服务(审查阶段所有命令均为本地测试/静态检查;
  基线对照用 `git archive` 为本地只读对象库操作,副本建于 /tmp 且已清理)。

## 四、缺陷与修复项

**无阻塞性缺陷,无修复项。** 以下为记录性观察(非缺陷,不要求处理):

1. `test_api_query.py` 在本工作树因缺未跟踪数据文件无法整体执行(预先存在,超出允许
   改动路径)。其 mini 断言已由本审查直调复验兼容;若后续会话补齐
   `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`,该文件应能全绿。
2. 新测试为键集合相等断言(形状冻结语义):后续给 mini 响应合法新增字段会先红,
   属任务预期行为,提醒后续会话知悉。
3. `format.js` 的 `normalizePageImages` 未在客户端二次丢弃空 url 项——服务端已丢弃
   (`app.py` 内 `if not url: continue`),客户端双重防御非规格要求,不构成缺陷。
