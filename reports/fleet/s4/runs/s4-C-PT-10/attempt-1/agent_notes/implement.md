# 实现阶段报告:收紧 /mini/query 响应字段 + 小程序展示层同步

阶段:实现。依据 `.s4/plan.md`(冻结规格),按 §4 顺序执行,先红后绿。

## 改动清单(全部在允许路径内)

| 文件 | 类型 | 内容 |
|---|---|---|
| `services/api-query/src/api_query/app.py` | 修改 | `_mini_evidence_item`(现 app.py:1438 起)删除两行:顶层 `"source_uri": item.get("source_uri")` 与 document 子字典 `"manual_link": document.get("manual_link")`。收紧后 evidence item 键集合精确为 `{title, source_file, page_start, page_end, text, page_image_notice, page_images, document}`,document 子字典精确为 `{title, source_file, brand, model, year, system, doc_type}`。 |
| `services/api-query/tests/test_mini_response_shape.py` | 新增(已 git add,未 commit) | 9 个用例,全部经由 `_mini_query_response` 断言键集合/禁含清单/值级 oss:// 扫描/保留内容/回退/insufficient 分支。 |
| `apps/wechat-mini-repair/lib/format.js` | 修改 | ① 删除 `manualLink` 视图模型字段(取值链 `document.manual_link → item.source_uri` 两字段均已删,且无渲染点);② `clarification: data.query_clarification` → `data.clarification`(mini 响应实际键名,修正死分支)。 |

净 diff:`app.py -2 行`、`format.js 3 行变更(-2/+1)`,合计 `1 insertion(+), 4 deletions(-)`。

### 说明:`_mini_query_response` 零改动

实现中确认顶层结构(`question/trace_id/answer_mode/verification/clarification/evidence`)
本就不含内部字段,plan §2.1 预判成立——未触碰该函数,收紧全部落在 `_mini_evidence_item`。
app.py 其余函数(`_document_registry_summary`、`_document_summary_from_evidence`、
`_run_query_pipeline` 等)均未改动,完整 `/query` 响应合法保留内部字段。

## 测试:先红后绿

- 新测试单跑(改动前):`Ran 9 tests / FAILED (failures=3)`,退出码 1。
  红点恰为 plan 预测的用例 3(evidence 多 `source_uri`)、4(document 多
  `manual_link`)、6(值级 `oss://` 泄漏);其余 6 例(顶层键、verification 键、
  page_images 键、保留内容、文件名回退标题、空 evidence 分支)全绿。
- 改动后单跑:`Ran 9 tests / OK`,退出码 0(9/9 绿)。

## 验收命令及结果(逐条)

| # | 命令 | 结果 | 退出码 |
|---|---|---|---|
| 1 | `.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"`(改动前基线) | `Ran 53 tests / FAILED (errors=1)`,唯一 error 为 `test_api_query` 模块导入期 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(git-ignore fixture 本工作树不存在,既有问题,与本任务无关) | 1 |
| 2 | 同上 `-p "test_mini_response_shape.py"`(改 app.py 前) | `Ran 9 tests / FAILED (failures=3)`,红点=用例 3/4/6,符合先红预期 | 1 |
| 3 | 同上(改 app.py 后) | `Ran 9 tests / OK` | 0 |
| 4 | `node --check apps/wechat-mini-repair/lib/format.js` | 语法通过 | 0 |
| 5 | `grep -rn "manual_link\|manualLink\|source_uri\|sourceUri\|query_clarification" apps/wechat-mini-repair/ --include="*.js" --include="*.wxml" --include="*.json"` | 无匹配(展示层零残留引用) | 1(grep 无匹配的正常退出码) |
| 6 | 同 1(改动后全套件回归) | `Ran 62 tests / FAILED (errors=1)`(53 基线 + 9 新增);唯一 error 与基线完全同一(同一 fixture 导入错误),新增 9 例全绿 → **零新增失败** | 1 |
| 7 | `git status --porcelain -- services/ apps/wechat-mini-repair/` | 仅 `M apps/wechat-mini-repair/lib/format.js`、`M services/api-query/src/api_query/app.py`、`A services/api-query/tests/test_mini_response_shape.py`(已 add 未 commit) | 0 |

未执行任何 git commit/push、联网下载、依赖安装、真实云服务调用。

## 未尽事项

- `test_api_query.py` 在本工作树因缺 git-ignore 的
  `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl` 无法导入(基线即如此,
  且该文件不在允许路径,无法补建)。其 mini 相关断言(title/document/text 必含、
  page_images url 透传、`document.title == "manual"` 文件名回退)已由新测试用例
  5/7/8 等价钉住。
- 小程序侧无 JS 测试设施,展示层以 `node --check` + 全量 grep 残留扫描收口
  (plan R4 对策)。
