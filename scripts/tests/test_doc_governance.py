# ruff: noqa: RUF002, S101
"""``scripts/doc_governance_check.py`` 文档防漂移治理校验器单元测试。"""

from __future__ import annotations

from pathlib import Path

from scripts.doc_governance_check import (
    check_doc_governance,
    compute_doc_sync_advisories,
)


def test_d1_smoothly_allows_zero_table_phase0_baseline(tmp_path: Path) -> None:
    """验证 models/ 尚无具体业务表（0 表基线）时 D1 平滑兼容不误报。"""
    models_dir = tmp_path / "backend" / "src" / "app" / "models"
    models_dir.mkdir(parents=True)
    (models_dir / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "docs" / "architecture").mkdir(parents=True)
    (tmp_path / "docs" / "architecture" / "data-dictionary.md").write_text(
        "# 数据字典\n\n当前尚未定义业务表。\n",
        encoding="utf-8",
    )

    assert check_doc_governance(tmp_path) == []


def test_d1_detects_missing_table_column_and_count_drift(tmp_path: Path) -> None:
    """验证存在 ORM 表模型时 D1 检出漏记表、漏记列、幽灵列与表数量漂移。"""
    models_dir = tmp_path / "backend" / "src" / "app" / "models"
    models_dir.mkdir(parents=True)
    (models_dir / "user.py").write_text(
        "class User:\n"
        '    __tablename__ = "users"\n'
        "    id = mapped_column()\n"
        "    email = mapped_column()\n",
        encoding="utf-8",
    )
    arch_dir = tmp_path / "docs" / "architecture"
    arch_dir.mkdir(parents=True)
    (arch_dir / "data-dictionary.md").write_text(
        "# 2 张核心表\n\n"
        "| `users` | 用户表 | `id`, `ghost_col` |\n",
        encoding="utf-8",
    )

    hits = check_doc_governance(tmp_path)
    details = [h.detail for h in hits if h.rule == "D1"]
    assert any("漏记 ORM 列 `email`" in d for d in details)
    assert any("不存在的列 `ghost_col`" in d for d in details)
    assert any("表数量口径漂移" in d for d in details)


def test_d4_dead_links_and_file_uri_and_d5_index_completeness(tmp_path: Path) -> None:
    """验证 D4 拦截失效相对链接与 file:// URI，D5 拦截未登记 ADR 与现态文档。"""
    (tmp_path / "docs" / "adr").mkdir(parents=True)
    (tmp_path / "docs" / "architecture").mkdir(parents=True)
    (tmp_path / "docs" / "README.md").write_text(
        "# 文档索引\n\n"
        "- [损坏链接](architecture/missing.md)\n"
        "- [本机路径](file:///C:/secret.md)\n"
        "- [外部链接](https://example.com)\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "architecture" / "overview.md").write_text("# 概览\n", encoding="utf-8")
    (tmp_path / "docs" / "adr" / "README.md").write_text("# ADR 索引\n", encoding="utf-8")
    (tmp_path / "docs" / "adr" / "0001-init.md").write_text("# 0001\n", encoding="utf-8")

    hits = check_doc_governance(tmp_path)
    rules = [h.rule for h in hits]
    assert rules.count("D4") == 2
    assert rules.count("D5") == 2


def test_d6_doc_sync_advisories_and_auto_silence() -> None:
    """验证 D6 变更联动提醒正确触发，且同批修改目标文档时自动消警。"""
    advisories = compute_doc_sync_advisories(
        ["backend/src/app/core/security.py", "docker/Dockerfile.backend"]
    )
    assert {a.doc_path for a in advisories} == {
        "SECURITY.md",
        "docs/operations/production-runbook.md",
    }

    silenced = compute_doc_sync_advisories(
        ["backend/src/app/core/security.py", "SECURITY.md"]
    )
    assert silenced == []
