# PT-23 实施计划:语义 vs 结构边界复核记录(2026 batch14)

规划阶段产出。只读分析已完成,本文件是规划阶段唯一写入物。

## 1. 任务理解

- **冻结任务**:产出复核记录 `docs/contracts/semantic-vs-structure-review-2026-batch14.md`:
  1. 逐条核对 `assess_vehicle_context`(`scripts/contract_draft_validation.py:141-303`)的候选
     语义规则与 `docs/contracts/vehicle-applicability.schema.draft.json` 关键字的
     对应/不对应关系,**每条给出代码行引用与 Schema 关键字**;
  2. 明确声明**语义通过 ≠ 结构通过**,且与函数行为一致(引函数返回字段行为);
  3. 写明**两层诊断不合并为正式错误契约的调用边界**;
  4. 列出**剩余未覆盖面清单(只列不实现)**。
- **验收**(来自 `docs/design/fleet-pilot-tasklist-draft-v0.1.md` PT-23 节,冻结):
  - 机器辅助:目标文件存在;两套既有契约套件零新增失败。
  - 人工金标准三条(盲评):①每条规则有代码行引用与 Schema 关键字对应关系;
    ②文档明确声明语义通过≠结构通过且与函数行为一致;③未覆盖面清单完整覆盖
    第十四批第 1–2 条要求("复核离线矩阵"、"候选检查器说明和调用边界;不把
    `candidate_identity_complete` 解释为完整契约验证结果"——原文经任务清单冻结引用,
    NEXT_STEPS 现行版本已不含该批次,以任务清单引用为准)。
- **性质**:纯只读分析 + 新增一个记录文件。不改任何代码、Schema、测试、登记表。
- **行为边界**:禁止 commit/push/联网/装依赖/触云;新文件须 `git add`(只 add);
  结束写 `.s4/final.md`。

### 两层对象(已确认的事实基础)

| 层 | 载体 | 职责 |
|---|---|---|
| 语义候选层 | `assess_vehicle_context`(Python,离线,不被运行时导入) | 字段证据覆盖/唯一性/状态/值一致/时间相对判断/冲突存在性;blocker 稳定排序去重(`scripts/contract_draft_validation.py:296`) |
| 结构层 | `vehicle-applicability.schema.draft.json`(Draft 2020-12,Ajv 校验) | 类型/必填/枚举/const/pattern/format/additionalProperties/if-then 形状;allErrors 路径+关键字,顺序不保证 |

跨引擎证据(引用即可,不重跑):`docs/contracts/offline-contract-test-matrix.md`
VEH-17..42(尤其 VEH-19/20/21/30 结构过语义阻断、VEH-22/23/24/25 双层同拒、
VEH-39 两层诊断各自独立、VEH-42 语义过结构拒);`apps/client-web/tests/contract-schema.test.mjs`
"vehicle schema is structural: semantic evidence gaps remain for the Python candidate checker"
与 "Ajv rejects the nested unknown override used in the semantic-only assessment boundary test"。

## 2. 要新建/修改的文件(逐个)

| # | 文件 | 动作 | 说明 |
|---|---|---|---|
| 1 | `docs/contracts/semantic-vs-structure-review-2026-batch14.md` | **新建**(唯一允许路径产物) | 评审记录本体;写完 `git add` 该文件(不 commit)。仓库中此前无任何 `semantic-vs-structure-review-*`,batch14 为首份,序号来自任务书,不自创其他序号 |
| 2 | `.s4/final.md` | 新建 | 收尾报告(改动清单/测试/验收命令与结果/未尽事项);`.s4/` 不算改动产物,不 add |
| — | 其余一切文件 | 零改动 | 不碰 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表、Schema、脚本、测试 |

### 文档结构(batch14)

