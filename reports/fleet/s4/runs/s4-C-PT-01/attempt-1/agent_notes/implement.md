# PT-01 实现阶段报告

实现阶段产出。遵循 `.s4/plan.md`,先红后绿,全部验收通过。

## 改动清单(全部为新增,零修改既有文件)

1. `scripts/check_source_registration.py` — 来源登记 fail-closed 写入门禁(核心):
   - `--check <jsonl>` 必选参数;逐行解析 JSONL(跳过空白行);
   - 行形态:包装 `{"record": {...}}` 解包,裸记录对象直接校验,其余产出
     `input_line_invalid_json:<n>` / `input_line_not_object:<n>` /
     `input_record_not_object:<n>` 门禁级 blocker(不崩溃);
   - 复用 `contract_draft_validation.assess_source_authority`(同目录兄弟导入,base 未动);
   - `assess_registration_record` 返回前强制 `sorted(set(...))`;
   - 任一 blocker → 整批拒绝,输出逐行 `LINE n: PASS|REJECT` 与
     `BLOCKERS (sorted, deduplicated):` 聚合并集清单;
   - 退出码:通过=0 / 拒绝=1 / 用法错误=2(argparse 缺参·缺值·多余参数天然 2;
     文件不可读 OSError=2;空文件=2);
   - 纯 stdlib,只读只打印,无写副作用、零云调用、不登记不升级任何来源。
2. `scripts/tests/test_source_registration_gate.py` — 16 个用例(见 final.md §测试)。
3. `scripts/tests/fixtures/source-registration-valid-candidate.json` — 合成合法候选记录。
4. `scripts/tests/fixtures/source-registration-demo-unreviewed.json` — 合成 demo 无审核记录。

## 先红后绿记录

- 红:实现前运行 `scripts/tests/test_source_registration_gate.py` →
  import error(ModuleNotFoundError),rc=1,符合预期;
- 绿:实现后同命令 → 16 tests OK,rc=0。

## 验收结果(摘要,详见 final.md)

- 新测试套件 rc=0;既有 `test_contract_draft_validation.py` 回归 94 tests OK rc=0;
- CLI:夹具包 rc=1 / 合法记录 rc=0 / demo 记录 rc=1 / 用法错误族 5 项全部 rc=2;
- scripts/tests 全量合并跑 121 tests 仅 1 个存量环境 error
  (`test_retrieval_benchmark` 缺 `data/local-pipeline-demo/` 数据目录,隔离复跑同样失败,
  与本次改动无关)。

## 边界遵守

- 仅触碰允许的 3 个 glob 路径;docs/design、packages/fleet_control、reports、登记表零接触;
- 无 commit/push/联网/装依赖/云调用;4 个新文件已 `git add`(未 commit);`.s4/` 未 add。
