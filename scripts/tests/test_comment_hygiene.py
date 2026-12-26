# ruff: noqa: RUF001, S101
"""``scripts/comment_hygiene_check.py`` 源码注释现态守卫单元测试。"""

from __future__ import annotations

from pathlib import Path

from scripts.comment_hygiene_check import check_comment_hygiene


def test_detects_python_and_ts_comment_violations_and_ignores_literals(tmp_path: Path) -> None:
    """验证检出 Python/TS 注释违规且不误伤业务字符串与豁免标记。"""
    be = tmp_path / "backend" / "src" / "app"
    fe = tmp_path / "frontend" / "src"
    ad = tmp_path / "admin" / "src"
    be.mkdir(parents=True)
    fe.mkdir(parents=True)
    ad.mkdir(parents=True)

    (be / "svc.py").write_text(
        '"""2026-04-01 新增逻辑，原设计采用旧版本缓存。"""\n'
        'MSG = "2026-04-01 用户反馈：这是普通业务字符串，非注释"\n'
        "# 用户反馈：按钮太小\n"
        "# 2026-04-01 变更：受控豁免示例  # hygiene: allow-comment: fixture\n"
        "# 遵循 ISO-8601 时间戳标准 2026-04-01\n",
        encoding="utf-8",
    )
    (fe / "view.tsx").write_text(
        "// 详见 docs/plans/temp.md 阶段 1\n"
        'const label = "旧版本字段，属于前端展示文案";\n',
        encoding="utf-8",
    )
    (ad / "panel.ts").write_text(
        "/* 历史实现使用轮询，后来改为 SSE */\n"
        "export const ok = true;\n",
        encoding="utf-8",
    )

    hits = check_comment_hygiene(tmp_path)
    rules_by_file = {(h.location.rsplit(":", 1)[0], h.rule) for h in hits}
    assert ("backend/src/app/svc.py", "date_diary") in rules_by_file
    assert ("backend/src/app/svc.py", "legacy_archaeology") in rules_by_file
    assert ("backend/src/app/svc.py", "feedback_quote") in rules_by_file
    assert ("frontend/src/view.tsx", "ephemeral_plan_ref") in rules_by_file
    assert ("admin/src/panel.ts", "legacy_archaeology") in rules_by_file
    # 字符串字面量、豁免行与 ISO-8601 注释不产生违规
    assert not any(h.location.endswith(":2") and "svc.py" in h.location for h in hits)
    assert not any(h.location.endswith(":4") and "svc.py" in h.location for h in hits)
    assert not any(h.location.endswith(":5") and "svc.py" in h.location for h in hits)
    assert not any(h.location == "view.tsx:2" for h in hits)
