#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ip777-pages —— 零依赖静态页批量生成器（纯 Python 标准库）

用法：
    python build.py                              # 构建到 docs/
    python build.py --strict                     # 有警告直接失败（CI 用）
    python build.py --new "标题" --slug my-slug --category guide
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
DIR_DATA = ROOT / "data"
DIR_POSTS = DIR_DATA / "posts"
DIR_TPL = ROOT / "templates"
DIR_ASSETS = ROOT / "assets"
DIR_OUT = ROOT / "docs"

REQUIRED_FIELDS = ("slug", "title", "description", "category", "date", "body")

# 文章默认配图（IP 查询结果示例）；单篇可通过 image / image_caption 覆盖
DEFAULT_COVER = (
    "assets/ip-check-sample.png",
    "住宅 IP 检测结果示例：ASN 归属运营商，家庭宽带 IP / 原生 IP，欺诈评分低",
    "住宅 IP 检测结果示例：ASN 属运营商、家庭宽带 / 原生 IP、欺诈评分 11/100",
)
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

WARNINGS: list[str] = []
ERRORS: list[str] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)


def fail(msg: str) -> None:
    ERRORS.append(msg)


def esc(s) -> str:
    return html.escape(str(s), quote=True)


# --------------------------------------------------------------------------
# 轻量 Markdown：只支持写文章真正会用到的语法
#   ## / ### 标题、- 无序列表、1. 有序列表、> 引用、**粗体**、`行内代码`、[文字](链接)
# --------------------------------------------------------------------------
_RE_CODE = re.compile(r"`([^`]+)`")
_RE_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_RE_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def safe_url(u: str, base: str = "") -> str:
    u = u.strip()
    if u.startswith(("http://", "https://", "mailto:", "#")):
        return u
    if u.startswith("/"):
        return base + u
    return u


def inline_md(s: str, base: str = "") -> str:
    s = esc(s)
    s = _RE_CODE.sub(r"<code>\1</code>", s)
    s = _RE_BOLD.sub(r"<strong>\1</strong>", s)
    s = _RE_LINK.sub(
        lambda m: f'<a href="{esc(safe_url(m.group(2).replace("&amp;", "&"), base))}">{m.group(1)}</a>',
        s,
    )
    return s


RE_IMG_LINE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)$")


def md_to_html(text: str, base: str = "") -> str:
    out: list[str] = []
    buf: list[str] = []
    list_type: str | None = None

    def close_list():
        nonlocal list_type
        if list_type:
            out.append(f"</{list_type}>")
            list_type = None

    def close_para():
        if buf:
            out.append("<p>" + inline_md(" ".join(buf), base) + "</p>")
            buf.clear()

    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            close_para()
            close_list()
            continue
        mi = RE_IMG_LINE.match(line)
        if mi:
            close_para()
            close_list()
            alt, src = mi.group(1).strip(), mi.group(2).strip()
            url = src if src.startswith(("http://", "https://")) else (base + "/" + src.lstrip("/") if base else "/" + src.lstrip("/"))
            cap = f"<figcaption>{esc(alt)}</figcaption>" if alt else ""
            out.append(f'<figure class="post-fig"><img src="{esc(url)}" alt="{esc(alt)}" loading="lazy" decoding="async" />{cap}</figure>')
            continue
        m = re.match(r"^(#{2,3})\s+(.*)$", line)
        if m:
            close_para()
            close_list()
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{inline_md(m.group(2), base)}</h{lvl}>")
            continue
        m = re.match(r"^[-*]\s+(.*)$", line)
        if m:
            close_para()
            if list_type != "ul":
                close_list()
                out.append("<ul>")
                list_type = "ul"
            out.append(f"<li>{inline_md(m.group(1), base)}</li>")
            continue
        m = re.match(r"^\d+[.、]\s+(.*)$", line)
        if m:
            close_para()
            if list_type != "ol":
                close_list()
                out.append("<ol>")
                list_type = "ol"
            out.append(f"<li>{inline_md(m.group(1), base)}</li>")
            continue
        if line.startswith("> "):
            close_para()
            close_list()
            out.append(f"<blockquote><p>{inline_md(line[2:], base)}</p></blockquote>")
            continue
        if list_type:
            close_list()
        buf.append(line)
    close_para()
    close_list()
    return "\n".join(out)


