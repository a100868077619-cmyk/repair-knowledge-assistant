# PT-23 收尾报告:语义 vs 结构边界复核记录(2026 第十四批)

## 改动清单

| 文件 | 动作 | 说明 |
|---|---|---|
| `docs/contracts/semantic-vs-structure-review-2026-batch14.md` | 新建并 `git add`(未 commit) | 唯一允许路径产物,214 行。§1 两层职责表;§2 逐条对应表(表 A 对应/部分对应 26 行、表 B 语义专属 6 行、表 C Schema 专属 C1–C10,语义规则编号 1–32 全覆盖,31/32 分别指向 §4/§3);§3 "语义通过 ≠ 结构通过"声明并与 L297-303 返回契约逐字段对齐;§4 两层诊断不合并为正式错误契约的调用边界;§5 剩余未覆盖面清单(§5.1 对应第十四批第 1 条、§5.2 对应第 2 条,只列不实现);§6 机器辅助验收记录 |
| `.s4/implement.md`、`.s4/final.md` | 新建 | 本目录不算改动产物,不 add |

其余一切文件零改动:未触碰 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、
登记表、Schema、脚本、测试;未 commit/push/联网/装依赖/触云。

## 新增/修改的测试

无(任务边界禁止且验收判据不含新增测试;机器辅助判据 = 目标文件存在 + 两套既有契约套件零新增失败)。

## 验收命令及结果(逐条,均在产物落盘并 git add 后于仓库根执行)

1. `test -f docs/contracts/semantic-vs-structure-review-2026-batch14.md && echo EXISTS`
   → 输出 `EXISTS`,**退出码 0**(判据:文件存在)。
2. `.venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'`
   → `Ran 94 tests in 0.033s` / `OK`,**退出码 0**(与写前基线 94 OK 一致,零新增失败)。
3. `cd apps/client-web && node --test tests/contract-schema.test.mjs`
   → `# tests 14 / # pass 14 / # fail 0`,**退出码 0**(与写前基线一致,零新增失败。
   注:矩阵 L4 记 `npm test`,但 package.json 无 test 脚本,实际入口即 `node --test`,
   与矩阵第十批节的执行方式一致)。
4. `.venv/bin/python scripts/contract_draft_validation.py`
   → `PASS vehicle/rights/authority JSON Schemas remain DRAFT, runtime-disabled, and aligned
   with candidate rules` + `PASS runtime guard: these candidate rules do not enable production
   use`,**退出码 0**(补充校验入口,基线一致)。
5. 越界终检:`git status --short` 仅新增已暂存目标文档 + 既存未跟踪项
   (`.s4/`、`.venv`、`node_modules`、`contract-schema.test.mjs` 均在初始快照已存在);
   `git diff HEAD --stat` 仅 1 file changed, 214 insertions(新文件本身)。

## 未尽事项(与文档 §5 一致,均不实现)

- RIGHTS/AUTH 族与各自 Schema 的同等逐条复核不在本次范围;Ajv 尚未覆盖
  source-authority 契约(矩阵既知留白)。
- 正式错误契约(错误码表/排序/与 Ajv 映射)未定义未批准;`candidate_identity_complete`
  仅覆盖字段证据语义层,不得当完整契约验证结果。
- `as_of` 时钟源、`source_version` 跨版本一致性、catalog/vehicle 嵌套未知键语义检查、
  model_year/production_date/options/notes/context_id 形状语义、evidence value 类型白名单、
  冲突条目内容解析、vin 两键空白串 Schema 侧 pattern 兜底,均留待责任人。
- 本记录基准为单 commit 3682f2c;代码/Schema 演进后需按文档所附锚点复核更新。

## 结论

任务完成:复核记录已产出并暂存,四项验收命令全部通过(退出码 0),零越界改动。
三条人工金标准判据(①每条规则有代码行引用与 Schema 关键字对应关系;②语义通过≠结构通过
且与函数行为一致;③未覆盖面清单完整覆盖第十四批第 1–2 条)待评审人盲评。
