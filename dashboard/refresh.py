#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从服务器拉取访问统计库（SQLite）导出看板数据，再调用 build.py 生成看板。

用法:
    export IP777_HOST=203.0.113.10  IP777_SSH_PASS=你的密码
    python refresh.py                      # 拉取 → stats-data.json → dashboard-<site>.html
    python refresh.py --db /opt/ip777-stats/stats.db --site my.site --logo my -o out.html

依赖: paramiko（仅本脚本需要，构建看板本身不需要）
服务器上的 SQLite 表结构由 visit_stats.py 建库：links / visits（见 VISIT_STATS.md）。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

EXPORT = r'''
import sqlite3, json
from datetime import datetime, timezone, timedelta
cn = timezone(timedelta(hours=8))
db = sqlite3.connect(__DB__)
db.row_factory = sqlite3.Row
today = datetime.now(cn).strftime('%Y-%m-%d')
days = [(datetime.now(cn) - timedelta(days=i)).strftime('%Y-%m-%d') for i in range(13, -1, -1)]
d7 = set(days[-7:])

links = {}
for r in db.execute("select path,title,kind,first_seen from links order by path"):
    links[r['path']] = dict(path=r['path'], title=r['title'].split(' — ')[0], fullTitle=r['title'],
                            kind=r['kind'], firstSeen=r['first_seen'],
                            daily={d: dict(valid=0, repeat=0, bot=0, abnormal=0) for d in days}, recent=[])

for r in db.execute("select path, day, verdict, count(*) c from visits group by 1,2,3"):
    L = links.get(r['path'])
    if L and r['day'] in L['daily'] and r['verdict'] in ('valid', 'repeat', 'bot', 'abnormal'):
        L['daily'][r['day']][r['verdict']] += r['c']

def agg(dayset):
    s = dict(valid=0, repeat=0, bot=0, abnormal=0)
    for L in links.values():
        for d, v in L['daily'].items():
            if dayset is None or d in dayset:
                for k in s:
                    s[k] += v[k]
    s['total'] = sum(s.values())
    return s

def visitors(dayset):
    q = "select count(distinct sess) from visits where verdict='valid'"
    if dayset is not None:
        q += " and day in (%s)" % ",".join("'%s'" % d for d in dayset)
    return db.execute(q).fetchone()[0]

for L in links.values():
    L['counts'] = {}
    for key, ds in (('today', {today}), ('d7', d7), ('total', None)):
        s = dict(valid=0, repeat=0, bot=0, abnormal=0)
        for d, v in L['daily'].items():
            if ds is None or d in ds:
                for k in s:
                    s[k] += v[k]
        s['total'] = sum(s.values())
        L['counts'][key] = s

for r in db.execute("select path,ts,day,verdict,reason,ref_class,substr(ip_hash,1,6) v from visits order by ts desc"):
    L = links.get(r['path'])
    if L is not None and len(L['recent']) < 12:
        L['recent'].append(dict(ts=r['ts'], day=r['day'], verdict=r['verdict'], reason=r['reason'],
                                ref=r['ref_class'], visitor=r['v']))

out = dict(
    site=__SITE__,
    logo=__LOGO__,
    generatedAt=datetime.now(cn).strftime('%Y-%m-%d %H:%M'),
    today=today,
    days=days,
    summary=dict(today=dict(agg({today}), visitors=visitors({today})),
                 d7=dict(agg(d7), visitors=visitors(d7)),
                 total=dict(agg(None), visitors=visitors(None))),
    trend={d: dict(valid=0, repeat=0, bot=0, abnormal=0) for d in days},
    links=list(links.values()),
)
for L in out['links']:
    for d, v in L['daily'].items():
        for k in ('valid', 'repeat', 'bot', 'abnormal'):
            out['trend'][d][k] += v[k]
print(json.dumps(out, ensure_ascii=False))
'''


def main(argv=None):
    ap = argparse.ArgumentParser(description="SSH 拉取统计库并重建看板")
    ap.add_argument("--host", default=os.environ.get("IP777_HOST", ""), help="服务器 IP / 域名（或环境变量 IP777_HOST）")
    ap.add_argument("--port", type=int, default=int(os.environ.get("IP777_PORT", "22")))
    ap.add_argument("--user", default=os.environ.get("IP777_USER", "root"))
    ap.add_argument("--db", default=os.environ.get("IP777_DB", "/opt/ip777-stats/stats.db"), help="服务器上 SQLite 路径")
    ap.add_argument("--site", default=os.environ.get("IP777_SITE", "ip777.work"), help="看板展示的站点域名")
    ap.add_argument("--logo", default=os.environ.get("IP777_LOGO", ""), help="左上角 logo 文字（默认取域名前两位）")
    ap.add_argument("--keep-json", action="store_true", help="保留 stats-data.json（默认为临时文件）")
    ap.add_argument("-o", "--out", default=os.path.join(HERE, "dashboard.html"))
    a = ap.parse_args(argv)

    if not a.host:
        print("缺少服务器地址：用 --host 或环境变量 IP777_HOST 指定（只想看示例效果请直接跑 build.py）", file=sys.stderr)
        return 2

    pwd = os.environ.get("IP777_SSH_PASS", "").strip()
    if not pwd:
        print("缺少 SSH 密码：设置环境变量 IP777_SSH_PASS", file=sys.stderr)
        return 2
    try:
        import paramiko
    except ImportError:
        print("缺少 paramiko：pip install paramiko", file=sys.stderr)
        return 2

    script = EXPORT.replace("__DB__", json.dumps(a.db)).replace("__SITE__", json.dumps(a.site)).replace("__LOGO__", json.dumps(a.logo or None))
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        c.connect(a.host, a.port, a.user, pwd, timeout=15)
        _, o, e = c.exec_command("python3 - <<'PY'\n" + script + "\nPY", timeout=60)
        raw = o.read().decode("utf-8", "replace")
        err = e.read().decode("utf-8", "replace")
    finally:
        c.close()
    if err.strip():
        print("[stderr]", err.strip()[:500], file=sys.stderr)
    json.loads(raw)  # 校验是合法 JSON
    return build_with(raw, a, keep=a.keep_json)


def build_with(raw, a, keep=False):
    data_path = os.path.join(HERE, "stats-data.json")
    if keep:
        with open(data_path, "w", encoding="utf-8") as f:
            f.write(raw)
    import build
    if keep:
        return build.main([data_path, "-o", a.out])
    # 临时数据直接注入，不落盘
    data = json.loads(raw)
    tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(build.render(data, tpl))
    print("generated: %s | site: %s | generatedAt: %s" % (a.out, data["site"], data.get("generatedAt", "-")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
