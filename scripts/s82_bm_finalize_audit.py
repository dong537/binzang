# -*- coding: utf-8 -*-
"""汇总定向审计：1,341 行未回收定性 + 191 行零共同前缀改名主体串号核查（补齐省份/成立年/资本）。
写回 Excel 与 qc JSON，供报告 §5.4 引用。
"""
import os, json
import pandas as pd

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EV = os.path.join(ROOT, "data", "殡葬_未回收代码_全池证据.csv")
CROSS = os.path.join(ROOT, "data", "殡葬_扩展扫描回收交叉.csv")
RENAME = os.path.join(ROOT, "data", "殡葬_改名主体串号核查.csv")
OUT = os.path.join(ROOT, "data", "殡葬_未回收定性终表.csv")
OUT2 = os.path.join(ROOT, "data", "殡葬_改名主体串号核查_终版.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_定向审计汇总.json")
XLSX = os.path.join(ROOT, "殡葬行业分析_2026-12-02.xlsx")

ev = pd.read_csv(EV, dtype=str, low_memory=False)
ev["池_成立年"] = ev["池_成立日期"].fillna("").str[:4]
ev["池_资本万元_n"] = pd.to_numeric(ev["池_注册资本_万元"], errors="coerce")
c = pd.read_csv(CROSS, dtype=str, low_memory=False)
rest = c[c["扩展词回收"].eq("否")].copy()
rest = rest.merge(ev, on="code", how="left")
rest["终判定"] = rest["池_经营范围含殡葬词"].map(
    {"True": "扫漏（2023已有殡葬词）", "False": "范围变更（2023无殡葬词）"}).fillna("全池无该码")

# 改名 191 行：用定向审计补全省份/成立年/资本
r = pd.read_csv(RENAME, dtype=str, low_memory=False)
ev_min = ev[["code", "池_省份", "池_成立年", "池_资本万元_n", "池_法定代表人"]]
r["池_省份"] = r["池_省份"].fillna(r["code"].map(ev_min.set_index("code")["池_省份"]))
r["池_成立年"] = r["池_成立年"].fillna(r["code"].map(ev_min.set_index("code")["池_成立年"]))
r["池_资本万元"] = pd.to_numeric(r["池_资本万元"], errors="coerce")
r["池_资本万元"] = r["池_资本万元"].fillna(r["code"].map(ev_min.set_index("code")["池_资本万元_n"]))
r["企_资本万元"] = pd.to_numeric(r["企_资本万元"], errors="coerce")
r["省份一致"] = r["所属省份"].eq(r["池_省份"])
r["成立年一致"] = r["成立年"].eq(r["池_成立年"])
r["资本可比"] = r["企_资本万元"].notna() & r["池_资本万元"].notna()
_cap_diff = (r["企_资本万元"] - r["池_资本万元"]).abs()
_cap_rel = _cap_diff / r["企_资本万元"].abs().clip(lower=0.01)
r["资本一致"] = r["资本可比"] & (_cap_diff.le(0.01) | _cap_rel.le(0.05))
r["省份年一致"] = r["省份一致"] & r["成立年一致"]
r["风险"] = r["省份年一致"].map({True: "低（省份+成立年互证）", False: "中（年份不符需复核）"})
ratio = (r["企_资本万元"] / r["池_资本万元"].replace(0, float("nan")))
r["资本差异类型"] = "不可比"
r.loc[r["资本可比"] & r["资本一致"], "资本差异类型"] = "一致"
r.loc[r["资本可比"] & ~r["资本一致"], "资本差异类型"] = "资本变动"
r.loc[ratio.ge(1000) | ratio.le(0.001), "资本差异类型"] = "单位口径差异"
r.loc[~r["省份年一致"], "资本差异类型"] = "年份不符"

keep = ["code", "企业名称", "全池_企业名称", "所属省份", "池_省份", "成立年", "池_成立年",
        "注册资本", "企_资本万元", "池_资本万元", "省份一致", "成立年一致", "资本一致",
        "资本差异类型", "风险", "业务分段", "全池_所属行业", "全池_状态"]
r[keep].to_csv(OUT2, index=False, encoding="utf-8-sig")
rest[["code", "企业名称", "全池_企业名称", "名称一致", "终判定", "池_经营范围含殡葬词",
      "池_名称含殡葬词", "池_省份", "池_成立年", "池_状态", "池_所属行业",
      "业务分段", "主体大类", "所属省份"]].to_csv(OUT, index=False, encoding="utf-8-sig")

stat = {
    "未回收代码": len(rest),
    "终判定": rest["终判定"].value_counts().to_dict(),
    "其中2023经营范围含殡葬词": int((rest["池_经营范围含殡葬词"].eq("True")).sum()),
    "其中2023经营范围无殡葬词": int((rest["池_经营范围含殡葬词"].eq("False")).sum()),
    "零共同前缀改名": len(r),
    "省份一致": int(r["省份一致"].sum()),
    "成立年一致": int(r["成立年一致"].sum()),
    "资本可比": int(r["资本可比"].sum()),
    "资本一致": int(r["资本一致"].sum()),
    "省份年一致_低风险": int(r["省份年一致"].sum()),
    "年份不符需复核": int((~r["省份年一致"]).sum()),
    "资本差异类型": r["资本差异类型"].value_counts().to_dict(),
    "省份不一致样例": r.loc[~r["省份一致"], ["企业名称", "全池_企业名称", "所属省份", "池_省份"]].head(8).to_dict("records"),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

ov = pd.DataFrame([{"指标": k, "值": json.dumps(v, ensure_ascii=False)} for k, v in stat.items()
                   if k != "省份不一致样例"])
with pd.ExcelWriter(XLSX, engine="openpyxl", mode="a", if_sheet_exists="replace") as xw:
    ov.to_excel(xw, sheet_name="定向审计汇总", index=False)
    rest[["code", "企业名称", "终判定", "池_经营范围含殡葬词", "池_省份", "池_成立年"]].head(5000).to_excel(
        xw, sheet_name="未回收定性抽样", index=False)
    r[["code", "企业名称", "全池_企业名称", "所属省份", "池_省份", "成立年", "池_成立年", "风险"]].to_excel(
        xw, sheet_name="改名串号核查", index=False)
print(json.dumps({k: v for k, v in stat.items() if k != "省份不一致样例"}, ensure_ascii=False, indent=2), flush=True)
print("样例", json.dumps(stat["省份不一致样例"][:4], ensure_ascii=False), flush=True)
