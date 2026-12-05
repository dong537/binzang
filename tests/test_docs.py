"""文档守卫：站点入口齐全、内部链接可达、不泄露本机路径、徽章指向真实工作流。"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
WORKFLOWS = ROOT / ".github" / "workflows"

REQUIRED_DOCS = ["index.md", "METHOD.md", "CHANGELOG.md"]
REQUIRED_REPORTS = [
    "39_殡葬行业与工商库交叉分析_2026-12-02.md",
    "40_殡葬主体_信源平台上架性_2026-12-05.md",
    "37_企查查r3校对_2026-12-02.md",
]

LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
PERSONAL_PATH = re.compile(r"[A-Za-z]:\\\\?Users\\\\?|BaiduNetdiskDownload")


@pytest.mark.parametrize("name", REQUIRED_DOCS + REQUIRED_REPORTS)
def test_required_docs_exist(name):
    path = DOCS / name
    assert path.exists(), f"缺少文档 {name}"
    assert path.stat().st_size > 500, f"{name} 内容过少，可能是占位文件"


def iter_markdown():
    yield from DOCS.glob("*.md")
    yield from ROOT.glob("*.md")
    yield from (ROOT / "data").glob("*.md")
    yield from (ROOT / "scripts").glob("*.md")


@pytest.mark.parametrize("path", sorted(iter_markdown()), ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(path):
    broken = []
    for raw in LINK.findall(Path(path).read_text(encoding="utf-8")):
        if raw.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = raw.split("#", 1)[0]
        if not target:
            continue
        resolved = (Path(path).parent / target).resolve()
        if not resolved.exists():
            broken.append(raw)
    assert not broken, f"{path.name} 存在死链：{broken}"


@pytest.mark.parametrize("path", sorted(iter_markdown()), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_personal_path_leak(path):
    leak = PERSONAL_PATH.findall(Path(path).read_text(encoding="utf-8"))
    assert not leak, f"{path.name} 泄露本机路径：{leak[:2]}"


def test_badges_point_to_existing_workflows():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    badge_flows = set(re.findall(r"actions/workflows/([\w.\-]+)/badge\.svg", readme))
    assert badge_flows, "README 应至少有 CI 与 Docs 两个徽章"
    on_disk = {p.name for p in WORKFLOWS.glob("*.yml")}
    assert badge_flows <= on_disk, f"徽章指向不存在的工作流：{badge_flows - on_disk}"


def test_readme_states_the_headline_numbers():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for number in ("60,542", "60,878", "265,144,420", "366,942", "3,690"):
        assert number in readme, f"README 缺少关键数字 {number}"


def test_readme_carries_the_red_lines():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "登记主体 ≠ 机构" in readme
    assert "不能用企查查算注销率" in readme
    assert "全国殡葬企业 6 万家" in readme  # 作为禁止表述出现
