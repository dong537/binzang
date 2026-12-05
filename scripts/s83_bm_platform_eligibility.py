# -*- coding: utf-8 -*-
"""殡葬主体「信源平台可上架性」分级。
口径对标 eldercare-sources 的登记主体候选库契约：
- 必须有名称、主体类型、登记状态、省市；缺失字段置 null 不补零
- 统一社会信用代码可缺失（页面标注），但有效码主体去重后作为稳定身份
- 公开不展示联系方式；注销/吊销等负面状态必须显著显示
- 登记主体候选 != 养老/殡葬机构，不得计入机构数
输出三级：A 可直接发布 / B 可发布但标注缺码 / C 不可发布；另给机构线索层。
"""
import os, json
import pandas as pd
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mnorm import uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "data", "殡葬_企查查明细_清洗.csv")
OUT = os.path.join(ROOT, "data", "殡葬_平台可上架性分级.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_平台可上架性.json")
XLSX = os.path.join(ROOT, "殡葬行业分析_2026-12-02.xlsx")

d = pd.read_csv(SRC, dtype=str, low_memory=False)
d["code"] = d["统一社会信用代码"].map(uscc_norm)
_nm = d["企业名称"].fillna("")
_yl = _nm.str.contains("养老|老年|养护|护理|康养|福利|敬老|银发|长寿|安养|颐养|照护")
_bm = _nm.str.contains("殡|葬|陵|墓|公墓|墓园|殡仪|火化|骨灰|纪念园|生命")
d["污染"] = d["_源文件"].fillna("").str.contains("20261116") & d["国标行业中类"].eq("殡葬服务") & _yl & ~_bm
PLACE = {"-", "", "暂无", "—", "None", "nan"}
d["代码缺失"] = d["统一社会信用代码"].fillna("").isin(PLACE)
d["核心字段齐"] = ~(
    d["企业名称"].fillna("").isin(PLACE) | d["所属省份"].fillna("").isin(PLACE) |
    d["所属城市"].fillna("").isin(PLACE) | d["企业(机构)类型"].fillna("").isin(PLACE) |
    d["登记状态"].fillna("").isin(PLACE) | d["成立日期"].fillna("").isin(PLACE))

clean = d[~d["污染"]].copy()
valid = clean[~clean["代码缺失"] & clean["代码校验"].eq("True")].copy()
valid["码内重复"] = valid.duplicated("code", keep="first")
uniq = valid[~valid["码内重复"]]
missing = clean[clean["代码缺失"] & clean["核心字段齐"]].copy()
missing["名市重复"] = missing.duplicated(["企业名称", "所属城市"], keep="first")
missing = missing[~missing["名市重复"]]
bad = clean[(clean["代码缺失"] & ~clean["核心字段齐"]) |
            (~clean["代码缺失"] & clean["代码校验"].ne("True"))].copy()

d["上架级别"] = "C 不可发布"
d.loc[missing.index, "上架级别"] = "B 可发布·标注缺码"
d.loc[uniq.index, "上架级别"] = "A 可直接发布"
d.loc[d["污染"], "上架级别"] = "C 污染剔除"

lead = d[(d["上架级别"].eq("A 可直接发布")) & d["状态归并"].eq("存续") &
         d["业务分段"].isin(["陵园墓地", "殡仪服务"]) & d["主体大类"].eq("企业") &
         (pd.to_numeric(d["注册资本数值"], errors="coerce") >= 100)]
stat = {
    "原始行数": len(d),
    "污染剔除": int(d["污染"].sum()),
    "干净行数": len(clean),
    "A_可直接发布": len(uniq),
    "B_可发布标注缺码": len(missing),
    "C_不可发布": len(bad) + int(valid["码内重复"].sum()),
    "C_明细": {"无效码": int((~clean["代码缺失"] & clean["代码校验"].ne("True")).sum()),
               "重复码行": int(valid["码内重复"].sum()),
               "缺码且核心字段不全": int((clean["代码缺失"] & ~clean["核心字段齐"]).sum())},
    "A_状态": uniq["状态归并"].value_counts().to_dict(),
    "A_主体类型": uniq["主体大类"].value_counts().to_dict(),
    "A_业务分段": uniq["业务分段"].value_counts().to_dict(),
    "A_省份数": int(uniq["所属省份"].nunique()),
    "A_城市数": int(uniq["所属城市"].nunique()),
    "A_资本缺失": int(uniq["注册资本"].fillna("").isin(PLACE).sum()),
    "机构线索层": len(lead),
    "机构线索层_分段": lead["业务分段"].value_counts().to_dict(),
    "机构线索层_省份Top10": lead["所属省份"].value_counts().head(10).to_dict(),
    "机构线索层_范围含服务": int(lead["经营范围"].fillna("").str.contains("殡葬服务|殡仪服务|公墓|陵园|骨灰安放").sum()),
    "官方来源可核": 0,
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

keep = ["企业名称", "统一社会信用代码", "上架级别", "业务分段", "主体大类", "状态归并",
        "所属省份", "所属城市", "成立日期", "注册资本", "_源文件", "污染"]
d[keep].to_csv(OUT, index=False, encoding="utf-8-sig")

ov = pd.DataFrame([{"指标": k, "值": json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v}
                   for k, v in stat.items()])
with pd.ExcelWriter(XLSX, engine="openpyxl", mode="a", if_sheet_exists="replace") as xw:
    ov.to_excel(xw, sheet_name="平台可上架性", index=False)
    d.loc[d["上架级别"].str.startswith("A"), keep].head(5000).to_excel(xw, sheet_name="可上架样本A", index=False)
    lead[keep].to_excel(xw, sheet_name="机构线索层", index=False)
print(json.dumps(stat, ensure_ascii=False, indent=2), flush=True)
