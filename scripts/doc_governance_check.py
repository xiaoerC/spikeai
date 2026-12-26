# ruff: noqa: RUF001, RUF002, RUF003
"""SpikeAI v2 文档防漂移与真相源治理校验器（D1 / D4 / D5 / D6）。

零外部依赖，直接从源码 AST 与仓库目录结构提取事实真相源：
- D1 (数据库真相源同步)：ORM ``__tablename__`` 与 ``mapped_column`` 列集合 vs
  ``docs/architecture/data-dictionary.md``；models 尚未声明表模型时平滑放行。
- D4 (Markdown 相对死链扫描)：校验根 ``*.md``、``scripts/README.md`` 与现态
  ``docs/**/*.md`` 的相对链接存在性，禁止 ``file://`` 绝对路径。
- D5 (文档索引完整性)：校验 ``docs/adr/README.md`` 与 ``docs/README.md`` 登记完整度。
- D6 (变更联动提醒)：``compute_doc_sync_advisories`` 计算待核对权威文档列表。

Usage:
    >>> from pathlib import Path
    >>> violations = check_doc_governance(Path("."))  # doctest: +SKIP
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import unquote

REPO_ROOT = Path(__file__).resolve().parent.parent

#: 需校验表数量与迁移范围口径一致的核心文档（相对仓库根）。
DB_FACT_DOCS: tuple[str, ...] = (
    "README.md",
    "ARCHITECTURE.md",
    "docs/README.md",
    "docs/architecture/tech-stack.md",
    "docs/architecture/data-dictionary.md",
)

#: ``docs/`` 下需在 ``docs/README.md`` 登记的现态子目录。
INDEXED_DOCS_SUBDIRS: tuple[str, ...] = (
    "architecture",
    "operations",
    "api",
    "reviews",
    "references",
)

#: 变更路径到关联权威文档的联动规则：(目标文档, 提示原因, 触发路径 glob 集合)。
DOC_SYNC_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "docs/architecture/data-dictionary.md",
        "数据模型或 Alembic 迁移变更，请核对表字段字典与 ER 关系",
        ("backend/src/app/models/*.py", "backend/migrations/versions/*.py"),
    ),
    (
        "docs/operations/production-runbook.md",
        "容器编排、Nginx 配置或监控采集变更，请核对生产运维手册",
        (
            "docker/docker-compose*.yml",
            "docker/Dockerfile*",
            "docker/nginx*.conf",
            "deploy/observability/*",
        ),
    ),
    (
        "docs/api/contract-and-sse.md",
        "API 路由、Schema 或共享类型契约变更，请核对对外接口与 SSE 协议文档",
        (
            "backend/src/app/core/errors.py",
            "backend/src/app/api/v1/*.py",
            "backend/src/app/schemas/*.py",
            "packages/api-types/src/*",
        ),
    ),
    (
        "SECURITY.md",
        "鉴权、双密钥隔离、MultiFernet 加密或存储边界变更，请核对安全文档",
        (
            "backend/src/app/core/security.py",
            "backend/src/app/core/crypto.py",
            "backend/src/app/core/rbac.py",
            "backend/src/app/core/storage.py",
        ),
    ),
    (
        "docs/architecture/tech-stack.md",
        "前后端或工作区依赖清单变更，请核对技术栈基线文档",
        (
            "package.json",
            "backend/pyproject.toml",
            "frontend/package.json",
            "admin/package.json",
        ),
    ),
)

_TABLE_COUNT_RE = re.compile(
    r"(?<!\d)(\d+)\s*(?:张\s*(?:核心|业务|核心业务|基线)?\s*表|表数据字典)"
)
_MIGRATION_RANGE_RE = re.compile(r"(?<!\d)0001\s*[–—-]\s*(\d{4})(?!\d)")
_MIGRATION_FILE_RE = re.compile(r"^(\d{4})_")
_ADR_FILE_RE = re.compile(r"^\d{4}-.*\.md$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]+\]\(([^)\n]+)\)")
_DICT_TABLE_ROW_RE = re.compile(r"^\|\s*`([a-z0-9_]+)`\s*\|[^|]+\|([^|]+)\|")
_DICT_CELL_LEAD_COL_RE = re.compile(r"^`([a-z][a-z0-9_]+)`")
_FILE_URI_RE = re.compile(r"file://[^\s)\]>\"'`]*", re.IGNORECASE)
_EXTERNAL_SCHEMES: tuple[str, ...] = (
    "http://",
    "https://",
    "mailto:",
    "tel:",
    "data:",
    "javascript:",
)


@dataclass(frozen=True)
class DocViolation:
    """单条文档防漂移违规记录。"""

    rule: str
    location: str
    detail: str
    fix: str


@dataclass(frozen=True)
class DocSyncAdvisory:
    """变更路径触发的关联权威文档同步建议。"""

    doc_path: str
    reason: str
    triggers: tuple[str, ...]


def extract_orm_table_columns(repo_root: Path) -> dict[str, set[str]]:
    """通过 AST 从 ORM 模型目录提取全部 ``__tablename__`` 及显式 ``mapped_column`` 列集合。"""
    models_dir = repo_root / "backend" / "src" / "app" / "models"
    if not models_dir.is_dir():
        return {}
    table_cols: dict[str, set[str]] = {}
    for py_file in sorted(models_dir.glob("*.py")):
        if py_file.name in {"__init__.py", "base.py"}:
            continue
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            table_name: str | None = None
            cols: set[str] = set()
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    for target in stmt.targets:
                        if not isinstance(target, ast.Name):
                            continue
                        if (
                            target.id == "__tablename__"
                            and isinstance(stmt.value, ast.Constant)
                            and isinstance(stmt.value.value, str)
                        ):
                            table_name = stmt.value.value
                        elif (
                            isinstance(stmt.value, ast.Call)
                            and isinstance(stmt.value.func, ast.Name)
                            and stmt.value.func.id == "mapped_column"
                        ):
                            cols.add(target.id)
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    if (
                        stmt.target.id == "__tablename__"
                        and isinstance(stmt.value, ast.Constant)
                        and isinstance(stmt.value.value, str)
                    ):
                        table_name = stmt.value.value
                    elif (
                        isinstance(stmt.value, ast.Call)
                        and isinstance(stmt.value.func, ast.Name)
                        and stmt.value.func.id == "mapped_column"
                    ):
                        cols.add(stmt.target.id)
            if table_name:
                table_cols[table_name] = cols
    return table_cols


def extract_orm_tables(repo_root: Path) -> set[str]:
    """提取 ORM 目录中的全部真实表名集合。"""
    return set(extract_orm_table_columns(repo_root))


def extract_migration_range(repo_root: Path) -> tuple[str, str] | None:
    """提取 Alembic 迁移目录中的最小与最大四位版本编号。"""
    versions_dir = repo_root / "backend" / "migrations" / "versions"
    if not versions_dir.is_dir():
        return None
    nums: list[str] = []
    for py_file in sorted(versions_dir.glob("*.py")):
        match = _MIGRATION_FILE_RE.match(py_file.name)
        if match:
            nums.append(match.group(1))
    if not nums:
        return None
    nums.sort()
    return (nums[0], nums[-1])


def _check_d1_database_truth(repo_root: Path) -> list[DocViolation]:
    """D1：校验 ORM 表清单与数据字典一致性；0 表基线时平滑跳过表项校验。"""
    violations: list[DocViolation] = []
    table_cols = extract_orm_table_columns(repo_root)
    tables = set(table_cols)
    mig_range = extract_migration_range(repo_root)

    if not tables and mig_range is None:
        return violations

    dict_rel = "docs/architecture/data-dictionary.md"
    dict_path = repo_root / dict_rel
    if tables and dict_path.is_file():
        dict_text = dict_path.read_text(encoding="utf-8", errors="replace")
        for table in sorted(tables):
            if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(table)}(?![A-Za-z0-9_])", dict_text):
                violations.append(
                    DocViolation(
                        rule="D1",
                        location=dict_rel,
                        detail=f"ORM 表 `{table}` 未在数据字典中登记",
                        fix=f"在 {dict_rel} 补充 `{table}` 表字段契约与关系说明",
                    )
                )
        for line_no, line in enumerate(dict_text.splitlines(), start=1):
            row_match = _DICT_TABLE_ROW_RE.match(line)
            if not row_match:
                continue
            tbl_name, col_cell = row_match.group(1), row_match.group(2)
            if tbl_name not in table_cols:
                continue
            orm_col_set = table_cols[tbl_name]
            valid_dict_cols = orm_col_set | {"id", "created_at", "updated_at"}
            for col in sorted(orm_col_set):
                if not re.search(
                    rf"(?<![A-Za-z0-9_]){re.escape(col)}(?![A-Za-z0-9_])", col_cell
                ):
                    violations.append(
                        DocViolation(
                            rule="D1",
                            location=f"{dict_rel}:{line_no}",
                            detail=f"数据字典 `{tbl_name}` 行漏记 ORM 列 `{col}`",
                            fix=f"在 {dict_rel}:{line_no} 字段清单补充 `{col}`",
                        )
                    )
            for part in col_cell.split(","):
                col_match = _DICT_CELL_LEAD_COL_RE.match(part.strip())
                if not col_match:
                    continue
                cand = col_match.group(1)
                if cand.startswith(("ix_", "uq_", "fk_")) or cand in {"vector", "default"}:
                    continue
                if cand not in valid_dict_cols:
                    violations.append(
                        DocViolation(
                            rule="D1",
                            location=f"{dict_rel}:{line_no}",
                            detail=f"数据字典 `{tbl_name}` 行包含不存在的列 `{cand}`",
                            fix=f"对照 ORM 模型移除 {dict_rel}:{line_no} 中的列 `{cand}`",
                        )
                    )

    for rel in DB_FACT_DOCS:
        doc_path = repo_root / rel
        if not doc_path.is_file():
            continue
        text = doc_path.read_text(encoding="utf-8", errors="replace")
        if tables:
            for match in _TABLE_COUNT_RE.finditer(text):
                stated = int(match.group(1))
                if stated != len(tables):
                    violations.append(
                        DocViolation(
                            rule="D1",
                            location=rel,
                            detail=(
                                f"表数量口径漂移：文档写「{match.group(0)}」，"
                                f"实际 ORM 共 {len(tables)} 张表"
                            ),
                            fix=f"将 {rel} 中的表数量更新为 {len(tables)}",
                        )
                    )
        if mig_range is not None:
            _min_mig, max_mig = mig_range
            for match in _MIGRATION_RANGE_RE.finditer(text):
                prefix = text[max(0, match.start() - 16) : match.start()]
                if re.search(r"ADR\s*[(\[（-]?\s*$", prefix, re.IGNORECASE):
                    continue
                if match.group(1) != max_mig:
                    violations.append(
                        DocViolation(
                            rule="D1",
                            location=rel,
                            detail=(
                                f"Alembic 迁移范围漂移：文档写「{match.group(0)}」，"
                                f"实际最新为 `0001–{max_mig}`"
                            ),
                            fix=f"将 {rel} 中的迁移范围更新至 `0001–{max_mig}`",
                        )
                    )
    return violations


def _iter_link_checked_markdown(repo_root: Path) -> list[Path]:
    files: list[Path] = list(sorted(repo_root.glob("*.md")))
    scripts_readme = repo_root / "scripts" / "README.md"
    if scripts_readme.is_file():
        files.append(scripts_readme)
    docs_dir = repo_root / "docs"
    if docs_dir.is_dir():
        for md in sorted(docs_dir.rglob("*.md")):
            if "archive" in md.relative_to(docs_dir).parts:
                continue
            files.append(md)
    return files


def _clean_link_target(raw_target: str) -> str:
    cleaned = raw_target.strip()
    if cleaned.startswith("<") and ">" in cleaned:
        return cleaned[1 : cleaned.index(">")].strip()
    return re.split(r'\s+(?=["\'])', cleaned, maxsplit=1)[0].strip()


def _check_d4_markdown_links(repo_root: Path) -> list[DocViolation]:
    """D4：扫描现态文档中的相对死链并禁止 ``file://`` URI。"""
    violations: list[DocViolation] = []
    resolved_root = repo_root.resolve()
    for md_path in _iter_link_checked_markdown(repo_root):
        rel_doc = md_path.relative_to(repo_root).as_posix()
        lines = md_path.read_text(encoding="utf-8", errors="replace").splitlines()
        in_fence = False
        for lineno, line in enumerate(lines, start=1):
            if _FENCE_RE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            stripped = _INLINE_CODE_RE.sub("", line)
            for uri_match in _FILE_URI_RE.finditer(stripped):
                violations.append(
                    DocViolation(
                        rule="D4",
                        location=f"{rel_doc}:{lineno}",
                        detail=f"禁止在现态文档中使用本机路径 `{uri_match.group(0)}`",
                        fix=f"将 {rel_doc}:{lineno} 中的 `file://` URI 替换为仓库相对路径",
                    )
                )
            for match in _MD_LINK_RE.finditer(stripped):
                target = _clean_link_target(match.group(1))
                if not target or target.startswith("#"):
                    continue
                lower = target.lower()
                if lower.startswith("file://") or any(
                    lower.startswith(scheme) for scheme in _EXTERNAL_SCHEMES
                ):
                    continue
                path_part = unquote(target.split("#", 1)[0].split("?", 1)[0]).strip()
                if not path_part:
                    continue
                candidate = (
                    (repo_root / path_part.lstrip("/"))
                    if path_part.startswith("/")
                    else (md_path.parent / path_part)
                )
                try:
                    resolved = candidate.resolve()
                    in_repo = resolved.is_relative_to(resolved_root)
                except OSError:
                    in_repo = False
                    resolved = candidate
                if not in_repo or not resolved.exists():
                    violations.append(
                        DocViolation(
                            rule="D4",
                            location=f"{rel_doc}:{lineno}",
                            detail=f"Markdown 相对链接失效：`{target}` 指向目标不存在",
                            fix=f"修正 {rel_doc}:{lineno} 链接路径或移除失效引用",
                        )
                    )
    return violations


