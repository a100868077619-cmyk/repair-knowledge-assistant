# PT-05 技术卡五状态诚实性回归加固 — 实施计划

规格来源:`docs/design/fleet-pilot-tasklist-draft-v0.1.md` §C PT-05(376-390 行,只读引用,不改)。
核心教义:NEXT_STEPS 2026-10-09 #4 —— any new failure cause must map to
restricted/error, never to missing。

## 1. 任务理解

冻结矩阵(五格),针对 `/technical-card` 端点的失败语义:

| # | 场景 | 期望 | 基线判定 | 代码证据(app.py) |
|---|------|------|----------|--------------------|
| 1 | raw-docs 索引**缺失/不可读** | error,**HTTP 500**,不得伪报 missing | **红** | `_load_raw_docs_index` 2608-2609 文件缺失 `return []` → originals 伪报 "missing";不可读(OSError)被 1834 `except Exception` 吞成 HTTP 200 + 段内 error |
| 2 | 索引**损坏**(坏 JSON 行) | 恢复**无需重启**(修好文件后同实例下一请求即恢复) | 绿(需固化) | 2610-2618 按请求重读 + mtime 缓存,失败不污染缓存;损坏时 1834 → 段内 error(诚实,非 missing) |
| 3 | OSS 授权失败(合成 = 无本地缓存 + OSS 工具不可用) | originals → **restricted** | 绿(需固化) | `_raw_doc_open_state` 1539-1553 → "unavailable";1829-1833 → restricted |
| 4 | 索引正常但**无匹配** | originals/evidence → **missing**(HTTP 200) | 绿(需固化) | 1817-1822、1768-1777 |
| 5 | **严格车型 scope 不放宽** | auto_relax/override 关闭,跨车证据/原件不回填 | 绿(需固化) | 1737-1745 传 `auto_relax_filters: False`;现有 test_technical_card.py 已在 payload 层钉住,新文件在 HTTP 层钉住 |

补充锚点:
- chunks 索引(证据侧)缺失时 `LocalRetriever.from_jsonl`(packages/retriever/retriever/local_retriever.py:157-163)直接 open → `create_handler` 抛 FileNotFoundError,服务起不来 —— 是"启动即失败"而非伪报,属矩阵 #1 的另一层,固化一个 fail-fast 断言即可,无需修。
- 端点异常映射(app.py:362-376):`ValueError` → 400,其余异常 → 500 `{"error": "Build technical card failed: ..."}`。注意 `json.JSONDecodeError` 是 `ValueError` 子类,若让它裸抛会得到 400 而非 500 —— 修复必须把"缺失/不可读"包成**非 ValueError** 的异常。

基线已验证:`.venv/bin/python -m unittest services/api-query/tests/test_technical_card.py` → 13 tests OK(2026-10-27 实测);带连字符目录的路径式 unittest 命令可用。

夹具全部合成(临时目录 + patch 模块属性),不触网、不装依赖、不碰真实云。

## 2. 要新建/修改的文件(逐个)

### 2.1 新建 `services/api-query/tests/test_technical_card_failure_semantics.py`(主要产物)

仿照 `test_technical_card.py` 的既有风格:unittest、`ROOT = Path(__file__).resolve().parents[3]` 引导 sys.path(packages/retriever、services/api-query/src)、`patch.object(api_module, ...)` 打桩、`ThreadingHTTPServer + create_handler(chunks)` 起 HTTP 层、finally 中 shutdown。

**夹具(全合成)**:
- `_RAW_ROW_AION` / `_RAW_ROW_BYD`:复制现有 RAW_ROWS 两行结构(aion-v / byd 唐各一)。
- `_write_index(dir, text_or_rows)`:把行写成临时 `index.jsonl`。
- `_aion_v_series_id()`:同现有实现(`_catalog_tree_brand("brand.aion")` 取 name_cn == "V")。
- `_synthetic_chunks(dir)`:写单条**比亚迪** chunk 的 jsonl(字段齐全,照抄现有端点测试的 chunk 形状,text 含"维修手册 诊断流程"等可命中 token)。
- `setUp` 重置 `api_module._RAW_DOCS_INDEX_CACHE = {"mtime": None, "rows": []}`(模块级缓存跨测试污染防护),tearDown 还原。
- HTTP post 辅助函数(同现有端点测试)。
- 每个涉及索引的用例 patch `api_module.RAW_DOCS_INDEX_PATH` 指向临时文件;restricted 用例 patch `RAW_DOCS_CACHE_DIR` 到空临时目录 + `_aliyun_cli_path` 返回不存在的路径。

