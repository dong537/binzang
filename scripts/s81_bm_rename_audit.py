# -*- coding: utf-8 -*-
"""改名主体串号核查：对零共同前缀的改名代码，用省份/成立年/资本三维比对企查查与 2023 工商池，
量化代码串号风险，输出明细与 qc JSON。
"""
import os, json
import pandas as pd

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CROSS = os.path.join(ROOT, "data", "殡葬_扩展扫描回收交叉.csv")
POOL = os.path.join(ROOT, "data", "工商全量_殡葬主体_扩展.csv")
OUT = os.path.join(ROOT, "data", "殡葬_改名主体串号核查.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_改名主体串号核查.json")

c = pd.read_csv(CROSS, dtype=str, low_memory=False)
p = pd.read_csv(POOL, dtype=str, low_memory=False)
p["池_成立年"] = p["成立日期"].fillna("").str[:4]
p = p.drop_duplicates("统一社会信用代码")[
    ["统一社会信用代码", "所属省份", "池_成立年", "注册资本_万元", "法定代表人"]].rename(
    columns={"统一社会信用代码": "code", "所属省份": "池_省份", "注册资本_万元": "池_资本万元",
             "法定代表人": "池_法定代表人"})

def prefix(a, b):
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return i

diff = c[c["名称一致"].eq("否")].copy()
diff["共同前缀"] = [prefix(str(a), str(b)) for a, b in zip(diff["企业名称"], diff["全池_企业名称"])]
zero = diff[diff["共同前缀"].eq(0)].copy()
zero = zero.merge(p, on="code", how="left")
zero["企_资本万元"] = pd.to_numeric(zero["注册资本"].fillna("").str.extract(r"([\d.]+)")[0], errors="coerce")
zero["池_资本万元"] = pd.to_numeric(zero["池_资本万元"], errors="coerce")
zero["省份一致"] = zero["所属省份"].eq(zero["池_省份"])
zero["成立年一致"] = zero["成立年"].eq(zero["池_成立年"])
zero["资本可比"] = zero["企_资本万元"].notna() & zero["池_资本万元"].notna()
zero["资本一致"] = zero["资本可比"] & (zero["企_资本万元"] - zero["池_资本万元"]).abs().le(1)
zero["三维全一致"] = zero["省份一致"] & zero["成立年一致"] & zero["资本一致"]
zero["风险"] = zero["三维全一致"].map({True: "低（三维互证）", False: "中（需复核）"})

keep = ["code", "企业名称", "全池_企业名称", "所属省份", "池_省份", "成立年", "池_成立年",
        "注册资本", "企_资本万元", "池_资本万元", "省份一致", "成立年一致", "资本一致",
        "风险", "业务分段", "全池_所属行业", "全池_状态"]
zero[keep].to_csv(OUT, index=False, encoding="utf-8-sig")

stat = {
    "名称不一致数": len(diff),
    "零共同前缀数": len(zero),
    "省份一致": int(zero["省份一致"].sum()),
    "成立年一致": int(zero["成立年一致"].sum()),
    "资本可比": int(zero["资本可比"].sum()),
    "资本一致": int(zero["资本一致"].sum()),
    "三维全一致_低风险": int(zero["三维全一致"].sum()),
    "中风险需复核": int((~zero["三维全一致"]).sum()),
    "省份不一致样例": zero.loc[~zero["省份一致"], ["企业名称", "全池_企业名称", "所属省份", "池_省份"]].head(10).to_dict("records"),
}
json.dump(stat, open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: v for k, v in stat.items() if k != "省份不一致样例"}, ensure_ascii=False, indent=2), flush=True)
print("样例", json.dumps(stat["省份不一致样例"][:5], ensure_ascii=False), flush=True)
