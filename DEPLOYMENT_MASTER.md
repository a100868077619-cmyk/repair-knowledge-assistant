# 统一部署总控文档

> **总负责**: Claude Code (repair-ai-middle-platform 侧)
> **创建时间**: 2026-05-29
> **用途**: 两套系统统一部署到同一台 ECS，明确分工、端口、路由、进程管理
> **服务器**: 8.140.213.174 (Ubuntu 22.04)，域名 xinhangjia.cn

---

## 0. 给 Claude Code 的执行口径

这份文档现在就是统一部署的主控入口。

从这一刻开始，`Claude Code` 作为统一部署总负责人，负责：

- 统一部署计划
- 统一 Nginx 配置
- `repair-ai-middle-platform` 的后端、前端、数据库、环境变量、systemd
- 两套系统在同一台 ECS 上的路由不冲突
- 回滚方案和最终验收

`CODEX` 继续只负责 `repair-knowledge-assistant` 自身代码、查询 API、前端、
手册路由、RAG 数据链路和本项目运行事实说明，不负责另一套系统的数据库、
中台 API、统一上线节奏。

重要规则：

1. `Claude Code` 可以是统一部署总负责人，但不得把尚未验证的计划写成已上线现状。
2. 在 ECS 上做任何实变前，先核验现状，再改配置。
3. 两个项目共享 Nginx，但不共享进程、端口、运行目录或数据目录。
4. `repair-knowledge-assistant` 当前公网可用，优先原则是“不把已工作的 repair 站点带崩”。
5. 如果 `repair-ai-middle-platform` 的上线与 `repair-knowledge-assistant`
   现有路由或反代规则冲突，优先保护 `repair.xinhangjia.cn` 和
   `api.xinhangjia.cn` 的稳定性。

---

## 一、两套系统概览

| | repair-knowledge-assistant (CODEX) | repair-ai-middle-platform (Claude) |
|---|---|---|
| **定位** | 技师查询系统（RAG 知识库） | 修理厂管理中台（工单/报价/通知） |
| **本地路径** | `/home/hj/projects/repair-knowledge-assistant` | `/home/hj/work/repair-ai-middle-platform` |
| **ECS 路径** | `/opt/repair-knowledge-assistant` | `/opt/repair-ai-middle-platform` |
| **后端** | Python ThreadingHTTPServer (port 8080) | FastAPI + Uvicorn (port 8000) |
| **前端** | 静态 HTML/JS (`apps/web-repair/`) | Vue 3 构建产物 (`admin_web/dist/`) |
| **数据库** | JSONL 文件（无数据库） | PostgreSQL + Redis |
| **AI** | 本地 RAG 检索，无外部 API | Claude API（可 Mock） |
| **状态** | 已部署运行中（systemd） | 后端已部署运行（systemd），域名被 ICP 拦截 |

---

## 二、域名与路由分配

```
www.xinhangjia.cn      → /var/www/xinhangjia       (落地页)
repair.xinhangjia.cn   → /var/www/xhj-repair       (技师查询前端)
                        → /kb/api/ → 127.0.0.1:8080 (查询 API)
api.xinhangjia.cn      → 127.0.0.1:8080            (查询 API health)
admin.xinhangjia.cn    → /var/www/xhj-admin        (管理后台前端)
                        → /api/v1/ → 127.0.0.1:8000 (中台 API)
                        → /ws/      → 127.0.0.1:8000 (WebSocket)
                        → /uploads/ → 127.0.0.1:8000 (文件上传)
boss.xinhangjia.cn     → 同 admin (老板端，可选)
```

---

## 三、端口分配

| 端口 | 服务 | 项目 |
|------|------|------|
| 80 | Nginx (HTTP) | 共享 |
| 443 | Nginx (HTTPS，待启用) | 共享 |
| 5432 | PostgreSQL | repair-ai |
| 6379 | Redis | repair-ai |
| 8000 | FastAPI 中台 API | repair-ai |
| 8080 | 查询 API | repair-knowledge |

---

## 四、ECS 目录结构

