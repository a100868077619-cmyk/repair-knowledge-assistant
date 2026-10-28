# PT-09 实施计划:品牌字母索引分组 + 按 drill_config 顺序钻取

规划阶段产物(只读分析已完成,本文件是本阶段唯一写入物)。

## 1. 任务理解(冻结口径,不得重释)

- 来源:docs/design/fleet-pilot-tasklist-draft-v0.1.md §PT-09;原始诉求 NEXT_STEPS
  「Full-Market Catalog Follow-Ups (2026-10-07)」#5。
- 两项功能:
  1. **BrandsView 字母索引分组**:品牌按 `brand.initial` 分组成 A–Z 字母区块
     (每组一个区块标题 + 品牌网格);**缺 initial(空串/null/undefined)的品牌归入
     `#` 组,不得崩溃**;`#` 组排在字母组之后。
  2. **SeriesView/组件按 drill_config 顺序钻取**:车系卡片提供下钻面板,维度顺序
     严格取 `detail.brand.drill_config`(API `/catalog/tree/{brandId}` 已下发,数组,
     64/142 品牌有值,其余为 []),最终一步「车型」链接到既有 ModelView 路由
     `/library/:brandId/:seriesId`。
- 边界:不改目录数据文件(config/catalog/**)、不改 API(src/api/index.js、
  services/**)、不改 ModelView/router;不装依赖、不联网、不 commit。
- 机制约束(决定架构):验收命令是 `node --test apps/client-web/tests/catalog-letter-index.test.mjs`
  (仓库根执行)。node:test 无法编译 .vue SFC,因此**可测逻辑必须放纯 JS 模块**;
  允许路径 `apps/client-web/src/components/**` 正好容纳(该目录现在不存在,需新建)。

## 2. 数据事实(已核实)

- `/catalog/tree` 品牌字段:`brand_id/name_cn/name_en/initial(可能为"")/ownership/
  group_name/drill_config/series_count`(app.py `_catalog_tree_brands`,L2423-2454)。
- full seed 中 initial 只有两类:单个大写字母 A–Z 或缺失(None);缺失 18 个
  (一汽解放、上汽大众等,多在商用车/合资)。防御口径仍按"非单字母→#"实现。
- `/catalog/tree/{brandId}` series 字段:`years/year_range/fuel_types/engines/
  chassis_codes/factories/driving_modes/variant_count/models[{model_id,name_cn,
  energy_type,vehicle_class}]`(app.py L2457-2506)。
- drill_config 维度码样例:model_year、fuel_type、cc、model、driving_mode;
  SeriesView 现有 DRILL_LABELS 覆盖 model_year/model/cc/engine_no/fuel_type/
  Chassis_code/transmission_detail/driving_mode/body_type/factory/notes。
- 基线(改动前,均从仓库根执行):
  - `node --test apps/client-web/tests/query-scope.test.mjs apps/client-web/tests/technical-card.test.mjs`
    → 5 pass / 0 fail,退出码 0。
  - `apps/client-web` 下 `./node_modules/.bin/vite build` → 成功(1.1s),dist/ 已被
    git ignore。这是唯一能校验 .vue 改动语法的手段,验收必跑。
  - 注意:Node 22.22.1 下 `node --test <目录>` 会 MODULE_NOT_FOUND,必须用显式
    文件路径或 glob,不能用 `node --test tests/`。

## 3. 文件清单(逐个)

### 新建(完成后逐个 `git add`,只暂存不 commit)

1. **`apps/client-web/src/components/catalogLetterGroups.js`**(纯逻辑,node:test 可直接 import)
   - `export function buildLetterGroups(brands)`:入参为 `/catalog/tree` 的品牌数组;
     归一化 `String(initial ?? "").trim().toUpperCase()`,单字符 A–Z → 该字母组,
     其余(含空/缺失)→ `#`;输出 `[{key:"A", brands:[…]}, …, {key:"#", brands:[…]}]`,
     组间 A→Z 后 `#`;组内按 `name_cn` 排序;输入 `[]`/非数组 → `[]`,全程不抛错。
2. **`apps/client-web/src/components/catalogDrillOrder.js`**(纯逻辑)
   - `export const DRILL_LABELS`(从 SeriesView 迁来,键值不变,消除重复)。
   - `export function buildDrillSteps(drillConfig, series)`:按 drill_config 顺序映射
     维度步 `{dim, label, values}`;values 取 series 对应字段:model_year→years、
     cc/engine_no→engines、fuel_type→fuel_types、Chassis_code→chassis_codes、
     driving_mode→driving_modes、factory→factories、其余(含 body_type/notes/未知码)
     → `[]`(保留行,标签用原始码,诚实空态,不伪造);`model` 维度视为终点步,
     从有序列表中剔除(由 buildModelStep 单独给)。
   - `export function buildModelStep(series)` → `{dim:"model", label:"车型",
     values: models.map(m => m.name_cn)}`;空/无 models → values `[]`。
   - 任何输入异常(drill_config null、series null)返回安全空结果,不抛错。
3. **`apps/client-web/src/components/SeriesDrill.vue`**
   - Props:`brandId`、`drillConfig`、`series`。内部用上面两个函数取步序列。
   - 渲染:按顺序的维度行(标签 + 值 chips;值行空则"待补充"),最后「车型」行,
     车型 chips 为 router-link 到 `/library/:brandId/:seriesId`。
   - 交互:顺序披露(第 N 维选定后才显示第 N+1 维;drill_config 为空则直接显示
     车型行);**不做跨维度过滤**——series 数据不支持 模型×年款 映射,不伪造。
   - 样式沿用 views 的 scoped 惯例(tokens.css 变量、44px 触达)。
4. **`apps/client-web/tests/catalog-letter-index.test.mjs`**(node:test + strict assert,
   风格对齐 query-scope.test.mjs;import 用相对路径,与 cwd 无关)。

### 修改

5. **`apps/client-web/src/views/BrandsView.vue`**
   - 引入 `buildLetterGroups`;新增 `letterGroups` computed = 对「当前 ownership +
     activeLetter 过滤」后的品牌分组;字母索引栏由组键驱动(全部/A…Z/#),保留既有
     过滤行为;主体从单一 `brand-grid` 改为 `v-for="group in letterGroups"` 的
     「字母标题 + 网格」区块。品牌卡 `.initial` 徽标保持现状逻辑(不额外 churn)。
6. **`apps/client-web/src/views/SeriesView.vue`**
   - 删除本地 DRILL_LABELS,改 import `catalogDrillOrder.js`(品牌头部的维度 tag
     行为与顺序不变);每个 series-card 增加内联展开的下钻面板(挂 SeriesDrill,
     传入 brandId/drillConfig/series),卡片主链接到 ModelView 的既有行为保留。

## 4. 测试设计(先红后绿)

**红**:先写 `catalog-letter-index.test.mjs` 并运行
`node --test apps/client-web/tests/catalog-letter-index.test.mjs` → 因
`../src/components/*.js` 不存在,import 阶段整体失败(非 ok),记录输出为红证据。

用例(green 判定):
1. `buildLetterGroups` 基本分组:混合 initial 的品牌 → 组键有序 A→Z、`#` 最后;
   组内成员正确且按 name_cn 排序;同字母品牌合并同组。
2. `#` 兜底:initial 为 undefined/null/""/"奇"/"3" 的品牌全部落入 `#` 组且不抛错;
   小写 "b" 归一化到 "B" 组。
3. 防崩溃边界:`buildLetterGroups([])` → `[]`;缺 name_cn 的品牌对象不致排序崩溃。
4. `buildDrillSteps` 顺序:drill_config `["model_year","fuel_type","model"]` +
   series 夹具(years/fuel_types/models)→ 输出恰为 [年款, 燃油类型] 两步且顺序
   等于配置顺序(终点 model 剔除);values 分别等于 years/fuel_types。
5. 诚实空态:未知维度码(如 "body_type"/"whatever")保留行、label 用原始码、
   values `[]`;`buildDrillSteps([], series)` 与 `buildDrillSteps(null, null)` → `[]`。
6. `buildModelStep`:series 夹具 → `{dim:"model", label:"车型", values:[车型名…]}`;
   无 models → values `[]`。

夹具直接内联 API 形状(见 §2 字段),不 import .vue、不 fetch、不 import.meta.env。

## 5. 风险与实施顺序

风险与对策:
- **R1 node:test 无法吃 .vue**:逻辑全部下沉两个纯 JS 模块(架构上即为此设计)。
- **R2 `node --test` 目录形式在本机 Node 22 报错**:所有验收命令用显式文件路径。
- **R3 .vue 改动无单测覆盖**:每轮跑 `vite build` 作语法/编译闸门。
- **R4 既有套件回归**:不动 `src/api/index.js`;views 只增不改既有链接行为;
  最后全量重跑既有两套件对比基线(5 pass)。
- **R5 越界**:只在允许路径内写;新文件逐一 `git add`;不 commit/push;
  `git status` 收尾自检(仅允许路径 + .s4/ 变化)。
- **R6 过度设计**:不做跨维度过滤、不做搜索联动、不改徽标样式、不改数据文件。

顺序:
1. 写测试文件 → 跑验收命令取"红"证据。
2. 建 `src/components/` + 两个纯逻辑模块 → 验收命令转"绿"。
3. 改 BrandsView.vue(分组渲染)。
4. 改 SeriesView.vue + 新增 SeriesDrill.vue(顺序钻取)。
5. 验收:`node --test apps/client-web/tests/catalog-letter-index.test.mjs`(根目录)
   → 全绿;`node --test apps/client-web/tests/query-scope.test.mjs
   apps/client-web/tests/technical-card.test.mjs` → 5 pass/0 fail;
   `./node_modules/.bin/vite build` → 成功。
6. `git add` 4 个新文件;`git status --porcelain` 自检越界。
7. 写 `.s4/final.md`(改动清单/测试/逐条验收结果含退出码/未尽事项),结束。
