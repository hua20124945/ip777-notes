# IP777 Notes · 跨境网络笔记

**Zero-dependency Python static site generator + residential IP & cross-border e-commerce notes: one JSON file per article renders a full SEO site (categories, posts, sitemap, RSS, JSON-LD, internal links), with content validation, scheduled publishing, IndexNow / Baidu URL push, a single-file landing page and a hand-written SVG analytics dashboard.** Python 3.9+ · 0 third-party dependencies · MIT · Live: <https://ip777.work/notes/>

**一个零依赖的 Python 静态内容站生成器，外加一套持续更新的住宅 IP / 多账号环境实战笔记、一个单文件主站落地页和一个访问统计看板。**

一篇文章 = 一个 JSON 文件，跑一条命令生成整站：首页、分类页、文章页、sitemap、RSS、404、内链、结构化数据、默认配图。自带文章校验、按日期排期发布、每日定时上线、搜索引擎自动推送（IndexNow / 百度 API）和基于 nginx 日志的访问统计与可视化看板。

**在线站点**：<https://ip777.work/notes/> · **License**：[MIT](LICENSE)（代码）· **Python** 3.9+ · **第三方依赖** 0

![IP777 跨境网络笔记首页](screenshot.png)

---

## 一、这是什么

仓库里有四样东西，可以分开用：

| 部分 | 位置 | 说明 |
|---|---|---|
| 静态站点生成器 | `build.py` `templates/` `assets/` | 纯标准库，无第三方包；输入 `data/`，输出 `docs/` |
| 原创内容 | `data/posts/*.json` | 住宅 IP、跨境电商多账号、指纹浏览器、防关联方向，每篇含正文 / FAQ / 标签 / 内链 / 配图 |
| 主站落地页 | `landing/` | `https://ip777.work` 首页源码：单文件 HTML + 二维码 + robots / sitemap + 脱敏 nginx 配置示例 |
| 访问统计看板 | `dashboard/` | 手写 SVG 的单文件看板：KPI / 趋势 / 构成 / 链接明细 / 详情抽屉；`build.py` 注入数据，`sample-data.json` 示例数据 |

站点本身是**自托管**的：`docs/` 通过 rsync 同步到自己的服务器 `https://ip777.work/notes/`（GitHub 只做源码仓库与内容源，GitHub Pages 可选但默认关闭）。

## 二、特性

- **单文件生成器**：`python build.py` 一次产出全部页面，无 Node、无框架、无 CDN 依赖
- **内容即数据**：一篇一个 JSON，支持 `draft` 草稿与 `date` 未来日期，自动按"今天"过滤排期
- **严格校验 `--strict`**：必填字段、slug 唯一、分类合法、日期格式、标题/描述长度、正文字数、`related` 指向、FAQ 完整性、全站死链检查——不合格直接退出码非 0
- **SEO 就绪**：每页独立 title / description / canonical / OG / Twitter Card、JSON-LD（Article / BreadcrumbList / FAQPage / WebSite）、`sitemap.xml`、`feed.xml`、`robots.txt`、语义化 HTML
- **内链自动化**：相关阅读、上下篇、分类聚合、面包屑、带 UTM 的联系卡 CTA
- **文章默认配图**：每篇文章页自动带一张 IP 检测示例图，也支持单篇 `image` 覆盖和正文 `![图注](assets/x.png)` 插图
- **定时发布与推送**：服务器每日 cron 拉代码 → 构建 → 同步 → 只把 sitemap 里**新增**的 URL 推给 IndexNow（Bing / Yandex）与百度普通收录 API，状态持久化、不重复推
- **访问统计**：`visit_stats.py` 解析 nginx 日志 → SQLite → 有效 / 重复 / 爬虫 / 异常四类判定 → Markdown 报表
- **可视化看板**：`dashboard/` 零依赖单文件看板（手写 SVG 图表 + 详情抽屉 + 响应式），`python build.py` 把统计 JSON 注入模板即可；带示例数据与预览图
- **落地页模板**：`landing/index.html` 单文件首页（内联 CSS / JS / 图标，无外部依赖）+ `nginx.conf.example`，可直接改成自己的业务落地页
- **占位即配置**：站点名、描述、分类、联系方式、微信二维码、统计条全在 `data/site.json` 与 `assets/`，改完重构建即可复用给别的站

