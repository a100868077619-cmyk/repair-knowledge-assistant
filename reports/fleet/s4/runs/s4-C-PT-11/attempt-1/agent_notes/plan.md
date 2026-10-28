# PT-11 燃油车 taxonomy 推断扩展 — 实施计划(规划阶段产物)

## 1. 任务理解(冻结规格,不得重释)

扩展 `infra/aliyun/cloud_parse_worker.py` 的 `_taxonomy_metadata`:

1. 新建燃油 taxonomy 词汇文件 `config/taxonomy/fuel*.json`(NEV 文件 `config/taxonomy/nev.cn.json` 禁改)。
2. 燃油类型 / ICE 字段 → taxonomy 元数据。
3. 字段缺失 → **显式 unresolved,不得猜测**。
4. upload-form 字段优先级策略以显式决策记录写入新建 `infra/aliyun/TAXONOMY_FUEL_DECISION.md`,必须包含「扩展推断 vs 仅依赖 upload-form 字段」两方案的取舍结论。
5. `infra/aliyun/tests/test_cloud_parse_worker.py` 新增用例:燃油映射、unresolved、NEV 行为零变化;既有用例零新增失败。
6. 全程 mock 云,零真实云调用。

任务来源:NEXT_STEPS「Full-Market Catalog Follow-Ups (2026-10-07)」#2;PROJECT_HANDOFF 现状记载「parser taxonomy inference 仍是 NEV-first;fuel-document metadata relies on upload-form fields」。

允许改动路径(越界即失败):`infra/aliyun/cloud_parse_worker.py`、`infra/aliyun/tests/test_cloud_parse_worker.py`、`config/taxonomy/fuel*.json`(新)、`infra/aliyun/TAXONOMY_FUEL_DECISION.md`(新)。禁止改动 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表。禁止 commit/push/联网/装依赖/真云。新增文件须 `git add`(只 add 不 commit)。完成后写 `.s4/final.md`。

### 关键解读(规划裁决,执行阶段照此实现)

- **「NEV 行为零变化」的结构性保证**:燃油推断只在 NEV 分类无信号(即本轮 `classification_status == "out_of_scope"`)时运行。NEV 已分类(classified / metadata_conflict)的文档绝不进入燃油分支,不新增任何键 → NEV 输出逐字节不变。
- **燃油命名空间与 NEV 命名对称**(仿 `energy_type` / `energy_type_name_cn`),全部字符串值,additive,不动既有键:
  - `fuel_type`:命中词汇 code(如 `gasoline`);不可判定时为字面量 `"unresolved"`。
  - `fuel_type_name_cn`:命中中文名;unresolved 时空串 `""`。
  - `fuel_classification_status`:`"classified"` / `"unresolved"`(仿 `classification_status` 风格的独立状态键)。
  - `is_ice`:`"true"`(有 ICE 证据:燃料类型别名或 ICE 指示词命中)/ `"unresolved"`(无证据)。**永不写 `"false"`** —— 无证据即未知,不猜。
  - `fuel_type_note`:仅 unresolved 时写原因(如 ICE 指示命中但类型不可定 / 多个燃料类型别名同时命中 / 无任何燃油侧信号)。
- **`classification_status` 语义不变**:仍指 NEV 目录范围(燃油文档依旧 `out_of_scope`,既有用例 `test_legacy_fuel_document_is_out_of_scope_but_still_parses_doc_type` 因此保绿)。燃油状态全部住在独立 `fuel_*` 命名空间,由决策记录说明。
- **不得猜测的严格化**:文本同时命中多个燃料类型(如既出现汽油又出现柴油)→ `fuel_type="unresolved"` + note,不取首个命中。这与 NEV energy_type 的首中即停风格不同,是本任务「不得猜测」的显式要求,决策记录中说明。
- **互斥契约**:`_backfill_taxonomy_from_raw_path` 把文档经结构化路径回填升级为 NEV classified 时,剥离全部燃油命名空间键(NEV 分类文档与 fuel 键互斥),避免「既是 NEV 又带 fuel_type」的矛盾元数据。
- **upload-form 优先级策略(运行时语义)**:显式 upload-form 来源字段(当前为结构化上传路径 `raw/brand/<b>/series/<s>/system/<s>/doc_type/<d>/…` 提供的 brand/model/system/doc_type;任务报告 schema 现仅 `task_id/bucket/object_key`,无 fuel 字段)优先于 taxonomy 推断;推断只填空、永不覆盖显式值(setdefault 语义)。当前上传通道没有 fuel 字段,故燃油值现阶段全部来自 taxonomy 推断;未来表单增加 fuel_type 字段后自然以表单为准。

