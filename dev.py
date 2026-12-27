# ruff: noqa: RUF001, RUF002
"""SpikeAI (叙梦 Naro) v2 全栈一键开发启动器（跨平台）。

统一托管三个自有本地服务并锁定端口：
- ``backend`` (:8080) - FastAPI 后端（探针 ``http://127.0.0.1:8080/api/v1/health``）
- ``frontend`` (:5173) - C 端前端（探针 ``http://127.0.0.1:5173/``）
- ``admin`` (:3000) - 运营管理后台（探针 ``http://127.0.0.1:3000/``）

启动前并发探测 ``.env`` 指向的 PostgreSQL / Redis / MinIO 连通性，注入 ``NO_PROXY``，
并将各服务 stdout/stderr 独立落盘至 ``runtime/dev-logs/<service>.log``。

Usage:
    python dev.py                 # 预检底座并按序启动全部 3 个本地服务
    python dev.py up --restart    # 清理旧占用端口后重启全栈
    python dev.py debug           # 跳过 backend (:8080) 供 IDE Debug 接管
    python dev.py status          # 查看基础设施与三个本地端口状态
    python dev.py stop            # 停止本地 8080 / 5173 / 3000 服务进程树
    python dev.py seed            # 幂等执行 backend/scripts/seed_init.py
    python dev.py seed-demo       # 幂等执行 backend/scripts/seed_demo.py
    python dev.py infra-up        # 启动 Docker 本地开发三件套
    python dev.py infra-down      # 停止 Docker 本地开发三件套
    python dev.py env             # 查看当前激活环境 (local / remote) 与两套档案摘要
    python dev.py env init        # 初始化 .env.local 与 .env.remote 双环境档案
    python dev.py env use local   # 切换至本机 Docker 环境 (.env.local -> .env)
    python dev.py env use remote  # 切换至公网服务器环境 (.env.remote -> .env)
"""

from __future__ import annotations

import argparse
import contextlib
import io
import logging
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from scripts.env_profiles import (
    VALID_PROFILES,
    detect_active_profile,
    init_local_profile,
    init_remote_profile,
    list_profiles,
    summarize_env_file,
    switch_profile,
)


def _configure_stdio_utf8() -> None:
    """切换标准输出与错误流至 UTF-8，避免 Windows 终端乱码。"""
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            with contextlib.suppress(OSError):
                stream.reconfigure(encoding="utf-8", errors="replace")


_configure_stdio_utf8()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logger = logging.getLogger("spikeai_dev")

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
LOG_DIR = ROOT_DIR / "runtime" / "dev-logs"

BACKEND_PORT = 8080
FRONTEND_PORT = 5173
ADMIN_PORT = 3000

LOCAL_SERVICE_PORTS: tuple[tuple[str, int, str, int], ...] = (
    ("backend", BACKEND_PORT, f"http://127.0.0.1:{BACKEND_PORT}/api/v1/health", 200),
    ("frontend", FRONTEND_PORT, f"http://127.0.0.1:{FRONTEND_PORT}/", 200),
    ("admin", ADMIN_PORT, f"http://127.0.0.1:{ADMIN_PORT}/", 200),
)
_NO_PROXY_DEFAULTS: tuple[str, ...] = (
    "127.0.0.1",
    "localhost",
    "::1",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "10.0.0.0/8",
)


@dataclass(frozen=True)
class ServicePlan:
    """受管本地服务启动与探活描述。"""

    name: str
    port: int
    cmd: list[str]
    cwd: Path
    probe_url: str
    expect_status: int
    env: dict[str, str]


@dataclass(frozen=True)
class InfraEndpoints:
    """从 ``.env`` 解析出的基础设施连接摘要（无口令）。"""

    pg_host: str
    pg_port: int
    pg_db: str
    redis_host: str
    redis_port: int
    minio_endpoint: str
    minio_scheme: str

    def summary(self) -> str:
        """返回脱敏单行连接摘要。"""
        return (
            f"PG={self.pg_host}:{self.pg_port}/{self.pg_db} | "
            f"Redis={self.redis_host}:{self.redis_port} | MinIO={self.minio_endpoint}"
        )


def _parse_dotenv(env_path: Path) -> dict[str, str]:
    """解析仓库根 ``.env`` 键值对。"""
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = (part.strip() for part in line.split("=", 1))
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key:
            values[key] = val
    return values


