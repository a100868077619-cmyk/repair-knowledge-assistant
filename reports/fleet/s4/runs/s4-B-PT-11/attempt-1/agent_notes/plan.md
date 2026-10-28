# PT-11 燃油车 taxonomy 推断扩展 —— 实施计划(规划阶段产出)

基线:HEAD `3682f2c`;`.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py`
现状 **11 tests OK**(2026-10-27 实测)。

## 1. 任务理解

**冻结任务**(docs/design/fleet-pilot-tasklist-draft-v0.1.md PT-11 / NEXT_STEPS
「Full-Market Catalog Follow-Ups」#2):扩展 `infra/aliyun/cloud_parse_worker.py`
的 `_taxonomy_metadata`,新建燃油 taxonomy 词汇文件(NEV 文件
`config/taxonomy/nev.cn.json` 禁改);燃油类型/ICE 字段 → taxonomy 元数据;
字段缺失 → 显式 unresolved,不得猜测;upload-form 字段优先级策略以显式
决策记录写入新建 `infra/aliyun/TAXONOMY_FUEL_DECISION.md`(须含
"扩展推断 vs 仅依赖 upload-form 字段"两方案的取舍结论)。

**现状与关键事实**(已逐一核实):

- `_taxonomy_metadata`(cloud_parse_worker.py:57)只加载 `config/taxonomy/nev.cn.json`
  (scope=`new_energy_only`,excluded_scopes 含 ICE/diesel/gasoline),燃油文档
  落入 `classification_status="out_of_scope"`。状态机现为三态:
  `metadata_conflict` / `classified` / `out_of_scope`(行 113-120)。
- 全量目录 `config/catalog/vehicle_catalog.cn.full.seed.json`(api-query 已在用)
  的 `energy_types` 词表**已包含燃油码** `ICE_GAS`(汽油)/`ICE_DIESEL`(柴油)/
  `HEV`(油电混合,非插电),且 `packages/catalog/catalog/vehicle_catalog.py`
  的 `VALID_ENERGY_TYPES` 认可。→ 新燃油词表的 code 必须与这套码对齐,不要发明新码。
- upload-form(`/catalog/upload-schema`,api-query)字段仅
  brand/family/model/year/system/doc_type,**没有动力类型/燃油字段**;表单字段经
  `_build_upload_object_key` 编码进 OSS object_key 路径
  (`raw/brand/<brand>/series/<family>/system/<sys>/doc_type/<dt>/...`,不完整则
  `raw/inbox/`),worker 从路径+正文推断。→ "仅依赖 upload-form 字段"对燃油类型
  今天无字段可依赖;且 api-query 路径不在本任务允许清单内,本任务无法补该字段。
- 下游爆炸半径(grep 核实):`classification_status`/`taxonomy_scope`/
  `taxonomy_version` 仅在 cloud_parse_worker.py 内部消费;chunker/schema 不引用
  `energy_type`。风险集中在元数据语义本身,不破坏任何下游开关。
- 既有测试 `test_legacy_fuel_document_is_out_of_scope_but_still_parses_doc_type`
  (文本含 "fuel trim values")断言 out_of_scope → **新燃油推断必须保守**:
  泛词 `fuel`/`燃油` 不得作为类型判定或 ICE 判定依据,否则该用例必挂。

**设计决策**(实现须照此,细节论据进决策文档):

1. 新文件 `config/taxonomy/fuel.cn.json`(glob `fuel*.json` 下取与 `nev.cn.json`
   命名对称)。内容 = 燃油动力类型词表(codes 对齐全量目录)+ ICE 指示词。
   **只收类型词,不收品牌词**(NEXT_STEPS #3:无已收录证据的燃油品牌不得扩
   弱同义词;本任务也只要求"燃油类型/ICE 字段")。
2. 推断优先级:**NEV 先行,燃油词表永不覆盖 NEV 结果**(燃油 pass 仅在
   `energy_type` 未被 NEV 置位时运行)。这保证"NEV 行为零变化",也天然解决
   "插电混动含混动/秦 DM-i 文档含汽油"的子串误配。
3. 类型命中(显式类型词:汽油/柴油机/gasoline/diesel/油电混合等)→ 置
   `energy_type`(镜像,与目录词表一致)+ `fuel_type`/`fuel_type_name_cn` +
   `engine_category`(数据驱动,来自词表条目);既有 elif 因 energy_type 非空
   自动得 `classified`,状态机无需改此分支。
4. ICE 指示词命中但类型词缺失(如"燃油车/内燃机"而无"汽油/柴油")→
   **显式 unresolved,不猜**:置 `fuel_type="unresolved"`、
   `engine_category="ICE"`、新增状态分支 `classification_status="unresolved"`
   + note;`energy_type` 保持缺失。
5. 无任何信号 → 行为不变(out_of_scope,NEV 默认 scope/version)。
6. 燃油 pass 产生任何信号(命中或 unresolved)时,`taxonomy_scope`/`taxonomy_version`
   覆写为燃油词表的值;纯 NEV/无信号文档维持 NEV 默认(既有 setdefault 不动)。
7. 词表别名纪律:不采用全量目录中 `燃油→ICE_GAS` 的宽松别名(那是展示词表;
   推断用词表若照抄即违反"不得猜测"——柴油车文档也写"燃油")。此差异在决策
   文档中显式说明。

**新元数据契约**(全部 str,沿用现有风格):

| 场景 | 新增/变化键 |
|---|---|
| 类型命中(汽油示例) | `energy_type=ICE_GAS`, `energy_type_name_cn=汽油`, `fuel_type=ICE_GAS`, `fuel_type_name_cn=汽油`, `engine_category=ICE`;status=classified(既有分支);taxonomy_scope/version=燃油词表值 |
| ICE 指示、类型缺失 | `fuel_type=unresolved`, `engine_category=ICE`, `classification_status=unresolved`, `classification_note="Fuel/ICE vehicle indicated; fuel type unresolved."`;taxonomy_scope/version=燃油词表值;`energy_type` 缺失 |
| 无信号 | 无变化(out_of_scope + NEV 默认 scope/version) |

## 2. 要新建/修改的文件(逐个)

### 新建 `config/taxonomy/fuel.cn.json`(草稿,实现时可微调别名,纪律不变)

```json
{
  "version": "0.1.0",
  "market": "CN",
  "scope": "fuel_ice_hev",
  "display_name_cn": "中国境内燃油车型动力类型词表(解析推断用)",
  "code_alignment": "energy_types codes 与 vehicle_catalog.cn.full.seed.json / VALID_ENERGY_TYPES 对齐;别名仅收显式类型词,泛词(燃油/fuel)不作为类型判定依据",
  "energy_types": [
    {
      "code": "ICE_GAS",
      "name_cn": "汽油",
      "engine_category": "ICE",
      "aliases": ["汽油", "汽油机", "汽油发动机", "gasoline"]
    },
    {
      "code": "ICE_DIESEL",
      "name_cn": "柴油",
      "engine_category": "ICE",
      "aliases": ["柴油", "柴油机", "柴油发动机", "diesel"]
    },
    {
      "code": "HEV",
      "name_cn": "油电混合（非插电）",
      "engine_category": "HEV",
      "aliases": ["油电混合", "非插电混动", "双擎", "混动", "hev"]
    }
  ],
  "ice_indicators": ["内燃机", "燃油车", "燃油汽车", "汽油车", "柴油车", "internal combustion"]
}
```

说明:`混动` 收入 HEV 依赖"NEV 先行"守卫(插电混动必先被 NEV 命中);守卫由
专门测试钉死。`name_cn` 用全量目录原样全角括号。`scope` 新 token
`fuel_ice_hev` 无任何校验器消费(已核实),词表文件不受 catalog 校验器管辖。

### 修改 `infra/aliyun/cloud_parse_worker.py`(最小 diff)

1. 模块常量 `FUEL_TAXONOMY_PATH = ROOT / "config" / "taxonomy" / "fuel.cn.json"`。
2. 新函数 `_load_fuel_taxonomy()`:镜像 `_load_vehicle_taxonomy` 的容错(文件
   缺失返回 `{"energy_types": [], "ice_indicators": [], "scope": "fuel_ice_hev", "version": "0.1.0"}`)。
3. 新函数 `_fuel_taxonomy_metadata(metadata, lowered, text_body) -> bool`
   (或内联在 `_taxonomy_metadata` 尾部,实现者按可读性取一):
   - 守卫:`metadata.get("energy_type")` 非空直接返回 False(NEV 优先)。
   - 遍历燃油 `energy_types`,`_alias_hit` 命中(object_key + text_body,同
     NEV 用法)→ 置 `fuel_type`/`fuel_type_name_cn`/`engine_category`,并镜像
     `energy_type`/`energy_type_name_cn`(setdefault);返回 True。
   - 未命中类型词但 `ice_indicators` 命中 → 置 `fuel_type="unresolved"`、
     `engine_category="ICE"`;返回 True。
4. `_taxonomy_metadata` 状态段(行 113-120)插入分支,在 elif classified 之后、
   else 之前:
   `elif metadata.get("fuel_type") == "unresolved": status="unresolved"; note=...`。
5. 行 122-124 的 setdefault 之后:若燃油 pass 产生信号,覆写
   `taxonomy_scope`/`taxonomy_version` 为燃油词表值。
6. out_of_scope 的 note 文案 "No CN new-energy taxonomy match." 可顺带改为
   双词表口径(已核实无测试断言该文案;改不改由实现者定,不算验收项)。
7. **不动**:`_load_vehicle_taxonomy`、NEV 匹配环路、`_backfill_taxonomy_from_raw_path`
   (其 NEV 品牌路径回填的既有激进行为属历史行为,本任务不改)、
   `_metadata_from_raw_path`、`_infer_metadata` 其余部分。

### 新建 `infra/aliyun/TAXONOMY_FUEL_DECISION.md`(决策记录,大纲)

1. 背景与决策问题(NEXT_STEPS #2 / PT-11;现状 NEV-only、燃油 out_of_scope)。
2. 方案 A「扩展推断」:worker 内容+路径推断燃油类型,词表文件驱动。
   优点:燃油文档今天就能获得与全量目录对齐的动力元数据(表单无字段可依赖);
   与 NEV 同构;检索过滤可用。缺点:文本推断有误配风险 → 用保守别名+显式
   unresolved+NEV 优先+反例测试兜住。
3. 方案 B「仅依赖 upload-form 字段」:优点:声明即真相、零猜测;缺点(基于
   事实):**表单当前没有动力类型字段**(schema 仅有 brand/family/model/year/
   system/doc_type),该方案今天等于燃油文档继续零元数据,且补字段须改
   api-query(超出本任务允许路径);旁路上传(直传 OSS / FC 触发)根本不经
   表单。
4. **取舍结论:选 A(扩展推断)**,并吸收 B 的长处为优先级策略。
5. upload-form 字段优先级策略(显式规则):
   P1 表单声明字段(经 object_key 路径到达 worker)优先——现状即如此
   (`_metadata_from_raw_path` 后置 update 覆盖;路径品牌与内容推断冲突上报
   `metadata_conflict`,推断不静默覆盖声明值);
   P2 内容推断仅回填表单未声明的维度(燃油类型今天即此情形);
   P3 无法判定 → 显式 unresolved,绝不猜测;
   Future:表单若增加动力类型字段 → 声明值优先,推断降级为一致性校验
   (需改 api-query,另行立项)。
6. 词表对齐与刻意分歧:codes 对齐 `VALID_ENERGY_TYPES`;刻意不采用目录
   `燃油→ICE_GAS` 宽松别名(展示词表 vs 推断词表,防猜测);`混动→HEV`
   依赖 NEV 优先守卫;类型词并列(如既提汽油又提柴油)取文件顺序首个命中,
   与 NEV 环路同策略。
7. 新元数据契约表(§1 表格原文)与 known quirks(unresolved 状态在
   `_backfill_taxonomy_from_raw_path` 中不会被翻转——其条件只查 out_of_scope;
   属可接受边界,记录在案)。

### 修改 `infra/aliyun/tests/test_cloud_parse_worker.py`

只增不改:新增 `FuelTaxonomyMetadataTest(unittest.TestCase)`,复用现有导入
(`_infer_metadata`、`NormalizedDocument/NormalizedPage`),全部走
`_infer_metadata(object_key, document)` 端到端断言(与既有用例同风格),零云
调用(纯函数,无 oss)。**不改动任何既有用例。**

### 新建 `.s4/final.md`(实现阶段收尾产物,见 §6)

## 3. 测试设计(先红后绿)

新增 8 个用例(全部放入新类):

1. `test_fuel_gasoline_document_maps_to_ice_gas`
   key `raw/inbox/tiguan-2.0t-gasoline-repair.pdf`,文含"途观 汽油发动机 维修手册"→
   `energy_type=="ICE_GAS"`,`fuel_type=="ICE_GAS"`,`fuel_type_name_cn=="汽油"`,
   `engine_category=="ICE"`,`classification_status=="classified"`,
   `taxonomy_scope=="fuel_ice_hev"`。【红:全部断言失败】
2. `test_fuel_diesel_document_maps_to_ice_diesel`
   文含"柴油发动机 高压共轨 维修"→ `ICE_DIESEL`/`柴油`/classified。【红】
3. `test_hev_document_maps_to_hev_without_plugin_words`
   文含"油电混合 动力管理 系统"(无插电词)→ `energy_type=="HEV"`,
   `engine_category=="HEV"`。【红】
4. `test_ice_vehicle_without_fuel_type_is_explicitly_unresolved`
   key `raw/inbox/legacy-ice-maintenance.pdf`,文含"燃油车 定期保养 机油更换"
   (ICE 指示词命中、无类型词)→ `fuel_type=="unresolved"`,
   `classification_status=="unresolved"`,`assertNotIn("energy_type", metadata)`,
   `engine_category=="ICE"`。【红】
5. `test_generic_fuel_words_do_not_classify_or_unresolve`(不得猜测·反例)
   文仅含英文 "fuel trim"/"fuel system" 语境与中文"燃油系统"→
   `assertNotIn("energy_type")`、`assertNotIn("fuel_type")`、
   `classification_status=="out_of_scope"`。【红:现状即 out_of_scope——注意,
   本条现状已绿,真正的钉子是防止实现过度;红阶段它可能通过,允许,不作为
   红点】
6. `test_nev_classification_takes_precedence_over_fuel_aliases`(NEV 零变化·优先级)
   文"比亚迪 秦 PLUS DM-i 插电式混合动力 汽油发动机 燃油系统"→
   `energy_type=="PHEV"`(非 ICE_GAS),`classification_status=="classified"`。【红:
   现状即 PHEV,可能已绿;若实现期间此条挂说明优先级守卫缺失——它是绿阶段的
   关键回归钉】
7. `test_nev_metadata_dict_is_unchanged_snapshot`(NEV 零变化·快照)
   取 Model Y 场景(key `raw/inbox/model-y.pdf`,文"Model Y 纯电动 高压系统"),
   对 `_infer_metadata` 输出做**全字典等值断言**(手写期望 dict,含
   `brand_id/brand/series_id/series_name_cn/vehicle_class/energy_type/
   energy_type_name_cn/classification_status/market/taxonomy_scope=
   new_energy_only/taxonomy_version=0.2.0` 及 year/doc_type 等)——比既有
   逐键断言更强,能抓住 scope/version 键被燃油改动漂移。【红:现状应绿;同 6,
   作为防漂移钉】
8. `test_missing_fuel_taxonomy_file_degrades_to_out_of_scope`
   `patch("cloud_parse_worker.FUEL_TAXONOMY_PATH", Path(tmp)/absent.json)`,汽油
   文档 → 无 energy_type/fuel_type、out_of_scope、不抛异常(镜像 NEV 加载器
   容错)。【红:fuel_type 断言失败】

红绿节奏:
- **红**:先写完全部 8 用例,在未建词表/未改 worker 前跑
  `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py`
  → 预期 1/2/3/4/8 失败(红点),5/6/7 及既有 11 条通过(它们是防漂移钉,
  起点必须绿,否则基线被破坏)。
- **绿**:建 `fuel.cn.json` + 改 worker → 同命令全绿(19 用例 OK),
  且既有 11 条零修改零失败。

## 4. 风险与顺序

风险(medium,设计文档已点名"解析元数据影响目录归属与检索过滤"):

- R1 误配泛词("fuel trim" 等)→ 别名纪律排除裸 fuel/燃油;反例测试 5 钉死;
  既有 legacy B48 用例本身就是最强的防回归钉(必须保持 out_of_scope)。
- R2 NEV 回归 / 插混文档含"汽油/混动"被燃油覆盖 → NEV 优先守卫 + 测试 6/7 +
  既有 11 条。
- R3 检索过滤一致性 → energy_type 只取目录 `VALID_ENERGY_TYPES` 内的码;
  "unresolved" 只进 `fuel_type`,不污染 `energy_type`。
- R4 新状态值 `unresolved` 无下游消费者(已核实);若未来检索按 status 过滤,
  须先扩消费端契约(记入决策文档 Future)。
- R5 部署镜像缺 fuel.cn.json → 加载器容错返回空表,行为退回现状(测试 8)。
- R6 既有 quirk 不扩大:`_backfill_taxonomy_from_raw_path` 对 NEV 品牌路径的
  首个 powertrain 回填属历史行为,不碰、不改判。

实施顺序:

1. 写 8 个新测试(只增不改)→ 跑红,确认红点集合符合 §3 预期。
2. 新建 `config/taxonomy/fuel.cn.json`(§2 草稿)→ `git add` 该文件。
3. 改 `infra/aliyun/cloud_parse_worker.py`(§2 清单)。
4. 跑单文件测试全绿(19 OK)。
5. 跑 AGENTS.md 更广回归集(9 文件 catalog/retrieval 集,离线,防跨件破坏)。
6. 写 `infra/aliyun/TAXONOMY_FUEL_DECISION.md`(§2 大纲)→ `git add`。
7. 边界自检:`git status --short` 确认改动仅 4 个允许路径 + `.s4/`;
   `git diff HEAD -- config/taxonomy/nev.cn.json` 为空;新文件均已暂存(只 add
   不 commit);全测试过程零网络/零云调用(纯函数 + 既有 oss_cp mock)。
8. 写 `.s4/final.md`:改动清单、新增测试、验收命令逐条贴退出码/结论、未尽事项
   (如:表单动力类型字段与 P1 完整落地、燃油品牌词表待真实语料、unresolved
   状态的检索端消费契约)。

边界红线(实现阶段全程有效):只改
`infra/aliyun/cloud_parse_worker.py`、`infra/aliyun/tests/test_cloud_parse_worker.py`、
`config/taxonomy/fuel*.json`(新)、`infra/aliyun/TAXONOMY_FUEL_DECISION.md`(新);
禁 commit/push/联网/装依赖/真实云调用;`config/taxonomy/nev.cn.json`、
docs/design/**、packages/fleet_control/**、reports/**、登记表一律不碰;
`.s4/` 不算改动产物。
