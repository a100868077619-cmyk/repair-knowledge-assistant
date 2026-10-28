# PT-05 技术卡五状态诚实性回归加固 — 完成报告

- 日期:2026-10-27
- 工作树:`s4-A-PT-05`(HEAD 游离,基线 commit `3682f2c`)
- 任务:新建 `services/api-query/tests/test_technical_card_failure_semantics.py`
  固化失败映射矩阵(PT-05,frozen);基线红允许 `app.py` 最小修复。
- 状态:**完成**。新测试 10/10 绿;既有 api-query 套件零新增失败。

## 一、改动清单

| 路径 | 类型 | 内容 |
|---|---|---|
| `services/api-query/tests/test_technical_card_failure_semantics.py` | 新增(已 `git add` 暂存,未 commit) | 失败映射矩阵回归,10 个用例,夹具全部合成 |
| `services/api-query/src/api_query/app.py` | 修改(+14/−2,未暂存) | 最小修复两处(见下) |

`app.py` 最小修复(仅因基线红而做,探针证实基线行为:索引缺失 → 200 + originals `missing` 伪报;索引损坏 → 200 + 卡级 error,均非 HTTP 500):

1. `_load_raw_docs_index()`(`app.py:2606` 附近):索引文件缺失时由
   `return []` 改为 `raise RuntimeError("raw docs index missing: …")`。
   缺索引是服务端故障,不再是"空结果集"。
2. `_technical_card_payload()` originals 分支(`app.py:1793` 附近):索引
   加载单列 try,任何加载异常包成 `RuntimeError("原件索引缺失或不可读: …")`
   上抛 → 端点 `except Exception` 分支映射 **HTTP 500**。包成 RuntimeError
   的关键原因:损坏 JSON 的 `JSONDecodeError` 是 `ValueError` 子类,若裸放
   会被端点 `except ValueError` 错映射为 **400**。其余 originals 错误仍保持
   原卡级 section-error 行为(2026-10-18 批次不变量)。

副作用说明:`/raw-docs/search` 端点共用该 loader,索引缺失时从
"200 空结果"变为 500(经其 `except Exception` 分支)——与 NEXT_STEPS
2026-10-09 #4"index missing must map to error, never missing"一致;
无既有测试依赖旧行为(已 grep 验证)。

## 二、测试与矩阵覆盖

新文件 5 个测试类 / 10 用例:

| 矩阵行 | 用例 |
|---|---|
| 索引缺失 → error(HTTP 500,不得伪报 missing) | `IndexFailureIsHttpErrorTest.test_missing_index_is_http_500_not_a_missing_card`;payload 级 `test_index_faults_raise_runtime_error_not_value_error`(missing 腿) |
| 索引不可读(损坏 JSON)→ error(HTTP 500) | `…test_unreadable_index_is_http_500_not_a_missing_card`;payload 级 RuntimeError 用例(corrupt 腿) |
| 索引损坏恢复无需重启 | `CorruptIndexRecoveryTest.test_repaired_index_serves_next_request_without_restart`(同一 HTTP 服务器实例:损坏 → 500,修复 + mtime 提升 → 200 ready)、`test_payload_recovers_after_index_repair`(mtime 缓存失效) |
| OSS 授权失败 → restricted | `OssAccessFailureIsRestrictedTest.test_oss_tool_unavailable_maps_to_restricted`、`test_configured_but_broken_cli_maps_to_restricted`(经 `ALIYUN_CLI` 环境变量指向不存在的 CLI) |
| 无匹配 → missing | `NoMatchWithReadableIndexIsMissingTest.test_readable_index_without_scope_match_is_honest_missing`(索引可读 + 仅跨车辆行 → 唯一合法 missing) |
| 严格车型 scope 不放宽 | `StrictVehicleScopeTest.test_pipeline_receives_strict_filters_with_relaxation_disabled`(payload 捕获:auto_relax/auto_override=False、filters 精确)、`test_cross_vehicle_chunk_never_fills_evidence_at_http_level`(BYD 块文本强相关也不得凑数;brand/model/doc_type 三键不得放宽丢弃) |

落地口径(文件 docstring 已写明):技术卡逐请求从磁盘加载的索引是原件
索引(`RAW_DOCS_INDEX_PATH`,mtime 缓存);检索块索引启动时一次性载入,
不在逐请求失败面内。OSS"授权失败"在本地演示中以 CLI/凭证不可达为合成
等价物(卡片路径只做存在性检查,从不执行云子进程)。

夹具全部合成:临时 chunks.jsonl、临时 index.jsonl、伪造 OSS CLI stub、
埃安 V / 比亚迪唐(行)与比亚迪秦(块)合成数据;车辆身份沿用仓库已提交
目录种子(与既有 `test_technical_card.py` 同口径,离线本地文件)。

## 三、验收命令及结果

1. 新测试(设计文档验收命令,原样):
   `.venv/bin/python -m unittest services/api-query/tests/test_technical_card_failure_semantics.py`
   → 修复前 **FAILED (failures=7)**(基线红证据);修复后
   **Ran 10 tests / OK,exit=0**。
2. 与既有技术卡套件同进程:
   `.venv/bin/python -m unittest services/api-query/tests/test_technical_card.py services/api-query/tests/test_technical_card_failure_semantics.py`
   → **Ran 23 tests / OK,exit=0**(共享模块状态互不污染)。
3. api-query 既有套件逐文件(除 test_api_query.py,见"未尽事项"):
   test_catalog_cache 5/OK、test_catalog_tree 5/OK、test_full_scope_catalog
   4/OK、test_manual_outline 7/OK、test_raw_docs 14/OK、
   test_selected_vehicle_scope 4/OK、test_technical_card 13/OK——全绿,
   **零新增失败**。
4. AGENTS.md 广域回归集(catalog/chunker/retriever/verification/
   fc-oss-ingest/cloud_parse_worker):Ran 79,**FAILED (errors=5)**——
   5 个 error 全部位于 `packages/retriever/tests/test_local_retriever.py`,
   均为读取同一缺失演示数据文件
   `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
   (FileNotFoundError)。该文件 git 从未跟踪,失败点在测试文件自身
   setUp,与本次改动无关(本次未触碰 packages/)。

## 四、未尽事项

1. `services/api-query/tests/test_api_query.py` 在本工作树无法收集:模块
   导入第 64 行读取上述缺失演示数据文件即抛 FileNotFoundError(先于任何
   用例执行)。属环境性基线红:已用零 api_query 参与的独立复现证实
   (直接 `LocalRetriever.from_jsonl(缺失路径)` 同样报错)。如需本工作树
   全绿,需先补该演示数据(超出本任务允许改动路径,未动)。
2. `/raw-docs/search` 缺索引行为随 loader 修复从 200 空结果变为 500
   (诚实化方向);如需为该端点单独立回归用例,属后续任务。
3. 未 commit / 未 push / 未安装依赖 / 未触发云服务,遵守任务边界;
   `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表
   均未触碰。
