# ruff: noqa: RUF001, RUF002
"""SpikeAI v2 风险分层 Diff 摘要与测试断言防弱化扫描器。

提供高信噪比代码复核输入包提取能力：
- 自动剔除 OpenAPI 自动生成物、锁文件与二进制静态资源噪音；
- 按 Tier 1（迁移 / 核心鉴权与加密 / 模型 / Schema / 领域服务 / 共享契约 / 状态与服务层）、
  Tier 2（路由 / UI 组件 / 治理脚本 / dev.py）、Tier 3（测试 / 文档 / 配置）分层统计；
- 自动扫描测试 Diff 中被删除的断言行或新增的 ``skip`` / ``xfail`` 标记，防范测试弱化。

Usage:
    uv run --project backend python scripts/review_diff.py
    uv run --project backend python scripts/review_diff.py --tier 1
    uv run --project backend python scripts/review_diff.py --base main --json
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

_IGNORED_PATHS: frozenset[str] = frozenset({"packages/api-types/src/openapi.d.ts"})
_IGNORED_PREFIXES: tuple[str, ...] = ("runtime/",)
_IGNORED_NAMES: frozenset[str] = frozenset({"uv.lock", "pnpm-lock.yaml", "package-lock.json"})
_IGNORED_SUFFIXES: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".svg", ".ico", ".pdf", ".woff2")
_TEMP_RESIDUE_SUFFIXES: tuple[str, ...] = (".tmp", ".bak", ".orig", ".swp")

_TIER1_PREFIXES: tuple[str, ...] = (
    "backend/migrations/",
    "backend/src/app/core/",
    "backend/src/app/models/",
    "backend/src/app/schemas/",
    "backend/src/app/services/",
    "packages/api-types/src/",
    "frontend/src/stores/",
    "frontend/src/services/",
    "admin/src/stores/",
    "admin/src/services/",
)

_PY_REMOVED_ASSERT_RE = re.compile(
    r"^\s*(?:assert\b|with\s+pytest\.raises\b|.*\.assert_(?:called|not_called|any_call|has_calls))"
)
_PY_ADDED_SKIP_RE = re.compile(r"@pytest\.mark\.(?:skip|skipif|xfail)\b|pytest\.skip\(")
_TS_REMOVED_ASSERT_RE = re.compile(r"^\s*(?:await\s+)?(?:expect\(|assert\.)")
_TS_ADDED_SKIP_RE = re.compile(r"\b(?:it|test|describe)\.skip\(")


@dataclass(frozen=True)
class FileDiffSummary:
    """单个变更文件的风险分层与净增删行统计。"""

    path: str
    tier: str
    status: str
    added: int
    deleted: int


@dataclass(frozen=True)
class AssertionAlert:
    """测试断言删除或新增跳过标记的防弱化告警条目。"""

    path: str
    kind: str
    line: str


def _configure_stdio_utf8() -> None:
    """将 Windows 标准输出流切换至 UTF-8。"""
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            with contextlib.suppress(OSError):
                stream.reconfigure(encoding="utf-8", errors="replace")


def is_temp_residue_file(rel_path: str) -> bool:
    """判断路径是否为编辑器或原子写中断残留的临时垃圾文件。"""
    name = rel_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return "~rf" in name or name.endswith(_TEMP_RESIDUE_SUFFIXES)


def is_test_file(rel_path: str) -> bool:
    """判断相对路径是否属于测试文件。"""
    norm = rel_path.replace("\\", "/")
    if norm.startswith(("backend/tests/", "scripts/tests/", "frontend/tests/", "admin/tests/")):
        return True
    if "/tests/" in norm or "/__tests__/" in norm:
        return True
    return norm.endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx"))


def classify_tier(rel_path: str) -> str:
    """将仓库相对路径映射为 ``ignored`` / ``tier1`` / ``tier2`` / ``tier3``。"""
    norm = rel_path.replace("\\", "/").lstrip("./")
    name = norm.rsplit("/", 1)[-1]
    if (
        norm in _IGNORED_PATHS
        or norm.startswith(_IGNORED_PREFIXES)
        or name in _IGNORED_NAMES
        or norm.lower().endswith(_IGNORED_SUFFIXES)
    ):
        return "ignored"
    if norm.endswith(".md") or is_test_file(norm):
        return "tier3"
    if norm.startswith(_TIER1_PREFIXES):
        return "tier1"
    if (
        norm.startswith(("backend/src/", "frontend/src/", "admin/src/", "scripts/"))
        or norm == "dev.py"
    ):
        return "tier2"
    return "tier3"


def scan_test_diff_alerts(rel_path: str, diff_text: str) -> list[AssertionAlert]:
    """扫描测试文件 Diff 中被删除的断言行与新增的 ``skip`` / ``xfail`` 标记。"""
    if not is_test_file(rel_path):
        return []
    is_py = rel_path.endswith(".py")
    rem_re = _PY_REMOVED_ASSERT_RE if is_py else _TS_REMOVED_ASSERT_RE
    skip_re = _PY_ADDED_SKIP_RE if is_py else _TS_ADDED_SKIP_RE

    alerts: list[AssertionAlert] = []
    for raw in diff_text.splitlines():
        if raw.startswith(("---", "+++", "@@")):
            continue
        if raw.startswith("-"):
            body = raw[1:]
            if rem_re.search(body):
                alerts.append(
                    AssertionAlert(path=rel_path, kind="removed_assert", line=body.strip())
                )
        elif raw.startswith("+"):
            body = raw[1:]
            if skip_re.search(body):
                alerts.append(AssertionAlert(path=rel_path, kind="added_skip", line=body.strip()))
    return alerts


def _run_git(args: list[str], cwd: Path) -> str:
    git_bin = shutil.which("git")
    if git_bin is None:
        return ""
    proc = subprocess.run(  # noqa: S603
        [git_bin, "-c", "core.quotepath=false", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.stdout


def _collect_untracked_files(cwd: Path) -> list[str]:
    out = _run_git(["ls-files", "--others", "--exclude-standard"], cwd)
    return [line.strip().replace("\\", "/") for line in out.splitlines() if line.strip()]


def _collect_tracked_changes(cwd: Path, base: str | None) -> list[tuple[str, str]]:
    diff_args = ["diff", "--name-status", base] if base else ["diff", "--name-status", "HEAD"]
    out = _run_git(diff_args, cwd)
    results: list[tuple[str, str]] = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        results.append((parts[0].strip(), parts[-1].strip().replace("\\", "/")))
    return results


def _get_file_diff(cwd: Path, rel_path: str, status: str, base: str | None) -> str:
    if status == "??":
        full_path = cwd / rel_path
        if not full_path.is_file():
            return ""
        lines = full_path.read_text(encoding="utf-8", errors="replace").splitlines()
        header = [
            f"diff --git a/{rel_path} b/{rel_path}",
            "new file mode 100644",
            "--- /dev/null",
            f"+++ b/{rel_path}",
            f"@@ -0,0 +1,{len(lines)} @@",
        ]
        return "\n".join([*header, *(f"+{line}" for line in lines)])
    diff_args = (
        ["diff", "--no-color", base, "--", rel_path]
        if base
        else ["diff", "--no-color", "HEAD", "--", rel_path]
    )
    return _run_git(diff_args, cwd)


def _count_diff_lines(diff_text: str) -> tuple[int, int]:
    added = 0
    deleted = 0
    for line in diff_text.splitlines():
        if line.startswith(("+++", "---", "diff --git", "index ", "@@")):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            deleted += 1
    return added, deleted


def build_review_report(
    cwd: Path,
    *,
    base: str | None = None,
) -> tuple[list[FileDiffSummary], dict[str, str], list[AssertionAlert]]:
    """汇总仓库风险分层变更列表、单文件 Diff 映射及测试断言弱化告警。"""
    tracked = _collect_tracked_changes(cwd, base)
    seen = {path for _, path in tracked}
    untracked = [("??", p) for p in _collect_untracked_files(cwd) if p not in seen]

    summaries: list[FileDiffSummary] = []
    diffs: dict[str, str] = {}
    alerts: list[AssertionAlert] = []

    for status, rel_path in sorted([*tracked, *untracked], key=lambda item: item[1]):
        tier = classify_tier(rel_path)
        if tier == "ignored":
            summaries.append(
                FileDiffSummary(path=rel_path, tier=tier, status=status, added=0, deleted=0)
            )
            continue
        diff_text = _get_file_diff(cwd, rel_path, status, base)
        added, deleted = _count_diff_lines(diff_text)
        summaries.append(
            FileDiffSummary(path=rel_path, tier=tier, status=status, added=added, deleted=deleted)
        )
        diffs[rel_path] = diff_text
        alerts.extend(scan_test_diff_alerts(rel_path, diff_text))

    return summaries, diffs, alerts


def _format_summary_text(
    summaries: list[FileDiffSummary],
    alerts: list[AssertionAlert],
) -> str:
    lines: list[str] = ["=== 分层变更摘要 (review_diff) ==="]
    for tier, label in (
        ("tier1", "Tier 1 [高危核心 · 逐行复核]"),
        ("tier2", "Tier 2 [常规路由 / UI / 脚本]"),
        ("tier3", "Tier 3 [测试 / 文档 / 配置]"),
        ("ignored", "Ignored [生成物 / 锁文件 / 二进制资源]"),
    ):
        bucket = [s for s in summaries if s.tier == tier]
        if not bucket:
            continue
        tot_add = sum(s.added for s in bucket)
        tot_del = sum(s.deleted for s in bucket)
        stat = f"(+{tot_add}/-{tot_del})" if tier != "ignored" else f"({len(bucket)} files)"
        lines.append(f"\n[{label}] {len(bucket)} 文件 {stat}")
        for item in bucket:
            if tier == "ignored":
                lines.append(f"  - {item.status:<2} {item.path}")
            else:
                lines.append(f"  - {item.status:<2} {item.path} (+{item.added}/-{item.deleted})")

    if alerts:
        lines.append(f"\n=== 断言变更告警 ({len(alerts)} 处，请核对非测试弱化) ===")
        for alert in alerts:
            tag = "删断言" if alert.kind == "removed_assert" else "新增skip"
            lines.append(f"  ! [{tag}] {alert.path}: {alert.line}")
    else:
        lines.append("\n=== 断言变更告警: 0 处 ===")

    temp_files = [s.path for s in summaries if is_temp_residue_file(s.path)]
    if temp_files:
        lines.append(f"\n=== 临时残留文件告警 ({len(temp_files)} 个，提交前须清理) ===")
        for temp_path in temp_files:
            lines.append(f"  ! [临时文件] {temp_path}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """命令行入口。"""
    _configure_stdio_utf8()
    parser = argparse.ArgumentParser(
        prog="review_diff.py",
        description="按风险分层提取干净 Diff 并扫描测试断言弱化",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="对比基线（例如 main 或 HEAD~1）；默认对比工作区与 HEAD",
    )
    parser.add_argument(
        "--tier",
        choices=("summary", "1", "2", "3", "all"),
        default="summary",
        help="输出模式：summary 摘要 / 1|2|3 分层完整 Diff / all 摘要与 Tier1+Tier2 Diff",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式摘要与告警")
    args = parser.parse_args(argv)

    summaries, diffs, alerts = build_review_report(REPO_ROOT, base=args.base)

    if args.json:
        temp_files = [s.path for s in summaries if is_temp_residue_file(s.path)]
        payload = {
            "files": [asdict(s) for s in summaries],
            "alerts": [asdict(a) for a in alerts],
            "temp_file_alerts": temp_files,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.tier in {"summary", "all"}:
        print(_format_summary_text(summaries, alerts))

    target_tiers: set[str] = set()
    if args.tier in {"1", "2", "3"}:
        target_tiers.add(f"tier{args.tier}")
    elif args.tier == "all":
        target_tiers.update({"tier1", "tier2"})

    for tier in ("tier1", "tier2", "tier3"):
        if tier not in target_tiers:
            continue
        bucket = [s for s in summaries if s.tier == tier]
        if not bucket:
            continue
        combined = "\n".join(diffs[item.path] for item in bucket if diffs.get(item.path))
        line_count = len(combined.splitlines())
        print(f"\n=== {tier.upper()} DIFF ({len(bucket)} files, {line_count} lines) ===")
        print(combined)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
