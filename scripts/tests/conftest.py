"""确保 ``scripts/tests`` 可直接导入仓库根目录下的 ``scripts.*`` 模块。"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