```
# 语义 vs 结构边界复核记录(2026 第十四批)
头部:状态(复核记录,非契约)、对象文件、基准(commit 3682f2c 行号,同时给函数/常量锚点防漂移)
§1 复核范围与两层职责表(assess_vehicle_context vs Ajv/Schema)
§2 逐条对应表(人工判据①核心)
   表 A 对应层(结构上可对应,含口径差异注记)
   表 B 不对应——语义专属(证据覆盖/唯一/状态裁决/值一致/时间相对/跨字段 OR)
   表 C 不对应——Schema 专属(嵌套未知键、model_year 形状、options/notes/context_id/production_date 形状、冲突条目形状、evidence value 类型)
§3 声明:语义通过 ≠ 结构通过,与函数行为一致(人工判据②)
   双向反例 + L297-303 返回契约(sample_only 恒 true、production_use_allowed 恒 false)
§4 两层诊断不合并为正式错误契约的调用边界
   blocker 稳定序 vs Ajv allErrors 不定序;错误码未批准;调用顺序(先结构后语义、互不替代);运行时禁入
§5 剩余未覆盖面清单(不实现)(人工判据③)
   §5.1 对应第 1 条"复核离线矩阵"的剩余面
   §5.2 对应第 2 条"检查器说明与调用边界"的剩余面
§6 机器辅助验收记录(命令+结果)
```

行号引用规范:格式 `scripts/contract_draft_validation.py:157` / Schema 用
`vehicle-applicability.schema.draft.json` JSON 路径(如 `properties.approval_status.const`,
行 32-34)+ 关键字名(const/pattern/required/additionalProperties/enum/format/
minLength/minItems/uniqueItems/anyOf/type/items/$ref/allOf-if-then)。每条至少一对
(代码行, Schema 关键字或"无对应")。

### 规则枚举骨架(执行时按此 checklist 逐条入表,防漏;行号以当前 HEAD 为准)

