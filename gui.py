"""tkinter 配置 GUI：填写 api_base / api_key / model，顶部横幅实时显示服务状态。"""
import asyncio
import queue
import threading
import tkinter as tk
import webbrowser
from pathlib import Path

import config
import vision_client

# 应用信息
APP_TITLE = "ImageMCP 配置"
APP_VERSION = "v1.1.1"
APP_AUTHOR = "H"
GIT_URL = "https://github.com/yphyphyph/ImageMCP"

# 横幅颜色
_BG = "#f5f7fa"
_OK_BG = "#18a058"
_ERR_BG = "#d03050"
_WARN_BG = "#e67e22"
_CHECK_BG = "#8a94a6"


def make_cfg(api_base: str, api_key: str, model: str) -> dict:
    return {
        "api_base": api_base.strip(),
        "api_key": api_key.strip(),
        "model": model.strip(),
    }


def save(cfg: dict):
    """保存配置；成功返回 (True, msg)，失败返回 (False, 中文错误)。"""
    try:
        config.save_config(cfg)
        return True, "保存成功，配置已生效"
    except config.ConfigError as e:
        return False, str(e)


def run_test(cfg: dict):
    """测试连接；返回 (ok, message)。"""
    try:
        message = asyncio.run(vision_client.test_connection(cfg))
        return True, f"连接成功：{message}"
    except vision_client.VisionError as e:
        return False, str(e)


def build_info_text() -> str:
    """生成可复制的完整配置信息（含当前运行位置），供粘贴给 AI 或手动参考。"""
    import sys

    if getattr(sys, "frozen", False):
        location = sys.executable
    else:
        location = str(config._app_dir())
    return (
        f"ImageMCP {APP_VERSION}（作者：{APP_AUTHOR}）使用说明\n"
        "============================================================\n"
        "这是一个常驻系统托盘的 MCP 看图服务应用。\n\n"
        f"【程序位置】\n{location}\n\n"
        f"【MCP 服务地址】\n{config.MCP_URL}\n\n"
        "【接入任意 MCP 客户端】\n"
        "在客户端中添加 MCP 服务器，URL 填：\n"
        f"  {config.MCP_URL}\n\n"
        "· Claude Code：\n"
        f"  claude mcp add --transport http imagemcp {config.MCP_URL}\n\n"
        "· opencode（opencode.json 中）：\n"
        f'  "imagemcp": {{"type":"remote","url":"{config.MCP_URL}","enabled":true}}\n\n'
        "· Cline / Cursor 等：MCP 设置里添加远程/HTTP 服务器，URL 填上。\n\n"
        "【使用方式】\n"
        "确认 imagemcp.exe 已运行（托盘常驻）后，在对话中让助手\n"
        "「看这张图」，即会自动调用 analyze_image 识别图片。\n\n"
        "【项目主页 / 源码】\n"
        f"{GIT_URL}\n\n"
        "【安装到全局（AI 自助）】\n"
        "点主窗口「复制安装提示词」按钮（或打开 ai_rules/IMAGE_RULES.md），\n"
        "把内容粘贴给任意 AI agent（Claude Code / opencode / Cursor 等）。\n"
        "AI 会自查身份：只把「图片必须调用 analyze_image」规则安装到\n"
        "它自己所在 agent 的全局规则文件（如 ~/.claude/CLAUDE.md），不会装其他 agent。\n"
        "卸载：让 AI 删除规则文件中两个标记行之间的内容即可。\n\n"
        "【注意】\n"
        "· 若客户端连不上，请确认系统代理已排除 127.0.0.1/localhost\n"
        "· 配置保存在程序同目录的 config.json（api_base/api_key/model）\n"
    )


class ConfigApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_TITLE} {APP_VERSION} · {APP_AUTHOR}")
        self.configure(bg=_BG)
        self.resizable(False, False)
        self.minsize(480, 320)
        self._result_queue = queue.Queue()
        self._poll_after_id = None
        self._build_widgets()
        self._load_current()
        self._check_service()
        self._set_window_icon()

    def _set_window_icon(self):
        """设置窗口左上角与任务栏图标（程序内生成，避免依赖外部文件）。"""
        try:
            import icon as icon_mod
            from PIL import ImageTk

            img = icon_mod.create_icon(64)
            photo = ImageTk.PhotoImage(img)
            self._icon_photo = photo  # 保留引用防 GC
            self.iconphoto(True, photo)
        except Exception:
            pass

    def _build_widgets(self):
        # 顶部服务状态横幅
        self.banner_var = tk.StringVar(value="正在检测服务…")
        self.banner = tk.Label(self, textvariable=self.banner_var,
                               font=("Microsoft YaHei", 12, "bold"), anchor="w",
                               padx=16, pady=10, bg=_CHECK_BG, fg="white")
        self.banner.pack(fill="x")

        header = tk.Label(self, text=APP_TITLE,
                          font=("Microsoft YaHei", 15, "bold"),
                          bg=_BG, fg="#1f2933")
        header.pack(anchor="w", padx=16, pady=(14, 2))

        sub = tk.Label(self, text="填好多模态模型信息，保存后即可在任意 MCP 客户端使用「看图」能力。",
                       font=("Microsoft YaHei", 9), bg=_BG, fg="#7b8794", justify="left")
        sub.pack(anchor="w", padx=16, pady=(0, 10))

        self.api_base_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.model_var = tk.StringVar()

        self._entry("API 地址 (api_base)", self.api_base_var)
        self._entry("API 密钥 (api_key)", self.api_key_var)
        self._entry("模型 ID", self.model_var)

        buttons = tk.Frame(self, bg=_BG)
        buttons.pack(fill="x", padx=16, pady=(12, 2))

        self.save_btn = tk.Button(buttons, text="保存并检测", width=12, command=self._on_save,
                                  bg="#2f6bff", fg="white", activebackground="#2458dd",
                                  activeforeground="white", relief="flat", font=("Microsoft YaHei", 10))
        self.save_btn.pack(side="left", padx=(0, 10))

        self.test_btn = tk.Button(buttons, text="测试连接", width=12, command=self._on_test,
                                  bg="#e8ecf3", fg="#1f2933", activebackground="#dbe1eb",
                                  relief="flat", font=("Microsoft YaHei", 10))
        self.test_btn.pack(side="left", padx=(0, 10))

        self.usage_btn = tk.Button(buttons, text="使用说明", width=12, command=self._open_usage,
                                   bg="#e8ecf3", fg="#1f2933", activebackground="#dbe1eb",
                                   relief="flat", font=("Microsoft YaHei", 10))
        self.usage_btn.pack(side="left", padx=(0, 10))

        self.install_btn = tk.Button(buttons, text="安装提示词", width=12, command=self._open_install_prompt,
                                     bg="#18a058", fg="white", activebackground="#12804a",
                                     activeforeground="white", relief="flat", font=("Microsoft YaHei", 10))
        self.install_btn.pack(side="left")

        self.status_var = tk.StringVar(value="")
        self.status = tk.Label(self, textvariable=self.status_var, font=("Microsoft YaHei", 9),
                               bg=_BG, anchor="w", justify="left", wraplength=510)

        self.status.pack(fill="x", padx=16, pady=(8, 4))

        footer_bar = tk.Frame(self, bg=_BG)
        footer_bar.pack(side="bottom", fill="x", pady=(0, 8))

        footer = tk.Label(footer_bar, text=f"{APP_VERSION} · 作者 {APP_AUTHOR}",
                          font=("Microsoft YaHei", 8), bg=_BG, fg="#9aa5b1")
        footer.pack(side="left", padx=16)

        git_label = tk.Label(footer_bar, text="GitHub ↗", font=("Microsoft YaHei", 8, "underline"),
                             bg=_BG, fg="#2f6bff", cursor="hand2")
        git_label.pack(side="right", padx=16)
        git_label.bind("<Button-1>", lambda _e: webbrowser.open(GIT_URL))

    def _open_usage(self):
        """弹出使用说明窗口（只读，不能复制）。"""
        win = tk.Toplevel(self)
        win.title(f"ImageMCP 使用说明 {APP_VERSION} · {APP_AUTHOR}")
        win.configure(bg=_BG)
        win.geometry("620x560")
        win.transient(self)
        win.grab_set()

        text = tk.Text(win, font=("Consolas", 10), bg="#f0f4fa", fg="#263238",
                       relief="flat", wrap="word")
        text.pack(fill="both", expand=True, padx=12, pady=(12, 4))
        scroll = tk.Scrollbar(win, command=text.yview)
        scroll.pack(side="right", fill="y")
        text.configure(yscrollcommand=scroll.set)
        text.insert("1.0", build_info_text())
        text.configure(state="disabled")

        bar = tk.Frame(win, bg=_BG)
        bar.pack(fill="x", padx=12, pady=(4, 12))

        close_btn = tk.Button(bar, text="关闭", width=10, command=win.destroy,
                              bg="#e8ecf3", fg="#1f2933", relief="flat",
                              font=("Microsoft YaHei", 10))
        close_btn.pack(side="right")

    def _open_install_prompt(self):
        """弹出「安装提示词」窗口：可查看 AI 自助安装提示词内容，并可复制。"""
        win = tk.Toplevel(self)
        win.title("ImageMCP 安装提示词（AI 自助安装）")
        win.configure(bg=_BG)
        win.geometry("700x600")
        win.transient(self)
        win.grab_set()

        try:
            content = self._rules_template_path().read_text(encoding="utf-8")
        except OSError as e:
            content = f"读取安装提示词失败：{e}"

        text = tk.Text(win, font=("Consolas", 10), bg="#f0f4fa", fg="#263238",
                       relief="flat", wrap="word")
        text.pack(fill="both", expand=True, padx=12, pady=(12, 4))
        scroll = tk.Scrollbar(win, command=text.yview)
        scroll.pack(side="right", fill="y")
        text.configure(yscrollcommand=scroll.set)
        text.insert("1.0", content)
        text.configure(state="disabled")

        bar = tk.Frame(win, bg=_BG)
        bar.pack(fill="x", padx=12, pady=(4, 12))

        copy_btn = tk.Button(bar, text="复制全部", width=12,
                             command=lambda: self._copy_install_prompt(content, win),
                             bg="#2f6bff", fg="white", activebackground="#2458dd",
                             activeforeground="white", relief="flat", font=("Microsoft YaHei", 10))
        copy_btn.pack(side="left")

        close_btn = tk.Button(bar, text="关闭", width=10, command=win.destroy,
                              bg="#e8ecf3", fg="#1f2933", relief="flat",
                              font=("Microsoft YaHei", 10))
        close_btn.pack(side="right")

    def _copy_install_prompt(self, content, win=None):
        self.clipboard_clear()
        self.clipboard_append(content)
        self.update()
        self._set_status("✓ 安装提示词已复制，粘贴给你的 AI 即可", True)
        if win is not None:
            tk.Label(win, text="✓ 已复制，可粘贴给任意 AI agent", bg=_BG,
                     fg=_OK_BG, font=("Microsoft YaHei", 10)).pack(anchor="w", padx=12, pady=(0, 8))

    def _entry(self, label, var):
        row = tk.Frame(self, bg=_BG)
        row.pack(fill="x", padx=16, pady=3)
        tk.Label(row, text=label, font=("Microsoft YaHei", 10), bg=_BG,
                 fg="#3e4c59", width=16, anchor="w").pack(side="left")
        entry = tk.Entry(row, textvariable=var, font=("Microsoft YaHei", 10), relief="solid",
                         borderwidth=1, highlightthickness=1)
        entry.pack(side="left", fill="x", expand=True, ipady=3)

    def _load_current(self):
        try:
            cfg = config.load_config()
        except config.ConfigError:
            cfg = dict(config.DEFAULTS)
        self.api_base_var.set(cfg.get("api_base", ""))
        self.api_key_var.set(cfg.get("api_key", ""))
        self.model_var.set(cfg.get("model", ""))

    def _current_cfg(self):
        return make_cfg(self.api_base_var.get(), self.api_key_var.get(), self.model_var.get())

    # ---------- 服务状态检测 ----------

    def _check_service(self):
        """启动时用已保存的配置检测服务。"""
        try:
            cfg = config.load_config()
        except config.ConfigError:
            cfg = {}
        if not config.is_configured(cfg):
            self._set_banner("服务未配置：请填写下方信息后点击「保存并检测」", _WARN_BG)
            return
        self._set_banner(f"正在检测 {cfg['model']} 服务…", _CHECK_BG)
        self._start_test(cfg, note="已用保存的配置检测")

    # ---------- 安装提示词 ----------

    @staticmethod
    def _rules_template_path():
        """ai_rules/IMAGE_RULES.md 路径（源码模式与 PyInstaller 打包模式通用）。"""
        import sys

        if getattr(sys, "frozen", False):
            base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        else:
            base = Path(__file__).resolve().parent
        return base / "ai_rules" / "IMAGE_RULES.md"

    def _on_save(self):
        cfg = self._current_cfg()
        ok, msg = save(cfg)
        if not ok:
            self._set_banner("保存失败", _ERR_BG)
            self._set_status(msg, False)
            self.bell()
            return
        self._set_status("保存成功，正在检测服务…", None)
        self._set_banner("正在检测服务…", _CHECK_BG)
        self._start_test(cfg, note="保存并检测成功")

    def _on_test(self):
        cfg = self._current_cfg()
        self._set_status("正在测试连接…", None)
        self._set_banner("正在检测服务…", _CHECK_BG)
        self._start_test(cfg, note="连接测试完成")

    def _start_test(self, cfg, note):
        self.test_btn.configure(state="disabled")
        threading.Thread(target=self._run_test, args=(cfg, note), daemon=True).start()
        if self._poll_after_id:
            self.after_cancel(self._poll_after_id)
        self._poll_after_id = self.after(100, self._poll_test_result)

    def _run_test(self, cfg, note):
        ok, msg = run_test(cfg)
        self._result_queue.put((ok, msg, note))

    def _poll_test_result(self):
        self._poll_after_id = None
        try:
            ok, msg, note = self._result_queue.get_nowait()
        except queue.Empty:
            self._poll_after_id = self.after(100, self._poll_test_result)
            return
        self.test_btn.configure(state="normal")
        if ok:
            self._set_banner("✓ 服务正常：图片识别可用", _OK_BG)
            self._set_status(msg, True)
        else:
            self._set_banner("✗ 服务异常，请检查下方配置", _ERR_BG)
            self._set_status(msg, False)
            self.bell()

    def _set_banner(self, text, color):
        self.banner_var.set(text)
        self.banner.configure(bg=color)

    def _set_status(self, text, ok=None):
        self.status_var.set(text)
        color = _OK_BG if ok else (_ERR_BG if ok is False else "#3e4c59")
        self.status.configure(fg=color)

    # ---------- 托盘窗口集成 ----------

    def set_service_status(self, text, ok):
        """显示 HTTP MCP 服务启动状态（顶部横幅）。"""
        color = _OK_BG if ok else (_ERR_BG if ok is False else _CHECK_BG)
        self._set_banner(text, color)

    def show_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def hide_window(self):
        self.withdraw()


def main():
    app = ConfigApp()
    app.mainloop()


if __name__ == "__main__":
    main()
