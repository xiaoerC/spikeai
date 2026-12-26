# ruff: noqa: RUF001, RUF002
"""SpikeAI v2 供应链依赖漏洞审计与时效豁免清单校验脚本。

统一校验 ``security/audit-allowlist.json`` 中每条漏洞豁免项的必填字段与有效期（过期即阻断 CI），
并封装 pnpm 工作区（官方 npm registry）与后端 ``uv.lock``（``pip-audit``）的依赖 CVE 审计。

Usage:
    python scripts/supply_chain_audit.py --check-allowlist-only
    python scripts/supply_chain_audit.py --only frontend --min-severity high
    python scripts/supply_chain_audit.py --only python
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ALLOWLIST_PATH = REPO_ROOT / "security" / "audit-allowlist.json"
NPM_OFFICIAL_REGISTRY = "https://registry.npmjs.org"
PYTHON_PROJECTS: tuple[str, ...] = ("backend",)
SEVERITY_RANK: dict[str, int] = {
    "low": 1,
    "moderate": 2,
    "medium": 2,
    "high": 3,
    "critical": 4,
}


@dataclass(frozen=True, slots=True)
class AllowlistEntry:
    """单条受控时效性漏洞豁免记录。"""

    cve_id: str
    package: str
    reason: str
    expires_on: date


@dataclass(frozen=True, slots=True)
class AuditFinding:
    """归一化后的单条依赖安全漏洞发现。"""

    ecosystem: str
    project: str
    package: str
    vuln_id: str
    severity: str
    title: str


def _resolve_tool(program: str) -> str | None:
    if sys.platform == "win32":
        for cand in (f"{program}.cmd", f"{program}.exe", program):
            found = shutil.which(cand)
            if found and not found.lower().endswith(".ps1"):
                return found
    return shutil.which(program)


def load_and_validate_allowlist(
    path: Path = DEFAULT_ALLOWLIST_PATH,
    *,
    today: date | None = None,
) -> tuple[list[AllowlistEntry], list[str]]:
    """读取并校验时效豁免清单，返回 ``(有效豁免列表, 错误列表)``。"""
    ref_today = today or datetime.now(tz=UTC).date()
    if not path.is_file():
        return [], [f"豁免清单文件不存在: {path}"]
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [], [f"豁免清单 JSON 解析失败: {exc}"]

    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
        return [], ["豁免清单格式错误：缺少顶层 entries 数组"]

    valid_entries: list[AllowlistEntry] = []
    errors: list[str] = []
    for idx, item in enumerate(raw["entries"]):
        if not isinstance(item, dict):
            errors.append(f"entries[{idx}] 必须为 JSON 对象")
            continue
        cve_id = str(item.get("cve_id") or "").strip()
        package = str(item.get("package") or "").strip()
        reason = str(item.get("reason") or "").strip()
        expires_raw = str(item.get("expires_on") or "").strip()
        if not cve_id or not package or not reason or not expires_raw:
            errors.append(f"entries[{idx}] 缺少必填字段（cve_id / package / reason / expires_on）")
            continue
        try:
            expires_on = date.fromisoformat(expires_raw)
        except ValueError:
            errors.append(f"entries[{idx}] expires_on 日期格式非法（须 YYYY-MM-DD）: {expires_raw}")
            continue
        if expires_on < ref_today:
            errors.append(
                f"豁免项已过期: {cve_id} ({package}) 于 {expires_on.isoformat()} 到期"
                f"（当前 {ref_today.isoformat()}）"
            )
            continue
        valid_entries.append(
            AllowlistEntry(
                cve_id=cve_id,
                package=package,
                reason=reason,
                expires_on=expires_on,
            )
        )
    return valid_entries, errors


def _is_allowlisted(finding: AuditFinding, allowlist: list[AllowlistEntry]) -> bool:
    vid = finding.vuln_id.lower()
    pkg = finding.package.lower()
    return any(
        entry.cve_id.lower() == vid and (entry.package == "*" or entry.package.lower() == pkg)
        for entry in allowlist
    )


def _meets_severity(severity: str, min_severity: str) -> bool:
    return SEVERITY_RANK.get(severity.strip().lower(), 3) >= SEVERITY_RANK.get(
        min_severity.strip().lower(), 3
    )


def parse_pnpm_audit_json(
    raw_text: str,
    *,
    allowlist: list[AllowlistEntry],
    min_severity: str = "high",
    project: str = "workspace",
) -> list[AuditFinding]:
    """解析 ``pnpm audit --json`` 输出并按豁免清单与严重度过滤。"""
    if not raw_text.strip():
        return []
    data: object = json.loads(raw_text)
    if not isinstance(data, dict):
        return []

    findings: list[AuditFinding] = []
    advisories = data.get("advisories")
    if isinstance(advisories, dict):
        for adv_key, adv in advisories.items():
            if not isinstance(adv, dict):
                continue
            cves = adv.get("cves")
            vuln_id = (
                str(cves[0]).strip()
                if isinstance(cves, list) and cves
                else str(adv.get("github_advisory_id") or adv_key).strip()
            )
            finding = AuditFinding(
                ecosystem="npm",
                project=project,
                package=str(adv.get("module_name") or "unknown").strip(),
                vuln_id=vuln_id,
                severity=str(adv.get("severity") or "high").strip().lower(),
                title=str(adv.get("title") or "").strip(),
            )
            if _meets_severity(finding.severity, min_severity) and not _is_allowlisted(
                finding, allowlist
            ):
                findings.append(finding)
        return findings

    vulnerabilities = data.get("vulnerabilities")
    if isinstance(vulnerabilities, dict):
        for pkg_name, vuln in vulnerabilities.items():
            if not isinstance(vuln, dict):
                continue
            severity = str(vuln.get("severity") or "high").strip().lower()
            via = vuln.get("via")
            via_list = via if isinstance(via, list) else []
            for item in via_list:
                if not isinstance(item, dict):
                    continue
                vuln_id = str(item.get("source") or item.get("url") or pkg_name).strip()
                finding = AuditFinding(
                    ecosystem="npm",
                    project=project,
                    package=str(pkg_name).strip(),
                    vuln_id=vuln_id,
                    severity=str(item.get("severity") or severity).strip().lower(),
                    title=str(item.get("title") or "").strip(),
                )
                if _meets_severity(finding.severity, min_severity) and not _is_allowlisted(
                    finding, allowlist
                ):
                    findings.append(finding)
    return findings


def parse_pip_audit_json(
    raw_text: str,
    *,
    project: str,
    allowlist: list[AllowlistEntry],
) -> list[AuditFinding]:
    """解析 ``pip-audit`` JSON 输出并过滤有效豁免项。"""
    if not raw_text.strip():
        return []
    data: object = json.loads(raw_text)
    deps: list[object]
    if isinstance(data, dict) and isinstance(data.get("dependencies"), list):
        deps = data["dependencies"]
    elif isinstance(data, list):
        deps = data
    else:
        return []

    findings: list[AuditFinding] = []
    for dep in deps:
        if not isinstance(dep, dict):
            continue
        pkg_name = str(dep.get("name") or "unknown").strip()
        raw_vulns = dep.get("vulns")
        if not isinstance(raw_vulns, list):
            continue
        for vuln in raw_vulns:
            if not isinstance(vuln, dict):
                continue
            vuln_id = str(vuln.get("id") or "").strip()
            raw_aliases = vuln.get("aliases")
            aliases = (
                [str(a).strip() for a in raw_aliases if str(a).strip()]
                if isinstance(raw_aliases, list)
                else []
            )
            all_ids = [vuln_id, *aliases]
            finding = AuditFinding(
                ecosystem="pypi",
                project=project,
                package=pkg_name,
                vuln_id=vuln_id or (aliases[0] if aliases else "UNKNOWN"),
                severity="high",
                title=str(vuln.get("description") or "")[:160].strip(),
            )
            matched_allow = any(
                _is_allowlisted(
                    AuditFinding(
                        ecosystem=finding.ecosystem,
                        project=finding.project,
                        package=finding.package,
                        vuln_id=cand_id,
                        severity=finding.severity,
                        title=finding.title,
                    ),
                    allowlist,
                )
                for cand_id in all_ids
                if cand_id
            )
            if not matched_allow:
                findings.append(finding)
    return findings


def audit_pnpm_workspace(
    repo_root: Path,
    *,
    allowlist: list[AllowlistEntry],
    min_severity: str = "high",
) -> tuple[list[AuditFinding], list[str]]:
    """执行 pnpm 工作区依赖漏洞审计（显式锁定官方 npm registry）。"""
    pnpm_bin = _resolve_tool("pnpm")
    if pnpm_bin is None:
        return [], ["未找到 pnpm 可执行文件，跳过前端依赖审计"]
    target_dir = repo_root if (repo_root / "pnpm-lock.yaml").is_file() else repo_root / "frontend"
    if not (target_dir / "pnpm-lock.yaml").is_file():
        return [], [f"未找到 pnpm-lock.yaml，跳过 pnpm 审计: {target_dir}"]

    cmd = [
        pnpm_bin,
        "audit",
        f"--registry={NPM_OFFICIAL_REGISTRY}",
        f"--audit-level={min_severity}",
        "--json",
    ]
    proc = subprocess.run(  # noqa: S603
        cmd,
        cwd=str(target_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    output = proc.stdout.strip()
    if not output:
        err = proc.stderr.strip() or f"pnpm audit 退出码 {proc.returncode}"
        return [], [f"pnpm audit 无 JSON 输出: {err[:240]}"]
    try:
        return (
            parse_pnpm_audit_json(output, allowlist=allowlist, min_severity=min_severity),
            [],
        )
    except ValueError as exc:
        return [], [f"pnpm audit JSON 解析失败: {exc}"]


def _resolve_pip_audit_command() -> list[str] | None:
    pip_audit_bin = _resolve_tool("pip-audit")
    if pip_audit_bin is not None:
        return [pip_audit_bin]
    uvx_bin = _resolve_tool("uvx")
    if uvx_bin is not None:
        return [uvx_bin, "--from", "pip-audit", "pip-audit"]
    return None


def audit_python_uv_projects(
    repo_root: Path,
    *,
    allowlist: list[AllowlistEntry],
) -> tuple[list[AuditFinding], list[str]]:
    """导出 Python ``uv.lock`` 冻结清单并交由 ``pip-audit`` 审计已知 CVE。"""
    uv_bin = _resolve_tool("uv")
    pip_audit_cmd = _resolve_pip_audit_command()
    if uv_bin is None or pip_audit_cmd is None:
        return [], ["缺少 uv 或 pip-audit/uvx 工具，跳过 Python CVE 审计"]

    findings: list[AuditFinding] = []
    warnings: list[str] = []
    with tempfile.TemporaryDirectory(prefix="spikeai-audit-") as tmp_dir:
        tmp_path = Path(tmp_dir)
        for rel_proj in PYTHON_PROJECTS:
            proj_dir = repo_root / rel_proj
            if not (proj_dir / "uv.lock").is_file():
                warnings.append(f"缺少锁文件，跳过: {rel_proj}/uv.lock")
                continue
            req_file = tmp_path / f"{rel_proj.replace('/', '_')}.requirements.txt"
            export_proc = subprocess.run(  # noqa: S603
                [
                    uv_bin,
                    "export",
                    "--project",
                    str(proj_dir),
                    "--frozen",
                    "--no-hashes",
                    "--no-dev",
                    "--no-emit-project",
                    "-o",
                    str(req_file),
                ],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
            if export_proc.returncode != 0:
                err_msg = (export_proc.stderr or export_proc.stdout).strip()[:200]
                warnings.append(f"uv export 失败 ({rel_proj}): {err_msg}")
                continue
            audit_proc = subprocess.run(  # noqa: S603
                [*pip_audit_cmd, "-r", str(req_file), "-f", "json", "--progress-spinner", "off"],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                check=False,
            )
            if not audit_proc.stdout.strip():
                warnings.append(
                    f"pip-audit 未返回结果 ({rel_proj}): {(audit_proc.stderr or '').strip()[:200]}"
                )
                continue
            try:
                findings.extend(
                    parse_pip_audit_json(audit_proc.stdout, project=rel_proj, allowlist=allowlist)
                )
            except ValueError as exc:
                warnings.append(f"pip-audit JSON 解析失败 ({rel_proj}): {exc}")
    return findings, warnings


def main(argv: list[str] | None = None) -> int:
    """命令行入口：执行豁免清单有效期强校验及可选跨栈 CVE 审计。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="SpikeAI v2 供应链依赖审计与豁免校验器")
    parser.add_argument(
        "--allowlist",
        type=Path,
        default=DEFAULT_ALLOWLIST_PATH,
        help="时效豁免清单路径（默认 security/audit-allowlist.json）",
    )
    parser.add_argument(
        "--check-allowlist-only",
        action="store_true",
        help="仅校验豁免清单格式与到期日（离线门禁）",
    )
    parser.add_argument(
        "--only",
        choices=("all", "frontend", "python"),
        default="all",
        help="指定审计范围（默认 all）",
    )
    parser.add_argument(
        "--min-severity",
        choices=("low", "moderate", "high", "critical"),
        default="high",
        help="前端最低告警严重度阈值（默认 high）",
    )
    parser.add_argument(
        "--strict-tools",
        action="store_true",
        help="工具缺失或上游审计接口不可达时直接失败退出",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式汇总")
    args = parser.parse_args(argv)

    allowlist, allowlist_errors = load_and_validate_allowlist(args.allowlist)
    if allowlist_errors:
        if args.json:
            print(
                json.dumps(
                    {"ok": False, "allowlist_errors": allowlist_errors}, ensure_ascii=False
                )
            )
        else:
            for err in allowlist_errors:
                print(f"[FAIL] allowlist: {err}")
        return 1

    if args.check_allowlist_only:
        if args.json:
            print(
                json.dumps(
                    {"ok": True, "active_allowlist_count": len(allowlist)}, ensure_ascii=False
                )
            )
        else:
            print(
                f"[OK]   allowlist: {args.allowlist} 校验通过"
                f"（有效豁免 {len(allowlist)} 条，无过期项）"
            )
        return 0

    all_findings: list[AuditFinding] = []
    all_warnings: list[str] = []
    if args.only in ("all", "frontend"):
        fe_findings, fe_warns = audit_pnpm_workspace(
            REPO_ROOT, allowlist=allowlist, min_severity=args.min_severity
        )
        all_findings.extend(fe_findings)
        all_warnings.extend(fe_warns)
    if args.only in ("all", "python"):
        py_findings, py_warns = audit_python_uv_projects(REPO_ROOT, allowlist=allowlist)
        all_findings.extend(py_findings)
        all_warnings.extend(py_warns)

    if args.json:
        payload = {
            "ok": not all_findings and (not args.strict_tools or not all_warnings),
            "findings": [
                {
                    "ecosystem": f.ecosystem,
                    "project": f.project,
                    "package": f.package,
                    "vuln_id": f.vuln_id,
                    "severity": f.severity,
                    "title": f.title,
                }
                for f in all_findings
            ],
            "warnings": all_warnings,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for warn in all_warnings:
            print(f"[WARN] {warn}")
        for item in all_findings:
            print(
                f"[FAIL] [{item.ecosystem}:{item.project}] {item.package} "
                f"{item.vuln_id} ({item.severity}) {item.title}"
            )
        if not all_findings:
            print(f"[OK]   supply-chain: 审计通过（范围={args.only}，未发现未豁免高危漏洞）")

    if all_findings or (args.strict_tools and all_warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
