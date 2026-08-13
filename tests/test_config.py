"""config 模块测试：默认值、读写、校验、原子写、错误、环境变量覆盖、frozen 路径。"""
import json
import sys
from pathlib import Path

import pytest

import config


@pytest.fixture
def tmp_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    return tmp_path / "config.json"


def test_defaults(monkeypatch):
    cfg = config.DEFAULTS
    assert cfg["api_base"] == "https://api.xiaomimimo.com/v1"
    assert cfg["model"] == "mimo-v2.5"
    assert "api_key" in cfg


def test_save_and_load_roundtrip(tmp_config):
    config.save_config(
        {"api_base": "https://api.xiaomimimo.com/v1", "api_key": "sk-test", "model": "mimo-v2.5"}
    )
    loaded = config.load_config()
    assert loaded["api_base"] == "https://api.xiaomimimo.com/v1"
    assert loaded["api_key"] == "sk-test"
    assert loaded["model"] == "mimo-v2.5"


def test_save_requires_all_fields(tmp_config):
    with pytest.raises(config.ConfigError):
        config.save_config({"api_base": "https://api.xiaomimimo.com/v1", "api_key": "", "model": ""})
    with pytest.raises(config.ConfigError):
        config.save_config({"api_base": "", "api_key": "sk-x", "model": "mimo-v2.5"})


def test_save_requires_http_api_base(tmp_config):
    with pytest.raises(config.ConfigError, match="http"):
        config.save_config(
            {"api_base": "ftp://api.example.com", "api_key": "sk-x", "model": "mimo-v2.5"}
        )


def test_atomic_write_no_tmp_left(tmp_config):
    config.save_config(
        {"api_base": "https://api.xiaomimimo.com/v1", "api_key": "sk-x", "model": "mimo-v2.5"}
    )
    assert tmp_config.exists()
    assert not list(tmp_config.parent.glob("*.tmp"))


def test_load_missing_file_raises(tmp_config):
    with pytest.raises(config.ConfigError, match="config.json"):
        config.load_config()


def test_load_corrupt_json_raises(tmp_config):
    tmp_config.write_text("{ not json", encoding="utf-8")
    with pytest.raises(config.ConfigError, match="损坏"):
        config.load_config()


def test_load_not_configured_with_placeholder(tmp_config):
    config.save_config(
        {
            "api_base": "https://api.xiaomimimo.com/v1",
            "api_key": config.PLACEHOLDER_KEY,
            "model": "mimo-v2.5",
        }
    )
    assert not config.is_configured(config.load_config())


def test_is_configured_true(tmp_config):
    config.save_config(
        {"api_base": "https://api.xiaomimimo.com/v1", "api_key": "sk-real", "model": "mimo-v2.5"}
    )
    assert config.is_configured(config.load_config())


def test_env_override(monkeypatch, tmp_config):
    config.save_config(
        {"api_base": "https://api.xiaomimimo.com/v1", "api_key": "sk-a", "model": "mimo-v2.5"}
    )
    monkeypatch.setenv("IMAGE_MCP_MODEL", "mimo-v2.5-pro")
    monkeypatch.setenv("IMAGE_MCP_API_KEY", "sk-env")
    loaded = config.load_config()
    assert loaded["model"] == "mimo-v2.5-pro"
    assert loaded["api_key"] == "sk-env"
    assert loaded["api_base"] == "https://api.xiaomimimo.com/v1"


def test_frozen_config_path_next_to_exe(monkeypatch, tmp_path):
    exe_dir = tmp_path / "dist"
    exe_dir.mkdir()
    fake_exe = exe_dir / "imagemcp-server.exe"
    fake_exe.write_text("")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    app_dir = config._app_dir()
    assert app_dir == exe_dir
    assert config._app_dir() / "config.json" == exe_dir / "config.json"
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert config._app_dir() == Path(config.__file__).resolve().parent


def test_save_strips_whitespace(tmp_config):
    config.save_config(
        {
            "api_base": "https://api.xiaomimimo.com/v1/ ",
            "api_key": " sk-x ",
            "model": " mimo-v2.5 ",
        }
    )
    loaded = config.load_config()
    assert loaded["api_base"] == "https://api.xiaomimimo.com/v1"
    assert loaded["api_key"] == "sk-x"
    assert loaded["model"] == "mimo-v2.5"
