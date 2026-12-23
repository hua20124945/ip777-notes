#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""stats.py —— ip777.work/notes 内容运营统计

统计：文章总量 / 已上线 / 待排期 / 各引擎推送状态 / 下次自动发布
用法（本机）：
    python stats.py            # 连服务器读 state.json，生成 outputs/ip777-stats.md
    python stats.py --offline  # 不连服务器，只统计本地仓库
"""
from __future__ import annotations

import argparse
import os
import glob
import json
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_DEFAULT = ROOT.parent / "outputs" / "ip777-stats.md"
HOST = os.environ.get("IP777_HOST", "189.24.64.225")
USER = os.environ.get("IP777_USER", "root")


def ssh_password() -> str:
    pwd = os.environ.get("IP777_SSH_PASS", "").strip()
    if not pwd:
        f = ROOT / ".ssh_pass"
        if f.exists():
            pwd = f.read_text(encoding="utf-8").strip()
    if not pwd:
        raise SystemExit("缺少 SSH 密码：设置环境变量 IP777_SSH_PASS，或在仓库根目录放 .ssh_pass 文件")
    return pwd
SITE = "https://ip777.work"
NOTES = SITE + "/notes"


def load_posts():
    posts = []
    for f in glob.glob(str(ROOT / "data" / "posts" / "*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        slug = d.get("slug") or Path(f).stem
        posts.append({
            "date": d.get("date", ""),
            "slug": slug,
            "title": d.get("title", ""),
            "draft": bool(d.get("draft")),
        })
    posts.sort(key=lambda p: (p["date"], p["slug"]))
    return posts


def remote_state():
    try:
        import paramiko
    except ImportError as e:  # noqa: BLE001
        return None, f"未安装 paramiko: {e}"
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect(HOST, 22, USER, ssh_password(), timeout=15)
        s = c.open_sftp()
        with s.open("/opt/ip777-auto-state/state.json") as fh:
            st = json.loads(fh.read().decode("utf-8"))
        s.close()
        c.close()
        return st, None
    except Exception as e:  # noqa: BLE001
        return None, str(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="不连服务器")
    ap.add_argument("--out", default=str(OUT_DEFAULT))
    args = ap.parse_args()

    today = date.today().isoformat()
    posts = load_posts()
    published = [p for p in posts if not p["draft"] and p["date"] <= today]
    pending = [p for p in posts if p not in published]

    state, err = (None, "offline") if args.offline else remote_state()
    inow = set((state or {}).get("indexnow", []))
    bd = set((state or {}).get("baidu", []))

    def url(p):
        return f"{NOTES}/p/{p['slug']}/"

    def mk(ok):
        return "✓" if ok else "待推"

    total = len(posts)
    done = len(published)
    pct = round(done * 100 / total) if total else 0
    next_pub = pending[0]["date"] if pending else "-"
    last_pub = published[-1]["date"] if published else "-"

    L = []
    L.append("# ip777.work 内容统计")
    L.append("")
    note = "" if state is not None else f"（**未连服务器**：{err}）"
    L.append(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}　·　数据源：`data/posts` + 服务器 `state.json`{note}")
    L.append("")
    L.append("## 一、总览")
    L.append("")
    L.append("| 指标 | 数值 |")
    L.append("|---|---|")
    L.append(f"| 文章总数 | {total} 篇 |")
    L.append(f"| 已上线 | {done} 篇（{pct}%） |")
    L.append(f"| 待排期 | {len(pending)} 篇 |")
    L.append(f"| 最近一篇上线 | {last_pub} |")
    L.append(f"| 下一篇上线 | {next_pub}（每天 09:05 自动） |")
    L.append(f"| IndexNow 已推 URL | {len(inow)} 条 |")
    L.append(f"| 百度已推 URL | {len(bd)} 条 |")
    L.append("")

    L.append("## 二、发布计划")
    L.append("")
    L.append("| 上线日期 | 标题 | 状态 | IndexNow | 百度 |")
    L.append("|---|---|---|---|---|")
    for p in posts:
        status = "已上线" if p in published else "排期中"
        L.append(f"| {p['date']} | [{p['title']}]({url(p)}) | {status} | {mk(url(p) in inow)} | {mk(url(p) in bd)} |")
    L.append("")
    L.append(f"> 站点列表页与分类页：IndexNow {mk(NOTES + '/' in inow)}　百度 {mk(NOTES + '/' in bd)}")
    L.append("")

    L.append("## 三、收录状态")
    L.append("")
    L.append("| 渠道 | 提交/验证 | 收录数 | 查看入口 |")
    L.append("|---|---|---|---|")
    L.append("| 百度 | 站点验证 ✓　API 推送 | 站长后台查 | 百度站长平台 → 数据统计 → 索引量 |")
    L.append("| Google | GSC 验证 ✓　sitemap 2 条 ✓ | GSC 查 | Search Console → 索引编制 → 网页 |")
    L.append("| Bing | IndexNow 自动推 | — | bing.com 搜 `site:ip777.work` |")
    L.append("")
    L.append("> 收录数没法从公开接口自动抓（百度/Google 都要登录），上面给的是查询入口；抓取到出索引一般 3 天–2 周，不用天天看。")
    L.append("")

    L.append("## 四、自动流程")
    L.append("")
    L.append("- 每天 **09:05**（北京时间）：服务器拉取 GitHub → `build.py --strict`（只发 date ≤ 当天的）→ rsync 到 `/var/www/ip777.work/notes/` → sitemap 新增 URL 推 IndexNow（Bing）和百度 API（每天上限 10 条）")
    L.append("- 新增文章：把 JSON 丢进 `ip777-pages/data/posts/`，`git push` 即可，其余全自动")
    L.append("- 不再写新文章时：发完排期表里最后一篇自动停下")
    L.append("")

    text = "\n".join(L) + "\n"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(text)
    print(f"[saved] {out}")


if __name__ == "__main__":
    main()
