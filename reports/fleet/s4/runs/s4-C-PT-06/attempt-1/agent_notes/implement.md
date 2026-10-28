# PT-06 实施记录(实现阶段)

按 `.s4/plan.md` 顺序执行:服务端先红后绿 → 客户端先红后绿 → 四条验收命令。

## 实施过程

1. **服务端用例(红)**:`test_technical_card.py` 新增
   `TechnicalCardMaterialUnitTypesTest` 5 个用例(ready 计数+中文名 / missing 不虚构
   + card_status 不降级 / conditional 未检索 / error 沿袭 / 树外码 name_cn=None)。
   首跑:13 既有 OK,5 新增全部 `KeyError: 'material_unit_types'`(红点确认)。
2. **服务端实现(绿)**:`app.py` 新增
   `_material_unit_types_from_evidence()`(evidence items → 去重保序类型码 + 每码
   evidence 条数计数)与 `_technical_card_material_unit_types_section()`
   (conditional/error 沿袭 evidence 节;有码 → ready 并查
   `repair_system_tree.cn.json` 顶层 `material_unit_types` 补 `name_cn`,查不到给
   `None` 不造名;无码 → missing 不虚构);`_technical_card_payload` 在 evidence
   装配后调用,返回 dict 在 `evidence` 后新增 `material_unit_types` 键。
   **未动** card_status 聚合、notices、既有四节、schema_version、路由层。
3. **客户端用例(红→绿)**:`technical-card.test.mjs` 保留既有 2 个 API 层用例,
   新增基于真实 SFC 的 SSR 渲染 harness(@vue/compiler-sfc parse/compileScript/
   compileTemplate;import 重写:vue→node_modules/vue/index.mjs 绝对 URL(与
   vue/server-renderer 共享同一 CJS 实例)、vue-router→data-URL mock、../api→
   真实 src/api/index.js;临时 .mjs 导入后手动 setup + proxyRefs + renderToString)
   与 3 个用例(ready 渲染 / missing 渲染无 chip / 旧 payload 无键不渲染)。
   首跑 5 用例:2+1 过、2 红(节不存在);改视图后全绿。
4. **视图实现**:`TechnicalCardView.vue` 在 ③ 证据节与原件阅读之间插入
   `v-if="card.material_unit_types"` 的「④ 材料单元类型」节(badge/message/
   类型 chip ×计数/来源说明,全部复用现有样式),原「④ 原件阅读」改「⑤」。

## 实施中发现并修正的两个问题

- **I1(实现 bug)**:helper 首版用 set 推导式收集每 item 的码,插入顺序受
  PYTHONHASHSEED 随机化,复跑时 types 顺序翻转 → 断言失败。改为按 repair_refs
  原始顺序遍历 + per-item `seen` 集合(dict 插入序即首见序),两种 hash seed 下
  均稳定复现全绿。
- **I2(测试坑)**:模板注释(如 `<!-- ④ 材料单元类型… -->`)会以 comment 节点
  保留在 SSR 输出中,导致"旧 payload 不渲染该节"用例被注释文本误命中。harness
  在断言前统一剥离 `<!--…-->`,断言只对真实渲染内容。

## 验收结果(逐条,退出码为真实进程码)

| # | 命令 | 结果 | 退出码 |
|---|------|------|--------|
| 1 | `.venv/bin/python services/api-query/tests/test_technical_card.py` | Ran 18 tests, OK(13 既有 + 5 新增) | 0 |
| 1b | 同上 + `PYTHONHASHSEED=12345`(顺序确定性复跑) | Ran 18 tests, OK | 0 |
| 2 | `.venv/bin/python services/api-query/tests/test_api_query.py` | 模块导入期 `FileNotFoundError: data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`,0 个用例执行 | 1(**既有失败,与本次改动无关**,证据见下) |
| 3 | `node --test tests/technical-card.test.mjs`(apps/client-web) | 5 tests, 5 pass, 0 fail(2 既有 + 3 新增) | 0 |
| 4 | `node --test tests/query-scope.test.mjs`(apps/client-web) | 3 tests, 3 pass, 0 fail | 0 |
| 附 | `.venv/bin/python services/api-query/tests/test_catalog_cache.py`(相邻 app.py 套件加测) | Ran 5 tests, OK | 0 |

**#2 既有失败证据**:① `data/local-pipeline-demo/` 目录在本工作树不存在,git
从未跟踪该路径(`git log -- data/local-pipeline-demo/` 为空);② 该文件不含任何
technical-card 断言(grep "technical" 零命中);③ 用 `git stash` 暂存本次全部 4
个文件后在原始树上重跑,同样 EXIT=1、同一 FileNotFoundError(stash 已 pop 还原,
diff 完整)。结论:零新增失败。

## 边界自查

- 仅修改 4 个允许路径文件(`git status` 过滤后仅此 4 个 M,无其他改动;
  `git diff --check` 干净);无新增文件 → git add 条款自然满足;
- 未 commit/push、未联网、未装依赖、未触发云服务;
- 未触碰 docs/design/**、packages/fleet_control/**、reports/**、登记表;
- 调试产物已清理(apps/client-web 下临时 dbg 文件已删,/tmp 不在仓库)。
