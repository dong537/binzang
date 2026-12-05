#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 data/full/*.parquet 的结构与样例渲染成站点页 site/data.html。

只读 parquet，**不复制**原始二进制：GitHub Pages 只发布 site/ 目录，
83.7 MB 的 parquet 放进站点既拖慢部署，浏览器也不会解析。全量数据统一走
raw.githubusercontent / Release 下载，页面负责把"表长什么样"讲清楚。

由 tools/build_site.py 调用（同一进程内传入页面骨架），也可单独跑：
    python tools/build_data_page.py
"""

import html
import os
from pathlib import Path
from urllib.parse import quote

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "full"
RAW = "https://raw.githubusercontent.com/dong537/binzang/main/data/full/"
REPO = "https://github.com/dong537/binzang"
RELEASE = REPO + "/releases/latest"

# 顺序 = 分析链路：源快照 → 清洗 → 分级 → 交叉 → 池首扫 → 扩展 → 分层 → 代码命中
TABLES = [
    {
        "file": "企查查导出_r3_全量.parquet",
        "label": "企查查源快照",
        "role": "源",
        "desc": "11-16 养老批次 + 11-30 殡葬批次合并后的原始导出，"
                "已剔除手机号 / 更多电话 / 邮箱三列。未做任何主体筛选，是全部下游表的起点。",
        "cols": ["企业名称", "登记状态", "所属省份", "成立日期", "参保人数"],
    },
    {
        "file": "殡葬_企查查明细_清洗.parquet",
        "label": "殡葬批次清洗明细",
        "role": "清洗",
        "desc": "只保留殡葬批次，补 `业务分段` / `主体大类` / `代码校验` / `名称含殡葬陵墓`。"
                "60,878 行对应 60,556 个唯一社会信用代码。",
        "cols": ["企业名称", "统一社会信用代码", "主体大类", "业务分段",
                 "状态归并", "代码校验"],
    },
    {
        "file": "殡葬_平台可上架性分级.parquet",
        "label": "信源平台可上架性分级",
        "role": "分级",
        "desc": "逐行一档：A 可直接发布 60,542 / B 可发布但标注缺码 308 / "
                "C 不可发布 7 / C 污染剔除 21，四档之和等于 60,878。",
        "cols": ["企业名称", "上架级别", "业务分段", "主体大类", "所属省份", "污染"],
    },
    {
        "file": "殡葬_代码交叉明细.parquet",
        "label": "代码交叉明细",
        "role": "交叉",
        "desc": "每个有效代码一行，左连企查查、右连 2023-11 工商池，"
                "含 `代码命中工商池` / `状态冲突` / `新于池快照_2023_11`。命中 31,819 个码（52.5%）。",
        "cols": ["企业名称", "统一社会信用代码", "业务分段", "代码命中工商池",
                 "状态冲突", "池_状态归并"],
    },
    {
        "file": "工商全量_殡葬主体.parquet",
        "label": "工商池首扫命中",
        "role": "池",
        "desc": "用旧信号扫全池 3,124 个分区、2.65 亿行的结果，"
                "`命中方式` 可回溯到具体命中词，`行业目录` 保留池原始目录便于发现错位。",
        "cols": ["企业名称", "统一社会信用代码", "命中方式", "经营状态_归并",
                 "所属省份", "主体类型"],
    },
    {
        "file": "工商全量_殡葬主体_扩展.parquet",
        "label": "工商池扩展命中",
        "role": "扩展",
        "desc": "加入供应链长尾词后重扫，比首扫多 84,890 行 / 50,652 个码；"
                "`命中类型` 区分新名称、新业务与旧信号。",
        "cols": ["企业名称", "统一社会信用代码", "命中类型", "经营状态_归并",
                 "所属省份", "成立日期"],
    },
    {
        "file": "殡葬_扩展分层明细.parquet",
        "label": "扩展命中分层明细",
        "role": "分层",
        "desc": "T1 名称强信号 170,851 / T2 服务类经营范围 26,800 / "
                "T3 用品供应链 163,442 / T0 长文本 5,849。四层之和等于 366,942。",
        "cols": ["企业名称", "统一社会信用代码", "分层", "命中类型",
                 "所属省份", "成立日期", "注册资本_万元"],
    },
    {
        "file": "殡葬_全池代码命中.parquet",
        "label": "代码在全池的存在性",
        "role": "对账",
        "desc": "34,607 个企查查代码在 2023-11 全池中的存在性与当时的原始名称，"
                "用于回答“代码不在交叉表里，是不是主体不存在”。",
        "cols": ["code", "全池_企业名称", "全池_所属行业", "全池_状态"],
    },
]

PREVIEW_ROWS = 6
CELL_LIMIT = 46


def _s(value, col="", limit=CELL_LIMIT):
    if value is None:
        return '<span class="muted">—</span>'
    if value is True or value is False or type(value).__name__ in ("bool", "bool_"):
        if col == "代码校验":
            return "通过" if value else "不通过"
        return "是" if value else "否"
    text = str(value).strip()
    if not text:
        return '<span class="muted">—</span>'
    if text in ("True", "False"):  # 库里按字符串保真存储的布尔位
        ok = text == "True"
        if col == "代码校验":
            return "通过" if ok else "不通过"
        return "是" if ok else "否"
    if len(text) > limit:
        return html.escape(text[:limit]) + "…"
    return html.escape(text)


def sample(path: Path, cols):
    """等距抽 PREVIEW_ROWS 行，避免只看排序后的头部。"""
    pf = pq.ParquetFile(path)
    names = list(pf.schema_arrow.names)
    use = [c for c in cols if c in names] or names[:6]
    table = pq.read_table(path, columns=use)
    total = table.num_rows
    if total <= PREVIEW_ROWS:
        picks = list(range(total))
    else:
        step = total // PREVIEW_ROWS
        picks = [min(i * step + step // 2, total - 1) for i in range(PREVIEW_ROWS)]
    rows = table.take(picks).to_pylist()
    return use, total, names, rows


def table_block(spec, index):
    path = DATA / spec["file"]
    if not path.exists():
        return ('<section><h2>%s</h2><p class="meta">文件缺失：%s</p></section>'
                % (html.escape(spec["label"]), html.escape(spec["file"])))

    use, total, all_cols, rows = sample(path, spec["cols"])
    size_mb = path.stat().st_size / 1048576

    head = "".join("<th>%s</th>" % html.escape(c) for c in use)
    body = "".join(
        "<tr>%s</tr>" % "".join("<td>%s</td>" % _s(row.get(c), c) for c in use)
        for row in rows
    )
    chips = "".join("<code>%s</code>" % html.escape(c) for c in all_cols)
    raw = RAW + quote(spec["file"])

    return f"""<section id="t{index}">
