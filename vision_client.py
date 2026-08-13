"""OpenAI 兼容多模态 API 请求封装（当前对接小米 MiMo）。"""
import asyncio
import datetime

import httpx

MAX_TOKENS = 1024
_REQUEST_TIMEOUT = 60.0


class VisionError(Exception):
    """中文错误，直接作为工具结果返回给文本模型。"""


def normalize_api_base(api_base: str) -> str:
    """把 api_base 规范化为 `.../v1/chat/completions`。"""
    base = api_base.strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if not base.endswith("/v1"):
        base = base + "/v1"
    return base + "/chat/completions"


def _system_message() -> str:
    today = datetime.date.today().strftime("%A, %B %d, %Y")
    return (
        "You are MiMo, an AI assistant developed by Xiaomi. "
        f"Today is date: {today}. Your knowledge cutoff date is December 2024."
    )


async def chat_with_image(data_uri: str, question: str, cfg: dict) -> str:
    """发送 图片+问题 到多模态 API，返回纯文本回答。失败抛 VisionError。"""
    payload = {
        "model": cfg["model"],
        "max_completion_tokens": MAX_TOKENS,
        "messages": [
            {"role": "system", "content": _system_message()},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            },
        ],
    }
    data = await _post(cfg, payload)
    return _extract_content(data)


async def test_connection(cfg: dict) -> str:
    """发送最小文本请求验证 地址/密钥/模型，成功返回「连接成功」。"""
    payload = {
        "model": cfg["model"],
        "max_completion_tokens": 16,
        "messages": [{"role": "user", "content": "hi"}],
    }
    await _post(cfg, payload)
    return "连接成功"


async def _post(cfg: dict, payload: dict) -> dict:
    api_base = cfg.get("api_base", "")
    if not api_base.startswith(("http://", "https://")):
        raise VisionError("api_base 必须以 http:// 或 https:// 开头")
    url = normalize_api_base(api_base)
    api_key = cfg.get("api_key", "")
    headers = {"Authorization": f"Bearer {api_key}", "api-key": api_key}
    try:
        async with httpx.AsyncClient(timeout=_REQUEST_TIMEOUT) as client:
            resp = await client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException:
        raise VisionError(f"无法连接多模态 API（请求超时），请检查网络或 api_base 地址：{api_base}")
    except httpx.RequestError as e:
        raise VisionError(f"无法连接多模态 API：{e.__class__.__name__}，请检查网络或 api_base 地址：{api_base}")

    if resp.status_code == 401:
        raise VisionError("API 密钥无效（HTTP 401），请打开配置程序 imagemcp.exe 检查 API Key")
    if resp.status_code == 429:
        raise VisionError("请求频率超限（HTTP 429），请稍后重试")
    if resp.status_code >= 400:
        detail = resp.text[:300]
        raise VisionError(f"多模态 API 请求失败（HTTP {resp.status_code}）：{detail}")
    try:
        return resp.json()
    except ValueError:
        raise VisionError(f"多模态 API 返回格式异常（非 JSON）：{resp.text[:300]}")


def _extract_content(data: dict) -> str:
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise VisionError("多模态 API 返回格式异常，请检查 model 名称是否正确")
    if not content or not str(content).strip():
        raise VisionError("多模态 API 返回内容为空，请重试")
    return str(content).strip()
