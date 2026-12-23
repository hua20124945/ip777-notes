#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把统计 JSON 注入看板模板，生成单文件看板 HTML（纯标准库，无第三方依赖）。

用法:
    python build.py                           # 用 sample-data.json 生成 dashboard.html
    python build.py stats-data.json           # 用真实数据生成
    python build.py stats-data.json -o out.html -t template.html

数据 JSON 结构（见 sample-data.json / VISIT_STATS.md）:
    site      站点域名，用于标题、品牌名与详情链接的 ORIGIN
    logo      左上角 logo 文字（可选，默认取域名前两位）
    generatedAt / today / days
    summary   { today|d7|total: { valid, repeat, bot, abnormal, total, visitors } }
    trend     { day: { valid, repeat, bot, abnormal } }
    links     [ { path, title, fullTitle, kind, firstSeen, daily, recent, counts } ]
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIRED = ("site", "today", "days", "summary", "trend", "links")


def render(data, template_text):
    missing = [k for k in REQUIRED if k not in data]
    if missing:
        raise ValueError("数据缺少字段: " + ", ".join(missing))
    if "__DATA__" not in template_text:
        raise ValueError("模板缺少 __DATA__ 占位符")
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return template_text.replace("__DATA__", blob, 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description="统计 JSON → 单文件看板 HTML")
    ap.add_argument("data", nargs="?", default=os.path.join(HERE, "sample-data.json"),
                    help="统计 JSON 路径（默认 sample-data.json）")
    ap.add_argument("-o", "--out", default=os.path.join(HERE, "dashboard.html"),
                    help="输出 HTML 路径（默认 dashboard.html）")
    ap.add_argument("-t", "--template", default=os.path.join(HERE, "template.html"),
                    help="模板路径（默认同目录 template.html）")
    a = ap.parse_args(argv)

    with open(a.data, encoding="utf-8") as f:
        data = json.load(f)
    with open(a.template, encoding="utf-8") as f:
        tpl = f.read()
    try:
        html = render(data, tpl)
    except ValueError as e:
        print("error:", e, file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    s = data["summary"]["total"]
    print("generated: %s | site: %s | generatedAt: %s | total: %s valid: %s bot: %s abnormal: %s"
          % (a.out, data["site"], data.get("generatedAt", "-"), s["total"], s["valid"], s["bot"], s["abnormal"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
