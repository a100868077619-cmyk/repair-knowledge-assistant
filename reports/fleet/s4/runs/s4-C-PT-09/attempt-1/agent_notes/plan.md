# PT-09 实施计划:品牌字母索引分组 + drill_config 钻取顺序

规划阶段产物(只读分析,未改动任何代码)。任务规格冻结,来源
`docs/design/fleet-pilot-tasklist-draft-v0.1.md` §D/PT-09(只读参考,不改动)。

## 一、任务理解

目录浏览面板两个增强,均在 client-web 内,不改目录数据、不改服务端:

1. **品牌字母索引分组**(BrandsView):品牌列表按首字母分组展示;
   缺 `initial` 的品牌归入 `#` 组(排最后),任何脏数据不得崩溃。
2. **按 brand `drill_config` 的钻取顺序**(SeriesView + 组件):下钻维度
   的展示/提示顺序跟随该品牌 `drill_config` 的实际顺序,而不是硬编码。

### 已核实的数据与契约事实(规划依据)

- 服务端目录树(`services/api-query/src/api_query/app.py:2423-2454`):
  `GET /catalog/tree` → `{market, scope, ownership_labels, brands[]}`,
  每个 brand 含 `brand_id/name_cn/name_en/initial/ownership/group_name/
  drill_config/series_count`。**`initial` 恒为字符串,缺省时为 `""`**
  (`str(brand.get("initial") or "")`,app.py:2435)。
- `GET /catalog/tree/:brandId`(app.py:2457-2506)→ `{brand:{…,
  drill_config}, series[]}`。
- full seed(`config/catalog/vehicle_catalog.cn.full.seed.json`)实测:
  142 个品牌,**18 个 `initial` 为空**(如 `brand.faw_jiefang`、
  `brand.saic_vw`、`brand.bmw_brilliance`)→ `#` 组有真实数据;
  `drill_config` 有 10+ 种顺序组合(如 `['model_year','fuel_type']`、
  `['model','model_year']`、`['Chassis_code','engine_no']`),
  **78 个品牌 `drill_config` 为空**。
- 现状 `BrandsView.vue:34-51`:字母过滤行已存在,但只收非空 initial,
  无 `#` 组、无分组渲染(平铺 grid);缺 initial 的品牌仅在"全部"里可见。
- 现状 `SeriesView.vue:11-23,58-64`:`DRILL_LABELS` 硬编码在视图内,
  `drill_config` 已按序渲染为被动 tag;面包屑"② 选择车系 → 选择年款/变体
  → 资料类型"为硬编码,不随 drill_config 变化。
- `apps/client-web/src/components/` 目录**不存在**,允许路径含
  `src/components/**` → 组件目录为新建。
- 既有测试为纯 `node:test`(`tests/query-scope.test.mjs` 3 用例、
  `tests/technical-card.test.mjs` 2 用例),通过 stub `globalThis.fetch`
  直接 import `../src/api/index.js`,**无组件渲染测试框架、禁止装依赖**
  → 新逻辑的可测部分必须放在纯 `.js` 模块,SFC 由 vite build 编译验证。

### 环境基线(2026-10-27 实测)

- node v22.22.1;`.venv`、`apps/client-web/node_modules` 就位。
- 既有套件逐文件全绿:`node --test tests/query-scope.test.mjs`(3 pass)、
  `node --test tests/technical-card.test.mjs`(2 pass)。
- **注意:`node --test tests/`(目录参数)在本机 node 上直接
  MODULE_NOT_FOUND 报错,不可用**;验收一律用显式文件列表/glob。
- `npm run build`(vite)基线通过(exit 0,~1.1s);`dist/` 已 gitignore。

## 二、文件清单(逐个)

允许路径复查:全部落在 `apps/client-web/src/views/BrandsView.vue`、
`apps/client-web/src/views/SeriesView.vue`、`apps/client-web/src/components/**`、
`apps/client-web/tests/catalog-letter-index.test.mjs` 之内。

