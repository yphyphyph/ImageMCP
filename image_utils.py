"""图片输入解析：本地路径 / http(s) URL / base64 data URI → data URI。"""
import base64
import io
import mimetypes
from pathlib import Path

import httpx

MAX_IMAGE_BYTES = 50 * 1024 * 1024  # 50MB（MiMo 官方限制）

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp"}

_DOWNLOAD_TIMEOUT = 30.0


class ImageError(Exception):
    """中文错误，直接作为工具结果返回给文本模型。"""


def to_data_uri(image: str) -> str:
    """把 本地路径 / http(s) URL / data URI 统一转成 data:{mime};base64,..."""
    image = image.strip()
    if not image:
        raise ImageError("图片来源为空")

    if image.startswith("data:"):
        return _parse_data_uri(image)

    if image.startswith(("http://", "https://")):
        return _download_to_data_uri(image)

    return _file_to_data_uri(image)


def _parse_data_uri(image: str) -> str:
    if ";base64," not in image:
        raise ImageError("不支持的图片来源格式（data URI 必须以 data:image/...;base64, 开头）")
    mime = image[5 : image.index(";")].lower()
    if mime not in ALLOWED_MIME_TYPES:
        raise ImageError(
            f"不支持的图片格式：{mime}（仅支持 JPEG/PNG/GIF/WebP/BMP）"
        )
    b64_len = len(image.split(";base64,", 1)[1])
    if b64_len * 3 // 4 > MAX_IMAGE_BYTES:
        raise ImageError("图片超过 50MB 上限")
    return image


def _file_to_data_uri(path_str: str) -> str:
    path = Path(path_str)
    if not path.exists():
        raise ImageError(
            f"图片文件不存在：{path_str}"
            "（若为粘贴的图片，其临时文件可能已被 Claude Code 等客户端清理；"
            "我会自动尝试从剪贴板读取，若仍失败请把图片保存到本地后提供路径）"
        )
    if not path.is_file():
        raise ImageError(f"路径不是文件：{path_str}")
    ext = path.suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ImageError(f"不支持的图片格式：{path_str}（仅支持 JPEG/PNG/GIF/WebP/BMP）")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ImageError(f"图片文件超过 50MB 上限：{path_str}")
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    return _to_data_uri(path.read_bytes(), mime)


def clipboard_to_data_uri() -> str:
    """从 Windows 剪贴板读取图片（适用于用户粘贴图片后临时文件被清理的场景）。

    返回 data URI；剪贴板中没有图片时抛 ImageError。
    剪贴板内容为文件列表时，取第一个存在的图片文件。
    """
    try:
        from PIL import ImageGrab

        grabbed = ImageGrab.grabclipboard()
    except Exception as e:
        raise ImageError(f"读取剪贴板失败：{e.__class__.__name__}（请重新复制图片后再试）") from e

    if grabbed is None:
        raise ImageError("剪贴板中没有图片（请先复制/粘贴图片，或改用文件路径）")

    # 剪贴板中是文件列表（用户在资源管理器复制了图片文件）
    if isinstance(grabbed, list):
        for item in grabbed:
            p = Path(str(item))
            if p.suffix.lower() in ALLOWED_EXTENSIONS and p.exists():
                return _file_to_data_uri(str(p))
        raise ImageError("剪贴板中是文件列表，但没有可用的图片文件")

    # PIL Image 对象
    img = grabbed
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return _to_data_uri(buf.getvalue(), "image/png")


def _download_to_data_uri(url: str) -> str:
    try:
        with _new_client() as client:
            resp = client.get(url)
            resp.raise_for_status()
    except httpx.HTTPStatusError as e:
        raise ImageError(f"图片下载失败：{url}（HTTP {e.response.status_code}）")
    except httpx.TimeoutException:
        raise ImageError(f"图片下载失败：{url}（请求超时）")
    except httpx.RequestError as e:
        raise ImageError(f"图片下载失败：{url}（{e.__class__.__name__}）")

    content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type:
        if content_type not in ALLOWED_MIME_TYPES:
            raise ImageError(f"目标不是图片：{url}（Content-Type: {content_type}）")
        mime = content_type
    else:
        guessed = mimetypes.guess_type(url)[0]
        if guessed not in ALLOWED_MIME_TYPES:
            raise ImageError(f"目标不是图片：{url}（无法识别 Content-Type）")
        mime = guessed

    if len(resp.content) > MAX_IMAGE_BYTES:
        raise ImageError(f"图片超过 50MB 上限：{url}")
    return _to_data_uri(resp.content, mime)


def _new_client() -> httpx.Client:
    return httpx.Client(timeout=_DOWNLOAD_TIMEOUT, follow_redirects=True)


def _to_data_uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
