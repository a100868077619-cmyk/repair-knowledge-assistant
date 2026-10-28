# 实现报告:文档删除全链守卫测试(S4-B-PT-17,实现阶段产物)

日期:2026-10-27。实现完全按 `.s4/plan.md` 执行,规格未重释。

## 1. 交付物(全部落在允许路径内,均已 `git add` 暂存、未 commit)

| 路径 | 类型 | 说明 |
|---|---|---|
| `services/api-query/tests/fixtures/delete_chain_workspace/` | 新增 16 个夹具文件 | 伪仓库根目录树(registry 2 条记录 / web-parse-latest 8 / cloud-parse-worker 1 / cloud-search 6),测试内 `shutil.copytree` 到临时目录演练,不触碰真实 `data/` |
| `services/api-query/tests/test_document_delete_chain.py` | 新增测试模块 | 6 个用例,自包含(sys.path 注入仅 retriever 包与 api-query/src) |
| `services/api-query/src/api_query/app.py` | 最小修复 | 仅重写 `_delete_document` 的记录解析块(原 app.py:4012-4024,13 行换 13 行) |

app.py 修复内容:`document_id` 与 `source_uri` 各自在 registry 命中且指向**不同记录**时抛
`ValueError`(HTTP 层已映射 400);否则 `uri_record or id_record` 解析(source_uri 优先,规格①);
均未命中保持原 `FileNotFoundError`(404)。既有 id-only 用法(`test_api_query.py:241/:374`
的调用形态)走 `uri_record is None` 分支,行为与改前逐字等价。

## 2. 先红后绿证据

**红(改 app.py 前,新套件 6 用例)**:
- `test_rejects_document_id_source_uri_mismatch` FAIL:`AssertionError: ValueError not raised`
  (现状代码静默删除 keep 记录并返回 deleted);
- `test_http_delete_rejects_mismatched_pair` FAIL:`AssertionError: 200 != 400`;
- 其余 4 例(①直连、②四类清理、③重建余量可查、①HTTP)ok —— 与 plan §4 预测一致,
  证明"基线即红"且红点仅限规格④。

**绿(改 app.py 后)**:6/6 OK。

## 3. 云调用零触发防护(三层 + 兜底断言)

夹具内放置与 `source_file` 同名的本地源 PDF(本地命中即不下载)→ 一律 `purge_oss=False` →
`patch("api_query.app._download_oss_uri_to_local", return_value=None)` →
`patch("api_query.app.subprocess.run", side_effect=记录并AssertionError)`,且
`_workspace()` 退出时断言记录器零调用。全程无 aliyun CLI、无网络。

## 4. 验收命令及结果(逐条退出码)

| # | 命令 | 结果 | 退出码 |
|---|---|---|---|
| 1 | `.venv/bin/python -m unittest services/api-query/tests/test_document_delete_chain.py` | Ran 6 tests, OK(修复前同命令:failures=2,即 §2 红证据) | 0 |
| 2 | `.venv/bin/python -m unittest`(test_catalog_cache / test_catalog_tree / test_full_scope_catalog / test_manual_outline / test_raw_docs / test_selected_vehicle_scope / test_technical_card) | Ran 52 tests, OK(改动前基线同为 52 OK) | 0 |
| 3 | `.venv/bin/python -m unittest services/api-query/tests/test_api_query.py` | 改动前后均同一失败:import 阶段 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`(本工作树 data/ 仅 benchmark/,预先存在的环境性失败,先于任何被改代码,非新增失败) | 1(前后一致) |
| 4 | `git diff --check` | 干净 | 0 |

## 5. 边界合规

- 改动仅落在三个允许 glob;`docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表零触碰;
- 无 commit / push / 联网 / 装依赖 / 真实云服务;
- 新增文件 17 个(16 夹具 + 1 测试)均已暂存。注:仓库 `.gitignore:19` 的 `data/` 规则
  (未锚定)会吞掉夹具的 `data/` 子树,故夹具用 `git add -f` 纳入(仅 add,未 commit);
  `.gitignore` 本身未改(属越界路径);
- 真实 `data/` 未被测试进程写入(`data/benchmark/web_repair_acceptance_cases.jsonl`
  的较早 mtime 来自 `packages/eval` 相关历史运行,唯一引用方 `packages/eval/tests/test_eval_cases.py`
  本次未执行)。

## 6. 未尽事项

- `test_api_query.py` 在本工作树不可运行(缺演示数据),建议在主仓
  `/home/hj/projects/repair-knowledge-assistant` 复跑一次以最终确认零回归;
- 夹具 `data/` 依赖 `git add -f` 暂存,后续若有人重新 `git add` 该目录需注意 ignore 规则。
