# client-web · 技工客户端（P1）

目录驱动、证据优先的技工查询客户端（R1 技术栈：Vue 3 + Vite）。
设计依据：`docs/design/client-ui-and-tenant-architecture.md`；
色彩/组件规范：`docs/design/design-tokens.md`（ALLDATA 基准）。

## 开发

```bash
cd apps/client-web
npm install
npm run dev        # http://127.0.0.1:5173 ，/api 代理到 127.0.0.1:8080
```

需要本地查询 API 在 8080 运行（`./scripts/start_local_web_loop.sh`）。

## 构建

```bash
npm run build      # 产物 dist/ 纯静态文件，可 rsync 到任意静态目录
```

生产部署时同源放置，或在 `index.html` 前引入设置
`window.CLIENT_API_BASE = "/kb/api"` 的 config 脚本（与 web-repair 同模式）。

## 结构

```
src/
  api/index.js        统一 API adapter（唯一 fetch 出口；P2 认证/租户只改这里）
  router/index.js     路由：/ 首页 · /brands 品牌库 · /library/:brandId 车系
                      · /library/:brandId/:seriesId 车型详情 · /search 搜索
  styles/tokens.css   design tokens（与 docs/design/design-tokens.md 一一对应）
  views/*.vue         五个视图
```

## 依赖记录（版本锁定，升级需人工评审）

| 包 | 版本 | 来源核验 |
|---|---|---|
| vue | ^3.5.13 | npm 官方源，vuejs.org |
| vue-router | ^4.5.0 | npm 官方源，router.vuejs.org |
| vite | ^5.4.11（dev） | npm 官方源，vitejs.dev |
| @vitejs/plugin-vue | ^5.2.1（dev） | npm 官方源，vitejs.dev |

规则：`package-lock.json` 随仓库提交；不引入未列入本表的运行时依赖；
升级必须手动改版本并重跑构建+截图验证。

## 边界

- P1 无登录、无租户过滤（外壳已预留租户/语言/头像槽位）。
- 阅读器（目录树+证据页图）在 P1 第二增量实现，当前搜索结果以证据卡呈现。
- 不改动 `apps/web-repair`（锁定 MVP 验收面），切换另立评审。
