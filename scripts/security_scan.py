# ruff: noqa: RUF001, RUF002
"""SpikeAI v2 零依赖确定性静态安全扫描器（支持基线棘轮防退化）。

检查五类高置信度安全红线：
- SEC001: PEM 私钥块、``sk-...`` / ``ak_...`` / AWS / GitHub 令牌、硬编码 ``JWT_CLIENT_SECRET`` /
  ``JWT_ADMIN_SECRET`` / ``SPIKEAI_FERNET_KEYS`` 及硬编码 SSH 口令；
- SEC002: 危险动态执行与反序列化（``eval`` / ``exec`` / ``pickle`` / 不安全 ``yaml.load``）；
- SEC003: 命令注入风险（``subprocess(..., shell=True)`` / ``os.system``）；
- SEC004: 禁用 TLS 证书校验（``verify=False``）；
- SEC005: ``frontend/src`` 与 ``admin/src`` 未经 ``DOMPurify.sanitize`` 净化的危险 HTML 注入。

Usage:
    python scripts/security_scan.py --strict
    python scripts/security_scan.py --json
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
BASELINE_PATH: Final[Path] = REPO_ROOT / "scripts" / "security_baseline.json"

_IGNORE_PARTS: Final[frozenset[str]] = frozenset(
    {
        ".git",
        ".venv",
        "node_modules",
        "dist",
        "__pycache__",
        ".codegraph",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "coverage",
    }
)

_ALLOW_MARKER: Final[str] = "security: allow"

_SECRET_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "PEM 私钥块",
        re.compile(r"-----BEGIN " + r"(?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"),
    ),
    ("OpenAI/DeepSeek 风格密钥", re.compile(r"""['"]sk-[A-Za-z0-9_-]{20,}['"]""")),
    ("AccessKey 风格密钥", re.compile(r"""['"]ak_[A-Za-z0-9_-]{16,}['"]""")),
    ("AWS Access Key", re.compile(r"""['"]AKIA[0-9A-Z]{16}['"]""")),
    ("GitHub PAT", re.compile(r"""['"]ghp_[A-Za-z0-9]{30,}['"]""")),
    (
        "SpikeAI 核心密钥硬编码字面量",
        re.compile(
            r"""\b(?:JWT_CLIENT_SECRET|JWT_ADMIN_SECRET|SPIKEAI_FERNET_KEYS)\s*=\s*['"][^'"]{12,}['"]"""
        ),
    ),
    (
        "硬编码 SSH 口令",
        re.compile(
            r"""(?:\b(?:SSH_PASSWORD|SSH_PASS|SERVER_SSH_PASSWORD)\s*=\s*['"][^'"]{6,}['"]"""
            r"""|\bconnect\([^)\n]{0,160}\bpassword\s*=\s*['"][^'"]{6,}['"])"""
        ),
    ),
)

_DANGEROUS_HTML_START_RE: Final[re.Pattern[str]] = re.compile(
    r"dangerouslySetInnerHTML\s*=\s*\{\{"
)
_HTML_PROP_RE: Final[re.Pattern[str]] = re.compile(r"^\s*__html\s*:\s*([\s\S]+)$")
_DIRECT_DOMPURIFY_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:DOMPurify|purify)\.sanitize\s*\("
)
_IDENT_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")

_PYTHON_PROD_ROOTS: Final[tuple[str, ...]] = (
    "backend/src",
    "backend/scripts",
    "scripts",
)
_PYTHON_ROOT_FILES: Final[tuple[str, ...]] = ("dev.py",)
_WEB_PROD_ROOTS: Final[tuple[str, ...]] = ("frontend/src", "admin/src")


@dataclass(frozen=True)
class SecurityFinding:
    """单条静态安全扫描发现项。"""

    rule_id: str
    severity: str
    location: str
    detail: str
    fix: str

    @property
    def file_path(self) -> str:
        """返回剥离行号后的仓库相对文件路径。"""
        return self.location.rsplit(":", 1)[0]


def _should_skip_path(path: Path) -> bool:
    return any(part in _IGNORE_PARTS for part in path.parts)


def _iter_files(root: Path, *, exts: set[str]) -> list[Path]:
    matched: list[Path] = []
    if not root.is_dir():
        return matched
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _IGNORE_PARTS)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if p.suffix in exts:
                matched.append(p)
    return matched


def _is_real_env_file(path: Path) -> bool:
    """判断是否为真实本地 ``.env`` 文件（仅放行 ``*.example`` 模板）。"""
    return (
        path.name == ".env" or path.name.startswith(".env.")
    ) and not path.name.endswith(".example")


