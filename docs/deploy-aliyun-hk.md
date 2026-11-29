# 阿里云香港服务器部署手册

目标：前端静态站点 + PostgreSQL + 定时抓取全部跑在一台阿里云 ECS 上，不再依赖 Supabase、Vercel、cron-job.org。

## 当前部署状态（2026-11-29）

| 项目 | 值 |
| --- | --- |
| 服务器 | 47.242.48.95，Alibaba Cloud Linux 4，2C / 3.5G / 40G |
| 登录 | `ssh ecs-user@47.242.48.95`（密钥登录，`ecs-user` 有免密 sudo 且已加入 docker 组） |
| 代码 | `/srv/ai-rss/app` |
| 数据 | `/srv/ai-rss/data/news/*.json`（容器内 `/srv/data/news`） |
| 备份 | `/srv/ai-rss/backups/`，每天 03:30 由 cron 执行 `backup.sh` |
| 入口 | 宿主机 nginx `/etc/nginx/conf.d/ai-rss.conf` → `/ai-rss-web/` 反代 `127.0.0.1:8080` |
| 访问 | `https://www.wangtunan.com/ai-rss-web/`（Cloudflare，Full strict，Origin CA 证书） |
| 容器 | `ai-rss-db-1` / `ai-rss-worker-1` / `ai-rss-web-1` |

根路径 `https://www.wangtunan.com/` 留给同域名的其它项目；本应用只占用 `/ai-rss-web/`。

注意：`wangtunan.com` 裸域目前**没有 DNS 记录**，需要在 Cloudflare 添加 `A @ → 47.242.48.95`（橙云）后才会解析。

## 子路径部署（/ai-rss-web/）

前端通过构建参数 `VITE_BASE_PATH` 决定部署路径，同时决定静态资源的 URL 前缀：

| 位置 | 配置 |
| --- | --- |
| `deploy/docker-compose.yml` | `VITE_BASE_PATH: /ai-rss-web/`、`VITE_STATIC_NEWS_LIST_BASE_URL: /ai-rss-web/data/news` |
| `deploy/nginx.host.conf` | `location /ai-rss-web/ { proxy_pass http://ai_rss_web/; }`（结尾斜杠用于去掉前缀） |
| `frontend/vite.config.ts` | `base: process.env.VITE_BASE_PATH \|\| '/'` |
| `frontend/src/api/news/static_news.ts` | 未显式配置时回退到 `${import.meta.env.BASE_URL}data/news` |

以后换路径（例如 `/news/`）只要同时改 compose 里的 `VITE_BASE_PATH` / `VITE_STATIC_NEWS_LIST_BASE_URL` 和 nginx 的两个 `location`，再 `docker compose up -d --build web` 即可。路由使用 hash 模式，子路径下访问形如 `https://www.wangtunan.com/ai-rss-web/#/curated`。

## 架构

```text
公网 80/443
   │
   ├── Cloudflare（可选，当前开启）
   │
宿主机 nginx（/etc/nginx/conf.d/ai-rss.conf，Cloudflare Origin 证书）
   │  location /ai-rss-web/ → proxy_pass 127.0.0.1:8080（去掉前缀）
   ▼
Docker Compose
   ├── web     nginx:1.26  ← /srv/ai-rss/app/frontend/dist（构建进镜像）
   │            └─ /data/news ← /srv/ai-rss/data/news（挂载，抓取任务写入）
   ├── worker  python:3.11 → alembic upgrade → 抓取 → 入库 → 导出 JSON（循环）
   └── db      postgres:16 ← docker volume: pgdata（不对外暴露）
```

关键点：前端构建时 `VITE_DATA_MODE=static`，直接读同源的 `/data/news/*.json`，浏览器不直连数据库。

## 一、服务器准备（已完成）

```bash
# 系统：Alibaba Cloud Linux 4 / 2C 3.5G / 40G
sudo dnf install -y docker-compose-plugin
sudo usermod -aG docker ecs-user      # 重新登录后 docker 免 sudo
sudo mkdir -p /srv/ai-rss/{www,data/news,backups}
sudo chown -R ecs-user:ecs-user /srv/ai-rss
```

## 二、部署代码

```bash
cd /srv/ai-rss
git clone https://github.com/wangtunan/ai-rss-web.git app   # 已有则 git pull
cd app
```

## 三、配置环境变量

