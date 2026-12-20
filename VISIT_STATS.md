# 访问统计（visit_stats.py）

纯自建、零第三方依赖（Python 3 标准库 + SQLite），不装 JS 埋点、不接外部统计服务。

```
nginx 带 host 的访问日志 ──(ingest 每 10 分钟)──▶ /opt/ip777-stats/stats.db (SQLite) ──(report)──▶ Markdown 报表
```

## 1. 链接唯一标识

- 唯一标识 = **规范化后的链接路径**（去 query、去 fragment、统一带尾斜杠）：
  `/`、`/notes/`、`/notes/c/<category>/`、`/notes/p/<slug>/`
- 白名单由 `docs/sitemap.xml` + 首页 `/` 生成，每次 ingest 自动刷新（新文章上线自动进入）
- 标题取自生成好的 HTML `<title>`，存 `links` 表
- 查询时接受 3 种写法：`--link /notes/p/<slug>/`、`--link <slug>`、`--link https://ip777.work/notes/p/<slug>/`

## 2. 数据结构（SQLite：`/opt/ip777-stats/stats.db`，权限 700）

```sql
-- 链接表：一个链接一行
CREATE TABLE links (
  path       TEXT PRIMARY KEY,   -- 唯一标识：规范化 path
  title      TEXT NOT NULL,
  kind       TEXT NOT NULL,      -- home | notes | category | post
  first_seen TEXT                -- 首次登记时间（UTC ISO8601）
);

-- 访问明细表：每次被统计的请求一行（原始事件，不聚合、可重新口径计算）
CREATE TABLE visits (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  path      TEXT NOT NULL,       -- 链接唯一标识
  ts        TEXT NOT NULL,       -- 请求时间 UTC，'2026-12-20T10:50:18Z'
  day       TEXT NOT NULL,       -- 北京时间日期 '2026-12-20'（按北京时间切日）
  ip_hash   TEXT NOT NULL,       -- sha256(salt+IP)[:16]，不存明文 IP
  sess      TEXT NOT NULL,       -- sha256(salt+IP+UA)[:16]，访客标识
  verdict   TEXT NOT NULL,       -- valid | repeat | bot | abnormal
  reason    TEXT NOT NULL,       -- 判定原因码，如 session_30m / ua / self / http_404
  ref_class TEXT NOT NULL        -- 来源：direct | internal | external | search:baidu ...
);
CREATE INDEX ix_visits_path_day ON visits(path, day);
CREATE INDEX ix_visits_sess     ON visits(sess, path, ts);
CREATE INDEX ix_visits_ip       ON visits(ip_hash, path, ts);

-- 元数据表
CREATE TABLE meta (
  k TEXT PRIMARY KEY,            -- salt / cur_inode / cur_offset / done_files
  v TEXT NOT NULL
);
```

- `meta.done_files` 记录已导入的轮转文件（`.1`、`.gz`，按 mtime/压缩头时间做键，`.1` 压成 `.gz` 后不会重复统计）；`cur_inode/cur_offset` 记录 `access.log` 的增量位置。
- salt 首次运行随机生成，用于 IP/UA 哈希，日志里不留明文 IP。

## 3. 判定规则（按顺序命中即止）

| # | 条件 | 结果 |
|---|---|---|
| 1 | 方法不是 GET | 忽略（不计入任何统计） |
| 2 | Host 不是 `ip777.work` / `www.ip777.work`（裸 IP、乱填 Host、扫描器） | 忽略；**老格式日志没有 Host 字段**：首页 `/` 忽略，其它路径保留 |
| 3 | 路径不在白名单（静态资源、robots、sitemap、扫描路径、`/notes` 重定向） | 忽略 |
| 4 | 状态码 3xx / 304 | 忽略（重定向后的落地页会另计） |
| 5 | 状态码 404 / 410 / 5xx | `abnormal`（reason=`http_404` …） |
| 6 | 来源 IP 是本机 / 内网 / 保留段 / 服务器自身 IP | `abnormal`（`self`） |
| 7 | UA 为空 | `abnormal`（`no_ua`） |
| 8 | 来源 IP 属于百度 / Google / Bing / Yandex 爬虫网段 | `bot`（`ip_range`） |
| 9 | UA 命中爬虫 / 脚本 / 监控库（Baiduspider、Googlebot、python-requests、curl、Headless、Censys…） | `bot`（`ua`） |
| 10 | 同 IP + 同链接，60 秒内已入库记录 ≥ 30 条 | `abnormal`（`rate_60s`，防刷量） |
| 11 | 同访客（IP+UA 哈希）**30 分钟内**已有一条该链接的 `valid` | `repeat`（`session_30m`） |
| 12 | 其余 | `valid` |