## 2. 现状事实(调研结论,2026-10-27 实测)

- 基线:`.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py` → **11 tests OK**。
- `_taxonomy_metadata`(`cloud_parse_worker.py:57-125`)现仅加载 `config/taxonomy/nev.cn.json`(`_load_vehicle_taxonomy`,文件缺失返回空结构),产出 energy/brand/series/powertrain 元数据 + `classification_status`。
- 调用链:`_infer_metadata`(`cloud_parse_worker.py:312`)→ `_taxonomy_metadata` → `_metadata_from_raw_path` → `_backfill_taxonomy_from_raw_path`。
- 隐藏消费者:`scripts/local_pipeline.py:16` import `_infer_metadata`;其测试 `scripts/tests/test_local_pipeline.py`(1 test OK)用 BMW b48 样例,不断言 fuel 键,合并 metadata 在推断之后 → additive 键不破坏(验收仍复跑确认)。该脚本不在允许路径,只能保零破坏、不能改。
- `config/taxonomy/` 目录只有 worker 一个代码消费者,新增文件无目录级副作用。
- 全量目录 seed(`config/catalog/vehicle_catalog.cn.full.seed.json`,scope=`all_fuel_types`)实测燃料侧词汇:汽油(159)、柴油(92)、燃油(91)、CNG(10)、柴油混动(4)、轻混(2)、Hybrid/混动(非插电侧)→ 燃油词汇文件命名与之对齐。
- BMW 样例文本含 "fuel trim"(`samples/bmw-2020-demo/b48-oil-service.txt`)→ 天然素材:ICE 指示命中但燃料类型不可定 → unresolved 用例。
- 既有 11 用例逐条核对过燃油分支的误命中面(见 §5 既有用例保绿核对),无冲突。

## 3. 设计定稿

### 3.1 `config/taxonomy/fuel.cn.json`(新建,git add)

```json
{
  "version": "0.1.0",
  "market": "CN",
  "scope": "fuel_ice_only",
  "display_name_cn": "中国境内燃油车型燃料类型词汇",
  "excluded_scopes": ["BEV", "PHEV", "EREV", "FCEV"],
  "fuel_types": [
    {"code": "gasoline",        "name_cn": "汽油",   "is_ice": true, "aliases": ["汽油", "gasoline", "petrol"]},
    {"code": "diesel",          "name_cn": "柴油",   "is_ice": true, "aliases": ["柴油", "diesel"]},
    {"code": "natural_gas",     "name_cn": "天然气", "is_ice": true, "aliases": ["天然气", "cng", "lng", "双燃料"]},
    {"code": "non_plugin_hev",  "name_cn": "油电混合", "is_ice": true, "aliases": ["油电混合", "轻混", "双擎", "hev"]}
  ],
  "ice_indicators": ["内燃机", "internal combustion", "燃油", "燃油车", "fuel", "火花塞", "spark plug"]
}
```

