# 自动续写规范（给定时任务 / 写稿人看的）

这个仓库是 ip777.work 的内容站「跨境网络笔记」。文章写在 `data/posts/*.json`，构建后同步到线上 `https://ip777.work/notes/`。服务器每天 **北京时间 09:05** 自动 `git fetch` 最新代码 → 构建 → 上线 → 把 sitemap 里新的 URL 推给百度 / IndexNow（Bing）。**写完 push 就完事，不用登录服务器，也不用改任何配置。**

## 什么时候该续写

1. 取北京时间今天日期（GMT+8）。
2. 扫 `data/posts/*.json`，取最大的 `date`，记为 `last_date`。
3. 如果 `last_date - 今天 >= 10 天`：排期充足，**什么都不做**，直接结束并回复一句「排期充足（最后一篇 last_date），本次不续写」。
4. 否则：续写 **8 篇**。第一篇的 `date` = `last_date + 2 天`，之后每隔 2 天一篇（隔天发布，和现有节奏一致）。即 8 篇覆盖从 last_date+2 到 last_date+16。

## 写一篇的字段

文件路径：`data/posts/<slug>.json`，UTF-8，`indent=2`。

| 字段 | 要求 |
|---|---|
| `slug` | 全小写英文/数字/连字符，全文唯一，3–8 个单词，能看出主题 |
| `title` | ≤ 32 个字符（含空格、英文），口语，不用极限词 |
| `description` | 60–160 字符；第一句说清解决什么问题，再说文章讲什么 |
| `category` | 只能是 `guide`（选型指南）、`scenario`（场景方案）、`ops`（运维排坑） |
| `tags` | 2–3 个中文标签 |
| `date` | `YYYY-MM-DD`，按上面排期规则 |
| `excerpt` | 一句话结论式摘要，20–40 字，放在列表卡片上 |
| `body` | Markdown 正文，纯文字 **≥ 600 字**（建议 650–900）。结构：`## 先给结论`（3 条要点）→ 3–5 个 `## 小标题` 段落 → `## 写在最后`（2–4 句收尾）。段落短，多用列表和加粗 |
| `faq` | 2–3 条 `{"q": "...", "a": "..."}`，回答 40–90 字，口语，不重复正文原句 |
| `related` | 1–2 个**已存在的 slug**（可以从 `data/posts/*.json` 里挑，包括这次新写的） |

模板（照这个结构）：

```json
{
  "slug": "example-topic",
  "title": "标题不超过 32 个字符",
  "description": "第一句点出读者的问题，再说明文章会讲哪几件事，长度 60 到 160 字。",
  "category": "ops",
  "tags": ["标签1", "标签2", "标签3"],
  "date": "2027-01-01",
  "excerpt": "一句话结论式摘要。",
  "body": "## 先给结论\n\n- 要点一\n- 要点二\n- 要点三\n\n## 小标题\n\n正文……\n\n## 写在最后\n\n收尾……",
  "faq": [
    {"q": "问题一？", "a": "回答一。"},
    {"q": "问题二？", "a": "回答二。"}
  ],
  "related": ["isp-residential-ip-vs-datacenter-ip"]
}
```

## 选题要求

- **先看已有的**：`ls data/posts/*.json`，读标题和 tags，**不能和已有文章同题或换皮重复**。已有主题覆盖：静态/动态、独享/共享、ISP 与机房、纯净度检测、亚马逊防关联、TikTok 小店多开、独立站、Facebook 广告户、浏览器指纹、DNS/WebRTC 泄漏、时区语言、排错思路、二审验证、IP 黑名单更换、Canvas/WebGL 指纹、亚马逊广告多开、Stripe/PayPal 收款、住宅 IP 计费、延迟掉线排查、手机真机配 IP、团队共用出口、Cloudflare 盾、新店 7 天清单、换 IP/换设备顺序。
- 可继续挖的方向（举例子，可换新的）：IP 更换与账号迁移、代理协议选型（SOCKS5 / HTTP / WireGuard 在店铺环境里怎么选）、多店铺订单与库存管理工具的账号隔离、Etsy/Shopee/Lazada 等平台的多账号环境、社媒矩阵的内容批量发布与环境拆分、指纹浏览器配置文件备份迁移、代理 IP 的地区与收货地址一致性、常见风险信号汇总、团队权限与环境审计、跨境电商大促前的环境检查。
- **红线（必须遵守）**：
  - 不写「最稳 / 100% / 包过 / 必过 / 绝对 / 最强」等极限词
  - 不出现「翻墙 / 科学上网 / 梯子 / 机场」等词；只讲跨境电商与账号环境
  - 不教具体绕过平台风控 / 伪造身份 / 批量注册的操作；可以写排查、选型、环境一致性、运营节奏
  - 不承诺收益或效果，不写价格数字（报价留给主站）
  - 不搬运、不堆关键词，每篇只解决一个具体问题
  - 正文是经验分享口吻，不写「本文由 AI 生成」之类的话
- 写作风格：结论先行、口语、能直接照做；跟已有文章一个味道（可以读两篇已发布的做参照）。

## 文章配图

- 每篇文章顶部**自动带一张 IP 检测结果示例图**（`assets/ip-check-sample.png`，由 `build.py` 的 `DEFAULT_COVER` 注入，模板里是 `{{COVER}}`），新文章不用在 JSON 里写图。
- 个别文章想换专属配图：在该篇 JSON 里加 `"image": "assets/xxx.png"`、可选 `"image_caption": "图注"`、`"image_alt": "替代文字"`；图片文件放 `assets/` 下，随 `docs/` 一起被构建。
- 正文中插图片用单独一行 Markdown：`![图注文字](assets/xxx.png)`，会渲染成带图注的 `<figure class="post-fig">`。
- 不要引用站外图片（会被盗链/加载慢），所有图都放仓库 `assets/`。

## 写完怎么验、怎么发

在仓库根目录（`ip777-pages/`）执行，Python 用这个路径：

```bash
PY=/c/Users/PC/.workbuddy/binaries/python/envs/default/Scripts/python.exe
$PY build.py --strict
```

- **必须退出码 0 且没有任何 `warn` / `fail` 输出**。常见要改的：标题超 32 字（warn）、description 不在 60–160（warn）、正文纯文字 < 300（warn，但我们的标准是 ≥ 600）、`related` 指向不存在的 slug（warn）、faq 缺 q/a（fail）、slug 重复（fail）、未知 category（fail）。
- 过了之后（`docs/` 会一并更新，包含尚未到日期的文章不会出现在线上）：

```bash
git add data/posts docs
git commit -m "content: 续写 8 篇（YYYY-MM-DD ~ YYYY-MM-DD）"
git -c http.sslBackend=openssl push origin main
```

- push 偶尔会因为 GitHub 网络抖动失败：最多重试 **6 次**，每次间隔 3 秒。成功后用 `git log -1 --oneline origin/main` 确认和本地 HEAD 一致。
- **不要** 改 `git remote`、不要动 `docs/` 以外其他既有文件（`build.py` 会更新 `docs/`，这是正常的）、不要登录服务器。
- 如果 build 或 push 实在过不去：不要留下半成品提交，把改动还原（`git reset --hard origin/main` 之前先确认新写的 json 可以保留在 `data/posts/`，或直接 `git restore --staged . && git checkout -- docs`），并在最终回复里写清楚卡在哪一步、报错是什么。

## 回复格式

简短就行：

- 本次新写了几篇、标题列表、排期范围（第一篇 ~ 最后一篇）
- `build.py --strict` 是否通过
- push 是否成功（最新 commit hash）
- 若未到续写线，说明排期充足与最后一篇日期。
