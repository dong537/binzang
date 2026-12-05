# -*- coding: utf-8 -*-
"""定向全池审计：针对 s78 扩展扫描仍未回收的代码，读取 2023 全池原始经营范围/省份/成立日期，
区分「扫漏（2023 已有殡葬词）」与「范围变更（2023 无殡葬词）」，并为改名主体提供串号核查维度。
只读源目录。
"""
import os, re, glob, json, time
import pyarrow.parquet as pq
import pandas as pd
from mnorm import uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.environ.get("BINZANG_POOL", os.path.join(ROOT, "pool", "_行业分区"))
SRC = os.path.join(ROOT, "data", "殡葬_扩展扫描回收交叉.csv")
OUT = os.path.join(ROOT, "data", "殡葬_未回收代码_全池证据.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_未回收代码定向审计.json")

cross = pd.read_csv(SRC, dtype=str, low_memory=False)
rest = cross[cross["扩展词回收"].eq("否")].copy()
rest["code"] = rest["code"].map(uscc_norm)
target = set(rest.loc[rest["code"].str.len().eq(18), "code"])
print("目标代码", len(target), flush=True)

# s73 + s77 全部信号的并集：若 2023 经营范围含其中任一，理论上应被扫到
WORD = (r"殡|葬|陵园|公墓|墓地|殡仪|火化|骨灰|遗体|丧葬|治丧|殡葬用品|殡葬服务|墓园|安葬|祭扫|悼念|"
        r"寿衣|寿材|寿盒|纸火|纸扎|冥币|冥品|花圈|骨灰盒|墓碑|墓穴|灵位|牌位|追思|香烛|纸钱|"
        r"白事|丧事|孝服|孝布|守灵|出殡|下葬|迁坟|修坟|扫墓|祭祖|殡仪用品|丧葬用品|祭奠|奠仪|灵堂|棺木|骨灰坛|骨灰瓮")
HAS = re.compile(WORD)

COLS = ["统一社会信用代码", "企业名称", "经营范围", "所属省份", "成立日期",
        "经营状态_归并", "所属行业", "注册资本_万元", "法定代表人"]
files = [f for f in glob.glob(os.path.join(BASE, "**", "*.parquet"), recursive=True)
         if os.path.basename(os.path.dirname(f)) != "00_索引"]
hits = {}
t0 = time.time()
for i, f in enumerate(files, 1):
    pf = pq.ParquetFile(f)
    for rg in range(pf.metadata.num_row_groups):
        t = pf.read_row_group(rg, columns=COLS).to_pandas()
        c = t["统一社会信用代码"].map(uscc_norm)
        sel = t[c.isin(target)]
        if len(sel):
            for _, r in sel.iterrows():
                code = uscc_norm(r["统一社会信用代码"])
                bz = str(r["经营范围"] or "")
                if code not in hits or len(bz) > len(str(hits[code].get("池_经营范围", ""))):
                    hits[code] = {
                        "code": code,
                        "池_企业名称": r["企业名称"],
                        "池_经营范围": bz[:400],
                        "池_省份": r["所属省份"],
                        "池_成立日期": r["成立日期"],
                        "池_状态": r["经营状态_归并"],
                        "池_所属行业": r["所属行业"],
                        "池_注册资本_万元": r["注册资本_万元"],
                        "池_法定代表人": r["法定代表人"],
                    }
    if i % 500 == 0:
        print("进度 %d/%d | 命中 %d | %.0fs" % (i, len(files), len(hits), time.time() - t0), flush=True)

df = pd.DataFrame(hits.values())
if len(df):
    df["池_经营范围含殡葬词"] = df["池_经营范围"].fillna("").map(lambda s: bool(HAS.search(s)))
    df["池_名称含殡葬词"] = df["池_企业名称"].fillna("").map(lambda s: bool(HAS.search(s)))
df.to_csv(OUT, index=False, encoding="utf-8-sig")

inpool = set(df["code"])
stat = {
    "目标代码": len(target),
    "全池命中": len(inpool),
    "全池未命中": len(target - inpool),
    "命中且2023经营范围含殡葬词_扫漏": int(df["池_经营范围含殡葬词"].sum()) if len(df) else 0,
    "命中且2023经营范围无殡葬词_范围变更": int((~df["池_经营范围含殡葬词"]).sum()) if len(df) else 0,
    "耗时秒": round(time.time() - t0, 1),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(stat, ensure_ascii=False, indent=2), flush=True)