```bash
cd /srv/ai-rss/app/deploy
cp .env.example .env
# 修改 POSTGRES_PASSWORD（强密码）、OPENAI_API_KEY 等
$EDITOR .env
chmod 600 .env
```

## 四、启动

```bash
cd /srv/ai-rss/app/deploy
docker compose up -d --build db worker web
docker compose ps
docker compose logs -f worker      # 首次会跑迁移 + 抓取 + 导出
```

首次启动后检查导出结果：

```bash
ls -lh /srv/ai-rss/data/news/
curl -s http://127.0.0.1:8080/data/news/all.json | head -c 200
```

## 五、宿主机 nginx

```bash
sudo cp /srv/ai-rss/app/deploy/nginx.host.conf /etc/nginx/conf.d/ai-rss.conf
# 旧的默认站点会占用同名 server_name，先移走
sudo mv /etc/nginx/conf.d/www.wangtunan.com.conf /root/www.wangtunan.com.conf.bak 2>/dev/null || true
sudo nginx -t && sudo systemctl reload nginx
```

验证：

```bash
curl -sI -H 'Host: www.wangtunan.com' http://127.0.0.1/ai-rss-web/ | head -1        # 经 nginx（含子路径）
curl -s  -H 'Host: www.wangtunan.com' http://127.0.0.1/ai-rss-web/data/news/all.json | head -c 80
```

## 六、域名与 HTTPS

当前状态：`www.wangtunan.com` 走 Cloudflare 并回源到本机；`wangtunan.com`（裸域）没有解析记录。

在 Cloudflare DNS 中补一条：

| 类型 | 名称 | 内容 | 代理 |
| --- | --- | --- | --- |
| A | `@` | 服务器公网 IP | 开启（橙云） |

证书沿用宿主机的 Cloudflare Origin CA 证书（`/etc/nginx/ssl/`），Cloudflare SSL 模式保持 **Full (strict)**。

## 七、数据迁移（可选，从 Supabase 搬到本地）

迁移脚本放在 `/srv/ai-rss/data/import_news.py`，数据文件放 `/srv/ai-rss/data/import-news.json`（字段：source / category / title / link / published_time / raw_content / ai_summary / ai_tags / ai_importance）。

```bash
cd /srv/ai-rss/app/deploy
# 注意脚本不在镜像工作目录内，需要显式指定 PYTHONPATH
sudo docker compose run --rm -T -e PYTHONPATH=/app/backend worker python /srv/data/import_news.py
sudo docker compose run --rm -T worker python -m app.jobs.export_news_to_json --days 7
```

没有历史数据也可以跳过：worker 第一次抓取就会写入新数据。

> 自托管 Postgres 没有 Supabase 的 `anon` / `authenticated` 角色，`migrations/env.py` 会在迁移前幂等创建它们，因此同一套迁移在 Supabase 和本地库都能跑。

## 八、每日备份

```bash
chmod +x /srv/ai-rss/app/deploy/backup.sh
crontab -e
# 加入：
# 30 3 * * * /srv/ai-rss/app/deploy/backup.sh >> /srv/ai-rss/backups/backup.log 2>&1
```

恢复：

```bash
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < /srv/ai-rss/backups/ai-rss-YYYYmmdd-HHMMSS.dump
```

## 九、迭代与发布流程

### 9.1 本地开发 → 提交

```bash
git switch -c feat/xxx        # 从 master 切分支
# 改代码
pnpm type-check && pnpm lint  # 前端改动必跑
git add -A && git commit -m "feat: xxx"
git push -u origin feat/xxx    # 开 PR，合并到 master
```

### 9.2 服务器发布（合并后）

```bash
ssh ecs-user@47.242.48.95
cd /srv/ai-rss/app
git pull
cd deploy
sudo docker compose up -d --build
```

按改动范围可以只重建对应镜像，缩短发布时间和中断窗口：

| 改了什么 | 命令 |
| --- | --- |
| 前端页面 / 样式 / 静态 JSON 逻辑 | `docker compose up -d --build web` |
| 抓取、摘要、导出、数据库迁移 | `docker compose up -d --build worker` |
| 只改 `deploy/.env`（间隔、Key 等） | `docker compose up -d worker`（不需要 build） |
| 改宿主机 nginx 配置 | `sudo cp deploy/nginx.host.conf /etc/nginx/conf.d/ai-rss.conf && sudo nginx -t && sudo systemctl reload nginx` |

### 9.3 数据库变更

