# final.md — 契约草稿校验时间/类型边界试点(s4-C-PT-24)

完成日期:2026-10-27。规格冻结执行,验收全部通过,`scripts/contract_draft_validation.py` 零改动。

## 改动清单(均已 `git add` 仅暂存,未 commit;无其他工作树改动)

| 文件 | 类型 | 说明 |
|---|---|---|
| `docs/contracts/vehicle-applicability-time-boundary.synthetic.test.json` | 新增 | 带时区绿色锚点夹具:7 条 verified 证据,时间戳全部 `+08:00` 非 UTC 偏移(钉住"先归一化到 UTC 再比较"),source_version 跨记录异构(fixture-v1/v2/v3/v4,钉住"无跨记录一致性政策") |
| `docs/contracts/vehicle-applicability-time-boundary-naive.synthetic.test.json` | 新增 | naive 对照夹具:同骨架但所有时间戳无时区,候选检查必须逐行 fail-closed(VEH-35 文件级工件) |
| `scripts/tests/test_contract_draft_validation_time_boundary.py` | 新增 | 边界回归套件:6 类 17 测试,映射 VEH-32/33/34/35/36(矩阵文档不在允许路径,映射写在测试 docstring) |
| `scripts/contract_draft_validation.py` | **未改** | 写测试前先跑全量语义探针,全部计划断言在当前实现为绿(含 Python 3.14.4 上小写 `z` 判 invalid),contingency("先红才改")未触发 |

## 新增测试(17 个,映射矩阵登记项)

- **TimeBoundaryFixtureHygieneTest**(3):夹具自卫生——绿色锚点完整且生产恒阻断;naive 夹具 7 行双 invalid;glob `docs/contracts/*time-boundary*.synthetic*.json` 恰为 2 个文件且保持 draft / runtime_enabled=false / SYNTHETIC 声明 / 各自时间戳形态。
- **TimezoneAwareTimestampBoundaryTest**(5,VEH-35/36):逐字段 naive → `field_evidence_{observed_at,valid_until}_invalid`;非时间戳形状(int/None/数组/空串/乱串/date-only/小写 z)fail-closed;AS_OF 等值三种写法(`Z`、`+00:00`、`+08:00`)observed_at 不算未来、valid_until 算过期;±1 秒边界翻转;非 UTC 偏移按 UTC 瞬时比较。
- **SourceMetadataTypeBoundaryTest**(2,VEH-34):source_system/source_record_id/source_version × 数字/布尔/数组/字典 → `field_evidence_source_invalid:{field}:{meta}`(布尔 `False` 走 invalid 而非 missing);× None/空串/纯空白 → `field_evidence_source_missing:{field}:{meta}`;全行 production_use_allowed=False。
- **CatalogVersionDriftMatrixTest**(1 测试内 7 行 subTest,VEH-32):baseline 完整;catalog 侧漂移 / 证据侧漂移 → mismatch 阻断;两侧一致改新值仍完整(比较上下文 vs 证据,不硬编码版本);catalog.version 空/None → `required_field_missing:catalog_version` + mismatch;删证据行 → `field_evidence_missing:catalog_version`。
- **SourceVersionPolicyBoundaryTest**(4,VEH-33):跨记录 source_version 异构零阻断(不存在任何含 source_version 的 blocker);统一改写新值完整;单记录漂移完整;source_version 与 catalog.version 的关系两个方向均不裁决——政策 BLOCKED,检查器不得擅自比较;生产使用恒阻断(`production_blocker=contract_not_approved`)。
- **CombinedBoundaryStabilityTest**(2):三类边界错误同发时 blockers == sorted(set(blockers));同输入连跑两次结果一致。

## 验收命令及结果(逐条)

1. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation_time_boundary.py' -v`
   → **Ran 17 tests … OK,exit 0**(新套件全绿)
2. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'`
   → **Ran 94 tests … OK,exit 0**(与规划期基线 94 一致,零新增失败)
3. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/contract_draft_validation.py`
   → **5 行 PASS,exit 0**(既有契约守卫零新增失败)
4. `cd apps/client-web && node --test tests/contract-schema.test.mjs`
   → **14 pass / 0 fail,exit 0**(客户端契约测试零新增失败)
5. `git status --short`
   → 恰好 3 个新文件 `A` 已暂存(2 夹具 + 1 测试),其余仅会话前已存在的未跟踪项(`.s4/`、`.venv`、`apps/client-web/node_modules`、`apps/client-web/tests/contract-schema.test.mjs`),无越界改动。

## 未尽事项

1. **空格分隔时间戳分歧**(刻意未纳入断言):Python `_parse_datetime` 接受 `"2026-01-01 08:00:00+08:00"`(空格分隔判有效),Ajv/RFC3339 拒绝。断言任一侧都等于单方设定政策,留待政策裁决后补用例。
2. **`npm test` 不可用**:`apps/client-web/package.json` 无 `test` 脚本,矩阵文档所写执行方式在本工作树不可用;验收统一用 `node --test tests/contract-schema.test.mjs` 直跑。该 mjs 为未跟踪文件,按边界未动。
3. **矩阵文档未登记新行**:`docs/contracts/offline-contract-test-matrix.md` 不在允许路径,新夹具/新测试与 VEH-32/33/34/35/36 的映射仅写在测试文件 docstring 中,待后续有权限的会话补登记。
4. `scripts/contract_draft_validation.py` 零改动:本轮为"钉住既有语义"的边界回归,无任何检查器行为变化,故无"红→最小改动→绿"证据链可记。