```
/opt/
├── repair-knowledge-assistant/     # CODEX 项目（已存在）
│   ├── services/api-query/         # 查询 API
│   ├── apps/web-repair/            # 前端源码
│   ├── data/cloud-search/          # chunks 数据
│   ├── data/web-parse-latest/      # 解析数据
│   ├── data/registry/              # 文档注册表
│   ├── data/page-images/           # PDF 页面图片
│   └── .venv/                      # Python 虚拟环境
│
├── repair-ai-middle-platform/      # Claude 项目（待部署）
│   ├── backend/                    # FastAPI 后端
│   │   ├── app/
│   │   ├── .venv/                  # Python 虚拟环境
│   │   └── requirements.txt
│   ├── admin_web/dist/             # Vue 构建产物
│   └── scripts/
│
├── repair-ai-data/                 # 数据目录（独立挂载）
│   ├── postgres/                   # PostgreSQL 数据
│   ├── redis/                      # Redis 数据
│   └── uploads/                    # 上传文件

/var/www/
├── xinhangjia/                     # 落地页
├── xhj-repair/                     # 技师查询前端
└── xhj-admin/                      # 管理后台前端
```

---

## 五、进程管理（systemd）

### 5.1 repair-knowledge-api (CODEX 负责)

```ini
# /etc/systemd/system/repair-knowledge-api.service
[Unit]
Description=Repair Knowledge Query API
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/repair-knowledge-assistant
ExecStart=/opt/repair-knowledge-assistant/.venv/bin/python \
    services/api-query/src/api_query/server.py \
    --host 127.0.0.1 \
    --port 8080 \
    --chunks /opt/repair-knowledge-assistant/data/cloud-search/combined_chunks.jsonl
Restart=always
RestartSec=5
StandardOutput=append:/var/log/repair-query-api.log
StandardError=append:/var/log/repair-query-api-error.log

[Install]
WantedBy=multi-user.target
```

### 5.2 repair-ai-api (Claude 负责)

```ini
# /etc/systemd/system/repair-ai-api.service
[Unit]
Description=Repair AI Middle Platform API
After=network.target postgresql.service redis.service
Wants=postgresql.service redis.service

[Service]
Type=simple
User=root
WorkingDirectory=/opt/repair-ai-middle-platform/backend
ExecStart=/opt/repair-ai-middle-platform/backend/.venv/bin/uvicorn \
    app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=5
EnvironmentFile=/opt/repair-ai-middle-platform/backend/.env.production
StandardOutput=append:/var/log/repair-ai-api.log
StandardError=append:/var/log/repair-ai-api-error.log

[Install]
WantedBy=multi-user.target
```

### 5.3 进程管理命令

```bash
# repair-knowledge (CODEX 项目)
sudo systemctl status repair-knowledge-api
sudo systemctl restart repair-knowledge-api
sudo journalctl -u repair-knowledge-api -f

# repair-ai (Claude 项目)
sudo systemctl status repair-ai-api
sudo systemctl restart repair-ai-api
sudo journalctl -u repair-ai-api -f
```

---

## 六、Nginx 统一配置

文件: `/etc/nginx/sites-available/xinhangjia.conf`

