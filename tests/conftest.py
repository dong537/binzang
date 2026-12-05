"""测试公共配置：把仓库根目录与 scripts/ 加入 sys.path。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
SUMMARY = ROOT / "data" / "summary"
DOCS = ROOT / "docs"

for p in (ROOT, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
