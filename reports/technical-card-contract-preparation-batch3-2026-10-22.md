# 技术卡跨系统契约准备：第三批（2026-10-22）

## 1. 范围和工作区边界

- 仓库：`/home/hj/projects/repair-knowledge-assistant`。
- Runner：`wsl-hj-knowledge`；分支 `main`；本地 HEAD `8bb95e6`。
- 从既有未提交工作区继续；保留既有所有修改。本批未提交、未推送、未部署、未重启任何服务。
- 未访问/修改中台仓库；未执行真实 VIN 解码、OSS、供应商、模型或其他第三方外呼。
- 本批针对上一批明确的两项阻塞：可信实车属性契约、来源许可/授权契约。没有责任人提供的正式数据源、合同或批准记录，因此只形成**明确标注未批准的契约草案**，不接入运行时。

## 2. 当前代码/数据证据

### 实车属性

- 当前目录树公开稳定 `brand_id`、`series_id`，并可返回候选 `years/year_range`、`fuel_types`、`engines`、`chassis_codes`、`factories`、`driving_modes`、`variant_count` 和部分 `model_id/energy_type/vehicle_class`。
- 这些值来自目录/系列候选；当前没有统一字段级来源、核验状态、有效期或冲突解决契约。
- 原件索引 `year` 表示资料索引中的年份，不是实车的车型年款。草案明确拆分 `model_year` 与 `production_date`、原件 `source_year`。
- 车辆草案建议由上游可信系统解码身份后传入最小必要属性与证据引用，默认不向知识服务传递完整 VIN；该建议需中台和隐私/安全负责人批准。

### 来源许可/授权

- `data/raw-docs/index.jsonl` 当前 307 条；字段为 `oss_key, brand, series, year, system, doc_type, chapters, title`。
- 索引不包含权利人、授权链、许可依据、有效期、地区、允许用途、分处理方或审批证据。
- 现有 `source_rights_review.status=not_recorded` 是“没有可核验记录”，不是“已授权”也不是“已确认侵权”。当前前端提示属于状态披露，不是完整的运行时许可门禁。
- 草案将许可按具体用途、资产/版本范围、地域、生效期限、实际处理地区与分处理方拆开；不将“可读取”当成使用权。

## 3. 本批交付

1. `docs/contracts/vehicle-applicability-contract-draft.md`：实车字段候选、来源证据、VIN 最小化、版本/冲突和审批门槛。
2. `docs/contracts/vehicle-applicability-contract-draft.example.json`：全部未知且 `approval_status=draft/runtime_enabled=false` 的非生产示例。
3. `docs/contracts/source-rights-contract-draft.md`：许可记录、用途拆分、状态候选和审核/执行门槛。
4. `docs/contracts/source-rights-contract-draft.example.json`：无获准用途、未记录状态、不可运行的非生产示例。
5. `docs/contracts/contract-decision-register.md`：V-01..V-04、R-01..R-04、I-01 的责任角色、所需证据、解锁条件，当前均为 BLOCKED。

## 4. 本批验收边界

- 仅形成契约准备材料，不代表字段、状态或用途已由中台、资料负责人、权利人、法务或安全团队批准。
- 未新增/修改业务运行时代码；未把草案接入当前 API，也未改变当前“适用性待核验”“授权未核验”行为。
- 示例 JSON 仅用于讨论，不是生产数据、VIN 记录、许可证明或审批凭证。
- 两项契约未获书面批准前，融合实施和任何运行时许可门禁变更均保持 BLOCKED。对于外部展示、对客分发、下载、模型处理、转售等用途，不得把本批文档视作许可依据。

## 4. 本批文档与回归验证

- 两份示例 JSON 均通过 `python3 -m json.tool` 语法解析。
- 自定义草案守卫检查通过：两份示例都保持 `approval_status=draft`、`runtime_enabled=false`；实车示例没有伪造车型年款或字段证据；授权示例没有授权依据、没有获准用途且状态为 `not_recorded`。
- 后端相关回归：`test_technical_card.py`、`test_raw_docs.py`、`test_catalog_tree.py`、`test_selected_vehicle_scope.py`、`test_catalog_cache.py`，**52/52 通过**。
- 前端 `npm test`：**7/7 通过**，包括真实 Chrome 路由/竞态测试。
- Vite 构建：通过，44 个模块转换。
- `git diff --check`：通过。
- 本批只新增契约草案、示例、决策登记和交接记录；没有修改业务运行时代码，没有提交或推送 Git。

## 5. 下一步责任与解锁顺序

1. 车辆目录/中台责任人提供权威来源、字段字典、版本/新鲜度/冲突规则及非生产样本；隐私/安全责任人确认 VIN 最小化与日志/保留边界。
2. 资料负责人/采购提供真实资料清单、版本、生效期限、权利人/供应商和受控合同/授权引用。
3. 法务核验授权链、地域、用途、分处理方、删除/返还义务；安全/数据负责人将真实存储、备份、日志、支持和模型路径映射到许可范围。
4. 责任人批准两份正式契约与测试样本后，另行评审知识助手接口/许可门禁实现。不得在本知识仓库另建中台业务模块。

