# ruff: noqa: RUF001, RUF002, RUF003
"""SpikeAI v2 统一质量门禁执行器（Single Source of Truth for Gates）。

收敛后端、治理脚本、C 端前端、运营管理后台、OpenAPI 契约与安全卫生检查为单一权威入口，
本地 ``pre-commit`` / ``pre-push`` 钩子与 GitHub Actions CI 均复用本脚本执行。

Usage:
    python scripts/gates.py all
    python scripts/gates.py fast --agent
    python scripts/gates.py static --only backend
    python scripts/gates.py test --only scripts
    python scripts/gates.py build --only frontend
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

try:
    from scripts.doc_governance_check import (
        DocSyncAdvisory,
        compute_doc_sync_advisories,
    )
except ImportError:
    from doc_governance_check import (  # type: ignore[no-redef]
        DocSyncAdvisory,
        compute_doc_sync_advisories,
    )

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NOISE_LINE_PREFIXES: tuple[str, ...] = (
    "When testing, code that causes React state updates",
    "This ensures that you're testing the behavior",
    "Learn more at https://react.dev/link/wrap-tests-with-act",
    "/* fire events that update state */",
    "/* assert on the output */",
    "act(() => {",
    "});",
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _ensure_utf8_stdio() -> None:
    """将标准输出与错误流切换至 UTF-8，避免 Windows 终端编码异常。"""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _child_env() -> dict[str, str]:
    """构造子进程环境：强制 UTF-8 输出并清理 ``VIRTUAL_ENV`` 冲突变量。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.pop("VIRTUAL_ENV", None)
    return env


def _resolve_executable(program: str) -> str | None:
    """跨平台解析命令路径，Windows 优先匹配 ``.cmd`` / ``.exe`` 并避开 ``.ps1``。"""
    if sys.platform == "win32":
        for candidate in (f"{program}.cmd", f"{program}.exe", program):
            found = shutil.which(candidate)
            if found and not found.lower().endswith(".ps1"):
                return found
    return shutil.which(program)


@dataclass(frozen=True)
class Gate:
    """单个质量门禁定义。"""

    name: str
    group: str
    cwd: str
    cmd: list[str]
    hint: str = ""


GATES: list[Gate] = [
    Gate(
        name="backend: ruff",
        group="static",
        cwd="backend",
        cmd=["uv", "run", "ruff", "check", "."],
        hint="可先运行 uv run --project backend ruff check --fix . 自动修复导入与格式问题",
    ),
    Gate(
        name="backend: mypy",
        group="static",
        cwd="backend",
        cmd=["uv", "run", "mypy", "src"],
        hint="mypy strict 模式校验失败，请补齐完整类型标注",
    ),
    Gate(
        name="scripts: ruff",
        group="static",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "ruff",
            "check",
            "--no-cache",
            "--config",
            "backend/pyproject.toml",
            "scripts",
            "dev.py",
        ],
        hint="scripts/ 或 dev.py ruff 检查失败，请检查导入与代码规范",
    ),
    Gate(
        name="scripts: mypy",
        group="static",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "mypy",
            "--cache-dir",
            "backend/.mypy_cache",
            "--config-file",
            "backend/pyproject.toml",
            "--strict",
            "--explicit-package-bases",
            "--exclude",
            "^scripts/tests/",
            "scripts",
            "dev.py",
        ],
        hint="scripts/ 或 dev.py mypy --strict 校验失败，请补齐类型标注",
    ),
    Gate(
        name="frontend: typecheck",
        group="static",
        cwd="frontend",
        cmd=["pnpm", "run", "typecheck"],
        hint="C 端前端类型检查失败，请按报错行号修复且勿滥用 any",
    ),
    Gate(
        name="frontend: biome",
        group="static",
        cwd="frontend",
        cmd=["pnpm", "run", "check:biome"],
        hint="C 端前端 Biome 静态检查或格式化失败",
    ),
    Gate(
        name="frontend: lint:ui",
        group="static",
        cwd="frontend",
        cmd=["pnpm", "run", "lint:ui"],
        hint="违反 C 端前端 UI 规范，请按提示行号修复",
    ),
    Gate(
        name="admin: typecheck",
        group="static",
        cwd="admin",
        cmd=["pnpm", "run", "typecheck"],
        hint="管理后台类型检查失败，请按报错行号修复且勿滥用 any",
    ),
    Gate(
        name="admin: biome",
        group="static",
        cwd="admin",
        cmd=["pnpm", "run", "check:biome"],
        hint="管理后台 Biome 静态检查或格式化失败",
    ),
    Gate(
        name="admin: lint:ui",
        group="static",
        cwd="admin",
        cmd=["pnpm", "run", "lint:ui"],
        hint="违反管理后台 UI 规范，请按提示行号修复",
    ),
    Gate(
        name="contract: openapi",
        group="static",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "python",
            "scripts/export_openapi.py",
            "--check",
        ],
        hint=(
            "后端 OpenAPI 与 packages/api-types/src/openapi.d.ts 存在漂移，"
            "请运行 pnpm run gen:api-types"
        ),
    ),
    Gate(
        name="repo: security",
        group="static",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "python",
            "scripts/security_scan.py",
            "--strict",
        ],
        hint="命中静态安全高危项（密钥 / 危险执行 / shell=True / verify=False / 未净化 HTML）",
    ),
    Gate(
        name="backend: pytest",
        group="test",
        cwd="backend",
        cmd=["uv", "run", "pytest", "-q"],
        hint="后端单元测试失败，请排查对应测试与环境配置",
    ),
    Gate(
        name="scripts: pytest",
        group="test",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "python",
            "-B",
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            "scripts/tests",
        ],
        hint="工程治理脚本自测失败，请排查 scripts/tests/",
    ),
    Gate(
        name="frontend: test:unit",
        group="test",
        cwd="frontend",
        cmd=["pnpm", "run", "test:unit"],
        hint="C 端前端 Vitest 单元测试失败",
    ),
    Gate(
        name="admin: test:unit",
        group="test",
        cwd="admin",
        cmd=["pnpm", "run", "test:unit"],
        hint="管理后台 Vitest 单元测试失败",
    ),
    Gate(
        name="frontend: build",
        group="build",
        cwd="frontend",
        cmd=["pnpm", "run", "build"],
        hint="C 端前端生产构建失败，请检查导入与资源路径",
    ),
    Gate(
        name="admin: build",
        group="build",
        cwd="admin",
        cmd=["pnpm", "run", "build"],
        hint="管理后台生产构建失败，请检查导入与资源路径",
    ),
    Gate(
        name="repo: hygiene",
        group="hygiene",
        cwd=".",
        cmd=[
            "uv",
            "run",
            "--project",
            "backend",
            "python",
            "scripts/hygiene_check.py",
            "all",
        ],
        hint=(
            "全仓卫生门禁未通过（孤儿文件 / 文档续命警告 / 根目录 / "
            "DDL / any / 规模 / README / 注释）"
        ),
    ),
]

