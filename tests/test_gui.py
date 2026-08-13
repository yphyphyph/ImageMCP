"""gui 测试：make_cfg / save / run_test / build_info_text 纯逻辑（不启动 tkinter 窗口）。"""
import asyncio
import sys
from pathlib import Path

import pytest

import config
import gui


@pytest.fixture(autouse=True)
def tmp_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    return tmp_path / "config.json"


def test_make_cfg_strips_whitespace():
    cfg = gui.make_cfg("  https://api.xiaomimimo.com/v1/  ", " sk-x ", " mimo-v2.5 ")
    assert cfg == {"api_base": "https://api.xiaomimimo.com/v1/", "api_key": "sk-x", "model": "mimo-v2.5"}


def test_save_success(tmp_config):
    ok, msg = gui.save(gui.make_cfg("https://api.xiaomimimo.com/v1", "sk-x", "mimo-v2.5"))
    assert ok is True
    assert "保存成功" in msg
    assert tmp_config.exists()


def test_save_invalid_api_base(tmp_config):
    ok, msg = gui.save(gui.make_cfg("ftp://bad", "sk-x", "mimo-v2.5"))
    assert ok is False
    assert "http" in msg
    assert not tmp_config.exists()


def test_save_missing_fields(tmp_config):
    ok, msg = gui.save(gui.make_cfg("", "", ""))
    assert ok is False
    assert "不能为空" in msg


def test_run_test_success(tmp_path, monkeypatch):
    async def fake(cfg):
        return "连接成功"

    monkeypatch.setattr(gui.vision_client, "test_connection", fake)
    cfg = gui.make_cfg("https://api.xiaomimimo.com/v1", "sk-x", "mimo-v2.5")
    ok, msg = gui.run_test(cfg)
    assert ok is True
    assert "连接成功" in msg


def test_run_test_failure(tmp_path, monkeypatch):
    from vision_client import VisionError

    async def fake(cfg):
        raise VisionError("API 密钥无效（HTTP 401）")

    monkeypatch.setattr(gui.vision_client, "test_connection", fake)
    cfg = gui.make_cfg("https://api.xiaomimimo.com/v1", "sk-bad", "mimo-v2.5")
    ok, msg = gui.run_test(cfg)
    assert ok is False
    assert "API 密钥无效" in msg


def test_run_test_invalid_api_base():
    cfg = gui.make_cfg("ftp://x", "k", "m")
    ok, msg = gui.run_test(cfg)
    assert ok is False
    assert "http" in msg


def test_build_info_text_contains_url_and_instructions():
    text = gui.build_info_text()
    assert config.MCP_URL in text
    assert "claude mcp add" in text
    assert "opencode" in text
    assert "analyze_image" in text
    assert "127.0.0.1" in text


def test_build_info_text_source_mode_location(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    text = gui.build_info_text()
    assert str(config._app_dir()) in text


def test_build_info_text_frozen_mode_location(tmp_path, monkeypatch):
    exe = tmp_path / "imagemcp.exe"
    exe.write_text("")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe))
    text = gui.build_info_text()
    assert str(exe) in text
    monkeypatch.setattr(sys, "frozen", False, raising=False)
