# PT-23 最终交付记录(语义 vs 结构边界复核,batch14)

- 日期:2026-10-27
- 任务:产出 `docs/contracts/semantic-vs-structure-review-2026-batch14.md`,
  逐条核对 `assess_vehicle_context` 候选语义规则与
  `vehicle-applicability.schema.draft.json` 关键字的对应/不对应关系。

## 1. 改动清单

| 文件 | 操作 | 状态 |
|---|---|---|
| `docs/contracts/semantic-vs-structure-review-2026-batch14.md` | 新增(唯一改动产物) | 已 `git add`(仅暂存,未 commit) |

内容结构:§0 结论摘要;§1 第十四批第 1–2 条要求 → 章节映射;§2 逐条
对照表(R1–R34 共 36 条规则:完全对应 19、对应但不等价 4、语义独有 8、
结构独有 5;另登记 4 项一致性守卫),每条均给代码行引用
(`scripts/contract_draft_validation.py`)与 Schema 关键字+行号
(`vehicle-applicability.schema.draft.json`);§3 「语义通过≠结构通过」
双向声明,附本工作树实测的 5+4 个行为证据(含矩阵 VEH-19/20/21/42 交叉
引用);§4 两层诊断调用边界(入口表、不合并为正式错误契约的三条理由、
`candidate_identity_complete` 解释边界四条);§5 剩余未覆盖面 14 项
(仅登记,未实现);§6 机器验证记录。

未改动任何代码、Schema、夹具、测试、登记表、docs/design/**、
packages/fleet_control/**、reports/**。`.s4/` 不算改动产物。

## 2. 新增/修改的测试

无。本任务为纯只读分析 + 复核记录文档(PT-23 定义:"纯只读分析 + 新
记录文件"),允许路径仅 `docs/contracts/semantic-vs-structure-review-*.md`,
不涉及任何测试文件改动。为验证文档声明与函数行为一致,执行过临时性
只读行为抽查(heredoc 内联脚本,未落盘):确认 `brand_id=" "` 语义阻断
而结构放行、`vehicle.unreviewed_override` 语义通过而结构拒绝(VEH-42)、
`notes=[]`/`context_id=""` 仅结构拒绝、`model_year="abcd"`/`1700`/
`production_date` 非法日期在证据值同步时仅结构拒绝、
`observed_at` 空格分隔时间戳仅结构拒绝、`valid_until==as_of` 判过期。

## 3. 验收命令及结果

机器辅助判据(评审器核验:文件存在 + 两套契约套件零新增失败):

1. 文件存在:`docs/contracts/semantic-vs-structure-review-2026-batch14.md`
   已创建并 `git add`(`git status` 显示 `A`),结论:通过。
2. Python 离线契约套件:
   `.venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'`
   → `Ran 94 tests ... OK`,退出码 0,结论:零失败。
3. 守卫脚本入口:
   `.venv/bin/python scripts/contract_draft_validation.py`
   → 5 行 PASS(示例保持 draft/未虚构;三份 Schema 保持 DRAFT/禁用/与
   候选规则对齐;运行时守卫),退出码 0,结论:通过。
4. Ajv 结构套件:
   `node --test apps/client-web/tests/contract-schema.test.mjs`
   → `# tests 14 / # pass 14 / # fail 0`,退出码 0,结论:零失败。

备注:矩阵中记录的 `cd apps/client-web && npm test` 在本工作树不可用
(`apps/client-web/package.json` 无 `test` 脚本,仅有 dev/build/preview),
实际入口为 `node --test apps/client-web/tests/contract-schema.test.mjs`
(ajv/ajv-formats 依赖已在 `apps/client-web/node_modules` 就位)。该差异
已在复核记录 §6 登记;修改 package.json 超出本批允许路径,未动。

三条人工判据(评审人盲评)对应位置:①每条规则给代码行引用与 Schema
关键字对应 → 记录 §2;②明确声明语义通过≠结构通过且与函数行为一致 →
记录 §3;③未覆盖面清单完整覆盖第 1–2 条要求 → 记录 §1(映射)与 §5。

## 4. 未尽事项

- 均为登记不实现项,见复核记录 §5(14 项):词表直连守卫缺失、
  source-authority Schema 无 Ajv 跨引擎测试、嵌套未知字段语义盲区、
  值域/格式与内容约束仅结构层持有、非空文本判定不等价
  (`minLength:1` 允许全空白)、时间词法口径差异(fromisoformat vs
  RFC3339)、`valid_until > observed_at` 内部一致性两层均无、
  `model_year` 类型二元归一化政策、`source_version` 跨版本政策、
  等值边界 SLA、正式错误契约未定义、实车核验/生产授权两层均不做、
  Schema 两个未引用 `$def`(`dateTimeOrNull`/`evidenceValue`)。
- `npm test` 脚本缺口的修复(在 package.json 增加 test script)超出
  允许路径,留给后续批次。