### 新建(5 个,完成后须 `git add` 只暂存不提交)

1. **`apps/client-web/tests/catalog-letter-index.test.mjs`**(先写,先红)
   纯 `node:test` 套件,import 下面两个纯模块;用例见第三节。
2. **`apps/client-web/src/components/catalogLetterIndex.js`**(纯逻辑,可测)
   - `letterKey(brand)` → 归一组键:initial 去空格后为单个 `A-Z` → 该字母;
     单个 `a-z` → 大写归一;其余(空串/null/undefined/非字符串/非单字母
     如 `'5'`、`'埃'`)→ `'#'`。任何输入不抛异常。
   - `groupBrandsByLetter(brands)` → `[{letter, brands[]}]`,字母组按
     字典序、`'#'` 组恒排最后;只产生非空组;**组内保持输入顺序**
     (服务端已按 initial+name_cn 排好,客户端不重排);入参非数组/
     null → `[]`。
   - `letterFilterKeys(groups)` → 从分组结果导出过滤行键序列
     (`['A',…,'#']`),供字母过滤行复用。
3. **`apps/client-web/src/components/catalogDrill.js`**(纯逻辑,可测)
   - `DRILL_DIM_LABELS`:把 SeriesView 现有 11 项维度中文映射原样迁入
     (model_year/model/cc/engine_no/fuel_type/Chassis_code/
     transmission_detail/driving_mode/body_type/factory/notes)。
   - `buildDrillSteps(drillConfig)` → `[{dim, label}]`,**严格保持
     drill_config 顺序**;未知维度 label 用原始码(维持现
     `DRILL_LABELS[dim] || dim` 的诚实透传,不掩盖);入参非数组/null/
     undefined → `[]`;非字符串项跳过;不抛异常。
4. **`apps/client-web/src/components/BrandLetterGroups.vue`**(薄 UI)
   props 接 `groupBrandsByLetter` 输出;每组渲染字母标题 + 品牌卡 grid;
   卡片 markup/样式从 BrandsView 平移(router-link 目标、`.brand-card`
   类名与 scoped 样式一并迁入);initial 徽标对 `#` 组品牌用
   `brand.initial || (brand.name_cn || '?').slice(0,1)` 兜底展示。
5. **`apps/client-web/src/components/DrillPath.vue`**(薄 UI)
   props 接 `buildDrillSteps` 输出;按序渲染 `.tag` chip;steps 为空时
   渲染空(显隐由父级 `v-if` 控制,与现状一致)。

### 修改(2 个,已跟踪文件,无需暂存)

6. **`apps/client-web/src/views/BrandsView.vue`**
   - 引入 2 + 4;`letters` 计算属性改为从分组键导出(自动含 `#`);
     过滤逻辑改为按组键匹配(`#` 键选中时 = 选中 initial 为空的品牌,
     修复现 `b.initial === activeLetter` 对空串永不匹配的问题)。
   - 平铺 `brand-grid` 替换为 `BrandLetterGroups`(选中某字母时只渲染
     该组;`全部` 时渲染全部组)。
   - 归属 tab、计数、"全部"按钮行为不变;切 tab 仍重置 activeLetter。
7. **`apps/client-web/src/views/SeriesView.vue`**
   - 删除视图内 `DRILL_LABELS`,改 import `buildDrillSteps` + `DrillPath`;
     "下钻维度"行改为按 drill_config 顺序渲染 DrillPath(空配置时整段
     隐藏,与现状 `drill_config.length` 判断一致)。
   - 面包屑第 ③ 步文案数据化:有 drill_config 时按维度顺序生成
     (如"选择 年款 / 燃油类型"),为空时保持现硬编码"选择年款/变体"
     (不发明兜底顺序,78 个空配置品牌的显示与现状完全一致)。

### 明确不动

- 目录数据文件(`config/catalog/**`)、`src/api/index.js`、
  `ModelView.vue`、服务端、docs/design、packages/fleet_control、reports。
  ModelView 不在允许路径,钻取顺序的落地面止于 SeriesView + 组件。

