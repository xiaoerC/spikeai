# ruff: noqa: RUF001, RUF002, RUF003
"""源码注释与 Docstring 现态卫生守卫（``comments`` 门禁）。

仅扫描业务源码中的真实注释与 Python Docstring（忽略字符串字面量与测试目录），
拦截日期变更日记、聊天原话摘录、旧方案考古对比与临时整改计划批号；
支持 ``# hygiene: allow-comment: <reason>`` 行级显式豁免。

Usage:
    >>> from pathlib import Path
    >>> violations = check_comment_hygiene(Path("."))  # doctest: +SKIP
"""

from __future__ import annotations

import ast
import io
import json
import re
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

#: 纳管现态注释守卫的业务源码根（相对仓库根）。
TARGET_ROOTS: tuple[str, ...] = (
    "backend/src",
    "frontend/src",
    "admin/src",
    "packages/api-types/src",
)

#: 跳过的目录名（依赖、缓存、自动生成契约与单测目录）。
SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        "node_modules",
        ".venv",
        "dist",
        "__pycache__",
        "generated",
        "tests",
        "__tests__",
        "test",
    }
)

_ALLOW_MARKER_RE = re.compile(r"(?:#|//|/\*)\s*hygiene:\s*allow-comment:\s*\S+")
_EXAMPLE_MARKER_RE = re.compile(r"(?:>>>|@example|\$\s*python|\$\s*uv\b|\$\s*pnpm\b)")
_PROTOCOL_DATE_RE = re.compile(r"(?:ISO\s*-?\s*8601|RFC\s*\d+|ECMA|OpenAPI)", re.IGNORECASE)

COMMENT_RULES: tuple[tuple[str, re.Pattern[str], str, str], ...] = (
    (
        "date_diary",
        re.compile(
            r"(?:202[56]-\d{2}(?:-\d{2})?\s*(?:变更|修改|修复|反馈|实测|新增|调整|拆分|收敛|下线|废止|重构|改|补|清理|去掉|升级|回归)"
            r"|(?:变更记录|实测|反馈|见)\s*[（(]?\s*202[56]-\d{2}"
            r"|202[56]-\d{2}-\d{2})"
        ),
        "注释或 Docstring 包含日期变更记录或实测流水账",
        "删除日期与过程记录，仅保留现态契约与约束",
    ),
    (
        "feedback_quote",
        re.compile(r"(?:用户反馈|反馈)\s*[：:「\"“]"),
        "注释包含聊天或用户反馈原话摘录",
        "提炼为客观的现态行为或约束说明，删除聊天原话",
    ),
    (
        "legacy_archaeology",
        re.compile(
            r"(?:历史实现|历史遗留|原为[「\"'（(]|原先|原设计|旧版本?|老版本|曾经|后来改|已废弃|已废止|已下线|已退休|变更记录|此前[的，,是为]|早前)"
        ),
        "注释包含失效方案对比或考古叙述",
        "改为直白描述当前实现契约与边界约束",
    ),
    (
        "ephemeral_plan_ref",
        re.compile(
            r"(?:docs/plans/|ADR-\d{4}|阶段\s*[0-4](?!\d)|里程碑\s*M?\d|P[0-2]\s*止血|T0\.\d|R[0-8]\s*(?:加固|重构))"
        ),
        "注释引用临时整改计划路径或阶段批号",
        "移除计划文档路径与批号，仅保留具体业务约束",
    ),
)

_PY_DOCSTRING_SECTION_END_RE = re.compile(
    r"^\s*(?:Args|Returns|Raises|Yields|Attributes|Notes?)\s*:"
)
_JS_TAG_RE = re.compile(r"^\s*\*\s*@(\w+)")


@dataclass(frozen=True)
class CommentViolation:
    """单条源码现态注释违规记录。"""

    rule: str
    location: str
    detail: str
    fix: str


def _has_allow_marker(line: str) -> bool:
    return bool(_ALLOW_MARKER_RE.search(line))


def _iter_docstring_nodes(tree: ast.AST) -> list[tuple[int, str]]:
    results: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            results.append((first.lineno, first.value.value))
    return results


