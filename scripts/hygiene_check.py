# ruff: noqa: RUF001, RUF002
"""SpikeAI v2 全仓卫生汇总门禁（``hygiene``）。

提供全量 ``all`` 或单检调用：
- ``orphans``: ``frontend/src`` 与 ``admin/src`` 零 import 引用 ``.ts/.tsx`` 孤儿文件；
- ``docs``: ``docs/`` 下禁止用头部续命警告替代删除失效内容；
- ``workspace``: 仓库根目录允许白名单目录与文件守卫；
- ``schema_ddl``: 严禁 ``backend/src/app/`` 及种子脚本出现运行期 DDL 或 ``create_all``；
- ``explicit_any``: ``frontend/src`` 与 ``admin/src`` 显式 ``any`` 棘轮守卫；
- ``file_size``: 单文件行数上限守卫（支持基线棘轮覆写）；
- ``readme_sync``: 目录级契约 ``README.md`` 同步校验（R1–R5，另支持 ``readme_diff`` R6）；
- ``doc_governance``: 文档真相源防漂移与死链校验（D1 / D4 / D5）；
- ``comments``: 源码现态注释守卫。

Usage:
    python scripts/hygiene_check.py all
    python scripts/hygiene_check.py schema_ddl
    python scripts/hygiene_check.py readme_diff --base-ref origin/main
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

try:
    from scripts.comment_hygiene_check import (
        check_comment_hygiene as _check_comment_hygiene_impl,
    )
    from scripts.doc_governance_check import (
        check_doc_governance as _check_doc_governance_impl,
    )
    from scripts.readme_sync_check import (
        check_readme_diff as _check_readme_diff_impl,
    )
    from scripts.readme_sync_check import (
        check_readme_sync as _check_readme_sync_impl,
    )
    from scripts.readme_sync_check import (
        summarize_violations_by_dir,
    )
except ImportError:
    from comment_hygiene_check import (  # type: ignore[no-redef]
        check_comment_hygiene as _check_comment_hygiene_impl,
    )
    from doc_governance_check import (  # type: ignore[no-redef]
        check_doc_governance as _check_doc_governance_impl,
    )
    from readme_sync_check import (  # type: ignore[no-redef]
        check_readme_diff as _check_readme_diff_impl,
    )
    from readme_sync_check import (  # type: ignore[no-redef]
        check_readme_sync as _check_readme_sync_impl,
    )
    from readme_sync_check import (  # type: ignore[no-redef]
        summarize_violations_by_dir,
    )

REPO_ROOT = Path(__file__).resolve().parent.parent

WEB_SRC_ROOTS: tuple[str, ...] = ("frontend/src", "admin/src")

ORPHAN_EXEMPT_DIRS: frozenset[str] = frozenset(
    {"__tests__", "test", "tests", "fixtures", "generated"}
)

DOC_WARNING_PATTERNS: tuple[str, ...] = (
    r"本文下半部分.{0,10}过期",
    r"下半部分.{0,10}记录的是.{0,20}之前",
    r"请勿据此实施",
    r"本文档已被取代",
)

ROOT_ALLOWED_DIRS: frozenset[str] = frozenset(
    {
        ".agents",
        ".codegraph",
        ".git",
        ".github",
        ".opencodereview",
        "admin",
        "backend",
        "deploy",
        "docker",
        "docs",
        "frontend",
        "packages",
        "runtime",
        "scripts",
        "security",
    }
)

ROOT_ALLOWED_FILES: frozenset[str] = frozenset(
    {
        "AGENTS.md",
        "ARCHITECTURE.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "LICENSE",
        "README.md",
        "SECURITY.md",
        "biome.json",
        "codegraph.json",
        "dev.py",
        "package.json",
        "pnpm-lock.yaml",
        "pnpm-workspace.yaml",
    }
)

_RUNTIME_DDL_RE = re.compile(
    r"(?:metadata\.create_all\b|\bcreate_all\s*\(|\bALTER\s+TABLE\b|\bCREATE\s+(?:UNIQUE\s+)?INDEX\b|\bCREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|TRIGGER)\b)",
    re.IGNORECASE,
)

_EXPLICIT_ANY_RE = re.compile(r"(?::\s*any\b|\bas\s+any\b|<any>|,\s*any\s*>|\bany\[\])")


@dataclass(frozen=True)
class Violation:
    """单条全仓卫生违规记录。"""

    check: str
    location: str
    detail: str
    fix: str


def _git_tracked_files(repo_root: Path) -> set[str]:
    git_bin = shutil.which("git")
    if git_bin is None or not (repo_root / ".git").exists():
        return set()
    try:
        out = subprocess.run(  # noqa: S603
            [git_bin, "ls-files"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return set()
    return {line.strip() for line in out.splitlines() if line.strip()}


def _git_ignored(path: Path, repo_root: Path) -> bool:
    git_bin = shutil.which("git")
    if git_bin is None or not (repo_root / ".git").exists():
        return False
    try:
        proc = subprocess.run(  # noqa: S603
            [git_bin, "check-ignore", "-q", str(path)],
            cwd=repo_root,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return proc.returncode == 0


def _load_ratchet_baseline(
    repo_root: Path,
) -> tuple[dict[str, dict[str, int]], dict[str, int], list[Violation]]:
    baseline_path = repo_root / "scripts" / "arch_ratchet_baseline.json"
    if not baseline_path.is_file():
        return {}, {}, []
    try:
        raw: object = json.loads(baseline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return (
            {},
            {},
            [
                Violation(
                    check="file_size",
                    location="scripts/arch_ratchet_baseline.json",
                    detail=f"棘轮基线 JSON 解析失败: {exc}",
                    fix="修复 scripts/arch_ratchet_baseline.json 语法",
                )
            ],
        )
    if not isinstance(raw, dict):
        return {}, {}, []
    raw_files = raw.get("files")
    file_caps: dict[str, dict[str, int]] = {}
    if isinstance(raw_files, dict):
        for rel, entry in raw_files.items():
            if isinstance(entry, dict):
                file_caps[str(rel)] = {
                    str(k): int(v) for k, v in entry.items() if isinstance(v, (int, str))
                }
    raw_any = raw.get("explicit_any")
    any_caps = (
        {str(k): int(v) for k, v in raw_any.items() if isinstance(v, (int, str))}
        if isinstance(raw_any, dict)
        else {}
    )
    return file_caps, any_caps, []


def check_frontend_orphans(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """检查 ``frontend/src`` 与 ``admin/src`` 下零 import 引用的 ``.ts/.tsx`` 孤儿文件。"""
    violations: list[Violation] = []
    for root_rel in WEB_SRC_ROOTS:
        src_root = repo_root / root_rel
        if not src_root.is_dir():
            continue

        sources: dict[Path, str] = {}
        for path in src_root.rglob("*"):
            if not path.is_file() or path.suffix not in (".tsx", ".ts"):
                continue
            if path.name.endswith((".d.ts", ".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx")):
                continue
            if any(part in ORPHAN_EXEMPT_DIRS for part in path.parts):
                continue
            try:
                sources[path] = path.read_text(encoding="utf-8")
            except OSError:
                continue

        for path, own_text in sorted(sources.items()):
            stem = path.stem
            if stem in ("index", "main", "vite-env.d"):
                continue
            pattern = re.compile(
                rf"""(?:from|import)\s*\(?\s*['"][^'"]*/{re.escape(stem)}(?:\.tsx?|\.jsx?)?['"]"""
            )
            referenced = any(
                pattern.search(text) for other, text in sources.items() if other != path
            )
            if not referenced:
                violations.append(
                    Violation(
                        check="orphans",
                        location=path.relative_to(repo_root).as_posix(),
                        detail=f"零 import 引用（{len(own_text.splitlines())} 行）",
                        fix="确认无使用后删除；若为业务模块请补充显式 import",
                    )
                )
    return violations


def check_docs_warning_abuse(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """检查 ``docs/`` 下是否用头部续命警告代替删除失效内容。"""
    docs_dir = repo_root / "docs"
    if not docs_dir.is_dir():
        return []

    exempt_dirs = frozenset({"plans", "archive", "assets", "references"})
    compiled = [re.compile(p) for p in DOC_WARNING_PATTERNS]
    violations: list[Violation] = []
    for path in sorted(docs_dir.rglob("*.md")):
        if any(part in exempt_dirs for part in path.relative_to(docs_dir).parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        head = "\n".join(text.splitlines()[:20])
        for pattern in compiled:
            match = pattern.search(head)
            if match:
                violations.append(
                    Violation(
                        check="docs",
                        location=path.relative_to(repo_root).as_posix(),
                        detail=f"头部出现续命警告：{match.group(0)}",
                        fix="删除失效章节并保持文档现态一致",
                    )
                )
                break
    return violations


def check_workspace_residue(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """检查仓库根目录是否出现白名单之外的未受管目录或残留文件。"""
    tracked = _git_tracked_files(repo_root)
    violations: list[Violation] = []

    for entry in sorted(repo_root.iterdir(), key=lambda p: p.name):
        name = entry.name
        if name == ".git":
            continue
        if _git_ignored(entry, repo_root):
            continue

        if entry.is_dir():
            if name in ROOT_ALLOWED_DIRS:
                continue
            violations.append(
                Violation(
                    check="workspace",
                    location=f"{name}/",
                    detail="根目录未受管目录（不在白名单且未被 gitignore 忽略）",
                    fix="移入对应子工程目录，或补充 .gitignore 忽略规则",
                )
            )
            continue

        if name in ROOT_ALLOWED_FILES or name in tracked or name.startswith("."):
            continue
        violations.append(
            Violation(
                check="workspace",
                location=name,
                detail="根目录未受管文件（不在白名单、未入库且未被 gitignore 忽略）",
                fix="清理临时产物、移入子目录或纳入 .gitignore",
            )
        )
    return violations


def check_schema_ddl(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """严禁 ``backend/src/app/`` 及种子脚本绕过 Alembic 执行运行期 DDL 或 ``create_all``。"""
    violations: list[Violation] = []
    targets: list[Path] = []
    app_root = repo_root / "backend" / "src" / "app"
    if app_root.is_dir():
        targets.extend(sorted(app_root.rglob("*.py")))
    seed_script = repo_root / "backend" / "scripts" / "seed_init.py"
    if seed_script.is_file():
        targets.append(seed_script)

    for path in targets:
        if "__pycache__" in path.parts:
            continue
        rel = path.relative_to(repo_root).as_posix()
        try:
            lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for lineno, line in enumerate(lines, start=1):
            stripped = line.lstrip()
            if stripped.startswith("#") or "hygiene: allow-ddl" in line:
                continue
            if _RUNTIME_DDL_RE.search(line):
                violations.append(
                    Violation(
                        check="schema_ddl",
                        location=f"{rel}:{lineno}",
                        detail="检测到绕过 Alembic 的运行期 DDL 或 create_all 调用",
                        fix="通过 Alembic 迁移脚本管理表结构与索引变更",
                    )
                )
    return violations


def check_explicit_any(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """扫描 ``frontend/src`` 与 ``admin/src`` 中的显式 ``any`` 并对比棘轮上限。"""
    _file_caps, any_caps, baseline_errors = _load_ratchet_baseline(repo_root)
    violations: list[Violation] = list(baseline_errors)
    if baseline_errors:
        return violations

    for root_rel in WEB_SRC_ROOTS:
        src_root = repo_root / root_rel
        if not src_root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(src_root):
            dirnames[:] = sorted(d for d in dirnames if d not in ORPHAN_EXEMPT_DIRS)
            for fn in sorted(filenames):
                if not fn.endswith((".tsx", ".ts")) or fn.endswith(
                    (".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".d.ts")
                ):
                    continue
                path = Path(dirpath) / fn
                rel = path.relative_to(repo_root).as_posix()
                text = path.read_text(encoding="utf-8", errors="ignore")
                text = re.sub(r"/\*[\s\S]*?\*/", "", text)
                code_lines = [
                    line for line in text.splitlines() if not line.lstrip().startswith("//")
                ]
                any_count = len(_EXPLICIT_ANY_RE.findall("\n".join(code_lines)))
                cap = any_caps.get(rel, 0)
                if any_count > cap:
                    violations.append(
                        Violation(
                            check="explicit_any",
                            location=rel,
                            detail=f"显式 any 次数超过棘轮上限（当前 {any_count} > 上限 {cap}）",
                            fix="改用强类型接口或 @spikeai/api-types 声明替代 any",
                        )
                    )
    return violations


def check_file_size(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """守卫后端与前端源码单文件行数上限（允许在基线中登记存量棘轮值）。"""
    file_caps, _any_caps, baseline_errors = _load_ratchet_baseline(repo_root)
    violations: list[Violation] = list(baseline_errors)
    if baseline_errors:
        return violations

    def _cap(rel: str, default_cap: int) -> int:
        entry = file_caps.get(rel)
        if entry and "lines" in entry:
            return max(default_cap, entry["lines"])
        return default_cap

    app_root = repo_root / "backend" / "src" / "app"
    if app_root.is_dir():
        for path in sorted(app_root.rglob("*.py")):
            if "__pycache__" in path.parts or path.name == "__init__.py":
                continue
            rel = path.relative_to(repo_root).as_posix()
            default_limit = 400 if "/api/v1/" in rel else 600
            limit = _cap(rel, default_limit)
            line_count = len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
            if line_count > limit:
                violations.append(
                    Violation(
                        check="file_size",
                        location=rel,
                        detail=f"后端单文件行数超限（当前 {line_count} > 上限 {limit}）",
                        fix="按业务职责拆分为内聚子模块",
                    )
                )

    for root_rel in WEB_SRC_ROOTS:
        src_root = repo_root / root_rel
        if not src_root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(src_root):
            dirnames[:] = sorted(d for d in dirnames if d not in ORPHAN_EXEMPT_DIRS)
            for fn in sorted(filenames):
                if not fn.endswith((".tsx", ".ts")) or fn.endswith(
                    (".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".d.ts")
                ):
                    continue
                path = Path(dirpath) / fn
                rel = path.relative_to(repo_root).as_posix()
                limit = _cap(rel, 500)
                line_count = len(path.read_text(encoding="utf-8", errors="ignore").splitlines())
                if line_count > limit:
                    violations.append(
                        Violation(
                            check="file_size",
                            location=rel,
                            detail=f"前端单文件行数超限（当前 {line_count} > 上限 {limit}）",
                            fix="拆分为同目录子组件、hooks 或 utils 模块",
                        )
                    )
    return violations


def check_readme_sync(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """委托目录契约 README 校验器执行 R1–R5 检查。"""
    return [
        Violation(
            check="readme_sync",
            location=item.location,
            detail=f"[{item.rule}] {item.detail}",
            fix=item.fix,
        )
        for item in _check_readme_sync_impl(repo_root)
    ]


def check_doc_governance(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """委托文档治理校验器执行 D1 / D4 / D5 检查。"""
    return [
        Violation(
            check="doc_governance",
            location=item.location,
            detail=f"[{item.rule}] {item.detail}",
            fix=item.fix,
        )
        for item in _check_doc_governance_impl(repo_root)
    ]


def check_comments_hygiene(repo_root: Path = REPO_ROOT) -> list[Violation]:
    """委托注释现态守卫扫描源码注释违规。"""
    return [
        Violation(
            check="comments",
            location=item.location,
            detail=item.detail,
            fix=item.fix,
        )
        for item in _check_comment_hygiene_impl(repo_root)
    ]


CheckFunc = Callable[[Path], list[Violation]]

CHECKS: dict[str, CheckFunc] = {
    "orphans": check_frontend_orphans,
    "docs": check_docs_warning_abuse,
    "workspace": check_workspace_residue,
    "schema_ddl": check_schema_ddl,
    "explicit_any": check_explicit_any,
    "file_size": check_file_size,
    "readme_sync": check_readme_sync,
    "doc_governance": check_doc_governance,
    "comments": check_comments_hygiene,
}


def main(argv: list[str] | None = None) -> int:
    """命令行入口：支持 ``all`` / 各项单检 / ``readme_diff`` 及 ``--json``。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    raw_args = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in raw_args
    base_ref: str | None = None
    positional: list[str] = []
    idx = 0
    while idx < len(raw_args):
        tok = raw_args[idx]
        if tok == "--json":
            idx += 1
            continue
        if tok == "--base-ref" and idx + 1 < len(raw_args):
            base_ref = raw_args[idx + 1]
            idx += 2
            continue
        if tok.startswith("--base-ref="):
            base_ref = tok.split("=", 1)[1]
            idx += 1
            continue
        positional.append(tok)
        idx += 1

    scope = positional[0] if positional else "all"

    if scope == "readme_diff":
        diff_violations = _check_readme_diff_impl(REPO_ROOT, base_ref=base_ref)
        if json_mode:
            print(
                json.dumps(
                    {
                        "mode": "readme_diff",
                        "total": len(diff_violations),
                        "directories": summarize_violations_by_dir(diff_violations),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0 if not diff_violations else 1
        status = "PASS" if not diff_violations else f"FAIL ({len(diff_violations)})"
        print(f"[hygiene] readme_diff: {status}")
        for diff_item in diff_violations:
            print(f"  [{diff_item.rule}] {diff_item.location}")
            print(f"      问题：{diff_item.detail}")
            print(f"      修复：{diff_item.fix}")
        return 0 if not diff_violations else 1

    if scope == "readme_sync" and json_mode:
        sync_violations = _check_readme_sync_impl(REPO_ROOT)
        print(
            json.dumps(
                {
                    "mode": "readme_sync",
                    "total": len(sync_violations),
                    "directories": summarize_violations_by_dir(sync_violations),
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if not sync_violations else 1

    if scope == "all":
        selected = list(CHECKS.items())
    elif scope in CHECKS:
        selected = [(scope, CHECKS[scope])]
    else:
        print(f"未知检查项 {scope}，可选：all / {' / '.join(CHECKS)} / readme_diff")
        return 1

    all_violations: list[Violation] = []
    for name, func in selected:
        violations = func(REPO_ROOT)
        status = "PASS" if not violations else f"FAIL ({len(violations)})"
        print(f"[hygiene] {name}: {status}")
        all_violations.extend(violations)

    if not all_violations:
        print(f"[hygiene] 全部通过：{len(selected)}/{len(selected)}")
        return 0

    print()
    for item in all_violations:
        print(f"  [{item.check}] {item.location}")
        print(f"      问题：{item.detail}")
        print(f"      修复：{item.fix}")
    print(f"\n[hygiene] 共 {len(all_violations)} 条违规")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
