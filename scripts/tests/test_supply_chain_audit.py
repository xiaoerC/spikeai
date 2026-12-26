# ruff: noqa: RUF002, S101
"""``scripts/supply_chain_audit.py`` 豁免清单校验与审计解析单元测试。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from scripts.supply_chain_audit import (
    AllowlistEntry,
    load_and_validate_allowlist,
    parse_pip_audit_json,
    parse_pnpm_audit_json,
)
from scripts.supply_chain_audit import (
    main as audit_main,
)


def test_allowlist_validation_active_and_expired(tmp_path: Path) -> None:
    """验证有效豁免项通过校验，过期与字段缺失条目被阻断。"""
    allowlist_path = tmp_path / "audit-allowlist.json"
    allowlist_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "entries": [
                    {
                        "cve_id": "CVE-2026-0001",
                        "package": "demo-pkg",
                        "reason": "等待上游发布补丁",
                        "expires_on": "2026-12-31",
                    },
                    {
                        "cve_id": "CVE-2025-9999",
                        "package": "old-pkg",
                        "reason": "已超时未升级",
                        "expires_on": "2025-01-01",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    entries, errors = load_and_validate_allowlist(allowlist_path, today=date(2026, 6, 1))
    assert len(entries) == 1
    assert entries[0].cve_id == "CVE-2026-0001"
    assert len(errors) == 1
    assert "CVE-2025-9999" in errors[0]


def test_parse_pnpm_and_pip_audit_json_respects_allowlist_and_severity() -> None:
    """验证 pnpm 与 pip-audit JSON 解析按严重度阈值与豁免别名过滤。"""
    allowlist = [
        AllowlistEntry(
            cve_id="CVE-2026-1111",
            package="vite",
            reason="临时受控豁免",
            expires_on=date(2027, 1, 1),
        ),
        AllowlistEntry(
            cve_id="CVE-2026-2222",
            package="starlette",
            reason="临时受控豁免",
            expires_on=date(2027, 1, 1),
        ),
    ]

    pnpm_raw = json.dumps(
        {
            "advisories": {
                "1": {
                    "module_name": "vite",
                    "cves": ["CVE-2026-1111"],
                    "severity": "high",
                    "title": "Allowlisted issue",
                },
                "2": {
                    "module_name": "lodash",
                    "cves": ["CVE-2026-3333"],
                    "severity": "moderate",
                    "title": "Below threshold",
                },
                "3": {
                    "module_name": "axios",
                    "cves": ["CVE-2026-4444"],
                    "severity": "critical",
                    "title": "Real critical issue",
                },
            }
        }
    )
    pnpm_hits = parse_pnpm_audit_json(pnpm_raw, allowlist=allowlist, min_severity="high")
    assert [(h.package, h.vuln_id) for h in pnpm_hits] == [("axios", "CVE-2026-4444")]

    pip_raw = json.dumps(
        {
            "dependencies": [
                {
                    "name": "starlette",
                    "vulns": [
                        {"id": "GHSA-xxxx", "aliases": ["CVE-2026-2222"], "description": "ok"}
                    ],
                },
                {
                    "name": "httpx",
                    "vulns": [
                        {"id": "GHSA-yyyy", "aliases": ["CVE-2026-5555"], "description": "bad"}
                    ],
                },
            ]
        }
    )
    pip_hits = parse_pip_audit_json(pip_raw, project="backend", allowlist=allowlist)
    assert [(h.package, h.vuln_id) for h in pip_hits] == [("httpx", "GHSA-yyyy")]


def test_cli_check_allowlist_only_mode(tmp_path: Path) -> None:
    """验证 ``--check-allowlist-only`` CLI 返回码与空清单行为。"""
    ok_file = tmp_path / "ok.json"
    ok_file.write_text(json.dumps({"schema_version": 1, "entries": []}), encoding="utf-8")
    assert audit_main(["--allowlist", str(ok_file), "--check-allowlist-only"]) == 0

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "entries": [
                    {
                        "cve_id": "CVE-2020-0001",
                        "package": "foo",
                        "reason": "expired",
                        "expires_on": "2020-01-01",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    assert audit_main(["--allowlist", str(bad_file), "--check-allowlist-only"]) == 1