`worker` 每次启动都会先执行 `alembic upgrade head`，正常发布不需要手动跑迁移。
需要单独执行时：

```bash
docker compose run --rm -T worker python -m alembic upgrade head
```

> 迁移脚本里如果用到 Supabase 的 `anon` / `authenticated` 角色，`migrations/env.py` 会先幂等创建，无需手工处理。

### 9.4 发布后检查（30 秒）

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://www.wangtunan.com/ai-rss-web/
curl -s -o /dev/null -w '%{http_code}\n' https://www.wangtunan.com/ai-rss-web/data/news/all.json
cd /srv/ai-rss/app/deploy && sudo docker compose ps
sudo docker compose logs --tail=30 worker
```

### 9.5 回滚

```bash
cd /srv/ai-rss/app
git log --oneline -5
git checkout <上一个正常提交>
cd deploy && sudo docker compose up -d --build
# 回到主线
git checkout master
```

数据回滚用备份：见第八节的 `pg_restore` 命令。

### 9.6 常用运维

```bash
cd /srv/ai-rss/app/deploy
sudo docker compose exec worker python -m app.jobs.fetch_news_to_db --max-entries 20   # 手动抓一次
sudo docker compose exec worker python -m app.jobs.export_news_to_json --days 7        # 只重新导出
sudo docker compose restart worker
sudo docker compose logs -f --tail=100 worker web
```

### 9.7 自动部署（GitHub Actions）

`.github/workflows/deploy.yml`：合并到 `master` 后自动 SSH 到服务器发布。

触发方式：

| 方式 | 说明 |
| --- | --- |
| push 到 `master` | 默认自动发布 |
| Actions 页面手动 Run workflow | 补发、重试 |
| 提交信息含 `[skip deploy]` | 跳过发布 |
| 只改 `docs/**` 或 `*.md` | 不触发 |

仓库需要配置 3 个 Secrets（Settings → Secrets and variables → Actions）：

| Secret | 值 |
| --- | --- |
| `DEPLOY_HOST` | 服务器公网 IP |
| `DEPLOY_USER` | `ecs-user` |
| `DEPLOY_SSH_KEY` | 部署私钥全文（含 `BEGIN/END` 行） |

服务器端对应的公钥已加入 `ecs-user` 的 `~/.ssh/authorized_keys`。

workflow 在服务器上执行的动作：

```bash
cd /srv/ai-rss/app
git fetch --prune origin
git reset --hard origin/master      # 以远端为准，忽略服务器上的临时改动
cd deploy
docker compose up -d --build
curl -fsS http://127.0.0.1:8080/    # 健康检查，最多重试 60 秒，失败则任务标红
```

回滚：本地 `git revert <提交>` 后推送，CI 会发布回滚后的版本；或在 Actions 里对旧运行点 “Re-run all jobs”（会重新部署当前的 master，不能选旧提交，所以推荐 revert）。

安全说明：这把部署密钥等同于 `ecs-user` 的 SSH 权限（该用户可用 docker 与 sudo）。建议给仓库开启分支保护，只允许 PR 合并到 `master`；密钥丢失时在服务器 `~/.ssh/authorized_keys` 删除对应行即可失效。

## 十、排障

| 现象 | 排查 |
| --- | --- |
| 页面 502 | `docker compose ps` 看 web 是否在跑；`curl 127.0.0.1:8080` |
| 子路径白屏 / 资源 404 | 构建时 `VITE_BASE_PATH` 与 nginx 的 `location` 前缀必须一致；`proxy_pass` 结尾少了 `/` 会把前缀一起转发给容器 |
| 页面正常但没新闻 | 看 `worker` 日志；检查 `/srv/ai-rss/data/news/*.json` 是否更新 |
| JSON 404 | web 容器的挂载路径是否为 `/usr/share/nginx/html/data/news` |
| 时间不对 | 容器统一 `TZ=Asia/Shanghai`，宿主 `timedatectl` 也应一致 |
| 抓取报 DATABASE_URL | 检查 `deploy/.env` 的 `POSTGRES_PASSWORD` 是否与库一致 |

## 附：迁移后要停掉的旧链路

1. cron-job.org 的 `ai-rss-web-4-hour` 计划任务（否则会和服务器上的 worker 重复抓取）。
2. GitHub Actions 的 `Fetch News` workflow（`.github/workflows/corn.yml`），改为仅保留 `workflow_dispatch` 或直接停用。
3. Supabase 项目先保留只读两周，确认无问题后再删除。
