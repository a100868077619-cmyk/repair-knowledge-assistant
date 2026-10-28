# PT-06 技术卡"材料单元类型"卡节 — 实施计划

规划阶段产物(只读分析已完成,本文件为唯一写入)。任务规格冻结,来源:
`docs/design/fleet-pilot-tasklist-draft-v0.1.md` PT-06 → `NEXT_STEPS.md`
"Dynamic Technical Card Next Steps (2026-10-09)" #3(Optional: surface
material-unit type as a card section)。

## 一、任务理解

- **五态语义** = `TECHNICAL_CARD_SECTION_STATUSES = ("ready", "conditional",
  "missing", "restricted", "error")`(`services/api-query/src/api_query/app.py:1477`),
  与卡片既有 vehicle/intent/evidence/originals 各节同构。
- **材料单元类型的数据来源(不新增检索)**:查询管线已把材料单元摘要挂到
  evidence items 上(`_attach_material_mapping`,`app.py:2142-2152`,字段
  `item.material_unit`),其 `repair_refs[].material_unit_type` 为类型码。
  码→中文名映射在 `config/catalog/repair_system_tree.cn.json` 顶层
  `material_unit_types`(16 个码,如 repair_manual=维修手册、
  wiring_diagram=电路图、dtc_reference=故障码表),经
  `_load_repair_catalog()`(app.py:2252,带缓存)读取。
- **状态迁移(冻结)**:证据 items 中有类型码 → `ready`;无 → `missing`,
  不虚构。其余三态沿用卡片既有诚实约定:检索未执行(evidence conditional)
  → `conditional`;检索抛错(evidence error)→ `error`;`restricted` 不适用
  (本节纯派生自 evidence items,无 I/O、无访问限制)。
- **两条不变量(保护既有用例)**:
  1. 新节是"可选节",**不参与 `card_status` 聚合**(app.py:1843-1863 不动),
     否则既有用例断言的 card_status(partial/ready/missing/error)会被击穿;
  2. `schema_version` 保持 `technical-card.knowledge.v1`(增量可选节,不升版)。
- 客户端 `/card` 视图(`TechnicalCardView.vue`)同步渲染新节,并兼容
  旧 payload(无该键 → 不渲染该节)。

## 二、要修改的文件(逐个)

四个文件均已存在,**无新增文件**(故"git add 新增文件"条款自然满足;
如实施中确有新增,只 add 不 commit)。

### 1. `services/api-query/src/api_query/app.py`(修改)

1. 新增模块级 helper:
   `_material_unit_types_from_evidence(items) -> list[dict]`
   - 遍历 `items`,取 `((item.get("material_unit") or {}).get("repair_refs") or [])`
     中每个 `str(ref.get("material_unit_type") or "").strip()`;
   - 去重保序;每个码统计 `evidence_count`(含该码的 evidence 条数);
   - 返回 `[{code, evidence_count}, ...]`。
2. 新增 helper:
   `_technical_card_material_unit_types_section(evidence_section) -> dict`
   - evidence 节 `status == "conditional"` →
     `{status:"conditional", message:"车辆或维修项目未确认，尚未检索，材料单元类型未知。", types:[]}`;
   - `status == "error"` →
     `{status:"error", message:"证据检索失败，材料单元类型无法获知。", types:[]}`;
   - 计算出的类型码 ≥1 → `ready`,`types` 里逐码查
     `_load_repair_catalog().data` 的 `material_unit_types` 补 `name_cn`,
     **查不到给 `None`(不虚构中文名)**;message 如:
     "证据已映射材料单元，命中 {n} 种材料单元类型：{names}（类型取自材料单元映射 repair_refs，非模型推断）。";
   - 其余(有 items 但无码,或 evidence missing)→ `missing`,message 如:
     "当前证据未携带材料单元类型映射；类型未知，不虚构、不由模型推断补齐。"
3. 装配点:`_technical_card_payload` 中 evidence 装配块结束后
   (app.py:1777 附近)调用上述 helper;返回 dict(app.py:1865-1880)在
   `"evidence"` 之后新增 `"material_unit_types": <section>`。
4. **不改**:`card_status` 计算、`notices`、既有四节、schema_version、
   `/technical-card` 路由层。

### 2. `services/api-query/tests/test_technical_card.py`(修改,新增用例类)