def _tracked_secret_candidates(repo_root: Path, exts: set[str]) -> list[Path]:
    git_bin = shutil.which("git")
    if git_bin is None or not (repo_root / ".git").exists():
        return [p for p in _iter_files(repo_root, exts=exts) if not _is_real_env_file(p)]
    try:
        tracked_out = subprocess.run(  # noqa: S603
            [git_bin, "ls-files"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        ).stdout
        untracked_proc = subprocess.run(  # noqa: S603
            [git_bin, "ls-files", "--others", "--exclude-standard"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        raw_rels = tracked_out.splitlines()
        if untracked_proc.returncode == 0:
            raw_rels.extend(untracked_proc.stdout.splitlines())
        candidates: list[Path] = []
        seen: set[Path] = set()
        for rel in raw_rels:
            if not rel.strip():
                continue
            p = repo_root / rel
            if (
                p not in seen
                and p.is_file()
                and not _should_skip_path(p)
                and not _is_real_env_file(p)
                and p.suffix in exts
            ):
                seen.add(p)
                candidates.append(p)
        return sorted(candidates)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in _iter_files(repo_root, exts=exts) if not _is_real_env_file(p)]


def _scan_secrets(repo_root: Path) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    scan_exts = {
        ".py",
        ".ts",
        ".tsx",
        ".js",
        ".mjs",
        ".yml",
        ".yaml",
        ".json",
        ".toml",
        ".env",
    }
    for path in _tracked_secret_candidates(repo_root, scan_exts):
        if _is_real_env_file(path):
            continue
        rel = path.relative_to(repo_root).as_posix()
        if (
            rel.endswith((".example", ".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx"))
            or rel.startswith(".github/workflows/")
            or "/__tests__/" in rel
        ):
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            if _ALLOW_MARKER in line:
                continue
            for label, pat in _SECRET_PATTERNS:
                if pat.search(line):
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC001",
                            severity="HIGH",
                            location=f"{rel}:{lineno}",
                            detail=f"疑似硬编码敏感凭据（{label}）",
                            fix="移入环境变量或密钥管理器；受控测试占位符须标注 `security: allow`",
                        )
                    )
                    break
    return findings


def _call_name(node: ast.Call) -> str:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        if isinstance(node.func.value, ast.Name):
            return f"{node.func.value.id}.{node.func.attr}"
        return f".{node.func.attr}"
    return ""


def _iter_python_targets(repo_root: Path) -> list[Path]:
    targets: list[Path] = []
    for root_file in _PYTHON_ROOT_FILES:
        candidate = repo_root / root_file
        if candidate.is_file():
            targets.append(candidate)
    for root_rel in _PYTHON_PROD_ROOTS:
        base = repo_root / root_rel
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if not _should_skip_path(path):
                targets.append(path)
    return targets


def _scan_python_ast(repo_root: Path) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for path in _iter_python_targets(repo_root):
        rel = path.relative_to(repo_root).as_posix()
        try:
            source = path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(path))
        except (OSError, SyntaxError):
            continue
        lines = source.splitlines()

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            lineno = node.lineno
            line_text = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
            if _ALLOW_MARKER in line_text:
                continue

            name = _call_name(node)
            if name in {"eval", "exec", "pickle.loads", "pickle.load"}:
                findings.append(
                    SecurityFinding(
                        rule_id="SEC002",
                        severity="HIGH",
                        location=f"{rel}:{lineno}",
                        detail=f"高危动态执行或反序列化调用 `{name}(...)`",
                        fix="改用安全解析（ast.literal_eval / json.loads）或显式白名单分发",
                    )
                )
            elif name == "yaml.load":
                has_safe_loader = any(
                    kw.arg == "Loader"
                    and isinstance(kw.value, (ast.Name, ast.Attribute))
                    and "SafeLoader" in ast.unparse(kw.value)
                    for kw in node.keywords
                )
                if not has_safe_loader:
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC002",
                            severity="HIGH",
                            location=f"{rel}:{lineno}",
                            detail="使用未指定 SafeLoader 的 `yaml.load(...)`",
                            fix="替换为 `yaml.safe_load(...)`",
                        )
                    )

            if name == "os.system" or (
                name.startswith("subprocess.")
                and any(
                    kw.arg == "shell"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is True
                    for kw in node.keywords
                )
            ):
                findings.append(
                    SecurityFinding(
                        rule_id="SEC003",
                        severity="HIGH",
                        location=f"{rel}:{lineno}",
                        detail=f"存在命令注入风险的调用 `{name}`（shell=True）",
                        fix="使用参数列表传参并保持 shell=False",
                    )
                )

            for kw in node.keywords:
                if (
                    kw.arg == "verify"
                    and isinstance(kw.value, ast.Constant)
                    and kw.value.value is False
                ):
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC004",
                            severity="MEDIUM",
                            location=f"{rel}:{lineno}",
                            detail="显式禁用 TLS 证书校验（verify=False）",
                            fix="启用证书校验或传入受信 CA 证书路径；豁免须注明 `security: allow`",
                        )
                    )
                    break
    return findings


