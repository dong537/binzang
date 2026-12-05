# -*- coding: utf-8 -*-
"""扩展命中重新分层：366,942 行按 T1 名称信号 / T2 服务类经营范围 / T3 用品供应链分层，
输出分层统计、省份/行业/成立年交叉、资本与状态画像，写回 Excel 与 qc JSON。
"""
import os, re, json
import pandas as pd

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "data", "工商全量_殡葬主体_扩展.csv")
OUT = os.path.join(ROOT, "data", "殡葬_扩展分层明细.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_扩展分层统计.json")
XLSX = os.path.join(ROOT, "殡葬行业分析_2026-12-02.xlsx")

# T1：名称信号（旧强词 + s77 供应链词）
NAME = re.compile(
    r"殡|葬|陵园|公墓|墓地|殡仪|火化|骨灰|寝园|纪念园|塔园|生命文化|生命礼仪|人文纪念|孝堂|怀思堂|福寿园|安孝|丧葬|治丧|灵堂|奠|"
    r"寿衣|寿材|寿盒|纸火|纸扎|冥币|冥品|花圈|骨灰盒|墓碑|墓穴|灵位|牌位|追思|悼念|香烛|纸钱|白事|丧事|孝服|孝布|守灵|出殡|下葬|迁坟|修坟|扫墓|祭祖|殡仪用品|丧葬用品|祭奠|奠仪|棺木|骨灰坛|骨灰瓮")
# T3：用品/供应链经营范围（先判，避免「殡仪用品」被服务类吞掉）
SUPP = re.compile(r"殡葬用品|殡仪用品|丧葬用品|寿衣|寿材|寿盒|纸火|纸扎|冥币|冥品|花圈|骨灰盒|墓碑|墓穴|灵位|牌位|香烛|纸钱|白事|丧事|孝服|孝布|迁坟|修坟|棺木|骨灰坛|骨灰瓮")
# T2：服务类经营范围（含殡仪咨询等泛服务表述）
SERV = re.compile(r"殡|葬|公墓|陵园|墓地|墓园|骨灰安放|安葬|殡葬设施|殡葬代理|治丧|遗体|火化|祭扫|悼念|守灵|出殡|扫墓|祭祖|灵堂|追思|祭奠|奠仪")

d = pd.read_csv(SRC, dtype=str, low_memory=False)
nm = d["企业名称"].fillna("")
bz = d["经营范围"].fillna("")
t1 = nm.str.contains(NAME, regex=True)
t3 = (~t1) & bz.str.contains(SUPP, regex=True)
t2 = (~t1) & (~t3) & bz.str.contains(SERV, regex=True)
d["分层"] = pd.Series(["T1名称" if a else ("T2服务" if b else ("T3用品" if c else "T0长文本")) for a, b, c in zip(t1, t2, t3)])
print("总行数", len(d), "分层", d["分层"].value_counts().to_dict(), flush=True)

d["资本万元"] = pd.to_numeric(d["注册资本_万元"], errors="coerce")
d["成立年"] = pd.to_numeric(d["成立日期"].fillna("").str[:4], errors="coerce")
d["有效码"] = d["统一社会信用代码"].fillna("").str.strip().ne("")
d["主体类型"] = d["主体类型"].fillna("未知")

def vc(s, n=None):
    x = s.fillna("").value_counts()
    return x.head(n).to_dict() if n else x.to_dict()

stat = {
    "总行数": len(d),
    "唯一代码数": int(d.loc[d["有效码"], "统一社会信用代码"].nunique()),
    "分层行数": vc(d["分层"]),
    "分层有效码": {k: int(v) for k, v in d[d["有效码"]].groupby("分层")["统一社会信用代码"].nunique().items()},
    "分层x状态": {k: vc(v) for k, v in d.groupby("分层")["经营状态_归并"]},
    "分层x主体类型": {k: vc(v) for k, v in d.groupby("分层")["主体类型"]},
    "分层x命中类型": {k: vc(v) for k, v in d.groupby("分层")["命中类型"]},
    "分层x省份Top10": {k: vc(v, 10) for k, v in d.groupby("分层")["所属省份"]},
    "分层x行业目录Top10": {k: vc(v, 10) for k, v in d.groupby("分层")["行业目录"]},
    "分层x成立年": {k: vc(v) for k, v in d.groupby("分层")["成立年"]},
    "分层x资本": {k: {"中位数万元": round(float(v["资本万元"].median()), 2),
                      "均值万元": round(float(v["资本万元"].mean()), 2),
                      "有值数": int(v["资本万元"].notna().sum())}
                  for k, v in d.groupby("分层")},
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

keep = ["企业名称", "统一社会信用代码", "分层", "命中类型", "经营状态_归并", "主体类型",
        "所属省份", "所属行业", "行业目录", "成立日期", "注册资本_万元", "经营范围"]
d[keep].to_csv(OUT, index=False, encoding="utf-8-sig")

# 写回 Excel
ov = pd.DataFrame([{"指标": k, "值": json.dumps(v, ensure_ascii=False)} for k, v in stat.items()
                   if k in ("总行数", "唯一代码数", "分层行数", "分层有效码", "分层x资本")])
prov = pd.concat([pd.Series(v, name=k).rename_axis("省份").reset_index() for k, v in stat["分层x省份Top10"].items()], axis=1)
ind = pd.concat([pd.Series(v, name=k).rename_axis("行业目录").reset_index() for k, v in stat["分层x行业目录Top10"].items()], axis=1)
year = pd.DataFrame({k: {int(float(y)): v for y, v in x.items() if str(y).replace(".", "", 1).isdigit()}
                     for k, x in stat["分层x成立年"].items()}).fillna(0).astype(int).sort_index()
year.index.name = "成立年"
with pd.ExcelWriter(XLSX, engine="openpyxl", mode="a", if_sheet_exists="replace") as xw:
    ov.to_excel(xw, sheet_name="扩展分层总览", index=False)
    prov.to_excel(xw, sheet_name="分层x省份", index=False)
    ind.to_excel(xw, sheet_name="分层x行业", index=False)
    year.to_excel(xw, sheet_name="分层x成立年")
print("分层统计写入", LOG, flush=True)
print(json.dumps({k: stat[k] for k in ("分层行数", "分层有效码", "分层x资本")}, ensure_ascii=False, indent=2), flush=True)
