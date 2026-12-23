#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""deploy_notes.py —— 把 docs/ 同步到主站服务器 /var/www/ip777.work/notes/

背景：GitHub Pages 自定义域 pages.ip777.work 在国内被 SNI 阻断（TLS 握手被断），
所以内容站的主访问入口改到 https://ip777.work/notes/（189.24.64.225），
GitHub 仓库继续作为源码备份；GitHub Pages 不再是主要访问路径。

用法：
    python deploy_notes.py              # 构建（--strict）+ 上传
    python deploy_notes.py --no-build   # 只上传当前 docs/
"""
from __future__ import annotations

import argparse
import stat
import subprocess
import sys
from pathlib import Path

try:
    import paramiko
except ImportError:
    print("缺少 paramiko，请先安装：pip install paramiko")
    sys.exit(1)

import os

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
HOST = os.environ.get("IP777_HOST", "189.24.64.225")
USER = os.environ.get("IP777_USER", "root")
REMOTE = os.environ.get("IP777_REMOTE", "/var/www/ip777.work/notes")


def ssh_password() -> str:
    """SSH 密码从环境变量 IP777_SSH_PASS 读取；未设置时读仓库根目录（已 gitignore）的 .ssh_pass 文件。"""
    pwd = os.environ.get("IP777_SSH_PASS", "").strip()
    if not pwd:
        f = ROOT / ".ssh_pass"
        if f.exists():
            pwd = f.read_text(encoding="utf-8").strip()
    if not pwd:
        print("缺少 SSH 密码：设置环境变量 IP777_SSH_PASS，或在仓库根目录放 .ssh_pass 文件（一行密码）")
        sys.exit(1)
    return pwd


def ensure_dir(sftp, path: str) -> None:
    if path in ("", "/"):
        return
    try:
        sftp.stat(path)
    except OSError:
        ensure_dir(sftp, path.rsplit("/", 1)[0] or "/")
        sftp.mkdir(path)


def remote_files(sftp, base: str) -> list[str]:
    out: list[str] = []
    for a in sftp.listdir_attr(base):
        p = f"{base}/{a.filename}"
        if stat.S_ISDIR(a.st_mode):
            out += remote_files(sftp, p)
        else:
            out.append(p)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="上传 docs/ 到 ip777.work/notes/")
    ap.add_argument("--no-build", action="store_true", help="跳过构建，直接上传现有 docs/")
    args = ap.parse_args()

    if not args.no_build:
        r = subprocess.run([sys.executable, "build.py", "--strict"], cwd=ROOT)
        if r.returncode != 0:
            print("✗ 构建未通过，停止上传")
            sys.exit(1)

    local = {p.relative_to(DOCS).as_posix(): p for p in DOCS.rglob("*") if p.is_file()}
    if not local:
        print("✗ docs/ 为空")
        sys.exit(1)

    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    c.connect(HOST, username=USER, password=ssh_password(), timeout=25, banner_timeout=25, auth_timeout=25)
    try:
        sftp = c.open_sftp()
        ensure_dir(sftp, REMOTE)
        total = 0
        for rel, p in sorted(local.items()):
            rpath = f"{REMOTE}/{rel}"
            ensure_dir(sftp, rpath.rsplit("/", 1)[0])
            sftp.put(str(p), rpath)
            total += p.stat().st_size
        # 清掉远端多余文件（删文章后不会留孤儿页）
        removed = 0
        for rp in remote_files(sftp, REMOTE):
            rel = rp[len(REMOTE) + 1:]
            if rel not in local:
                sftp.remove(rp)
                removed += 1
        sftp.close()
        print(f"✓ 上传 {len(local)} 个文件（{total/1024:.0f} KB）→ {REMOTE}/，清理旧文件 {removed} 个")
        i, o, e = c.exec_command(
            "chmod -R a+r /var/www/ip777.work/notes && curl -sI -H 'Host: ip777.work' http://127.0.0.1/notes/ | head -1",
            timeout=20,
        )
        print(" ", o.read().decode(errors="ignore").strip() or e.read().decode(errors="ignore").strip())
    finally:
        c.close()
    print(f"访问: https://ip777.work/notes/")


if __name__ == "__main__":
    main()
