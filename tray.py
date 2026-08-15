"""ImageMCP 托盘应用：常驻系统托盘 + 本机 HTTP MCP 服务 + 内嵌设置窗口。

双击 imagemcp.exe 即运行本程序：
- 后台启动 Streamable HTTP MCP 服务（http://127.0.0.1:9847/mcp）
- 系统托盘常驻图标（双击打开设置，右键退出）
- 设置窗口可配置 api_base / api_key / model，并显示服务状态
"""
import logging
import os
import socket
import threading
import tkinter as tk
from tkinter import messagebox

import pystray
import uvicorn
from uvicorn import Config, Server

import config
import icon
import server as mcp_server
from gui import ConfigApp

logger = logging.getLogger("imagemcp.tray")

HTTP_HOST = config.HTTP_HOST
HTTP_PORT = config.HTTP_PORT
MCP_PATH = config.MCP_PATH
MCP_URL = config.MCP_URL


def _port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex((host, port)) == 0


class TrayApp:
    def __init__(self):
        self.window = ConfigApp()
        self.http_server = None
        self.http_thread = None
        self.icon = None

    # ---------- HTTP MCP 服务 ----------

    def start_http(self):
        if _port_in_use(HTTP_HOST, HTTP_PORT):
            self.window.set_service_status(f"⚠ 端口 {HTTP_PORT} 被占用，HTTP 服务未启动", False)
            return
        app = mcp_server.mcp.http_app(path=MCP_PATH)
        cfg = Config(app, host=HTTP_HOST, port=HTTP_PORT, log_level="info")
        self.http_server = Server(cfg)
        self.http_thread = threading.Thread(target=self.http_server.run, daemon=True, name="http-mcp")
        self.http_thread.start()
        self.window.set_service_status(f"MCP 服务已启动：{MCP_URL}", True)

    def stop_http(self):
        if self.http_server:
            self.http_server.should_exit = True
            if self.http_thread and self.http_thread.is_alive():
                self.http_thread.join(timeout=3)
            self.http_server = None

    # ---------- 托盘 ----------

    def start_tray(self):
        icon_img = icon.create_icon(64)
        menu = pystray.Menu(
            pystray.MenuItem("打开设置", self.show_window, default=True),
            pystray.MenuItem("复制 MCP 地址", self.copy_mcp_url),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self.quit),
        )
        self.icon = pystray.Icon("ImageMCP", icon_img, "ImageMCP v1.1.1 · 作者 H", menu)
        threading.Thread(target=self.icon.run, daemon=True, name="tray").start()

    def show_window(self, *args):
        self.window.after(0, self.window.show_window)

    def copy_mcp_url(self, *args):
        self.window.clipboard_clear()
        self.window.clipboard_append(MCP_URL)
        self.window.update()
        messagebox.showinfo("ImageMCP", f"MCP 地址已复制：\n{MCP_URL}")

    def quit(self, *args):
        self.stop_http()
        if self.icon:
            self.icon.stop()
        self.window.after(0, self.window.destroy)

    # ---------- 主循环 ----------

    def run(self):
        self.window.protocol("WM_DELETE_WINDOW", self._on_close_window)
        self.start_http()
        self.start_tray()
        self.window.mainloop()

    def _on_close_window(self):
        """关闭窗口时最小化到托盘，不退出程序。"""
        self.window.hide_window()


def main():
    tray = TrayApp()
    tray.run()


if __name__ == "__main__":
    main()
