#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""publish.py —— 一条命令把 ip777-pages 推到 GitHub Pages（零依赖，标准库）

用法：
    python publish.py --user <GitHub用户名> --token <PAT>
    python publish.py --user <GitHub用户名> --token <PAT> --domain pages.ip777.work
    python publish.py --user <GitHub用户名> --org <组织名> --repo ip777-pages --token <PAT>

PAT 需要 repo 权限（classic PAT 勾 repo；fine-grained PAT 给目标仓库 Repository permissions: Contents=Read and write, Pages=Read and write, Administration=Read and write）。
也可以不传 --token，改用环境变量 GITHUB_TOKEN。

做的事：
  1. 调 API 确认/创建仓库（Public）
  2. 改 data/site.json 的 url / base / cname
  3. 构建（build.py --strict）
  4. git init / commit / push 到 main（推送完把 token 从 remote URL 去掉）
  5. 调 API 打开 Pages（source: main / docs）
  6. 打印 DNS 记录指引

不带 --domain 时走项目页：https://<user>.github.io/<repo>/；带 --domain 时走自定义域名（无 base）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = "https://api.github.com"


def api(method: str, path: str, token: str, data: dict | None = None) -> tuple[int, object]:
    body = json.dumps(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(
        API + path,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ip777-pages-publish",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "ignore")
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "ignore")
        try:
            msg = json.loads(raw)
        except Exception:
            msg = {"message": raw[:300]}
        return e.code, msg
    except urllib.error.URLError as e:
        print(f"✗ 网络错误: {e.reason}（如果开着代理，确认代理能访问 api.github.com）")
        sys.exit(1)


def _mask(s: str) -> str:
    return re.sub(r"x-access-token:[^@]+@", "x-access-token:***@", s)


def git(*args: str) -> None:
    r = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)
    if r.returncode != 0:
        print("✗ git", _mask(" ".join(args)), "\n", _mask((r.stderr or r.stdout)[-800:]))
        sys.exit(1)


def ensure_repo(owner: str, repo: str, token: str, org: str | None) -> None:
    code, data = api("GET", f"/repos/{owner}/{repo}", token)
    if code == 200:
        print(f"i 仓库已存在: {owner}/{repo}")
        return
    if code != 404:
        print(f"✗ 查询仓库失败 {code}: {data}")
        sys.exit(1)
    path = f"/orgs/{org}/repos" if org else "/user/repos"
    code, data = api(
        "POST",
        path,
        token,
        {"name": repo, "public": True, "description": "IP777 跨境网络笔记（GitHub Pages 内容站）", "has_issues": False},
    )
    if code not in (200, 201):
        print(f"✗ 创建仓库失败 {code}: {data}")
        sys.exit(1)
    print(f"✓ 已创建仓库 {owner}/{repo}")


def configure_site(owner: str, repo: str, domain: str) -> None:
    p = ROOT / "data" / "site.json"
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if domain:
        cfg["url"] = "https://" + domain
        cfg["base"] = ""
        cfg["cname"] = domain
    else:
        cfg["url"] = f"https://{owner}.github.io"
        cfg["base"] = "/" + repo
        cfg["cname"] = ""
    p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"✓ site.json: url={cfg['url']} base='{cfg['base']}' cname='{cfg['cname']}'")


def build() -> None:
    r = subprocess.run([sys.executable, "build.py", "--strict"], cwd=ROOT, text=True)
    if r.returncode != 0:
        print("✗ 构建未通过（--strict），先修掉上面的警告/错误再发布")
        sys.exit(1)


def push(owner: str, repo: str, token: str) -> None:
    plain = f"https://github.com/{owner}/{repo}.git"
    auth = f"https://x-access-token:{token}@github.com/{owner}/{repo}.git"
    if not (ROOT / ".git").exists():
        git("init", "-b", "main")
    git("add", "-A")
    r = subprocess.run(["git", "commit", "-m", "publish: update site"], cwd=ROOT, text=True, capture_output=True)
    if r.returncode != 0 and "nothing to commit" not in (r.stdout + r.stderr):
        print("✗ commit 失败:", (r.stderr or r.stdout)[-600:])
        sys.exit(1)
    remotes = subprocess.run(["git", "remote"], cwd=ROOT, text=True, capture_output=True).stdout.split()
    git("remote", "set-url" if "origin" in remotes else "add", "origin", auth)
    try:
        git("push", "-u", "origin", "main")
    finally:
        git("remote", "set-url", "origin", plain)  # 推送完立刻去掉 token，别留在 .git/config
    print(f"✓ 已推送到 {owner}/{repo} (main)")


def enable_pages(owner: str, repo: str, token: str, domain: str) -> None:
    payload = {"source": {"branch": "main", "path": "/docs"}}
    code, _ = api("GET", f"/repos/{owner}/{repo}/pages", token)
    if code == 404:
        code, data = api("POST", f"/repos/{owner}/{repo}/pages", token, payload)
        ok = code in (200, 201, 202)
    else:
        if domain:
            payload["cname"] = domain
        code, data = api("PUT", f"/repos/{owner}/{repo}/pages", token, payload)
        ok = code in (200, 204, 202)
    if not ok:
        print(f"! Pages 设置返回 {code}: {data}（可到仓库 Settings → Pages 手动把 Source 设为 main /docs）")
    else:
        print("✓ Pages 已开启：Source = main / docs")


def main() -> None:
    ap = argparse.ArgumentParser(description="把 ip777-pages 推到 GitHub Pages")
    ap.add_argument("--user", required=True, help="GitHub 用户名")
    ap.add_argument("--repo", default="ip777-pages", help="仓库名，默认 ip777-pages")
    ap.add_argument("--org", default="", help="要建在组织下就填组织名")
    ap.add_argument("--domain", default="", help="自定义域名，如 pages.ip777.work（不填则用项目页地址）")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""), help="Personal Access Token（或环境变量 GITHUB_TOKEN）")
    ap.add_argument("--skip-push", action="store_true", help="只改配置+构建+开 Pages，不 git push")
    args = ap.parse_args()

    if not args.token:
        print("✗ 需要 --token（或环境变量 GITHUB_TOKEN）")
        sys.exit(1)

    code, me = api("GET", "/user", args.token)
    if code != 200:
        print(f"✗ token 无效或无权限: {code} {me}")
        sys.exit(1)
    login = me.get("login", "")
    if login.lower() != args.user.lower() and not args.org:
        print(f"i token 属于账号 {login}，与 --user {args.user} 不一致，按 {login} 继续")
        args.user = login

    owner = args.org or args.user
    ensure_repo(owner, args.repo, args.token, args.org or None)
    configure_site(owner, args.repo, args.domain)
    build()
    if not args.skip_push:
        push(owner, args.repo, args.token)
        enable_pages(owner, args.repo, args.token, args.domain)

    print("\n下一步：")
    if args.domain:
        print(f"  1. 到域名 DNS 控制台加记录：类型 CNAME，主机记录 {args.domain.split('.')[0]}，记录值 {owner}.github.io")
        print(f"  2. 等 GitHub 把证书签好（Settings → Pages 出现绿色 ✔），再勾 Enforce HTTPS")
        print(f"  3. 生效后访问 https://{args.domain}/")
    else:
        print(f"  等 1–2 分钟访问 https://{owner}.github.io/{args.repo}/")


if __name__ == "__main__":
    main()
