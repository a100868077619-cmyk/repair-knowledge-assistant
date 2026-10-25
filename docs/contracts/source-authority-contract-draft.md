# 来源权威元数据契约草案(source-authority-metadata)draft-0.1

- 状态:**DRAFT**;`runtime_enabled=false`;未获任何责任人批准;本草案
  不是来源权威认定、法律授权或生产许可。
- 日期:2026-10-25
- 上位政策:`docs/retrieval-truth-policy.md` 的 Source Priority 一节。
- 关联契约:`source-rights-contract-draft.md`(资料许可与权利链)与本
  契约**正交**:许可回答"能怎么用",本契约回答"来源有多权威"。二者
  互不替代,任一缺失都继续 fail-closed。

## 目的与范围

为 `document_registry.jsonl` / `raw-docs` 等来源登记
`source_type`/`source_priority` 提供单独、可审计的记录形态:

- `source_ref`:被分类来源的定位三元组
  (`source_system`/`source_record_id`/`source_version`),不假设任何
  现有注册表已有这些字段;
- `source_type` + `source_priority`:权威分类及由它唯一决定的优先级;
- `classification_basis`:分类依据(受控词表 + 可追溯引用号);
- `review`:审核人角色、审核时间、决策引用。

## 优先级方向(1 最强 → 5 最弱)

`source_priority` 不允许独立声明,必须等于 `source_type` 的映射值
(Schema if/then 门禁 + 离线校验双重约束):

| source_type | source_priority | 对应真相策略等级 |
|-------------|-----------------|------------------|
| `oem_repair_manual` | 1 | OEM 维修/工时/电路手册、官方规范 |
| `oem_service_bulletin` | 2 | OEM TSB、召回、技术服务通报 |
| `validated_field_case` | 3 | 车型适用性与结果明确的有效实证案例 |
| `parts_catalog_provider` | 4 | 来源可追溯的配件目录/服务数据商 |
| `community_unverified` | 5 | 论坛、社交媒体、聊天、未核实笔记 |

## 分类依据词表(classification_basis.basis_type)

`oem_official_channel`(OEM 官方渠道可追溯获取记录)、
`supplier_or_publisher_contract`(出版社/供应商合同)、
`authorized_distributor_record`(授权分销/采购记录)、
`documented_field_case_record`(可追溯实证案例记录)、
`known_public_origin`(可追溯的公开出处记录,用于社区来源)。
每个依据必须带 `reference_id`(合同号、工单号、URL 存档等)。

## 审核与 fail-closed 规则

- `review.status` 复用 source-rights 的状态词表;只有 `approved`
  的记录才允许携带 `source_type`/`source_priority`/分类依据;非
  approved 状态必须三项全部为空(Schema 门禁 + 离线校验)。
- 缺失或无效字段一律产生 blocker,不推断、不补默认值。
- **禁止自动推断**:不得从 `doc_type`、`review_status`、文件名、URI
  或内容推断 OEM 权威;离线校验器只评估显式登记的记录。
- **不得升级 demo 资料**:本地/BMW demo 等没有可追溯分类依据与审核
  记录的来源,保持未分类(`source_type=null`),检索侧
  `max_source_priority` 过滤对其继续 fail-closed。

## 边界

- 离线校验器(`scripts/contract_draft_validation.py`)不被 API/运行时
  导入;`candidate_authority_complete=true` 永远返回
  `production_use_allowed=false`。
- 具体来源登记 `source_type`/`source_priority` 仍须先取得资料责任人/
  权利责任人的可追溯证据(NEXT_STEPS 2026-10-24 第 2 步),本草案
  不改变任何现有来源的登记状态。

## 文件与校验

- Schema:`source-authority.schema.draft.json`(Draft 2020-12,
  `x-contract-status=DRAFT`、`x-runtime-enabled=false`)
- 未填充示例:`source-authority-contract-draft.example.json`
- 合成候选夹具:`source-authority-candidate.synthetic.test.json`(仅测试)
- 离线校验:`scripts/contract_draft_validation.py` 的
  `assess_source_authority` + `validate_draft_examples` +
  `validate_draft_schema_markers`
- 测试:`scripts/tests/test_contract_draft_validation.py`