GROUPS: dict[str, list[str]] = {
    "all": ["static", "test", "build", "hygiene"],
    "fast": ["fast"],
    "static": ["static"],
    "test": ["test"],
    "build": ["build"],
    "hygiene": ["hygiene"],
}

#: 高风险变更路径 glob 清单（用于 fast 模式输出语义审查提醒，不阻断门禁）。
OCR_HIGH_RISK_PATTERNS: tuple[str, ...] = (
    "backend/src/app/models/**",
    "backend/migrations/**",
    "backend/src/app/core/security.py",
    "backend/src/app/core/crypto.py",
    "backend/src/app/core/rbac.py",
    "backend/src/app/core/storage.py",
    "backend/src/app/api/v1/auth.py",
    "backend/src/app/api/v1/wallet.py",
    "backend/src/app/services/wallet*.py",
    "backend/src/app/services/billing*.py",
    "backend/src/app/services/card_parser*.py",
    "frontend/src/stores/**",
    "frontend/src/services/**",
    "admin/src/stores/**",
    "admin/src/services/**",
)


def _is_ocr_ignorable_file(norm_path: str) -> bool:
    """过滤目录契约文档、包占位与单测文件。"""
    name = norm_path.rsplit("/", 1)[-1]
    if name in ("README.md", ".gitkeep", "__init__.py"):
        return True
    return name.endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx"))


def _ocr_advisory(changed: list[str]) -> list[str]:
    """筛选命中高风险路径的变更文件列表（仅作提醒）。"""
    matched: list[str] = []
    seen: set[str] = set()
    for raw in changed:
        norm = raw.replace("\\", "/").lstrip("./")
        if norm in seen or _is_ocr_ignorable_file(norm):
            continue
        if any(fnmatchcase(norm, pat) for pat in OCR_HIGH_RISK_PATTERNS):
            seen.add(norm)
            matched.append(norm)
    return matched