新增 `TechnicalCardMaterialUnitTypesTest(unittest.TestCase)`,复用文件内既有
夹具模式(`_fake_pipeline_result`、`RAW_ROWS`、`_aion_v_series_id`、
`patch.object(api_module, "_load_raw_docs_index", ...)`)。详见测试设计。

### 3. `apps/client-web/src/views/TechnicalCardView.vue`(修改)

- 在 ③ 适用资料(证据)`</article>` 与 ④ 原件阅读之间插入新节:
  ```html
  <!-- ④ 材料单元类型（可选节：旧 payload 无该键则不渲染） -->
  <article v-if="card.material_unit_types" class="tc-section">
    <header>
      <h2>④ 材料单元类型</h2>
      <span class="badge" :class="statusMeta(card.material_unit_types.status).cls">
        {{ statusMeta(card.material_unit_types.status).label }}
      </span>
    </header>
    <p class="muted">{{ card.material_unit_types.message }}</p>
    <div v-if="(card.material_unit_types.types || []).length" class="chip-row">
      <span v-for="t in card.material_unit_types.types" :key="t.code" class="veh-chip">
        {{ t.name_cn || t.code }}<span class="muted small"> ×{{ t.evidence_count }}</span>
      </span>
    </div>
    <p class="muted small">类型来自已映射材料单元的 repair_refs；未映射即如实显示缺口，不用模型推断补齐。</p>
  </article>
  ```
- 原「④ 原件阅读」标题改为「⑤ 原件阅读」(客户端测试无编号断言,安全)。
- 样式全部复用现有 `tc-section`/`badge`/`chip-row`/`veh-chip`,不新增 CSS。

### 4. `apps/client-web/tests/technical-card.test.mjs`(修改,新增渲染节点断言)

保留既有 2 个 API 层用例不动,新增基于真实 SFC 的 SSR 渲染断言(harness
可行性已在本工作树 node 22.22.1 上实测跑通)。详见测试设计。

## 三、测试设计(先红后绿)

### 服务端(test_technical_card.py,先写全跑红再实现)

| # | 用例 | 断言要点(红点) |
|---|------|----------------|
| 1 | `test_ready_when_evidence_items_carry_unit_types` | fake pipeline 返回 2 个 items:`material_unit.repair_refs` 分别带 `repair_manual`、`wiring_diagram`(其中一个 item 双码,验证去重+计数)→ `card["material_unit_types"]["status"]=="ready"`;`types==[{code:"repair_manual",name_cn:"维修手册",evidence_count:…},{code:"wiring_diagram",name_cn:"电路图",…}]`;message 含「非模型推断」 |
| 2 | `test_missing_when_no_unit_types_in_evidence`(必备 missing 态) | items 无 `material_unit`(沿既有夹具形状)→ status `missing`、`types==[]`、message 含「不虚构」;**并断言 `card_status` 与旧四节语义一致(不被新节降级,如仍为 "partial"/"ready")** |
| 3 | `test_conditional_when_query_not_run` | 空 payload(车辆/项目未确认)→ 新节 `conditional`、检索未执行 |
| 4 | `test_error_propagates_from_pipeline` | broken pipeline(抛 RuntimeError)→ 新节 `error` |
| 5 | `test_unknown_type_code_keeps_code_without_fabricated_name` | repair_refs 带树外码(如 `"not_in_tree"`)→ 该码保留在 `types`、`name_cn is None`(不造名) |

### 客户端(technical-card.test.mjs,先红:新节节点不存在)

**渲染 harness(已实测验证的完整链路)**:
1. 顶部沿用既有全局桩:`globalThis.window = {CLIENT_API_BASE:'/api'}`、
   `globalThis.fetch` stub;
2. 读 `../src/views/TechnicalCardView.vue` 源码 →
   `@vue/compiler-sfc`(注意该包 import 入口是
   `dist/compiler-sfc.esm-browser.js`)`parse` →
   `compileScript(descriptor, {id, inlineTemplate:false})` →
   `compileTemplate({source, filename, id, scoped:true, compilerOptions:{mode:'module'}})`,
   两段代码拼接;
