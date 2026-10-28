# PT-06 交付总结:技术卡可选「材料单元类型」卡节

任务完成。服务端在技术卡装配处新增由 evidence items 派生的
`material_unit_types` 可选节(五态语义:有类型码 → ready;无 → missing 不虚构;
检索未执行/失败沿袭 conditional/error;restricted 不适用),客户端 /card 视图
同步渲染并兼容旧 payload。既有双端套件零新增失败。

## 改动清单(均在允许路径内,无新增文件,未 commit)

| 文件 | 改动 |
|------|------|
| `services/api-query/src/api_query/app.py` | 新增 `_material_unit_types_from_evidence()`(类型码去重保序 + 每码 evidence 计数)与 `_technical_card_material_unit_types_section()`(五态判定 + 从 `repair_system_tree.cn.json` 的 `material_unit_types` 补 `name_cn`,树外码 `name_cn=None` 不造名);`_technical_card_payload` 装配新节,返回 dict 在 `evidence` 后加 `material_unit_types`。不参与 card_status 聚合,schema_version 不变 |
| `services/api-query/tests/test_technical_card.py` | 新增 `TechnicalCardMaterialUnitTypesTest` 5 用例(ready/missing/conditional/error/树外码) |
| `apps/client-web/src/views/TechnicalCardView.vue` | 证据节后插入「④ 材料单元类型」节(`v-if` 旧 payload 不渲染;badge+message+类型 chip×计数+来源说明,复用现有样式);原「④ 原件阅读」→「⑤」 |
| `apps/client-web/tests/technical-card.test.mjs` | 保留 2 个既有 API 用例;新增真实 SFC 的 SSR 渲染 harness 与 3 个渲染断言(ready/missing/无键兼容) |

## 新增/修改的测试

- 服务端 5 个:ready(双码 item 验证去重+计数、message 含「非模型推断」)、
  missing(无 `material_unit` → types=[]、message 含「不虚构」、且 card_status
  不被新节降级)、conditional(空 payload)、error(broken pipeline)、
  树外码(name_cn=None 保留码)。
- 客户端 3 个:ready 渲染(节头+message+chip+×2 计数,原证据/原件节仍在)、
  missing 渲染(节头+message,无类型 chip)、旧 payload(无该键 → 整节不渲染)。

## 验收命令及结果(逐条,退出码为真实进程码)

```text
# 1 服务端技术卡套件
.venv/bin/python services/api-query/tests/test_technical_card.py
→ Ran 18 tests in 0.672s / OK(13 既有 + 5 新增)              退出码 0

# 1b 顺序确定性复跑(hash 随机化防护)
PYTHONHASHSEED=12345 .venv/bin/python services/api-query/tests/test_technical_card.py
→ Ran 18 tests in 0.670s / OK                                退出码 0

# 2 服务端回归
.venv/bin/python services/api-query/tests/test_api_query.py
→ 导入期 FileNotFoundError: data/local-pipeline-demo/
  doc_b48_oil_service.chunks.jsonl,0 用例执行                退出码 1(既有,见下)

# 3 客户端技术卡套件(apps/client-web)
node --test tests/technical-card.test.mjs
→ tests 5 / pass 5 / fail 0(2 既有 + 3 新增)               退出码 0

# 4 客户端回归(apps/client-web)
node --test tests/query-scope.test.mjs
→ tests 3 / pass 3 / fail 0                                  退出码 0

# 附:相邻套件加测(services/api-query)
.venv/bin/python services/api-query/tests/test_catalog_cache.py
→ Ran 5 tests / OK                                           退出码 0
```

### #2 既有失败判定(非本次引入)

`test_api_query.py` 依赖的 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
在本工作树不存在且从未被 git 跟踪;该文件无任何 technical-card 断言;将本次
4 个改动文件 `git stash` 后在原始树上重跑,同一错误、同一退出码 1(stash 已
还原)。故为环境既有缺口,零新增失败。

## 未尽事项

- 无功能性遗留。两个实施期发现(类型码顺序受 hash 随机化、模板注释泄入 SSR
  输出)均已当场修复并纳入测试防护(详见 `.s4/implement.md`)。
- 环境遗留(非本任务范围):`test_api_query.py` 需要本地演示数据
  `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`,本工作树未包含,
  该套件在本工作树上改动前后均无法运行。
