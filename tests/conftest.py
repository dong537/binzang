"""测试公共配置：把仓库根目录与 scripts/ 加入 sys.path，并提供数据目录 fixture。"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SUMMARY = ROOT / "data" / "summary"
FULL = ROOT / "data" / "full"
DOCS = ROOT / "docs"

for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


@pytest.fixture(scope="session")
def full_dir() -> Path:
    """data/full：逐行明细（zstd parquet）。"""
    return FULL


@pytest.fixture(scope="session")
def summary_dir() -> Path:
    """data/summary：汇总指标与底稿 CSV。"""
    return SUMMARY
