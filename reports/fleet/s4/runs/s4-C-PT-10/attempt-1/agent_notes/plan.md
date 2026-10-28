# 计划:收紧 /mini/query 响应字段(mini 契约去内部化)+ 小程序展示层同步

阶段:规划(只读分析)。本阶段除本文件外未改动任何文件。

## 1. 任务理解(冻结规格,不重释)

- 收紧对象:仅 `services/api-query/src/api_query/app.py` 中的 `_mini_*` 函数族
  (`_mini_query_response` app.py:1416、`_mini_evidence_item` app.py:1438)。
- 目标:mini 响应**不含**内部 material-unit id、OSS 内部路径(`oss://...`)等字段;
  **保留**页码、来源/手册标题、证据原文、页面预览可用性(page_images/page_image_notice)。
- 展示层同步:`apps/wechat-mini-repair` 不再依赖被删除的字段。
- 新测试 `services/api-query/tests/test_mini_response_shape.py`:用合成响应夹具断言
  响应键集合(必含清单 + 禁含清单)。
- 既有 api-query 套件零新增失败。

### 现状泄漏点(已核实)

`_mini_evidence_item` 当前输出键:
`title, source_file, source_uri, page_start, page_end, text, page_image_notice,
page_images, document{title, source_file, brand, model, year, system, doc_type, manual_link}`

- 顶层 `source_uri`:来自 chunk 的 OSS 内部 URI(如
  `oss://repair-knowledge-dev/raw/brand/byd/.../xxx.pdf`)→ **删除**。
- `document.manual_link`:`_document_registry_summary`(app.py:1331)取
  `manual_link or canonical_source_uri or source_uri`;回退路径
  `_document_summary_from_evidence`(app.py:1401-1413)直接把 `manual_link` 置为
  `source_uri` → 两者都是 OSS 内部路径 → **删除**。
- material-unit id / chunk_id / document_id / score / matched_terms:当前 mini 输出
  **并未**包含(收紧属回归护栏,测试禁含清单防将来回潮)。
- `_mini_query_response` 顶层(question/trace_id/answer_mode/verification/clarification/
  evidence)不含内部字段,`clarification` 仅含 message 类字段(app.py:4567-4607),
  无 URI 泄漏 → **顶层结构不动**,收紧全部落在 `_mini_evidence_item`。

### 既有约束(不可改 test_api_query.py,它不在允许路径)

- `test_api_query.py:493-516`(mini 轻量 payload)要求 evidence 含
  `title/document/text` —— 兼容。
- `test_api_query.py:518-542`(page_images 整形)要求
  `evidence[0].page_images[0].url` 透传、无 document 时 `document.title ==
  Path("manual.pdf").stem == "manual"`(走 `_document_summary_from_evidence` 回退)
  —— 保留这两个行为。
- **本工作树环境事实(已实测)**:`data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
  为 git-ignore 文件且不存在,`test_api_query.py` 在模块导入期即失败。
  全套件基线(2026-10-27 实测):
  `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"`
  → **Ran 53 tests, FAILED (errors=1)**,唯一 error 即上述导入错误。
  "零新增失败" = 改动后同为仅此 1 个既有 error,且新测试全绿。

## 2. 要新建/修改的文件(逐个)

### 2.1 修改 `services/api-query/src/api_query/app.py`(仅 `_mini_evidence_item`)

收紧后 evidence item 键集合(精确):

```
title, source_file, page_start, page_end, text,
page_image_notice, page_images, document
```

- 删除顶层 `source_uri` 键。
- `document` 子字典删除 `manual_link`,保留
  `{title, source_file, brand, model, year, system, doc_type}`。
- 其余逻辑(title 回退链 `document.title → source_file → "维修资料页面"`、
  page_images 的 page/label/url 整形、`_safe_int` 页码标签)不变。
- **不触碰** app.py 其他任何函数(尤其 `_document_summary_from_evidence`、
  `_document_registry_summary`、`_run_query_pipeline` —— 完整 `/query` 响应
  合法保留内部字段)。
- `_mini_query_response` 预计零改动(顶层已合规);若实现时确认零改动,在
  final.md 说明。

### 2.2 新建 `services/api-query/tests/test_mini_response_shape.py`(需 git add,不 commit)

纯单元测试,不启服务、不依赖 `data/` 任何文件(规避本工作树缺失 fixture 的坑):
- 文件头镜像 `test_api_query.py:15-17` 的 sys.path 处理:
  `ROOT = Path(__file__).resolve().parents[3]`,插入
  `packages/retriever` 与 `services/api-query/src`(后者依赖前者的
  `retriever` 包,已实测必须同时插入)。
- 只导入并经由 `_mini_query_response` 断言(对 `_mini_evidence_item` 的覆盖经由
  其调用完成)。
- 详见 §3。

### 2.3 修改 `apps/wechat-mini-repair/lib/format.js`(展示层同步,共 2 处)

已全量 grep 核实:小程序内对被删字段的引用只有 format.js:52 一处;WXML 不渲染
`manualLink`。

- **format.js:52**:删除 `manualLink` 视图模型字段(其取值链
  `document.manual_link → item.source_uri` 两个字段都被删,且无任何渲染点)。
- **format.js:73**:`clarification: data.query_clarification || null` 改为
  `data.clarification || null` —— mini 响应实际键名是 `clarification`
  (app.py:1433),当前读 `query_clarification` 恒为 null,result 页 WXML:7 的
  `result.clarification.message` 一直是死分支。此为展示层与 mini 契约的同步修正,
  新测试会把顶层键集合钉死为含 `clarification`。

