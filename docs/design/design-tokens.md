# UI 设计令牌（色彩与视觉风格规范）

状态：已定稿（用户决策 2026-10-07：视觉风格以 ALLDATA 为基准） · v1
适用范围：技工客户端 `apps/client-web`、租户工作台、平台运营台、concept 原型。
基准来源：ALLDATA 官网与产品界面（2026-10-07 从其线上 CSS 直接提取令牌，
非目测近似值）。

> 借鉴声明：本规范采用 ALLDATA 的色彩体系与视觉语言（专业工具型风格）。
> 仅取通用设计模式与色值体系，不复制其文案、图片与页面结构。

---

## 1. 核心色板（提取自 ALLDATA 线上 CSS）

| 令牌 | 值 | 用途 |
|---|---|---|
| `--primary` | `#1b3d6e` | 绝对主色：顶栏实心底、标题、链接、选中态、主按钮、表头 |
| `--primary-light` | `#004987` | 主色亮变体：hover、次级强调 |
| `--primary-dark` | `#1d3359` | 主色暗变体：顶栏下沿、按压态 |
| `--secondary` | `#f16824` | 强调橙：**仅**关键 CTA、价格、促销角标；产品界面内克制使用 |
| `--accent-blue` | `#0071b3` | 辅助蓝：信息链接、次级图标（ALLDATA 辅助色） |
| `--ink` | `#3b3b3b` | 正文文字 |
| `--gray` | `#54565a` | 次要文字、说明文字 |
| `--gray-dark` | `#35363a` | 深灰文字/图标 |
| `--charcoal` | `#292929` | 页脚实心底、深色块 |
| `--bg` | `#ffffff` | 内容区底色（产品界面以白底为主） |
| `--bg-alt` | `#f8f9fa` | 交替内容带、表格斑马纹、页面底 |

### 语义色（沿用其 Bootstrap 语义系）

| 令牌 | 值 | 用途 |
|---|---|---|
| `--success` | `#28a745` | 证据已验证、解析成功 |
| `--info` | `#17a2b8` | 提示信息 |
| `--warning` | `#ffc107` | 降级警告（需人工核对） |
| `--danger` | `#dc3545` | 错误、insufficient_evidence、删除确认 |

语义色映射到产品概念是本项目的扩展（ALLDATA 无此概念）：
证据状态 = success、部分匹配 = warning、拒答/未收录 = danger/gray。

## 2. 字体

- 拉丁字体：**Montserrat**（Regular/Bold；ALLDATA 全站字体）
- 中文：**Noto Sans SC**（与 Montserrat 视觉重量匹配）
- 栈：`"Montserrat", "Noto Sans SC", -apple-system, "Segoe UI", sans-serif`
- 基准字号 16px（ALLDATA body）；H1 40px / H2 32px / 正文 15–16px；
  车间大字模式 17–18px（本项目扩展）
- 数字（页码/扭矩值/用量）：`tabular-nums`

## 3. 形状与质感（专业工具型）

- **小圆角**：按钮/输入框 4px，卡片 6–8px（ALLDATA 是 2–4px 直角风，
  保留克制圆角以适配触屏）
- 边框 1px `#ced4da`（Bootstrap 灰边）；分隔线 `#e2e7ee`
- 阴影几乎不用或极浅（`0 1px 3px rgba(27,61,110,.08)`）——工具感来自
  边框与留白，不来自投影
- 密度：中高信息密度；年份/品牌网格 5–6 列紧凑排布（ALLDATA 车辆选择页式）

## 4. 组件样式规则

| 组件 | 规范 |
|---|---|
| 顶栏 | `--primary` 实心、白字、高 56px；内嵌白底圆角搜索框 |
| 次级页签 | 深蓝实心圆角 tab 白字（选中）；未选中白底深蓝字 |
| 主按钮 | `--primary` 实心白字，hover `--primary-light` |
| 次按钮 | 白底 `--primary` 描边 1.5px，hover 变实心 |
| CTA 按钮 | `--secondary` 橙实心白字，**每屏至多一个** |
| 目录树 | 白底深蓝字；hover 浅蓝 `#e8f0f8`；选中 `--primary` 实心白字 |
| 表格 | 表头 `--primary` 白字；斑马纹 `--bg-alt`；细边框 |
| 车辆选择条 | 浅蓝 `#e8f0f8` 底，当前车型信息 + 更换入口 |
| 证据卡 | 白底、左侧 4px `--primary` 竖线、验证状态用 `--success` 点 |
| 页脚 | `--charcoal` 实心底（营销/门户页用；产品内页可省） |

## 5. 布局断点（沿用 ALLDATA/Bootstrap 断点）

`xs 0 / sm 576 / md 768 / lg 992 / xl 1200`；产品工作区建议 ≥1200 设计，
移动端 PWA 参照 md 以下单列 + 底部导航（本项目既有移动方案）。

## 6. 与既有 concept-4 原型的关系

`reports/design-mockups/concept-4-mechanic-client-v2.html` 已按本规范换色
（顶栏深蓝实心、白底内容、深蓝选中态、橙仅 CTA），作为本令牌的可视参照。
后续 `apps/client-web` 的 design tokens 文件（CSS variables / SCSS 变量）
必须与本文件一一对应，令牌变更需同步更新本文件并单独提交。