def plain_text(md: str) -> str:
    """去掉 Markdown 标记，用于估算字数/摘要。"""
    t = re.sub(r"`([^`]+)`", r"\1", md or "")
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"^[#>\-*\d.、\s]+", "", t, flags=re.M)
    return re.sub(r"\s+", " ", t).strip()


def reading_time(md: str) -> int:
    n = len(plain_text(md))
    return max(1, round(n / 400 + 0.5))


# --------------------------------------------------------------------------
# 模板
# --------------------------------------------------------------------------
_RE_TPL = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


def read_tpl(name: str) -> str:
    return (DIR_TPL / name).read_text(encoding="utf-8")


def post_cover_html(post: dict, base: str) -> str:
    """文章顶部配图：优先用 post['image']，否则用默认 IP 检测示例图。"""
    src = (post.get("image") or DEFAULT_COVER[0]).strip().lstrip("/")
    alt = (post.get("image_alt") or DEFAULT_COVER[1]).strip()
    cap = (post.get("image_caption") or DEFAULT_COVER[2]).strip()
    url = esc(base + "/" + src if not src.startswith("http") else src)
    figcap = f"<figcaption>{esc(cap)}</figcaption>" if cap else ""
    return (f'<figure class="post-cover">'
            f'<img src="{url}" alt="{esc(alt)}" loading="lazy" decoding="async" />'
            f'{figcap}</figure>')


def render(tpl: str, ctx: dict) -> str:
    def rep(m):
        k = m.group(1)
        if k not in ctx:
            raise KeyError(f"模板变量缺失: {{{{{k}}}}}")
        return str(ctx[k])

    return _RE_TPL.sub(rep, tpl)


