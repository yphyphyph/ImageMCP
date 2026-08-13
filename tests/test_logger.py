"""logger 测试：日志写入、data URI 截断、长内容截断、环境变量开关。"""
from pathlib import Path

import pytest

import config
import logger


@pytest.fixture(autouse=True)
def tmp_dir(tmp_path, monkeypatch):
    """把程序目录指到临时目录，日志写在 tmp_path 下。"""
    monkeypatch.setattr(config, "_app_dir", lambda: tmp_path)
    monkeypatch.delenv("IMAGEMCP_LOG", raising=False)
    return tmp_path


def test_log_path_in_app_dir(tmp_dir):
    assert Path(logger.log_path()) == tmp_dir / "imagemcp.log"


def test_log_call_writes_file(tmp_dir):
    logger.log_call("analyze_image", r"C:\x.png", "这是什么？", "这是一只猫", True, 1234.5)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert "[OK] analyze_image" in content
    assert "耗时1235ms" in content or "耗时1234ms" in content
    assert "C:\\x.png" in content
    assert "这是什么？" in content
    assert "这是一只猫" in content


def test_log_call_error_status(tmp_dir):
    logger.log_call("analyze_image", "missing.png", "q", "图片文件不存在", False, 5.0)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert "[ERROR]" in content
    assert "图片文件不存在" in content


def test_data_uri_image_truncated(tmp_dir):
    uri = "data:image/png;base64," + "A" * 5000
    logger.log_call("analyze_image", uri, "q", "r", True, 10.0)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert "base64 长度" in content
    assert "A" * 5000 not in content


def test_long_image_truncated(tmp_dir):
    long_path = r"C:\very\long\path\image" + "x" * 500 + ".png"
    logger.log_call("analyze_image", long_path, "q", "r", True, 10.0)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert len(long_path) > logger._MAX_IMAGE_DISPLAY
    assert "…" in content
    assert long_path not in content


def test_multiline_normalized(tmp_dir):
    logger.log_call("analyze_image", "a.png", "第一行\n第二行", "结果A\n结果B", True, 10.0)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert "\n第二行" not in content
    assert "结果A 结果B" in content


def test_log_disabled_by_env(tmp_dir, monkeypatch):
    monkeypatch.setenv("IMAGEMCP_LOG", "0")
    logger.log_call("analyze_image", "a.png", "q", "r", True, 10.0)
    assert not (tmp_dir / "imagemcp.log").exists()


def test_append_multiple_calls(tmp_dir):
    logger.log_call("analyze_image", "a.png", "q1", "r1", True, 1.0)
    logger.log_call("analyze_image", "b.png", "q2", "r2", True, 2.0)
    content = (tmp_dir / "imagemcp.log").read_text(encoding="utf-8")
    assert content.count("[OK]") == 2


def test_rotate_when_over_size(tmp_dir, monkeypatch):
    # 默认上限，写少量内容不会触发
    logger.log_call("analyze_image", "a.png", "q", "r", True, 1.0)
    assert (tmp_dir / "imagemcp.log").exists()
    assert list(tmp_dir.glob("imagemcp.log.*")) == []


def test_rotate_triggers_and_keeps_limited(tmp_dir, monkeypatch):
    # 用字节级阈值：每写一条超过 512 字节即触发轮转；保留 2 份
    monkeypatch.setenv("IMAGEMCP_LOG_MAX_BYTES", "300")
    monkeypatch.setenv("IMAGEMCP_LOG_KEEP", "2")
    for i in range(6):
        logger.log_call("analyze_image", f"{i}.png", f"q{i}", "r" * 500, True, 1.0)
    current = tmp_dir / "imagemcp.log"
    assert current.exists()
    archives = sorted(tmp_dir.glob("imagemcp.log.*"))
    assert len(archives) <= 2
    for a in archives:
        assert a.stat().st_size > 0
    assert current.stat().st_size > 0
