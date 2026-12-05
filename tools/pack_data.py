"""把 data/ 下的大体量明细打包成 zstd parquet，写入 data/full/。

原则：
- 全部列按字符串读入，不做类型推断：统一社会信用代码的前导零、注册资本原文、
  成立日期占位符（"-"）都必须原样保留，否则回写成 CSV 会失真。
- 压缩后逐文件回验：行数、列名、随机抽样逐字段一致，任一不符即报错退出。
- 只做打包，不改动源文件，不写任何业务判断。

用法：
    python tools/pack_data.py            # 从 BINZANG_SRC 指向的项目目录打包
    BINZANG_SRC=/path/to/project python tools/pack_data.py
"""

import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = Path(os.environ.get("BINZANG_SRC", r"C:\Users\Lenovo\Desktop\search\national-eldercare-master"))
OUT_DIR = ROOT / "data" / "full"

# 个人信息脱敏：这三列是平台会员字段，不属于工商公示范围，
# 公开仓库不应分发。入库前整列剔除，其余公示字段（名称、地址、法人、经营范围）保留。
PII_COLUMNS = ["有效手机号", "更多电话", "邮箱"]

# (源文件名, 输出文件名, 说明)
TABLES = [
    ("企查查导出_r3_全量.parquet", "企查查导出_r3_全量.parquet", "企查查两批次合并源快照（已剔除联系方式列）"),
    ("殡葬_企查查明细_清洗.csv", "殡葬_企查查明细_清洗.parquet", "企查查殡葬 60,878 行清洗明细"),
    ("殡葬_平台可上架性分级.csv", "殡葬_平台可上架性分级.parquet", "60,878 行逐行可上架级别"),
    ("殡葬_代码交叉明细.csv", "殡葬_代码交叉明细.parquet", "60,566 码两库交叉明细"),
    ("工商全量_殡葬主体.csv", "工商全量_殡葬主体.parquet", "全池首扫 282,052 行命中"),
    ("工商全量_殡葬主体_扩展.csv", "工商全量_殡葬主体_扩展.parquet", "扩展重扫 366,942 行命中"),
    ("殡葬_扩展分层明细.csv", "殡葬_扩展分层明细.parquet", "366,942 行 T0-T3 分层"),
    ("殡葬_全池代码命中.csv", "殡葬_全池代码命中.parquet", "34,607 码全池存在性"),
]


def read_any(path: Path) -> pd.DataFrame:
    if path.suffix == ".parquet":
        return pd.read_parquet(path).astype(str)
    return pd.read_csv(path, dtype=str, low_memory=False, keep_default_na=False)


def verify(src: pd.DataFrame, dst: pd.DataFrame, name: str) -> None:
    if src.shape != dst.shape:
        raise SystemExit(f"{name}: 形状不一致 {src.shape} -> {dst.shape}")
    if list(src.columns) != list(dst.columns):
        raise SystemExit(f"{name}: 列名不一致")
    idx = [0, len(src) // 2, len(src) - 1]
    for i in idx:
        a = [str(v) for v in src.iloc[i].tolist()]
        b = [str(v) for v in dst.iloc[i].tolist()]
        if a != b:
            diff = [c for c, x, y in zip(src.columns, a, b) if x != y][:5]
            raise SystemExit(f"{name}: 第 {i} 行不一致，字段 {diff}")


def main() -> int:
    src_dir = Path(os.environ.get("BINZANG_SRC", DEFAULT_SRC))
    if not src_dir.exists():
        print(f"源目录不存在：{src_dir}", file=sys.stderr)
        return 2
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    total_src = total_dst = 0
    rows_total = 0
    for src_name, out_name, desc in TABLES:
        src_path = src_dir / "data" / src_name
        if not src_path.exists():
            print(f"跳过（源缺失）：{src_name}", file=sys.stderr)
            continue
        df = read_any(src_path)
        dropped = [c for c in PII_COLUMNS if c in df.columns]
        if dropped:
            df = df.drop(columns=dropped)
            print(f"  脱敏：剔除 {len(dropped)} 列 {dropped}")
        out_path = OUT_DIR / out_name
        df.to_parquet(out_path, engine="pyarrow", compression="zstd", compression_level=9, index=False)
        back = pd.read_parquet(out_path).astype(str)
        verify(df, back, out_name)
        s1, s2 = src_path.stat().st_size, out_path.stat().st_size
        total_src += s1
        total_dst += s2
        rows_total += len(df)
        print(f"{out_name:36s} {len(df):7,d} 行 x {df.shape[1]:2d} 列  "
              f"{s1/1048576:7.1f}MB -> {s2/1048576:5.1f}MB  {desc}")

    print(f"\n合计 {rows_total:,} 行；{total_src/1048576:.1f}MB -> {total_dst/1048576:.1f}MB "
          f"（{total_dst/total_src*100:.1f}%）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