```nginx
# ============================================================
# xinhangjia.cn - 统一 Nginx 配置
# 总负责: Claude Code
# 最后更新: 2026-05-29
# ============================================================

# ---------------------- 落地页 ----------------------
server {
    listen 80;
    server_name www.xinhangjia.cn xinhangjia.cn;
    root /var/www/xinhangjia;
    index index.html;
    location / { try_files $uri $uri/ =404; }
}

# ---------------------- 技师查询系统 (CODEX) ----------------------
server {
    listen 80;
    server_name repair.xinhangjia.cn;

    # 静态前端
    root /var/www/xhj-repair;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # 查询 API 反向代理 → port 8080
    location /kb/api/ {
        proxy_pass http://127.0.0.1:8080/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
    }

    # 手册/PDF 资源路由
    location /manual-viewer/  { proxy_pass http://127.0.0.1:8080; }
    location /manual-open/    { proxy_pass http://127.0.0.1:8080; }
    location /manuals/        { proxy_pass http://127.0.0.1:8080; }
    location /documents/      { proxy_pass http://127.0.0.1:8080; }
    location /page-images/    { proxy_pass http://127.0.0.1:8080; }
}

# ---------------------- 查询 API 直接入口 (CODEX) ----------------------
server {
    listen 80;
    server_name api.xinhangjia.cn;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}

# ---------------------- 管理后台 + 中台 API (Claude) ----------------------
server {
    listen 80;
    server_name admin.xinhangjia.cn boss.xinhangjia.cn;

    # 静态前端
    root /var/www/xhj-admin;
    index index.html;

    location / {
        try_files $uri $uri/ /index.html;
    }

    # 中台 API 反向代理 → port 8000
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }

    # WebSocket → port 8000
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400s;
    }

    # 文件上传 → port 8000
    location /uploads/ {
        proxy_pass http://127.0.0.1:8000;
        client_max_body_size 100m;
    }

    # 健康检查
    location /health {
        proxy_pass http://127.0.0.1:8000;
        access_log off;
    }
}
```

---

## 七、分工职责

### 7.1 Claude Code 负责（repair-ai-middle-platform）

| 职责 | 具体内容 |
|------|----------|
| **总控** | 统一部署架构、Nginx 配置、端口分配、文档维护 |
| **后端部署** | FastAPI 后端部署到 `/opt/repair-ai-middle-platform` |
| **前端部署** | Vue 构建产物同步到 `/var/www/xhj-admin` |
| **数据库** | PostgreSQL + Redis 安装配置 |
| **环境配置** | 生产 `.env`、systemd service 文件 |
| **部署脚本** | `deploy.sh` 一键部署/更新脚本 |
| **Nginx 配置** | 统一配置文件编写和验证 |
| **SSL** | HTTPS 证书配置（待备案后执行） |

### 7.2 CODEX 负责（repair-knowledge-assistant）

| 职责 | 具体内容 |
|------|----------|
| **查询 API** | 维护和更新 `services/api-query/` |
| **前端** | 维护 `apps/web-repair/` 前端代码 |
| **数据同步** | chunks 数据同步、云搜索数据更新 |
| **查询质量** | RAG 检索质量、chunker、parser |
| **知识库** | 文档解析、目录体系、实体提取 |
| **ECS 运维** | 本项目相关的进程重启、日志查看 |
| **手册服务** | `/manual-viewer/`, `/manuals/`, `/page-images/` 等路由对应的后端服务 |

### 7.3 共享责任

| 项目 | 规则 |
|------|------|
| Nginx 配置 | Claude 维护主配置文件，CODEX 新增路由时通知 Claude 更新 |
| ECS 服务器 | 各自管各自的 systemd service，不碰对方的服务 |
| 域名/DNS | 统一由 Claude 管理 |
| SSL 证书 | 统一由 Claude 管理 |
| 端口 | 严格执行分配，不得冲突（repair-knowledge=8080, repair-ai=8000） |

---

## 八、统一部署前必须先确认的现状

下面这些项对 `Claude Code` 很重要。它们不是部署理想图，而是上线前必须先核验
的事实清单。

### 8.1 repair-knowledge 当前已知已工作部分

以下内容来自本项目已验证记录，默认应视为“保护对象”：

- `repair.xinhangjia.cn` 已可打开 mechanic-facing repair web
- `api.xinhangjia.cn/health` 已可返回 query API health
- `repair.xinhangjia.cn/kb/api/health` 已可返回 query API health
- repair 前端 API 入口固定为同源反代 `/kb/api`
- 下面这些 repair 路由已经被验证过，不应随统一部署被破坏：
  - `/kb/api/`
  - `/manual-viewer/`
  - `/manual-open/`
  - `/manuals/`
  - `/documents/`
  - `/page-images/`
- 当前 repair API 使用的 chunks 文件路径预期为：
  `/opt/repair-knowledge-assistant/data/cloud-search/combined_chunks.jsonl`
- 当前 repair API 日志路径预期为：
  `/var/log/repair-query-api.log`

### 8.2 repair-knowledge 当前仍需核验项

