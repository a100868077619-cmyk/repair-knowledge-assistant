# PT-07 originals-ready 证据缺口诚实性守卫 —— 实施计划(规划阶段产物)

## 1. 任务理解(冻结规格,不重释)

场景:AION V 这类车系「仅有原始件就绪、无解析文本」(raw-docs 原件索引有收录,
chunks 里没有任何该车系的解析文本)。此时技术卡必须诚实:

- 证据节(`card["evidence"]`)必须为 `missing`(严格 scope 检索已完成、零命中,
  不放宽、不凑数),绝不因原件存在而伪造证据;
- 原件节(`card["originals"]`)为 `ready` 且 ready 计数正确——`total` 必须等于
  合成 registry 中命中当前严格 scope(brand+series+doc_type+intent 关键词)的
  原件数,排除跨品牌/跨车系/跨 doc_type 诱饵;`results` 展示上限 10 但 `total`
  计全部;`card_status == "partial"`;notices 含「未经解析核验」诚实提示;
- 测试内断言零云子进程(2026-10-18 隔离口径:云边界一律 mock,广泛测试运行
  不得默认只读)——patch `api_query.app.subprocess.run`(及 `Popen`)为 mock,
  卡构建后 `assert_not_called()`。

数据口径核实(规划阶段已完成只读验证):

- 目录数据用已跟踪的 `config/catalog/vehicle_catalog.cn.full.seed.json`
  (`_resolve_vehicle_catalog_file` 优先全量种子)。`brand.aion`(埃安/AION)
  下现有测试所用的系列是裸名 `'V'`(`series.v_5c95c52d`,aliases `['V']`),
  与 `test_technical_card.py::_aion_v_series_id()` 同源;scope 归一化后
  `'aion-v'` 经「品牌名+系列名」限定名匹配该车系,AION Y / BYD 不匹配。
- 「合成 registry」指 raw-docs 原件索引(`data/raw-docs/index.jsonl` 的行结构,
  未跟踪、不得依赖):行结构以 AION V 真实 oss_key 布局为模板
  (`raw/brand/aion/series/aion-v/year/…/system/whole-vehicle/doc_type/…/…`),
  数据全部合成。
- **基线状态:绿**。已用一次性内联实验(未改任何文件)复现目标场景:
  evidence=missing、originals=ready、total=12(诱饵全排除)、results=10、
  open_state 全 `cached`、card_status=partial、notice 命中、零子进程。
  故本任务性质 = 新增回归守卫测试;**预期不改 app.py**。仅当新测试对基线
  判红时,才做 app.py 最小修复(任务规格允许)。

## 2. 新建/修改文件(逐个)

| # | 路径 | 动作 | 内容 |
|---|------|------|------|
| 1 | `services/api-query/tests/fixtures/originals_ready_registry.json` | 新建(需 git add,只暂存不提交) | 合成 registry:JSON 数组,15 行——12 行 AION V / repair_manual / 含「制动液」关键词(标题+章节,编号 00–11 保证排序确定);3 个诱饵:1×BYD repair_manual(跨品牌)、1×AION Y repair_manual(同品牌跨车系)、1×AION V wiring_diagram(跨 doc_type)。字段与现有测试夹具同构:`oss_key/brand/series/year/doc_type/chapters/title`(system 含于 oss_key,行内可不带,与 `RAW_ROWS` 一致) |
| 2 | `services/api-query/tests/test_originals_ready_gap.py` | 新建(需 git add,只暂存不提交) | 见 §3 测试设计 |
| 3 | `services/api-query/src/api_query/app.py` | 预期不改 | 仅当步骤 4 对基线判红时的最小修复;修复范围限于 `_technical_card_payload` 的 originals/evidence 节装配逻辑,不做无关重构 |

注:`services/api-query/tests/fixtures/` 目录当前不存在,随夹具文件一并创建。
`.s4/final.md` 为收尾产物(非改动产物,不 git add)。

## 3. 测试设计(先红后绿点)

测试文件结构(沿用 `test_technical_card.py` 既有约定:`unittest` +
`unittest.mock.patch.object(api_module, …)`,sys.path 注入 retriever/catalog/api-query):

