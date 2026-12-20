#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""visit_stats.py — ip777.work 链接访问统计（ingest / report）

子命令：
  ingest  解析 nginx access.log（增量 + 轮转文件）→ SQLite
  report  输出 Markdown 报表：全部链接（默认）或单个链接（--link）

口径（详见 VISIT_STATS.md）：
  统计对象：首页 `/`、`/notes/`、分类 `/notes/c/*/`、文章 `/notes/p/*/`（以 sitemap + 首页为准）
  valid    有效访问：GET + 200 + 人类访客 + 非本机 + 未超频 + 该访客 30 分钟内首次访问该链接
  repeat   重复访问：同访客（IP+UA 哈希）30 分钟内再次访问同一链接
  bot      爬虫访问：UA 命中爬虫/脚本库，或来源 IP 属于已知爬虫网段
  abnormal 异常访问：非 200（404/5xx）、本机/内网/自身 IP、空 UA、同 IP 60 秒内 >30 次
  其余请求（3xx、POST、静态资源、扫描路径等）不进入统计
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import ipaddress
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_DB = "/opt/ip777-stats/stats.db"
DEFAULT_LOG_DIR = "/var/log/nginx"
DEFAULT_DOCS = "/opt/ip777-auto/docs"
SITE_HOSTS = ("ip777.work", "www.ip777.work")
SELF_IPS = {"189.24.64.225"}

BJ = timezone(timedelta(hours=8))
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"
SESSION_WINDOW = 30 * 60  # 秒：同一访客同一链接的重复访问窗口
RATE_WINDOW = 60          # 秒：高频刷量窗口
RATE_LIMIT = 30           # 同 IP 同链接窗口内最多有效次数，超过记 abnormal

LINE_RE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[(?P<ts>[^\]]+)\] '
    r'"(?P<method>[A-Z]+) (?P<path>\S+)(?: [^"]*)?" '
    r'(?P<status>\d{3}) (?P<size>\S+) "(?P<ref>[^"]*)" "(?P<ua>[^"]*)"'
    r'(?: "(?P<host>[^"]*)")?\s*$'
)

BOT_UA_RE = re.compile(r"(?i)" + "|".join([
    r"bot\b", r"bot/", r"crawler", r"spider", r"slurp", r"bingpreview", r"facebookexternalhit",
    r"embedly", r"python-requests", r"python-urllib", r"aiohttp", r"httpx", r"curl/", r"wget/",
    r"libwww", r"go-http-client", r"java/", r"okhttp", r"apache-httpclient", r"httpclient",
    r"scrapy", r"axios", r"node-fetch", r"undici", r"postman", r"headless", r"phantomjs",
    r"selenium", r"puppeteer", r"playwright", r"monitoring", r"uptime", r"pingdom",
    r"statuscake", r"check_http", r"nagios", r"ahrefs", r"semrush", r"mj12", r"dotbot",
    r"petalbot", r"bytespider", r"gptbot", r"claudebot", r"ccbot", r"applebot", r"yandex",
    r"sogou", r"360spider", r"haosouspider", r"baiduspider", r"googlebot", r"bingbot",
    r"duckduckbot", r"yisouspider", r"smithbot", r"telegrambot", r"slackbot", r"discordbot",
    r"whatsapp", r"twitterbot", r"linkedinbot", r"validator", r"w3c", r"feedfetcher",
    r"scans?\b", r"expanse", r"palo alto", r"censys", r"shodan", r"masscan", r"zgrab", r"nuclei",
]))

BOT_NETS = [ipaddress.ip_network(n) for n in (
    # Baidu
    "220.181.108.0/22", "116.179.32.0/19", "202.46.32.0/19", "111.13.101.0/24",
    "180.149.130.0/24", "182.61.200.0/21", "61.135.168.0/22",
    # Google
    "66.249.64.0/19",
    # Bing
    "40.77.167.0/24", "157.55.39.0/24", "207.46.13.0/24", "13.66.139.0/24",
    "13.66.144.0/24", "52.167.144.0/24", "65.55.210.0/24", "199.30.24.0/23",
    # Yandex
    "5.255.253.0/24", "37.9.64.0/24", "95.108.213.0/24", "178.154.171.0/24",
    "213.180.203.0/24",
)]