def _resolve_infra_endpoints(env_cfg: dict[str, str]) -> InfraEndpoints:
    """解析 PostgreSQL / Redis / MinIO 端点配置。"""
    db_url = (env_cfg.get("DATABASE_URL") or env_cfg.get("MIGRATION_DATABASE_URL") or "").strip()
    p_db = urlparse(db_url) if db_url else None
    pg_host = (p_db.hostname if p_db else None) or env_cfg.get("POSTGRES_HOST", "127.0.0.1")
    pg_port = (p_db.port if p_db else None) or int(env_cfg.get("POSTGRES_PORT") or "5432")
    pg_db = (p_db.path.lstrip("/") if p_db and p_db.path else None) or env_cfg.get(
        "POSTGRES_DB", "spikeai_v2"
    )

    redis_url = (env_cfg.get("REDIS_URL") or "").strip()
    p_rd = urlparse(redis_url) if redis_url else None
    redis_host = (p_rd.hostname if p_rd else None) or env_cfg.get("REDIS_HOST", "127.0.0.1")
    redis_port = (p_rd.port if p_rd else None) or int(env_cfg.get("REDIS_PORT") or "6379")

    minio_ep = (env_cfg.get("MINIO_ENDPOINT") or "127.0.0.1:9000").strip()
    secure = env_cfg.get("MINIO_SECURE", "false").strip().lower() in {"1", "true", "yes"}
    return InfraEndpoints(
        pg_host=pg_host,
        pg_port=pg_port,
        pg_db=pg_db,
        redis_host=redis_host,
        redis_port=redis_port,
        minio_endpoint=minio_ep,
        minio_scheme="https" if secure else "http",
    )


def _resolve_executable(program: str) -> str:
    """跨平台解析命令路径，Windows 优先匹配 ``.cmd`` / ``.exe``。"""
    if sys.platform == "win32":
        for cand in (f"{program}.cmd", f"{program}.exe", program):
            found = shutil.which(cand)
            if found and not found.lower().endswith(".ps1"):
                return found
    found = shutil.which(program)
    if found:
        return found
    raise FileNotFoundError(f"未在 PATH 中找到可执行程序: {program}")


def _prepare_environment(env_cfg: dict[str, str], infra: InfraEndpoints) -> None:
    """注入 ``.env`` 默认值、UTF-8 编码、清理 ``VIRTUAL_ENV`` 并合并 ``NO_PROXY``。"""
    for key, val in env_cfg.items():
        os.environ.setdefault(key, val)
    os.environ["PYTHONIOENCODING"] = "utf-8"
    os.environ["PYTHONUTF8"] = "1"
    os.environ["NO_COLOR"] = "1"
    os.environ["FORCE_COLOR"] = "0"
    os.environ.pop("VIRTUAL_ENV", None)

    minio_host = urlparse(f"{infra.minio_scheme}://{infra.minio_endpoint}").hostname or ""
    extra = [h for h in (infra.pg_host, infra.redis_host, minio_host) if h]
    existing = [
        item.strip()
        for item in os.environ.get("NO_PROXY", os.environ.get("no_proxy", "")).split(",")
        if item.strip()
    ]
    merged = ",".join(dict.fromkeys([*_NO_PROXY_DEFAULTS, *extra, *existing]))
    os.environ["NO_PROXY"] = merged
    os.environ["no_proxy"] = merged


