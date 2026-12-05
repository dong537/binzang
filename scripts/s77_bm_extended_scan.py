# -*- coding: utf-8 -*-
"""殡葬线扩展扫描：在 s73 基础上加入殡葬供应链长尾词（寿衣/纸火/花圈/墓碑/香烛等），
全池重扫 2.65 亿行，输出「旧信号已命中」与「新信号增量命中」两类，用于补齐 s76 审计发现的 2,793 行漏扫。
只读源目录。
"""
import os, re, csv, glob, json, time
import pyarrow.parquet as pq
import pandas as pd

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.environ.get("BINZANG_POOL", os.path.join(ROOT, "pool", "_行业分区"))
OUT = os.path.join(ROOT, "data", "工商全量_殡葬主体_扩展.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_扩展扫描.json")

# s73 旧信号
OLD_NAME = re.compile(r"殡|葬|陵园|公墓|墓地|殡仪|火化|骨灰|寝园|纪念园|塔园|生命文化|生命礼仪|人文纪念|孝堂|怀思堂|福寿园|安孝|丧葬|治丧|灵堂|奠")
OLD_BIZ = re.compile(r"殡葬|殡仪|公墓|陵园|墓地|骨灰|遗体|火化|丧葬|治丧|殡葬用品|殡葬服务|墓园|安葬|祭扫|悼念")

# 新增供应链长尾词（来自 s76 审计的 2,793 行漏扫样本）
SUPPLY = (r"寿衣|寿材|寿盒|纸火|纸扎|冥币|冥品|花圈|骨灰盒|墓碑|墓穴|灵位|牌位|"
          r"追思|悼念|香烛|纸钱|白事|丧事|孝服|孝布|守灵|出殡|下葬|迁坟|修坟|扫墓|祭祖|"
          r"殡仪用品|丧葬用品|祭奠|奠仪|灵堂|棺木|骨灰坛|骨灰瓮")
NEW_NAME = re.compile(SUPPLY)
NEW_BIZ = re.compile(SUPPLY)

COLS = ["企业名称", "统一社会信用代码", "代码有效", "经营状态", "经营状态_归并",
        "法定代表人", "注册资本_万元", "成立日期", "所属省份", "所属城市", "所属区县",
        "所属行业", "经营范围", "主体类型", "来源文件"]

files = [f for f in glob.glob(os.path.join(BASE, "**", "*.parquet"), recursive=True)
         if os.path.basename(os.path.dirname(f)) != "00_索引"]
print("parquet 文件数", len(files), flush=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)

t0 = time.time()
n_rows = n_old = n_new = 0
by_kind, by_ind_new, by_prov_new, by_status_new = {}, {}, {}, {}
with open(OUT, "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(COLS + ["命中类型", "行业目录"])
    for i, f in enumerate(files, 1):
        ind = os.path.basename(os.path.dirname(f))
        pf = pq.ParquetFile(f)
        for rg in range(pf.metadata.num_row_groups):
            t = pf.read_row_group(rg, columns=COLS).to_pandas()
            n_rows += len(t)
            nm = t["企业名称"].fillna("").astype(str)
            bz = t["经营范围"].fillna("").astype(str)
            on = nm.str.contains(OLD_NAME, regex=True)
            ob = (~on) & bz.str.contains(OLD_BIZ, regex=True)
            old = on | ob
            nn = (~old) & nm.str.contains(NEW_NAME, regex=True)
            nb = (~old) & (~nn) & bz.str.contains(NEW_BIZ, regex=True)
            sel = t[old | nn | nb].copy()
            if len(sel):
                flags = []
                for a, b, c, d in zip(on[old | nn | nb], ob[old | nn | nb], nn[old | nn | nb], nb[old | nn | nb]):
                    flags.append("旧名称" if a else ("旧业务" if b else ("新名称" if c else "新业务")))
                sel["命中类型"] = flags
                sel["行业目录"] = ind
                sel["经营范围"] = sel["经营范围"].fillna("").astype(str).str.slice(0, 400)
                sel.to_csv(fo, index=False, header=False, encoding="utf-8-sig")
                n_old += int(old.sum())
                n_new += int((nn | nb).sum())
                for k, v in pd.Series(flags).value_counts().items():
                    by_kind[str(k)] = by_kind.get(str(k), 0) + int(v)
                newsel = sel[sel["命中类型"].str.startswith("新")]
                for k, v in newsel["行业目录"].value_counts().items():
                    by_ind_new[str(k)] = by_ind_new.get(str(k), 0) + int(v)
                for k, v in newsel["所属省份"].fillna("").value_counts().items():
                    by_prov_new[str(k)] = by_prov_new.get(str(k), 0) + int(v)
                for k, v in newsel["经营状态_归并"].fillna("").value_counts().items():
                    by_status_new[str(k)] = by_status_new.get(str(k), 0) + int(v)
        if i % 400 == 0:
            print("进度 %d/%d | 扫描 %d | 旧 %d 新 %d | %.0fs" %
                  (i, len(files), n_rows, n_old, n_new, time.time() - t0), flush=True)

print("完成: 扫描 %d | 旧 %d 新 %d | %.0fs" % (n_rows, n_old, n_new, time.time() - t0), flush=True)
print("命中类型", by_kind, flush=True)
print("新增行业Top15", sorted(by_ind_new.items(), key=lambda x: -x[1])[:15], flush=True)
json.dump({"扫描行数": n_rows, "旧命中": n_old, "新增命中": n_new, "命中类型": by_kind,
           "新增行业分布": by_ind_new, "新增省份分布": by_prov_new, "新增状态分布": by_status_new,
           "耗时秒": round(time.time() - t0, 1)},
          open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
