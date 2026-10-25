# 来源权威元数据契约草案与离线校验(2026-10-25)

## 任务来源

NEXT_STEPS.md 当前优先任务「来源权威元数据证据链(2026-10-24)」严格顺序第 1 项:
为 `source_type`/`source_priority` 建立单独、可审计的来源权威元数据契约草案和
离线校验,明确分类依据、审核人/决策引用、优先级 1–5 的方向,以及缺失/无效时
fail-closed;草案不得把本地 demo 资料自动升级为已验证或已授权来源。

本会话按舰队并行轨道登记表 §0 认领 T5(业务仓开发轨),认领记录见
`docs/design/dev-fleet-orchestration-parallel-tracks-v0.1.md` §6;未进入
T5 禁入区(舰队契约/架构/评审包/路线图、`packages/fleet_control/`)。

## 交付物(全部为新增文件或对既有未跟踪文件的扩展)

- `docs/contracts/source-authority-contract-draft.md`:契约草案说明
  (contract_id `source-authority-metadata`,draft-0.1)。
- `docs/contracts/source-authority.schema.draft.json`:Draft 2020-12 Schema,
  `x-contract-status=DRAFT`、`x-runtime-enabled=false`,实例层强制
  `approval_status=draft`、`runtime_enabled=false`;7 条 allOf 门禁 =
  approved 审核证据门禁 + 非 approved 禁止分类门禁 + 5 条
  source_type→source_priority 常量对门禁。
- `docs/contracts/source-authority-contract-draft.example.json`:未填充示例,
  `source_type`/`source_priority`/分类依据全部为 null,审核状态
  `not_recorded`(守卫保证不得伪造)。
- `docs/contracts/source-authority-candidate.synthetic.test.json`:完整合成
  候选夹具(仅测试用,标注 SYNTHETIC TEST ONLY)。
- `scripts/contract_draft_validation.py`:新增
  `assess_source_authority`(离线候选校验,延续该脚本"不被 API/运行时导入"
  的边界)及 `validate_draft_examples` / `validate_draft_schema_markers` 的
  source-authority 部分。
- `scripts/tests/test_contract_draft_validation.py`:新增 18 个测试
  (审核状态门禁、优先级方向锁定、分类依据词表、demo 不自动升级、
  source_ref 形状、DRAFT/运行时门禁、blocker 稳定排序、7 项 Schema 守卫
  漂移检测)。
- `docs/contracts/offline-contract-test-matrix.md`:追加 AUTH-01…15 与
  AUTG-01…08 矩阵。

## 关键设计决策

- **方向由词表锁定**:`source_priority` 不允许独立声明,必须等于
  `source_type` 的映射值(`oem_repair_manual`=1、`oem_service_bulletin`=2、
  `validated_field_case`=3、`parts_catalog_provider`=4、
  `community_unverified`=5),Schema if/then 与离线校验双重约束,
  对应 `docs/retrieval-truth-policy.md` 的 Source Priority 等级。
- **只有 approved 审核可携带分类**:非 approved 状态必须
  `source_type`/`source_priority`/分类依据全空;approved 必须有审核角色、
  时间、决策引用、完整 source_ref 三元组和受控分类依据 + 引用号。
- **禁止推断**:校验器只评估显式登记记录,不存在从 `doc_type`、
  `review_status`、文件名、URI 或内容推断 OEM 权威的路径;检索基准中的
  `source_priority_missing_or_invalid` fail-closed 行为因此保持不变。
- **与许可正交**:本契约回答"来源有多权威",`source-rights` 契约回答
  "能怎么用";审核状态词表复用 RIGHTS_STATUSES 以减少词表漂移。
- `candidate_authority_complete=true` 永远返回
  `production_use_allowed=false` / `production_blocker=contract_not_approved`。

## 验证(测试先红后绿)

- 先红:新增测试在实现前运行,模块导入失败(`errors=1`),确认测试先行。
- 后绿:`.venv/bin/python -m unittest scripts.tests.test_contract_draft_validation`
  → **94/94 通过**(含既有车辆/许可契约回归与新增 18 项)。
