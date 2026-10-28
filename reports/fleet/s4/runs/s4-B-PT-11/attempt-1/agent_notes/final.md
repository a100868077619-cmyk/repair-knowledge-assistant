# PT-11 燃油车 taxonomy 推断扩展 —— 收尾报告

状态:已完成(实现阶段收尾产物;过程记录见 `.s4/implement.md`)
日期:2026-10-27;基线 HEAD `3682f2c`

## 一、改动清单(仅 4 个允许路径)

| 路径 | 类型 | 状态 | 内容 |
|---|---|---|---|
| `config/taxonomy/fuel.cn.json` | 新建 | 已 git add(仅暂存) | 燃油动力类型词表 v0.1.0,scope=`fuel_ice_hev`;ICE_GAS(汽油)/ICE_DIESEL(柴油)/HEV(油电混合（非插电）)三类型,码与 `VALID_ENERGY_TYPES` 及全量目录对齐;`ice_indicators`(内燃机/燃油车/…);别名只收显式类型词,泛词 fuel/燃油 不作类型依据 |
| `infra/aliyun/cloud_parse_worker.py` | 修改 | 工作树改动(+47/-1) | `FUEL_TAXONOMY_PATH` 常量;`_load_fuel_taxonomy()`(缺失容错退空表);`_fuel_taxonomy_metadata()`(NEV 优先守卫 → 类型命中置 fuel_type/engine_category+镜像 energy_type;ICE 指示无类型词 → 显式 unresolved);`_taxonomy_metadata` 插入燃油 pass + 新状态分支 `classification_status="unresolved"`;out_of_scope note 更新为双词表口径 |
| `infra/aliyun/TAXONOMY_FUEL_DECISION.md` | 新建 | 已 git add(仅暂存) | 决策记录:方案 A「扩展推断」vs 方案 B「仅依赖 upload-form 字段」取舍(**结论选 A**,并吸收 B 为 P1-P3+Future 字段优先级策略);词表对齐与刻意分歧;新元数据契约表;known quirks |
| `infra/aliyun/tests/test_cloud_parse_worker.py` | 修改 | 工作树改动(+189) | 只增不改:新增 `FuelTaxonomyMetadataTest` 8 用例 |

禁改项核实:`config/taxonomy/nev.cn.json` 零 diff(0 行);docs/design/**、
packages/fleet_control/**、reports/**、登记表未触碰;零 git commit/push、
零联网、零依赖安装、零真实云调用(全程 mock/纯函数)。

## 二、新增测试(8 个,既有 11 个零修改零失败)

1. `test_fuel_gasoline_document_maps_to_ice_gas` —— 汽油文档 → ICE_GAS/汽油/ICE/classified/scope=fuel_ice_hev
2. `test_fuel_diesel_document_maps_to_ice_diesel` —— 柴油文档 → ICE_DIESEL/柴油/classified
3. `test_hev_document_maps_to_hev_without_plugin_words` —— 油电混合(无插电词)→ HEV/engine_category=HEV
4. `test_ice_vehicle_without_fuel_type_is_explicitly_unresolved` —— "燃油车"无类型词 → fuel_type=unresolved、status=unresolved、energy_type 缺失、不猜测
5. `test_generic_fuel_words_do_not_classify_or_unresolve` —— 反例钉:泛词 fuel trim/燃油系统 → 不分类不 unresolved、维持 out_of_scope
6. `test_nev_classification_takes_precedence_over_fuel_aliases` —— NEV 优先钉:秦 DM-i 插混文档含"汽油发动机/燃油系统"仍 PHEV、无 fuel_type
7. `test_nev_metadata_dict_is_unchanged_snapshot` —— NEV 零变化钉:Model Y 场景全字典等值快照(18 键,期望值取自基线实跑)
8. `test_missing_fuel_taxonomy_file_degrades_to_out_of_scope` —— 词表缺失容错:patch FUEL_TAXONOMY_PATH → 退回 out_of_scope、不抛异常

## 三、验收命令及结果(逐条)

1. **红阶段** `.venv/bin/python -m unittest infra/aliyun/tests/test_cloud_parse_worker.py`
   → `Ran 19 tests, FAILED (errors=5)`,退出码 1;红点恰为计划的 5 个
   (gasoline/diesel/HEV/unresolved/missing-file),防漂移钉 5/6/7 与既有 11 条起点绿。**结论:红集合符合预期。**
2. **绿阶段** 同命令 → `Ran 19 tests ... OK`,**退出码 0**;单类
   `FuelTaxonomyMetadataTest` 独立复跑 3 次均 `Ran 8 tests ... OK`。**结论:19/19 通过,稳定。**
3. **更广回归(AGENTS.md 集去掉无法收集的 api-query 后 8 文件)**
   → `Ran 87 tests, errors=5`,退出码 1;5 个 error 全部为
   `test_local_retriever` 读取 `data/local-pipeline-demo/doc_b48_oil_service.chunks.jsonl`
   ——该目录整体不存在且未被 git 跟踪(需本地脚本预生成),回溯链仅涉
   packages/retriever,不引用本改动任何代码。**结论:与本改动无关的既有环境数据缺失;其余 82 条(含 worker 19、catalog×3、chunker、verification、fc-oss-ingest)全绿。**
4. **AGENTS.md 9 文件全集** → `test_api_query.py` 模块导入期读取同一缺失演示数据即崩溃(收集失败);grep 核实该文件不引用 cloud_parse_worker/taxonomy。**结论:同为既有环境问题,非本改动引入(本任务允许路径也无法修复:生成 data/ 与改 api-query 均越界)。**
5. **边界自检** `git status --short` → 仅上述 4 个允许路径(2 新建已暂存、2 修改);
   `git diff HEAD -- config/taxonomy/nev.cn.json` → 0 行。**结论:无越界改动。**

## 四、未尽事项

- **upload-form 动力类型字段**:表单现无该字段(已核实 `_clean_upload_metadata`
  允许清单),P1"声明值优先"对燃油类型暂无字段可依;补字段须改
  `services/api-query`,超出本任务允许路径,另行立项(决策文档 Future 节)。
- **燃油品牌词表**:本版只收动力类型词;无已收录证据的燃油品牌不得扩弱同义词
  (NEXT_STEPS #3),待真实语料另行立项。
- **`unresolved` 状态的下游消费契约**:`classification_status` 等键现仅
  cloud_parse_worker 内部消费;未来检索若按 status 过滤,须先扩消费端契约。
- **`data/local-pipeline-demo` 演示数据**:本工作树未生成,致 retriever 5 用例与
  api-query 收集失败(既有环境问题);如需可在主仓用 scripts 预生成,属本任务
  边界外,未执行。