<h2>{index}. {html.escape(spec['label'])}</h2>
<p class="meta"><span class="pill">{html.escape(spec['role'])}</span>
{total:,} 行 × {len(all_cols)} 列 · {size_mb:.1f} MB ·
<code>{html.escape(spec['file'])}</code></p>
<p>{spec['desc']}</p>
<div class="tblwrap preview"><table>
<thead><tr>{head}</tr></thead>
<tbody>{body}</tbody>
</table></div>
<p class="meta">以上 {len(rows)} 行为等距抽样（等距分布，非前 N 行）。</p>
<details><summary>查看全部 {len(all_cols)} 个字段</summary><div class="cols">{chips}</div></details>
<p><a class="btn" href="{raw}">下载 parquet · {size_mb:.1f} MB</a>
<a class="btn ghost" href="{REPO}/blob/main/data/full/{quote(spec['file'])}">在 GitHub 查看</a></p>
</section>"""


def build_page(out_dir, page_template, nav_html, title):
    """page_template 为 build_site.PAGE 的 {title}{nav}{body} 骨架。"""
    blocks = [table_block(spec, i + 1) for i, spec in enumerate(TABLES)]
    total_rows = sum(pq.ParquetFile(DATA / s["file"]).metadata.num_rows
                     for s in TABLES if (DATA / s["file"]).exists())
    total_mb = sum((DATA / s["file"]).stat().st_size for s in TABLES
                   if (DATA / s["file"]).exists()) / 1048576

    intro = f"""<p>这一页把 <code>data/full/</code> 里的 8 张表逐张摊开：行数、字段、抽样行都由
