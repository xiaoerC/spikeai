# ruff: noqa: RUF002, S101
"""``scripts/gates.py`` 路由、过滤与精简输出单元测试。"""

from __future__ import annotations

import pytest

from scripts.gates import (
    GATES,
    Gate,
    _compact_failure_excerpt,
    _is_ocr_ignorable_file,
    _ocr_advisory,
    _select_fast_gates,
)
from scripts.gates import (
    main as gates_main,
)


def test_required_gates_registered() -> None:
    """校验静态、测试、构建与卫生四类权威门禁项均已注册。"""
    names = {g.name for g in GATES}
    expected = {
        "backend: ruff",
        "backend: mypy",
        "scripts: ruff",
        "scripts: mypy",
        "frontend: typecheck",
        "frontend: biome",
        "frontend: lint:ui",
        "admin: typecheck",
        "admin: biome",
        "admin: lint:ui",
        "contract: openapi",
        "repo: security",
        "backend: pytest",
        "scripts: pytest",
        "frontend: test:unit",
        "admin: test:unit",
        "frontend: build",
        "admin: build",
        "repo: hygiene",
    }
    assert expected.issubset(names)


def test_ocr_ignorable_and_advisory_filtering() -> None:
    """验证目录 README、测试与包占位文件不触发高风险建议，核心安全与资金路径可命中。"""
    assert _is_ocr_ignorable_file("backend/src/app/core/README.md") is True
    assert _is_ocr_ignorable_file("frontend/src/stores/authStore.test.ts") is True
    assert _is_ocr_ignorable_file("backend/src/app/core/__init__.py") is True
    assert _is_ocr_ignorable_file("backend/src/app/core/security.py") is False

    matched = _ocr_advisory(
        [
            "backend/src/app/core/README.md",
            "frontend/src/stores/authStore.test.ts",
            "backend/src/app/core/security.py",
            "backend/src/app/services/wallet_service.py",
            "admin/src/stores/adminAuth.ts",
            "README.md",
        ]
    )
    assert matched == [
        "backend/src/app/core/security.py",
        "backend/src/app/services/wallet_service.py",
        "admin/src/stores/adminAuth.ts",
    ]


def test_select_fast_gates_routes_by_changed_scope() -> None:
    """验证 fast 门禁按改动目录精准路由至对应端，且始终保留 security 与 hygiene。"""
    admin_names = [g.name for g in _select_fast_gates(["admin/src/views/Dashboard.tsx"])]
    assert "admin: biome" in admin_names
    assert "admin: lint:ui" in admin_names
    assert "admin: typecheck" in admin_names
    assert "frontend: typecheck" not in admin_names
    assert "repo: security" in admin_names
    assert "repo: hygiene" in admin_names

    api_names = [g.name for g in _select_fast_gates(["backend/src/app/api/v1/health.py"])]
    assert "backend: ruff" in api_names
    assert "backend: mypy" in api_names
    assert "contract: openapi" in api_names

    script_names = [g.name for g in _select_fast_gates(["scripts/gates.py"])]
    assert "scripts: ruff" in script_names
    assert "scripts: mypy" in script_names
    assert "scripts: pytest" in script_names


def test_compact_failure_excerpt_strips_ansi_and_noise() -> None:
    """验证 ``--agent`` 日志压缩器剔除 ANSI 转义、act 模板噪音并按上限截断。"""
    raw = "\n".join(
        [
            "\x1b[31mFAIL src/demo.test.tsx\x1b[0m",
            "An update to Demo inside a test was not wrapped in act(...).",
            "When testing, code that causes React state updates should be wrapped into act(...):",
            "act(() => {",
            "/* fire events that update state */",
            "});",
            *[f"Error line {i}" for i in range(1, 25)],
        ]
    )
    compact = _compact_failure_excerpt(raw, max_lines=5)
    lines = compact.splitlines()
    assert lines[0] == "FAIL src/demo.test.tsx"
    assert "act(...)" not in compact
    assert lines[-1] == "... (20 lines omitted)"


def test_agent_mode_single_line_pass_and_only_filter(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """验证 ``--agent`` 与 ``--only scripts`` 协同过滤并输出单行通过摘要。"""
    monkeypatch.setattr(
        "scripts.gates.GATES",
        [
            Gate(name="scripts: ruff", group="static", cwd=".", cmd=["true"]),
            Gate(name="backend: ruff", group="static", cwd="backend", cmd=["true"]),
        ],
    )
    monkeypatch.setattr("scripts.gates.run_gate", lambda _gate: (True, 0.2, ""))
    rc = gates_main(["static", "--only", "scripts", "--agent"])
    captured = capsys.readouterr().out.strip().splitlines()
    assert rc == 0
    assert len(captured) == 1
    assert captured[0].startswith("PASS static:scripts 1/1 (")


def test_fast_agent_mode_emits_doc_sync_advisory(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """验证 ``fast --agent`` 命中核心安全代码改动时输出 ``DOC_SYNC`` 提醒。"""
    monkeypatch.setattr(
        "scripts.gates._changed_files",
        lambda: ["backend/src/app/core/security.py"],
    )
    monkeypatch.setattr(
        "scripts.gates._select_fast_gates",
        lambda _changed: [Gate(name="repo: hygiene", group="hygiene", cwd=".", cmd=["true"])],
    )
    monkeypatch.setattr("scripts.gates.run_gate", lambda _gate: (True, 0.1, ""))
    rc = gates_main(["fast", "--agent"])
    captured = capsys.readouterr().out.strip().splitlines()
    assert rc == 0
    assert any(line == "DOC_SYNC: SECURITY.md" for line in captured)