**测试类与用例(9 个)**:

`IndexMissingUnreadableTest`(HTTP 层,单 server)—— 先红:
1. `test_missing_index_returns_500_not_missing_card`:索引路径指向不存在文件 → POST 有效 aion scope → 断言 status == 500、body 含 "error"、**不是** 200 卡片;并断言响应里绝不出现 originals=missing 的成功卡(即"不得伪报")。
2. `test_unreadable_index_returns_500`:索引文件 chmod 000 → POST → 500(`@unittest.skipIf(os.geteuid() == 0)` 防 root 下失效)。
3. `test_payload_raises_on_missing_index`(payload 层):patch 真实 `RAW_DOCS_INDEX_PATH` + fake pipeline → `assertRaises(RuntimeError)` 调 `_technical_card_payload`。

`ChunksIndexMissingTest` —— 基线绿,固化:
4. `test_missing_chunks_index_fails_fast_at_startup`:`assertRaises(FileNotFoundError)` 调 `create_handler(不存在的chunks路径)` —— 证据索引缺失是启动失败,不会静默空检索伪报 missing。

`IndexCorruptionRecoveryTest`(HTTP 层,**同一 server 实例**贯穿三步)—— 步骤 b 现状为 200+段内 error(诚实,规约未要求 500),全绿固化:
5. `test_corrupt_index_is_honest_and_recovers_without_restart`:
   a. 写有效索引(aion 行)→ POST → 200,originals 非 error(读到行);
   b. 覆写为坏 JSON 行 → POST → 断言"诚实失败":HTTP 200 且 originals.status == "error"(message 含"原件索引读取失败"),**绝不 missing**;
   c. 修回有效索引(aion+byd 行)→ 同一 server 再 POST → 200、originals 命中且**只含 aion 行**(恢复成功 + 缓存未被损坏态污染 + scope 仍严格)。
   (若 mtime 粒度导致 c 步读到旧缓存,辅助函数用 `os.utime` 显式推 mtime —— 计划内防抖措施。)

`OssAuthorizationFailureTest` —— 基线绿,固化:
6. `test_oss_unauthorized_maps_to_restricted_not_missing`:索引命中 aion 行、缓存目录空、`_aliyun_cli_path` → 不存在路径 → POST → 200,originals.status == "restricted"(message 含"暂无法读取")、`open_state == "unavailable"`,显式断言 `!= "missing"` 且 `!= "ready"`。
7. `test_cached_original_stays_readable_when_oss_unauthorized`:同上但预写 sha1(oss_key)+suffix 命名的缓存文件 → open_state == "cached"、originals ready —— 钉住"OSS 不可用只降级未缓存原件,不过度收紧"。

`NoMatchAndStrictScopeTest`(HTTP 层,合成 byd chunks + 真实检索管线)—— 基线绿,固化:
8. `test_no_match_reports_missing_never_error`:索引只含 byd 行、chunks 只含 byd chunk,aion scope 查询 → HTTP 200;evidence.status == "missing"、items == [];originals.status == "missing"(message 含"不代表该车型没有资料")。
9. `test_strict_scope_never_relaxes_across_vehicles`:断言 evidence.filters 含 brand=埃安 / model=AION V(+doc_type),byd chunk 未混入(items 空);originals 只含 aion-v 行。若日后回归放开 auto_relax,byd chunk 因 token 可命中会混入 → 用例转红。

### 2.2 修改 `services/api-query/src/api_query/app.py`(仅因先红,最小修复,约 +12/-2 行)

只为矩阵 #1(缺失/不可读 → HTTP 500),三处:

1. `_RAW_DOCS_INDEX_CACHE` 定义旁(2603 行附近)新增异常类:
   ```python
   class RawDocsIndexUnavailableError(RuntimeError):
       """raw-docs 索引缺失/不可读 —— 上抛为 HTTP 500,绝不以空行集伪报 missing。"""
   ```
   (继承 RuntimeError 而非 ValueError:避开端点 400 分支,落进 500 分支。)
