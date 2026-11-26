# 动态维修技术卡：知识侧第一批实现与本地验收（2026-10-22）

## 范围与仓库基线

- WSL：`/home/hj/projects/repair-knowledge-assistant`，WebCodex Runner `wsl-hj-knowledge`。
- 开始时 Git `main`、HEAD `8bb95e60f02bcdc217beb335855826db315ee35e`；比 `origin/main` 超前 25 个本地提交；已有 15 项已跟踪修改及 6 项未跟踪路径，全部保留。
- 中台仅作为架构及接口边界参考；未在此批修改中台仓库。未执行部署、推送、采集、全量入库及云资源修改。
- 仓库已有 `POST /technical-card`、`/card` Vue 视图、检索、目录和原件阅读，不重新建 API 工作空间、不复制业务主档。

## 本轮实际修复

1. `services/api-query/src/api_query/app.py`：无车系的品牌级输入不触发证据和原件查询，严格检索不跨车系；存在多个年款/配置候选则车辆状态显示 `conditional`，但已选车系可继续严格查证；`needs_review` 等未核验证据保留出处，但状态不是 `ready`；只有受限原件而无可用证据时整卡标为 `restricted`。
2. `services/api-query/tests/test_technical_card.py`：补齐上述未核验、仅品牌、待确认配置及访问限制的回归断言。
3. `apps/client-web/src/api/index.js` 与 `apps/client-web/tests/technical-card.test.mjs`：新增精确品牌+车系+维修意图／资料类型的前端入口条件及测试。
4. `apps/client-web/src/views/TechnicalCardView.vue`：编辑输入或切换路由后立即失效旧卡及在途响应，防止串车旧证据残留；在同一 `/card` 路由变更时重新读取目录上下文并重新生成；区分“证据待核验”和“配置待确认”；标识本地索引演示与中台真实业务边界。

## 本地验证证据

- 完整 Python 相关回归：**249/249** 通过（`unittest` 的 catalog/chunker/retriever/verification/eval/observability/API/FC 范围）。
- 独立知识卡／原件／车型范围／目录缓存回归：**45/45** 通过。
- Vue API Node 测试：**6/6** 通过；`npm run build` (Vite 5.4.21) 通过；`git diff --check` 通过。
- 本轮当前代码启动隔离 `ThreadingHTTPServer`：健康检查读取 **23,565** 条本地索引；埃安 Y 选定车系+维修手册+“识别信息”命中 2 条证据，原文第 1、2 页及来源 URI 保留，两张 PNG 页图 HTTP 200、文件头验证有效；埃安 V 选定车系返回 197 份原件，结构化证据 `missing`、整卡 `partial`；仅品牌输入证据和原件 `conditional`（不检索）。
- 使用 Windows Chrome 无头模式访问 Vue 页面并截屏。第一次现存 5175→8080 使用的是先前启动的**旧 API 进程**，截图显示尚未修正的状态；此旧进程未被擅自重启。第二次使用隔离的本轮 API + 本地代理接到现有 Vite，Chrome 确实调用 `POST /technical-card`；截屏中未核验证据改为警示、整卡为“部分就绪”，原文和页面图可见。最终截图：`gui-test-screenshots/technical-card-batch1-final-2026-10-22.png`，清晰显示“证据待核验”以及原文、页码和页图。Vite 构建也已通过；曾连接旧服务的截图单独标记为 `technical-card-batch1-old-api-2026-10-22.png`，不作为最终验收依据。

## 能力边界与未签收项

- **真实本地能力**：目录选车、受控类型过滤、确定性检索、原文片段、来源文件和页码、PDF 页图、已索引原件列表及阅读入口、诚实状态。
- **非真实中台能力**：此卡仍是本地索引演示；没有绑定实际车辆 VIN 核验、工单、门店权限、质检或价格数据。目录候选不保证年款/动力/选装精确适用，未核验文段不能自动变成施工参数。
- OSS `oss_fetch` 仅表示本地检测到可尝试读取的工具，不代表实际远程授权、许可或读取一定成功。本轮未做真实 OSS 外呼，也未核准资料公开授权。
- 源码和隔离 API/页面验证通过，**现存 8080 进程尚未加载本轮修改**，需后续受控重启（确认归属及不干扰其他会话后执行）。本轮未验证真实工单端到端、全部型号/配置、生产浏览器，也没有自动多轮 Agent。
- 未提交或推送 Git，保留原有工作区差异。后续可补浏览器内部路由切换/旧响应竞态自动化测试，以及逐参数适用配置与文档权限核验；最后才进入中台融合批次。
