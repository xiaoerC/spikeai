# ruff: noqa: RUF001, RUF002
"""SpikeAI v2 双环境配置（``local`` 本机 Docker ⇄ ``remote`` 公网服务器）管理器。

维护仓库根目录的两套受 ``.gitignore`` 忽略的环境档案：
- ``.env.local``: 本机 Docker 基础设施（PostgreSQL 16 + pgvector / Redis 7 / MinIO）
- ``.env.remote``: 远程公网服务器基础设施

通过原子复制将选定档案写入当前生效 ``.env``，并在 ``runtime/active-env`` 记录当前激活标识。
严格保证任何日志与状态摘要均脱敏，绝不打印密码或密钥原文。
"""

from __future__ import annotations

import base64
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

VALID_PROFILES: tuple[str, ...] = ("local", "remote")
ACTIVE_PROFILE_FILE = Path("runtime") / "active-env"


@dataclass(frozen=True)
class ProfileSnapshot:
    """单个环境档案的存在态与脱敏连接摘要。"""

    name: str
    path: Path
    exists: bool
    is_active: bool
    summary: str


def _parse_dotenv(env_path: Path) -> dict[str, str]:
    """解析 dotenv 文件键值对，忽略注释与空行。"""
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


def _generate_fernet_key() -> str:
    """生成合法的 32 字节 URL-safe Base64 Fernet 密钥（零额外依赖）。"""
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")


def _generate_url_safe_secret(num_bytes: int = 24) -> str:
    """生成不含 URL 保留符号的高熵随机口令/密钥（适合直接嵌入数据库连接串）。"""
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "".join(secrets.choice(alphabet) for _ in range(num_bytes * 2))


def summarize_env_file(env_path: Path) -> str:
    """返回指定 dotenv 文件的脱敏基础设施连接摘要（无口令）。"""
    if not env_path.is_file():
        return "尚未初始化"
    cfg = _parse_dotenv(env_path)
    db_url = (cfg.get("DATABASE_URL") or cfg.get("MIGRATION_DATABASE_URL") or "").strip()
    p_db = urlparse(db_url) if db_url else None
    pg_host = (p_db.hostname if p_db else None) or cfg.get("POSTGRES_HOST", "127.0.0.1")
    pg_port = (p_db.port if p_db else None) or cfg.get("POSTGRES_PORT", "5432")
    pg_db = (p_db.path.lstrip("/") if p_db and p_db.path else None) or cfg.get(
        "POSTGRES_DB", "spikeai_v2"
    )

    redis_url = (cfg.get("REDIS_URL") or "").strip()
    p_rd = urlparse(redis_url) if redis_url else None
    rd_host = (p_rd.hostname if p_rd else None) or cfg.get("REDIS_HOST", "127.0.0.1")
    rd_port = (p_rd.port if p_rd else None) or cfg.get("REDIS_PORT", "6379")

    storage = cfg.get("STORAGE_BACKEND", "minio").strip()
    minio_ep = cfg.get("MINIO_ENDPOINT", "127.0.0.1:9000").strip()
    storage_part = f"MinIO={minio_ep}" if storage == "minio" else f"Storage={storage}"
    return f"PG={pg_host}:{pg_port}/{pg_db} | Redis={rd_host}:{rd_port} | {storage_part}"


def get_profile_path(root_dir: Path, profile: str) -> Path:
    """校验并返回 ``.env.<profile>`` 路径。"""
    normalized = profile.strip().lower()
    if normalized not in VALID_PROFILES:
        allowed = ", ".join(VALID_PROFILES)
        msg = f"不支持的环境档案 '{profile}'，仅支持: {allowed}"
        raise ValueError(msg)
    return root_dir / f".env.{normalized}"


def detect_active_profile(root_dir: Path) -> str | None:
    """读取或基于内容比对推断当前激活的环境档案名称。"""
    marker = root_dir / ACTIVE_PROFILE_FILE
    if marker.is_file():
        val = marker.read_text(encoding="utf-8", errors="replace").strip().lower()
        if val in VALID_PROFILES:
            return val
    active_env = root_dir / ".env"
    if not active_env.is_file():
        return None
    active_text = active_env.read_text(encoding="utf-8", errors="replace")
    for name in VALID_PROFILES:
        candidate = root_dir / f".env.{name}"
        if (
            candidate.is_file()
            and candidate.read_text(encoding="utf-8", errors="replace") == active_text
        ):
            return name
    return None