## 三、目录结构

```
ip777-notes/
├── build.py                 # 生成器：加载 → 校验 → 渲染 → 死链检查（--strict / --new / --today / --all）
├── templates/               # 页面模板（{{TOKEN}} 占位）
│   ├── base.html            # 骨架：head / SEO / JSON-LD / 导航 / 页脚 / 悬浮联系条
│   ├── home.html            # 首页：hero + 分类 + 全部文章
│   ├── post.html            # 文章页：面包屑 / 配图 / 正文 / FAQ / 相关阅读 / 上下篇
│   ├── category.html        # 分类聚合页
│   ├── 404.html             # 404
│   └── _contact.html        # 联系卡：微信二维码 + 一键复制 + CTA
├── assets/                  # style.css / site.js / 二维码 / 配图
├── data/
│   ├── site.json            # 站点配置：域名、base 路径、品牌、分类、联系方式、CTA/UTM
│   └── posts/*.json         # 内容源（24 篇）
├── docs/                    # 构建产物（可直接静态托管）
├── deploy_notes.py          # 构建 + SFTP 上传到自建服务器（凭据走环境变量或 .ssh_pass）
├── autopublish.py           # 服务器端自动发布：构建 → rsync → IndexNow / 百度增量推送
├── visit_stats.py           # nginx 日志 → SQLite → 访问统计报表
├── stats.py                 # 发布进度 / 推送状态 / 收录入口统计
├── publish.py               # 可选：一键建仓库并推 GitHub Pages
├── landing/                 # 主站落地页：index.html / robots.txt / sitemap.xml / 二维码 / nginx.conf.example
├── dashboard/               # 访问统计看板：template.html / build.py / refresh.py / sample-data.json / 示例预览图
├── PLAN.md                  # 内容发布规划（频率、账号数、选题池、红线）
├── WRITING.md               # 写作规范（字段、字数、红线、配图规则）
└── VISIT_STATS.md           # 访问统计设计（数据结构、判定口径、展示）
```

**URL 规则**（目录式，利于 SEO 和后期迁移）：首页 `/`、分类 `/c/<分类slug>/`、文章 `/p/<文章slug>/`、订阅 `/feed.xml`、站点地图 `/sitemap.xml`。整站挂在 `base` 路径下时统一带前缀，例如 `https://ip777.work/notes/p/<slug>/`。

## 四、快速开始

```bash
git clone https://github.com/hua20124945/ip777-notes.git
cd ip777-notes

python build.py --strict             # 生成 docs/，有警告直接失败
python -m http.server 8080 -d docs   # 本地预览：http://localhost:8080/notes/
```

> 站点配置了 `base: "/notes"`，所以本地预览路径带 `/notes/`。想部署在根路径，把 `data/site.json` 里的 `"base"` 改成 `""` 再构建。

## 五、写一篇新文章

在 `data/posts/` 新建 `<slug>.json`，或让生成器生成骨架：

```bash
python build.py --new "文章标题" --slug my-new-post --category guide
```

```json
{
  "slug": "my-new-post",
  "title": "不超过 32 字的标题",
  "description": "60–160 字摘要，会写进 meta description",
  "category": "guide",
  "tags": ["住宅IP", "选型"],
  "date": "2027-01-25",
  "excerpt": "首页卡片上的一句话",
  "body": "## 先给结论\n\n- 要点一\n\n![图注](assets/xxx.png)\n\n## 正文……\n\n## 写在最后",
  "faq": [{ "q": "问题", "a": "回答" }],
  "related": ["已有文章的 slug"]
}
```

- `date` 晚于今天 = 排期稿：留在仓库但不会出现在 `docs/`，到日期由每日任务自动上线
- `"draft": true` = 草稿：连校验都跳过，只留在内容源里
- 可选字段：`updated`（更新日期）、`image` / `image_alt` / `image_caption`（覆盖默认配图）
- 正文是轻量 Markdown：`##` / `###` 标题、`-` / `1.` 列表、`**加粗**`、`[链接](url)`、代码块、引用、单行 `![图注](assets/x.png)` 插图
- FAQ 会同时渲染成折叠块与 FAQPage 结构化数据；`related` 不填时按共同标签 + 同分类自动打分取前 3
- 完整写作红线与排版要求见 [`WRITING.md`](WRITING.md)，选题与节奏见 [`PLAN.md`](PLAN.md)

## 六、构建与校验

| 命令 | 作用 |
|---|---|
| `python build.py` | 按今天日期过滤排期并生成 `docs/` |
| `python build.py --strict` | 警告也报错（CI / 发布前必跑） |
| `python build.py --all` | 忽略排期，把未来日期的文章也一起生成（本地看全稿） |
| `python build.py --today 2027-01-01` | 以指定日期模拟排期 |
| `python build.py --new "标题" --slug xxx --category ops` | 新建文章 JSON |

`--strict` 会拦下：缺必填字段、slug 重复、未知分类、日期格式错、FAQ 缺项、站内死链；会警告：标题超 32 字、description 不在 60–160 字、正文不足 300 字、`related` 指向不存在的文章。删掉的 JSON 对应页面会自动清理，不留孤儿页。

## 七、部署与搜索引擎收录

**当前线上走自托管**（`https://ip777.work/notes/`，web 目录 `/var/www/ip777.work/notes/`）：

1. 服务器每日 09:05（CST）cron 执行 `autopublish.py`：`git fetch + reset` → `build.py --strict` → `rsync` 同步到 web 目录
2. 对比 `docs/sitemap.xml` 与本地状态文件 `state.json`，只把**新增 URL** 推给：
   - IndexNow（Bing / Yandex）—— key 文件放站点根目录即可
   - 百度普通收录 API —— token 放服务器本地文件（`baidu_token.txt`，600 权限，不写进代码）
3. 每天有发布额度（新站百度约 10 条 / 天），超出部分顺延到第二天自动补推

手动发布：`python deploy_notes.py`（SFTP 上传整站并清理孤儿文件）。凭据通过环境变量 `IP777_HOST` / `IP777_USER` / `IP777_SSH_PASS` 传入，或在仓库根目录放一行密码的 `.ssh_pass`（已 gitignore，**不要提交**）。

想用 GitHub Pages 也行：`python publish.py --user <用户名> --token <PAT>`，产物 `docs/` 已备好，`CNAME` 按 `site.json` 的 `cname` 生成。注意部分国内网络访问 `*.github.io` 的 TLS 握手不稳，主入口建议仍放自有服务器。部署到 GitHub Pages 时需把 `data/site.json` 的 `url` / `base` 改成 Pages 地址并重新构建，否则 canonical 和站内链接会指错。

## 八、访问统计

```bash
# nginx 日志增量入库（每 10 分钟一次 cron）
python visit_stats.py ingest --db /opt/ip777-stats/stats.db

# 全部链接总览 + 排行
python visit_stats.py report --db /opt/ip777-stats/stats.db

# 单个链接（path / slug / 完整 URL 均可）
python visit_stats.py report --db /opt/ip777-stats/stats.db --link my-new-post
```

判定按顺序命中：非 GET / 非本站 Host / 非白名单路径忽略 → 4xx/5xx、本机 IP、空 UA 记异常 → 爬虫网段与 UA 记爬虫 → 同 IP 60 秒内 ≥30 条记异常（防刷）→ 同访客 30 分钟内已有一条有效访问记重复 → 其余记有效。访客只存 IP+UA 的哈希，不存明文 IP；日界按北京时间。完整设计见 [`VISIT_STATS.md`](VISIT_STATS.md)。

### 可视化看板

```bash
cd dashboard
python build.py                        # 示例数据 → dashboard.html，直接双击打开
python build.py stats-data.json        # 用真实导出数据
IP777_HOST=203.0.113.10 IP777_SSH_PASS=*** python refresh.py -o dashboard.html   # SSH 拉实时库并重建（需 paramiko）
```

看板是单文件 HTML：KPI 卡片、每日趋势堆叠柱状图、判定构成环形图、链接明细表，点柱子 / 扇区 / 行会拉出详情抽屉；数据内嵌在 `<script id="stats-data">` 里，不依赖图表库和外部资源。品牌名、标题、logo 都从数据的 `site`、`logo` 读取，换站不用改模板。线上实例加了 HTTP Basic 鉴权并屏蔽搜索引擎收录（`/stats/`），数据 JSON 结构与部署细节见 [`dashboard/README.md`](dashboard/README.md)。

![访问统计看板（示例数据）](dashboard/dashboard-sample.png)

## 九、主站落地页

`landing/` 是 `https://ip777.work` 首页的源码：一个 `index.html` 装下全部样式、脚本、SVG 图标，只额外引用一张微信二维码，不接第三方统计、不依赖外部 CDN。配套的 `landing/nginx.conf.example` 是脱敏后的 nginx 配置（80 跳 HTTPS、443 证书、gzip、缓存、裸 IP server），域名和 IP 已替换为示例值，改成自己的即可用。详见 [`landing/README.md`](landing/README.md)。

## 十、关键词与适用场景

- **想要一个轻量静态博客 / 内容站**：不用 Hexo / Hugo / Next，纯 Python 标准库，拷走 `build.py` + `templates/` 就能用
- **做 SEO 内容矩阵**：每篇独立 URL、独立 meta、FAQ 结构化数据、sitemap + RSS、死链检查、按日期排期
- **想要一个能直接打开的访问统计看板**：纯前端单文件、手写 SVG、无图表库，喂一份 JSON 就能用
- **需要一个无依赖的服务落地页**：单文件 HTML + nginx 示例配置
- **跨境 / 住宅 IP / 多账号运营方向的内容参考**：24 篇原创笔记，覆盖选型、场景、运维排坑
- 关键词：`static site generator` `python ssg` `zero dependency` `seo` `sitemap` `rss` `indexnow` `baidu seo` `residential ip` `住宅IP` `跨境电商` `多账号防关联` `指纹浏览器` `亚马逊` `TikTok Shop` `独立站` `nginx log analytics` `访问统计看板` `landing page`

## 十一、合规与边界

内容只讲跨境店铺和海外平台运营场景，不涉及境内监管相关表述；不写广告法极限词、不承诺收益、不教绕过平台风控或伪造身份；不搬运、不堆关键词。项目不接表单、不埋第三方统计，所有资源自托管，不依赖国外 CDN。

## 十二、许可

- 代码（`build.py`、各 `*.py`、`templates/`、`assets/*.css|js`、`landing/index.html` 与 `nginx.conf.example`、`dashboard/` 模板与脚本）—— [MIT](LICENSE)
- 文章内容（`data/posts/`、`docs/p/`）—— CC BY-NC-SA 4.0，转载请注明出处 `ip777.work`，禁止商用
- 文中涉及的平台名称与操作均属经验分享，不构成任何收益或效果承诺

## English

**IP777 Notes** bundles a zero-dependency Python static site generator with a growing set of Chinese-language field notes on residential IPs, multi-account isolation and cross-border e-commerce operations.

- One JSON file per article → `python build.py` renders the whole site (`docs/`): home, categories, posts, sitemap, RSS, 404, JSON-LD, internal links
- `--strict` validation: required fields, unique slugs, categories, dates, title / description length, body length, broken internal links
- Drafts and scheduled posts (`draft`, future `date`), automatic daily publish via cron, incremental URL submission to IndexNow and Baidu's indexing API
- Built-in nginx log analytics: `visit_stats.py` classifies traffic into valid / duplicate / bot / abnormal and outputs Markdown reports
- `dashboard/`: a zero-dependency single-file analytics dashboard (hand-written SVG charts, drill-down drawer, responsive) fed by a plain JSON export, with sample data and preview
- `landing/`: the single-file landing page powering the main site, plus a sanitized `nginx.conf.example`
- Live demo: <https://ip777.work/notes/> · Code under MIT, articles under CC BY-NC-SA 4.0
