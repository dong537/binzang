# -*- coding: utf-8 -*-
"""全池代码审计：把企查查殡葬代码放到 2.65 亿行全池（不限殡葬命中）里查存在性。
目的：区分「工商池没有」与「工商池有但名称/经营范围文本信号未命中」。
只读源目录。
"""
import os, glob, json, time
import pyarrow.parquet as pq
import pandas as pd
from mnorm import uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.environ.get("BINZANG_POOL", os.path.join(ROOT, "pool", "_行业分区"))
SRC = os.path.join(ROOT, "data", "殡葬_企查查明细_清洗.csv")
OUT = os.path.join(ROOT, "data", "殡葬_全池代码命中.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_全池代码审计.json")

q = pd.read_csv(SRC, dtype=str, low_memory=False)
q["code"] = q["统一社会信用代码"].map(uscc_norm)
target = set(q.loc[q["code"].str.len().eq(18), "code"])
print("目标代码", len(target), flush=True)

files = [f for f in glob.glob(os.path.join(BASE, "**", "*.parquet"), recursive=True)
         if os.path.basename(os.path.dirname(f)) != "00_索引"]
cols = ["统一社会信用代码", "企业名称", "所属行业", "经营状态_归并"]
hits = {}
t0 = time.time()
for i, f in enumerate(files, 1):
    pf = pq.ParquetFile(f)
    for rg in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(rg, columns=cols).to_pandas()
        c = t["统一社会信用代码"].map(uscc_norm)
        sel = t[c.isin(target)]
        for _, r in sel.iterrows():
            code = uscc_norm(r["统一社会信用代码"])
            if code not in hits:
                hits[code] = {"code": code, "全池_企业名称": r["企业名称"],
                              "全池_所属行业": r["所属行业"], "全池_状态": r["经营状态_归并"]}
    if i % 500 == 0:
        print("进度 %d/%d | 命中 %d | %.0fs" % (i, len(files), len(hits), time.time() - t0), flush=True)

df = pd.DataFrame(hits.values())
df.to_csv(OUT, index=False, encoding="utf-8-sig")
qmap = q.set_index("code")
fun = set(pd.read_csv(os.path.join(ROOT, "data", "殡葬_代码交叉明细.csv"), dtype=str,
                      low_memory=False).query("代码命中工商池 == '是'")["统一社会信用代码"].map(uscc_norm))
inpool = set(df["code"])
stat = {
    "目标唯一码": len(target), "全池命中码": len(inpool),
    "其中殡葬命中集内": len(inpool & fun),
    "全池有但殡葬文本未命中": len(inpool - fun),
    "全池完全没有": len(target - inpool),
    "耗时秒": round(time.time() - t0, 1),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(stat, ensure_ascii=False, indent=2), flush=True)
