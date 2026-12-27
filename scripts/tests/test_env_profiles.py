# ruff: noqa: S101
"""双环境配置档案管理模块单元测试 (`scripts/env_profiles.py`)。"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.env_profiles import (
    detect_active_profile,
    init_local_profile,
    init_remote_profile,
    list_profiles,
    summarize_env_file,
    switch_profile,
)


def _write_template(tmp_path: Path) -> None:
    template = Path(__file__).resolve().parents[2] / ".env.example"
    (tmp_path / ".env.example").write_text(template.read_text(encoding="utf-8"), encoding="utf-8")


def test_init_and_switch_local_remote_profiles(tmp_path: Path) -> None:
    """支持独立初始化 local/remote 档案并无损来回切换生效 `.env`。"""
    _write_template(tmp_path)

    local_path, local_created = init_local_profile(tmp_path)
    remote_path, remote_created = init_remote_profile(tmp_path)
    assert local_created is True
    assert remote_created is True
    assert local_path.name == ".env.local"
    assert remote_path.name == ".env.remote"

    # 默认重复初始化不会覆盖已有配置
    _, local_again = init_local_profile(tmp_path)
    _, remote_again = init_remote_profile(tmp_path)
    assert local_again is False
    assert remote_again is False

    # 本地配置已替换所有占位口令与 Fernet 全零占位
    local_text = local_path.read_text(encoding="utf-8")
    assert "change_me_" not in local_text
    assert "MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=" not in local_text

    # 切到 local
    snap_local = switch_profile(tmp_path, "local")
    assert snap_local.name == "local"
    assert "127.0.0.1:5432" in snap_local.summary
    assert detect_active_profile(tmp_path) == "local"
    assert (tmp_path / ".env").read_text(encoding="utf-8") == local_text

    # 切到 remote, 再切回 local, 原始档案内容均完好无损
    snap_remote = switch_profile(tmp_path, "remote")
    assert snap_remote.name == "remote"
    assert "your-remote-pg-host" in snap_remote.summary
    assert detect_active_profile(tmp_path) == "remote"

    active, profiles = list_profiles(tmp_path)
    assert active == "remote"
    assert [p.name for p in profiles] == ["local", "remote"]
    assert profiles[0].is_active is False
    assert profiles[1].is_active is True

    snap_back = switch_profile(tmp_path, "local")
    assert snap_back.name == "local"
    assert detect_active_profile(tmp_path) == "local"


def test_summarize_env_never_leaks_passwords(tmp_path: Path) -> None:
    """脱敏摘要严禁输出数据库、Redis 或 JWT 密钥原文。"""
    _write_template(tmp_path)
    local_path, _ = init_local_profile(tmp_path)
    summary = summarize_env_file(local_path)
    raw_lines = local_path.read_text(encoding="utf-8").splitlines()
    secret_values = [
        line.split("=", 1)[1].strip()
        for line in raw_lines
        if line.startswith(("POSTGRES_APP_PASSWORD=", "REDIS_PASSWORD=", "JWT_CLIENT_SECRET="))
    ]
    assert len(secret_values) == 3
    for secret in secret_values:
        assert secret not in summary


def test_switch_invalid_or_missing_profile_raises(tmp_path: Path) -> None:
    """未知档案名或缺失档案应显式抛错而非静默回退。"""
    with pytest.raises(ValueError, match="不支持的环境档案"):
        switch_profile(tmp_path, "staging")

    with pytest.raises(FileNotFoundError, match="未找到环境档案"):
        switch_profile(tmp_path, "local")
