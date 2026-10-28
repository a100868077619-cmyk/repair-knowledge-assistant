# 实施计划:收紧 mini 响应形状(_mini_* 函数族 + 小程序展示层同步)

规划阶段产出(只读分析,2026-10-27)。执行阶段按本计划实施。

## 1. 任务理解(冻结规格,不得重释)

- 收紧对象:`services/api-query/src/api_query/app.py` 中仅 `_mini_*` 函数族
  (`_mini_query_response`、`_mini_evidence_item`)。`_handle_mini_query` 是
  `_handle_` 前缀的 handler 方法,不在改名/改动范围内,本任务也无需改它。
- 目标:`/mini/query` 响应不泄漏内部字段——material-unit id、OSS 内部路径
  (`oss://...`)等;必须保留:页码、来源/手册标题、证据原文、页面预览可用性。
- `apps/wechat-mini-repair` 展示层同步(不再消费被删字段)。
- 新测试 `services/api-query/tests/test_mini_response_shape.py`:断言响应键集合
  (禁含/必含清单),使用合成响应夹具(不起 HTTP 服务、不依赖 chunks 数据文件)。
- 既有 api-query 套件零新增失败。

### 现状泄漏点(已核实,app.py:1416-1473)

`_mini_evidence_item` 当前输出两处泄漏:

1. 证据项顶层 `"source_uri"`(值形如 `oss://repair-knowledge-dev/raw/...`)。
2. `document.manual_link`:两条来源路径均为 OSS 内部 URI——
   `_document_summary_from_evidence`(app.py:1410)直接 `manual_link = source_uri`;
   `_document_registry_summary`(app.py:1331)`manual_link or canonical_source_uri
   or source_uri`,后两者也是 oss://。仓库内无 registry 数据文件,实际可达值即
   OSS 内部路径 → 从 mini 形状中整体删除 `manual_link`。

不泄漏、无需改逻辑、只待测试锁定的部分:`_mini_query_response` 顶层仅
`question/trace_id/answer_mode/verification{status,confidence,evidence_count,issues}/
clarification/evidence`,已无 `material_units/query_intent/filters` 等内部键;
`document` 子字典已不含 `document_id`(允许清单式挑选)。

### 展示层现状(apps/wechat-mini-repair,已核实)

- 唯一消费点 `lib/format.js`:
  - L52 `manualLink: item.document.manual_link ? ... : (item.source_uri || "")`
    ——消费两个被删字段;且 `manualLink` 无任何 wxml/js 下游引用(死字段)→ 删除。
  - L73 `clarification: data.query_clarification || null` ——与 mini 响应实际键
    `clarification` 不匹配,导致 result 页 wxml L7 的 clarification 提示永远不渲染
    (既有死渲染 bug)→ 同步改为读 `data.clarification`。
- 其余文件(result 页、image-viewer 页、state.js、api.js)只用
  `sourceFile/text/pageImages/pageLabel/title/meta/snippet/pageImageNotice/verification`,
  均在保留清单内,无需改动。api.js 只打 `/mini/health` 与 `/mini/query`。

## 2. 要新建/修改的文件(逐个)

### 2.1 新建 `services/api-query/tests/test_mini_response_shape.py`(git add,不 commit)

纯单元测试,直接调用 `_mini_query_response`(内部走 `_mini_evidence_item`),
合成夹具,不依赖 `data/local-pipeline-demo/*.chunks.jsonl`(该文件在本工作树缺失,
见 §4 风险 1)。文件结构:

- 头部:`from __future__ import annotations`;sys.path 引导照抄
  `test_api_query.py` L15-17(`ROOT = parents[3]`,插入 `packages/retriever` 与
  `services/api-query/src`);`from api_query.app import _mini_query_response`。
- 模块级常量:
  - `FORBIDDEN_TOP_LEVEL_KEYS = {"material_units","filters","query_intent","core_entities","suggested_filters","relaxed_from_filters","documents"}`
  - `TOP_LEVEL_KEYS = {"question","trace_id","answer_mode","verification","clarification","evidence"}`
  - `EVIDENCE_ITEM_KEYS = {"title","source_file","page_start","page_end","text","page_image_notice","page_images","document"}`
  - `DOCUMENT_KEYS = {"title","source_file","brand","model","year","system","doc_type"}`
  - `PAGE_IMAGE_KEYS = {"page","label","url"}`
  - `FORBIDDEN_NESTED_KEYS = {"source_uri","canonical_source_uri","original_source_uri","manual_link","document_id","chunk_id","chunk_type","material_unit_id","material_unit_count","object_key","score","matched_terms","metadata"}`