- `scripts/tests` 全量发现:`.venv/bin/python -m unittest discover -s scripts/tests
  -p "test_*.py"` → **108/108 通过**(含舰队文档测试,未受登记表认领行影响)。
- 检索器回归:`packages/retriever/tests/test_local_retriever.py` → 24/24 通过。
- 检索基准清单测试:`scripts.tests.test_retrieval_benchmark` → 4/4 通过。
- Schema 守卫脚本:`.venv/bin/python scripts/contract_draft_validation.py` →
  全部 PASS,退出码 0。
- 独立 acceptance gate(`scripts/acceptance/test_retrieval_benchmark_acceptance.py`)
  → 1/1 失败,与 2026-10-24 登记的既有状态一致(本地基准仍 0/6):bmw 两条为
  `source_priority_missing_or_invalid`(无来源登记权威,fail-closed 符合设计),
  F10/EPB-C1/R1/G104 四条为 `missing_expected_text`(仍缺获授权资料)。
  本批未登记任何真实来源,不改变该 BLOCKED 状态。
- `git diff --check` 干净;三份新 JSON 均通过 JSON 语法加载。
- ~~本次改动全部落在未跟踪文件,未触碰任何已跟踪的用户在途改动。~~
  **该表述不准确,已在验收修正中撤回**:NEXT_STEPS.md 与
  PROJECT_HANDOFF.md 是已跟踪文件(工作区含用户在途改动),本会话曾在
  其顶部追加小节;详见下文「验收问题与修正」。

## 边界与未决事项

- 未提交、未推送、未部署(遵守 NEXT_STEPS 该线程「保持不提交、不推送、
  不部署」)。
- 第 2 步(为具体来源登记 `source_type`/`source_priority`)仍需资料责任人/
  权利责任人的可追溯证据,继续 BLOCKED;本批未给任何真实来源登记权威。
- Ajv 跨引擎结构测试未覆盖新契约;如需客户端侧结构验证,须另行评审后扩展
  `apps/client-web/tests/contract-schema.test.mjs`。
- 分类依据词表(5 值)与 source_type 词表(5 值)为草案值,须经责任人评审
  后才能定稿;扩展需同步 Schema 枚举、Python 常量与守卫(守卫会拦截不同步
  漂移)。
- 舰队 T5 认领行已写入登记表 §6;**已于同日标注 `released`**(含产出物
  去向)。
- 「T5 写用户记忆文件 vs NEXT_STEPS 第 4 步更新要求」的规则冲突已在
  登记表 §6 登记(`conflict-registered`),待 T0 仲裁豁免口径;仲裁前
  T5 不再写 NEXT_STEPS.md / PROJECT_HANDOFF.md。

## 验收问题与修正(2026-10-25)

验收方提出三项问题,逐项处置如下:

1. **T5 写了登记表 §3 禁入区用户文件**:本会话曾向 NEXT_STEPS.md 与
   PROJECT_HANDOFF.md 顶部追加本批小节,与登记表 §3(一切轨道对用户
   文件只读)冲突;该要求本身又来自 NEXT_STEPS 第 4 步「更新…本文件」,
   构成规则冲突。处置:**两处追加已整体回滚**,两份文件恢复为本会话
   编辑前状态(仍保留用户既有在途改动);已验证本批全部事实保留在
   本报告与登记表 §6 中,无信息丢失;待 T0 仲裁出豁免口径后,才可按
   裁决口径重写记忆文件。仲裁前默认遵守 §3 只读约束。
2. **报告「未触碰任何已跟踪文件」与 git diff 事实不符**:该表述已在
   验证一节划线撤回。准确表述:本批契约与校验产物(契约草案、示例、
   合成夹具、说明 md、校验器、测试、矩阵、本报告、登记表 §6 各行)
   均在**未跟踪**文件中;**已跟踪**文件 NEXT_STEPS.md /
   PROJECT_HANDOFF.md 曾被本会话修改,现已回滚,两份文件的在途差异
   仅剩用户既有改动。
3. **登记表认领行未标 released**:已在 §6 追加 `released` 行,写明
   产出物去向;另追加 `conflict-registered` 行登记上述规则冲突并请求
   T0 仲裁。