```
helpers:
  _aion_v_series_id()            # 与 test_technical_card 同法:按 name_cn == 'V' 取 series_id
  _load_registry_rows()          # json.loads(fixtures/originals_ready_registry.json)
  _populate_raw_cache(cache_dir, rows)
                                 # 按 _raw_doc_open_state 的命名规则预置缓存:
                                 # sha1(oss_key) + suffix,写 1 字节假字节
                                 # → 全部 open_state == "cached",与机器上是否装
                                 #    aliyun CLI、是否有本地 raw-docs-cache 完全无关

class OriginalsReadyGapPayloadTest:   # 直接调 _technical_card_payload,fake pipeline 返回空证据
  test_only_originals_ready_keeps_evidence_missing_and_counts_ready
      scope: brand.aion + V + doc_type=repair_manual + intent_text="制动液更换"
      断言:
        evidence.status == "missing"、items == []、verification.status == "insufficient_evidence"
        evidence.filters 严格(brand 埃安 / model AION V / doc_type / system 制动系统)
        captured["auto_relax_filters"] is False、auto_override_filters is False
        originals.status == "ready"、total == 12、len(results) == 10   # 计数=全量,展示=前 10
        全部 result:series=="aion-v"、doc_type=="repair_manual"、open_state=="cached"(诱饵零泄漏)
        card_status == "partial";notice 含「未经解析核验」
      隔离(每个用例内):
        patch _load_raw_docs_index → 夹具行;patch RAW_DOCS_CACHE_DIR → 预置临时目录;
        patch _aliyun_cli_path → "/nonexistent/aliyun";
        patch.dict os.environ {USE_OSS_CATALOG:"0"}(防宿主环境污染触发 OSS 目录拉取);
        patch api_query.app.subprocess.run / subprocess.Popen 为 MagicMock → 用例末 assert_not_called()
  test_no_matching_originals_reports_missing_not_ready
      同 scope,intent_text 换成不命中任何 scoped 行的词(如"空调滤芯更换")
      断言:originals.status == "missing"、total == 0、results == []、
            message 含「未在已收录原件索引中命中」;card_status == "missing"
      (钉死五态诚实性:命中不足绝不虚报 ready/计数)
  test_scope_excludes_other_series_and_doc_types   # 可并入首用例的集合断言,若独立则:
      scope 换 doc_type=wiring_diagram + intent="制动液" → total == 1(仅 wiring 诱饵),
      证明 doc_type 严格相等过滤与计数逐 scope 正确(实施时二选一,避免重复覆盖)

class OriginalsReadyGapEndpointTest:   # HTTP 集成:POST /technical-card,走真实 _run_query_pipeline
  test_endpoint_evidence_missing_originals_ready_without_cloud_calls
      临时 chunks.jsonl 仅含 1 条 BYD(比亚迪/秦)chunk —— 即「AION V 无解析文本」
      patch.dict os.environ:RETRIEVAL_TRACE_PATH→临时、DOCUMENT_REGISTRY_PATH→临时不存在、
                            MATERIAL_MAPPINGS_PATH→临时不存在、USE_OSS_CATALOG="0"
      其余隔离同上(raw index/cache/cli/subprocess mock)
      断言:HTTP 200;evidence.status=="missing"、items==[](BYD chunk 不串车);
            originals.status=="ready"、total==12、results==10、全 cached;
            card_status=="partial";run_mock.assert_not_called()
```

先红后绿点:

- 本任务验收口径是「新集成测试全绿」+「既有套件零新增失败」,与 PT-05 不同,
  **规格未强制先红**;且规划阶段实验已证基线绿 → 该测试定位为诚实性回归守卫(钉子)。
- 红/绿判定程序(实施时执行并记录):
  1. 新测试对未改动基线运行 → 预期全绿(守卫成立);
  2. 若任何用例判红:定位是否 app.py 真实缺陷;是 → app.py 最小修复(允许路径),
     修复前先把红的现象记录进 final.md;否(测试自身写错)→ 修测试,不动 app.py;
  3. 变异自证(不提交,仅验证测试有牙齿):临时改断言期望(如 total==13)确认会红,
     或注释掉 originals 装配的关键行确认守卫能抓——实施时以一次性内联方式做,
     不留痕。
- 预期不需要 app.py 改动的依据:基线实验输出(见 §1)与现有
  `test_strict_query_never_relaxes_and_reports_missing_honestly`、
  `TechnicalCardEndpointTest` 的既有绿灯。

## 4. 风险与顺序

风险及对策:

1. **宿主环境差异**(机器上有无 aliyun CLI、有无本地 `data/raw-docs-cache`、
   有无未跟踪 `data/raw-docs/index.jsonl`):全部输入经 patch/预置缓存注入,
   open_state 确定性为 "cached",不读任何未跟踪 data/ 文件。
2. **目录种子漂移**:series 解析按 name_cn=='V' 动态取(与既有测试同风险同法),
   不硬编码 series_id。
3. **mtime 缓存干扰**(`_CATALOG_CACHE`/`_RAW_DOCS_INDEX_CACHE`):raw index
   走 patch 函数绕过;catalog 缓存键为已跟踪文件状态,无干扰。
4. **trace 写盘副作用**:endpoint 用例必须 patch RETRIEVAL_TRACE_PATH 到临时文件。
5. **越界/禁项**:只动允许 3 类路径;不 commit/push/联网/装依赖/触云;
   不动 docs/design、packages/fleet_control、reports、登记表;新文件 git add 仅暂存。
6. **app.py 修复失控**:仅当判红;最小 diff;修复后必须连跑全部验证命令。

实施顺序:

1. 写夹具 `originals_ready_registry.json`(15 行合成 registry)。
2. 写 `test_originals_ready_gap.py`(两个 TestCase、3–4 个用例)。
3. `git add` 两个新文件(只暂存)。
4. 跑新测试:`.venv/bin/python -m unittest services/api-query/tests/test_originals_ready_gap.py`
   —— 预期退出码 0;若红按 §3 判定程序处理。
5. 回归:`.venv/bin/python -m unittest services/api-query/tests/test_technical_card.py
   services/api-query/tests/test_raw_docs.py`(相邻套件)→ 再跑
   `services/api-query/tests/test_api_query.py`(既有大套件,零新增失败)。
   (当前工作树基线:test_technical_card 13/13 OK 已验证。)
6. 写 `.s4/final.md`:改动清单、测试清单、逐条验收命令+退出码/结论、未尽事项。