语义规则 32 项(代码行 → blocker → Schema 对应 → 对应/部分/不对应):
1. L148-155 非对象早退 `context_must_be_object` ↔ root `type:object`(L9)对应
2. L157-158 `approval_status_must_remain_draft` ↔ `properties.approval_status.const:"draft"`(L32-34)对应
3. L159-160 `runtime_must_remain_disabled` ↔ `properties.runtime_enabled.const:false`(L35-37)对应
4. L162-163 `contract_id_invalid` ↔ `properties.contract_id.const`(L25-27)对应
5. L164-169 `contract_version_invalid`(fullmatch `draft-\d+\.\d+`)↔ `properties.contract_version.pattern`(L28-31)对应
6. L171-173 `contract_field_missing:{f}` ↔ root `required`(L11-23)对应
7. L174-175 `unknown_context_field:{f}` ↔ root `additionalProperties:false`(L10)对应
8. L177-179 `vin_handling_must_be_object` ↔ `properties.vin_handling.type:"object"`(L143-144)对应
9. L181-183 `vin_handling_field_missing:{f}` ↔ `vin_handling.required`(L146-150)对应
10. L184-185 `vin_handling_field_unknown:{f}` ↔ `vin_handling.additionalProperties:false`(L145)对应
11. L186-187 `raw_vin_must_not_enter_knowledge_service` ↔ `vin_handling.properties.raw_vin_in_knowledge_service.const:false`(L152-154)对应
12. L189-196 `vin_handling_field_invalid:{decoder_system|decode_reference}` ↔ `nonEmptyStringOrNull`($defs L262-272, vin L155-160)对应
13. L197-198 `vin_decoder_provenance_incomplete` ↔ root `allOf[0]/allOf[1]` if/then(L184-260)对应(口径差异:语义按 None 判缺,Schema 按"required+minLength 1"判;两者都拒但触发条件不同,需注记)
14. L200-202 `catalog_must_be_object`/`vehicle_must_be_object` ↔ `properties.catalog.type`(L42)/`properties.vehicle.type`(L58)对应
15. L213-216 六必需字段非空(`required_field_missing:{f}`;`_field_value` L127-138 把 market/catalog_version 映射到 catalog.market/version)↔ `catalog.required`(L44-47)+`vehicle.required`(L60-74)部分对应(Schema 允许 null,语义要求非空)
16. L217-218 `engine_code_or_powertrain_code` 跨字段 OR ↔ **无** 不对应(语义专属)
17. L222-226 `conflicts_must_be_list`/`vehicle_field_conflicts_present` ↔ `properties.conflicts` array+`$defs.fieldConflict`(L169-173,399-453)部分对应(Schema 校验条目形状,不裁决存在性)
18. L228-231 `field_evidence_must_be_list` ↔ `properties.field_evidence.type:"array"`(L163-168)对应
19. L234-237 `field_evidence_entry_must_be_object` ↔ `items.$ref #/$defs/fieldEvidence`+`type:"object"`(L164-167,315-317)对应
20. L238-241 `field_evidence_field_missing` ↔ `fieldEvidence.properties.field.type:"string"`(L330)部分对应(Schema 无 minLength,但空白串不在 enum 亦拒)
21. L242-243 `field_evidence_field_unknown:{f}` ↔ `field.enum`(L331-347;与 `VEHICLE_EVIDENCE_FIELDS` L25-29 集合等同,守卫 L871-879 锁定)对应
22. L246-255 `field_evidence_missing:{f}` 必需证据覆盖(6 必需+已填 powertrain 码)↔ **无** 不对应(VEH-19)
23. L260-264 `field_evidence_duplicate:{f}` 每字段唯一 ↔ **无**(`uniqueItems` 不适用于按 field 键去重)不对应
24. L267-270 `field_evidence_status_unknown:{f}` ↔ `fieldEvidence.status`→`vehicleEvidenceStatus.enum`(L306-314,371-373)对应
25. L271-272 `field_evidence_conflict:{f}` ↔ **无** 不对应(结构合法语义阻断)
26. L273-274 `field_evidence_not_verified:{f}`(candidate/unknown)↔ **无** 不对应(VEH-04)
27. L275-276 `field_evidence_value_mismatch:{f}` ↔ **无** 不对应(跨记录一致,VEH-32)
28. L278-283 `field_evidence_source_missing/invalid:{f}:{src}` ↔ `source_system/source_record_id/source_version` `type:"string"`+`minLength:1`+`pattern:"\S"`(L374-388)对应(口径差异:语义把空白串归 missing、Schema 归 pattern;null 语义 missing、Schema type)
29. L285-290 `field_evidence_observed_at_invalid/_in_future` ↔ `observed_at format:"date-time"`(L389-392)部分对应(格式对应;未来判断语义专属)
30. L291-294 `field_evidence_valid_until_invalid`/`field_evidence_expired` ↔ `valid_until format:"date-time"`(L393-396)部分对应(过期判断语义专属,VEH-20/36)
31. L296 blocker 排序去重 ↔ Ajv allErrors 顺序不保证 → §4 调用边界(VEH-39)
32. L297-303 返回 `sample_only:true`/`candidate_identity_complete`/`production_use_allowed:false` → §3 声明(VEH-42 反向)

Schema 专属(入表 C / §5):vehicle 嵌套未知键(VEH-42)、catalog 未知键
(`catalog.additionalProperties:false` L43,语义无对应检查——不对称点)、
`model_year` anyOf 整数 1886-2200/`^\d{4}$`/null(L85-100,语义仅 `_nonempty`)、
`production_date format:"date"`(L101-111)、`options` uniqueItems+items minLength 1
(L133-140)、`notes` minItems 1+minLength 1(L175-182,语义仅查存在性)、
`context_id` nonEmptyStringOrNull(L38-40)、`fieldEvidence.value` anyOf(L349-369)、
`fieldConflict.source_values` minItems 2(L427-451)。