构建时直接读 parquet 生成，不是手抄的示例。合计 <strong>{total_rows:,} 行 / {total_mb:.1f} MB</strong>。</p>
<blockquote><strong>为什么原始文件不能直接点开看</strong>：parquet 是列式二进制格式，
浏览器、GitHub 文件页、Word 都不解析它；GitHub Pages 又只发布 <code>site/</code> 目录，
所以 <code>/data/full/xxx.parquet</code> 在站上是 404。想“看数据”只有两条路——
在这里看结构与样例，或者下载后用 pandas / DuckDB 打开（见文末）。</blockquote>
<div class="tblwrap wrap-cells"><table><thead><tr><th>#</th><th>表</th><th>行 × 列</th><th>体积</th><th>作用</th></tr></thead><tbody>
""" + "".join(
        "<tr><td>%d</td><td><a href=\"#t%d\">%s</a></td><td>%s × %d</td><td>%.1f MB</td><td>%s</td></tr>"
        % (i + 1, i + 1, html.escape(s["label"]),
           f"{pq.ParquetFile(DATA / s['file']).metadata.num_rows:,}"
           if (DATA / s["file"]).exists() else "—",
           pq.ParquetFile(DATA / s["file"]).metadata.num_columns
           if (DATA / s["file"]).exists() else 0,
           (DATA / s["file"]).stat().st_size / 1048576 if (DATA / s["file"]).exists() else 0,
           html.escape(s["desc"].split("。")[0]))
        for i, s in enumerate(TABLES)
    ) + "</tbody></table></div>"

    usage = f"""<h2>怎么用这些文件</h2>
<p>全量下载：单个文件见各表底部按钮，或从
<a href="{RELEASE}">最新 Release</a> 一次取回整包（parquet 明细 + SHA256SUMS）。</p>
<pre><code>import pandas as pd
df = pd.read_parquet("data/full/殡葬_企查查明细_清洗.parquet")
df.groupby("业务分段").size().sort_values(ascending=False)</code></pre>
<pre><code>-- DuckDB 可直接查 parquet，不必先导入
SELECT 所属省份, count(*) AS n
FROM 'data/full/殡葬_扩展分层明细.parquet'
WHERE 分层 = 'T1名称信号'
GROUP BY 1 ORDER BY 2 DESC LIMIT 10;</code></pre>
<h3>三条口径提醒</h3>
<ul>
<li><strong>全部按字符串存储</strong>：统一社会信用代码的前导零、注册资本原文、成立日期的 <code>-</code> 占位符都与源文件一致，用前先 <code>astype(str)</code>。</li>
<li><strong>状态只用归并列</strong>：<code>状态归并</code> / <code>经营状态_归并</code> 为存续 / 注销 / 吊销 / 其他，不要拿原始长文本做聚合。</li>
<li><strong>登记主体 ≠ 机构，代码不命中 ≠ 主体不存在</strong>：交叉表判否只说明 2023-11 快照里没有，结论要回 <code>殡葬_全池代码命中.parquet</code> 与年报核对。</li>
</ul>"""

    body = intro + "\n" + "\n".join(blocks) + "\n" + usage
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data.html").write_text(
        page_template.format(title=title, nav=nav_html, body=body), encoding="utf-8")
    return len(TABLES)


if __name__ == "__main__":
    from build_site import PAGE, OUT  # noqa: E402  仅本地单独调试时使用

    n = build_page(OUT, PAGE, "", "数据浏览 · 8 张逐行明细")
    print(f"built data.html ({n} tables)")
