# scripts/ 说明

## 运行顺序

链路有依赖，不能打乱：

```bash
python s73_bm_scan_pool.py        # 1 全池首扫         -> data/工商全量_殡葬主体.csv
python s74_bm_profile_qcc.py      # 2 企查查画像       -> data/殡葬_企查查明细_清洗.csv
python s75_bm_cross.py            # 3 代码交叉         -> data/殡葬_代码交叉明细.csv
python s76_bm_code_audit.py       # 4 全池代码审计     -> data/殡葬_全池代码命中.csv
python s77_bm_extended_scan.py    # 5 扩展词重扫       -> data/工商全量_殡葬主体_扩展.csv
python s78_bm_extended_cross.py   # 6 回收交叉         -> data/殡葬_扩展扫描回收交叉.csv
python s79_bm_targeted_audit.py   # 7 定向审计         -> data/殡葬_未回收代码_全池证据.csv
python s80_bm_restratify.py       # 8 重新分层         -> data/殡葬_扩展分层明细.csv
python s81_bm_rename_audit.py     # 9 改名核查         -> data/殡葬_改名主体串号核查.csv
python s82_bm_finalize_audit.py   # 10 定性汇总        -> 未回收定性终表 / 串号核查终版
python s83_bm_platform_eligibility.py  # 11 可上架性    -> data/殡葬_平台可上架性分级.csv
```

`mnorm.py` 是从养老映射流水线抽出的纯函数模块（GB32100 校验、名称归一），被 `s74`/`s75`/`s76`/`s78`/`s79`/`s83` 引用，无第三方依赖。

## 环境变量

| 变量 | 默认值 | 用途 |
|---|---|---|
| `BINZANG_ROOT` | 仓库根目录（按脚本位置推算） | 产物写入 `data/`、`qc/` |
| `BINZANG_POOL` | `$BINZANG_ROOT/pool/_行业分区` | 3,124 个 parquet 的行业分区目录 |
| `BINZANG_QCC` | `$BINZANG_ROOT/data/企查查导出_r3_全量.parquet` | 企查查合并导出（仅 `s74`） |

## 注意事项

- 扫描类脚本（`s73`/`s76`/`s77`/`s79`）只读 parquet，不写源目录、不生成全量副本；耗时 15–30 分钟，建议后台跑。
- 结果可复现：`s77` 用旧信号重扫 2.65 亿行，命中数与 `s73` 逐行一致（282,052）。若漂移，先查词表与文件集，不要怀疑数据。
- 写 Excel 的脚本（`s75`/`s78`/`s80`/`s82`/`s83`）以追加/替换 sheet 方式更新 `殡葬行业分析_2026-12-02.xlsx`，重复运行需保证该文件存在。
- `s81` 产出的 `殡葬_改名主体串号核查.csv` 是中间态（池侧省份尚未回填），最终口径以 `s82` 的 `_终版.csv` 与 `qc/殡葬_定向审计汇总.json` 为准。