def _check_d5_doc_indexes(repo_root: Path) -> list[DocViolation]:
    """D5：校验 ``docs/adr/README.md`` 与 ``docs/README.md`` 索引登记完整度。"""
    violations: list[DocViolation] = []

    adr_dir = repo_root / "docs" / "adr"
    adr_index = adr_dir / "README.md"
    if adr_dir.is_dir() and adr_index.is_file():
        adr_text = adr_index.read_text(encoding="utf-8", errors="replace")
        for md in sorted(adr_dir.glob("*.md")):
            if _ADR_FILE_RE.match(md.name) and md.name not in adr_text:
                violations.append(
                    DocViolation(
                        rule="D5",
                        location="docs/adr/README.md",
                        detail=f"ADR 文档 `{md.name}` 未在 `docs/adr/README.md` 索引登记",
                        fix=f"在 docs/adr/README.md 补充 `{md.name}` 条目",
                    )
                )

    docs_dir = repo_root / "docs"
    docs_index = docs_dir / "README.md"
    if docs_dir.is_dir() and docs_index.is_file():
        index_text = docs_index.read_text(encoding="utf-8", errors="replace")
        for subdir in INDEXED_DOCS_SUBDIRS:
            folder = docs_dir / subdir
            if not folder.is_dir():
                continue
            for md in sorted(folder.glob("*.md")):
                if md.name == "README.md":
                    continue
                if md.name not in index_text:
                    violations.append(
                        DocViolation(
                            rule="D5",
                            location="docs/README.md",
                            detail=f"现态文档 `docs/{subdir}/{md.name}` 未在 `docs/README.md` 登记",
                            fix=f"在 docs/README.md 索引中补充 `{subdir}/{md.name}`",
                        )
                    )
    return violations