# --------------------------------------------------------------------------
# 数据
# --------------------------------------------------------------------------
class Site:
    def __init__(self, cfg: dict, posts: list[dict]):
        self.cfg = cfg
        self.posts = posts
        self.base = cfg.get("base", "").rstrip("/")
        self.url_root = cfg["url"].rstrip("/")
        self.cats = {c["slug"]: c for c in cfg["categories"]}
        self._tpl_base = read_tpl("base.html")
        self._tpl_contact = read_tpl("_contact.html")

    # ---- URL 工具 ----
    def href(self, path: str) -> str:
        return self.base + path

    def abs_url(self, path: str) -> str:
        return self.url_root + self.base + path

    def cta_url(self, slug: str) -> str:
        c = self.cfg["cta"]
        q = dict(c.get("utm") or {})
        q["utm_content"] = slug
        sep = "&" if "?" in c["url"] else "?"
        return c["url"] + sep + urlencode(q)

    def cat_of(self, p: dict) -> dict:
        return self.cats.get(p["category"], {"slug": p["category"], "name": p["category"], "intro": ""})

    # ---- 通用片段 ----
    def nav(self) -> str:
        return "".join(
            f'<a href="{esc(self.href("/c/%s/" % c["slug"]))}">{esc(c["name"])}</a>'
            for c in self.cfg["categories"]
        )

    def foot_cats(self) -> str:
        return "".join(
            f'<a href="{esc(self.href("/c/%s/" % c["slug"]))}">{esc(c["name"])}</a>'
            for c in self.cfg["categories"]
        )

    def contact(self, slug: str) -> str:
        cfg = self.cfg
        c = cfg["contact"]
        ctx = {
            "BASE": self.base,
            "WECHAT": esc(c["wechat"]),
            "QQ": esc(c["qq"]),
            "HOURS": esc(c["hours"]),
            "CTA_URL": esc(self.cta_url(slug)),
            "CTA_LABEL": esc(cfg["cta"].get("label", "看方案与报价")),
            "QR": self.base + "/assets/wechat-qr.png",
        }
        return render(self._tpl_contact, ctx)

    def post_card(self, p: dict) -> str:
        cat = self.cat_of(p)
        return (
            f'<article class="card"><a href="{esc(self.href("/p/%s/" % p["slug"]))}">'
            f'<span class="card-cat">{esc(cat["name"])}</span>'
            f'<h3>{esc(p["title"])}</h3>'
            f'<p>{esc(p.get("excerpt") or p["description"])}</p>'
            f'<span class="card-meta">{esc(p["date"])} · 约 {reading_time(p["body"])} 分钟</span>'
            f"</a></article>"
        )

    # ---- JSON-LD ----
    def jsonld(self, data) -> str:
        raw = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
        return f'<script type="application/ld+json">{raw}</script>'

    def org_jsonld(self) -> dict:
        cfg = self.cfg
        return {
            "@type": "Organization",
            "name": cfg["brand"],
            "url": cfg.get("org_url") or self.url_root,
            "description": cfg["description"],
        }

    # ---- 渲染一页 ----
    def page(self, *, title, description, path, og_type, content, extra_jsonld=None,
             robots="index,follow", slug="home") -> str:
        cfg = self.cfg
        canonical = self.abs_url(path)
        ld = []
        if extra_jsonld:
            if isinstance(extra_jsonld, dict) and "@graph" in extra_jsonld:
                ld.extend(extra_jsonld["@graph"])
            elif isinstance(extra_jsonld, list):
                ld.extend(extra_jsonld)
            else:
                ld.append(extra_jsonld)
        ld.append(self.org_jsonld())
        base_ctx = {
            "LANG": esc(cfg.get("lang", "zh-CN")),
            "SITE_NAME": esc(cfg["name"]),
            "BRAND": esc(cfg["brand"]),
            "TITLE": esc(title),
            "DESCRIPTION": esc(description),
            "CANONICAL": esc(canonical),
            "ROBOTS": robots,
            "OG_TYPE": og_type,
            "BASE": self.base,
            "NAV": self.nav(),
            "FOOT_CATS": self.foot_cats(),
            "FOOT_DESC": esc(cfg["footer_desc"]),
            "WECHAT": esc(cfg["contact"]["wechat"]),
            "QQ": esc(cfg["contact"]["qq"]),
            "HOURS": esc(cfg["contact"]["hours"]),
            "YEAR": str(date.today().year),
            "DISCLAIMER": esc(cfg["disclaimer"]),
            "JSONLD": self.jsonld({"@context": "https://schema.org", "@graph": ld}),
            "CONTENT": content,
            "STICKY": self.contact_bar(),
        }
        return render(self._tpl_base, base_ctx)

    def contact_bar(self) -> str:
        """窄屏悬浮咨询条（桌面端隐藏）。"""
        return (
            f'<div class="bar">'
            f'<span>有场景问题？微信 <b>{esc(self.cfg["contact"]["wechat"])}</b></span>'
            f'<a href="#contact" class="bar-btn">咨询顾问</a>'
            f"</div>"
        )

    # ---- 输出 ----
    def write(self, rel: str, text: str) -> None:
        path = DIR_OUT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.written.add(path.resolve())
        self.pages_written += 1

    pages_written = 0

    def prune(self) -> None:
        """删掉 docs 里本次构建没有产出的旧文件，避免残留死页。"""
        keep = {p.resolve() for p in self.written}
        for f in sorted(DIR_OUT.rglob("*"), reverse=True):
            if f.is_file():
                if f.resolve() not in keep:
                    try:
                        f.unlink()
                    except OSError as e:
                        warn(f"清理旧文件失败: {f} ({e})")
            elif f.is_dir():
                try:
                    f.rmdir()
                except OSError:
                    pass

    def build(self) -> None:
        cfg = self.cfg
        tpl_home = read_tpl("home.html")
        tpl_post = read_tpl("post.html")
        tpl_cat = read_tpl("category.html")
        tpl_404 = read_tpl("404.html")

        DIR_OUT.mkdir(parents=True, exist_ok=True)
        self.written = set()
        self.write(".nojekyll", "")
        if cfg.get("cname"):
            self.write("CNAME", cfg["cname"].strip() + "\n")
        for src in sorted(DIR_ASSETS.rglob("*")):
            if src.is_file():
                rel = "assets/" + src.relative_to(DIR_ASSETS).as_posix()
                dst = DIR_OUT / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                self.written.add(dst.resolve())

        # 首页
        chips = "".join(
            f'<a class="chip" href="{esc(self.href("/c/%s/" % c["slug"]))}">{esc(c["name"])}'
            f'<em>{sum(1 for p in self.posts if p["category"] == c["slug"])}</em></a>'
            for c in cfg["categories"]
        )
        cards = "".join(self.post_card(p) for p in self.posts)
        home_content = render(tpl_home, {
            "HERO_BADGE": esc(cfg["tagline"]),
            "HERO_TITLE": cfg["hero_title"],
            "HERO_SUB": esc(cfg["description"]),
            "CHIPS": chips,
            "CARDS": cards,
            "POST_COUNT": str(len(self.posts)),
            "CONTACT": self.contact("home"),
        })
        home_title = f'{cfg["name"]} — {cfg["hero_title_plain"]}'
        website_ld = {
            "@type": "WebSite",
            "name": cfg["name"],
            "url": self.abs_url("/"),
            "description": cfg["description"],
            "inLanguage": cfg.get("lang", "zh-CN"),
        }
        self.write("index.html", self.page(
            title=home_title, description=cfg["description"], path="/",
            og_type="website", content=home_content, extra_jsonld=website_ld, slug="home",
        ))

        # 分类页
        for c in cfg["categories"]:
            cat_posts = [p for p in self.posts if p["category"] == c["slug"]]
            content = render(tpl_cat, {
                "CAT_NAME": esc(c["name"]),
                "CAT_INTRO": esc(c.get("intro", "")),
                "CAT_COUNT": str(len(cat_posts)),
                "BASE": self.base,
                "CARDS": "".join(self.post_card(p) for p in cat_posts) or
                         '<p class="empty">这个分类暂时还没有文章。</p>',
                "CONTACT": self.contact("cat-" + c["slug"]),
            })
            ld = {
                "@type": "CollectionPage",
                "name": c["name"],
                "description": c.get("intro", ""),
                "url": self.abs_url(f"/c/{c['slug']}/"),
                "isPartOf": {"@type": "WebSite", "url": self.abs_url("/")},
            }
            self.write(f"c/{c['slug']}/index.html", self.page(
                title=f'{c["name"]} — {cfg["name"]}',
                description=c.get("intro") or cfg["description"],
                path=f"/c/{c['slug']}/", og_type="website", content=content,
                extra_jsonld=ld, slug="cat-" + c["slug"],
            ))

        # 文章页
        for i, p in enumerate(self.posts):
            cat = self.cat_of(p)
            tags = "".join(f'<span class="tag">#{esc(t)}</span>' for t in p.get("tags", []))
            faq_html = ""
            if p.get("faq"):
                items = "".join(
                    f'<details class="faq"><summary>{esc(x["q"])}</summary><p>{esc(x["a"])}</p></details>'
                    for x in p["faq"]
                )
                faq_html = f'<section class="faq-sec"><h2>常见问题</h2>{items}</section>'
            related = self.related_posts(p)
            related_html = "".join(self.post_card(r) for r in related) or '<p class="empty">暂无相关文章。</p>'

            # 同分类上一篇/下一篇
            same_cat = [x for x in self.posts if x["category"] == p["category"]]
            idx = same_cat.index(p)
            prev_p = same_cat[idx + 1] if idx + 1 < len(same_cat) else None
            next_p = same_cat[idx - 1] if idx - 1 >= 0 else None
            pn = ""
            if prev_p or next_p:
                left = (f'<a class="pn-a" href="{esc(self.href("/p/%s/" % prev_p["slug"]))}">'
                        f'<small>上一篇</small><b>{esc(prev_p["title"])}</b></a>') if prev_p else "<span></span>"
                right = (f'<a class="pn-a pn-r" href="{esc(self.href("/p/%s/" % next_p["slug"]))}">'
                         f'<small>下一篇</small><b>{esc(next_p["title"])}</b></a>') if next_p else "<span></span>"
                pn = f'<nav class="pn">{left}{right}</nav>'

            content = render(tpl_post, {
                "BASE": self.base,
                "CAT_SLUG": esc(cat["slug"]),
                "CAT_NAME": esc(cat["name"]),
                "TITLE": esc(p["title"]),
                "UPDATED": esc(p.get("updated") or p["date"]),
                "READ": str(reading_time(p["body"])),
                "TAGS": tags,
                "BODY": md_to_html(p["body"], self.base),
                "COVER": post_cover_html(p, self.base),
                "FAQ": faq_html,
                "RELATED": related_html,
                "PN": pn,
                "CONTACT": self.contact(p["slug"]),
            })

            graph = [
                {
                    "@type": "Article",
                    "headline": p["title"],
                    "description": p["description"],
                    "inLanguage": cfg.get("lang", "zh-CN"),
                    "datePublished": p["date"],
                    "dateModified": p.get("updated") or p["date"],
                    "author": {"@type": "Organization", "name": cfg["author"],
                               "url": cfg.get("org_url") or self.url_root},
                    "publisher": {"@type": "Organization", "name": cfg["brand"],
                                  "url": cfg.get("org_url") or self.url_root},
                    "mainEntityOfPage": self.abs_url(f"/p/{p['slug']}/"),
                    "keywords": ",".join(p.get("tags", [])),
                },
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "首页", "item": self.abs_url("/")},
                        {"@type": "ListItem", "position": 2, "name": cat["name"],
                         "item": self.abs_url(f"/c/{cat['slug']}/")},
                        {"@type": "ListItem", "position": 3, "name": p["title"],
                         "item": self.abs_url(f"/p/{p['slug']}/")},
                    ],
                },
            ]
            if p.get("faq"):
                graph.append({
                    "@type": "FAQPage",
                    "mainEntity": [
                        {"@type": "Question", "name": x["q"],
                         "acceptedAnswer": {"@type": "Answer", "text": x["a"]}}
                        for x in p["faq"]
                    ],
                })
            self.write(f"p/{p['slug']}/index.html", self.page(
                title=f'{p["title"]} — {cfg["name"]}',
                description=p["description"],
                path=f"/p/{p['slug']}/", og_type="article", content=content,
                extra_jsonld=graph, slug=p["slug"],
            ))

        # 404
        c404 = render(tpl_404, {"BASE": self.base, "CONTACT": self.contact("404")})
        self.write("404.html", self.page(
            title=f"页面不存在 — {cfg['name']}",
            description="页面不存在或已移动。",
            path="/404.html", og_type="website", content=c404, robots="noindex,follow",
        ))

        # robots / sitemap / feed
        self.write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {self.abs_url('/sitemap.xml')}\n")
        self.write("sitemap.xml", self.sitemap())
        self.write("feed.xml", self.feed())
        self.prune()

    def related_posts(self, p: dict, limit: int = 3) -> list[dict]:
        tags = set(p.get("tags", []))
        scored = []
        for other in self.posts:
            if other["slug"] == p["slug"]:
                continue
            score = len(tags & set(other.get("tags", [])))
            if other["category"] == p["category"]:
                score += 1
            scored.append((score, other["date"], other))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        out = [x[2] for x in scored[:limit]]
        # 显式 related 优先
        explicit = [s for s in p.get("related", [])]
        if explicit:
            by_slug = {x["slug"]: x for x in self.posts}
            picked = [by_slug[s] for s in explicit if s in by_slug and s != p["slug"]]
            for x in out:
                if x["slug"] not in [y["slug"] for y in picked]:
                    picked.append(x)
            out = picked[:limit]
        return out

    def sitemap(self) -> str:
        rows = [f'<url><loc>{esc(self.abs_url("/"))}</loc><priority>1.0</priority></url>']
        for c in self.cfg["categories"]:
            rows.append(
                f'<url><loc>{esc(self.abs_url("/c/%s/" % c["slug"]))}</loc><priority>0.7</priority></url>'
            )
        for p in self.posts:
            last = p.get("updated") or p["date"]
            rows.append(
                f'<url><loc>{esc(self.abs_url("/p/%s/" % p["slug"]))}</loc>'
                f"<lastmod>{esc(last)}</lastmod><priority>0.8</priority></url>"
            )
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "\n".join(rows) + "\n</urlset>\n")

    def feed(self) -> str:
        cfg = self.cfg
        now = datetime.now().strftime("%a, %d %b %Y %H:%M:%S +0800")
        items = []
        for p in self.posts[:20]:
            link = self.abs_url(f"/p/{p['slug']}/")
            pub = datetime.strptime(p["date"], "%Y-%m-%d").strftime("%a, %d %b %Y 00:00:00 +0800")
            items.append(
                f"<item><title>{esc(p['title'])}</title><link>{esc(link)}</link>"
                f"<guid isPermaLink=\"true\">{esc(link)}</guid><pubDate>{pub}</pubDate>"
                f"<description>{esc(p['description'])}</description></item>"
            )
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<rss version="2.0"><channel>'
                f"<title>{esc(cfg['name'])}</title>"
                f"<link>{esc(self.abs_url('/'))}</link>"
                f"<description>{esc(cfg['description'])}</description>"
                f"<language>zh-cn</language><lastBuildDate>{now}</lastBuildDate>"
                + "".join(items) + "</channel></rss>\n")