VERDICT_CN = {"valid": "有效", "repeat": "重复", "bot": "爬虫", "abnormal": "异常"}
REASON_CN = {
    "session_30m": "30分钟内重复",
    "rate_60s": "60秒内超30次",
    "self": "本机/内网IP",
    "no_ua": "空UA",
    "ua": "UA为爬虫/工具",
    "ip_range": "爬虫IP段",
    "http_404": "HTTP 404",
    "http_410": "HTTP 410",
    "http_500": "HTTP 500",
    "http_502": "HTTP 502",
    "http_503": "HTTP 503",
    "http_504": "HTTP 504",
}
REF_CN = {
    "direct": "直接访问", "internal": "站内", "external": "站外",
    "search:baidu": "百度", "search:google": "Google", "search:bing": "Bing",
    "search:sogou": "搜狗", "search:360": "360搜索", "search:yandex": "Yandex",
    "search:ddg": "DuckDuckGo",
}


# ---------------------------------------------------------------- DB

def connect(path: str) -> sqlite3.Connection:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS links (
        path       TEXT PRIMARY KEY,
        title      TEXT NOT NULL DEFAULT '',
        kind       TEXT NOT NULL DEFAULT 'page',
        first_seen TEXT
    );
    CREATE TABLE IF NOT EXISTS visits (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        path      TEXT NOT NULL,
        ts        TEXT NOT NULL,
        day       TEXT NOT NULL,
        ip_hash   TEXT NOT NULL,
        sess      TEXT NOT NULL,
        verdict   TEXT NOT NULL,
        reason    TEXT NOT NULL DEFAULT '',
        ref_class TEXT NOT NULL DEFAULT 'direct'
    );
    CREATE INDEX IF NOT EXISTS ix_visits_path_day ON visits(path, day);
    CREATE INDEX IF NOT EXISTS ix_visits_sess     ON visits(sess, path, ts);
    CREATE INDEX IF NOT EXISTS ix_visits_ip       ON visits(ip_hash, path, ts);
    CREATE TABLE IF NOT EXISTS meta (
        k TEXT PRIMARY KEY,
        v TEXT NOT NULL
    );
    """)
    conn.commit()


def get_meta(conn, k: str, default: str | None = None) -> str | None:
    r = conn.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else default


def set_meta(conn, k: str, v: str) -> None:
    conn.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))


def ensure_salt(conn) -> str:
    salt = get_meta(conn, "salt")
    if not salt:
        import secrets
        salt = secrets.token_hex(16)
        set_meta(conn, "salt", salt)
        conn.commit()
    return salt


# ---------------------------------------------------------------- links

def sync_links(conn, docs: Path) -> set[str]:
    """从 sitemap.xml + 首页重建链接白名单（标题取自生成后的 HTML）"""
    locs: list[str] = []
    sm = docs / "sitemap.xml"
    if sm.exists():
        locs = re.findall(r"<loc>(.*?)</loc>", sm.read_text(encoding="utf-8"))
    locs.append("https://ip777.work/")

    out: dict[str, tuple[str, str]] = {}
    for loc in locs:
        p = urlparse(loc).path or "/"
        if not p.endswith("/"):
            p += "/"
        if p == "/":
            title, kind = "ip777.work 首页", "home"
        else:
            kind = ("notes" if p == "/notes/" else
                    "post" if p.startswith("/notes/p/") else
                    "category" if p.startswith("/notes/c/") else "page")
            title = ""
            if p == "/notes/":
                rel = ""
            elif p.startswith("/notes/"):
                rel = p[len("/notes/"):].strip("/")
            else:
                rel = p.strip("/")
            f = (docs / rel / "index.html") if rel else (docs / "index.html")
            if f.exists():
                m = re.search(r"<title>(.*?)</title>", f.read_text(encoding="utf-8", errors="ignore"), re.S)
                if m:
                    title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
        out[p] = (title, kind)

    now = datetime.now(timezone.utc).strftime(TS_FMT)
    for p, (title, kind) in out.items():
        conn.execute(
            "INSERT INTO links(path,title,kind,first_seen) VALUES(?,?,?,?) "
            "ON CONFLICT(path) DO UPDATE SET title=excluded.title, kind=excluded.kind",
            (p, title, kind, now),
        )
    conn.commit()
    return set(out)


# ---------------------------------------------------------------- classify

def ip_class(ip: str) -> str:
    """self | bot | human"""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "self"
    if ip in SELF_IPS:
        return "self"
    if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved or a.is_multicast:
        return "self"
    for net in BOT_NETS:
        if a.version == net.version and a in net:
            return "bot"
    return "human"


def ref_class(ref: str) -> str:
    if not ref or ref == "-":
        return "direct"
    try:
        host = urlparse(ref).netloc.lower().split(":")[0]
    except Exception:  # noqa: BLE001
        return "direct"
    if not host:
        return "direct"
    if host in SITE_HOSTS:
        return "internal"
    for dom, tag in (
        ("baidu.com", "search:baidu"), ("google.", "search:google"), ("bing.com", "search:bing"),
        ("sogou.com", "search:sogou"), ("so.com", "search:360"), ("yandex.", "search:yandex"),
        ("duckduckgo.com", "search:ddg"),
    ):
        if dom in host:
            return tag
    return "external"


# ---------------------------------------------------------------- ingest

def _parse_line(line: str):
    m = LINE_RE.match(line)
    if not m:
        return None
    try:
        dt = datetime.strptime(m.group("ts"), "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
    except ValueError:
        return None
    return m, dt


def _handle_line(conn, links: set[str], salt: str, line: str, agg: dict) -> None:
    parsed = _parse_line(line)
    if not parsed:
        agg["skip"] += 1
        return
    m, dt = parsed
    method = m.group("method")
    if method != "GET":
        agg["skip"] += 1
        return
    # Host 必须是本站域名：挡掉裸 IP / 未知 Host / 扫描器乱填 Host；
    # 日志改造前的老格式没有 host 字段：首页（/）无法区分 IP 直连，丢弃；其它路径保留
    path = urlparse(m.group("path")).path
    host = m.group("host")
    if host is None:
        if path == "/":
            agg["skip"] += 1
            return
    elif host.lower().split(":")[0] not in SITE_HOSTS:
        agg["skip"] += 1
        return
    if path not in links:
        agg["skip"] += 1
        return
    status = int(m.group("status"))
    ip = m.group("ip")
    ua = m.group("ua") or ""
    ts = dt.strftime(TS_FMT)
    day = dt.astimezone(BJ).strftime("%Y-%m-%d")
    iph = hashlib.sha256((salt + "|" + ip).encode()).hexdigest()[:16]
    sess = hashlib.sha256((salt + "|" + ip + "|" + ua).encode()).hexdigest()[:16]
    rc = ref_class(m.group("ref"))

    verdict, reason = "valid", ""

    if status != 200:
        if status in (404, 410, 500, 502, 503, 504):
            verdict, reason = "abnormal", f"http_{status}"
        else:
            agg["skip"] += 1
            return
    else:
        ic = ip_class(ip)
        if ic == "self":
            verdict, reason = "abnormal", "self"
        elif ic == "bot":
            verdict, reason = "bot", "ip_range"
        elif not ua.strip():
            verdict, reason = "abnormal", "no_ua"
        elif BOT_UA_RE.search(ua):
            verdict, reason = "bot", "ua"
        else:
            # 高频刷量：同 IP 同链接 60 秒内已入库 >= RATE_LIMIT 次
            since = (dt - timedelta(seconds=RATE_WINDOW)).strftime(TS_FMT)
            cnt = conn.execute(
                "SELECT COUNT(*) FROM visits WHERE ip_hash=? AND path=? AND ts>=? AND ts<=?",
                (iph, path, since, ts),
            ).fetchone()[0]
            if cnt >= RATE_LIMIT:
                verdict, reason = "abnormal", "rate_60s"
            else:
                # 30 分钟内同访客已有一条 valid → 本次记重复
                since = (dt - timedelta(seconds=SESSION_WINDOW)).strftime(TS_FMT)
                seen = conn.execute(
                    "SELECT 1 FROM visits WHERE sess=? AND path=? AND verdict='valid' AND ts>=? AND ts<=? LIMIT 1",
                    (sess, path, since, ts),
                ).fetchone()
                if seen:
                    verdict, reason = "repeat", "session_30m"

    conn.execute(
        "INSERT INTO visits(path,ts,day,ip_hash,sess,verdict,reason,ref_class) VALUES(?,?,?,?,?,?,?,?)",
        (path, ts, day, iph, sess, verdict, reason, rc),
    )
    agg[verdict] += 1


def _ingest_lines(conn, links, salt, lines, agg) -> None:
    for line in lines:
        _handle_line(conn, links, salt, line.rstrip("\n"), agg)


def _gz_header_mtime(p: Path) -> int:
    try:
        with open(p, "rb") as fh:
            hdr = fh.read(10)
        if len(hdr) == 10 and hdr[:2] == b"\x1f\x8b":
            return int.from_bytes(hdr[4:8], "little")
    except OSError:
        pass
    return 0


def _done_keys(conn) -> set[str]:
    try:
        return set(json.loads(get_meta(conn, "done_files") or "[]"))
    except Exception:  # noqa: BLE001
        return set()


def cmd_ingest(args) -> int:
    conn = connect(args.db)
    init_db(conn)
    salt = ensure_salt(conn)
    links = sync_links(conn, Path(args.docs))
    logdir = Path(args.log_dir)

    agg = {"valid": 0, "repeat": 0, "bot": 0, "abnormal": 0, "skip": 0}
    done = _done_keys(conn)
    cur_inode = get_meta(conn, "cur_inode")
    cur_off = int(get_meta(conn, "cur_offset") or 0)

    files = sorted([p for p in logdir.iterdir() if p.is_file() and p.name.startswith("access.log")],
                   key=lambda p: p.stat().st_mtime)
    touched = []

    for f in files:
        name = f.name
        st = f.stat()
        ino = str(st.st_ino)
        if name == "access.log":
            off = cur_off if cur_inode == ino else 0
            with open(f, "rb") as fh:
                fh.seek(off)
                pos = off
                buf = []
                while True:
                    raw = fh.readline()
                    if not raw:
                        break
                    pos += len(raw)
                    buf.append(raw.decode("utf-8", "replace"))
            _ingest_lines(conn, links, salt, buf, agg)
            set_meta(conn, "cur_inode", ino)
            set_meta(conn, "cur_offset", str(pos))
            touched.append(f"{name}+{pos - off}b")
        else:
            key = f"m:{_gz_header_mtime(f) if name.endswith('.gz') else int(st.st_mtime)}"
            if key in done:
                continue
            if name.endswith(".gz"):
                with gzip.open(f, "rt", encoding="utf-8", errors="replace") as fh:
                    _ingest_lines(conn, links, salt, fh, agg)
            else:
                with open(f, "r", encoding="utf-8", errors="replace") as fh:
                    _ingest_lines(conn, links, salt, fh, agg)
            done.add(key)
            touched.append(name)

    set_meta(conn, "done_files", json.dumps(sorted(done)))
    conn.commit()
    conn.close()
    print(f"[ingest] valid={agg['valid']} repeat={agg['repeat']} bot={agg['bot']} "
          f"abnormal={agg['abnormal']} skip={agg['skip']} files={' '.join(touched) or '-'}")
    return 0


# ---------------------------------------------------------------- report helpers

def _bj(ts: str, fmt: str = "%m-%d %H:%M") -> str:
    try:
        return datetime.strptime(ts, TS_FMT).replace(tzinfo=timezone.utc).astimezone(BJ).strftime(fmt)
    except ValueError:
        return ts


def _sums(conn, where: str = "", params: tuple = ()) -> dict:
    r = conn.execute(
        "SELECT COALESCE(SUM(verdict='valid'),0), COALESCE(SUM(verdict='repeat'),0),"
        " COALESCE(SUM(verdict='bot'),0), COALESCE(SUM(verdict='abnormal'),0), COUNT(*)"
        f" FROM visits {where}", params,
    ).fetchone()
    return {"valid": r[0], "repeat": r[1], "bot": r[2], "abnormal": r[3], "total": r[4]}


def _sum_md(conn, day_col: str = "day") -> list[str]:
    now = datetime.now(BJ)
    today = now.strftime("%Y-%m-%d")
    d7 = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    a = _sums(conn, f"WHERE {day_col}=?", (today,))
    b = _sums(conn, f"WHERE {day_col}>=?", (d7,))
    c = _sums(conn)
    L = ["| 指标 | 今日 | 近 7 天 | 累计 |", "|---|---:|---:|---:|"]
    for k, name in (("valid", "有效访问"), ("repeat", "重复访问"), ("bot", "爬虫访问"),
                    ("abnormal", "异常访问"), ("total", "合计")):
        L.append(f"| {name} | {a[k]} | {b[k]} | {c[k]} |")
    return L


def resolve_link(conn, q: str) -> str | None:
    q = q.strip()
    if q in ("home", "/", ""):
        return "/"
    if q == "notes":
        return "/notes/"
    if q.startswith("http"):
        q = urlparse(q).path or "/"
    if not q.startswith("/"):
        r = conn.execute("SELECT path FROM links WHERE path LIKE ? ORDER BY path LIMIT 1", (f"%/{q}/",)).fetchone()
        if r:
            return r[0]
        q = "/" + q
    for c in ([q] + ([q + "/"] if not q.endswith("/") else [])):
        r = conn.execute("SELECT path FROM links WHERE path=?", (c,)).fetchone()
        if r:
            return r[0]
    return None


def report_all(conn, days: int) -> str:
    now = datetime.now(BJ)
    lo, hi, n_all = conn.execute("SELECT MIN(day), MAX(day), COUNT(*) FROM visits").fetchone()
    L = ["# ip777.work 链接访问统计（全部链接）", ""]
    L.append(f"生成时间：{now.strftime('%Y-%m-%d %H:%M')}（北京时间）　·　数据范围：{lo or '-'} ~ {hi or '-'}　·　入库记录 {n_all} 条")
    L.append("")
    L.append("## 总览")
    L.append("")
    L += _sum_md(conn)
    L.append("")
    L.append("## 链接排行（按有效访问降序）")
    L.append("")
    L.append("| # | 链接 | 标题 | 有效 | 重复 | 爬虫 | 异常 | 合计 | 最近访问 |")
    L.append("|---:|---|---|---:|---:|---:|---:|---:|---|")
    rows = conn.execute("""
        SELECT l.path, l.title,
               COALESCE(SUM(v.verdict='valid'),0),
               COALESCE(SUM(v.verdict='repeat'),0),
               COALESCE(SUM(v.verdict='bot'),0),
               COALESCE(SUM(v.verdict='abnormal'),0),
               COUNT(v.id), MAX(v.ts)
        FROM links l LEFT JOIN visits v ON v.path = l.path
        GROUP BY l.path
        ORDER BY 3 DESC, 7 DESC, l.path
    """).fetchall()
    tv = tr = tb = ta = tt = 0
    for i, (path, title, v, r, b, ab, t, last) in enumerate(rows, 1):
        tv += v; tr += r; tb += b; ta += ab; tt += t
        tshow = html.escape(title)
        if len(tshow) > 26:
            tshow = tshow[:25] + "…"
        L.append(f"| {i} | `{path}` | {tshow} | {v} | {r} | {b} | {ab} | {t} | {_bj(last) if last else '-'} |")
    L.append(f"| | **合计** | | **{tv}** | **{tr}** | **{tb}** | **{ta}** | **{tt}** | |")
    L.append("")
    L.append("> 口径：有效=去重会话数（同访客 30 分钟内重复访问只算 1 次有效）；合计=有效+重复+爬虫+异常。")
    L.append("")
    return "\n".join(L) + "\n"


def report_one(conn, q: str, days: int) -> str:
    path = resolve_link(conn, q)
    if not path:
        return f"找不到链接：{q}\n（可用 `/notes/p/xxx/`、slug 或完整 URL）\n"
    row = conn.execute("SELECT title, kind, first_seen FROM links WHERE path=?", (path,)).fetchone()
    title = row[0] if row else ""
    first, last, n = conn.execute(
        "SELECT MIN(ts), MAX(ts), COUNT(*) FROM visits WHERE path=?", (path,)).fetchone()
    now = datetime.now(BJ)
    L = [f"# 链接访问统计：`{path}`", ""]
    L.append(f"- 标题：{html.escape(title) if title else '-'}")
    L.append(f"- 完整地址：https://ip777.work{path}")
    L.append(f"- 首次访问：{_bj(first, '%Y-%m-%d %H:%M') if first else '-'}　最近访问：{_bj(last, '%Y-%m-%d %H:%M') if last else '-'}　入库记录：{n} 条")
    L.append(f"- 生成时间：{now.strftime('%Y-%m-%d %H:%M')}（北京时间）")
    L.append("")
    L.append("## 汇总")
    L.append("")
    L += _sum_one(conn, path)
    L.append("")
    L.append(f"## 按日明细（最近 {days} 天）")
    L.append("")
    L.append("| 日期 | 有效 | 重复 | 爬虫 | 异常 | 合计 |")
    L.append("|---|---:|---:|---:|---:|---:|")
    daily = conn.execute("""
        SELECT day, SUM(verdict='valid'), SUM(verdict='repeat'), SUM(verdict='bot'),
               SUM(verdict='abnormal'), COUNT(*)
        FROM visits WHERE path=? GROUP BY day ORDER BY day DESC LIMIT ?
    """, (path, days)).fetchall()
    if not daily:
        L.append("| - | 0 | 0 | 0 | 0 | 0 |")
    for d, v, r, b, ab, t in daily:
        L.append(f"| {d} | {v} | {r} | {b} | {ab} | {t} |")
    L.append("")
    L.append("## 最近 20 条访问记录")
    L.append("")
    L.append("| 北京时间 | 访客 | 判定 | 原因 | 来源 |")
    L.append("|---|---|---|---|---|")
    recent = conn.execute("""
        SELECT ts, sess, verdict, reason, ref_class FROM visits
        WHERE path=? ORDER BY id DESC LIMIT 20
    """, (path,)).fetchall()
    if not recent:
        L.append("| - | - | - | - | - |")
    for ts, sess, verdict, reason, rc in recent:
        L.append(f"| {_bj(ts, '%Y-%m-%d %H:%M:%S')} | {sess[:8]} | {VERDICT_CN.get(verdict, verdict)} | "
                 f"{REASON_CN.get(reason, reason) or '-'} | {REF_CN.get(rc, rc)} |")
    L.append("")
    return "\n".join(L) + "\n"


def _sum_one(conn, path: str) -> list[str]:
    now = datetime.now(BJ)
    today = now.strftime("%Y-%m-%d")
    d7 = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    a = _sums(conn, "WHERE path=? AND day=?", (path, today))
    b = _sums(conn, "WHERE path=? AND day>=?", (path, d7))
    c = _sums(conn, "WHERE path=?", (path,))
    L = ["| 指标 | 今日 | 近 7 天 | 累计 |", "|---|---:|---:|---:|"]
    for k, name in (("valid", "有效访问"), ("repeat", "重复访问"), ("bot", "爬虫访问"),
                    ("abnormal", "异常访问"), ("total", "合计")):
        L.append(f"| {name} | {a[k]} | {b[k]} | {c[k]} |")
    return L


def cmd_report(args) -> int:
    conn = connect(args.db)
    init_db(conn)
    md = report_one(conn, args.link, args.days) if args.link else report_all(conn, args.days)
    conn.close()
    if args.out:
        Path(args.out).write_text(md, encoding="utf-8")
        print(f"[saved] {args.out}")
    else:
        print(md, end="")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="ip777.work 链接访问统计")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("ingest", help="解析 nginx 日志增量入库")
    p1.add_argument("--db", default=DEFAULT_DB)
    p1.add_argument("--log-dir", default=DEFAULT_LOG_DIR)
    p1.add_argument("--docs", default=DEFAULT_DOCS)

    p2 = sub.add_parser("report", help="输出 Markdown 报表")
    p2.add_argument("--db", default=DEFAULT_DB)
    p2.add_argument("--link", default=None, help="单链接：path / slug / 完整 URL")
    p2.add_argument("--days", type=int, default=14)
    p2.add_argument("--out", default=None)

    args = ap.parse_args()
    return cmd_ingest(args) if args.cmd == "ingest" else cmd_report(args)


if __name__ == "__main__":
    raise SystemExit(main())
