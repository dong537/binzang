"""数据契约：报告里的每个数字都必须能在 data/summary/ 里复核。

CI 的价值不在"跑得过"，而在这份数据最容易出错的地方会立刻变红：
分级总数闭环、分层与扫描闭环、未回收定性闭环、改名核查三维分解闭环。
"""

import csv
import json
from pathlib import Path

import pytest

SUMMARY = Path(__file__).resolve().parents[1] / "data" / "summary"


def load_json(name):
    with open(SUMMARY / name, encoding="utf-8") as f:
        return json.load(f)


def load_csv(name):
    with open(SUMMARY / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


# ---------------------------------------------------------------- 可上架性分级


@pytest.fixture(scope="module")
def plat():
    return load_json("殡葬_平台可上架性.json")


def test_platform_totals_close(plat):
    assert plat["原始行数"] == 60878
    assert plat["污染剔除"] == 21
    assert plat["干净行数"] == plat["原始行数"] - plat["污染剔除"] == 60857
    graded = plat["A_可直接发布"] + plat["B_可发布标注缺码"] + plat["C_不可发布"]
    assert graded == plat["干净行数"]


def test_c_rows_decompose(plat):
    assert sum(plat["C_明细"].values()) == plat["C_不可发布"] == 7


def test_a_grade_three_way_decomposition(plat):
    a = plat["A_可直接发布"]
    assert a == 60542
    assert sum(plat["A_状态"].values()) == a, "A 级按状态分解不等于 A 级总数"
    assert sum(plat["A_主体类型"].values()) == a, "A 级按主体类型分解不等于 A 级总数"
    assert sum(plat["A_业务分段"].values()) == a, "A 级按业务分段分解不等于 A 级总数"


def test_negative_status_is_visible(plat):
    """非存续主体必须留在 A 级但单独可见，不能被静默剔除。"""
    assert plat["A_状态"]["非存续"] == 3


def test_lead_layer_is_subset_of_a(plat):
    lead = plat["机构线索层"]
    assert lead == 3690
    assert sum(plat["机构线索层_分段"].values()) == lead
    assert lead < plat["A_可直接发布"]
    assert plat["机构线索层_范围含服务"] <= lead


def test_no_official_source_claimed(plat):
    """没有民政许可就只能报 0，不能拿工商登记冒充机构。"""
    assert plat["官方来源可核"] == 0


# ---------------------------------------------------------------- 扫描与分层


def test_scan_and_rescan_close():
    scan = load_json("殡葬_工商池扫描.json")
    ext = load_json("殡葬_扩展扫描.json")
    assert scan["扫描行数"] == ext["扫描行数"] == 265144420
    assert scan["命中"] == ext["旧命中"] == 282052, "重扫的旧信号命中必须与首扫逐行一致"
    assert ext["旧命中"] + ext["新增命中"] == 366942
    assert sum(ext["命中类型"].values()) == 366942


def test_stratification_closes():
    st = load_json("殡葬_扩展分层统计.json")
    layers = st["分层行数"]
    assert st["总行数"] == 366942
    assert sum(layers.values()) == st["总行数"]
    for name, rows in layers.items():
        assert st["分层有效码"][name] <= rows, f"{name} 有效码数不应超过行数"


def test_status_breakdown_matches_layer_totals():
    st = load_json("殡葬_扩展分层统计.json")
    for name, rows in st["分层行数"].items():
        assert sum(st["分层x状态"][name].values()) == rows, f"{name} 的状态分解与层行数不符"


def test_majority_is_name_or_supply_chain():
    st = load_json("殡葬_扩展分层统计.json")
    layers = st["分层行数"]
    share = (layers["T1名称"] + layers["T3用品"]) / st["总行数"]
    assert share > 0.9
    assert layers["T2服务"] / st["总行数"] < 0.1


# ---------------------------------------------------------------- 代码级审计


def test_code_cross_foot():
    c = load_json("殡葬_交叉分析.json")
    assert c["代码命中"] + c["代码未命中"] == c["企查查有码行"]
    assert c["其中2024年后成立"] <= c["代码未命中"]


def test_pool_audit_decomposes():
    a = load_json("殡葬_全池代码审计.json")
    assert a["全池命中码"] + a["全池完全没有"] == a["目标唯一码"]
    assert a["其中殡葬命中集内"] + a["全池有但殡葬文本未命中"] == a["全池命中码"]


def test_unrecovered_are_all_in_pool():
    """1,341 个未回收码必须全部在 2023 全池里——否则说明代码本身有问题。"""
    t = load_json("殡葬_未回收代码定向审计.json")
    assert t["目标代码"] == 1341
    assert t["全池未命中"] == 0
    assert t["全池命中"] == t["目标代码"]
    assert t["命中且2023经营范围含殡葬词_扫漏"] + t["命中且2023经营范围无殡葬词_范围变更"] == 1341


def test_recovery_four_cells_close():
    r = load_json("殡葬_扩展扫描回收交叉.json")
    cells = r["同名_回收"] + r["同名_未回收"] + r["改名_回收"] + r["改名_未回收"]
    assert cells == r["漏扫码总数"] == 2793
    assert r["回收合计"] == r["同名_回收"] + r["改名_回收"] == 1452
    assert r["未回收合计"] == r["同名_未回收"] + r["改名_未回收"] == 1341


# ---------------------------------------------------------------- 改名核查


def test_rename_audit_decomposes():
    s = load_json("殡葬_定向审计汇总.json")
    assert sum(s["终判定"].values()) == s["未回收代码"] == 1341
    assert s["省份一致"] == s["零共同前缀改名"] == 191
    assert s["成立年一致"] + s["年份不符需复核"] == 191
    assert s["资本一致"] <= s["资本可比"]
    assert sum(s["资本差异类型"].values()) == 191


# ---------------------------------------------------------------- 逐行明细


def test_detail_row_counts_match_metrics():
    assert len(load_csv("殡葬_未回收定性终表.csv")) == 1341
    assert len(load_csv("殡葬_未回收代码_全池证据.csv")) == 1341
    assert len(load_csv("殡葬_扩展扫描回收交叉.csv")) == 2793
    assert len(load_csv("殡葬_改名主体串号核查_终版.csv")) == 191


def test_verdicts_only_two_categories():
    rows = load_csv("殡葬_未回收定性终表.csv")
    verdicts = {r["终判定"] for r in rows}
    assert len(verdicts) == 2
    assert all(("扫漏" in v) or ("范围变更" in v) for v in verdicts)
    counts = {v: sum(1 for r in rows if r["终判定"] == v) for v in verdicts}
    assert sorted(counts.values()) == [15, 1326]


def test_no_duplicate_codes_in_detail():
    for name in ("殡葬_未回收定性终表.csv", "殡葬_未回收代码_全池证据.csv", "殡葬_改名主体串号核查_终版.csv"):
        codes = [r["code"] for r in load_csv(name)]
        assert len(codes) == len(set(codes)), f"{name} 存在重复代码"