def _extract_dangerous_html_blocks(content: str) -> list[tuple[int, int, str]]:
    """提取所有 ``dangerouslySetInnerHTML={{ ... }}`` 代码块（支持多行与嵌套大括号）。"""
    blocks: list[tuple[int, int, str]] = []
    n = len(content)
    for match in _DANGEROUS_HTML_START_RE.finditer(content):
        start = match.start()
        idx = match.end()
        depth = 2
        while idx < n and depth > 0:
            ch = content[idx]
            if ch in {"'", '"', "`"}:
                quote = ch
                idx += 1
                while idx < n:
                    c = content[idx]
                    if c == "\\":
                        idx += 2
                        continue
                    if c == quote:
                        idx += 1
                        break
                    idx += 1
                continue
            if content.startswith("//", idx):
                nl = content.find("\n", idx)
                idx = n if nl == -1 else nl + 1
                continue
            if content.startswith("/*", idx):
                end_c = content.find("*/", idx + 2)
                idx = n if end_c == -1 else end_c + 2
                continue
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            idx += 1
        if depth == 0:
            blocks.append((start, idx, content[match.end() : idx - 2]))
    return blocks


def _is_expr_strictly_sanitized(expr: str, content: str, block_start: int) -> bool:
    """校验 ``__html`` 表达式是否经 ``DOMPurify.sanitize(...)`` 显式净化。"""
    cleaned = expr.strip().rstrip(",").strip()
    if _DIRECT_DOMPURIFY_RE.search(cleaned):
        return True
    if _IDENT_RE.fullmatch(cleaned):
        prefix = content[:block_start]
        assign_pat = re.compile(
            rf"(?:const|let|var)\s+{re.escape(cleaned)}\b[\s\S]{{0,240}}?\b(?:DOMPurify|purify)\.sanitize\s*\("
        )
        return bool(assign_pat.search(prefix))
    return False


def _scan_web_xss(repo_root: Path) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for root_rel in _WEB_PROD_ROOTS:
        web_root = repo_root / root_rel
        if not web_root.is_dir():
            continue
        for path in sorted(web_root.rglob("*")):
            if not path.is_file() or path.suffix not in {".tsx", ".ts"}:
                continue
            if _should_skip_path(path):
                continue
            rel = path.relative_to(repo_root).as_posix()
            if "/__tests__/" in rel or rel.endswith(
                (".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx")
            ):
                continue
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            lines = content.splitlines()
            for start, end, inner in _extract_dangerous_html_blocks(content):
                lineno = content[:start].count("\n") + 1
                prev_line = lines[lineno - 2] if lineno > 1 else ""
                line_text = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
                block_text = content[start:end]
                if (
                    _ALLOW_MARKER in line_text
                    or _ALLOW_MARKER in prev_line
                    or _ALLOW_MARKER in block_text
                ):
                    continue
                prop_match = _HTML_PROP_RE.match(inner)
                if not prop_match:
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC005",
                            severity="HIGH",
                            location=f"{rel}:{lineno}",
                            detail=(
                                "dangerouslySetInnerHTML 绑定格式非显式 "
                                "`__html: DOMPurify.sanitize(...)`"
                            ),
                            fix="通过 DOMPurify.sanitize(...) 净化后再传入 dangerouslySetInnerHTML",
                        )
                    )
                    continue
                expr = prop_match.group(1).strip().rstrip(",").strip()
                if not _is_expr_strictly_sanitized(expr, content, start):
                    compact = " ".join(expr.splitlines())
                    if len(compact) > 80:
                        compact = f"{compact[:77]}..."
                    findings.append(
                        SecurityFinding(
                            rule_id="SEC005",
                            severity="HIGH",
                            location=f"{rel}:{lineno}",
                            detail=(
                                f"dangerouslySetInnerHTML 绑定 `{compact}` "
                                "未经 DOMPurify.sanitize(...) 净化"
                            ),
                            fix="通过 DOMPurify.sanitize(...) 净化后再传入 dangerouslySetInnerHTML",
                        )
                    )
    return findings


