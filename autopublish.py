#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""autopublish.py —— 服务器端自动发布（cron 每天跑）

流程：
  1. build.py --strict           （只生成 date <= 今天的文章）
  2. rsync docs/ → /var/www/ip777.work/notes/
  3. 读取 sitemap.xml，把上次提交后新增的 URL 推给搜索引擎
       · IndexNow（Bing / Yandex / Seznam 等，免登录）
       · 百度搜索资源平台 API（需要把 token 放到 <state-dir>/baidu_token.txt，没有就跳过）
  4. 已提交过的 URL 记录在 <state-dir>/state.json，不重复推

用法（服务器上）：
    python3 autopublish.py                         # 默认参数
    python3 autopublish.py --dry-run               # 只看要做什么，不改线上、不提交
    python3 autopublish.py --skip-build            # 不重新构建，直接用现有 docs/
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
HOST = "ip777.work"
SITE_URL = "https://ip777.work"
INDEXNOW_KEY = "447c5038bdeba35be6283775343dc92b"
INDEXNOW_ENDPOINTS = (
    "https://api.indexnow.org/indexnow",
    "https://www.bing.com/indexnow",
)
BAIDU_ENDPOINT = "http://data.zz.baidu.com/urls"


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{ts}] {msg}", flush=True)


def http_post(url: str, data: bytes, headers: dict[str, str], timeout: int = 25) -> tuple[int, str]:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        r = opener.open(req, timeout=timeout)
        return r.status, r.read().decode("utf-8", "ignore")[:500]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "ignore")[:500]
    except Exception as e:  # noqa: BLE001
        return 0, repr(e)[:300]


def do_build() -> None:
    log("build.py --strict ...")
    r = subprocess.run([sys.executable, "build.py", "--strict"], cwd=ROOT)
    if r.returncode != 0:
        log("✗ 构建失败，停止")
        sys.exit(1)


def do_sync(webroot: Path, dry: bool) -> None:
    log(f"sync {DOCS} → {webroot}/")
    if dry:
        return
    webroot.mkdir(parents=True, exist_ok=True)
    if shutil.which("rsync"):
        r = subprocess.run(
            ["rsync", "-a", "--delete", "--chmod=Du=rwx,Dg=rx,Do=rx,Fu=rw,Fg=r,Fo=r",
             f"{DOCS}/", f"{webroot}/"],
            text=True, capture_output=True,
        )
        if r.returncode != 0:
            log(f"✗ rsync 失败: {(r.stderr or r.stdout)[-400:]}")
            sys.exit(1)
    else:
        for p in webroot.rglob("*"):
            if p.is_file():
                p.unlink()
        for p in DOCS.rglob("*"):
            if p.is_file():
                dst = webroot / p.relative_to(DOCS)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)


def sitemap_urls() -> list[str]:
    xml = (DOCS / "sitemap.xml").read_text(encoding="utf-8")
    return re.findall(r"<loc>(.*?)</loc>", xml)


def load_state(state_dir: Path) -> dict:
    f = state_dir / "state.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            log("i state.json 损坏，按空状态处理")
    return {"indexnow": [], "baidu": []}


def save_state(state_dir: Path, state: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def submit_indexnow(urls: list[str]) -> list[str]:
    payload = json.dumps({
        "host": HOST,
        "key": INDEXNOW_KEY,
        "keyLocation": f"{SITE_URL}/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }, ensure_ascii=False).encode("utf-8")
    ok = False
    for ep in INDEXNOW_ENDPOINTS:
        code, body = http_post(ep, payload, {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "Mozilla/5.0",
        })
        log(f"  IndexNow {ep} → {code} {body[:120]}")
        if code in (200, 202):
            ok = True
    return urls if ok else []


def submit_baidu(urls: list[str], token: str) -> list[str]:
    # 百度要求 site 参数原样（不能 urlencode 成 https%3A%2F%2F...），否则返回 400 site init fail
    q = f"site={SITE_URL}&token={urllib.parse.quote(token, safe='')}"
    code, body = http_post(f"{BAIDU_ENDPOINT}?{q}", "\n".join(urls).encode("utf-8"), {
        "Content-Type": "text/plain",
        "User-Agent": "curl/8.0",
    })
    log(f"  Baidu API → {code} {body[:200]}")
    try:
        data = json.loads(body)
    except Exception:  # noqa: BLE001
        return []
    if "success" in data or "remain" in data:
        return urls
    return []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-dir", default="/opt/ip777-auto-state")
    ap.add_argument("--webroot", default="/var/www/ip777.work/notes")
    ap.add_argument("--skip-build", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    state_dir = Path(args.state_dir)
    webroot = Path(args.webroot)

    if not args.skip_build:
        do_build()
    if not (DOCS / "sitemap.xml").exists():
        log("✗ docs/sitemap.xml 不存在")
        sys.exit(1)

    urls = sitemap_urls()
    log(f"sitemap URL {len(urls)} 条")

    state = load_state(state_dir)
    state.setdefault("indexnow", [])
    state.setdefault("baidu", [])

    new_in = [u for u in urls if u not in set(state["indexnow"])]
    log(f"IndexNow 新增待推 {len(new_in)} 条")
    token_file = state_dir / "baidu_token.txt"
    baidu_token = token_file.read_text(encoding="utf-8").strip() if token_file.exists() else ""
    new_bd = [u for u in urls if u not in set(state["baidu"])] if baidu_token else []

    if args.dry_run:
        for u in new_in:
            log(f"  [dry] IndexNow → {u}")
        if baidu_token:
            for u in new_bd:
                log(f"  [dry] Baidu → {u}")
        log("dry-run 结束，未改动任何东西")
        return

    do_sync(webroot, args.dry_run)

    if new_in:
        done = submit_indexnow(new_in)
        if done:
            state["indexnow"] = sorted(set(state["indexnow"]) | set(done))
            save_state(state_dir, state)
            log(f"✓ IndexNow 已记录提交 {len(done)} 条")
        else:
            log("✗ IndexNow 提交未成功，下次再试")

    if baidu_token and new_bd:
        done = submit_baidu(new_bd, baidu_token)
        if done:
            state["baidu"] = sorted(set(state["baidu"]) | set(done))
            save_state(state_dir, state)
            log(f"✓ 百度 API 已记录提交 {len(done)} 条")
        else:
            log("✗ 百度 API 提交未成功（token 失效或额度用完），下次再试")

    log("done")


if __name__ == "__main__":
    main()
