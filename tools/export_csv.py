"""把 data/full/ 下的 parquet 还原为 CSV，便于 Excel/WPS 直接打开核对。

默认导出到项目根目录 `export/`（已在 .gitignore 中忽略）。所有列按字符串写出，
不做类型转换，保证 `统一社会信用代码` 的前导零、`注册资本` 原文、`成立日期` 的
占位符 "-" 与源文件一致。

用法：
    python tools/export_csv.py                 # 全部导出到 export/
    python tools/export_csv.py --out D:/tmp    # 指定目录
    python tools/export_csv.py --only 工商全量_殡葬主体
"""

import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data" / "full"


def main() -> int:
    ap = argparse.ArgumentParser(description="data/full parquet -> CSV")
    ap.add_argument("--out", default=str(ROOT / "export"), help="导出目录，默认 export/")
    ap.add_argument("--only", default=None, help="只导出文件名包含该子串的表")
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(SRC.glob("*.parquet"))
    if args.only:
        files = [f for f in files if args.only in f.name]
    if not files:
        print(f"没有可导出的 parquet：{SRC}")
        return 1

    for f in files:
        df = pd.read_parquet(f).astype(str)
        target = out_dir / (f.stem + ".csv")
        df.to_csv(target, index=False, encoding="utf-8-sig")
        size = target.stat().st_size / 1048576
        print(f"{target.name:40s} {len(df):7,d} 行 x {df.shape[1]:2d} 列  {size:6.1f} MB")

    print(f"\n已导出 {len(files)} 个文件到 {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
