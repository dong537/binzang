# -*- coding: utf-8 -*-
"""扩展扫描交叉：s76 全池代码审计发现的 2,793 行漏扫，
用 s77 扩展供应链词回收，输出逐行结论并写回交付 Excel。
"""
import os, json
import pandas as pd
from mnorm import uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E = os.path.join(ROOT, "data", "工商全量_殡葬主体_扩展.csv")
H = os.path.join(ROOT, "data", "殡葬_全池代码命中.csv")
Q = os.path.join(ROOT, "data", "殡葬_企查查明细_清洗.csv")
M = os.path.join(ROOT, "data", "殡葬_代码交叉明细.csv")
OUT = os.path.join(ROOT, "data", "殡葬_扩展扫描回收交叉.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_扩展扫描回收交叉.json")
XLSX = os.path.join(ROOT, "殡葬行业分析_2026-12-02.xlsx")

e = pd.read_csv(E, dtype=str, low_memory=False)
e["code"] = e["统一社会信用代码"].map(uscc_norm)
new_codes = set(e.loc[e["命中类型"].str.startswith("新"), "code"])
h = pd.read_csv(H, dtype=str, low_memory=False)
q = pd.read_csv(Q, dtype=str, low_memory=False)
q["code"] = q["统一社会信用代码"].map(uscc_norm)
m = pd.read_csv(M, dtype=str, low_memory=False)
fun = set(m.loc[m["代码命中工商池"].eq("是"), "统一社会信用代码"].map(uscc_norm))
miss = set(h.loc[~h["code"].isin(fun), "code"])

d = q[q["code"].isin(miss)].drop_duplicates("code").merge(h, on="code")
d["名称一致"] = d["企业名称"].eq(d["全池_企业名称"]).map({True: "是", False: "否"})
d["扩展词回收"] = d["code"].isin(new_codes).map({True: "是", False: "否"})
d["回收判定"] = d["名称一致"] + "·" + d["扩展词回收"]
keep = ["code", "企业名称", "全池_企业名称", "名称一致", "扩展词回收", "回收判定",
        "业务分段", "主体大类", "所属省份", "成立年", "注册资本", "全池_所属行业", "全池_状态"]
d[keep].to_csv(OUT, index=False, encoding="utf-8-sig")

ct = pd.crosstab(d["名称一致"], d["扩展词回收"])
stat = {
    "漏扫码总数": len(d),
    "同名_回收": int(ct.loc["是", "是"]) if "是" in ct.columns else 0,
    "同名_未回收": int(ct.loc["是", "否"]) if "否" in ct.columns else 0,
    "改名_回收": int(ct.loc["否", "是"]) if "是" in ct.columns else 0,
    "改名_未回收": int(ct.loc["否", "否"]) if "否" in ct.columns else 0,
    "回收合计": int(d["扩展词回收"].eq("是").sum()),
    "未回收合计": int(d["扩展词回收"].eq("否").sum()),
    "未回收_按业务分段": {str(k): int(v) for k, v in d.loc[d["扩展词回收"].eq("否"), "业务分段"].value_counts().items()},
    "扩展扫描新增行": int(e["命中类型"].str.startswith("新").sum()),
    "扩展扫描新增唯一码": len(new_codes),
    "扩展扫描总命中行": len(e),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(stat, ensure_ascii=False, indent=2), flush=True)

j77 = json.load(open(os.path.join(ROOT, "qc", "殡葬_扩展扫描.json"), encoding="utf-8"))
overview = pd.DataFrame([
    ("全池扫描行数", j77["扫描行数"]),
    ("旧信号命中", j77["旧命中"]),
    ("扩展词新增命中", j77["新增命中"]),
    ("扩展后总命中", j77["旧命中"] + j77["新增命中"]),
    ("新增唯一码", stat["扩展扫描新增唯一码"]),
    ("漏扫码总数", stat["漏扫码总数"]),
    ("扩展词回收", stat["回收合计"]),
    ("回收率", round(stat["回收合计"] / stat["漏扫码总数"], 4)),
    ("同名且回收", stat["同名_回收"]),
    ("同名但未回收", stat["同名_未回收"]),
    ("改名且回收", stat["改名_回收"]),
    ("改名但未回收", stat["改名_未回收"]),
], columns=["指标", "值"])

new_sample = e[e["命中类型"].str.startswith("新")][
    ["企业名称", "统一社会信用代码", "命中类型", "行业目录", "经营范围", "所属省份", "经营状态_归并"]].head(10000)
rest = d[d["扩展词回收"].eq("否")][keep].head(5000)

with pd.ExcelWriter(XLSX, engine="openpyxl", mode="a", if_sheet_exists="replace") as xw:
    overview.to_excel(xw, sheet_name="扩展扫描总览", index=False)
    new_sample.to_excel(xw, sheet_name="新增命中样本", index=False)
    rest.to_excel(xw, sheet_name="剩余未回收", index=False)
print("Excel updated", XLSX, flush=True)
