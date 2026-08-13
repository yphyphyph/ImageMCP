"""ImageMCP 单 exe 入口。

用法：
  imagemcp.exe            托盘应用（常驻托盘 + 本机 HTTP MCP 服务 + 设置窗口，默认）
  imagemcp.exe --serve    stdio MCP 服务（供只支持 stdio 的客户端按需拉起）
  imagemcp.exe --http     headless HTTP MCP 服务（调试用，不显示托盘）
"""
import os
import sys

import config

MCP_URL = config.MCP_URL


def _ensure_stdio():
    """PyInstaller --windowed 下 stdout/stderr 为 None，会令 uvicorn 日志初始化崩溃。重定向到 devnull。"""
    devnull = os.devnull
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(devnull, "w", encoding="utf-8"))
    if sys.stdin is None:
        sys.stdin = open(devnull, "r", encoding="utf-8")


def main():
    _ensure_stdio()
    args = [a for a in sys.argv[1:]]
    if "--serve" in args:
        from server import mcp

        mcp.run()
    elif "--http" in args:
        import threading
        import uvicorn
        from uvicorn import Config, Server

        from server import mcp

        app = mcp.http_app(path="/mcp")
        srv = Server(Config(app, host="127.0.0.1", port=9847, log_level="info"))
        print(f"MCP HTTP 服务已启动：{MCP_URL}")
        srv.run()
    else:
        from tray import main as tray_main

        tray_main()


if __name__ == "__main__":
    main()