`Claude Code` 不应默认以下项已经完全落实，必须上机检查：

- 查询 API 当前究竟是手动进程、nohup、还是已经被 systemd 托管
- `/etc/nginx/sites-available/xinhangjia.conf` 当前是否已经与本文一致
- repair API 当前真实启动命令、真实工作目录、真实 chunks 路径
- ECS 上 repair 前端静态目录是否与本地 `apps/web-repair/` 一致
- `admin.xinhangjia.cn` 当前是否只有静态前端，还是已有部分 API 代理

### 8.3 已于 2026-05-29 验证并执行的部署项

以下不再是"目标状态"，而是已经实测执行的变更：

**Phase 2: repair-knowledge API 迁移到 systemd**
- 旧裸进程 PID 16766 已停止
- 创建 `/etc/systemd/system/repair-knowledge-api.service`（enabled, active）
- 验收：`repair.xinhangjia.cn/kb/api/health` → ok, 21021 chunks
- 验收：`api.xinhangjia.cn/health` → ok
- Nginx 配置未变，repair 路由未受影响

**Phase 3: repair-ai 后端部署**
- PostgreSQL 14 + Redis 已安装（apt, systemd 管理）
- 数据库 `repair_ai` 已创建，用户 `repair_ai`，密码 `repair_ai_2026_prod`
- 后端代码 rsync 到 `/opt/repair-ai-middle-platform/`
- Python venv + 依赖已安装（含 psycopg2-binary）
- Alembic 迁移执行成功（4 个 migration）
- 创建 `/etc/systemd/system/repair-ai-api.service`（enabled, active, port 8000, 0.0.0.0）
- 管理员账号已创建：`admin` / `xhj2026admin`
- API 直接访问：`http://8.140.213.174:8000/docs`（Swagger 83 端点）
- 域名 `admin.xinhangjia.cn` 被 ICP 备案拦截（返回 403 Non-compliance ICP Filing）

**Phase 4: 统一 Nginx 配置**
- 备份：`/etc/nginx/sites-available/xinhangjia.conf.bak.20260529`
- 新增 admin server block：`/api/` → 8000, `/ws/` → 8000, `/uploads/` → 8000, `/health` → 8000
- 新增 `boss.xinhangjia.cn` 同 admin
- repair 相关配置未动，全部保留
- `nginx -t` 通过，reload 成功

**阿里云安全组**
- 通过 aliyun CLI 新增入方向规则：TCP 8000/8000, 0.0.0.0/0
- 外部可通过 `http://8.140.213.174:8000` 直接访问 repair-ai API

**ICP 备案状态**
- `xinhangjia.cn` 域名于 2026-05-27 注册，未完成 ICP 备案
- `repair.xinhangjia.cn` 和 `api.xinhangjia.cn` 可正常访问（可能之前已通过或走不同接入）
- `admin.xinhangjia.cn` 和 `boss.xinhangjia.cn` 被阿里云 ICP 拦截返回 403
- 等待用户完成 ICP 备案后域名正式可用

### 8.4 repair-ai 当前仍待完成项

在没有 ECS 实测结果前，默认以下内容只是目标状态，不是现状：

- PostgreSQL 已装好
- Redis 已装好
- `/opt/repair-ai-middle-platform` 已完整部署
- `repair-ai-api.service` 已存在并工作
- `/api/v1/`, `/ws/`, `/uploads/` 已被 Nginx 正确代理

---

## 九、执行计划

### Phase 1: ECS 现状确认（需要 SSH 访问）

**执行者**: Claude Code 提供命令并主导检查；用户执行或授权 Claude SSH 执行

```bash
# 1. 检查现有状态
curl -fsS http://repair.xinhangjia.cn/kb/api/health
curl -fsS http://api.xinhangjia.cn/health
ps aux | grep -E 'api_query|uvicorn|python' | grep -v grep
systemctl list-units --type=service | grep repair
cat /etc/nginx/sites-available/xinhangjia.conf
nginx -t

# 2. 检查已安装服务
which psql
which redis-cli
dpkg -l | grep -E 'postgres|redis'
df -h
free -h
```