def init_local_profile(root_dir: Path, *, overwrite: bool = False) -> tuple[Path, bool]:
    """基于 ``.env.example`` 生成高熵随机密钥的本机 Docker ``.env.local`` 档案。"""
    target = get_profile_path(root_dir, "local")
    if target.is_file() and not overwrite:
        return target, False
    template = root_dir / ".env.example"
    if not template.is_file():
        msg = f"缺少环境变量模板: {template}"
        raise FileNotFoundError(msg)

    pg_mig_pw = _generate_url_safe_secret(16)
    pg_app_pw = _generate_url_safe_secret(16)
    redis_pw = _generate_url_safe_secret(16)
    minio_ak = f"spikeai_{_generate_url_safe_secret(6)}"
    minio_sk = _generate_url_safe_secret(16)
    jwt_client = _generate_url_safe_secret(24)
    jwt_admin = _generate_url_safe_secret(24)
    fernet_key = _generate_fernet_key()

    replacements = {
        "change_me_pg_migrator_password_32chars": pg_mig_pw,
        "change_me_pg_app_password_32chars": pg_app_pw,
        "change_me_redis_password_32chars": redis_pw,
        "change_me_minio_access_key": minio_ak,
        "change_me_minio_secret_key_32chars": minio_sk,
        "change_me_client_jwt_secret_key_at_least_32_characters": jwt_client,
        "change_me_admin_jwt_secret_key_at_least_32_characters": jwt_admin,
        "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=": fernet_key,
    }
    text = template.read_text(encoding="utf-8")
    for placeholder, secret_val in replacements.items():
        text = text.replace(placeholder, secret_val)

    header = (
        "# [PROFILE: local] SpikeAI v2 本机 Docker 基础设施配置\n"
        "# 自动生成强随机密钥，已由 .gitignore 忽略。\n"
    )
    target.write_text(header + text, encoding="utf-8")
    return target, True


def init_remote_profile(root_dir: Path, *, overwrite: bool = False) -> tuple[Path, bool]:
    """生成公网服务器 ``.env.remote`` 模板档案（自动填充独立 JWT/Fernet 密钥）。"""
    target = get_profile_path(root_dir, "remote")
    if target.is_file() and not overwrite:
        return target, False
    template = root_dir / ".env.example"
    if not template.is_file():
        msg = f"缺少环境变量模板: {template}"
        raise FileNotFoundError(msg)

    jwt_client = _generate_url_safe_secret(24)
    jwt_admin = _generate_url_safe_secret(24)
    fernet_key = _generate_fernet_key()

    text = template.read_text(encoding="utf-8")
    text = text.replace("change_me_client_jwt_secret_key_at_least_32_characters", jwt_client)
    text = text.replace("change_me_admin_jwt_secret_key_at_least_32_characters", jwt_admin)
    text = text.replace("MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=", fernet_key)
    text = text.replace("POSTGRES_HOST=127.0.0.1", "POSTGRES_HOST=your-remote-pg-host")
    text = text.replace("@127.0.0.1:5432/", "@your-remote-pg-host:5432/")
    text = text.replace("REDIS_HOST=127.0.0.1", "REDIS_HOST=your-remote-redis-host")
    text = text.replace("@127.0.0.1:6379/", "@your-remote-redis-host:6379/")
    text = text.replace("STORAGE_BACKEND=minio", "STORAGE_BACKEND=local")

    header = (
        "# [PROFILE: remote] SpikeAI v2 公网服务器环境配置（已由 .gitignore 忽略）\n"
        "# 请将 your-remote-pg-host / your-remote-redis-host 与占位口令替换为公网凭据。\n"
    )
    target.write_text(header + text, encoding="utf-8")
    return target, True


def switch_profile(root_dir: Path, profile: str) -> ProfileSnapshot:
    """将指定环境档案原子同步至仓库根 ``.env`` 并更新当前激活标记。"""
    normalized = profile.strip().lower()
    src = get_profile_path(root_dir, normalized)
    if not src.is_file():
        msg = f"未找到环境档案 {src.name}，请先执行 `python dev.py env init` 创建两套配置档案"
        raise FileNotFoundError(msg)

    active_env = root_dir / ".env"
    tmp_env = root_dir / ".env.switching.tmp"
    content = src.read_text(encoding="utf-8")
    tmp_env.write_text(content, encoding="utf-8")
    tmp_env.replace(active_env)

    marker = root_dir / ACTIVE_PROFILE_FILE
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(f"{normalized}\n", encoding="utf-8")

    return ProfileSnapshot(
        name=normalized,
        path=src,
        exists=True,
        is_active=True,
        summary=summarize_env_file(active_env),
    )


def list_profiles(root_dir: Path) -> tuple[str | None, list[ProfileSnapshot]]:
    """列出全部可用环境档案及其脱敏连接摘要。"""
    active = detect_active_profile(root_dir)
    snapshots = [
        ProfileSnapshot(
            name=name,
            path=root_dir / f".env.{name}",
            exists=(root_dir / f".env.{name}").is_file(),
            is_active=(active == name),
            summary=summarize_env_file(root_dir / f".env.{name}"),
        )
        for name in VALID_PROFILES
    ]
    return active, snapshots