## 4. 统计口径

| 概念 | 口径 |
|---|---|
| 有效访问 | `verdict='valid'` 的记录数 = **按会话去重后的访问次数**（同一访客同一链接 30 分钟内只算 1 次） |
| 重复访问 | `verdict='repeat'`：同一会话窗口内再次打开同一链接；单独列出，不并入有效访问 |
| 爬虫访问 | `verdict='bot'`：搜索引擎蜘蛛 + 脚本工具，单列供 SEO 观察 |
| 异常访问 | `verdict='abnormal'`：非 200、本机/内网、空 UA、60 秒超 30 次 |
| 合计（PV） | `valid + repeat + bot + abnormal`（已入库的受统计请求总数） |
| 今日 / 近 7 天 / 累计 | 按**北京时间** `day` 字段；近 7 天 = 含今天往前 7 个自然日 |
| 访客 | IP+UA 的哈希；同一出口 IP 下多台设备/浏览器会算不同访客，同设备换网络算新访客 |
| 时间 | 日志原始为 UTC，入库统一 UTC，展示换算北京时间 |

已知边界：老格式日志（2026-12-20 18:49 前）没有 Host 字段，首页那段时间无法区分直连 IP，**首页从 2026-12-20 18:49 起算**，`/notes/*` 保留 12-06 以来的历史；304 缓存验证、3xx 跳转、静态资源不计；UA 伪装成浏览器的爬虫可能漏判进 `valid`。

## 5. 结果展示

**全部链接**（`report`）：

```
python3 /opt/ip777-auto/visit_stats.py report --db /opt/ip777-stats/stats.db
```

输出：总览表（今日 / 近 7 天 / 累计 × 有效/重复/爬虫/异常/合计）＋ 链接排行表（按有效访问降序：链接、标题、有效、重复、爬虫、异常、合计、最近访问）。

**单个链接**（`report --link`）：

```
python3 /opt/ip777-auto/visit_stats.py report --db /opt/ip777-stats/stats.db --link isp-residential-ip-vs-datacenter-ip
```

输出：该链接标题/URL/首次与最近访问时间 + 汇总（今日/近7天/累计）+ 最近 14 天按日明细 + 最近 20 条访问记录（北京时间、访客哈希前 8 位、判定、原因、来源）。

**落盘**：加 `--out 文件` 写到文件；运维习惯把最新全量报表写到 `/opt/ip777-stats/report-all.md`。日常查看可以叫我拉一份到 `outputs/ip777-visits.md`。

## 6. 部署与运维

| 项 | 位置 |
|---|---|
| 统计脚本 | `/opt/ip777-auto/visit_stats.py`（仓库 `ip777-pages`，每天 09:05 自动发布时 `reset --hard` 保持最新） |
| 数据库 | `/opt/ip777-stats/stats.db`（WAL，root 700；备份直接 `cp stats.db`） |
| 定时入库 | `/etc/cron.d/ip777-visits`：每 10 分钟 `ingest` 一次，日志 `/var/log/ip777-visits.log` |
| nginx 日志格式 | `/etc/nginx/conf.d/ip777-logformat.conf` 定义 `ip777`（combined + `"$host"`）；`sites-available/ip777.work` 的 443 主 server 内 `access_log /var/log/nginx/access.log ip777;`；改动前备份 `/root/ip777.work.conf.bak-20261220-visits` |
| 日志轮转 | 沿用系统 `/etc/logrotate.d/nginx`（每日 00:00，保留 14 天）；ingest 自动处理 `.1` 与 `.gz`，不会重复计 |

重建统计库：`rm -rf /opt/ip777-stats && mkdir -m 700 /opt/ip777-stats && python3 /opt/ip777-auto/visit_stats.py ingest`（会重读全部现存日志，并因 `done_files` 不重复）。
