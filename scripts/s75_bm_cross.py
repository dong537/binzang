# -*- coding: utf-8 -*-
"""殡葬线交叉分析：企查查 r3（2026-11 快照） × 2.65 亿工商池（2023-11 快照）。
只读两份中间产物，输出对账明细、统计 JSON 与交付 Excel。
"""
import os, json, re
import pandas as pd
from mnorm import uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
Q = os.path.join(ROOT, "data", "殡葬_企查查明细_清洗.csv")
P = os.path.join(ROOT, "data", "工商全量_殡葬主体.csv")
OUT = os.path.join(ROOT, "data", "殡葬_代码交叉明细.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_交叉分析.json")
XLSX = os.path.join(ROOT, "殡葬行业分析_2026-12-02.xlsx")

q = pd.read_csv(Q, dtype=str, low_memory=False)
p = pd.read_csv(P, dtype=str, low_memory=False)
print("企查查", q.shape, "工商池", p.shape, flush=True)

for d in (q, p):
    d["code"] = d["统一社会信用代码"].map(uscc_norm)
    d["code"] = d["code"].where(d["code"].str.len().eq(18), "")
q = q[q["code"].ne("")].copy()
p = p[p["code"].ne("")].copy()

# 工商池三级分层：T1 名称强信号 / T2 服务类经营范围 / T3 仅用品类经营范围
pnm = p["企业名称"].fillna("")
pbz = p["经营范围"].fillna("")
_t1 = pnm.str.contains(r"殡|葬|陵园|公墓|墓地|殡仪|火化|骨灰|寝园|纪念园|塔园|生命文化|生命礼仪|人文纪念|孝堂|怀思堂|福寿园|安孝|丧葬|治丧|灵堂|奠")
_t2 = (~_t1) & pbz.str.contains(r"殡葬服务|殡仪服务|公墓|陵园|墓地|骨灰安放|安葬|殡葬设施|殡葬代理|治丧|殡仪馆")
p["池_分层"] = "T3用品类"
p.loc[_t2, "池_分层"] = "T2服务类"
p.loc[_t1, "池_分层"] = "T1名称类"

# 代码级对账：工商池同一代码多行时保留一条（优先存续）
p["_rank"] = p["经营状态_归并"].eq("存续").astype(int)
p1 = p.sort_values("_rank", ascending=False).drop_duplicates("code", keep="first")

pr = p1[["code", "企业名称", "经营状态", "经营状态_归并", "成立日期", "所属省份", "所属城市",
         "注册资本_万元", "法定代表人", "所属行业", "主体类型", "命中方式", "行业目录", "池_分层"]].rename(
    columns={"企业名称": "池_企业名称", "经营状态": "池_经营状态", "经营状态_归并": "池_状态归并",
             "成立日期": "池_成立日期", "所属省份": "池_省份", "所属城市": "池_城市",
             "注册资本_万元": "池_注册资本万元", "法定代表人": "池_法定代表人",
             "所属行业": "池_所属行业", "主体类型": "池_主体类型",
             "命中方式": "池_命中方式", "行业目录": "池_行业目录", "池_分层": "池_分层"})
m = q.merge(pr, on="code", how="left", indicator=True)
m["代码命中工商池"] = m["_merge"].eq("both").map({True: "是", False: "否"})
qy = pd.to_datetime(m["成立年"], errors="coerce", format="%Y")
m["成立年"] = qy.dt.year
m["新于池快照_2023_11"] = m["代码命中工商池"].eq("否") & m["成立年"].ge(2024)

# 状态冲突：池已注销/吊销，企查查仍显示存续
bad = m["池_状态归并"].fillna("").str.contains("注销|吊销|撤销|歇业|废止|责令")
m["状态冲突"] = bad & m["状态归并"].eq("存续")
m.to_csv(OUT, index=False, encoding="utf-8-sig")

# 名称救援：代码未命中但名称在池中出现（同代码缺失/换码线索）
un = m[m["代码命中工商池"].eq("否")].copy()
pnm = p1[["code", "企业名称", "所属省份", "经营状态_归并"]].rename(
    columns={"code": "救援_代码", "企业名称": "救援_企业名称",
             "所属省份": "救援_省份", "经营状态_归并": "救援_状态"})
rescue = un[["企业名称", "所属省份", "code"]].merge(
    pnm, left_on=["企业名称", "所属省份"], right_on=["救援_企业名称", "救援_省份"], how="inner")
rescue = rescue.drop_duplicates("code")

def vc(s, n=40):
    return {str(k): int(v) for k, v in s.fillna("").value_counts().head(n).items()}