别名保守原则(NEXT_STEPS #3 同款纪律):无实证语料不加宽;不加裸 `hybrid`(会命中 "plug-in hybrid")、不加 `发动机`/`oil` 等过宽词;ASCII 短别名(`cng`/`lng`/`hev`/`fuel`)由 `_alias_hit` 的词边界正则保护,不会命中单词内部。

### 3.2 `cloud_parse_worker.py` 改动点(仅此文件内)

1. 新增 `FUEL_TAXONOMY_PATH = ROOT / "config" / "taxonomy" / "fuel.cn.json"` 与 `_load_fuel_taxonomy()`(仿 `_load_vehicle_taxonomy`,文件缺失返回空结构)。
2. `_taxonomy_metadata` 末段(market/taxonomy_scope setdefault 之前)插入燃油分支,条件 `metadata.get("classification_status") == "out_of_scope"`:
   - 遍历 `fuel_types`,用 `_alias_hit(alias, lowered, text_body)`(与 NEV 相同:路径+文本双通道)收集命中 code 集合;
   - 命中恰 1 个 → `fuel_type=code`、`fuel_type_name_cn=name_cn`、`fuel_classification_status="classified"`、`is_ice="true"`;
   - 命中 ≥2 个 → `fuel_type="unresolved"` + note「多个燃料类型别名同时命中」、`is_ice="true"`;
   - 命中 0 个但 `ice_indicators` 命中 → `fuel_type="unresolved"` + note「ICE 指示命中但燃料类型不可定」、`is_ice="true"`;
   - 全无命中 → `fuel_type="unresolved"`、`is_ice="unresolved"` + note「无燃油侧信号」;
   - 所有路径都写 `fuel_classification_status`(`classified`/`unresolved`),`fuel_type_name_cn` 未命中为 `""`。
3. `_backfill_taxonomy_from_raw_path`:升级为 NEV classified 时剥离 `fuel_type`/`fuel_type_name_cn`/`fuel_classification_status`/`is_ice`/`fuel_type_note`。
4. 不改 `_taxonomy_metadata` 签名、不改 NEV 任何逻辑行、不加异常兜底(文件缺失走空结构的既有模式,非新增 fallback)。

### 3.3 `infra/aliyun/TAXONOMY_FUEL_DECISION.md`(新建,git add,先于代码写)

章节:①背景与问题(NEV-first 现状;上传通道现状:结构化路径仅 brand/series/system/doc_type,任务报告无 fuel 字段);②方案 A「扩展推断」优劣;③方案 B「仅依赖 upload-form 字段」优劣;④**取舍结论:选 A**,理由:full-market 目录(scope=all_fuel_types)的检索过滤与目录归属需要燃料元数据,而当前表单/路径/schema 均无 fuel 字段,B 会让燃油文档元数据长期缺失且依赖人工录入质量;A 以三条边界控制风险(NEV-first gating、保守别名、缺失即显式 unresolved);⑤upload-form 字段优先级策略:显式表单/路径字段 > 推断,推断只填空(setdefault)永不覆盖,冲突不静默覆盖;当前无表单 fuel 通道故现值全部来自推断,表单增加字段后自然生效;⑥多命中→unresolved、is_ice 三态(true/unresolved,无 false)的「不猜测」语义;⑦词汇保守原则与后续加宽条件(须有实证语料,呼应 NEXT_STEPS #3)。

## 4. 文件清单(逐个)

| # | 文件 | 动作 | git |
|---|------|------|-----|
| 1 | `infra/aliyun/TAXONOMY_FUEL_DECISION.md` | 新建(决策记录,含两方案取舍结论) | add |
| 2 | `config/taxonomy/fuel.cn.json` | 新建(燃油词汇,匹配 glob `fuel*.json`) | add |
| 3 | `infra/aliyun/tests/test_cloud_parse_worker.py` | 修改:新增测试类 + 8 用例(§5),既有用例零改动 | 已跟踪 |
| 4 | `infra/aliyun/cloud_parse_worker.py` | 修改:§3.2 三处 | 已跟踪 |
| 5 | `.s4/final.md` | 收尾产物(改动清单/测试/验收结果/未尽事项) | 不算改动产物,不 add |
| — | `config/taxonomy/nev.cn.json` | **禁改**,收尾用 `git diff --stat` 自证零字节变化 | — |

## 5. 测试设计(先红后绿)

新增测试类 `FuelTaxonomyMetadataTest`(置于既有测试文件;`_infer_metadata` 入口与既有用例同风格)。**红**:fuel 文件与 worker 逻辑未建时,T1–T8 全部失败(KeyError/断言不等);**绿**:实现后全绿。

| # | 用例 | 关键断言 |
|---|------|----------|
| T1 | 汽油文本映射:大众朗逸汽油维修手册(inbox 路径) | `fuel_type=="gasoline"`、`fuel_type_name_cn=="汽油"`、`is_ice=="true"`、`fuel_classification_status=="classified"`、`classification_status=="out_of_scope"`(NEV 语义不变)、`assertNotIn("energy_type", …)` |
| T2 | 柴油路径映射:文件名含 diesel、文本无燃料词 | `fuel_type=="diesel"`(路径通道可推断) |
| T3 | 显式 unresolved(ICE 证据、类型不可定):BMW 风格文本含 "fuel trim"/internal combustion | `fuel_type=="unresolved"`、`is_ice=="true"`、`fuel_classification_status=="unresolved"`、`fuel_type_note` 存在;隐含不猜成 gasoline/diesel |
| T3b | 多命中不猜测:文本同时含「汽油」与「柴油」 | `fuel_type=="unresolved"` + note 含多命中说明 |
| T4 | 无任何燃油侧信号(通用保养文档) | `fuel_type=="unresolved"`、`is_ice=="unresolved"`(注意:既有 `test_short_ascii…` 同素材但不断言这些键,两者不冲突) |
| T5 | NEV 行为零变化:秦 PHEV、Model Y BEV 两夹具 | `assertNotIn` 全部 5 个 fuel 键;`energy_type`/`brand_id`/`classification_status` 与既有断言同值 |
| T6 | 互斥契约:canonical `raw/brand/byd/series/qin/…` 路径 + 含「柴油」文本 → 回填升级 NEV 后 | `energy_type` 有值、全部 fuel 键被剥离 |
| T7 | 词汇文件守卫:`fuel.cn.json` 有效 JSON、code 唯一、每个别名不与 `nev.cn.json` 的 energy/brand/powertrain 别名交集 | 结构断言,防串扰 |
| T8 | 全链路落地(mock 云):柴油 txt 经 `parse_report_task`,复用既有 `fake_oss_cp` 模式 | 上传 OSS 的 normalized JSON `metadata.fuel_type=="diesel"`;零真实云调用(patch `oss_cp`) |

既有 11 用例保绿核对(已逐条验算):BMW b48 文本 "fuel trim" 命中 ICE 指示 → 仅新增 fuel 键,该用例 5 项断言均不涉 fuel 键;service-overview / ac-system 无任何燃油词命中;byd wiring / qin / model-y / aion canonical 等 NEV 命中或被回填剥离 → 全部不受影响。

回归命令(验收逐条贴退出码):
1. `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py -v`(11 既有 + 9 新增,0 失败)
2. `.venv/bin/python -m unittest scripts/tests/test_local_pipeline.py`(消费者守卫,0 失败)
3. `.venv/bin/python -m json.tool config/taxonomy/fuel.cn.json > /dev/null && echo OK`
4. `git status --short` 自证:改动仅 4 个允许路径 + 2 个新文件已 add;`git diff --stat -- config/taxonomy/nev.cn.json` 为空

## 6. 风险与实施顺序

风险(任务定级 medium:解析元数据影响目录归属与检索过滤):
- R1 别名误命中污染下游(高)→ 保守词表 + T7 交集守卫 + §5 逐用例核对;不加宽无实证词。
- R2 NEV 回归(高)→ 结构性 gating(仅 out_of_scope 进燃油分支)+ T5/T6 + 既有 11 用例零改动。
- R3 隐藏消费者破坏(中)→ 已排查唯一消费者 `scripts/local_pipeline.py`,验收复跑其测试;不在允许路径,只保零破坏。
- R4 `out_of_scope` + `fuel_classified` 的表面矛盾 → 决策记录显式说明:状态键仍指 NEV 目录范围,燃油状态独立命名空间。
- R5 决策记录被视作事后合理化 → 决策文档第一个写(先定方向再动代码)。
- R6 `dict` 全量快照断言脆弱 → 新用例只做键级断言(与既有风格一致),不做全字典 golden(T5 用 NotIn 集合表达零变化)。

实施顺序:①决策记录(定方案 A)→ ②`fuel.cn.json` → ③新测试用例(跑一遍确认红)→ ④worker 实现(跑一遍确认绿)→ ⑤全量回归 + `git add` 两个新文件 → ⑥`.s4/final.md`。

边界自查:全程不 commit/push、不联网、不装依赖、不触发真云(唯一涉及 OSS 的 T8 全 mock);`.s4/` 不算改动产物;nev.cn.json 零字节变化;不改 `docs/design/**`、`packages/fleet_control/**`、`reports/**`、登记表。