# --------------------------------------------------------------------------
# 校验
# --------------------------------------------------------------------------
def load_site() -> tuple[dict, list[dict]]:
    cfg = json.loads((DIR_DATA / "site.json").read_text(encoding="utf-8"))
    posts: list[dict] = []
    for f in sorted(DIR_POSTS.glob("*.json")):
        raw = json.loads(f.read_text(encoding="utf-8"))
        items = raw if isinstance(raw, list) else [raw]
        for it in items:
            it["_src"] = f.name
            posts.append(it)
    return cfg, posts


def validate(cfg: dict, posts: list[dict]) -> None:
    cat_slugs = {c["slug"] for c in cfg["categories"]}
    seen: set[str] = set()
    for p in posts:
        if p.get("draft"):
            if p.get("slug") in seen:
                fail(f"[{p.get('_src','?')}] slug 重复: {p.get('slug')}")
            seen.add(p.get("slug", ""))
            continue
        src = p.get("_src", "?")
        slug = p.get("slug", "")
        for k in REQUIRED_FIELDS:
            if not p.get(k):
                fail(f"[{src}] 缺少必填字段: {k}")
        if slug:
            if not SLUG_RE.match(slug):
                warn(f"[{src}] slug「{slug}」建议只用小写字母/数字/连字符，避免中文和空格")
            if slug in seen:
                fail(f"[{src}] slug 重复: {slug}")
            seen.add(slug)
        if p.get("category") not in cat_slugs:
            fail(f"[{src}] 未知分类「{p.get('category')}」，可选: {', '.join(sorted(cat_slugs))}")
        for d in ("date", "updated"):
            if p.get(d):
                try:
                    datetime.strptime(p[d], "%Y-%m-%d")
                except ValueError:
                    fail(f"[{src}] {d} 格式应为 YYYY-MM-DD: {p[d]}")
        title = p.get("title", "")
        if len(title) > 32:
            warn(f"[{src}] 标题 {len(title)} 字，超过 32 字在搜索结果里可能被截断: {title}")
        desc = p.get("description", "")
        if desc and not (60 <= len(desc) <= 160):
            warn(f"[{src}] description 长度 {len(desc)}，建议 60–160 字（当前过长/过短）")
        body_len = len(plain_text(p.get("body", "")))
        if body_len < 300:
            warn(f"[{src}] 正文仅 {body_len} 字，内容偏薄，容易被打上低质页面标记")
        if p.get("updated") and p.get("date") and p["updated"] < p["date"]:
            warn(f"[{src}] updated({p['updated']}) 早于 date({p['date']})")
        for r in p.get("related", []):
            if r not in seen and r not in {x.get("slug") for x in posts}:
                warn(f"[{src}] related 指向不存在的文章: {r}")
        for fq in p.get("faq", []) or []:
            if not fq.get("q") or not fq.get("a"):
                fail(f"[{src}] faq 条目缺 q 或 a")


