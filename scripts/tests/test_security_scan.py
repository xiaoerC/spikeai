# ruff: noqa: RUF002, S101
"""``scripts/security_scan.py`` 静态安全扫描与基线棘轮单元测试。"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.security_scan import (
    SecurityFinding,
    collect_findings,
    evaluate_against_baseline,
    load_baseline,
)


def test_sec001_detects_secrets_and_respects_allow_marker(tmp_path: Path) -> None:
    """验证 SEC001 检出 PEM、sk/ak 令牌、核心密钥与 SSH 口令，放行 .example 与 allow 标记。"""
    app_dir = tmp_path / "backend" / "src" / "app"
    app_dir.mkdir(parents=True)
    pem_line = "-----BEGIN " + "PRIVATE KEY-----\n"
    sk_val = "sk-" + "AbCdEf1234567890AbCdEf1234"
    ak_val = "ak_" + "1234567890abcdef1234"
    (app_dir / "leaks.py").write_text(
        f'PEM = "{pem_line.strip()}"\n'
        f'KEY1 = "{sk_val}"\n'
        f'KEY2 = "{ak_val}"\n'
        'JWT_CLIENT_SECRET = "super_hardcoded_client_secret_value"\n'  # security: allow
        'JWT_ADMIN_SECRET = "super_hardcoded_admin_secret_value"\n'  # security: allow
        'SPIKEAI_FERNET_KEYS = "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="\n'  # security: allow
        'SSH_PASSWORD = "ProdSshPassword99"\n'  # security: allow
        f'ALLOWED = "{sk_val}"  # security: allow\n',
        encoding="utf-8",
    )
    (tmp_path / ".env.example").write_text(
        'JWT_CLIENT_SECRET="change_me_client_jwt_secret_key_at_least_32"\n',  # security: allow
        encoding="utf-8",
    )

    findings = [f for f in collect_findings(tmp_path) if f.rule_id == "SEC001"]
    assert len(findings) == 7
    assert all(f.file_path == "backend/src/app/leaks.py" for f in findings)


def test_sec002_sec003_sec004_python_ast_checks(tmp_path: Path) -> None:
    """验证 SEC002/003/004 检出 eval/pickle/unsafe yaml/shell=True/os.system/verify=False。"""
    app_dir = tmp_path / "backend" / "src" / "app"
    app_dir.mkdir(parents=True)
    (app_dir / "danger.py").write_text(
        "import os, pickle, subprocess, yaml\n"
        "def bad(raw: bytes, text: str) -> None:\n"
        "    eval(text)\n"
        "    pickle.loads(raw)\n"
        "    yaml.load(text)\n"
        "    yaml.load(text, Loader=yaml.SafeLoader)\n"
        "    subprocess.run(['echo', 'hi'], shell=True)\n"
        "    os.system('whoami')\n"
        "    fetch('https://example.com', verify=False)\n",
        encoding="utf-8",
    )

    findings = collect_findings(tmp_path)
    by_rule: dict[str, int] = {}
    for item in findings:
        by_rule[item.rule_id] = by_rule.get(item.rule_id, 0) + 1

    assert by_rule == {"SEC002": 3, "SEC003": 2, "SEC004": 1}


def test_sec005_web_xss_in_frontend_and_admin(tmp_path: Path) -> None:
    """验证 SEC005 扫描 frontend/src 与 admin/src 未净化 dangerouslySetInnerHTML。"""
    fe_dir = tmp_path / "frontend" / "src"
    admin_dir = tmp_path / "admin" / "src"
    fe_dir.mkdir(parents=True)
    admin_dir.mkdir(parents=True)

    (fe_dir / "Bad.tsx").write_text(
        "export const Bad = ({ html }: { html: string }) => (\n"
        "  <div dangerouslySetInnerHTML={{ __html: html }} />\n"
        ");\n",
        encoding="utf-8",
    )
    (fe_dir / "Good.tsx").write_text(
        "import DOMPurify from 'dompurify';\n"
        "export const Good = ({ html }: { html: string }) => {\n"
        "  const safeHtml = DOMPurify.sanitize(html);\n"
        "  return (\n"
        "    <div>\n"
        "      <section dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(html) }} />\n"
        "      <article dangerouslySetInnerHTML={{ __html: safeHtml }} />\n"
        "    </div>\n"
        "  );\n"
        "};\n",
        encoding="utf-8",
    )
    (admin_dir / "AdminBad.tsx").write_text(
        "export const AdminBad = ({ body }: { body: string }) => (\n"
        "  <div dangerouslySetInnerHTML={{ __html: body }} />\n"
        ");\n",
        encoding="utf-8",
    )

    findings = [f for f in collect_findings(tmp_path) if f.rule_id == "SEC005"]
    assert {f.file_path for f in findings} == {
        "frontend/src/Bad.tsx",
        "admin/src/AdminBad.tsx",
    }


def test_baseline_schema_version_1_ratchet(tmp_path: Path) -> None:
    """验证 ``security_baseline.json`` 新版 ``findings`` 列表棘轮正确计算新增超限项。"""
    baseline_file = tmp_path / "security_baseline.json"
    baseline_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "findings": [
                    {"rule_id": "SEC004", "file_path": "backend/src/app/x.py", "count": 1}
                ],
            }
        ),
        encoding="utf-8",
    )
    caps = load_baseline(baseline_file)
    assert caps == {"SEC004::backend/src/app/x.py": 1}

    sample = [
        SecurityFinding("SEC004", "MEDIUM", "backend/src/app/x.py:10", "d1", "f1"),
        SecurityFinding("SEC004", "MEDIUM", "backend/src/app/x.py:20", "d2", "f2"),
    ]
    exceeded, counts = evaluate_against_baseline(sample, caps)
    assert counts == {"SEC004::backend/src/app/x.py": 2}
    assert [item.location for item in exceeded] == ["backend/src/app/x.py:20"]
