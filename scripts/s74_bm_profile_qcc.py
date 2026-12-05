# -*- coding: utf-8 -*-
"""殡葬线：企查查 r3 全量表中「殡葬服务」主体画像 + 清洗厂牌。
只读源 parquet，输出标准化明细与统计 JSON。
"""
import os, re, json
import pandas as pd
from mnorm import uscc_ok, uscc_norm

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.environ.get("BINZANG_QCC", os.path.join(ROOT, "data", "full", "企查查导出_r3_全量.parquet"))
OUT = os.path.join(ROOT, "data", "殡葬_企查查明细_清洗.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_企查查画像.json")

# 国标行业中类=殡葬服务 是唯一行业口径（含 11-16 批次的 35 行）
df = pd.read_parquet(SRC)
d = df[df["国标行业中类"].eq("殡葬服务")].copy().reset_index(drop=True)

nm = d["企业名称"].fillna("").astype(str)
# 业务分段：用品优先，其次陵园墓地，再次殡仪服务，其余归「未明示」
d["业务分段"] = "未明示"
d.loc[nm.str.contains(r"用品|寿衣|花圈|骨灰盒|殡葬器材|纸扎"), "业务分段"] = "殡葬用品"
d.loc[nm.str.contains(r"陵园|公墓|墓地|墓园|寝园|纪念园|塔园|人文纪念|福寿园|宝塔|灵塔"), "业务分段"] = "陵园墓地"
d.loc[nm.str.contains(r"殡仪|殡葬|治丧|丧葬|火化|遗体|骨灰"), "业务分段"] = "殡仪服务"

t = d["企业(机构)类型"].fillna("").astype(str)
d["主体大类"] = "其他"
d.loc[t.str.contains("个体"), "主体大类"] = "个体工商户"
d.loc[t.str.contains("有限公司|独资|合伙|企业|公司") & ~t.str.contains("个体"), "主体大类"] = "企业"
d.loc[t.str.contains("全民所有制|集体所有制|国有"), "主体大类"] = "国有/集体"
d.loc[t.str.contains("事业"), "主体大类"] = "事业单位"

st = d["登记状态"].fillna("").astype(str)
d["状态归并"] = "非存续"
d.loc[st.str.startswith("存续") | st.str.startswith("在业"), "状态归并"] = "存续"
d["注销日期"] = st.str.extract(r"(?:注销|吊销|撤销)（(\d{4}-\d{2}-\d{2})）")[0]

cap = d["注册资本"].fillna("").astype(str)
d["注册资本数值"] = pd.to_numeric(cap.str.extract(r"([\d.]+)")[0], errors="coerce")
d["注册资本币种"] = "未知"
d.loc[cap.str.contains("万元"), "注册资本币种"] = "万元"
d.loc[cap.str.contains("万美元"), "注册资本币种"] = "万美元"
d.loc[cap.str.contains("人民币"), "注册资本币种"] = "万元"

d["成立年"] = pd.to_datetime(d["成立日期"], errors="coerce").dt.year
d["代码前2位"] = d["统一社会信用代码"].fillna("").astype(str).str[:2]
d["代码校验"] = d["统一社会信用代码"].map(lambda x: uscc_ok(uscc_norm(x)) if x and x != "-" else False)
d["名称含殡葬陵墓"] = nm.str.contains("殡|葬|陵园|公墓|墓")
d["参保人数数值"] = pd.to_numeric(d["参保人数"], errors="coerce")

keep = ["企业名称", "统一社会信用代码", "登记状态", "状态归并", "注销日期", "法定代表人",
        "注册资本", "注册资本数值", "注册资本币种", "成立日期", "成立年", "所属省份", "所属城市", "所属区县",
        "注册地址", "企业(机构)类型", "主体大类", "国标行业门类", "国标行业大类", "国标行业中类",
        "企查查行业门类", "参保人数", "参保人数数值", "经营范围", "曾用名", "业务分段",
        "代码前2位", "代码校验", "名称含殡葬陵墓", "_源文件"]
d[keep].to_csv(OUT, index=False, encoding="utf-8-sig")

def vc(col, n=30):
    return {str(k): int(v) for k, v in d[col].fillna("").value_counts().head(n).items()}

stat = {
    "行数": len(d), "唯一代码": int(d["统一社会信用代码"].nunique()),
    "代码异常": {"占位-": int((d["代码前2位"] == "-").sum()),
              "校验不过": int((~d["代码校验"] & (d["代码前2位"] != "-")).sum())},
    "主体大类": vc("主体大类"), "代码前2位": vc("代码前2位"),
    "状态": vc("状态归并"), "状态原始Top": vc("登记状态", 25),
    "有注销日期": int(d["注销日期"].notna().sum()),
    "注销年份": {str(k): int(v) for k, v in d["注销日期"].dropna().str[:4].value_counts().items()},
    "业务分段": vc("业务分段"), "省份": vc("所属省份", 40),
    "成立年": {str(int(k)): int(v) for k, v in d["成立年"].dropna().astype(int).value_counts().sort_index().items()},
    "注册资本币种": vc("注册资本币种"),
    "注册资本分位": {str(q): float(d.loc[d["注册资本币种"] == "万元", "注册资本数值"].quantile(q))
                  for q in [0.1, 0.25, 0.5, 0.75, 0.9, 0.99]},
    "参保人数有值": int(d["参保人数数值"].notna().sum()),
    "法定代表人Top": vc("法定代表人", 30),
    "重复码组数": int((d["统一社会信用代码"].value_counts() > 1).sum()),
    "名称无殡葬陵墓词": int((~d["名称含殡葬陵墓"]).sum()),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps(stat, ensure_ascii=False, indent=2)[:6000])