def verify_links(site: Site) -> None:
    bad: list[tuple[str, str]] = []
    for f in sorted(DIR_OUT.rglob("*.html")):
        text = f.read_text(encoding="utf-8")
        for href in re.findall(r'href="([^"]+)"', text):
            href = html.unescape(href)
            if href.startswith(("http://", "https://", "mailto:", "#", "data:")):
                continue
            path = href.split("#")[0].split("?")[0]
            if not path or path.startswith("//"):
                continue
            if site.base and path.startswith(site.base):
                path = path[len(site.base):]
            if not path.startswith("/"):
                continue
            target = DIR_OUT / path.lstrip("/")
            if path.endswith("/"):
                target = target / "index.html"
            if not target.exists():
                bad.append((f.relative_to(DIR_OUT).as_posix(), href))
    for src, href in bad:
        fail(f"[死链] {src} -> {href}")


# --------------------------------------------------------------------------
# 新建草稿
# --------------------------------------------------------------------------
def new_post(title: str, slug: str, category: str) -> None:
    cfg, _ = load_site()
    cat_slugs = [c["slug"] for c in cfg["categories"]]
    if category not in cat_slugs:
        print(f"未知分类 {category}，可选: {', '.join(cat_slugs)}")
        sys.exit(1)
    today = date.today().isoformat()
    data = {
        "slug": slug,
        "title": title,
        "description": "（草稿待补充，60–160 字）",
        "draft": True,
        "category": category,
        "tags": [],
        "date": today,
        "updated": today,
        "excerpt": "",
        "body": f"## 开头\n\n先写结论。\n\n## 正文\n\n- 要点一\n- 要点二\n",
        "faq": [],
    }
    path = DIR_POSTS / f"{slug}.json"
    if path.exists():
        print(f"已存在: {path}")
        sys.exit(1)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已创建草稿: {path}")


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="ip777-pages 静态站生成器")
    ap.add_argument("--strict", action="store_true", help="有警告也返回非 0（CI 用）")
    ap.add_argument("--new", metavar="标题", help="新建一篇草稿 JSON")
    ap.add_argument("--slug", default="", help="配合 --new 使用")
    ap.add_argument("--category", default="guide", help="配合 --new 使用")
    ap.add_argument("--today", default="", help="按指定日期 YYYY-MM-DD 过滤排期，默认今天")
    ap.add_argument("--all", action="store_true", help="忽略排期，包含未来日期的文章（本地预览用）")
    args = ap.parse_args()

    if args.new:
        if not args.slug:
            print("--new 需要同时给 --slug（英文小写连字符，如 tiktok-multi-account）")
            sys.exit(1)
        new_post(args.new, args.slug, args.category)
        return

    cfg, posts = load_site()
    validate(cfg, posts)

    drafts = [p for p in posts if p.get("draft")]
    if drafts:
        print(f"i 跳过草稿 {len(drafts)} 篇: {', '.join(p.get('slug','?') for p in drafts)}")
    posts = [p for p in posts if not p.get("draft")]

    if not args.all:
        today = args.today or date.today().isoformat()
        future = sorted((p for p in posts if p.get("date", "") > today), key=lambda x: x.get("date", ""))
        if future:
            print(f"i 未到排期 {len(future)} 篇（date > {today}）: "
                  + ", ".join(f"{p.get('slug','?')}({p.get('date','')})" for p in future))
        posts = [p for p in posts if p.get("date", "") <= today]

    posts.sort(key=lambda p: (p.get("date", ""), p.get("updated", "")), reverse=True)
    site = Site(cfg, posts)
    site.build()
    verify_links(site)

    print(f"✓ 生成页面 {site.pages_written} 个 → {DIR_OUT.relative_to(ROOT)}/")
    print(f"  文章 {len(posts)} 篇 · 分类 {len(cfg['categories'])} 个")
    if WARNINGS:
        print(f"\n! 警告 {len(WARNINGS)} 条:")
        for w in WARNINGS:
            print("  -", w)
    if ERRORS:
        print(f"\n✗ 错误 {len(ERRORS)} 条:")
        for e in ERRORS:
            print("  -", e)
        sys.exit(1)
    if args.strict and WARNINGS:
        sys.exit(1)
    print("\n完成。")


if __name__ == "__main__":
    main()