stat = {
    "企查查有码行": len(q), "工商池殡葬行": len(p), "工商池唯一码": int(p["code"].nunique()),
    "代码命中": int(m["代码命中工商池"].eq("是").sum()),
    "代码未命中": int(m["代码命中工商池"].eq("否").sum()),
    "其中2024年后成立": int(m["新于池快照_2023_11"].sum()),
    "状态冲突": int(m["状态冲突"].sum()),
    "名称救援候选": len(rescue),
    "命中_按业务分段": vc(m.loc[m["代码命中工商池"].eq("是"), "业务分段"]),
    "未命中_按业务分段": vc(m.loc[m["代码命中工商池"].eq("否"), "业务分段"]),
    "命中_按主体大类": vc(m.loc[m["代码命中工商池"].eq("是"), "主体大类"]),
    "未命中_按主体大类": vc(m.loc[m["代码命中工商池"].eq("否"), "主体大类"]),
    "命中_按省份": vc(m.loc[m["代码命中工商池"].eq("是"), "所属省份"]),
    "未命中_按省份": vc(m.loc[m["代码命中工商池"].eq("否"), "所属省份"]),
    "未命中_按成立年": vc(m.loc[m["代码命中工商池"].eq("否"), "成立年"], 60),
    "池_状态分布": vc(p["经营状态_归并"]),
    "池_分层": vc(p["池_分层"]),
    "池_分层x状态": {str(k): vc(v["经营状态_归并"], 10) for k, v in p.groupby("池_分层")},
    "命中_按池分层": vc(m.loc[m["代码命中工商池"].eq("是"), "池_分层"]),
    "池_命中方式": vc(p["命中方式"]),
    "池_行业目录Top": vc(p["行业目录"], 30),
    "池_省份Top": vc(p["所属省份"]),
    "池_业务分段": vc(p["所属行业"], 40),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: stat[k] for k in ["企查查有码行", "工商池殡葬行", "工商池唯一码", "代码命中",
       "代码未命中", "其中2024年后成立", "状态冲突", "名称救援候选", "池_状态分布", "池_命中方式"]},
       ensure_ascii=False, indent=2), flush=True)

# ---- 交付 Excel ----
qstat = json.load(open(os.path.join(ROOT, "qc", "殡葬_企查查画像.json"), encoding="utf-8"))
pstat = json.load(open(os.path.join(ROOT, "qc", "殡葬_工商池扫描.json"), encoding="utf-8"))

def t2df(title, d):
    return pd.DataFrame({"指标": list(d.keys()), "值": list(d.values())}).assign(分组=title)[["分组", "指标", "值"]]

overview = [
    ("企查查殡葬主体（2026-11）", qstat["行数"]),
    ("企查查唯一代码", qstat["唯一代码"]),
    ("企查查个体工商户占比", round(qstat["主体大类"]["个体工商户"] / qstat["行数"], 4)),
    ("工商池扫描行数（2023-11）", pstat["扫描行数"]),
    ("工商池殡葬主体命中行", pstat["命中"]),
    ("工商池殡葬唯一代码", stat["工商池唯一码"]),
    ("企查查代码命中工商池", stat["代码命中"]),
    ("企查查代码未命中工商池", stat["代码未命中"]),
    ("未命中中2024年后成立", stat["其中2024年后成立"]),
    ("池已注销/吊销但企查查存续", stat["状态冲突"]),
]
ov = pd.DataFrame(overview, columns=["指标", "值"])
sections = []
for name, key in [("企查查-主体大类", "主体大类"), ("企查查-业务分段", "业务分段"),
                  ("企查查-省份", "省份"), ("企查查-成立年", "成立年"),
                  ("企查查-状态", "状态"), ("企查查-注册资本分位", "注册资本分位")]:
    sections.append(t2df(name, qstat.get(key, {})))
for name, key in [("工商池-分层", "池_分层"), ("工商池-命中方式", "池_命中方式"),
                  ("工商池-状态", "池_状态分布"),
                  ("工商池-行业目录", "池_行业目录Top"), ("工商池-省份", "池_省份Top"),
                  ("工商池-所属行业", "池_业务分段"), ("工商池-成立年", "池_成立年分布")]:
    sections.append(t2df(name, pstat.get(key, stat.get(key, {}))))
for name, key in [("交叉-命中分段", "命中_按业务分段"), ("交叉-未命中分段", "未命中_按业务分段"),
                  ("交叉-命中省份", "命中_按省份"), ("交叉-未命中省份", "未命中_按省份"),
                  ("交叉-未命中成立年", "未命中_按成立年")]:
    sections.append(t2df(name, stat.get(key, {})))
summary = pd.concat(sections, ignore_index=True)

new_rows = m[m["新于池快照_2023_11"]][
    ["企业名称", "统一社会信用代码", "成立年", "所属省份", "所属城市", "业务分段", "主体大类", "注册资本", "法定代表人"]]
conf_rows = m[m["状态冲突"]][
    ["企业名称", "统一社会信用代码", "所属省份", "池_企业名称", "池_经营状态", "池_省份"]]

with pd.ExcelWriter(XLSX, engine="openpyxl") as xw:
    ov.to_excel(xw, sheet_name="总览", index=False)
    summary.to_excel(xw, sheet_name="分层统计", index=False)
    m[["企业名称", "统一社会信用代码", "代码命中工商池", "成立年", "所属省份", "业务分段",
       "主体大类", "状态归并", "池_分层", "池_企业名称", "池_经营状态", "池_省份"]].head(20000).to_excel(
        xw, sheet_name="代码交叉样本", index=False)
    new_rows.head(20000).to_excel(xw, sheet_name="2024后新增主体", index=False)
    conf_rows.head(5000).to_excel(xw, sheet_name="状态冲突", index=False)
    rescue.head(5000).to_excel(xw, sheet_name="名称救援候选", index=False)
print("Excel", XLSX, flush=True)
