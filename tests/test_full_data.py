"""data/full 全量明细的契约测试。

这些断言盯的是「数字能对上」：报告里的每个汇总值都必须能从逐行明细复算出来。
逐行明细合计 1,441,849 行，是全部结论的底稿。

未安装 pandas / pyarrow 时整组跳过（data-contract 作业只装 pytest）。
"""

import pandas as pd
import pytest

pytest.importorskip("pyarrow", reason="读取 parquet 需要 pyarrow")
pytest.importorskip("pandas", reason="读取 parquet 需要 pandas")

from scripts.mnorm import uscc_ok  # noqa: E402

# 文件名 -> (行数, 列数)
EXPECTED = {
    "企查查导出_r3_全量.parquet": (208_984, 36),
    "殡葬_企查查明细_清洗.parquet": (60_878, 30),
    "殡葬_平台可上架性分级.parquet": (60_878, 12),
    "殡葬_代码交叉明细.parquet": (60_566, 48),
    "工商全量_殡葬主体.parquet": (282_052, 17),
    "工商全量_殡葬主体_扩展.parquet": (366_942, 17),
    "殡葬_扩展分层明细.parquet": (366_942, 12),
    "殡葬_全池代码命中.parquet": (34_607, 4),
}


@pytest.fixture(scope="module")
def load(full_dir):
    cache = {}

    def _load(name):
        if name not in cache:
            cache[name] = pd.read_parquet(full_dir / name)
        return cache[name]

    return _load


@pytest.mark.parametrize("name,shape", sorted(EXPECTED.items()))
def test_shape_exact(full_dir, load, name, shape):
    path = full_dir / name
    assert path.exists(), f"{name} 缺失"
    df = load(name)
    assert (len(df), df.shape[1]) == shape, f"{name} 形状变了：{(len(df), df.shape[1])}"


def test_total_rows():
    rows = sum(r for r, _ in EXPECTED.values())
    assert rows == 1_441_849


def test_grading_partition_closes(load):
    """60,878 行必须恰好分成 A / B / C / 污染剔除 四档。"""
    df = load("殡葬_平台可上架性分级.parquet")
    counts = df["上架级别"].value_counts().to_dict()
    a = counts.get("A 可直接发布", 0)
    b = counts.get("B 可发布·标注缺码", 0)
    c = counts.get("C 不可发布", 0)
    p = counts.get("C 污染剔除", 0)
    assert (a, b, c, p) == (60_542, 308, 7, 21), counts
    assert a + b + c + p == len(df) == 60_878


def test_grading_a_has_valid_codes_only(load):
    """A 级的每一条都必须通过 GB32100 校验。"""
    df = load("殡葬_平台可上架性分级.parquet")
    a = df[df["上架级别"].eq("A 可直接发布")]
    bad = [c for c in a["统一社会信用代码"] if not uscc_ok(c)]
    assert not bad, f"A 级有 {len(bad)} 个无效码，例：{bad[:3]}"


def test_grading_b_is_missing_code_not_single_type(load):
    """B 级是「无统一社会信用代码」而非「全为个体户」。

    308 行统一社会信用代码全部为占位符 "-"；主体类型横跨国有/集体、
    企业、其他、个体工商户（老事业单位与旧登记主体最常见）。
    """
    df = load("殡葬_平台可上架性分级.parquet")
    b = df[df["上架级别"].eq("B 可发布·标注缺码")]
    assert len(b) == 308
    assert b["统一社会信用代码"].eq("-").all()
    assert b["主体大类"].nunique() >= 3, b["主体大类"].value_counts().to_dict()
    assert b["状态归并"].eq("存续").all()


def test_scan_legacy_subset_of_extended(load):
    """旧信号 282,052 行必须原样包含在扩展 366,942 行里。"""
    legacy = load("工商全量_殡葬主体.parquet")
    ext = load("工商全量_殡葬主体_扩展.parquet")
    kept = ext[~ext["命中类型"].str.startswith("新")]
    assert len(kept) == len(legacy) == 282_052
    assert set(kept["统一社会信用代码"]) == set(legacy["统一社会信用代码"])


def test_stratify_partition_closes(load):
    """366,942 行必须恰好分成 T0 / T1 / T2 / T3 四层。"""
    df = load("殡葬_扩展分层明细.parquet")
    counts = df["分层"].value_counts().to_dict()
    t1 = counts.get("T1名称", 0)
    t2 = counts.get("T2服务", 0)
    t3 = counts.get("T3用品", 0)
    t0 = counts.get("T0长文本", 0)
    assert (t1, t2, t3, t0) == (170_851, 26_800, 163_442, 5_849), counts
    assert t1 + t2 + t3 + t0 == len(df) == 366_942


def test_pool_code_hits_unique(load):
    df = load("殡葬_全池代码命中.parquet")
    assert len(df) == 34_607
    assert df["code"].is_unique


def test_platform_rows_match_cleaned(load):
    """分级表与清洗明细必须是一一对应的同一批 60,878 行。"""
    a = load("殡葬_平台可上架性分级.parquet")
    b = load("殡葬_企查查明细_清洗.parquet")
    assert len(a) == len(b) == 60_878
    assert list(a["企业名称"]) == list(b["企业名称"])


def test_source_snapshot_has_no_pii(load):
    """源快照不得携带手机号 / 电话 / 邮箱等非公示联系方式。"""
    df = load("企查查导出_r3_全量.parquet")
    for col in ("有效手机号", "更多电话", "邮箱"):
        assert col not in df.columns, f"个人信息列 {col} 不应入库"


def test_cross_table_has_known_duplicates(load):
    """交叉明细 60,566 行 / 60,555 唯一码：11 个码来自两个导出批次重复。

    这 11 个重复是已知的口径事实（11-16 养老批与 11-30 殡葬批重叠），
    不删除，因为要保留「同一企业被两次导出」的证据。
    """
    df = load("殡葬_代码交叉明细.parquet")
    assert len(df) == 60_566
    assert df["code"].nunique() == 60_555
    assert int(df["code"].duplicated().sum()) == 11
    assert not df["code"].eq("").any()