3. import 重写(全部改为绝对 data:/file: URL,因为合成模块无包解析上下文):
   - `from 'vue'` → `vue/index.mjs` 的绝对 file URL(**必须走 index.mjs,
     与 `vue/server-renderer`(index.mjs → @vue/server-renderer CJS →
     require vue CJS)共享同一运行时实例;直接指 esm-bundler 会双实例、
     SSR 崩溃——已实测踩坑**);
   - `from 'vue-router'` → data-URL mock:
     `useRoute=()=>({query:{…固定路由参数…}})`、
     `useRouter=()=>({push:async()=>{}, replace:async()=>{}})`;
   - `from '../api'` → `src/api/index.js` 绝对 file URL(真实模块,已有
     window/fetch 桩即可 import);
4. 重写代码写 `os.tmpdir()` 临时 `.mjs` 再 `import`(栈可读;`t.after`
   清理),得 `mod.default`(setup)+ `mod.render`;
5. `const bindings = mod.default.setup({}, {expose(){}})`
   (**第二参必须给**:编译产物签名 `setup(__props, {expose:__expose})`
   且立即解构调用;漏了直接 TypeError——已实测);
   `bindings.card.value = fixtureCard`;
6. `const ctx = Vue.proxyRefs(bindings)`(vue 公开导出 proxyRefs);
   `const tree = mod.render(ctx, {})`;
   `const html = await renderToString(Vue.createSSRApp({render:()=>tree}))`
   (**renderToString 收 app 不收组件;手动 setup 不触发 onMounted,card
   由夹具注入——均为实测结论**)。

**用例(对 html 字符串做节点/文本断言)**:
- A(ready 渲染):fixture `card.material_unit_types = {status:'ready',
  message:'…2 种材料单元类型…', types:[{code:'repair_manual',
  name_cn:'维修手册', evidence_count:2},{code:'wiring_diagram',
  name_cn:'电路图', evidence_count:1}]}` →
  断言 html 含「材料单元类型」节头、badge「资料可用」、chip「维修手册」、
  「电路图」,且原 ③ 证据节(如 `a.pdf` fixture)与「原件阅读」节仍在;
- B(missing 渲染):`{status:'missing', message:'当前证据未携带…', types:[]}`
  → 含「材料单元类型」、badge「未找到」,不含「电路图」;
- C(可选节向后兼容):card 删除 `material_unit_types` 键 →
  html 不含「材料单元类型」(旧 payload 安全)。
(fixture 共用一份基础 card 对象(含 vehicle/intent/evidence/originals/
notices 最小合法形状,已实测可渲染),仅差异化 material_unit_types。)

## 四、验收命令(完成后逐条执行并记录退出码/结论)

```bash
cd /home/hj/projects/rka-s4-runs/s4-C-PT-06
.venv/bin/python services/api-query/tests/test_technical_card.py   # 13 既有 + 5 新增全绿
.venv/bin/python services/api-query/tests/test_api_query.py        # 服务端回归(该文件不含 technical-card 断言,已 grep 确认零风险)
cd apps/client-web
node --test tests/technical-card.test.mjs                          # 2 既有 + 3 新增全绿
node --test tests/query-scope.test.mjs                             # 客户端回归
```

基线(规划阶段已实测):Python 13/13 OK;client 2/2 pass。
完成后写 `.s4/final.md`(改动清单/测试/逐条验收结果/未尽事项)。

## 五、风险与实施顺序

**顺序**:① 写服务端新用例(全红)→ ② 实现 app.py 两 helper + 装配(绿)
→ ③ 写客户端渲染 harness + 3 用例(新节断言红)→ ④ 改 Vue 视图(绿)
→ ⑤ 跑双端全部四条验收命令 → ⑥ `.s4/final.md`。

**风险**:
- R1 新节误入 card_status 聚合 → 设计明确不动聚合逻辑;用例 #2 显式断言
  card_status 不降级;
- R2 客户端双 vue 实例/编译器入口坑 → harness 各步骤均已实测;若未来
  compileTemplate 产物变化,断言只看文本节点,scoped 属性不影响;
- R3 items 里 `material_unit` 缺失或 `repair_refs` 为空 → helper 全程
  `or []` 防御,无码即 missing,不抛错、不造数据;
- R4 `test_api_query.py` 对 /technical-card 无断言(已确认),新增键零回归;
- R5 不稳定字段(generated_at、trace_id)不入断言。

**未尽事项(实施时留意)**:无预计遗留;若实施中发现任何与本计划冲突的
冻结规格理解,以任务原文为准,不扩 scope、不改允许路径之外的任何文件。
