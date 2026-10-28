# PT-09 实现阶段记录

实现完全按 `.s4/plan.md` 执行,无偏离。

## 实施顺序与结果

1. **先红**:新建 `apps/client-web/tests/catalog-letter-index.test.mjs`(6 用例,对齐
   `query-scope.test.mjs` 的 node:test + strict assert 风格,import 相对路径)。
   `node --test apps/client-web/tests/catalog-letter-index.test.mjs` →
   `ERR_MODULE_NOT_FOUND`(模块未建),pass 0 / fail 1,退出码 1。红证据符合预期。
2. **转绿**:新建 `apps/client-web/src/components/catalogLetterGroups.js`
   (`buildLetterGroups` + `letterKeyOf`,归一化 initial,A–Z 分组、其余入 `#`,
   组间 A→Z 后 `#`,组内按 name_cn 码点序,非数组/空数组 → `[]`,不抛错)与
   `catalogDrillOrder.js`(`DRILL_LABELS` 自 SeriesView 迁入、`buildDrillSteps`
   按 drill_config 顺序映射 values、`model` 终点步剔除、未知码保留行 label 用原始码
   values `[]`、`buildModelStep` 车型终点步)→ 同命令 6 pass / 0 fail,退出码 0。
3. **BrandsView.vue**:引入 `buildLetterGroups`/`letterKeyOf`;字母索引栏改由分组键
   驱动(全部 / A…Z / #,缺 initial 品牌首次可见可选);主体改为
   `v-for="group in letterGroups"` 的「字母标题 + brand-grid」区块;空态提示;
   归属 tab 与品牌卡(含 `.initial` 徽标)既有行为不变。
4. **SeriesView.vue + SeriesDrill.vue**:删除本地 DRILL_LABELS 改 import(头部维度
   tag 行为不变);series-card 由整卡 router-link 改为「主链接(原内容原路由)+
   『按维度下钻』toggle + 内联 SeriesDrill 面板」;SeriesDrill 顺序披露(第 N 维
   选定后才显示第 N+1 维;无可选值的维度视为待补充步不阻塞;drill_config 为空直接
   显示车型行),车型 chips 为 router-link 到 `/library/:brandId/:seriesId`;
   不做跨维度过滤(数据不支持,不伪造)。修正了一处 Vue3 v-if/v-for 同元素陷阱
   (改用 `<template v-for>` 包裹)。

## 验收(全部从仓库根执行)

| 命令 | 结果 | 退出码 |
|---|---|---|
| `node --test apps/client-web/tests/catalog-letter-index.test.mjs` | 6 pass / 0 fail | 0 |
| `node --test apps/client-web/tests/query-scope.test.mjs apps/client-web/tests/technical-card.test.mjs` | 5 pass / 0 fail(与基线一致,零新增失败) | 0 |
| `cd apps/client-web && ./node_modules/.bin/vite build` | 成功,48 modules transformed,1.11s | 0 |

## 暂存与自检

- `git add`:SeriesDrill.vue、catalogLetterGroups.js、catalogDrillOrder.js、
  catalog-letter-index.test.mjs(只暂存,未 commit)。
- `git status --porcelain`:仅 4 个 A(新文件)+ 2 个 M(BrandsView/SeriesView,
  允许路径)+ 既有 untracked(.s4/ .venv node_modules)。无越界改动。
- 未触碰:目录数据文件、API、router、ModelView、docs/design/**、
  packages/fleet_control/**、reports/**。

未尽事项见 `.s4/final.md`。
