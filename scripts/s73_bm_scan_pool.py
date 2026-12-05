# -*- coding: utf-8 -*-
"""只读扫描 2.65 亿行工商全量池，提取殡葬相关登记主体。
输出候选 CSV + 统计 JSON；不修改源目录、不转换全量 parquet。
"""
import os, re, csv, glob, json, time
import pyarrow.parquet as pq

ROOT = os.environ.get("BINZANG_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.environ.get("BINZANG_POOL", os.path.join(ROOT, "pool", "_行业分区"))
OUT = os.path.join(ROOT, "data", "工商全量_殡葬主体.csv")
LOG = os.path.join(ROOT, "qc", "殡葬_工商池扫描.json")

# 名称强信号：殡葬主业词。注意用「陵园」而非单字「陵」，避免陵水县等误命中。
NAME_KW = re.compile(
    r"殡|葬|陵园|公墓|墓地|殡仪|火化|骨灰|寝园|纪念园|塔园|生命文化|生命礼仪|"
    r"人文纪念|孝堂|怀思堂|福寿园|安孝|丧葬|治丧|灵堂|奠"
)
# 经营范围信号
BIZ_KW = re.compile(
    r"殡葬|殡仪|公墓|陵园|墓地|骨灰|遗体|火化|丧葬|治丧|"
    r"殡葬用品|殡葬服务|墓园|安葬|祭扫|悼念"
)
# 所属行业信号
IND_KW = re.compile(r"殡葬")

COLS = ["企业名称", "统一社会信用代码", "代码有效", "经营状态", "经营状态_归并",
        "法定代表人", "注册资本_万元", "成立日期", "所属省份", "所属城市", "所属区县",
        "所属行业", "经营范围", "主体类型", "来源文件"]

files = [f for f in glob.glob(os.path.join(BASE, "**", "*.parquet"), recursive=True)
         if os.path.basename(os.path.dirname(f)) != "00_索引"]
print("parquet 文件数", len(files), flush=True)
os.makedirs(os.path.dirname(OUT), exist_ok=True)

t0 = time.time()
n_rows = n_hit = 0
hit_by = {"名称": 0, "业务": 0, "行业": 0}
by_ind, by_prov, by_status, by_year = {}, {}, {}, {}
with open(OUT, "w", encoding="utf-8-sig", newline="") as fo:
    w = csv.writer(fo)
    w.writerow(COLS + ["命中方式", "行业目录"])
    for i, f in enumerate(files, 1):
        ind = os.path.basename(os.path.dirname(f))
        pf = pq.ParquetFile(f)
        for rg in range(pf.metadata.num_row_groups):
            t = pf.read_row_group(rg, columns=COLS).to_pandas()
            n_rows += len(t)
            nm = t["企业名称"].fillna("").astype(str)
            bz = t["经营范围"].fillna("").astype(str)
            hy = t["所属行业"].fillna("").astype(str)
            hn = nm.str.contains(NAME_KW, regex=True)
            hb = (~hn) & bz.str.contains(BIZ_KW, regex=True)
            hi = (~hn) & (~hb) & hy.str.contains(IND_KW, regex=True)
            sel = t[hn | hb | hi].copy()
            if len(sel):
                flags = ["名称" if a else ("业务" if b else "行业")
                         for a, b in zip(hn[hn | hb | hi], hb[hn | hb | hi])]
                sel["命中方式"] = flags
                sel["行业目录"] = ind
                # 经营范围可能极长，截断后写出
                sel["经营范围"] = sel["经营范围"].fillna("").astype(str).str.slice(0, 400)
                sel.to_csv(fo, index=False, header=False, encoding="utf-8-sig")
                n_hit += len(sel)
                for k, v in zip(*[flags, [1] * len(flags)]):
                    hit_by[k] += v
                for k, v in sel["行业目录"].value_counts().items():
                    by_ind[str(k)] = by_ind.get(str(k), 0) + int(v)
                for k, v in sel["所属省份"].fillna("").value_counts().items():
                    by_prov[str(k)] = by_prov.get(str(k), 0) + int(v)
                for k, v in sel["经营状态_归并"].fillna("").value_counts().items():
                    by_status[str(k)] = by_status.get(str(k), 0) + int(v)
                yr = sel["成立日期"].fillna("").astype(str).str[:4]
                for k, v in yr.value_counts().items():
                    by_year[str(k)] = by_year.get(str(k), 0) + int(v)
        if i % 200 == 0:
            print("进度 %d/%d | 扫描 %d 行 | 命中 %d | %.0fs" %
                  (i, len(files), n_rows, n_hit, time.time() - t0), flush=True)

print("完成: 扫描 %d 行 | 命中 %d | %.0fs" % (n_rows, n_hit, time.time() - t0), flush=True)
print("命中方式", hit_by, flush=True)
print("行业Top15", sorted(by_ind.items(), key=lambda x: -x[1])[:15], flush=True)
json.dump({"扫描行数": n_rows, "命中": n_hit, "命中方式": hit_by,
           "行业分布": by_ind, "省份分布": by_prov, "状态分布": by_status,
           "成立年分布": by_year, "耗时秒": round(time.time() - t0, 1)},
          open(LOG, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