额外必须确认：

```bash
ls -la /var/www/xhj-repair
ls -la /var/www/xhj-admin
ls -la /opt/repair-knowledge-assistant
ls -la /opt/repair-ai-middle-platform
ss -ltnp | grep -E ':8000|:8080|:5432|:6379'
sudo systemctl cat repair-knowledge-api || true
sudo systemctl cat repair-ai-api || true
```

**决策点**:

- 根据输出决定 `repair-knowledge` 是否需要迁移到 systemd
- 根据输出决定 PostgreSQL/Redis 是否需要安装
- 根据输出决定当前 Nginx 配置是增量修改还是整体替换
- 如果现网配置与本文档冲突，以 ECS 实测结果为准，并回写本文档

### Phase 2: repair-knowledge 进程规范化（CODEX 项目）

**执行者**: Claude 提供命令，用户执行或 Claude SSH 执行

1. 备份当前运行方式
2. 创建 systemd service 文件
3. 停止旧进程 → 启用 systemd
4. 验证 health check
5. 更新 runbook 文档
6. 验证 repair 手册路由没有被破坏

**验收标准**:
- `curl http://repair.xinhangjia.cn/kb/api/health` → `status: ok`
- `sudo systemctl status repair-knowledge-api` → active
- 一条真实查询返回有效 evidence
- `/manual-viewer/` 能打开
- API evidence 返回 `page_images`，且没有异常 `page_image_notice`

### Phase 3: repair-ai 后端部署（Claude 项目）

**执行者**: Claude

1. ECS 安装 PostgreSQL + Redis
2. 创建数据库和用户
3. rsync 后端代码到 `/opt/repair-ai-middle-platform`
4. 创建 Python 虚拟环境 + 安装依赖
5. 配置 `.env.production`
6. 执行数据库迁移（alembic upgrade head）
7. 创建 systemd service
8. 启动服务

**验收标准**:
- `curl http://127.0.0.1:8000/health` → 200
- `curl http://admin.xinhangjia.cn/api/v1/auth/login` → 可响应
- `systemctl status repair-ai-api` → active
- 不影响 `repair.xinhangjia.cn` 和 `api.xinhangjia.cn`

### Phase 4: 统一 Nginx 配置

**执行者**: Claude

1. 备份当前 Nginx 配置
2. 部署新的统一配置
3. `nginx -t` 验证
4. `systemctl reload nginx`
5. 逐域名验证所有路由

**验收标准**:
- 所有 4 个域名正常响应
- API 反向代理正常
- 手册路由正常
- `repair.xinhangjia.cn` 的 `/kb/api/health` 仍然可用
- `admin.xinhangjia.cn` 的静态页与 API 不互相污染

### Phase 5: 前端更新

**执行者**: Claude

1. 本地构建 Vue 项目 → `npm run build`
2. rsync `admin_web/dist/` 到 `/var/www/xhj-admin/`
3. 验证 admin.xinhangjia.cn 可访问
4. 若更新 repair 前端静态页，单独同步到 `/var/www/xhj-repair/`
5. 若更新 repair 前端，先检查其 `config.js` 仍为 `/kb/api`

### Phase 6: SSL（待备案完成）

**执行者**: Claude

1. certbot 获取证书
2. 更新 Nginx 配置启用 HTTPS
3. HTTP → 301 重定向

---

## 十、执行顺序上的硬约束

`Claude Code` 在统一上线时，必须按这个顺序做，不要跳步：

1. 只读检查 ECS 现状
2. 备份 Nginx 配置、systemd 文件、静态目录
3. 先固定 `repair-knowledge` 的运行方式和验收结果
4. 再部署 `repair-ai` 的数据库和后端
5. 最后才做统一 Nginx 切换
6. 每一步都要有回滚点

不要反过来做：

- 不要先重写 Nginx 再去确认 repair 当前路由
- 不要先上 `repair-ai` 的 `/api` 路由再去猜 repair 是否冲突
- 不要先启 HTTPS 再解决 HTTP 基础稳定性

---

## 十一、回滚方案

