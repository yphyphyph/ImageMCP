"""配置读写与校验，server.py 与 webui.py 共用。"""
import json
import os
import sys
from pathlib import Path

DEFAULTS = {
    "api_base": "https://api.xiaomimimo.com/v1",
    "api_key": "",
    "model": "mimo-v2.5",
}
CONFIG_PAGE_URL = "http://localhost:8642"
CONFIG_APP_HINT = "请打开配置程序 imagemcp.exe（或源码运行 python main.py）填写 API 配置"
PLACEHOLDER_KEY = "你的 MiMo API Key"
_ENV_MAP = {"api_base": "IMAGE_MCP_API_BASE", "api_key": "IMAGE_MCP_API_KEY", "model": "IMAGE_MCP_MODEL"}

# MCP 本机服务地址（窗口展示用，与 tray.py 保持一致）
HTTP_HOST = "127.0.0.1"
HTTP_PORT = 9847
MCP_PATH = "/mcp"
MCP_URL = f"http://{HTTP_HOST}:{HTTP_PORT}{MCP_PATH}"


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


CONFIG_PATH = _app_dir() / "config.json"


class ConfigError(Exception):
    pass


def load_config() -> dict:
    """读取配置；缺失/损坏抛 ConfigError；环境变量 IMAGE_MCP_* 优先覆盖。"""
    if not CONFIG_PATH.exists():
        raise ConfigError(f"未找到配置文件 config.json，{CONFIG_APP_HINT}")
    try:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        raise ConfigError(f"配置文件 config.json 损坏，{CONFIG_APP_HINT}")
    for key, env in _ENV_MAP.items():
        val = os.environ.get(env)
        if val and val.strip():
            cfg[key] = val.strip()
    return cfg


def save_config(cfg: dict) -> None:
    """校验并原子写入配置；非法输入抛 ConfigError。"""
    errors = [k for k in ("api_base", "api_key", "model") if not str(cfg.get(k, "")).strip()]
    if errors:
        raise ConfigError(f"以下字段不能为空：{'、'.join(errors)}")
    base = cfg["api_base"].strip()
    if not base.startswith(("http://", "https://")):
        raise ConfigError("api_base 必须以 http:// 或 https:// 开头")
    payload = {
        "api_base": base.rstrip("/"),
        "api_key": cfg["api_key"].strip(),
        "model": cfg["model"].strip(),
    }
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, CONFIG_PATH)


def is_configured(cfg: dict) -> bool:
    return bool(
        str(cfg.get("api_base", "")).startswith(("http://", "https://"))
        and str(cfg.get("api_key", "")).strip()
        and str(cfg.get("api_key", "")).strip() != PLACEHOLDER_KEY
        and str(cfg.get("model", "")).strip()
    )