def collect_findings(repo_root: Path = REPO_ROOT) -> list[SecurityFinding]:
    """执行全部静态安全扫描并返回有序发现列表。"""
    findings: list[SecurityFinding] = []
    findings.extend(_scan_secrets(repo_root))
    findings.extend(_scan_python_ast(repo_root))
    findings.extend(_scan_web_xss(repo_root))
    return sorted(findings, key=lambda item: (item.rule_id, item.location))


def load_baseline(path: Path = BASELINE_PATH) -> dict[str, int]:
    """加载 ``security_baseline.json``（支持 ``findings`` 列表与 ``counts`` 映射格式）。"""
    if not path.is_file():
        return {}
    raw: object = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}
    caps: dict[str, int] = {}
    findings_list = raw.get("findings")
    if isinstance(findings_list, list):
        for entry in findings_list:
            if not isinstance(entry, dict):
                continue
            rule_id = str(entry.get("rule_id") or "").strip()
            file_path = str(entry.get("file_path") or "").strip()
            if not file_path and isinstance(entry.get("location"), str):
                file_path = entry["location"].rsplit(":", 1)[0]
            if not rule_id or not file_path:
                continue
            key = f"{rule_id}::{file_path}"
            raw_count = entry.get("count", 1)
            inc = int(raw_count) if isinstance(raw_count, (int, str)) else 1
            caps[key] = caps.get(key, 0) + inc
    counts_map = raw.get("counts")
    if isinstance(counts_map, dict):
        for k, v in counts_map.items():
            caps[str(k)] = max(caps.get(str(k), 0), int(v))
    return caps


def _finding_bucket_key(item: SecurityFinding) -> str:
    return f"{item.rule_id}::{item.file_path}"


def evaluate_against_baseline(
    findings: list[SecurityFinding],
    baseline: dict[str, int],
) -> tuple[list[SecurityFinding], dict[str, int]]:
    """对比存量基线棘轮，返回超限新增发现项与桶计数。"""
    counts: dict[str, int] = {}
    for item in findings:
        key = _finding_bucket_key(item)
        counts[key] = counts.get(key, 0) + 1

    seen_in_bucket: dict[str, int] = {}
    exceeded: list[SecurityFinding] = []
    for item in findings:
        key = _finding_bucket_key(item)
        idx = seen_in_bucket.get(key, 0) + 1
        seen_in_bucket[key] = idx
        if idx > baseline.get(key, 0):
            exceeded.append(item)
    return exceeded, counts


def main(argv: list[str] | None = None) -> int:
    """命令行入口：支持 ``--strict`` / ``--json`` / ``--update-baseline``。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="SpikeAI v2 静态安全扫描与棘轮门禁")
    parser.add_argument("--strict", action="store_true", help="存在超限高危发现时返回非 0")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式报告")
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="将当前扫描计数写入 scripts/security_baseline.json",
    )
    args = parser.parse_args(argv)

    findings = collect_findings(REPO_ROOT)
    baseline = load_baseline(BASELINE_PATH)
    exceeded, counts = evaluate_against_baseline(findings, baseline)

    if args.update_baseline:
        entries = [
            {
                "rule_id": key.split("::", 1)[0],
                "file_path": key.split("::", 1)[1],
                "count": count,
            }
            for key, count in sorted(counts.items())
        ]
        BASELINE_PATH.write_text(
            json.dumps({"schema_version": 1, "findings": entries}, ensure_ascii=False, indent=2)
            + "\n",
            encoding="utf-8",
        )
        print(f"[security] 已更新基线 {BASELINE_PATH}（共 {len(findings)} 条存量发现）")
        return 0

    if args.json:
        print(
            json.dumps(
                {
                    "total": len(findings),
                    "exceeded": len(exceeded),
                    "findings": [asdict(item) for item in exceeded],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if (args.strict and exceeded) else 0

    print(f"[security] 扫描完成：总发现 {len(findings)} 条，超出基线新增 {len(exceeded)} 条")
    for item in exceeded:
        print(f"  [{item.rule_id}/{item.severity}] {item.location}")
        print(f"      问题：{item.detail}")
        print(f"      修复：{item.fix}")

    return 1 if (args.strict and exceeded) else 0


if __name__ == "__main__":
    raise SystemExit(main())