## 三、测试设计(先红后绿)

### 红点(先)

先只建测试文件并运行:

```
cd apps/client-web && node --test tests/catalog-letter-index.test.mjs
```

此时 `../src/components/catalogLetterIndex.js`、`catalogDrill.js` 尚不
存在 → ERR_MODULE_NOT_FOUND,整套失败(预期红,记录退出码非 0)。

### 用例清单(实现后须全绿)

分组与 `#` 兜底(catalogLetterIndex):
1. 混合输入(A/C/Z + 空 initial)→ 组按字母字典序排列、`#` 组最后。
2. `initial` 为 `null`/`undefined`/`''`/`'  '` → 全部落 `#` 组,不崩溃。
3. 非 A-Z 单字符(`'5'`、`'埃'`)→ `#` 兜底。
4. 小写 `'a'` → 归入 `A` 组(归一化)。
5. `groupBrandsByLetter(null)` / `{}` / `'x'` → `[]`,不抛异常。
6. 品牌守恒:flatten 后与输入等量、无重复、无丢失;无空组。
7. 组内保持输入顺序(断言不重排)。

钻取顺序(catalogDrill):
8. `['model_year','fuel_type']` → 年款、燃油类型,**顺序保持**;
   `['Chassis_code','engine_no']` → 底盘码、发动机(含大小写码原样)。
9. 未知维度 `'sunroof'` → `{dim:'sunroof', label:'sunroof'}`(透传)。
10. `[]`/`null`/`undefined`/非数组 → `[]`;非字符串项被跳过,不崩溃。

SFC(两个 .vue)不在 node:test 覆盖范围(无渲染框架、禁装依赖),
由 `npm run build` 编译通过 + 视图逻辑落在上述纯函数来保障。

### 绿点验收命令(逐条记录退出码)

```
cd apps/client-web
node --test tests/catalog-letter-index.test.mjs        # 新套件全绿
node --test tests/query-scope.test.mjs tests/technical-card.test.mjs tests/catalog-letter-index.test.mjs   # 既有+新,零新增失败(基线 3+2 pass)
npm run build                                           # SFC 编译通过(exit 0)
git add src/components/ tests/catalog-letter-index.test.mjs   # 仅新增文件,不 commit
```

禁止使用 `node --test tests/`(目录参数本机报 MODULE_NOT_FOUND,
见第一节基线)。

## 四、风险与实施顺序

### 风险

- **样式随组件迁移**:brand-card markup 移入 BrandLetterGroups.vue 后,
  scoped 样式必须同步迁移,否则卡片裸奔 → 样式随组件走,类名不变。
- **`#` 键语义冲突**:构造上 `#` 只能来自非 A-Z initial,无碰撞;
  过滤行以组键比较,空串 initial 经 letterKey 归一,不再漏匹配。
- **既有行为回归**:归属 tab 切换重置字母、"全部"按钮、卡片链接目标、
  SeriesView 空配置隐藏下钻行——均保持不变;改动后跑全量套件对照基线。
- **过度设计**:不加搜索、不动 ModelView、不引入 fallback 掩盖空
  drill_config;空配置显示与现状一致。
- **node --test 目录参数陷阱**:只用显式文件列表。
- **git 边界**:只 add 允许路径内新增文件;`.s4/`、dist/ 不入库。

### 顺序

1. 写测试文件 → 跑,确认红(ERR_MODULE_NOT_FOUND,留存输出)。
2. 实现两个纯模块 → 测试转绿。
3. 建 BrandLetterGroups.vue、DrillPath.vue。
4. 改 BrandsView.vue、SeriesView.vue 接线。
5. 全量:新套件 + 既有两套件(对照基线 5 pass)+ `npm run build`。
6. `git add` 新增文件;写 `.s4/final.md`(改动清单、测试、逐条验收
   结果、未尽事项)。
