# 动态维修技术卡：第二批实现与验收（2026-10-22）

## 目标与仓库边界

- 仓库：`/home/hj/projects/repair-knowledge-assistant`，Runner `wsl-hj-knowledge`，分支 `main`，本地 HEAD 仍为 `8bb95e6`。
- 本次从已存在的脏工作区继续，保留所有此前修改；没有提交、推送、部署或修改中台仓库。
- 未执行真实 OSS 外呼、第三方采集、全量入库或云资源变更。真实 HTTP 验收使用临时隔离 API 实例；原有 8020/8080/5175 服务未重启。

## 实际实现

1. 浏览器路由回归自动化：
   - 新增 `apps/client-web/tests/technical-card-view-harness.html` 与 `technical-card-view-harness.mjs`，对真实 Vue `TechnicalCardView` 组件和 Vue Router 进行浏览器测试。
   - 新增 `technical-card-view.browser.test.mjs`，`npm test` 会执行所有前端测试；有 Chrome/Chromium/Edge 时运行浏览器测试，无可用浏览器时明确 skip。
   - 测试覆盖 AION Y→AION V 车系切换、维修意图变化、AION→BYD 品牌切换、刷新期间立即清除旧卡、旧请求晚返回后不能覆盖最新卡片，并断言来源授权与实车适用性警示可见。
   - 在 `apps/client-web/package.json` 新增 `test` 脚本。

2. 年款/动力/配置适用性：
   - `services/api-query/src/api_query/app.py`：目录缺少年款范围、动力类型、发动机/动力总成或细分配置变体时，逐项列为待确认，不再把空元数据当成已确认配置。
   - 新增结构化 `applicability` 状态，列明目录缺失字段和未核验字段（VIN、实车年款、动力类型、发动机、具体配置）。证据和原件分别保留索引标注的年款，但明确该年份不等于当前实车适用性已核验。
   - 未完成实车配置核验时，整卡不得标记为完全 `ready`。若已确认车系且证据与原件均完整检索但均未命中，仍保留 `missing`，避免被配置待确认状态掩盖。

3. 资料许可/授权状态：
   - 真实本地原件索引共 307 条，现有字段为 `brand, chapters, doc_type, oss_key, series, system, title, year`；没有许可/授权依据字段。
   - API 增加 `source_rights_review.status=not_recorded`，前端卡片顶部明确显示“资料许可/授权：未核验”，说明系统不据此认定资料允许公开发布、转售或向第三方提供。
   - 没有编造授权状态，也没有把“本地可读取”解释成“使用权已获授权”。

4. 技师端视图：
   - 显示车辆配置缺失、实车适用性待核验、来源许可未核验三类不同风险。
   - 证据内容通过核验与实车适用性核验分开显示；来源许可状态与内容核验状态不混为一谈。
   - 调整状态说明，避免“资料可用”暗示已完成实车适用性或授权核验。

## 验收结果

- Python 全相关回归：**251/251 通过**。
- 前端 `npm test`：**7/7 通过**，其中 1 项为真实 Chrome 浏览器路由/竞态测试。
- Vite 构建：通过，44 个模块转换。
- `git diff --check`：通过。
- 真实本地 HTTP：
  - 健康检查加载 **23,565** 条检索片段。
  - AION Y “识别信息”返回 2 条证据；由于原始验证状态为 `needs_review`，证据仍显示待核验。两张页面图 HTTP 200，PNG 文件头有效。
  - AION V 返回 197 份已索引原件；原件标注年份为 2020，但当前实车年款仍未核验。
  - 两车系的目录均缺少年款/动力/发动机/细分变体数据；API 如实报告适用性待核验，来源授权状态为 `not_recorded`。
- 真实 Chrome 页面截图（使用隔离 API 连接当前 Vite 页面）：`gui-test-screenshots/technical-card-batch2-rights-final-2026-10-22.png`。截图可见“资料许可/授权：未核验”、配置待确认、适用性待核验、原文及页图。
- `gui-test-screenshots/technical-card-harness-debug-2026-10-22.png` 和 `technical-card-batch2-rights-invalid-template-debug-2026-10-22.png` 是开发过程中的诊断截图，不是验收证据；最终以 `technical-card-batch2-rights-final-2026-10-22.png` 为准。

## 当前边界与下一步

- 仍未接入真实中台工单、VIN 解码、实车年款/动力总成/配置变体的可信接口；因此本批不会将实车适用性提升为已核验。
- 资料授权字段及其审批规则尚不存在。要实现“已核验/受限/允许用途”等状态，需要资料负责人、权利人/法务提供正式来源许可记录和状态契约；不能由代码或模型猜测。
- 当前运行的 8080 服务未重启，可能仍运行旧代码。隔离 API 和本地浏览器测试通过，不代表现存服务或生产环境已加载本轮代码。
- 下一批建议：先由中台/车辆目录责任人确认 VIN、年款、发动机/动力与具体变体的字段契约，再评审知识侧接入；并由资料/法务确定来源许可数据契约。两项契约明确前保持“适用性待核验”和“授权未核验”，不做跨仓库修改。
- 本批没有提交或推送 Git；所有原有工作区改动均保留。
