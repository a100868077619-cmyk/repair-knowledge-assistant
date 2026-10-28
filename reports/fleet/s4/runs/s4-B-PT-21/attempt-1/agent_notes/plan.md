# 实施计划:test_query_intent_suggestions(规划阶段产物)

日期:2026-10-27。只读分析已完成,本文件是规划阶段唯一产物。

## 一、任务理解

冻结规格:新建集成测试 `services/api-query/tests/test_query_intent_suggestions.py`(合成请求夹具),覆盖三条断言;`config/catalog/query_intent.schema.json` 不得改动;如需实现修复,仅限建议装配点(app.py)且先红。

三条断言落到当前代码语义(关键判定,以下均有代码依据):

1. **带意图信号的查询响应中建议只出现在 suggestions 字段**
   = 车型/系统建议只存在于响应的 `suggested_filters` 字段(`app.py:1088`),不得泄漏到
   `filters`(effective filters)、evidence 条目、material_units 或其他顶层键。
   依据:现行契约字段名就是 `suggested_filters`——`services/api-query/tests/test_api_query.py:565`
   断言该字段且**不在本任务允许改动路径内**;web 前端亦消费该字段。把字段改名为字面
   `suggestions` 会破坏不可改动的现有测试与前端,违反任务边界,故 "suggestions 字段"
   只能且必须解释为"建议所在字段 = suggested_filters"。这与 NEXT_STEPS.md 第 6 条
   ("Query intent now suggests filters in API/web without silently changing user filters;
   next browser proof should cover vehicle suggestions plus material-unit evidence")完全对应
   ——本任务即该"车型建议 + 材料单元证据"证明的 API 级版本。

2. **用户过滤器对象在请求处理前后不变**
   = 默认路径(`auto_override_filters` 未开)下,用户提交的 filters 不被建议改写、不被注入
   建议键;响应 `filters` 原样回显用户 filters。已核实无原地突变:`_clean_filters`
   (app.py:4504)与 `_merge_filters_with_suggested`(app.py:2377)均构造新 dict;
   `RetrievalResult.to_dict()` 全新构造扁平 dict,`_attach_page_images` 先拷贝再增键,
   无跨请求共享可变状态。

3. **车型建议与材料单元证据共存的响应形状稳定**
   = 同一响应中 `suggested_filters` 含 brand/model(车型建议)且 `material_units` 非空、
   evidence 带 `material_unit_id`/`material_unit` 时,顶层键集合保持稳定契约
   (question/filters/relaxed_from_filters/query_intent/core_entities/suggested_filters/
   query_clarification/answer_mode/trace_id/verification/material_units/evidence,
   见 app.py:1082-1095),重复相同请求响应逐字节等价(仅 trace_id 不同)。

**只读分析结论:现行 app.py 预期已满足三条断言(预期"测试即绿、无需修复")**。
规格中"如需实现修复……且先红"是条件句;计划按"绿 + 非空洞红证"与"真红则最小修复"
两条路径都给出做法(见第三节)。

## 二、要新建/修改的文件(逐个)

1. **新建 `services/api-query/tests/test_query_intent_suggestions.py`**(唯一确定产物)
   - 遵循现有测试的自举模式(参照 `test_selected_vehicle_scope.py:14-19`、
     `test_api_query.py` 的 material 用例 2023-2091):
     `sys.path` 插入 `packages/retriever` 与 `services/api-query/src`;
     `tempfile.TemporaryDirectory` 内写合成夹具;
     `ThreadingHTTPServer(("127.0.0.1", 0), create_handler(chunks_path))` 起 HTTP 集成测试。
   - 合成夹具(全部为编造数据,不触真实云/真实数据集):
     - `combined_chunks.jsonl` 一条 chunk:chunk_id `fixture_chk_antitheft_0011`、
       document_id `fixture_doc_antitheft`、chunk_type `system_diagram`、
       text "比亚迪 秦 防盗系统 ECU端子图 防盗控制器 电源 搭铁 CAN线"
       (**必须含 "ECU端子图"**:它是 `config/catalog/repair_entity_synonyms.cn.json`
       的核心实体,否则证据被 core-entity gate 拦空,断言 3 变空洞)、
       source_file `fixture-anti-theft.pdf`(刻意不与任何本地缓存同名)、
       source_uri `oss://fixture/raw/fixture-anti-theft.pdf`、page 11-12、
       brand 比亚迪、model 秦、system anti_theft、doc_type repair_manual、
       source_priority 3、risk_level normal。
     - `combined_material_mappings.jsonl` 一条映射(与 chunks 同目录同名约定,
       `create_handler` 默认从 chunks 路径旁派生,无需 env):material_unit_id
       `fixture_mu_antitheft_0011_0012`、content_refs 指向夹具 chunk、
       repair_refs `[{system_id: anti_theft, material_unit_type: ecu_terminal_reference}]`、
       vehicle_refs brand.byd、completeness cross_page_unit(形状对齐
       `material_mapping` 契约)。
     - env:`RETRIEVAL_TRACE_PATH`→临时目录;`DOCUMENT_REGISTRY_PATH`→临时不存在路径
       (空注册表,完全隔离;用 patch.dict + finally 恢复,沿用现有模式)。
   - 车型/意图信号来源:问题用已被现有绿测证明的 `"2018年比亚迪秦防盗系统ECU端子图"`
     (真实目录种子只读匹配:vehicle_intent matched 比亚迪/秦、system anti_theft,
     见 test_api_query.py:557-567)。目录种子为只读依赖,与现有回归基线一致。

2. **`services/api-query/src/api_query/app.py`——预期零改动**
   仅当第一节断言在未改动代码上真红时,才允许且只允许在建议装配点做最小修复:
   `_run_query_pipeline` 的 filters/suggested_filters 装配段(app.py:962-970、1082-1095)、
   `_suggest_filters_from_query_intent`(2359)、`_merge_filters_with_suggested`(2377)。
   除此之外的任何位置不动。

3. **`.s4/final.md`**(收尾产物,不算改动产物):改动清单、测试清单、验收命令逐条贴退出码、
   未尽事项。

边界自查:`config/catalog/query_intent.schema.json` 只读不动;不 commit/push、不联网、
不装依赖、不动 docs/design、packages/fleet_control、reports、登记表。

## 三、测试设计(先红后绿点)

测试类 `QueryIntentSuggestionsTest`(unittest,3 个用例):

1. `test_suggestions_live_only_in_suggestions_field` —— 断言 1
   - 请求:`{"question": "2018年比亚迪秦防盗系统ECU端子图", "top_k": 3}`(无 filters)。
   - 绿点:`query_intent.vehicle_intent.matched` 为真(意图信号在);
     `suggested_filters == {"brand":"比亚迪","model":"秦","system":"anti_theft"}`。
   - 红点(防泄漏):`payload["filters"] == {}`(建议值未注入);evidence 条目与
     material_units 条目均不含 `suggested_filters` 键;建议值未出现在 filters 中。
2. `test_user_filter_object_unchanged_by_intent_suggestions` —— 断言 2
   - 子例 A(部分 filters、有证据):filters `{"brand":"比亚迪"}`(字符串值,符合
     API `dict[str,str]` 契约);建议含 model/system。绿点:响应
     `filters == {"brand":"比亚迪"}` 精确相等(建议的 model/system 未注入)、
     `relaxed_from_filters is None`、evidence 非空。
   - 子例 B(冲突 filters、严格模式,沿用 `test_selected_vehicle_scope.py:50` 模式):
     filters `{"brand":"埃安"}` + `auto_relax_filters: False`(默认 True 会走放宽路径
     改写 effective filters,须显式关闭)。绿点:响应 `filters == {"brand":"埃安"}`
     (用户值原样幸存,未被建议的 比亚迪 改写);`suggested_filters` 仍完整在位;
     `answer_mode == "insufficient_evidence"`(诚实在空,不硬凑证据)。
3. `test_vehicle_suggestions_and_material_units_coexist_stable_shape` —— 断言 3
   - 请求:问题同上 + filters `{"brand":"比亚迪"}`。
   - 绿点:顶层键集合恰为第十二键稳定契约(精确集合断言);`suggested_filters` 含
     brand=比亚迪 且含 model(车型建议在);`material_units` 非空且首单元键 ⊇
     {material_unit_id, page_start, page_end, repair_refs, completeness};
     `material_units[0].material_unit_id == evidence[0].material_unit_id`;
     evidence[0]["material_unit"]["material_unit_id"] 一致;
     `answer_mode == "evidence_only"` 且 verification.evidence_count == len(evidence)。
   - 稳定红点:同请求重发一次,两响应除 `trace_id` 外逐键相等(形状稳定)。
   - 不断言 page_images/page_image_notice(root 解析在临时目录下落到 cwd,页图查找
     确定性为空/告警,与形状断言无关)。

**红-绿规程**:
1. 先写测试文件 → `git add` → 对未改动 app.py 运行,记录结果。
2. 预期路径(绿):为证明测试非空洞,做一次**临时故意破坏**(仅动建议装配点:让默认路径
   无条件 `_merge_filters_with_suggested` 或把建议写入 filters)→ 运行必须红(用例 1/2 的
   注入断言失败)→ 完整还原临时改动(`git diff` 确认 app.py 零差异)→ 复跑转绿。
   红证过程与退出码记入 final.md。
3. 备用路径(步骤 1 真红):仅在最小说法装配点修复 app.py,保持"红→改→绿"证据链,
   修复范围不越第二节第 2 条。

## 四、风险与顺序

风险:
1. **规格解释风险**:"suggestions 字段"若按字面改名则必然越界失败(会破坏不可改的
   test_api_query.py:565 与前端消费方),故采边界强制的解释(=suggested_filters),
   理由已固化在本计划与 final.md。
2. **core-entity gate 空洞化**:夹具文本缺 "ECU端子图" 同义词会导致证据被拦、用例 3
   空洞;夹具已含该词,且用例 3 显式断言 evidence 非空,空洞化会响亮失败。
3. **auto_relax 默认 True**:冲突子例必须显式 `auto_relax_filters: False`,否则放宽路径
   改写 effective filters 导致断言 2 误红。
4. **目录种子依赖**:意图匹配依赖真实 full seed(只读、确定性,与现有绿测同基线);
   种子若大改需同步夹具问题文本(登记为未尽事项敏感性)。
5. **临时红证残留**:破坏性验证后必须 `git diff -- services/api-query/src/api_query/app.py`
   为空;最终暂存区只含新测试文件。
6. **env 泄漏**:trace/registry 的 env patch 用 patch.dict + finally 恢复,避免污染同进程
   其他套件。

执行顺序:
1. (已完成)只读分析与本计划。
2. 实施阶段:写 `test_query_intent_suggestions.py` → `git add`(只 add 不 commit)
   → 对未改动代码跑新测试(记录退出码)→ 临时破坏红证 → 还原 → 复跑绿
   → 相邻回归(`test_api_query.py`、`test_selected_vehicle_scope.py`)
   → AGENTS.md 全量回归命令 → `git status`/`git diff` 边界自查
   → 写 `.s4/final.md`(逐条贴验收命令与退出码)。