§5 未覆盖面清单素材(只列不实现):
- §5.1(第 1 条离线矩阵剩余面):本记录仅复核 `assess_vehicle_context` ↔ 车辆 Schema;
  RIGHTS/AUTH 族与 source-rights/source-authority Schema 不在本次范围;Ajv 跨引擎
  未覆盖 source-authority 契约(矩阵 L167-170 既知留白);真实实车样本缺失
  (合成样例不能证适用性);`source_year` vs `model_year` 分离仅契约声明无数据核验。
- §5.2(第 2 条检查器/调用边界剩余面):正式错误契约未定义未批准(错误码、顺序、
  码表待责任人);`candidate_identity_complete` 只覆盖字段证据层,不含结构/真实车辆
  核验,不得当完整契约验证;`as_of` 时钟源策略未定(VEH-36 等值边界,正式 SLA BLOCKED);
  `source_version` 跨版本一致性政策留白(VEH-33);catalog/vehicle 嵌套未知键无语义
  检查;notes/context_id/options/model_year/production_date 形状无语义检查;
  evidence `value` 无类型白名单语义;冲突条目内容语义不解析。

## 3. 测试设计(先红后绿点)

纯文档任务,测试 = 机器辅助判据,红绿点如下:

| 点 | 命令 | 当前(红) | 完成后(绿) |
|---|---|---|---|
| R1 文件存在 | `test -f docs/contracts/semantic-vs-structure-review-2026-batch14.md && echo EXISTS` | exit 1(文件不存在,已确认仓库无任何 semantic-vs-structure-review-*) | exit 0 |
| G1 Python 契约套件 | `.venv/bin/python -m unittest discover -s scripts/tests -p 'test_contract_draft_validation.py'` | 基线已录:**94 tests OK, exit 0** | 复跑仍 94 OK, exit 0(零新增失败) |
| G2 Node 契约套件 | `cd apps/client-web && node --test tests/contract-schema.test.mjs` | 基线已录:**14 pass / 0 fail, exit 0**(package.json 无 test 脚本,直接 node --test;ajv/ajv-formats 已在 node_modules) | 复跑仍 14 pass, exit 0 |
| G3(补充)校验入口 | `.venv/bin/python scripts/contract_draft_validation.py` | 基线 PASS, exit 0 | 复跑 PASS, exit 0 |

新文档不被两套套件读取,理论上不影响;复跑是为满足"零新增失败"判据的留痕。
两条基线命令与矩阵 `offline-contract-test-matrix.md` L4-L5、L100 记载一致
(Node 侧矩阵写 `npm test`,但 package.json 无该脚本,实际入口为 `node --test`,
final.md 中注明此差异)。

不新增任何测试文件(边界禁止,且判据不含新增测试)。

## 4. 风险与顺序

风险:
1. **漏规则**(判据①"每条规则")——以 §2 的 32 项枚举为 checklist 逐项入表,
   并从 Schema 关键字反向核对(表 C 收 Schema 专属项)。
2. **行号漂移**——代码零改动前提下风险低;文档头部注明基准 commit 3682f2c,
   每条同时给函数/常量/blocker 码锚点。
3. **判据③覆盖不全**——§5 严格按第十四批第 1–2 条原文分两小节对应。
4. **越界**——只写允许路径文件 + `.s4/`;完成后 `git status` 核对新增仅为
   目标文档(已 add)与 `.s4/`(不 add);不触碰禁改目录。
5. **篇幅失控**(预算 max_tokens 80k / 2 attempts)——一次成文,表格化表述,
   预计 300 行以内,不重复矩阵全文只引用样例编号。

执行顺序:
1. 按 §2 骨架起草 `docs/contracts/semantic-vs-structure-review-2026-batch14.md`;
2. 自核:32 项规则逐项勾、判据①②③逐条对照;
3. `git add docs/contracts/semantic-vs-structure-review-2026-batch14.md`;
4. 跑绿点:R1/G1/G2/G3,记录退出码;
5. 写 `.s4/final.md`(改动清单/测试/验收命令逐条结果/未尽事项);
6. `git status` 终检越界;结束,不等待确认。