| 组件 | 回滚方法 |
|------|----------|
| Nginx 配置 | `cp /etc/nginx/sites-available/xinhangjia.conf.bak /etc/nginx/sites-available/xinhangjia.conf && nginx -t && systemctl reload nginx` |
| repair-knowledge API | `systemctl stop repair-knowledge-api` → 恢复旧代码 → 手动启动 |
| repair-ai API | `systemctl stop repair-ai-api` → rsync 旧代码 → 重启 |
| 前端 | 恢复 `/var/www/` 对应目录的备份 |
| PostgreSQL | `pg_dump` 备份在部署前已完成 |

---

## 十二、统一验收清单

部署结束后，`Claude Code` 至少要完成下面这些验收，而不是只看进程 active：

### 12.1 repair-knowledge 验收

```bash
curl -fsS http://repair.xinhangjia.cn/kb/api/health
curl -fsS http://api.xinhangjia.cn/health
```

浏览器验收至少包含：

- 打开 `repair.xinhangjia.cn`
- 做一条真实查询
- 验证结果区显示 evidence text
- 验证 whole-manual / manual-viewer 可打开
- 验证至少一个 PDF evidence 有 `page_images`

### 12.2 repair-ai 验收

```bash
curl -fsS http://127.0.0.1:8000/health
curl -I http://admin.xinhangjia.cn
```

浏览器验收至少包含：

- `admin.xinhangjia.cn` 静态页正常打开
- 至少一个 `/api/v1/` 请求成功返回
- 如启用 WebSocket，握手不报 502

### 12.3 统一验收

- `www.xinhangjia.cn` 正常
- `repair.xinhangjia.cn` 正常
- `api.xinhangjia.cn` 正常
- `admin.xinhangjia.cn` 正常
- 任一子域名改动不影响其他子域名

---

## 十三、给 Claude Code 的明确边界

Claude Code 接手这份文档时，建议遵守下面的边界：

### 可以直接做

- 统一部署计划
- 统一 Nginx 配置调整
- `repair-ai-middle-platform` 数据库、后端、前端、systemd、env
- 两项目 ECS 目录与运行结构整理
- 统一回滚与验收脚本整理

### 做之前必须先核验

- `repair-knowledge` 当前进程管理方式
- `repair-knowledge` 当前手册路由是否正常
- 统一配置改动是否覆盖现网有效 repair 配置

### 不要擅自做

- 不要替 `repair-knowledge` 改检索逻辑、chunker、parser、数据结构
- 不要为了中台方便改 repair 的 API 行为
- 不要在没验证的情况下重写 repair 前端配置，让它离开 `/kb/api`
- 不要把 repair 当前可工作的手册访问链路改成新方案再“顺手修”

---

## 十四、给 CODEX 的交接说明

### CODEX 需要做的事

1. **读取本文档**，确认 repair-knowledge 部分无遗漏
2. **在 ECS 上确认当前 API 进程管理方式**（这步必须先做）
3. **配合 systemd 迁移**：确认 server.py 的启动参数正确，验证健康检查
4. **继续本职工作**：查询质量、chunker、parser、知识库建设
5. **新增路由时通知 Claude** 更新 Nginx 配置

### CODEX 不需要做的事

- 不需要管 PostgreSQL/Redis
- 不需要负责统一上线编排
- 不需要负责 `repair-ai-middle-platform` 的后端部署
- 不需要作为统一部署总负责

---

## 十五、文档优先级

关于统一部署，如果后续有多份说明同时存在，优先级按下面执行：

1. 本文件 `DEPLOYMENT_MASTER.md`
2. ECS 当前实测现状
3. 本项目 `PROJECT_HANDOFF.md`
4. 本项目 `docs/operations/ecs-nginx-repair-web-runbook.md`
5. 聊天记录

如果聊天内容与文件或 ECS 实况冲突，以 ECS 实测和本文件回写后的版本为准。

---

## 十六、发给 Claude Code 的正式接手提示词

下面这段可以直接复制给 `Claude Code`，作为统一部署接手指令。