def _port_in_use(port: int, host: str = "127.0.0.1") -> bool:
    """探测本机 TCP 端口监听状态。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) == 0


def _http_get_direct(url: str, timeout_s: float = 3.0) -> int:
    """绕过系统代理执行 HTTP GET 并返回状态码。"""
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"仅允许 http/https 探活地址: {url}")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, method="GET")  # noqa: S310
    try:
        with opener.open(req, timeout=timeout_s) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def _wait_healthy(
    url: str,
    *,
    timeout_s: float = 90.0,
    expect_status: int = 200,
    proc: subprocess.Popen[bytes] | None = None,
) -> bool:
    """轮询服务健康端点直至就绪或子进程异常退出。"""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            return False
        try:
            if _http_get_direct(url, timeout_s=2.0) == expect_status:
                return True
        except (urllib.error.URLError, OSError, TimeoutError):
            pass
        time.sleep(0.5)
    return False


def _probe_infra(infra: InfraEndpoints) -> list[tuple[str, bool, str]]:
    """并发探测 PostgreSQL / Redis / MinIO 基础设施可达性。"""
    checks: list[tuple[str, str, str | tuple[str, int]]] = [
        ("PostgreSQL", "tcp", (infra.pg_host, infra.pg_port)),
        ("Redis", "tcp", (infra.redis_host, infra.redis_port)),
        ("MinIO", "http", f"{infra.minio_scheme}://{infra.minio_endpoint}/minio/health/live"),
    ]

    def _run(item: tuple[str, str, str | tuple[str, int]]) -> tuple[str, bool, str]:
        label, kind, target = item
        try:
            if kind == "http" and isinstance(target, str):
                code = _http_get_direct(target, timeout_s=3.0)
                return label, code == 200, f"{target} -> HTTP {code}"
            if kind == "tcp" and isinstance(target, tuple):
                with socket.create_connection(target, timeout=3.0):
                    return label, True, f"{target[0]}:{target[1]} -> TCP 可达"
        except (OSError, urllib.error.URLError, ValueError) as exc:
            return label, False, f"{target} -> 不可达 ({type(exc).__name__})"
        return label, False, f"{target} -> 未知错误"

    logger.info("正在并发探测本地底座 (PostgreSQL / Redis / MinIO)...")
    with ThreadPoolExecutor(max_workers=len(checks)) as pool:
        results = list(pool.map(_run, checks))
    for label, ok, detail in results:
        (logger.info if ok else logger.warning)(
            "  [%s] %-12s | %s", "OK  " if ok else "WARN", label, detail
        )
    return results


def _find_listening_pids(port: int) -> list[int]:
    """查询监听指定 TCP 端口的进程 PID。"""
    pids: set[int] = set()
    if sys.platform == "win32":
        netstat_bin = shutil.which("netstat")
        if netstat_bin:
            proc = subprocess.run(  # noqa: S603
                [netstat_bin, "-ano", "-p", "TCP"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            pat = re.compile(rf":\s*{port}\s+.*LISTENING\s+(\d+)\s*$", re.IGNORECASE)
            for line in proc.stdout.splitlines():
                if (m := pat.search(line)) and int(m.group(1)) > 0:
                    pids.add(int(m.group(1)))
    elif (lsof_bin := shutil.which("lsof")) is not None:
        proc = subprocess.run(  # noqa: S603
            [lsof_bin, "-t", f"-iTCP:{port}", "-sTCP:LISTEN"],
            capture_output=True,
            text=True,
            check=False,
        )
        pids.update(int(ln.strip()) for ln in proc.stdout.splitlines() if ln.strip().isdigit())
    elif (ss_bin := shutil.which("ss")) is not None:
        proc = subprocess.run(  # noqa: S603
            [ss_bin, "-ltnp", f"sport = :{port}"],
            capture_output=True,
            text=True,
            check=False,
        )
        pids.update(int(m.group(1)) for m in re.finditer(r"pid=(\d+)", proc.stdout))
    return sorted(pids)


def _kill_pid_tree(pid: int) -> None:
    """按进程树终止目标进程及其派生子进程。"""
    if pid <= 0:
        return
    if sys.platform == "win32":
        taskkill_bin = shutil.which("taskkill")
        if taskkill_bin:
            subprocess.run(  # noqa: S603
                [taskkill_bin, "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except OSError:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGTERM)


def stop_stack(exclude_services: frozenset[str] = frozenset()) -> int:
    """停止本地托管的 8080 / 5173 / 3000 进程树。"""
    logger.info("正在清理 SpikeAI 本地服务进程...")
    stopped_any = False
    for name, port, _probe, _expect in LOCAL_SERVICE_PORTS:
        if name in exclude_services:
            logger.info("  [保留] %-10s (:%d)", name, port)
            continue
        pids = _find_listening_pids(port)
        if not pids:
            logger.info("  [空闲] %-10s (:%d) 未运行", name, port)
            continue
        for pid in pids:
            logger.info("  [停止] %-10s (:%d, PID %d)...", name, port, pid)
            _kill_pid_tree(pid)
            stopped_any = True
    if stopped_any:
        time.sleep(0.6)
        for name, port, _probe, _expect in LOCAL_SERVICE_PORTS:
            if name not in exclude_services and _port_in_use(port):
                logger.warning("  端口 %d (%s) 仍被占用，请检查残留进程", port, name)
    logger.info("本地服务清理完成。")
    return 0


def _build_launch_plan(
    *,
    include_backend: bool = True,
    include_frontend: bool = True,
    include_admin: bool = True,
    reload: bool = True,
) -> list[ServicePlan]:
    """构建按依赖排序的本地服务启动计划。"""
    base_env = dict(os.environ)
    plans: list[ServicePlan] = []
    if include_backend:
        cmd = [
            _resolve_executable("uv"),
            "run",
            "--project",
            "backend",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ]
        if reload:
            cmd.append("--reload")
        plans.append(
            ServicePlan(
                "backend",
                BACKEND_PORT,
                cmd,
                ROOT_DIR,
                f"http://127.0.0.1:{BACKEND_PORT}/api/v1/health",
                200,
                dict(base_env),
            )
        )
    if include_frontend or include_admin:
        pnpm_bin = _resolve_executable("pnpm")
        if include_frontend:
            plans.append(
                ServicePlan(
                    "frontend",
                    FRONTEND_PORT,
                    [pnpm_bin, "--filter", "@spikeai/frontend", "dev"],
                    ROOT_DIR,
                    f"http://127.0.0.1:{FRONTEND_PORT}/",
                    200,
                    dict(base_env),
                )
            )
        if include_admin:
            plans.append(
                ServicePlan(
                    "admin",
                    ADMIN_PORT,
                    [pnpm_bin, "--filter", "@spikeai/admin", "dev"],
                    ROOT_DIR,
                    f"http://127.0.0.1:{ADMIN_PORT}/",
                    200,
                    dict(base_env),
                )
            )
    return plans


def _spawn_logged(plan: ServicePlan) -> subprocess.Popen[bytes]:
    """在独立进程组拉起服务并将输出落盘至 ``runtime/dev-logs/<name>.log``。"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{plan.name}.log"
    logger.info("  日志: %s", log_path)
    with log_path.open("wb") as handle:
        if sys.platform == "win32":
            return subprocess.Popen(  # noqa: S603
                plan.cmd,
                cwd=str(plan.cwd),
                env=plan.env,
                stdout=handle,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        return subprocess.Popen(  # noqa: S603
            plan.cmd,
            cwd=str(plan.cwd),
            env=plan.env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def _shutdown_children(children: list[tuple[ServicePlan, subprocess.Popen[bytes]]]) -> None:
    """按启动逆序终止本次会话派生进程树。"""
    for plan, proc in reversed(children):
        if proc.poll() is None:
            logger.info("  停止 %s (PID %d)...", plan.name, proc.pid)
            _kill_pid_tree(proc.pid)
    for plan, proc in reversed(children):
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            logger.warning("  %s (PID %d) 超时未退出，强制终止", plan.name, proc.pid)
            proc.kill()


def _run_stack(
    *,
    restart: bool = False,
    open_browser: bool = True,
    include_backend: bool = True,
    include_frontend: bool = True,
    include_admin: bool = True,
    reload: bool = True,
) -> int:
    """预检底座后按序拉起并守护本地开发服务栈。"""
    env_cfg = _parse_dotenv(ROOT_DIR / ".env")
    infra = _resolve_infra_endpoints(env_cfg)
    _prepare_environment(env_cfg, infra)

    mode = "全栈开发启动器" if include_backend else f"调试模式（跳过 backend :{BACKEND_PORT}）"
    print(f"{'=' * 72}\n  [SpikeAI v2] {mode}\n  {infra.summary()}\n{'=' * 72}", flush=True)

    if restart:
        excluded = {
            name
            for name, inc in (
                ("backend", include_backend),
                ("frontend", include_frontend),
                ("admin", include_admin),
            )
            if not inc
        }
        stop_stack(exclude_services=frozenset(excluded))

    _probe_infra(infra)
    if not include_backend:
        logger.info("已跳过 backend (:%d)，请由 IDE Debug 会话接管。", BACKEND_PORT)

    plans = _build_launch_plan(
        include_backend=include_backend,
        include_frontend=include_frontend,
        include_admin=include_admin,
        reload=reload,
    )
    children: list[tuple[ServicePlan, subprocess.Popen[bytes]]] = []
    states: dict[str, str] = {}

    try:
        for idx, item in enumerate(plans, start=1):
            logger.info("[%d/%d] 启动 %s (:%d)...", idx, len(plans), item.name, item.port)
            if _port_in_use(item.port):
                logger.warning("  端口 %d 已占用，跳过（如需重启请加 --restart）", item.port)
                states[item.name] = "EXISTING"
                continue
            proc = _spawn_logged(item)
            children.append((item, proc))
            if _wait_healthy(item.probe_url, expect_status=item.expect_status, proc=proc):
                logger.info("  [OK] %s 已就绪 (%s)", item.name, item.probe_url)
                states[item.name] = "READY"
            else:
                code = proc.poll()
                reason = f"提前退出 (exit={code})" if code is not None else "90s 探活超时"
                logger.error(
                    "  [FAIL] %s 启动失败：%s，日志 %s",
                    item.name,
                    reason,
                    LOG_DIR / f"{item.name}.log",
                )
                return 1

        if open_browser and include_frontend:
            with contextlib.suppress(Exception):
                webbrowser.open(f"http://127.0.0.1:{FRONTEND_PORT}")

        fe_st = states.get("frontend", "SKIP")
        ad_st = states.get("admin", "SKIP")
        be_st = states.get("backend", "EXTERNAL")
        print(
            f"\n{'=' * 72}\n [OK] SpikeAI v2 本地开发栈已就绪\n"
            f"   - C 端前端: http://127.0.0.1:{FRONTEND_PORT}  ({fe_st})\n"
            f"   - 管理后台: http://127.0.0.1:{ADMIN_PORT}  ({ad_st})\n"
            f"   - 后端 API: http://127.0.0.1:{BACKEND_PORT}/docs  ({be_st})\n"
            f"   - 日志目录: {LOG_DIR}\n"
            f"   - 停止方式: Ctrl+C 或 python dev.py stop\n{'=' * 72}",
            flush=True,
        )
        if not children:
            return 0

        stop_requested = False

        def _on_sigterm(_signum: int, _frame: object) -> None:
            nonlocal stop_requested
            stop_requested = True

        signal.signal(signal.SIGTERM, _on_sigterm)
        while not stop_requested:
            for item, proc in children:
                if (code := proc.poll()) is not None:
                    logger.error(
                        "服务 %s 意外退出 (exit=%s)，日志: %s",
                        item.name,
                        code,
                        LOG_DIR / f"{item.name}.log",
                    )
                    return code or 1
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        logger.info("收到 Ctrl+C，正在终止本次拉起的本地服务...")
        return 0
    finally:
        if children:
            _shutdown_children(children)


def show_status() -> int:
    """探测基础设施三件套与本地 8080 / 5173 / 3000 运行状态。"""
    env_cfg = _parse_dotenv(ROOT_DIR / ".env")
    infra = _resolve_infra_endpoints(env_cfg)
    _prepare_environment(env_cfg, infra)
    print(f"{'=' * 72}\n SpikeAI v2 状态巡检 | {infra.summary()}\n{'=' * 72}", flush=True)
    _probe_infra(infra)
    logger.info("本地自有服务巡检 (8080 / 5173 / 3000):")
    for name, port, probe_url, expect in LOCAL_SERVICE_PORTS:
        pids = _find_listening_pids(port)
        if not pids:
            logger.info("  [DOWN] %-10s :%d | 未监听", name, port)
            continue
        pid_str = ",".join(str(p) for p in pids)
        try:
            code = _http_get_direct(probe_url, timeout_s=2.0)
            tag = "OK  " if code == expect else "WARN"
            logger.info(
                "  [%s] %-10s :%d | PID=%s | %s -> HTTP %d",
                tag,
                name,
                port,
                pid_str,
                probe_url,
                code,
            )
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            logger.warning("  [WARN] %-10s :%d | PID=%s | 探活失败: %s", name, port, pid_str, exc)
    return 0


def run_seed() -> int:
    """幂等执行后端播种脚本 ``backend/scripts/seed_init.py``。"""
    env_cfg = _parse_dotenv(ROOT_DIR / ".env")
    _prepare_environment(env_cfg, _resolve_infra_endpoints(env_cfg))
    seed_script = BACKEND_DIR / "scripts" / "seed_init.py"
    if not seed_script.is_file():
        logger.error("未找到播种脚本: %s", seed_script)
        return 1
    completed = subprocess.run(  # noqa: S603
        [_resolve_executable("uv"), "run", "--project", "backend", "python", str(seed_script)],
        cwd=str(ROOT_DIR),
        check=False,
    )
    return completed.returncode


def run_seed_demo() -> int:
    """幂等执行开发演示数据播种脚本 ``backend/scripts/seed_demo.py``。"""
    env_cfg = _parse_dotenv(ROOT_DIR / ".env")
    _prepare_environment(env_cfg, _resolve_infra_endpoints(env_cfg))
    seed_script = BACKEND_DIR / "scripts" / "seed_demo.py"
    if not seed_script.is_file():
        logger.error("未找到演示播种脚本: %s", seed_script)
        return 1
    completed = subprocess.run(  # noqa: S603
        [_resolve_executable("uv"), "run", "--project", "backend", "python", str(seed_script)],
        cwd=str(ROOT_DIR),
        check=False,
    )
    return completed.returncode


def run_infra_up() -> int:
    """调用 Docker Compose 拉起本机开发三件套。"""
    if not (ROOT_DIR / ".env").is_file():
        logger.error(
            "未找到仓库根 .env，请先执行 `python dev.py env init && python dev.py env use local`。"
        )
        return 1
    active = detect_active_profile(ROOT_DIR)
    if active == "remote":
        logger.warning(
            "当前激活环境为 remote，infra-up 将使用 .env.local 拉起本机 Docker"
            "（不改变当前激活环境）。"
        )
    env_file = ".env.local" if (ROOT_DIR / ".env.local").is_file() else ".env"
    completed = subprocess.run(  # noqa: S603
        [
            _resolve_executable("docker"),
            "compose",
            "--env-file",
            env_file,
            "-f",
            "docker/docker-compose.yml",
            "up",
            "-d",
        ],
        cwd=str(ROOT_DIR),
        check=False,
    )
    return completed.returncode


def run_infra_down() -> int:
    """停止本机 Docker 开发三件套容器（保留数据卷，不删数据）。"""
    env_file = ".env.local" if (ROOT_DIR / ".env.local").is_file() else ".env"
    cmd = [
        _resolve_executable("docker"),
        "compose",
        "-f",
        "docker/docker-compose.yml",
        "down",
    ]
    if (ROOT_DIR / env_file).is_file():
        cmd[2:2] = ["--env-file", env_file]
    completed = subprocess.run(cmd, cwd=str(ROOT_DIR), check=False)  # noqa: S603
    return completed.returncode


def run_env_command(action: str | None, target: str | None, *, force: bool = False) -> int:
    """管理 ``local`` (本机 Docker) 与 ``remote`` (公网服务器) 双套环境档案及切换。"""
    if action in (None, "status", "list"):
        active, snapshots = list_profiles(ROOT_DIR)
        active_env = ROOT_DIR / ".env"
        print(f"{'=' * 72}\n  [SpikeAI v2] 双环境配置状态\n{'=' * 72}", flush=True)
        print(
            f"  当前激活环境 : {active or '未绑定档案 (直接读取 .env)'}\n"
            f"  生效 .env    : {summarize_env_file(active_env)}\n",
            flush=True,
        )
        for snap in snapshots:
            marker = "*" if snap.is_active else " "
            state = "已就绪" if snap.exists else "未创建"
            print(
                f"  [{marker}] {snap.name:<6s} ({snap.path.name}, {state}) -> {snap.summary}",
                flush=True,
            )
        print(
            "\n  切换示例: python dev.py env use local  |  python dev.py env use remote",
            flush=True,
        )
        return 0

    if action == "init":
        local_path, local_created = init_local_profile(ROOT_DIR, overwrite=force)
        remote_path, remote_created = init_remote_profile(ROOT_DIR, overwrite=force)
        logger.info(
            "本机 Docker 档案 %s: %s",
            local_path.name,
            "已新生成（自动生成强随机密钥）"
            if local_created
            else "已存在，跳过覆盖（如需重建请加 --force）",
        )
        logger.info(
            "公网服务器档案 %s: %s",
            remote_path.name,
            "已新生成模板（请按需填入公网库地址与凭据）"
            if remote_created
            else "已存在，跳过覆盖（如需重建请加 --force）",
        )
        if not (ROOT_DIR / ".env").is_file():
            snap = switch_profile(ROOT_DIR, "local")
            logger.info("已默认激活 local 环境 -> %s", snap.summary)
        return 0

    if action == "use":
        if not target:
            logger.error(
                "请指定目标环境，例如: python dev.py env use local 或 python dev.py env use remote"
            )
            return 1
        try:
            snap = switch_profile(ROOT_DIR, target)
        except (ValueError, FileNotFoundError) as exc:
            logger.error("%s", exc)
            return 1
        logger.info("已切换至 [%s] 环境 (.env <- %s)", snap.name, snap.path.name)
        logger.info("当前生效连接摘要: %s", snap.summary)
        if any(_port_in_use(port) for _name, port, _url, _exp in LOCAL_SERVICE_PORTS):
            logger.warning(
                "检测到本地 8080/5173/3000 正在运行，请执行 `python dev.py up --restart`"
                " 使新配置生效。"
            )
        return 0

    logger.error("未知 env 子命令: %s（支持 status / init / use）", action)
    return 1


def _add_stack_options(parser: argparse.ArgumentParser, *, allow_no_backend: bool) -> None:
    """注册服务启动参数。"""
    parser.add_argument(
        "--env",
        dest="env_profile",
        choices=list(VALID_PROFILES),
        help="启动前先切换至指定环境档案 (local / remote)",
    )
    parser.add_argument("--restart", action="store_true", help="启动前先清理旧占用端口")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--no-frontend", action="store_true", help="跳过 C 端前端 (:5173)")
    parser.add_argument("--no-admin", action="store_true", help="跳过管理后台 (:3000)")
    parser.add_argument("--no-reload", action="store_true", help="关闭后端热重载")
    if allow_no_backend:
        parser.add_argument("--no-backend", action="store_true", help="跳过后端 (:8080)")


def main(argv: list[str] | None = None) -> int:
    """命令行主入口。"""
    parser = argparse.ArgumentParser(
        prog="dev.py",
        description="SpikeAI (叙梦 Naro) v2 全栈开发启动器 (:8080 / :5173 / :3000)",
    )
    sub = parser.add_subparsers(dest="command")
    up_p = sub.add_parser("up", help="预检依赖并启动全部 3 个本地服务（默认）")
    _add_stack_options(up_p, allow_no_backend=True)
    up_p.set_defaults(include_backend=True)

    dbg_p = sub.add_parser("debug", help="跳过 backend (:8080) 供 IDE Debug 接管")
    _add_stack_options(dbg_p, allow_no_backend=False)
    dbg_p.set_defaults(include_backend=False)

    sub.add_parser("status", help="查看基础设施与三个本地端口状态")
    sub.add_parser("stop", help="停止本地 8080 / 5173 / 3000 服务进程树")
    sub.add_parser("seed", help="幂等执行后端数据播种脚本")
    sub.add_parser("seed-demo", help="幂等执行开发演示数据播种脚本")
    sub.add_parser("infra-up", help="启动 Docker 本地开发三件套")
    sub.add_parser("infra-down", help="停止 Docker 本地开发三件套（保留数据卷）")

    env_p = sub.add_parser(
        "env",
        help="管理并切换本机 Docker (local) 与公网服务器 (remote) 两套环境",
    )
    env_p.add_argument(
        "env_action",
        nargs="?",
        choices=["status", "init", "use"],
        default="status",
        help="status 查看状态 | init 生成双套配置档案 | use <local|remote> 切换环境",
    )
    env_p.add_argument(
        "env_target",
        nargs="?",
        choices=list(VALID_PROFILES),
        help="目标环境 (local / remote)",
    )
    env_p.add_argument("--force", action="store_true", help="配合 init 使用，强制覆写已有档案")

    _add_stack_options(parser, allow_no_backend=True)
    args = parser.parse_args(argv)

    if args.command == "stop":
        return stop_stack()
    if args.command == "status":
        return show_status()
    if args.command == "seed":
        return run_seed()
    if args.command == "seed-demo":
        return run_seed_demo()
    if args.command == "infra-up":
        return run_infra_up()
    if args.command == "infra-down":
        return run_infra_down()
    if args.command == "env":
        return run_env_command(args.env_action, args.env_target, force=bool(args.force))

    requested_profile = getattr(args, "env_profile", None)
    if requested_profile:
        code = run_env_command("use", requested_profile)
        if code != 0:
            return code

    include_backend = bool(getattr(args, "include_backend", True)) and not bool(
        getattr(args, "no_backend", False)
    )
    return _run_stack(
        restart=bool(getattr(args, "restart", False)),
        open_browser=not bool(getattr(args, "no_browser", False)),
        include_backend=include_backend,
        include_frontend=not bool(getattr(args, "no_frontend", False)),
        include_admin=not bool(getattr(args, "no_admin", False)),
        reload=not bool(getattr(args, "no_reload", False)),
    )


if __name__ == "__main__":
    raise SystemExit(main())
