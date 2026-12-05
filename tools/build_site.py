#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 docs/*.md 渲染为静态站点（输出 site/）。

不引入前端框架：一次 markdown 渲染 + 一份共享样式 + 侧边导航。
CI 里由 pages.yml 调用，本地 `python tools/build_site.py` 亦可预览。
"""

import re
import shutil
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = ROOT / "site"

# 导航顺序：总览在前，报告按编号倒序，方法与日志在后
ORDER = ["index.md", "40_殡葬主体_信源平台上架性_2026-12-05.md",
         "39_殡葬行业与工商库交叉分析_2026-12-02.md", "37_企查查r3校对_2026-12-02.md",
         "METHOD.md", "CHANGELOG.md"]

MD_EXTENSIONS = ["tables", "fenced_code", "sane_lists", "attr_list", "toc", "md_in_html"]

# 导航用短标签，正文标题仍取报告自身 H1
NAV_LABELS = {
    "index.md": "总览",
    "40_殡葬主体_信源平台上架性_2026-12-05.md": "40 · 信源平台可上架性",
    "39_殡葬行业与工商库交叉分析_2026-12-02.md": "39 · 行业 × 工商库交叉",
    "37_企查查r3校对_2026-12-02.md": "37 · 企查查 r3 校对",
    "METHOD.md": "方法与数据血缘",
    "CHANGELOG.md": "变更日志",
}

CSS = """
:root{--bg:#fbfaf7;--panel:#fff;--ink:#1f2328;--muted:#5b6472;--line:#e3e0d8;--accent:#8c5a3b;--code:#f2efe9}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:16px/1.75 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif}
.wrap{display:grid;grid-template-columns:250px minmax(0,1fr);gap:40px;max-width:1180px;margin:0 auto;padding:32px 24px 80px}
nav{position:sticky;top:32px;align-self:start;font-size:14px}
nav .brand{font-weight:700;font-size:16px;letter-spacing:.02em;margin-bottom:4px}
nav .sub{color:var(--muted);font-size:12px;margin-bottom:18px}
nav a{display:block;padding:7px 10px;border-left:2px solid transparent;color:var(--muted);text-decoration:none;border-radius:0 4px 4px 0}
nav a:hover{background:var(--panel);color:var(--ink)}
nav a.on{border-left-color:var(--accent);background:var(--panel);color:var(--ink);font-weight:600}
main{min-width:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:36px 44px}
h1{font-size:28px;line-height:1.35;margin:0 0 18px;padding-bottom:12px;border-bottom:2px solid var(--line)}
h2{font-size:21px;margin:34px 0 12px;padding-top:6px}
h3{font-size:17px;margin:26px 0 8px}
p{margin:12px 0}
a{color:var(--accent)}
code{background:var(--code);padding:2px 5px;border-radius:4px;font-size:.9em;
  font-family:ui-monospace,SFMono-Regular,Consolas,"Liberation Mono",monospace}
pre{background:var(--code);padding:14px 16px;border-radius:8px;overflow:auto;border:1px solid var(--line)}
pre code{background:none;padding:0}
table{border-collapse:collapse;width:100%;margin:16px 0;font-size:14px;display:block;overflow:auto}
th,td{border:1px solid var(--line);padding:8px 12px;text-align:left;vertical-align:top}
th{background:#f6f3ec;font-weight:600}
tr:nth-child(even) td{background:#fdfcf9}
blockquote{margin:16px 0;padding:10px 16px;border-left:3px solid var(--accent);background:#f7f4ee;color:var(--muted)}
.meta{color:var(--muted);font-size:13px;line-height:1.7;margin:6px 0 12px}
.muted{color:#a8b0bd}
.pill{display:inline-block;padding:1px 9px;margin-right:6px;border:1px solid var(--line);
  border-radius:999px;background:#f6f3ec;font-size:12px;color:var(--accent)}
.tblwrap{margin:10px 0;border:1px solid var(--line);border-radius:8px;overflow:auto}
.tblwrap table{margin:0;border:0}
.tblwrap th,.tblwrap td{white-space:nowrap;border-left:0;border-right:0}
.tblwrap.wrap-cells td,.tblwrap.wrap-cells th{white-space:normal}
.tblwrap.wrap-cells td:nth-child(-n+4),.tblwrap.wrap-cells th:nth-child(-n+4){white-space:nowrap}
.tblwrap.preview td:first-child{white-space:normal;max-width:250px;min-width:150px}
details{margin:14px 0;padding:10px 14px;border:1px solid var(--line);border-radius:8px;background:#fdfcf9}
summary{cursor:pointer;color:var(--accent);font-size:14px}
.cols{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.cols code{font-size:12px;background:#f2efe9}
.btn{display:inline-block;padding:7px 14px;margin:4px 8px 4px 0;border-radius:6px;
  background:var(--accent);color:#fff;text-decoration:none;font-size:14px}
.btn:hover{opacity:.9}
.btn.ghost{background:transparent;color:var(--accent);border:1px solid var(--accent)}
section{scroll-margin-top:24px}
hr{border:0;border-top:1px solid var(--line);margin:28px 0}
footer{margin-top:26px;color:var(--muted);font-size:12px}
@media (max-width:860px){.wrap{grid-template-columns:1fr;padding:20px 14px 60px}
  nav{position:static;display:flex;flex-wrap:wrap;gap:4px}nav a{border-left:0;padding:6px 8px}
  main{padding:22px 18px}}
"""

PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta name="description" content="殡葬登记主体与 2.65 亿工商全量池的交叉核对、分层与可上架性分级">
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<div class="wrap">
<nav>
  <div class="brand">殡葬主体 · 数据核对</div>
  <div class="sub">2026-11 快照 × 2023-11 全量池</div>
  {nav}
</nav>
<main>
{body}
<footer>登记状态不代表当前营业 · 数据仅供研究复核 · <a href="https://github.com/dong537/binzang">GitHub 仓库</a></footer>
</main>
</div>
</body>
</html>
"""


def title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def rewrite_links(html: str) -> str:
    """站内 .md 链接改成 .html；指向 docs 之外的（../data/...）转到 GitHub。"""
    repo = "https://github.com/dong537/binzang/blob/main"

    def repl(m):
        href = m.group(1)
        if href.startswith(("http://", "https://", "mailto:", "#")):
            return m.group(0)
        head, _, tail = href.partition("#")
        fragment = ("#" + tail) if tail else ""
        if head.startswith("../"):
            # docs/ 之外的文件（如 data/full/README.md）在站点里不存在，
            # 直接指向仓库对应路径，避免 404。
            return 'href="%s/%s%s"' % (repo, head[3:], fragment)
        if head.endswith(".md"):
            head = head.rsplit("/", 1)[-1][:-3] + ".html"
        return 'href="%s%s"' % (head, fragment)

    return re.sub(r'href="([^"]+)"', repl, html)


def build() -> int:
    if not DOCS.exists():
        raise SystemExit("docs/ 不存在")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "assets").mkdir(exist_ok=True)
    (OUT / "assets" / "style.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")

    files = sorted(DOCS.glob("*.md"))
    files.sort(key=lambda p: (ORDER.index(p.name) if p.name in ORDER else 99, p.name))
    titles = {p.name: title_of(p.read_text(encoding="utf-8"), p.stem) for p in files}

    nav_items = []
    for p in files:
        label = NAV_LABELS.get(p.name, titles[p.name])
        nav_items.append((p.name.replace(".md", ".html"), label))
        if p.name == "37_企查查r3校对_2026-12-02.md":
            nav_items.append(("data.html", "数据浏览 · 8 张表"))

    def nav_for(current: str) -> str:
        return "\n  ".join(
            '<a href="%s"%s>%s</a>' % (href, ' class="on"' if href == current else "", label)
            for href, label in nav_items
        )

    for p in files:
        raw = p.read_text(encoding="utf-8")
        body = markdown.markdown(raw, extensions=MD_EXTENSIONS, output_format="html5")
        body = rewrite_links(body)
        current = p.name.replace(".md", ".html")
        html = PAGE.format(title=titles[p.name], nav=nav_for(current), body=body)
        (OUT / current).write_text(html, encoding="utf-8")
        print("built", current)

    # 工作簿随站点一起发布，方便直接下载
    xlsx = sorted((ROOT / "deliverables").glob("*.xlsx"))
    if xlsx:
        (OUT / "deliverables").mkdir(exist_ok=True)
        for f in xlsx:
            shutil.copy2(f, OUT / "deliverables" / f.name)
        print("copied", len(xlsx), "workbook(s)")

    # 数据浏览页：直接读 data/full/*.parquet 渲染结构与样例
    try:
        from build_data_page import build_page
    except ImportError as exc:  # 缺 pyarrow 时降级，不阻断文档站
        print("skip data.html:", exc)
    else:
        n_tables = build_page(OUT, PAGE, nav_for("data.html"),
                              "数据浏览 · 8 张逐行明细")
        print("built data.html (%d tables)" % n_tables)
    return len(files)


if __name__ == "__main__":
    n = build()
    print(f"done: {n} pages -> {OUT}")