不改其他小程序文件(query 页、result 页、image-viewer、api.js、state.js 均不引用
被删字段,已逐一核实)。

### 2.4 新建 `.s4/final.md`(实施阶段收尾,按外层任务要求)

## 3. 测试设计(先红后绿)

夹具:模块级构造 `synthetic_pipeline_payload()` —— 单个 evidence 输入项,故意
塞满易漏字段:`chunk_id`、`material_unit_id`、`material_unit{...}`、`score`、
`matched_terms`、`source_uri="oss://repair-knowledge-dev/raw/.../tang-chassis.pdf"`,
以及 registry 风格 `document`(含 `document_id`、`manual_link` /
`canonical_source_uri` / `original_source_uri` 均为 `oss://...`);保留字段给真实
值:`source_file="tang-chassis.pdf"`、`page_start=7`、`page_end=8`、`text` 原文、
`page_image_notice`、`page_images=[{page:7,url:"/page-images/demo/page-0007.png",
label:"Page 7"}]`。另备:无 `document` 键的 evidence 项(触发文件名回退)、
空 evidence + clarification 的 payload(触发 insufficient 分支)。

测试用例(全部经由 `_mini_query_response`):

| # | 用例 | 断言 | 红/绿(对当前代码) |
|---|------|------|------|
| 1 | 顶层键集合 | `set(keys) == {question, trace_id, answer_mode, verification, clarification, evidence}` | 绿(钉住面) |
| 2 | verification 键集合 | `set == {status, confidence, evidence_count, issues}` | 绿 |
| 3 | evidence item 键集合 | 精确等于 `{title, source_file, page_start, page_end, text, page_image_notice, page_images, document}`;并对禁含清单逐个 `assertNotIn`(source_uri、material_unit_id、material_unit、chunk_id、document_id、score、matched_terms,失败信息可读) | **红**(当前多 `source_uri`) |
| 4 | document 子字典键集合 | 精确等于 `{title, source_file, brand, model, year, system, doc_type}`;禁含 manual_link、canonical_source_uri、original_source_uri、document_id | **红**(当前多 `manual_link`) |
| 5 | page_images 条目键集合 | `{page, label, url}`,url 仍为 `/page-images/...` 相对预览地址 | 绿 |
| 6 | OSS 路径零泄漏(值级) | `json.dumps(resp, ensure_ascii=False)` 中不含 `"oss://"` 子串(夹具在每个易漏输入位都埋了 `oss://`,含无 document 回退项) | **红**(当前 source_uri/manual_link 携带 oss://) |
| 7 | 保留内容 | page_start==7、page_end==8、title==手册标题、document.title 同、text 原文逐字保留、page_image_notice 保留 | 绿 |
| 8 | 无 document 回退标题 | `document.title == "tang-chassis"`(Path stem,兼容既有 test_api_query.py:542 行为契约) | 绿 |
| 9 | 空 evidence 分支 | `answer_mode == "insufficient_evidence"`、`evidence == []`、clarification 原样透传 | 绿 |

先红点 = 用例 3、4、6(当前实现即漏);其余用例钉住"必含/保留"面,防收紧过度。

## 4. 实施顺序、验收与风险

### 顺序(实施阶段)

1. 写 `test_mini_response_shape.py` → 单跑
   `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_mini_response_shape.py"`
   → 确认红点恰为用例 3/4/6(先红)。
2. 改 `_mini_evidence_item` → 重跑 → 9 例全绿(后绿)。
3. 改 `apps/wechat-mini-repair/lib/format.js` → `node --check` 语法校验
   (node v22 已就位)。
4. 全套件回归:`.venv/bin/python -m unittest discover -s services/api-query/tests
   -p "test_*.py"` → 与基线对比:仍为仅 1 个既有导入 error(test_api_query 缺
   git-ignore fixture),新增测试全绿,零新增失败。
5. `git add services/api-query/tests/test_mini_response_shape.py`(只 add 不 commit)。
6. 写 `.s4/final.md`(改动清单、测试、逐条验收命令+退出码/结论、未尽事项)。

### 风险与对策

- **R1 既有 mini 测试回归**:test_api_query.py 不可改且本工作树跑不起来(缺
  fixture)。对策:新测试 5/7/8 显式钉住该文件依赖的三个行为(url 透传、
  title/text 保留、文件名回退标题),等价覆盖其 mini 断言;验收时以"基线 1 error
  前后一致"判定。
- **R2 新测试误依赖环境**:禁止读取 `data/local-pipeline-demo`;夹具全部合成,
  不 import test_api_query,不启 HTTP 服务。
- **R3 收紧过度/不足**:用"精确键集合相等 + 禁含清单 + oss:// 值级扫描"三层
  断言双向锁死;`source_file`(人类可读文件名,引用展示"来源:")与
  `/page-images/...`(本服务自有预览端点)明确不属于 OSS 内部路径,保留。
- **R4 展示层残留引用**:已 grep 全量核实仅 format.js 两处;`manualLink` 无渲染
  点可直接删字段。小程序无 JS 测试设施,以 `node --check` + 逐行复核收口。
- **R5 越界**:app.py 只动 `_mini_evidence_item`(实现时若确认
  `_mini_query_response` 无需改动则不动);不碰 docs/design、packages/fleet_control、
  reports、登记表;不 commit/push/联网/装依赖。