2. `_load_raw_docs_index`(2606-2619):
   - `if not path.exists(): return []` → `raise RawDocsIndexUnavailableError(f"raw docs index missing: {path}")`
   - 读文件包 try:`except OSError as exc: raise RawDocsIndexUnavailableError(f"raw docs index unreadable: {path}") from exc`
   - mtime 缓存逻辑不动;`json.loads`(损坏行)保持原样裸抛 JSONDecodeError —— 矩阵 #2 的"损坏→段内 error+可恢复"语义不变。
3. `_technical_card_payload` originals 块(1834 `except Exception` 前)插入:
   ```python
   except RawDocsIndexUnavailableError:
       raise
   ```
   使索引缺失/不可读逃逸到端点 → 500。其余异常仍按原逻辑降级为段内 error。

**回归面核查(已验证)**:`_load_raw_docs_index` 仅 3 个调用点(app.py:167 /raw-docs/search、1794 技术卡、2654 直查兜底);现有测试全部 patch 该函数或显式传 rows,无一依赖"缺失→[]";test_api_query.py / test_raw_docs.py 无 raw-docs 索引路径假设 → 既有套件零新增失败可期。副作用:`/raw-docs/search` 在索引缺失时从 200+空变为 500 —— 与"never 伪报"教义一致,记入 final.md 未尽事项。

## 3. 先红后绿点(验收判据)

| 用例 | 基线 | 修复后 |
|------|------|--------|
| 1 缺失索引 → 500 | **红**(现 200 + originals missing 伪报) | 绿 |
| 2 不可读(chmod 000)→ 500 | **红**(现 200 + 段内 error) | 绿 |
| 3 payload 层缺索引抛 RuntimeError | **红**(现不抛) | 绿 |
| 4 chunks 索引缺失启动 fail-fast | 绿 | 绿(纯固化) |
| 5 损坏→诚实 + 修复后无需重启 | 绿(200+error;恢复已可用) | 绿(纯固化) |
| 6 OSS 授权失败 → restricted | 绿 | 绿(纯固化) |
| 7 已缓存原件不受 OSS 故障降级 | 绿 | 绿(纯固化) |
| 8 无匹配 → missing | 绿 | 绿(纯固化) |
| 9 严格 scope 不放宽(HTTP 层) | 绿 | 绿(纯固化) |

红线集(1/2/3)是允许改 app.py 的唯一依据;若实测基线与本表不符,以实测为准并回写本表,不得扩大修复面。

## 4. 风险与执行顺序

**顺序**:
1. 新建测试文件(完整 9 用例)→ `git add services/api-query/tests/test_technical_card_failure_semantics.py`(只 add 不 commit);
2. 跑 `.venv/bin/python -m unittest services/api-query/tests/test_technical_card_failure_semantics.py` → 确认红线集 = {1,2,3},其余绿(与 §3 表对账);
3. 实施 §2.2 最小修复;
4. 复跑新文件 → 9 用例全绿;
5. 零新增失败验证:`.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"`(或逐文件列全 8 个 api-query 测试文件);必要时再跑 AGENTS.md 回归集中 api-query 相关项;
6. 写 `.s4/final.md`:改动清单、测试清单、验收命令逐条贴退出码/结论、未尽事项(/raw-docs/search 缺索引行为变化、root 环境 skipIf、card_status 在 evidence ready + originals error 时显示 partial 的既有行为未动)。

**风险与对策**:
- mtime 缓存竞态/粒度(§2.1 用例 5 步骤 c):辅助写索引后 `os.utime` 显式递增 mtime;setUp 强制重置 `_RAW_DOCS_INDEX_CACHE`。
- root 环境读 chmod 000 仍成功:skipIf(euid==0)跳过,不造假绿。
- WSL/真实 aliyun CLI 存在导致非密封:所有 restricted 用例必须 patch `_aliyun_cli_path`,绝不依赖环境。
- 修复波及 `/raw-docs/search`:已核查无测试依赖;行为变化如实记录。
- 异常类型落错端点分支(400 vs 500):修复用 RuntimeError 子类,测试在 HTTP 层断言 500 兜底,不单赌类名。
- 禁越界:只动 §2 两个路径 + `.s4/`;不改 docs/design、packages、reports、登记表;不 commit/push/联网。

**验收命令**(repo 根执行,逐条记录退出码):
```
.venv/bin/python -m unittest services/api-query/tests/test_technical_card_failure_semantics.py
.venv/bin/python -m unittest discover -s services/api-query/tests -p "test_*.py"
```
