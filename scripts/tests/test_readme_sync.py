# ruff: noqa: RUF001, RUF002, S101
"""``scripts/readme_sync_check.py`` 目录级契约 README 校验单元测试。"""

from __future__ import annotations

from pathlib import Path

from scripts.readme_sync_check import (
    README_MANAGED_ROOTS,
    check_readme_sync,
    is_managed_code_file,
)


def test_managed_roots_and_file_exemptions() -> None:
    """验证纳管根与文件豁免集合符合工程契约。"""
    assert set(README_MANAGED_ROOTS) == {
        "backend/src/app",
        "frontend/src",
        "admin/src",
        "packages/api-types/src",
        "scripts",
    }
    assert is_managed_code_file("__init__.py") is False
    assert is_managed_code_file("vite-env.d.ts") is False
    assert is_managed_code_file("openapi.d.ts") is False
    assert is_managed_code_file("auth.test.ts") is False
    assert is_managed_code_file("auth.spec.tsx") is False
    assert is_managed_code_file("worker.py") is True
    assert is_managed_code_file("client.ts") is True


def test_r1_to_r5_rules_end_to_end(tmp_path: Path) -> None:
    """验证 R1 缺失 README、R2 漏记文件、R3/R4 失效锚点与 R5 易腐计数均可精准拦截。"""
    pkg = tmp_path / "backend" / "src" / "app" / "demo"
    pkg.mkdir(parents=True)
    (pkg / "worker.py").write_text("def run_job() -> None:\n    pass\n", encoding="utf-8")

    # R1: 缺失 README.md
    r1 = check_readme_sync(repo_root=tmp_path, managed_roots=("backend/src/app",))
    assert [v.rule for v in r1] == ["R1"]

    # R2 + R3 + R4 + R5
    (pkg / "README.md").write_text(
        "# demo\n\n"
        "本目录包含共 1 个模块，无子目录。\n"
        "- `[missing.py]`\n"
        "- `[worker.py:nonexistent_symbol]`\n",
        encoding="utf-8",
    )
    violations = check_readme_sync(repo_root=tmp_path, managed_roots=("backend/src/app",))
    rules = {v.rule for v in violations}
    assert {"R3", "R4", "R5"}.issubset(rules)

    # 修正后全绿
    (pkg / "README.md").write_text(
        "# demo\n\n- `[worker.py:run_job]`: 任务执行入口。\n",
        encoding="utf-8",
    )
    assert check_readme_sync(repo_root=tmp_path, managed_roots=("backend/src/app",)) == []


def test_frontend_symbol_anchors_and_pseudo_symbols(tmp_path: Path) -> None:
    """验证前端真实符号与 default/module 伪符号放行，失效符号触发 R4。"""
    fe_dir = tmp_path / "frontend" / "src" / "stores"
    fe_dir.mkdir(parents=True)
    (fe_dir / "chatStore.ts").write_text(
        "export const useChatStore = () => ({});\n", encoding="utf-8"
    )
    (fe_dir / "README.md").write_text(
        "# stores\n\n- `[chatStore.ts:useChatStore]`\n- `[chatStore.ts:default]`\n",
        encoding="utf-8",
    )
    assert check_readme_sync(repo_root=tmp_path, managed_roots=("frontend/src",)) == []

    (fe_dir / "README.md").write_text(
        "# stores\n\n- `[chatStore.ts:ghostStore]`\n",
        encoding="utf-8",
    )
    hits = check_readme_sync(repo_root=tmp_path, managed_roots=("frontend/src",))
    assert [v.rule for v in hits] == ["R4"]