def _changed_files() -> list[str]:
    """收集工作区已修改、已暂存与未跟踪文件的仓库相对路径。"""
    git_bin = shutil.which("git")
    if git_bin is None:
        return []
    proc = subprocess.run(  # noqa: S603
        [git_bin, "status", "--porcelain", "-uall"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return []
    paths: list[str] = []
    for raw in proc.stdout.splitlines():
        if len(raw) < 4:
            continue
        entry = raw[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        paths.append(entry.strip('"').replace("\\", "/"))
    return paths


def _select_fast_gates(changed: list[str]) -> list[Gate]:
    """按变更目录路由秒级快检门禁集合（默认始终包含 security 与 hygiene）。"""
    by_name = {g.name: g for g in GATES}
    selected_names: list[str] = []

    def _add(name: str) -> None:
        if name in by_name and name not in selected_names:
            selected_names.append(name)

    has_backend = any(p.startswith("backend/") for p in changed)
    has_frontend = any(p.startswith(("frontend/", "packages/api-types/")) for p in changed)
    has_admin = any(p.startswith(("admin/", "packages/api-types/")) for p in changed)
    has_scripts = any(p.startswith("scripts/") or p == "dev.py" for p in changed)
    has_api_contract = any(
        p.startswith(
            ("backend/src/app/api/", "backend/src/app/schemas/", "scripts/export_openapi.py")
        )
        or p == "backend/src/app/main.py"
        for p in changed
    )

    if has_backend:
        _add("backend: ruff")
        _add("backend: mypy")
    if has_scripts:
        _add("scripts: ruff")
        _add("scripts: mypy")
        _add("scripts: pytest")
    if has_frontend:
        _add("frontend: biome")
        _add("frontend: lint:ui")
        _add("frontend: typecheck")
    if has_admin:
        _add("admin: biome")
        _add("admin: lint:ui")
        _add("admin: typecheck")
    if has_api_contract:
        _add("contract: openapi")

    _add("repo: security")
    _add("repo: hygiene")
    selected = [by_name[n] for n in selected_names]

    be_tests = [
        p[len("backend/") :]
        for p in changed
        if p.startswith("backend/tests/")
        and Path(p).name.startswith("test_")
        and p.endswith(".py")
        and (REPO_ROOT / p).is_file()
    ]
    if be_tests:
        selected.append(
            Gate(
                name="backend: pytest (changed)",
                group="fast",
                cwd="backend",
                cmd=["uv", "run", "pytest", "-q", *be_tests],
                hint="变更关联的后端单测失败",
            )
        )

    for scope_dir in ("frontend", "admin"):
        changed_tests = [
            p[len(f"{scope_dir}/") :]
            for p in changed
            if p.startswith(f"{scope_dir}/src/")
            and p.endswith((".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx"))
            and (REPO_ROOT / p).is_file()
        ]
        if changed_tests:
            selected.append(
                Gate(
                    name=f"{scope_dir}: vitest (changed)",
                    group="fast",
                    cwd=scope_dir,
                    cmd=["pnpm", "exec", "vitest", "run", *changed_tests],
                    hint=f"变更关联的 {scope_dir} 单测失败",
                )
            )
    return selected


def _compact_failure_excerpt(output: str, max_lines: int = 20) -> str:
    """压缩门禁失败输出：移除 ANSI 转义与测试噪音行，保留前 ``max_lines`` 行。"""
    cleaned = _ANSI_ESCAPE_RE.sub("", output)
    kept: list[str] = []
    for raw in cleaned.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            continue
        if any(stripped.startswith(prefix) for prefix in _NOISE_LINE_PREFIXES):
            continue
        if stripped.startswith("stderr |") and "act(" in stripped:
            continue
        if "was not wrapped in act(...)" in stripped:
            continue
        kept.append(line)
    if len(kept) <= max_lines:
        return "\n".join(kept)
    return "\n".join([*kept[:max_lines], f"... ({len(kept) - max_lines} lines omitted)"])


def run_gate(gate: Gate) -> tuple[bool, float, str]:
    """执行单个门禁项并返回 ``(是否通过, 耗时秒数, 失败尾日志)``。"""
    resolved = _resolve_executable(gate.cmd[0])
    if resolved is None:
        return False, 0.0, f"未找到命令 {gate.cmd[0]}，请先安装并确认位于 PATH 中"

    started = time.perf_counter()
    proc = subprocess.run(  # noqa: S603
        [resolved, *gate.cmd[1:]],
        cwd=REPO_ROOT / gate.cwd,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_child_env(),
    )
    elapsed = time.perf_counter() - started
    if proc.returncode == 0:
        return True, elapsed, ""
    tail = (proc.stdout or "") + (proc.stderr or "")
    return False, elapsed, tail.strip()[-2000:]


def _run_gate_batch(
    batch: list[Gate], *, serial: bool, quiet: bool = False
) -> list[tuple[Gate, str]]:
    """执行同组门禁批次（默认线程池并行，``--serial`` 切换串行）。"""
    if serial or len(batch) <= 1:
        failures: list[tuple[Gate, str]] = []
        for gate in batch:
            if not quiet:
                print(f"[gates] > {gate.name} ...", flush=True)
            ok, elapsed, output = run_gate(gate)
            if not quiet:
                status_tag = "PASS" if ok else "FAIL"
                print(f"[gates] {status_tag} {gate.name} ({elapsed:.1f}s)", flush=True)
            if not ok:
                failures.append((gate, output))
        return failures

    if not quiet:
        for gate in batch:
            print(f"[gates] > {gate.name} ...", flush=True)

    results: dict[int, tuple[bool, float, str]] = {}
    with ThreadPoolExecutor(max_workers=min(len(batch), 4)) as pool:
        future_map = {pool.submit(run_gate, gate): idx for idx, gate in enumerate(batch)}
        for fut in as_completed(future_map):
            idx = future_map[fut]
            ok, elapsed, output = fut.result()
            results[idx] = (ok, elapsed, output)
            if not quiet:
                print(
                    f"[gates] {'PASS' if ok else 'FAIL'} {batch[idx].name} ({elapsed:.1f}s)",
                    flush=True,
                )

    return [(batch[idx], results[idx][2]) for idx in range(len(batch)) if not results[idx][0]]


def _group_batches(selected: list[Gate], scope: str) -> list[list[Gate]]:
    """按门禁阶段顺序将已选门禁分组为并行批次。"""
    if scope == "fast":
        return [selected] if selected else []
    batches: list[list[Gate]] = []
    for grp in GROUPS[scope]:
        grp_gates = [g for g in selected if g.group == grp]
        if grp_gates:
            batches.append(grp_gates)
    return batches


def main(argv: list[str] | None = None) -> int:
    """门禁 CLI 主入口。"""
    parser = argparse.ArgumentParser(description="SpikeAI v2 统一质量门禁执行器")
    parser.add_argument("scope", choices=sorted(GROUPS), help="门禁执行范围")
    parser.add_argument(
        "--only",
        choices=["backend", "frontend", "admin", "scripts"],
        help="仅执行指定端的门禁项",
    )
    parser.add_argument("--serial", action="store_true", help="禁用同组并行，按串行顺序执行")
    parser.add_argument(
        "--agent",
        action="store_true",
        help="精简输出模式：全绿输出单行摘要，失败仅输出前 20 行去噪日志",
    )
    args = parser.parse_args(argv)

    _ensure_utf8_stdio()

    if args.scope == "fast":
        changed = _changed_files()
        selected = _select_fast_gates(changed)
        if not args.agent:
            print(
                f"[gates:fast] 检测到 {len(changed)} 个变更文件 -> 执行 {len(selected)} 项快检",
                flush=True,
            )
    else:
        changed = []
        wanted_groups = set(GROUPS[args.scope])
        selected = [g for g in GATES if g.group in wanted_groups]

    if args.only:
        prefix = f"{args.only}:"
        selected = [g for g in selected if g.name.startswith(prefix)]

    if not selected:
        print(f"[gates] 没有匹配的门禁项：scope={args.scope} only={args.only}")
        return 1

    failures: list[tuple[Gate, str]] = []
    total_started = time.perf_counter()
    for batch in _group_batches(selected, args.scope):
        failures.extend(_run_gate_batch(batch, serial=args.serial, quiet=args.agent))

    total = time.perf_counter() - total_started
    passed_count = len(selected) - len(failures)
    advisory = _ocr_advisory(changed) if args.scope == "fast" else []
    doc_advisories: list[DocSyncAdvisory] = (
        compute_doc_sync_advisories(changed) if args.scope == "fast" else []
    )

    if args.agent:
        status = "PASS" if not failures else "FAIL"
        scope_tag = f"{args.scope}:{args.only}" if args.only else args.scope
        print(f"{status} {scope_tag} {passed_count}/{len(selected)} ({total:.1f}s)")
        if advisory:
            print(f"OCR_L1: {', '.join(advisory)}")
        if doc_advisories:
            print(f"DOC_SYNC: {', '.join(item.doc_path for item in doc_advisories)}")
        if failures:
            for gate, output in failures:
                print(f"--- {gate.name} ---")
                excerpt = _compact_failure_excerpt(output, max_lines=20)
                if excerpt:
                    print(excerpt)
                if gate.hint:
                    print(f"hint: {gate.hint}")
            return 1
        return 0

    print(f"\n[gates] 完成：{passed_count}/{len(selected)} 通过，耗时 {total:.1f}s")
    if advisory:
        print(
            f"[gates:fast] 语义复核建议：命中高风险路径 {len(advisory)} 个 -> 建议执行 L2 审查",
            flush=True,
        )
    if doc_advisories:
        print(f"[gates:fast] 文档同步提醒：命中 {len(doc_advisories)} 份关联文档：", flush=True)
        for item in doc_advisories:
            print(f"  - {item.doc_path}（{item.reason}）", flush=True)

    if failures:
        print("\n[gates] 失败详情：")
        for gate, output in failures:
            print(f"\n--- {gate.name} ---")
            if gate.hint:
                print(f"提示：{gate.hint}")
            print(output)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
