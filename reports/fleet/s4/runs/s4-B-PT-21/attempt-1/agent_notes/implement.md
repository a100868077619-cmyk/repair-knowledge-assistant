# 实施记录:test_query_intent_suggestions(实施阶段产物)

日期:2026-10-27。工作树:`s4-B-PT-21`。

## 产物

- 新建 `services/api-query/tests/test_query_intent_suggestions.py`(已 `git add`,未 commit)。
- `services/api-query/src/api_query/app.py`:**零改动**(`git diff` 为空)。
- `config/catalog/query_intent.schema.json`:零改动。

## 与计划的唯一偏差(夹具修正,非产品修复)

计划第二节给夹具 source_uri `oss://fixture/raw/fixture-anti-theft.pdf`。实测该形态触发
`_metadata_from_source_uri`(app.py:1254)的 raw 路径解析:`raw/<文件名>` 的第二段被当作
brand,把夹具声明的 `brand: 比亚迪` 覆写为 `fixture-anti-theft.pdf`,brand 过滤因此失配,
用例 2/3 首跑红(退出码 1)。该覆写属路径元数据装配,不在任务允许修复的"建议装配点"
(app.py:962-970 / 1082-1095 / 2359 / 2377)内,产品行为正确;故修夹具不修产品:
source_uri 改为 `oss://fixture/inbox/fixture-anti-theft.pdf`(`raw/inbox` 无路径元数据,
不覆写),chunk 与 mapping 两处同步。修后未改 app.py 一行即转绿——与计划"现行 app.py
预期已满足三条断言、零改动"的判断一致。

## 红-绿证据链(非空洞证明)

1. 最终测试 vs 未改动 app.py:`Ran 3 tests ... OK`,退出码 0。
2. 临时故意破坏(仅建议装配点:app.py:965 `if bool(payload.get("auto_override_filters"))`
   改为 `if True`,默认路径也合并建议进 filters):用例 1 红
   (`AssertionError: {'brand': '比亚迪'} != {}`,建议泄漏进 filters)、用例 2 红
   (`AssertionError: {'brand': '比亚迪'} != {'brand': '埃安'}`,用户冲突 brand 被建议改写),
   `FAILED (failures=2)`,退出码 1。
3. 完整还原:`git diff -- services/api-query/src/api_query/app.py` 为 0 行;复跑 `OK`,
   退出码 0。

## 回归

- `test_selected_vehicle_scope.py` + 新测试:7 例 OK,退出码 0。
- AGENTS.md 回归命令中数据无关的 7 套(catalog×3 / chunker / verification / cloud_parse_worker /
  fc-oss-ingest handler):57 例 OK,退出码 0。
- `test_api_query.py` 与 `test_local_retriever.py` 中 5 例在本工作树报
  `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`——`data/`
  整目录被 .gitignore(第 19 行)忽略、demo 数据从未入库,属先决环境缺失,与本次改动无关
  (改动零触及这两个文件;失败全部发生在读取该缺失文件的 setUp/用例上)。
