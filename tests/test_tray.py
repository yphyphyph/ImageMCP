"""main 入口与 tray 托盘逻辑测试（不依赖真实 GUI 显示环境）。"""
import socket
import threading

import pytest

import tray


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_port_in_use_returns_true():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        port = s.getsockname()[1]
        assert tray._port_in_use("127.0.0.1", port) is True


def test_port_in_use_returns_false():
    port = _free_port()
    assert tray._port_in_use("127.0.0.1", port) is False


def test_http_path_constants():
    assert tray.MCP_URL == f"http://{tray.HTTP_HOST}:{tray.HTTP_PORT}{tray.MCP_PATH}"
    assert tray.MCP_PATH == "/mcp"


def test_main_serve_imports_ok():
    """--serve 分支应能正常解析到 server 模块并注册工具。"""
    import asyncio

    from fastmcp import Client

    from server import mcp

    async def run():
        async with Client(mcp) as client:
            tools = await client.list_tools()
        return [t.name for t in tools]

    assert "analyze_image" in asyncio.run(run())


def test_server_http_app_has_mcp_route():
    from server import mcp

    app = mcp.http_app(path="/mcp")
    paths = [getattr(r, "path", None) for r in app.routes]
    assert "/mcp" in paths
