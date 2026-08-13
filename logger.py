"""审计日志：记录每次 analyze_image 的输入与输出，写在与程序同目录的 imagemcp.log。

日志内容含：时间、工具名、agent 传入的图片来源与提示词、返回给 agent 的内容/错误、耗时。
- data URI 图片会被截断显示（仅记长度），避免日志文件膨胀；
- 通过环境变量 IMAGEMCP_LOG=0|off 可关闭日志；
- 写入是线程安全的（追加 + 锁），供 stdio / HTTP 多客户端并发调用。
"""
import os
import threading
from datetime import datetime
from pathlib import Path

import config

_LOG_FILENAME = "imagemcp.log"
_DATA_URI_PREFIX = "data:"
_MAX_IMAGE_DISPLAY = 200  # 非 data URI 的 image 参数最大显示长度
_DEFAULT_MAX_BYTES = 5 * 1024 * 1024  # 单个日志文件默认上限 5MB
_DEFAULT_KEEP = 3  # 保留的归档日志份数

_lock = threading.Lock()


def _enabled() -> bool:
    v = os.environ.get("IMAGEMCP_LOG", "").strip().lower()
    return v not in ("0", "off", "false", "no")


def _max_bytes() -> int:
    v = os.environ.get("IMAGEMCP_LOG_MAX_MB", "").strip()
    if v:
        try:
            return max(1, int(float(v))) * 1024 * 1024
        except ValueError:
            pass
    return _DEFAULT_MAX_BYTES


def _max_bytes_override() -> int:
    """供测试注入的极小阈值（字节级）。"""
    v = os.environ.get("IMAGEMCP_LOG_MAX_BYTES", "").strip()
    if v:
        try:
            return max(1, int(v))
        except ValueError:
            pass
    return _max_bytes()


def _keep_count() -> int:
    v = os.environ.get("IMAGEMCP_LOG_KEEP", "").strip()
    if v:
        try:
            return max(1, int(v))
        except ValueError:
            pass
    return _DEFAULT_KEEP


def log_path() -> str:
    """日志文件绝对路径（与程序同目录）。"""
    return str(config._app_dir() / _LOG_FILENAME)


def _rotate_if_needed() -> None:
    """若当前日志超过大小上限，归档为 imagemcp.log.<时间戳>，并清理过期归档。"""
    p = Path(log_path())
    if not p.exists() or p.stat().st_size < _max_bytes_override():
        return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    archive = p.with_name(f"{_LOG_FILENAME}.{stamp}")
    try:
        os.replace(p, archive)
    except OSError:
        return
    # 清理：只保留最新 _keep_count 份归档
    archives = sorted(p.parent.glob(f"{_LOG_FILENAME}.*"), key=lambda x: x.name, reverse=True)
    for old in archives[_keep_count():]:
        try:
            old.unlink()
        except OSError:
            pass


def _shorten_image(image: str) -> str:
    """图片参数展示：data URI 只留前缀和长度；其他内容截断到 _MAX_IMAGE_DISPLAY。"""
    image = str(image or "")
    if not image:
        return ""
    if image.startswith(_DATA_URI_PREFIX):
        head = image[:40]
        return f"{head}…（base64 长度 {len(image)}）"
    if len(image) > _MAX_IMAGE_DISPLAY:
        return image[:_MAX_IMAGE_DISPLAY] + "…"
    return image


def _format_line(
    tool: str,
    image: str,
    question: str,
    result: str,
    ok: bool,
    duration_ms: float,
) -> str:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    status = "OK" if ok else "ERROR"
    img = _shorten_image(image)
    q = (question or "").replace("\n", " ").strip()
    r = (result or "").replace("\n", " ").strip()
    return (
        f"[{ts}] [{status}] {tool} 耗时{duration_ms:.0f}ms\n"
        f"  输入 image : {img}\n"
        f"  输入 question: {q}\n"
        f"  输出        : {r}\n"
    )


def log_call(tool: str, image: str, question: str, result: str, ok: bool, duration_ms: float) -> None:
    """追加一条调用日志。失败静默（日志不应影响主流程）。"""
    if not _enabled():
        return
    line = _format_line(tool, image, question, result, ok, duration_ms)
    with _lock:
        try:
            _rotate_if_needed()
            with open(log_path(), "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass
