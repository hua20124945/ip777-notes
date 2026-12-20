# ip777-pages

基于 GitHub Pages 的静态内容站批量发布项目：**一篇内容一个 JSON，跑一条命令生成整站**，自带目录、分类、内链、SEO、引流入口和合规提示。

配套站点：**IP777 跨境网络笔记**（当前配置 `https://pages.ip777.work`），内容服务于主站 `ip777.work` 的咨询转化。

---

## 一、项目结构

```
ip777-pages/
├── build.py                    # 生成器（纯标准库，零依赖，≈700 行）
├── publish.py                  # 一键发布到 GitHub Pages（建仓库→改配置→构建→push→开 Pages）
├── deploy_notes.py             # ★ 手动发布：构建 → 上传到 189.24.64.225:/var/www/ip777.work/notes/
├── autopublish.py              # ★ 服务器端自动发布（cron 用）：构建 → rsync → IndexNow/百度新 URL 推送
├── PLAN.md                     # 发布规划：账号数 / 频率 / 排期 / 选题池 / 红线
├── .gitignore                  # 忽略 outputs/、*.bak 等
├── data/
│   ├── site.json               # 站点配置：域名、品牌、分类、联系方式、CTA/UTM
│   └── posts/                  # 内容源：一篇文章一个 JSON（也支持一个文件放数组）
│       ├── static-vs-dynamic-residential-ip.json      # 已发布 12-08
│       ├── tiktok-shop-multi-account-ip.json          # 已发布 12-10
│       ├── amazon-multi-store-anti-association.json   # 已发布 12-12
│       ├── residential-ip-purity-check.json           # 已发布 12-14
│       ├── browser-fingerprint-pitfalls.json          # 已发布 12-16
│       ├── diagnose-ip-or-environment.json            # 已发布 12-18
│       ├── isp-residential-ip-vs-datacenter-ip.json   # 排期 12-20
│       ├── dedicated-vs-shared-residential-ip.json    # 排期 12-22
│       ├── facebook-ads-multi-account-ip.json         # 排期 12-24
│       ├── shopify-independent-store-ip.json          # 排期 12-26
│       ├── dns-webrtc-leak-check.json                 # 排期 12-28
│       └── ip-timezone-language-mismatch.json         # 排期 12-30
├── templates/                  # 统一页面模板（{{TOKEN}} 占位）
│   ├── base.html               # 全站骨架：head/SEO/导航/页脚/悬浮条
│   ├── home.html               # 首页：hero + 分类 chips + 全部文章
│   ├── post.html               # 文章页：面包屑/正文/FAQ/相关阅读/上下篇
│   ├── category.html           # 分类聚合页
│   ├── 404.html                # 404
│   └── _contact.html           # 引流联系卡（二维码 + 一键复制 + CTA）
├── assets/                     # 静态资源（构建时整体复制进 docs/assets）
│   ├── style.css
│   ├── site.js                 # 复制微信号/QQ + toast，无依赖
│   └── wechat-qr.png
├── docs/                       # ★ 构建产物 = GitHub Pages 发布目录（直接提交它）
│   ├── index.html
│   ├── 404.html
│   ├── CNAME                   # 自定义域名（site.json 里 cname 非空时生成）
│   ├── .nojekyll               # 跳过 Jekyll 处理
│   ├── robots.txt / sitemap.xml / feed.xml
│   ├── assets/                 # style.css / site.js / wechat-qr.png
│   ├── c/<分类>/index.html
│   └── p/<slug>/index.html
└── .github/workflows/pages.yml # 可选：Actions 自动构建并部署（默认方案用不到）
```

**URL 规则**（目录式，利于 SEO 和后期迁移）：

| 页面 | 地址 |
|---|---|
| 首页 | `/` |
| 分类 | `/c/<分类slug>/` |
| 文章 | `/p/<文章slug>/` |
| 资源 | `/assets/...` |
| 订阅 | `/feed.xml` |
| 站点地图 | `/sitemap.xml` |

---

## 二、核心功能清单

| # | 功能 | 实现位置 | 说明 |
|---|---|---|---|
| 1 | 数据驱动批量生成 | `build.py` | 遍历 `data/posts/*.json`，一篇出「文章页 + 进首页 + 进分类页 + 进 sitemap + 进 feed」，新增内容只动 JSON |
| 2 | 统一页面模板 | `templates/base.html` + 各页模板 | 改一处全站生效；模板变量缺失会直接报错，不会静默产出坏页面 |
| 3 | 极简 Markdown | `md_to_html()` | 支持 `##/###`、`-`/`1.` 列表、`>` 引用、`**粗体**`、`` `代码` ``、`[文字](链接)`，不用装 Markdown 库 |
| 4 | 自动目录与内链 | `Site` 类 | 首页全部文章、分类聚合页、面包屑、**同分类上下篇**、**相关阅读（按共同标签 + 同分类打分取前 3，可被 `related` 字段覆盖）** |
| 5 | 基础 SEO | `Site.page()` | `title / description / canonical / robots / OG / twitter:card`、`lang=zh-CN` |
| 6 | 结构化数据 | `jsonld()` | 首页 `WebSite + Organization`；文章页 `Article + BreadcrumbList + FAQPage`；分类页 `CollectionPage`，全部走 `@graph` |
| 7 | 站点地图与抓取 | `sitemap()/feed()/robots.txt` | sitemap 带 `lastmod` 与优先级；RSS 2.0 取最新 20 篇；robots 声明 sitemap 地址 |
| 8 | 404 兜底 | `templates/404.html` | GitHub Pages 自动接管，`noindex,follow` |
| 9 | 引流入口 | `templates/_contact.html` | 顶部「免费咨询」→ 页内 `#contact`；文末深色联系卡（微信/QQ 一键复制 + 二维码 + 主站 CTA）；窄屏底部固定悬浮条 |
| 10 | 转化埋点 | `Site.cta_url()` | 主站链接自动拼 `utm_source/medium/campaign/content=<slug>`，能看出哪篇文章带来的咨询 |
| 11 | 质量校验 | `validate()` | 必填字段、重复 slug、未知分类、日期格式、标题超长、description 不在 60–160 字、正文 <300 字（薄内容）、related 指向不存在 |
| 12 | 死链检查 | `verify_links()` | 扫产物里所有站内 `href`，目标不存在直接判错误、构建失败 |
| 13 | 草稿机制 | `--new` + `draft: true` | 新建草稿默认不进站、不参与校验；写完把 `draft` 改成 `false` 再发 |
| 14 | 增量清理 | `prune()` | 删掉的 JSON 对应页面会被自动清理，不留孤儿页 |
| 15 | 双部署模式 | `data/site.json` | `base:""` 走自定义域名 / 根路径；`base:"/仓库名"` 走 `用户名.github.io/仓库名/` |

### 内容 JSON 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `slug` | ✓ | 英文小写+连字符，决定 URL：`/p/<slug>/` |
| `title` | ✓ | 建议 ≤32 字 |
| `description` | ✓ | 60–160 字，用于 meta description 和卡片摘要 |
| `category` | ✓ | 必须是 `site.json` 里的分类 slug（`guide` / `scenario` / `ops`） |
| `date` | ✓ | `YYYY-MM-DD`，首页和 feed 按它倒序 |
| `body` | ✓ | Markdown 子集 |
| `updated` | | 有就显示「更新于」，并写入 sitemap `lastmod` |
| `tags` | | 数组，用于相关阅读打分和 `keywords` |
| `excerpt` | | 卡片摘要，不写就用 `description` |
| `faq` | | `[{"q":"问题","a":"回答"}]`，同时渲染折叠块 + FAQPage 结构化数据 |
| `related` | | 指定相关文章 slug 数组，优先级高于自动计算 |
| `draft` | | `true` 时跳过构建 |

### 站点配置（`data/site.json`）关键项

| 键 | 说明 |
|---|---|
| `url` + `base` | `url` 是站点根（不带路径），`base` 是子路径前缀，两者决定 canonical / sitemap / 站内链接 |
| `cname` | 非空会在 `docs/` 生成 `CNAME`；用项目页时留空 |
| `categories` | 分类列表（slug / name / intro），决定导航和 `/c/<slug>/` |
| `contact` | 微信、QQ、服务时间，全站统一替换 |
| `cta` | 主站地址 + UTM 参数 + 按钮文案 |
| `disclaimer` | 页脚合规声明 |

---

## 三、本地使用

```bash
cd ip777-pages

# 1. 新建草稿（生成 data/posts/<slug>.json，默认 draft=true 不进站）
python build.py --new "标题写这里" --slug my-article --category guide

# 2. 写完内容，把 draft 改成 false，然后构建
python build.py            # 输出到 docs/，打印警告/错误
python build.py --strict   # 有警告也返回非 0，CI 用

# 3. 本地预览（docs 里有绝对路径，必须通过 HTTP 打开，不能双击文件）
cd docs && python -m http.server 8899
# 浏览器访问 http://127.0.0.1:8899/
```

> 建议每篇文章写完都看一遍 `python build.py` 的警告：标题超长、description 太短、正文太薄都会提示。

**排期上线**：文章 `date` 晚于今天的默认不构建（自动跳过并在终端提示），不用手工改日期。

```bash
python build.py --all                  # 忽略排期，本地预览全部（含未到期文章）
python build.py --today 2026-12-30     # 以指定日期为基准构建
```

### 当前实际发布方式（2026-12-19 起）

`pages.ip777.work`（GitHub Pages 自定义域）在国内实测被 SNI 阻断（TLS 握手中断，换 GitHub 的 4 个 IP 都一样；换 SNI 成 `hua20124945.github.io` 能通，从香港机访问则 200），所以主访问入口改为 **`https://ip777.work/notes/`**——挂在已有的香港机 `189.24.64.225` 上，目录 `/var/www/ip777.work/notes/`，nginx 已加 `location /notes/`。

`data/site.json` 现在是：

```json
"url": "https://ip777.work",
"base": "/notes",
"cname": ""
```

发布就一条命令（构建 + 上传 + 清理旧文件）：

```bash
python deploy_notes.py            # build --strict → sftp 到 /var/www/ip777.work/notes/
python deploy_notes.py --no-build # 只上传现有 docs/
```

到期文章的上线：到日期后跑一次 `python deploy_notes.py` 即可（`build` 按当天过滤排期）。

**全自动（2026-12-20 起）**：`189.24.64.225` 上已装好每日 cron（UTC 01:05 = 北京 09:05），执行 `/opt/ip777-auto-state/run.sh`：`git fetch + reset` 到仓库最新 → `python3 autopublish.py`（`build.py --strict` → `rsync` 到 `/var/www/ip777.work/notes/` → 把 sitemap 里**新增**的 URL 推给 IndexNow = Bing/Yandex，配置了百度 token 就一起推 → 提交记录存 `/opt/ip777-auto-state/state.json`）。日志 `/var/log/ip777-auto.log`。以后只要 `git push` 到 `main`，到期文章第二天早上自动上线并自动提交搜索引擎，不用开这台电脑。

- 手动立即生效：`python deploy_notes.py`（本地构建上传）；下一次 cron 会把新 URL 补推给 IndexNow
- 百度 API 推送：百度站长验证站点后，把 token 写进 `/opt/ip777-auto-state/baidu_token.txt` 即可自动生效（没有该文件就跳过）
- 服务器端手动诊断：`cd /opt/ip777-auto && python3 autopublish.py --dry-run`

GitHub 仓库 `hua20124945/ip777-pages` 继续作为源码/发布源，`git push` 是自动发布的前提；**GitHub Pages 已关闭**，Cloudflare 里 `pages` 的 CNAME 可删。

---

## 四、部署到 GitHub Pages（历史方案）

> 2026-12-19 起 GitHub Pages 已关闭、国内直连 `pages.ip777.work` 不通，主站改由 `deploy_notes.py` 发布到 `ip777.work/notes/`（见第三节）。下面是原 GitHub Pages 部署方法，备查/换域名时用。

### 方案 A：`docs/` 直出（推荐，最稳）

不依赖 Actions、不占 Actions 配额，推送即上线。

1. 在 GitHub 新建仓库（如 `ip777-pages`），把本目录所有文件推上去（`docs/` 一起提交）。
2. 仓库 **Settings → Pages → Build and deployment**：
   - Source 选 **Deploy from a branch**
   - Branch 选 `main`，目录选 **`/docs`**，Save。
3. 等 1–2 分钟，访问 `https://<用户名>.github.io/<仓库名>/`。

> 用项目页地址时，务必先把 `data/site.json` 改成：
> ```json
> "url": "https://<用户名>.github.io",
> "base": "/<仓库名>",
> "cname": ""
> ```
> 然后重新 `python build.py` 再推。否则站内链接和 canonical 会指向错误地址。

### 方案 B：绑定自定义域名（当前配置）

`data/site.json` 现在是 `url: https://pages.ip777.work`、`base: ""`、`cname: pages.ip777.work`，对应操作：

1. 域名解析：`ip777.work` 的 NS 实测是 `ns1/ns2.julydns.com`（聚名，不在 Cloudflare），到聚名域名控制台的 DNS 里加一条 `CNAME`：主机记录 `pages`，记录值 `<用户名>.github.io`。（2026-12-19 实测 `pages.ip777.work` 尚无解析。）
   - 记录生效后 GitHub 会自动签 Let's Encrypt 证书（Settings → Pages 出现绿色 ✔），再勾 Enforce HTTPS。
   - 若之后把 DNS 托管切到 Cloudflare：先保持灰云（DNS only）签证书再考虑橙云，橙云时 SSL/TLS 模式设 Full，否则容易循环重定向。
2. 仓库 Settings → Pages → Custom domain 填 `pages.ip777.work` → Save → 勾 **Enforce HTTPS**。
3. 之后每次改完内容：`python build.py && git add docs && git commit && git push`。

### 方案 C：Actions 自动构建（可选）

`.github/workflows/pages.yml` 已写好：push 到 `main` → `python build.py --strict` → 部署 `docs/`。

用法：Settings → Pages → Source 改成 **GitHub Actions**。
注意方案 A / C 二选一，不要同时开；用 C 时建议不把 `docs/` 提交进仓库（`.gitignore` 加 `docs/`），避免产物和构建结果打架。

### 发布检查清单

- [ ] `python build.py --strict` 无警告无错误
- [ ] 本地 `http.server` 打开首页、随便一篇、一个分类、404 都正常；点一次「复制」按钮能看到 toast
- [ ] `docs/CNAME` 内容与 `site.json` 的 `cname` 一致
- [ ] Pages 设置里显示 Enforce HTTPS 已勾选
- [ ] 提交后到 `https://<域名>/sitemap.xml` 确认能打开，再提交到 Google Search Console / Bing Webmaster

---

## 五、引流设计与数据

| 入口 | 位置 | 行为 |
|---|---|---|
| 顶部「免费咨询」 | 每页 header | 跳到页内 `#contact` |
| 文末联系卡 | 每页底部 | 二维码 + 微信 `ip110kj` / QQ `3476179` 一键复制 + 主站按钮 |
| 主站按钮 | 联系卡 | `https://ip777.work/?utm_source=pages&utm_medium=article_cta&utm_campaign=ip777&utm_content=<slug>` |
| 相关阅读 / 上下篇 | 文章页 | 提高站内停留和二次阅读 |
| 窄屏悬浮条 | ≤640px | 固定在底部，点「咨询顾问」直达联系卡 |
| RSS | `/feed.xml` | 给抓取和聚合器用 |

主站侧只要看 `utm_content`，就知道哪篇文章真正带来了咨询，后续可以往那个方向加内容。

**改联系方式**：只改 `data/site.json` 的 `contact`，全站联系卡、页脚、二维码 alt 一起变；换二维码直接替换 `assets/wechat-qr.png`（建议 440×440 左右、纯二维码图）。

---

## 六、合规注意事项（发布前必读）

1. **GitHub Pages 的定位**：GitHub 的条款里写明 Pages 不是给你当商业网站/电商用的。本项目只把 Pages 当**内容页和引流入口**，不放下单、收款、会员登录这些交易环节——交易留在自建的 `ip777.work`。这样用最不容易被投诉或封。
2. **别做"门页"和批量低质**：Google 垃圾内容政策明确打击 doorway pages（为搜索引擎批量生成、内容雷同的页面）。所以模板虽然能一天生成一百篇，但内容必须**一篇解决一个真问题**；同一主题不要拆成十几篇近似页，宁可合并成一篇讲透。
3. **不搬运**：不要直接复制同行文章或 AI 批量洗稿。轻则不被收录，重则整个站被降权，连累主站。
4. **不堆关键词**：`title` 里别反复堆"住宅IP/静态IP/动态IP"；正文自然出现即可，密度过高会被判作弊。
5. **不碰广告法极限词**：不写"最稳""第一""100% 不封""包过""稳赚"这类词，不承诺收益、不承诺"绝对不被关联"。本模板示例文里的措辞都刻意留了余地（"可能""多半""建议"），照这个基调写。
6. **不写敏感表述**：业务定位是跨境网络与账号环境，内容里不出现"翻墙""科学上网"这类说法，也不教绕过境内监管；只讲跨境店铺、海外平台运营场景。
7. **不滥用他人标识**：不冒充亚马逊/TikTok 官方，不用未授权商标 logo（示例文只用文字提及平台名）。
8. **不收集个人信息**：本模板不接表单、不埋第三方统计，只放微信二维码和可复制的公开号码，不涉及 Cookie 同意弹窗问题。以后要加表单/分析，记得同步加隐私说明。
9. **内容真实性**：不编造"实测数据""客户案例"。要放数据就注明来源和时间；没测过就不写。
10. **第三方脚本**：如接统计，别直接塞 Google Analytics/国外 CDN——境内访问会拖慢甚至打不开；本项目所有资源都自托管，也是出于这个考虑。

---

## 七、已知边界与建议

- **访问速度**：`*.github.io` 在境内访问不稳定，所以默认配了自定义域名。想更快就把 `docs/` 整个 rsync 到自己的香港机器或接国内可用的 CDN；产物是纯静态，换宿主零成本。
- **没有服务端能力**：不建站内搜索和评论。文章多了想加搜索，纯前端加一个 JSON 索引即可，不用改部署方式。
- **没有后台**：改内容就是改 JSON + 推送。这是刻意设计——少一层系统少一个会被打的地方。
- **没有自动内链推荐**：相关阅读是按标签/分类打分的固定逻辑，要更准就手动填 `related`。