- 辅助:
  - `_synthetic_pipeline_payload()`:模拟完整 `/query` 管线输出——顶层带满
    内部键(filters/query_intent/material_units/...),evidence 项带
    `chunk_id/score/matched_terms/source_uri/material_unit_id` 等内部字段、
    `page_images`(含一个 url 为空的项,验证空 url 被丢弃)、
    `document`(带 document_id/manual_link=oss://.../canonical_source_uri/
    original_source_uri/source_uri)、`page_image_notice`;verification 带
    issues;`query_clarification` 带消息。
  - `_iter_key_values(node)`:递归产出 (key, value),供深扫描。
- 测试用例(全部针对 `_mini_query_response` 的返回值):
  1. `test_top_level_key_set_is_frozen`:`set(payload) == TOP_LEVEL_KEYS`
     (相等断言,同时覆盖必含与禁含),并断言 FORBIDDEN_TOP_LEVEL_KEYS 与之不相交。
  2. `test_verification_subtree_keys`:`set(payload["verification"]) ==
     {"status","confidence","evidence_count","issues"}`,值逐项透传正确。
  3. `test_evidence_item_key_set_is_frozen`:`set(evidence_item) ==
     EVIDENCE_ITEM_KEYS`;显式 `assertNotIn` FORBIDDEN_NESTED_KEYS 中的代表键
     (source_uri/chunk_id/material_unit_id/document_id/manual_link)。
  4. `test_document_key_set_is_frozen`:`set(evidence_item["document"]) ==
     DOCUMENT_KEYS`(相等断言天然禁含 manual_link/document_id/*_source_uri)。
  5. `test_page_image_key_set_is_frozen`:每个 page_images 项
     `set == PAGE_IMAGE_KEYS`;空 url 项被丢弃;page/label/url 保留且值正确
     (label 缺省时回退"第 N 页")。
  6. `test_no_oss_internal_paths_anywhere`:深扫 payload 全树——任何层级的键
     不得属于 FORBIDDEN_NESTED_KEYS;evidence 子树内任何 str 值不得包含
     `"oss://"`(verification.issues 为透传文本,不纳入值扫描范围)。
  7. `test_keeps_page_numbers_text_title_and_notice`(保留语义):
     page_start/page_end、text、title(取 document.title,缺省回退
     source_file 文件名主干)、page_image_notice 均原样保留;
     clarification 从 `query_clarification` 映射。
  8. `test_empty_evidence_defaults_answer_mode`:空 evidence 的管线负载 →
     `answer_mode == "insufficient_evidence"`,`evidence == []`,
     顶层键集合仍等于 TOP_LEVEL_KEYS。

### 2.2 修改 `services/api-query/src/api_query/app.py`(仅 `_mini_evidence_item`)

两处删除,不改其它任何函数:

- 删 `"source_uri": item.get("source_uri"),`(现 L1457)。
- document 子字典删 `"manual_link": document.get("manual_link"),`(现 L1471)。

`_mini_query_response` 保持原样(已满足收紧目标,由新测试锁定)。
不碰 `_handle_mini_query`、`/mini/health`、`_document_summary_from_evidence`、
`_document_registry_summary`(完整 `/query` 响应形状不变)。

### 2.3 修改 `apps/wechat-mini-repair/lib/format.js`

- `compactEvidenceItem`:删除 `manualLink` 行(L52,连同 `item.source_uri` 回退)。
- `compactQueryResult`:`clarification: data.clarification || null`(原 L73 读
  `data.query_clarification`,对齐 mini 响应真实键,修复死渲染)。

不新增小程序侧提交型测试文件(无 JS 测试基建;且 `apps/wechat-mini-repair` 内
新目录会被打进小程序包,project.config.json 不在合理改动内)。展示层用验收期
ad-hoc node 冒烟验证(见 §5 命令 4)。

### 2.4 工作树根写 `.s4/final.md`(执行阶段收尾)

改动清单、新增/修改的测试、验收命令逐条贴退出码/结论、未尽事项。

## 3. 测试设计(先红后绿)

- 先红:先写 2.1 测试并运行——用例 3(evidence 键集合多出 `source_uri`)、
  用例 4(document 键集合多出 `manual_link`)、用例 6(深扫命中
  `source_uri` 键与 `oss://` 值)应失败,失败信息能指认泄漏字段;
  用例 1/2/5/7/8 应当已绿(现状已满足,作为回归锁)。
- 后绿:实施 2.2 的两处删除后,新测试全绿。
- 展示层(不可先红,无测试基建):`node --check` 语法把关 + 冒烟断言
  `manualLink` 不再出现、`clarification` 正确映射。
- 既有套件:基线已录(见下),改后重跑逐文件比对,零新增失败。

## 4. 风险与顺序

风险:

1. **既有 `test_api_query.py` 本工作树预先失败**(导入期 FileNotFoundError:
   `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 缺失,data/ 仅有
   benchmark/)。该路径在允许改动范围外,不可造数据修复。对策:动手前先跑并
   记录 8 个测试文件基线(已录:test_api_query.py 导入失败,其余 7 个 OK),
   改后重跑比对——同一导入错误视为"未新增失败";其内的
   `test_mini_query_response_shapes_page_images` 断言(document.title ==
   "manual"、page_images url)与新形状兼容,已人工核验。
2. **键集合"相等断言"过紧**:后续给 mini 响应合法加字段会红——这正是本任务
   意图(形状冻结),在 final.md 中说明属预期行为。
3. **verification.issues 透传**:issues 为验证器消息文本,未做键过滤;测试值级
   `oss://` 扫描只覆盖 evidence 子树,避免对消息文本误报(夹具自制,可控)。
4. **format.js clarification 键修正属行为修复**(原来提示从不显示),与"展示层
   同步"要求一致,非越界新功能;在 final.md 中注明。
5. **小程序包污染**:不在 `apps/wechat-mini-repair` 下加测试/脚本目录,冒烟用
   进程外 `node -e` 完成。
6. **app.py 改动越界**:只删两行;验收用 git diff 复核改动仅落在
   `_mini_evidence_item` 函数体内。

实施顺序(TDD):

1. 复录基线:8 个测试文件逐个跑,保存结果(§5 命令 2)。
2. 写 `test_mini_response_shape.py` → 跑,确认按 §3 预期先红 → `git add` 该文件。
3. 改 `_mini_evidence_item`(删 `source_uri`、删 document 的 `manual_link`)
   → 新测试全绿。
4. 改 `format.js` 两处 → `node --check` + 冒烟。
5. 重跑全部既有 api-query 测试,与基线逐文件比对(零新增失败)。
6. grep 守卫:`apps/wechat-mini-repair` 内不再出现 `source_uri|manual_link`;
   `git diff --stat` 复核改动面;`git status` 确认仅预期文件变更 + 新测试已暂存。
7. 写 `.s4/final.md`(逐条贴命令与退出码/结论)。

## 5. 验收命令(执行阶段照此运行并记录)

```bash
cd /home/hj/projects/rka-s4-runs/s4-B-PT-10

# 1. 新形状测试(先红后绿,最终必须 OK)
.venv/bin/python -m unittest services/api-query/tests/test_mini_response_shape.py

# 2. 既有套件基线与复跑(逐文件;比对:仅 test_api_query.py 预先存在的导入失败)
for f in services/api-query/tests/test_*.py; do
  echo "== $f"; .venv/bin/python -m unittest "$f" 2>&1 | tail -2; done

# 3. 展示层语法与冒烟(确认无 manualLink/source_uri 残留、clarification 映射)
node --check apps/wechat-mini-repair/lib/format.js
node -e 'const f=require("./apps/wechat-mini-repair/lib/format.js"); \
  const r=f.compactQueryResult({question:"q",trace_id:"t",answer_mode:"evidence_only", \
  verification:{status:"ok",confidence:1,evidence_count:1,issues:[]}, \
  clarification:{message:"补车型"}, \
  evidence:[{title:"手册",source_file:"m.pdf",page_start:3,page_end:3,text:"原文", \
  page_image_notice:"",page_images:[{page:3,label:"第 3 页",url:"/p/3.png"}], \
  document:{title:"手册",source_file:"m.pdf"}}]},"https://x"); \
  if(!r.clarification||r.clarification.message!=="补车型")process.exit(1); \
  if("manualLink" in r.evidence[0])process.exit(2); \
  if(r.evidence[0].pageImages[0].url!=="https://x/p/3.png")process.exit(3); \
  console.log("format.js smoke OK")'

# 4. 守卫:小程序内被删字段零引用
grep -rn "source_uri\|manual_link" apps/wechat-mini-repair --include="*.js" --include="*.wxml" | grep -v node_modules
# 预期:无输出(exit 1)

# 5. 改动面复核
git status --short; git diff -- services/api-query/src/api_query/app.py apps/wechat-mini-repair/lib/format.js
```

## 6. 未尽事项(预告给 final.md)

- `test_api_query.py` 因缺 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
  无法在本工作树执行(预先存在,超出允许路径,未处理);其中 mini 相关断言已
  人工核验与新形状兼容。
- 小程序侧无自动化测试基建,展示层验证为 node 冒烟 + grep 守卫。
- 不 commit / 不 push(任务边界);新测试文件仅 git add。