def _extract_python_comment_spans(source: str) -> list[tuple[int, str, bool]]:
    """通过 tokenize 与 ast 提取 Python 注释与 Docstring 行。"""
    spans: list[tuple[int, str, bool]] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        for tok in tokens:
            if tok.type == tokenize.COMMENT:
                spans.append((tok.start[0], tok.string, False))
    except tokenize.TokenError:
        pass

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return spans

    for start_lineno, doc_text in _iter_docstring_nodes(tree):
        in_usage = False
        for offset, doc_line in enumerate(doc_text.splitlines()):
            stripped = doc_line.strip()
            if re.match(r"^\s*Usage\s*:", doc_line):
                in_usage = True
                continue
            if in_usage and _PY_DOCSTRING_SECTION_END_RE.match(doc_line):
                in_usage = False
            is_example = in_usage or bool(_EXAMPLE_MARKER_RE.search(stripped))
            spans.append((start_lineno + offset, doc_line, is_example))
    return spans


def _extract_web_comment_spans(source: str) -> list[tuple[int, str, bool]]:
    """词法级提取 TS / TSX / CSS 真实注释行（跳过字符串字面量）。"""
    spans: list[tuple[int, str, bool]] = []
    n = len(source)
    i = 0
    line = 1

    def _push_block(start_line: int, block_text: str) -> None:
        local_example = False
        for offset, raw_line in enumerate(block_text.splitlines()):
            tag_match = _JS_TAG_RE.match(raw_line)
            if tag_match:
                local_example = tag_match.group(1).lower() == "example"
            is_ex = local_example or bool(_EXAMPLE_MARKER_RE.search(raw_line))
            spans.append((start_line + offset, raw_line, is_ex))

    while i < n:
        ch = source[i]
        if ch == "\n":
            line += 1
            i += 1
            continue

        if ch in {"'", '"', "`"}:
            quote = ch
            i += 1
            while i < n:
                c = source[i]
                if c == "\\":
                    i += 2
                    continue
                if c == "\n":
                    line += 1
                    if quote != "`":
                        i += 1
                        break
                if c == quote:
                    i += 1
                    break
                i += 1
            continue

        if source.startswith("//", i):
            end = source.find("\n", i)
            if end == -1:
                end = n
            text = source[i:end]
            spans.append((line, text, bool(_EXAMPLE_MARKER_RE.search(text))))
            i = end
            continue

        if source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = n if end == -1 else end + 2
            block = source[i:end]
            _push_block(line, block)
            line += block.count("\n")
            i = end
            continue

        i += 1

    return spans


def check_comment_hygiene(repo_root: Path) -> list[CommentViolation]:
    """扫描仓库受管源码目录中的注释与 Docstring 违规项。"""
    violations: list[CommentViolation] = []
    seen_locations: set[tuple[str, str]] = set()

    for rel_root in TARGET_ROOTS:
        root_dir = repo_root / rel_root
        if not root_dir.is_dir():
            continue
        for path in sorted(root_dir.rglob("*")):
            if path.suffix not in {".py", ".ts", ".tsx", ".css"}:
                continue
            if any(part in SKIP_DIR_NAMES for part in path.parts):
                continue
            if path.name.endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".d.ts")):
                continue
            try:
                source = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            spans = (
                _extract_python_comment_spans(source)
                if path.suffix == ".py"
                else _extract_web_comment_spans(source)
            )

            rel_path = path.relative_to(repo_root).as_posix()
            for lineno, text, is_example in spans:
                if is_example or _has_allow_marker(text) or _PROTOCOL_DATE_RE.search(text):
                    continue
                stripped = text.strip()
                if not stripped:
                    continue
                for rule_name, pattern, detail, fix in COMMENT_RULES:
                    if not pattern.search(text):
                        continue
                    loc = f"{rel_path}:{lineno}"
                    dedup_key = (rule_name, loc)
                    if dedup_key in seen_locations:
                        continue
                    seen_locations.add(dedup_key)
                    preview = stripped if len(stripped) <= 90 else f"{stripped[:87]}..."
                    violations.append(
                        CommentViolation(
                            rule=rule_name,
                            location=loc,
                            detail=f"[{rule_name}] {detail}：{preview}",
                            fix=fix,
                        )
                    )
    return violations


def main(argv: list[str] | None = None) -> int:
    """命令行入口：扫描当前仓库注释现态违规，支持 ``--json`` 输出。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    args = list(sys.argv[1:] if argv is None else argv)
    json_mode = "--json" in args
    repo_root = Path(__file__).resolve().parent.parent
    violations = check_comment_hygiene(repo_root)

    if json_mode:
        payload = {
            "total": len(violations),
            "violations": [
                {
                    "rule": v.rule,
                    "location": v.location,
                    "detail": v.detail,
                    "fix": v.fix,
                }
                for v in violations
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not violations else 1

    if not violations:
        print("[comments] PASS (0 violations)")
        return 0

    for v in violations:
        print(f"  {v.location}  {v.detail}")
    print(f"\n[comments] FAIL ({len(violations)} violations)")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
