# PT-09 最终交付:品牌字母索引分组 + 按 drill_config 顺序钻取

任务规格(冻结)全部达成:BrandsView 字母索引分组(缺 initial 归 `#` 组不崩溃)、
SeriesView/组件按 `brand.drill_config` 顺序钻取(终点步链接既有 ModelView 路由)、
新测试 `catalog-letter-index.test.mjs` 覆盖分组与 `#` 兜底、未改目录数据文件、
既有客户端套件零新增失败。

## 改动清单

### 新增(均已 `git add` 暂存,未 commit)

| 文件 | 内容 |
|---|---|
| `apps/client-web/src/components/catalogLetterGroups.js` | 纯逻辑:`letterKeyOf(initial)`(trim+大写归一,单字母 A–Z,其余→`#`)、`buildLetterGroups(brands)`(组间 A→Z 后 `#`;组内按 name_cn 码点序;非数组/空 → `[]`,缺 name_cn/initial 不抛错) |
| `apps/client-web/src/components/catalogDrillOrder.js` | 纯逻辑:`DRILL_LABELS`(自 SeriesView 迁入,键值不变)、`buildDrillSteps(drillConfig, series)`(严格按 drill_config 顺序;model_year→years、cc/engine_no→engines、fuel_type→fuel_types、Chassis_code→chassis_codes、driving_mode→driving_modes、factory→factories;未知码保留行、label 用原始码、values `[]`;`model` 终点步剔除;异常输入 → `[]`)、`buildModelStep(series)`(`{dim:"model",label:"车型",values:车型名}`) |
| `apps/client-web/src/components/SeriesDrill.vue` | 下钻面板组件:props brandId/drillConfig/series;顺序披露(第 N 维选定后才显示第 N+1 维,无可选值的「待补充」步不阻塞;drill_config 为空直接显示车型行);车型 chips 为 router-link 到 `/library/:brandId/:seriesId`;不做跨维度过滤;样式用 tokens.css 变量、36px 触达 |
| `apps/client-web/tests/catalog-letter-index.test.mjs` | node:test + strict assert,6 用例(见下) |

### 修改(允许路径内)

- `apps/client-web/src/views/BrandsView.vue`:字母索引栏改由分组键驱动(全部 /
  A…Z / `#`,缺 initial 品牌可单独筛选);主体改为按 `letterGroups` 的「字母标题 +
  品牌网格」区块;空态提示;归属 tab、品牌卡与 `.initial` 徽标既有行为不变。
- `apps/client-web/src/views/SeriesView.vue`:删除本地 DRILL_LABELS 改 import
  (头部维度 tag 行为与顺序不变);每张 series-card 改为「主链接(原路由原内容)+
  『按维度下钻』toggle + 内联 SeriesDrill」,主链接到 ModelView 的既有行为保留。

## 新增/修改的测试

- 新增 `apps/client-web/tests/catalog-letter-index.test.mjs`,6 用例:
  1. 基本分组:A–Z 组键有序、同字母合并、组内按 name_cn 排序;
  2. `#` 兜底:initial 为 undefined/null/""/"奇"/"3" 全落 `#` 组且不抛错,小写
     "b" 归一化到 `B` 组,`#` 排最后;
  3. 防崩溃:`[]`/null 输入 → `[]`,缺 name_cn 不致排序崩溃;
  4. `buildDrillSteps` 顺序:严格等于 drill_config 顺序,终点 `model` 剔除,values
     取 series 对应字段;
  5. 诚实空态:未知维度码保留行、label 用原始码、values `[]`;空/null 输入 → `[]`;
  6. `buildModelStep`:车型名列表;无/空 models → values `[]`。
- 既有测试未修改。

## 验收命令及结果(逐条,均从仓库根执行)

1. `node --test apps/client-web/tests/catalog-letter-index.test.mjs`
   → 6 pass / 0 fail,**退出码 0**。
   (先红证据:实现前同命令因模块不存在 pass 0 / fail 1,退出码 1。)
2. `node --test apps/client-web/tests/query-scope.test.mjs apps/client-web/tests/technical-card.test.mjs`
   → 5 pass / 0 fail,**退出码 0**;与改动前基线(5 pass / 0 fail)一致,
   **零新增失败**。
3. `cd apps/client-web && ./node_modules/.bin/vite build`
   → 成功(48 modules transformed,1.11s),**退出码 0**(.vue 编译闸门)。
4. `git status --porcelain` → 仅:4 个新文件 A(已暂存)、BrandsView.vue 与
   SeriesView.vue M(允许路径)、既有 untracked(.s4/ .venv node_modules)。
   **无越界改动;未 commit/push;未装依赖、未联网、未触云。**

## 未尽事项

- 无功能性未尽项。两点已知的设计取舍(均为诚实空态,非遗漏):
  - 组内排序用 name_cn 码点序(确定性、可测),非拼音序;
  - 下钻面板不做跨维度过滤——series 数据不含 模型×年款 映射,伪造过滤会误导,
    按 truth policy 保持诚实披露。
- `#` 组品牌卡片上的首字徽标沿用原逻辑(`initial || name_cn 首字`),未额外改样式
  (避免无关 churn)。
