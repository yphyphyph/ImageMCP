"""vision_client 测试：api_base 归一化、payload 组装、双认证头、错误映射。"""
import httpx
import pytest

import vision_client


def _patch_post(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, timeout=60)
    monkeypatch.setattr(vision_client.httpx, "AsyncClient", lambda *a, **k: client)


# ---------- normalize_api_base ----------

def test_normalize_base_with_v1():
    assert (
        vision_client.normalize_api_base("https://api.xiaomimimo.com/v1/")
        == "https://api.xiaomimimo.com/v1/chat/completions"
    )


def test_normalize_base_without_v1():
    assert (
        vision_client.normalize_api_base("https://example.com")
        == "https://example.com/v1/chat/completions"
    )


def test_normalize_base_already_has_chat_completions():
    assert (
        vision_client.normalize_api_base("https://example.com/v1/chat/completions")
        == "https://example.com/v1/chat/completions"
    )


# ---------- chat_with_image ----------

CFG = {
    "api_base": "https://api.xiaomimimo.com/v1",
    "api_key": "sk-test-123",
    "model": "mimo-v2.5",
}


def test_chat_with_image_payload_and_headers(monkeypatch):
    captured = {}

    def handler(request):
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = request.read().decode()
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "这是一只猫"}}],
            },
        )

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "这是什么？", CFG)

    result = vision_client.asyncio.run(run())

    assert result == "这是一只猫"
    assert captured["url"] == "https://api.xiaomimimo.com/v1/chat/completions"
    assert captured["headers"]["authorization"] == "Bearer sk-test-123"
    assert captured["headers"]["api-key"] == "sk-test-123"

    import json

    body = json.loads(captured["body"])
    assert body["model"] == "mimo-v2.5"
    assert body["max_completion_tokens"] == 1024
    sys_msg = body["messages"][0]["content"]
    assert "You are MiMo" in sys_msg
    assert "Today is date:" in sys_msg
    assert "December 2024" in sys_msg
    user = body["messages"][1]["content"]
    assert user[0] == {"type": "text", "text": "这是什么？"}
    assert user[1]["type"] == "image_url"
    assert user[1]["image_url"]["url"] == "data:image/png;base64,AAA"


def test_chat_with_image_401(monkeypatch):
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="密钥无效"):
        vision_client.asyncio.run(run())


def test_chat_with_image_429(monkeypatch):
    def handler(request):
        return httpx.Response(429, json={"error": {"message": "rate limit"}})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="请求频率超限"):
        vision_client.asyncio.run(run())


def test_chat_with_image_500(monkeypatch):
    def handler(request):
        return httpx.Response(500, text="server error")

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="请求失败"):
        vision_client.asyncio.run(run())


def test_chat_with_image_timeout(monkeypatch):
    def handler(request):
        raise httpx.TimeoutException("slow", request=request)

    transport = httpx.MockTransport(handler)
    client = httpx.AsyncClient(transport=transport, timeout=60)
    monkeypatch.setattr(vision_client.httpx, "AsyncClient", lambda *a, **k: client)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="无法连接"):
        vision_client.asyncio.run(run())


def test_chat_with_image_malformed_response(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"unexpected": True})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="返回格式异常"):
        vision_client.asyncio.run(run())


# ---------- _extract_content：诊断化错误与多格式 content ----------

def test_chat_with_image_error_field(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"error": {"message": "model not found"}})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError) as exc:
        vision_client.asyncio.run(run())
    assert "model not found" in str(exc.value)
    assert "mimo-v2.5" in str(exc.value)


def test_chat_with_image_error_field_str(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"error": "bad model"})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError) as exc:
        vision_client.asyncio.run(run())
    assert "bad model" in str(exc.value)
    assert "mimo-v2.5" in str(exc.value)


def test_chat_with_image_empty_choices(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"choices": []})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError) as exc:
        vision_client.asyncio.run(run())
    assert "mimo-v2.5" in str(exc.value)
    assert "imagemcp.log" in str(exc.value)


def test_chat_with_image_content_parts(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={
            "choices": [{"message": {"content": [
                {"type": "text", "text": "第一段 "},
                {"type": "text", "text": "第二段"},
            ]}}],
        })

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    result = vision_client.asyncio.run(run())
    assert result == "第一段 第二段"


def test_chat_with_image_empty_content(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError) as exc:
        vision_client.asyncio.run(run())
    assert "为空" in str(exc.value)
    assert "mimo-v2.5" in str(exc.value)


# ---------- HTTP 400 max_completion_tokens / max_tokens 自动降级 ----------

def test_chat_with_image_400_retry_max_tokens(monkeypatch):
    captured = {"count": 0}

    def handler(request):
        body = request.read().decode()
        captured["count"] += 1
        if captured["count"] == 1:
            return httpx.Response(
                400,
                text='{"error": {"message": "max_completion_tokens is not supported, use max_tokens"}}',
            )
        captured["retry_body"] = body
        return httpx.Response(200, json={"choices": [{"message": {"content": "成功"}}]})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    result = vision_client.asyncio.run(run())

    assert result == "成功"
    assert captured["count"] == 2
    import json

    retry = json.loads(captured["retry_body"])
    assert "max_tokens" in retry
    assert "max_completion_tokens" not in retry


def test_chat_with_image_400_no_keyword_no_retry(monkeypatch):
    captured = {"count": 0}

    def handler(request):
        captured["count"] += 1
        return httpx.Response(400, text="bad request body")

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.chat_with_image("data:image/png;base64,AAA", "q", CFG)

    with pytest.raises(vision_client.VisionError, match="请求失败"):
        vision_client.asyncio.run(run())
    assert captured["count"] == 1


def test_test_connection_400_retry_max_tokens(monkeypatch):
    captured = {"count": 0}

    def handler(request):
        body = request.read().decode()
        captured["count"] += 1
        if captured["count"] == 1:
            return httpx.Response(
                400,
                text='{"error": {"message": "max_completion_tokens not supported"}}',
            )
        captured["retry_body"] = body
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.test_connection(CFG)

    result = vision_client.asyncio.run(run())

    assert result == "连接成功"
    assert captured["count"] == 2
    import json

    retry = json.loads(captured["retry_body"])
    assert "max_tokens" in retry
    assert "max_completion_tokens" not in retry


# ---------- test_connection ----------

def test_test_connection_success(monkeypatch):
    captured = {}

    def handler(request):
        captured["body"] = request.read().decode()
        return httpx.Response(200, json={"choices": [{"message": {"content": "hi"}}]})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.test_connection(CFG)

    result = vision_client.asyncio.run(run())
    assert result == "连接成功"

    import json

    body = json.loads(captured["body"])
    assert body["messages"] == [{"role": "user", "content": "hi"}]


def test_test_connection_failure(monkeypatch):
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "invalid"}})

    _patch_post(monkeypatch, handler)

    async def run():
        return await vision_client.test_connection(CFG)

    with pytest.raises(vision_client.VisionError, match="密钥无效"):
        vision_client.asyncio.run(run())


def test_test_connection_invalid_api_base(monkeypatch):
    bad_cfg = {"api_base": "ftp://x", "api_key": "k", "model": "m"}
    async def run():
        return await vision_client.test_connection(bad_cfg)

    with pytest.raises(vision_client.VisionError, match="http"):
        vision_client.asyncio.run(run())
