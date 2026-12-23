# 链接访问统计看板

一个**单文件 HTML 看板**：KPI 卡片、每日趋势堆叠柱状图、判定构成环形图、链接明细表、点击任意数据查看详情抽屉。不依赖任何图表库 / 框架，图表是手写 SVG，数据直接内嵌在页面里，打开即用，可离线。

> 线上实例（带 Basic 鉴权）：<https://ip777.work/stats/>，数据来自 `visit_stats.py` 入库的 nginx 访问日志。

![示例数据下的看板效果](dashboard-sample.png)

## 文件

| 文件 | 说明 |
|---|---|
| `template.html` | 看板模板，`__DATA__` 是数据占位符；品牌名 / 标题 / logo 从数据的 `site`、`logo` 读取，换站不用改模板 |
| `build.py` | 把统计 JSON 注入模板，生成单文件 HTML（**纯标准库**，无第三方依赖） |
| `sample-data.json` | 示例数据（虚构站点 `demo.example.com`、14 天、6 条链接），用来演示和测试 |
| `refresh.py` | 通过 SSH 从服务器拉 SQLite 实时导出数据并重建看板（**可选**，需要 `paramiko`） |
| `dashboard-sample.png` | 用示例数据渲染出的预览图 |

## 三步跑起来

```bash
# 1. 看示例效果（不连服务器）
python build.py
#    → dashboard.html（默认读 sample-data.json，输出同目录）

# 2. 用你自己的数据
python build.py stats-data.json -o my-dashboard.html

# 3. 连服务器拉实时数据（可选）
export IP777_HOST=203.0.113.10  IP777_SSH_PASS=你的密码
python refresh.py --site my.site --logo my --db /opt/ip777-stats/stats.db -o dashboard.html
```

`build.py` 的参数：`data`（默认 `sample-data.json`）、`-o/--out`（默认 `dashboard.html`）、`-t/--template`（默认同目录 `template.html`）。

## 数据从哪来

数据由仓库根目录的 `visit_stats.py` 生成（表结构、判定口径见 [`../VISIT_STATS.md`](../VISIT_STATS.md)）：

```bash
python visit_stats.py ingest --db /opt/ip777-stats/stats.db   # nginx 日志 → SQLite，cron 每 10 分钟
```

`refresh.py` 在服务器上执行的导出逻辑：读 `links` / `visits` 两张表 → 按北京时间取近 14 天 → 每条链接汇总 `today` / `d7` / `total` 的 `valid` / `repeat` / `bot` / `abnormal` 计数与最近 12 条明细 → 输出 JSON。访问者只保留 `ip_hash` 前 6 位，**不导出明文 IP**。

## 数据 JSON 结构

```jsonc
{
  "site": "demo.example.com",          // 站点域名：标题、品牌名、详情链接 ORIGIN
  "logo": "DE",                        // 左上角 logo 文字（可选）
  "generatedAt": "2026-12-23 19:30",   // 数据生成时间（北京时间）
  "today": "2026-12-23",
  "days": ["2026-12-10", "... 共 14 天"],
  "summary": {                         // 三档汇总：今日 / 近 7 天 / 累计
    "today": { "valid": 0, "repeat": 0, "bot": 0, "abnormal": 0, "total": 0, "visitors": 0 },
    "d7":    { /* ... */ },
    "total": { /* ... */ }
  },
  "trend": { "2026-12-10": { "valid": 0, "repeat": 0, "bot": 0, "abnormal": 0 } },
  "links": [{
    "path": "/blog/p/demo-article-1/", // 唯一标识
    "title": "示例文章一：住宅 IP 怎么选",
    "fullTitle": "示例文章一：住宅 IP 怎么选 — demo.example.com",
    "kind": "post",                    // home | notes | category | post
    "firstSeen": "2026-12-11T02:00:00Z",
    "daily": { "2026-12-11": { "valid": 0, "repeat": 0, "bot": 0, "abnormal": 0 } },
    "counts": { "today": { /* 同上 + total */ }, "d7": { }, "total": { } },
    "recent": [{ "ts": "2026-12-23T03:10:00Z", "day": "2026-12-23", "verdict": "repeat",
                 "reason": "session_30m", "ref": "direct", "visitor": "33bb8b" }]
  }]
}
```

判定取值：`valid` 有效访问 / `repeat` 重复访问 / `bot` 爬虫访问 / `abnormal` 异常访问；`reason` 取值与中文说明见 `template.html` 里的 `REASON` 表，`ref` 为来源分类（`direct` / `internal` / `external` / `search:google` / `social` / `bot`）。

## 交互

- 右上角切**时间范围**（今日 / 近 7 天 / 累计），KPI、图表、明细、抽屉同步刷新
- 趋势图：点任意一天的柱子 → 抽屉展示当天各链接的判定分布；点图例色块 → 按判定筛选明细
- 环形图：点扇区或图例 → 筛选该判定的链接明细
- 明细表：点表头排序、点分类 chip 筛选、点整行 → 抽屉查看该链接的每日趋势、判定构成、最近访问明细，并给出该链接的线上地址可点开预览
- 响应式：窄屏下列表转卡片、图表自适应；支持 `prefers-reduced-motion`

## 替换成你自己的数据

页面里所有内容都来自 `<script id="stats-data" type="application/json">` 这一块 JSON。最省事的做法就是跑 `build.py`；也可以手写同结构 JSON 直接替换，或把模板里那一行改成 `fetch('stats-data.json')` 走异步加载。

## 许可

代码（`template.html`、`build.py`、`refresh.py`）为 [MIT](../LICENSE)；示例数据为虚构，随意使用。
