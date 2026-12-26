# ruff: noqa: RUF001, RUF002, S101
"""``scripts/hygiene_check.py`` 全仓卫生门禁单元测试。"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.hygiene_check import (
    check_docs_warning_abuse,
    check_explicit_any,
    check_file_size,
    check_frontend_orphans,
    check_schema_ddl,
    check_workspace_residue,
)


def test_frontend_and_admin_orphans_detection(tmp_path: Path) -> None:
    """验证 frontend/src 与 admin/src 孤儿文件可检出，被引用后放行。"""
    fe_src = tmp_path / "frontend" / "src"
    fe_src.mkdir(parents=True)
    (fe_src / "main.tsx").write_text(
        "import { used } from './used';\nconsole.log(used);\n", encoding="utf-8"
    )
    (fe_src / "used.ts").write_text("export const used = 1;\n", encoding="utf-8")
    (fe_src / "orphan.ts").write_text("export const dead = 2;\n", encoding="utf-8")

    admin_src = tmp_path / "admin" / "src"
    admin_src.mkdir(parents=True)
    (admin_src / "unusedAdmin.ts").write_text("export const x = 3;\n", encoding="utf-8")

    hits = check_frontend_orphans(tmp_path)
    locs = {item.location for item in hits}
    assert "frontend/src/orphan.ts" in locs
    assert "admin/src/unusedAdmin.ts" in locs
    assert "frontend/src/used.ts" not in locs


def test_docs_warning_abuse_detection(tmp_path: Path) -> None:
    """验证现态 docs 头部续命警告被拦截，archive 目录豁免。"""
    docs = tmp_path / "docs"
    (docs / "archive").mkdir(parents=True)
    (docs / "guide.md").write_text("# 指南\n\n> 本文档已被取代，请勿据此实施。\n", encoding="utf-8")
    (docs / "archive" / "old.md").write_text("# 归档\n\n> 本文档已被取代。\n", encoding="utf-8")

    hits = check_docs_warning_abuse(tmp_path)
    assert [item.location for item in hits] == ["docs/guide.md"]


def test_workspace_residue_whitelist(tmp_path: Path) -> None:
    """验证根目录允许白名单目录与文件放行，未受管残留被检出。"""
    (tmp_path / "backend").mkdir()
    (tmp_path / "admin").mkdir()
    (tmp_path / "runtime").mkdir()
    (tmp_path / "rogue_dir").mkdir()
    (tmp_path / "README.md").write_text("# ok\n", encoding="utf-8")
    (tmp_path / "scratch_dump.txt").write_text("noise\n", encoding="utf-8")

    hits = check_workspace_residue(tmp_path)
    locs = {item.location for item in hits}
    assert locs == {"rogue_dir/", "scratch_dump.txt"}


def test_schema_ddl_blocks_create_all_and_allows_explicit_opt_out(tmp_path: Path) -> None:
    """验证运行期 create_all 被阻断，显式 ``hygiene: allow-ddl`` 注释可豁免。"""
    app_dir = tmp_path / "backend" / "src" / "app"
    app_dir.mkdir(parents=True)
    (app_dir / "main.py").write_text(
        "def boot() -> None:\n"
        "    Base.metadata.create_all(engine)\n"
        "    Base.metadata.create_all(test_engine)  # hygiene: allow-ddl\n",
        encoding="utf-8",
    )

    hits = check_schema_ddl(tmp_path)
    assert len(hits) == 1
    assert hits[0].location == "backend/src/app/main.py:2"


def test_explicit_any_ratchet_across_frontend_and_admin(tmp_path: Path) -> None:
    """验证 frontend/src 与 admin/src 显式 any 棘轮检测与基线上限生效。"""
    fe_src = tmp_path / "frontend" / "src"
    admin_src = tmp_path / "admin" / "src"
    scripts_dir = tmp_path / "scripts"
    fe_src.mkdir(parents=True)
    admin_src.mkdir(parents=True)
    scripts_dir.mkdir(parents=True)

    (fe_src / "client.ts").write_text(
        "// const ignored: any = 1;\nexport function f(x: any): unknown { return x; }\n",
        encoding="utf-8",
    )
    (admin_src / "table.ts").write_text(
        "export const rows = ([] as any);\n",
        encoding="utf-8",
    )
    (scripts_dir / "arch_ratchet_baseline.json").write_text(
        json.dumps({"explicit_any": {"frontend/src/client.ts": 1}}),
        encoding="utf-8",
    )

    hits = check_explicit_any(tmp_path)
    assert [item.location for item in hits] == ["admin/src/table.ts"]


def test_file_size_guard_with_baseline_override(tmp_path: Path) -> None:
    """验证单文件行数超限时触发违规，基线棘轮上限可覆写。"""
    api_dir = tmp_path / "backend" / "src" / "app" / "api" / "v1"
    api_dir.mkdir(parents=True)
    (api_dir / "big_route.py").write_text("\n".join(["x = 1"] * 420) + "\n", encoding="utf-8")

    hits = check_file_size(tmp_path)
    assert [item.location for item in hits] == ["backend/src/app/api/v1/big_route.py"]

    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True)
    (scripts_dir / "arch_ratchet_baseline.json").write_text(
        json.dumps({"files": {"backend/src/app/api/v1/big_route.py": {"lines": 450}}}),
        encoding="utf-8",
    )
    assert check_file_size(tmp_path) == []
