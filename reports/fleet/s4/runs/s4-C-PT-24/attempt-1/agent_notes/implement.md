# 实施记录:契约草稿校验时间/类型边界试点(s4-C-PT-24,实现阶段)

实施日期:2026-10-27。实现完全按 `.s4/plan.md` 冻结规格执行,无规格重释。

## 产物(全部在允许路径内,均已 git add 仅暂存、未 commit)

1. **新增** `docs/contracts/vehicle-applicability-time-boundary.synthetic.test.json`
   带时区绿色锚点夹具:7 条 field_evidence 全 verified,时间戳全部为非 UTC 的
   `+08:00` 偏移(observed_at=2026-01-01T08:00:00+08:00、valid_until=2027-01-01T08:00:00+08:00),
   source_version 跨记录异构(fixture-v1/v2/v3/v4),notes 声明 SYNTHETIC TEST FIXTURE ONLY。
   定稿前已用一次性 assess 自检:candidate_identity_complete=True、blockers==[]。
2. **新增** `docs/contracts/vehicle-applicability-time-boundary-naive.synthetic.test.json`
   naive 对照夹具:同骨架但所有时间戳无时区(2026-01-01T00:00:00 / 2027-01-01T00:00:00),
   自检确认 7 行均出 `field_evidence_observed_at_invalid:{f}` + `field_evidence_valid_until_invalid:{f}`。
3. **新增** `scripts/tests/test_contract_draft_validation_time_boundary.py`
   6 个测试类、17 个测试(详见下),映射矩阵 VEH-32/33/34/35/36(docstring 内注明,未改 md)。
4. `scripts/contract_draft_validation.py` **零改动**:写测试前先跑了全量语义探针
   (一次性脚本 /tmp/probe_time_boundary.py,不落仓库),计划中的全部断言在当前实现
   均为绿(含 Python 3.14.4 上小写 `z` 判 invalid 的关键项),contingency 未触发。

## 测试清单(17 个)

- TimeBoundaryFixtureHygieneTest(3):带时区夹具完整候选且生产恒阻断;naive 夹具
  7 行全 invalid;夹具文件 glob 恰为 2 个且保持 draft/runtime_enabled=false/
  SYNTHETIC 声明/时间戳形态(带时区 vs naive)。
- TimezoneAwareTimestampBoundaryTest(5):逐行 naive → 双 invalid;非时间戳形状
  (int/None/数组/空串/乱串/date-only/小写 z)fail-closed;AS_OF 等值三种写法
  (Z、+00:00、+08:00)observed 不算未来、valid_until 算过期;±1 秒边界翻转;
  非 UTC 偏移按 UTC 瞬时比较。
- SourceMetadataTypeBoundaryTest(2):3 字段 × {123, 4.5, True, False, 列表, 字典}
  → source_invalid(False 也走 invalid 而非 missing);3 字段 × {None, "", "  "}
  → source_missing;均断言 production_use_allowed=False。
- CatalogVersionDriftMatrixTest(1,内部 7 行 subTest):baseline/catalog 侧漂移/
  证据侧漂移/两侧一致改新值(完整,不硬编码版本)/catalog 空/None(双码)/删证据行。
- SourceVersionPolicyBoundaryTest(4):跨记录异构零阻断(无任何含 source_version 的
  blocker);统一改写 fixture-v9 完整;单记录漂移完整;source_version 与 catalog.version
  的关系两个方向均不裁决(政策 BLOCKED,检查器不比较)。
- CombinedBoundaryStabilityTest(2):三类边界错误同发时 blockers 有序去重;
  同输入连跑两次结果一致。

## 验收结果(与 final.md 同源)

1. 新套件:`…unittest discover -s scripts/tests -p 'test_contract_draft_validation_time_boundary.py' -v` → Ran 17 tests, OK,**exit 0**
2. 既有守卫:`…-p 'test_contract_draft_validation.py'` → Ran 94 tests, OK,**exit 0**(基线 94,零新增失败)
3. `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python scripts/contract_draft_validation.py` → 5 行 PASS,**exit 0**
4. `cd apps/client-web && node --test tests/contract-schema.test.mjs` → **14 pass / 0 fail**,**exit 0**
5. `git status --short` → 恰好 3 个新文件 A(已暂存),无其他工作树改动

## 越界自查

- 所有 Python 命令带 `PYTHONDONTWRITEBYTECODE=1`,无 `__pycache__` 落盘。
- 探针脚本写在 /tmp,未进仓库;`.s4/` 仅写记录文件,不算改动产物。
- 未触碰 docs/design/**、packages/fleet_control/**、reports/**、登记表、
  apps/client-web/tests/contract-schema.test.mjs(未跟踪,原样未动)。
