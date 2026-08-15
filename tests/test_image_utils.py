"""image_utils 测试：本地路径 / URL / data URI → data URI，格式与大小校验，剪贴板读取。"""
import base64

import httpx
import pytest

import image_utils


# ---------- data URI ----------

def test_data_uri_passthrough():
    data_uri = "data:image/png;base64,iVBORw0KGgo="
    assert image_utils.to_data_uri(data_uri) == data_uri


def test_data_uri_invalid_prefix():
    with pytest.raises(image_utils.ImageError, match="不支持的图片格式"):
        image_utils.to_data_uri("data:text/plain;base64,abc")


# ---------- 本地文件 ----------

def test_local_file_to_data_uri(tmp_path):
    png = tmp_path / "photo.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nfakepng")
    result = image_utils.to_data_uri(str(png))
    assert result.startswith("data:image/png;base64,")
    assert base64.b64decode(result.split(",", 1)[1]) == b"\x89PNG\r\n\x1a\nfakepng"


def test_local_file_jpg_mime(tmp_path):
    jpg = tmp_path / "photo.jpg"
    jpg.write_bytes(b"fakedata")
    result = image_utils.to_data_uri(str(jpg))
    assert result.startswith("data:image/jpeg;base64,")


def test_local_file_missing(tmp_path):
    with pytest.raises(image_utils.ImageError, match="不存在"):
        image_utils.to_data_uri(str(tmp_path / "nope.png"))


def test_local_file_unsupported_extension(tmp_path):
    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF")
    with pytest.raises(image_utils.ImageError, match="不支持的图片格式"):
        image_utils.to_data_uri(str(f))


def test_local_file_no_extension(tmp_path):
    f = tmp_path / "noext"
    f.write_bytes(b"data")
    with pytest.raises(image_utils.ImageError, match="不支持的图片格式"):
        image_utils.to_data_uri(str(f))


def test_local_file_too_large(tmp_path, monkeypatch):
    monkeypatch.setattr(image_utils, "MAX_IMAGE_BYTES", 10)
    big = tmp_path / "big.png"
    big.write_bytes(b"x" * 100)
    with pytest.raises(image_utils.ImageError, match="超过 50MB"):
        image_utils.to_data_uri(str(big))


# ---------- URL ----------

def _patch_client(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        image_utils, "_new_client", lambda: httpx.Client(transport=transport, timeout=30)
    )


def test_url_download_ok(monkeypatch):
    png_bytes = b"\x89PNG\r\n\x1a\nfromurl"

    def handler(request):
        return httpx.Response(200, content=png_bytes, headers={"content-type": "image/png"})

    _patch_client(monkeypatch, handler)
    result = image_utils.to_data_uri("https://example.com/a.png")
    assert result.startswith("data:image/png;base64,")
    assert base64.b64decode(result.split(",", 1)[1]) == png_bytes


def test_url_download_404(monkeypatch):
    def handler(request):
        return httpx.Response(404)

    _patch_client(monkeypatch, handler)
    with pytest.raises(image_utils.ImageError, match="下载失败"):
        image_utils.to_data_uri("https://example.com/missing.png")


def test_url_not_image_content_type(monkeypatch):
    def handler(request):
        return httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})

    _patch_client(monkeypatch, handler)
    with pytest.raises(image_utils.ImageError, match="不是图片"):
        image_utils.to_data_uri("https://example.com/page")


def test_url_network_error(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    _patch_client(monkeypatch, handler)
    with pytest.raises(image_utils.ImageError, match="下载失败"):
        image_utils.to_data_uri("https://example.com/x.png")


def test_url_timeout(monkeypatch):
    def handler(request):
        raise httpx.TimeoutException("slow", request=request)

    _patch_client(monkeypatch, handler)
    with pytest.raises(image_utils.ImageError, match="下载失败"):
        image_utils.to_data_uri("https://example.com/x.png")


def test_url_too_large(monkeypatch):
    def handler(request):
        return httpx.Response(200, content=b"x" * 100, headers={"content-type": "image/png"})

    _patch_client(monkeypatch, handler)
    monkeypatch.setattr(image_utils, "MAX_IMAGE_BYTES", 10)
    with pytest.raises(image_utils.ImageError, match="超过 50MB"):
        image_utils.to_data_uri("https://example.com/big.png")


def test_url_content_type_missing_but_extension_png(monkeypatch):
    png_bytes = b"\x89PNG\r\n\x1a\nnoct"

    def handler(request):
        return httpx.Response(200, content=png_bytes, headers={})

    _patch_client(monkeypatch, handler)
    result = image_utils.to_data_uri("https://example.com/photo.png")
    assert result.startswith("data:image/png;base64,")


def test_url_unknown_extension_without_content_type(monkeypatch):
    def handler(request):
        return httpx.Response(200, content=b"whatever", headers={})

    _patch_client(monkeypatch, handler)
    with pytest.raises(image_utils.ImageError, match="不是图片"):
        image_utils.to_data_uri("https://example.com/file.xyz")


# ---------- 剪贴板读取 ----------

def _patch_grabclipboard(monkeypatch, value):
    import PIL.Image as PILImage

    monkeypatch.setattr(
        image_utils, "ImageGrab", None, raising=False
    )  # 确保走 getattr 兜底前先注入假模块

    class _FakeImageGrab:
        grabclipboard = staticmethod(lambda: value)

    monkeypatch.setattr("PIL.ImageGrab", _FakeImageGrab)
    return PILImage


def test_clipboard_pil_image(monkeypatch):
    import io
    from PIL import Image

    img = Image.new("RGB", (4, 4), (255, 0, 0))
    monkeypatch.setattr("PIL.ImageGrab", type("G", (), {"grabclipboard": staticmethod(lambda: img)}), raising=False)

    result = image_utils.clipboard_to_data_uri()
    assert result.startswith("data:image/png;base64,")
    decoded = base64.b64decode(result.split(",", 1)[1])
    assert decoded.startswith(b"\x89PNG")


def test_clipboard_empty(monkeypatch):
    monkeypatch.setattr("PIL.ImageGrab", type("G", (), {"grabclipboard": staticmethod(lambda: None)}), raising=False)
    with pytest.raises(image_utils.ImageError, match="剪贴板中没有图片"):
        image_utils.clipboard_to_data_uri()


def test_clipboard_file_list(monkeypatch, tmp_path):
    png = tmp_path / "list.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\nlistfile")
    monkeypatch.setattr(
        "PIL.ImageGrab",
        type("G", (), {"grabclipboard": staticmethod(lambda: [str(png), str(tmp_path / "nope.jpg")])}),
        raising=False,
    )
    result = image_utils.clipboard_to_data_uri()
    assert result.startswith("data:image/png;base64,")
    assert base64.b64decode(result.split(",", 1)[1]) == b"\x89PNG\r\n\x1a\nlistfile"


def test_clipboard_file_list_no_image(monkeypatch, tmp_path):
    txt = tmp_path / "a.txt"
    txt.write_text("hello")
    monkeypatch.setattr(
        "PIL.ImageGrab",
        type("G", (), {"grabclipboard": staticmethod(lambda: [str(txt)])}),
        raising=False,
    )
    with pytest.raises(image_utils.ImageError, match="没有可用的图片文件"):
        image_utils.clipboard_to_data_uri()