```text
你现在是两套系统统一部署的总负责人。

目标机器：
- ECS: 8.140.213.174
- OS: Ubuntu 22.04
- 主域名: xinhangjia.cn

你必须先读这些文件：
- /home/hj/projects/repair-knowledge-assistant/AGENTS.md
- /home/hj/projects/repair-knowledge-assistant/PROJECT_HANDOFF.md
- /home/hj/projects/repair-knowledge-assistant/NEXT_STEPS.md
- /home/hj/projects/repair-knowledge-assistant/DEPLOYMENT_MASTER.md

你的角色边界：
- 你是统一部署总负责人
- 你负责 Nginx、systemd、repair-ai-middle-platform 后端/前端/数据库/环境变量
- 你负责两套系统在同一台 ECS 上的统一部署和最终验收
- 你不是 repair-knowledge-assistant 的检索逻辑负责人
- 不要擅自修改 repair-knowledge 的 RAG、chunker、parser、查询逻辑来适配部署

你必须遵守这些规则：
- 不得把计划写成现状，先核验 ECS 当前状态再动手
- 不得先改 Nginx 再确认 repair 当前运行方式
- 不得破坏当前已工作的 repair.xinhangjia.cn 和 api.xinhangjia.cn
- repair-knowledge 当前的 /kb/api/、/manual-viewer/、/manual-open/、/manuals/、/documents/、/page-images/ 必须优先保护
- 如果 repair-ai 的部署与 repair-knowledge 现网规则冲突，优先保护 repair-knowledge 的现网稳定性

执行顺序必须是：
1. 先读文件
2. 先只读核验 ECS 现状
3. 输出“当前现状 vs 目标状态”的差异清单
4. 输出分阶段部署计划
5. 明确每一步的回滚点
6. 经确认后再执行真实变更
7. 每阶段执行后都做验收
8. 最后回写 DEPLOYMENT_MASTER.md

你第一步必须做的事：
- 检查 repair-knowledge 当前 API 进程管理方式
- 检查 /etc/nginx/sites-available/xinhangjia.conf 当前内容
- 检查 8000/8080/5432/6379 实际监听状态
- 检查 repair-ai-middle-platform 当前在 ECS 是否已部署后端
- 检查 PostgreSQL 和 Redis 是否已安装

你的第一份输出必须包含：
- ECS 当前现状清单
- 与 DEPLOYMENT_MASTER.md 目标状态的差异
- 风险点
- 建议执行顺序
- 回滚方案
- 哪些项需要用户确认后再执行

验收最低要求：
- repair.xinhangjia.cn 正常
- api.xinhangjia.cn/health 正常
- repair.xinhangjia.cn/kb/api/health 正常
- repair 的一个真实 PDF/manual 查询正常
- admin.xinhangjia.cn 正常
- repair-ai API 正常
- 任一子域名变更不影响其他子域名

如果文件与 ECS 实测结果冲突：
- 以 ECS 实测结果为准
- 但必须把冲突写回 DEPLOYMENT_MASTER.md
```
- 不需要管 admin.xinhangjia.cn 相关的任何东西
- 不需要管 Nginx 主配置（除非要加新路由）
- 不需要管 SSL/HTTPS
- 不需要做 repair-ai-middle-platform 的任何部署

### CODEX 项目的关键约束

- API 必须监听 `127.0.0.1:8080`，不要改端口
- 前端 API base 必须是 `/kb/api`
- 数据文件路径保持 `/opt/repair-knowledge-assistant/data/`
- 日志写到 `/var/log/repair-query-api.log`
- 不要安装全局 Python 包，用 `.venv`

---

## 十一、给用户的操作指引

### 如何让我执行部署

需要提供以下信息之一：
- **SSH 密钥路径** + 用户名，我可以直接连接 ECS
- **你来执行**，我把命令贴给你，你在 ECS 上跑

### 部署顺序

```
Phase 1 (确认现状) → Phase 2 (规范化 CODEX 进程) → Phase 3 (部署 Claude 后端)
→ Phase 4 (统一 Nginx) → Phase 5 (更新前端) → Phase 6 (SSL)
```

每一步完成后做 health check，通过才进入下一步。
