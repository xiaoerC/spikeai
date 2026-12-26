# ruff: noqa: S101
"""``scripts/review_diff.py`` 风险分层与测试断言防弱化单元测试。"""

from __future__ import annotations

from scripts.review_diff import (
    classify_tier,
    is_temp_residue_file,
    is_test_file,
    scan_test_diff_alerts,
)


def test_classify_tier_mapping() -> None:
    """验证 SpikeAI v2 文件路径准确映射至 Tier 1 / 2 / 3 与 Ignored。"""
    assert classify_tier("backend/src/app/core/security.py") == "tier1"
    assert classify_tier("backend/migrations/versions/0001_init.py") == "tier1"
    assert classify_tier("packages/api-types/src/index.ts") == "tier1"
    assert classify_tier("frontend/src/stores/chatStore.ts") == "tier1"
    assert classify_tier("admin/src/services/userApi.ts") == "tier1"

    assert classify_tier("backend/src/app/api/v1/health.py") == "tier2"
    assert classify_tier("frontend/src/views/Chat.tsx") == "tier2"
    assert classify_tier("admin/src/views/Users.tsx") == "tier2"
    assert classify_tier("scripts/gates.py") == "tier2"
    assert classify_tier("dev.py") == "tier2"

    assert classify_tier("README.md") == "tier3"
    assert classify_tier("backend/tests/test_health.py") == "tier3"

    assert classify_tier("packages/api-types/src/openapi.d.ts") == "ignored"
    assert classify_tier("backend/uv.lock") == "ignored"
    assert classify_tier("pnpm-lock.yaml") == "ignored"
    assert classify_tier("frontend/public/logo.png") == "ignored"


def test_scan_test_diff_alerts_catches_weakening() -> None:
    """验证扫描器检出 Python 与 TS 测试中删除的断言和新增的 skip 标记。"""
    py_diff = (
        "@@ -10,4 +10,5 @@\n"
        "-    assert resp.status_code == 200\n"
        "+@pytest.mark.skip(reason='flaky')\n"
        "+def test_later(): pass\n"
    )
    py_alerts = scan_test_diff_alerts("backend/tests/test_auth.py", py_diff)
    assert [(a.kind, a.line) for a in py_alerts] == [
        ("removed_assert", "assert resp.status_code == 200"),
        ("added_skip", "@pytest.mark.skip(reason='flaky')"),
    ]

    ts_diff = (
        "@@ -1,3 +1,3 @@\n"
        "-  expect(result).toBe(true);\n"
        "+  it.skip('broken case', () => {});\n"
    )
    ts_alerts = scan_test_diff_alerts("frontend/src/stores/auth.test.ts", ts_diff)
    assert [a.kind for a in ts_alerts] == ["removed_assert", "added_skip"]

    assert is_test_file("backend/src/app/core/security.py") is False
    assert scan_test_diff_alerts("backend/src/app/core/security.py", py_diff) == []
    assert is_temp_residue_file("backend/main.py.bak") is True
    assert is_temp_residue_file("backend/main.py") is False
