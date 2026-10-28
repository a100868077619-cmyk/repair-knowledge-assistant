# PT-09 实现记录(实现阶段产物)

按 `.s4/plan.md` 顺序执行:先写测试(红)→ 纯模块(绿)→ SFC 组件 → 视图接线 → 全量验收。

## 实现摘要

1. `apps/client-web/tests/catalog-letter-index.test.mjs`(新建,10 用例)
2. `apps/client-web/src/components/catalogLetterIndex.js`(新建纯逻辑)
   - `letterKey(brand)`:`initial` 去空格后单个 A-Z/a-z → 大写归一;其余(空串/
     null/undefined/非字符串/'5'/'埃'/'AB'/非对象入参)→ `'#'`;任何输入不抛异常。
   - `groupBrandsByLetter(brands)`:字母组字典序、`#` 恒排最后、只产非空组、
     组内保持输入顺序、品牌守恒;非数组入参 → `[]`。
   - `letterFilterKeys(groups)`:从分组导出字母过滤行键序列。
3. `apps/client-web/src/components/catalogDrill.js`(新建纯逻辑)
   - `DRILL_DIM_LABELS`:SeriesView 原 11 项维度中文映射原样迁入。
   - `buildDrillSteps(drillConfig)`:严格保持 drill_config 顺序;未知维度
     透传原始码;非数组/空 → `[]`;非字符串项跳过。
4. `apps/client-web/src/components/BrandLetterGroups.vue`(新建薄 UI)
   分组渲染品牌卡,markup/scoped 样式自 BrandsView 迁移;
   `#` 组徽标 `brand.initial || (brand.name_cn || '?').slice(0,1)` 兜底。
5. `apps/client-web/src/components/DrillPath.vue`(新建薄 UI)
   按序渲染 `.tag` chip(全局样式,无需迁移);空 steps 渲染空。
6. `apps/client-web/src/views/BrandsView.vue`(修改)
   字母过滤行键改由分组导出(自动含 `#`,修复原 `b.initial === activeLetter`
   对空串永不匹配的漏选问题);平铺 brand-grid 替换为 BrandLetterGroups
   (选字母只渲染该组,"全部"渲染全部组);tab 切换仍重置 activeLetter;
   卡片样式随组件迁出。
7. `apps/client-web/src/views/SeriesView.vue`(修改)
   删除视图内 DRILL_LABELS;下钻维度行改按 drill_config 顺序渲染 DrillPath
   (空配置整段隐藏,与现状一致);面包屑第③步数据化——有 drill_config 时
   按维度顺序生成(如"选择 年款 / 燃油类型"),为空时保持"选择年款/变体"。

## 验收结果(2026-10-27,node v22.22.1,apps/client-web)

| # | 命令 | 结果 | 退出码 |
|---|------|------|--------|
| 0 | `node --test tests/catalog-letter-index.test.mjs`(实现前,红点) | 1 fail:ERR_MODULE_NOT_FOUND(模块未建,预期红) | 1 |
| 1 | `node --test tests/catalog-letter-index.test.mjs` | 10 pass / 0 fail | 0 |
| 2 | `node --test tests/query-scope.test.mjs tests/technical-card.test.mjs tests/catalog-letter-index.test.mjs` | 15 pass / 0 fail(基线 3+2 保持,零新增失败) | 0 |
| 3 | `npm run build`(vite) | 49 modules transformed,✓ built in 1.06s(SFC 编译通过) | 0 |
| 4 | `git add apps/client-web/src/components/ apps/client-web/tests/catalog-letter-index.test.mjs` | 5 个新文件暂存(A),未 commit | 0 |

修复过程一处测试代码问题:首轮绿跑发现 `assert.isTrue` 不是
`node:assert/strict` API(TypeError),改为 `assert.ok` 后全绿——实现模块本身零改动。

## git 状态

- `M apps/client-web/src/views/BrandsView.vue`、`M apps/client-web/src/views/SeriesView.vue`(已跟踪文件,改动)
- `A` 上述 5 个新文件(仅暂存,未提交)
- 无越界改动;目录数据文件、docs/design、packages/fleet_control、reports、登记表未动。
