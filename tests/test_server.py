"""server 测试：FastMCP 工具注册与 analyze_image 行为（mock 内部函数）。"""
import pytest
from fastmcp import Client

import server
from image_utils import ImageError
from vision_client import VisionError


def _make_config(configured=True):
    return {
        "api_base": "https://api.xiaomimimo.com/v1",
        "api_key": "sk-real" if configured else "",
        "model": "mimo-v2.5",
    }


async def _call(image="C:\\x.png", question="这是什么？"):
    async with Client(server.mcp) as client:
        result = await client.call_tool(
            "analyze_image", {"image": image, "question": question}
        )
        return result.data


def test_tool_registered():
    import asyncio

    async def run():
        async with Client(server.mcp) as client:
            tools = await client.list_tools()
        return [t.name for t in tools]

    names = asyncio.run(run())
    assert "analyze_image" in names


def test_analyze_image_success(monkeypatch):
    import asyncio

    monkeypatch.setattr(server.config, "load_config", lambda: _make_config())
    monkeypatch.setattr(server.config, "is_configured", lambda cfg: True)
    monkeypatch.setattr(server.image_utils, "to_data_uri", lambda img: "data:image/png;base64,AAA")

    async def fake_chat(data_uri, question, cfg):
        return f"识别结果：{data_uri} / {question}"

    monkeypatch.setattr(server.vision_client, "chat_with_image", fake_chat)
    out = asyncio.run(_call())
    assert "识别结果" in out
    assert "data:image/png;base64,AAA" in out


def test_analyze_image_not_configured(monkeypatch):
    import asyncio

    monkeypatch.setattr(server.config, "load_config", lambda: _make_config(configured=False))
    monkeypatch.setattr(server.config, "is_configured", lambda cfg: False)
    out = asyncio.run(_call())
    assert "imagemcp" in out


def test_analyze_image_config_error(monkeypatch):
    import asyncio

    monkeypatch.setattr(
        server.config,
        "load_config",
        lambda: (_ for _ in ()).throw(server.config.ConfigError("配置文件 config.json 损坏，请打开配置程序 imagemcp.exe 重新填写")),
    )
    out = asyncio.run(_call())
    assert "config.json 损坏" in out
    assert "imagemcp" in out


def test_analyze_image_image_error(monkeypatch):
    import asyncio

    monkeypatch.setattr(server.config, "load_config", lambda: _make_config())
    monkeypatch.setattr(server.config, "is_configured", lambda cfg: True)

    def bad_resolve(img):
        raise ImageError("图片文件不存在：C:\\nope.png")

    monkeypatch.setattr(server.image_utils, "to_data_uri", bad_resolve)
    out = asyncio.run(_call())
    assert "图片文件不存在" in out


def test_analyze_image_vision_error(monkeypatch):
    import asyncio

    monkeypatch.setattr(server.config, "load_config", lambda: _make_config())
    monkeypatch.setattr(server.config, "is_configured", lambda cfg: True)
    monkeypatch.setattr(server.image_utils, "to_data_uri", lambda img: "data:image/png;base64,AAA")

    async def bad_chat(data_uri, question, cfg):
        raise VisionError("API 密钥无效（HTTP 401），请在配置页 http://localhost:8642 检查 API Key")

    monkeypatch.setattr(server.vision_client, "chat_with_image", bad_chat)
    out = asyncio.run(_call())
    assert "API 密钥无效" in out
