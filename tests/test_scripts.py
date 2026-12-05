"""脚本层守卫：可解析、无个人绝对路径、路径已参数化、依赖可解析。

CI 里这些脚本不会真去扫 2.65 亿行（那要 30 分钟），但它们的"可运行前提"必须成立。
"""

import ast
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SCRIPT_FILES = sorted(SCRIPTS.glob("s[78]*.py"))

PERSONAL_PATH = re.compile(r"[A-Za-z]:\\\\?Users\\\\?|BaiduNetdiskDownload")


def read(path):
    return Path(path).read_text(encoding="utf-8")


def test_scripts_present():
    names = {p.name for p in SCRIPT_FILES}
    for expected in ("s73_bm_scan_pool.py", "s77_bm_extended_scan.py", "s83_bm_platform_eligibility.py"):
        assert expected in names
    assert (SCRIPTS / "mnorm.py").exists(), "GB32100 校验模块必须随脚本一起发布"


@pytest.mark.parametrize("path", SCRIPT_FILES, ids=lambda p: p.name)
def test_script_is_valid_python(path):
    ast.parse(read(path), filename=str(path))


@pytest.mark.parametrize("path", SCRIPT_FILES, ids=lambda p: p.name)
def test_no_personal_absolute_path(path):
    leak = PERSONAL_PATH.findall(read(path))
    assert not leak, f"{path.name} 仍含本机绝对路径：{leak[:2]}"


@pytest.mark.parametrize("path", SCRIPT_FILES, ids=lambda p: p.name)
def test_root_is_parameterised(path):
    src = read(path)
    assert 'os.environ.get("BINZANG_ROOT"' in src, f"{path.name} 的 ROOT 未走环境变量"


@pytest.mark.parametrize("path", SCRIPT_FILES, ids=lambda p: p.name)
def test_top_level_imports_resolvable(path):
    tree = ast.parse(read(path))
    modules = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            modules.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    for mod in modules:
        if (SCRIPTS / f"{mod.split('.')[0]}.py").exists():
            continue
        assert importlib.util.find_spec(mod) is not None, f"{path.name} 依赖 {mod} 不可解析"


def test_pool_scanners_read_only_by_construction():
    """扫描脚本只能打开池文件读取，不能写池目录。"""
    for name in ("s73_bm_scan_pool.py", "s77_bm_extended_scan.py", "s79_bm_targeted_audit.py"):
        src = read(SCRIPTS / name)
        assert "BASE" in src
        assert not re.search(r"to_csv\(.*BASE|write_.*BASE", src), f"{name} 可能写入池目录"
