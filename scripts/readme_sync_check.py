# ruff: noqa: RUF001, RUF002, RUF003
"""目录级契约 README 同步与防漂移校验器（R1–R6）。

零外部依赖实现六项静态与 Git 结构联动检查：
- R1 (目录覆盖度)：纳管根下包含受管代码文件的非豁免目录必须存在 ``README.md``；
- R2 (模块与子目录登记)：目录 ``README.md`` 须登记同级受管代码文件名及含代码的直接子目录；
- R3 (锚点文件存在性)：形如 ``[rel_file]`` 或 ``[rel_file:Symbol]`` 的锚点文件须存在且未越界；
- R4 (符号存在性)：Python 锚点经 ``ast.parse`` 校验，TS/TSX/JS 锚点校验真实标识符；
- R5 (反易腐断言)：禁止硬编码文件计数或“无子目录”等易腐结构断言；
- R6 (Git 结构变更联动)：``--diff`` 模式下检查代码文件 A/D/R 变更是否同步更新同目录 ``README.md``。

Usage:
    >>> from pathlib import Path
    >>> violations = check_readme_sync(Path("."))  # doctest: +SKIP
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
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

#: 纳管的核心源码根目录（相对仓库根）。
README_MANAGED_ROOTS: tuple[str, ...] = (
    "backend/src/app",
    "frontend/src",
    "admin/src",
    "packages/api-types/src",
    "scripts",
)

#: 豁免目录名称集合。
README_EXCLUDED_DIRS: frozenset[str] = frozenset(
    {
        "__pycache__",
        "__tests__",
        "generated",
        "assets",
        "styles",
        "fixtures",
        "node_modules",
        "test",
        "tests",
    }
)

#: 豁免文件名集合（包入口或类型垫片）。
README_EXCLUDED_FILES: frozenset[str] = frozenset({"__init__.py", "vite-env.d.ts"})

#: 受管生产源码扩展名。
CODE_EXTS: tuple[str, ...] = (".py", ".ts", ".tsx", ".mjs", ".js")

#: 匹配 `` `[path/to/file.ext]` `` 或 `` `[path/to/file.ext:Symbol]` `` 精确代码锚点。
CODE_ANCHOR_RE: re.Pattern[str] = re.compile(
    r"`\[([A-Za-z0-9_./-]+\.(?:py|ts|tsx|mjs|js))(?::([A-Za-z0-9_.<>-]+))?\]`"
)

README_FRAGILE_COUNT_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:共|全部|包含|由)\s*(?:\d+|[一二三四五六七八九十]+)\s*个\s*"
        r"(?:扁平(?:的)?\s*)?(?:Python\s*|TypeScript\s*|React\s*|Schema\s*)?"
        r"(?:模块|文件|子目录|脚本模块|服务模块|路由模块)"
    ),
    re.compile(r"(?:无|不存在|不包含)(?:代码)?子目录"),
)


@dataclass(frozen=True)
class ReadmeViolation:
    """单条目录级契约 README 漂移违规记录。"""

    rule: str
    location: str
    detail: str
    fix: str
    directory: str


def is_managed_code_file(filename: str) -> bool:
    """判断文件名是否为受管生产源码文件（豁免声明与单测文件）。"""
    if filename in README_EXCLUDED_FILES:
        return False
    if filename.endswith((".d.ts", ".test.ts", ".test.tsx", ".test.js", ".test.py")):
        return False
    if filename.endswith((".spec.ts", ".spec.tsx", ".spec.js", ".spec.py")):
        return False
    return filename.endswith(CODE_EXTS)


def _is_excluded_rel_path(rel_parts: tuple[str, ...]) -> bool:
    return any(part in README_EXCLUDED_DIRS or part.startswith(".") for part in rel_parts)


def _directory_has_code_recursive(directory: Path) -> bool:
    for _dirpath, dirnames, filenames in os.walk(directory):
        dirnames[:] = sorted(
            d for d in dirnames if d not in README_EXCLUDED_DIRS and not d.startswith(".")
        )
        if any(is_managed_code_file(fn) for fn in filenames):
            return True
    return False


def extract_python_symbols(py_path: Path) -> set[str]:
    """解析 Python 源码 AST 并提取模块与类内定义符号集合。"""
    source = py_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(py_path))
    symbols: set[str] = {"<module>", "__doc__"}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.add(node.name)
        elif isinstance(node, ast.ClassDef):
            symbols.add(node.name)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.add(f"{node.name}.{item.name}")
                elif isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            symbols.add(f"{node.name}.{target.id}")
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    symbols.add(f"{node.name}.{item.target.id}")
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            symbols.add(node.target.id)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                symbols.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                symbols.add(alias.asname or alias.name.split(".")[0])
    return symbols


def is_frontend_pseudo_symbol(symbol: str) -> bool:
    """判断前端锚点符号是否为模块级通用标记。"""
    return symbol in ("module", "default")


def _frontend_symbol_exists(src_text: str, symbol: str) -> bool:
    leaf = symbol.split(".")[-1]
    return bool(re.search(rf"\b{re.escape(leaf)}\b", src_text))


def _check_directory_readme(
    dirpath: Path,
    dirnames: list[str],
    filenames: list[str],
    repo_root: Path,
    py_sym_cache: dict[Path, set[str]],
    text_cache: dict[Path, str],
) -> list[ReadmeViolation]:
    violations: list[ReadmeViolation] = []
    rel_dir = dirpath.relative_to(repo_root).as_posix()
    code_files = sorted(fn for fn in filenames if is_managed_code_file(fn))
    readme_path = dirpath / "README.md"

    if not readme_path.is_file():
        if code_files:
            violations.append(
                ReadmeViolation(
                    rule="R1",
                    location=rel_dir,
                    detail=f"目录含受管代码文件（如 {code_files[0]}），但缺少契约 README.md",
                    fix=f"创建 {rel_dir}/README.md，并在其父目录 README.md 登记该子目录",
                    directory=rel_dir,
                )
            )
        return violations

    readme_rel = readme_path.relative_to(repo_root).as_posix()
    readme_text = readme_path.read_text(encoding="utf-8", errors="replace")

    for fn in code_files:
        if fn not in readme_text:
            violations.append(
                ReadmeViolation(
                    rule="R2",
                    location=readme_rel,
                    detail=f"同级代码文件 `{fn}` 未在 {readme_rel} 中登记",
                    fix=f"在 {readme_rel} 的接口契约中补充 `[{fn}]` 及其职责说明",
                    directory=rel_dir,
                )
            )

    for subdir in dirnames:
        sub_path = dirpath / subdir
        if _directory_has_code_recursive(sub_path) and not re.search(
            rf"\b{re.escape(subdir)}\b", readme_text
        ):
            violations.append(
                ReadmeViolation(
                    rule="R2",
                    location=readme_rel,
                    detail=f"含代码直接子目录 `{subdir}/` 未在 {readme_rel} 中登记",
                    fix=f"在 {readme_rel} 补充子目录链接 `[{subdir}/]({subdir}/README.md)`",
                    directory=rel_dir,
                )
            )

    repo_resolved = repo_root.resolve()
    for match in CODE_ANCHOR_RE.finditer(readme_text):
        rel_file, symbol = match.group(1), match.group(2)
        target = (dirpath / rel_file).resolve()
        if not target.is_relative_to(repo_resolved) or not target.is_file():
            violations.append(
                ReadmeViolation(
                    rule="R3",
                    location=readme_rel,
                    detail=f"代码锚点 `{match.group(0)}` 指向的文件不存在或越界",
                    fix=f"核对相对路径或移除失效锚点 {match.group(0)}",
                    directory=rel_dir,
                )
            )
            continue

        if not symbol:
            continue

        if target.suffix == ".py":
            if target not in py_sym_cache:
                try:
                    py_sym_cache[target] = extract_python_symbols(target)
                except (SyntaxError, OSError) as exc:
                    violations.append(
                        ReadmeViolation(
                            rule="R4",
                            location=readme_rel,
                            detail=f"解析锚点目标 `{rel_file}` AST 失败: {exc}",
                            fix=f"修复 {target.relative_to(repo_resolved).as_posix()} 的语法错误",
                            directory=rel_dir,
                        )
                    )
                    continue
            if symbol not in py_sym_cache[target]:
                violations.append(
                    ReadmeViolation(
                        rule="R4",
                        location=readme_rel,
                        detail=f"Python 符号锚点 `{match.group(0)}` 在 `{rel_file}` 中未定义",
                        fix=f"更新为真实符号名，勿保留失效符号 {symbol}",
                        directory=rel_dir,
                    )
                )
        elif target.suffix in (".ts", ".tsx", ".js", ".mjs"):
            if is_frontend_pseudo_symbol(symbol):
                continue
            if target not in text_cache:
                text_cache[target] = target.read_text(encoding="utf-8", errors="replace")
            if not _frontend_symbol_exists(text_cache[target], symbol):
                violations.append(
                    ReadmeViolation(
                        rule="R4",
                        location=readme_rel,
                        detail=f"前端符号锚点 `{match.group(0)}` 在 `{rel_file}` 中未找到",
                        fix=f"更新为 `{rel_file}` 内真实导出的符号名或移除符号后缀",
                        directory=rel_dir,
                    )
                )

    for line_no, line in enumerate(readme_text.splitlines(), 1):
        for pat in README_FRAGILE_COUNT_PATTERNS:
            hit = pat.search(line)
            if hit:
                violations.append(
                    ReadmeViolation(
                        rule="R5",
                        location=f"{readme_rel}:{line_no}",
                        detail=f"出现易腐结构断言 `{hit.group(0)}`",
                        fix="改用职责边界描述与模块清单，删除文件计数或无子目录断言",
                        directory=rel_dir,
                    )
                )
                break

    return violations


def check_readme_sync(
    repo_root: Path = REPO_ROOT,
    managed_roots: tuple[str, ...] = README_MANAGED_ROOTS,
) -> list[ReadmeViolation]:
    """在全仓纳管源码根下执行 R1–R5 目录级契约 README 同步校验。"""
    violations: list[ReadmeViolation] = []
    py_sym_cache: dict[Path, set[str]] = {}
    text_cache: dict[Path, str] = {}

    for root_rel in managed_roots:
        base_dir = repo_root / root_rel
        if not base_dir.is_dir():
            continue
        for dirpath_str, dirnames, filenames in os.walk(base_dir):
            dirnames[:] = sorted(
                d for d in dirnames if d not in README_EXCLUDED_DIRS and not d.startswith(".")
            )
            violations.extend(
                _check_directory_readme(
                    dirpath=Path(dirpath_str),
                    dirnames=dirnames,
                    filenames=sorted(filenames),
                    repo_root=repo_root,
                    py_sym_cache=py_sym_cache,
                    text_cache=text_cache,
                )
            )
    return violations


def _git_diff_entries(repo_root: Path, base_ref: str | None) -> list[tuple[str, list[str]]]:
    git_bin = shutil.which("git")
    if git_bin is None:
        raise RuntimeError("未找到 git 可执行文件")
    cmds: list[list[str]] = (
        [[git_bin, "diff", "--name-status", f"{base_ref}...HEAD"]]
        if base_ref
        else [
            [git_bin, "diff", "--cached", "--name-status"],
            [git_bin, "diff", "--name-status"],
        ]
    )
    entries: list[tuple[str, list[str]]] = []
    for cmd in cmds:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=repo_root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"执行 {' '.join(cmd)} 失败: {proc.stderr.strip()}")
        for raw in proc.stdout.splitlines():
            if not raw.strip():
                continue
            parts = raw.split("\t")
            status = parts[0].strip()
            paths = [p.strip().replace("\\", "/") for p in parts[1:] if p.strip()]
            if paths:
                entries.append((status, paths))
    return entries


def check_readme_diff(
    repo_root: Path = REPO_ROOT,
    base_ref: str | None = None,
    managed_roots: tuple[str, ...] = README_MANAGED_ROOTS,
) -> list[ReadmeViolation]:
    """R6：检查发生 A/D/R 结构变更的纳管目录是否同步更新同目录 ``README.md``。"""
    entries = _git_diff_entries(repo_root, base_ref)
    changed_readmes: set[str] = set()
    structural_changes: dict[str, set[str]] = defaultdict(set)

    for status, paths in entries:
        code = status[0]
        for p in paths:
            if p.endswith("/README.md") or p == "README.md":
                changed_readmes.add(p)
        if code not in ("A", "D", "R"):
            continue
        for p in paths:
            if not any(p.startswith(f"{root}/") for root in managed_roots):
                continue
            rel_obj = Path(p)
            if _is_excluded_rel_path(rel_obj.parts[:-1]):
                continue
            if not is_managed_code_file(rel_obj.name):
                continue
            dir_rel = rel_obj.parent.as_posix()
            if code == "D" and not (repo_root / dir_rel).is_dir():
                continue
            structural_changes[dir_rel].add(f"{status}:{rel_obj.name}")

    violations: list[ReadmeViolation] = []
    for dir_rel, changes in sorted(structural_changes.items()):
        expected_readme = f"{dir_rel}/README.md"
        if expected_readme not in changed_readmes:
            summary = ", ".join(sorted(changes))
            violations.append(
                ReadmeViolation(
                    rule="R6",
                    location=expected_readme,
                    detail=f"目录发生结构变更 ({summary})，但 {expected_readme} 未同步进入本次变更",
                    fix=f"核对并更新 {expected_readme} 后重新暂存提交",
                    directory=dir_rel,
                )
            )
    return violations


def summarize_violations_by_dir(
    violations: list[ReadmeViolation],
) -> dict[str, list[dict[str, str]]]:
    """按目录聚合违规明细，供 CLI 与 JSON 报告复用。"""
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for item in violations:
        grouped[item.directory].append(asdict(item))
    return dict(sorted(grouped.items()))


def main(argv: list[str] | None = None) -> int:
    """命令行入口：支持全量 R1–R5 检查、``--diff``（R6）与 ``--json`` 输出。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="目录级契约 README 同步与防漂移检查器")
    parser.add_argument("--json", action="store_true", help="按目录聚合输出 JSON 报告")
    parser.add_argument("--diff", action="store_true", help="执行 R6 Git 结构变更联动检查")
    parser.add_argument("--base-ref", default=None, help="与 --diff 联用，指定 git 基准分支")
    args = parser.parse_args(argv)

    violations = (
        check_readme_diff(REPO_ROOT, base_ref=args.base_ref)
        if args.diff
        else check_readme_sync(REPO_ROOT)
    )

    if args.json:
        payload = {
            "mode": "readme_diff" if args.diff else "readme_sync",
            "total": len(violations),
            "directories": summarize_violations_by_dir(violations),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if not violations else 1

    label = "readme_diff" if args.diff else "readme_sync"
    if not violations:
        print(f"[{label}] PASS (0 违规)")
        return 0

    for item in violations:
        print(f"  [{item.rule}] {item.location}")
        print(f"      问题：{item.detail}")
        print(f"      修复：{item.fix}")
    dir_count = len(summarize_violations_by_dir(violations))
    print(f"\n[{label}] 共 {len(violations)} 条违规（涉及 {dir_count} 个目录）")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