def check_doc_governance(repo_root: Path = REPO_ROOT) -> list[DocViolation]:
    """执行全量 D1 / D4 / D5 文档防漂移校验。"""
    violations: list[DocViolation] = []
    violations.extend(_check_d1_database_truth(repo_root))
    violations.extend(_check_d4_markdown_links(repo_root))
    violations.extend(_check_d5_doc_indexes(repo_root))
    return violations


def compute_doc_sync_advisories(changed_files: list[str]) -> list[DocSyncAdvisory]:
    """D6：按变更文件路径计算待同步核对的权威文档清单（同批已修改文档自动消警）。"""
    normalized = sorted({p.replace("\\", "/").lstrip("./") for p in changed_files if p.strip()})
    changed_set = set(normalized)
    advisories: list[DocSyncAdvisory] = []
    for doc_path, reason, patterns in DOC_SYNC_RULES:
        if doc_path in changed_set:
            continue
        triggers = tuple(
            path for path in normalized if any(fnmatchcase(path, pat) for pat in patterns)
        )
        if triggers:
            advisories.append(
                DocSyncAdvisory(doc_path=doc_path, reason=reason, triggers=triggers)
            )
    return advisories


def _git_changed_files(repo_root: Path) -> list[str]:
    git_bin = shutil.which("git")
    if git_bin is None:
        return []
    proc = subprocess.run(  # noqa: S603
        [git_bin, "status", "--porcelain"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return []
    files: list[str] = []
    for raw in proc.stdout.splitlines():
        if len(raw) < 4:
            continue
        entry = raw[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        files.append(entry.strip('"').replace("\\", "/"))
    return files


def main(argv: list[str] | None = None) -> int:
    """命令行入口：支持全量 D1/D4/D5 校验与 ``--diff``（D6）变更联动提醒。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="SpikeAI v2 文档防漂移与真相源治理校验器")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    parser.add_argument("--diff", action="store_true", help="按当前 Git 变更输出关联文档提醒")
    parser.add_argument(
        "--strict-diff",
        action="store_true",
        help="与 --diff 联用：存在未同步的关联文档提醒时返回非 0",
    )
    args = parser.parse_args(argv)

    if args.diff:
        advisories = compute_doc_sync_advisories(_git_changed_files(REPO_ROOT))
        if args.json:
            print(json.dumps([asdict(a) for a in advisories], ensure_ascii=False, indent=2))
        elif not advisories:
            print("[doc_governance] diff: 无需额外同步的核心文档")
        else:
            print(f"[doc_governance] diff: 检测到 {len(advisories)} 份关联文档建议核对同步：")
            for adv in advisories:
                print(f"  - {adv.doc_path}（{adv.reason}）")
                print(f"    触发文件：{', '.join(adv.triggers[:5])}")
        return 1 if (args.strict_diff and advisories) else 0

    violations = check_doc_governance(REPO_ROOT)
    if args.json:
        print(json.dumps([asdict(v) for v in violations], ensure_ascii=False, indent=2))
        return 0 if not violations else 1

    if not violations:
        print("[doc_governance] PASS (D1/D4/D5 全部一致)")
        return 0

    print(f"[doc_governance] FAIL ({len(violations)} 条文档漂移违规)")
    for item in violations:
        print(f"  [{item.rule}] {item.location}")
        print(f"      问题：{item.detail}")
        print(f"      修复：{item.fix}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
