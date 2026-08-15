"""OpenAI 兼容多模态 API 请求封装（当前对接小米 MiMo）。"""
import asyncio
import datetime
import json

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


def _truncate_raw(data: dict) -> str:
    """把响应数据压缩为最多 300 字符的紧凑 JSON 片段，便于在错误信息中诊断。"""
    try:
        raw = json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError):
        raw = str(data)
    return raw[:300]


def _extract_content(data: dict, model: str) -> str:
    """从 OpenAI 兼容响应中提取文本内容。失败抛 VisionError（附带模型名便于定位）。"""
    # 1. API 明确返回 error 字段
    err = data.get("error")
    if err is not None:
        if isinstance(err, dict):
            err_msg = err.get("message") or err.get("type") or str(err)
        else:
            err_msg = str(err)
        raise VisionError(
            f"多模态 API 返回错误（模型 {model}）：{err_msg}。"
            "请检查模型 ID 是否正确，详情见 imagemcp.log"
        )

    # 2. choices 缺失或为空
    try:
        choices = data["choices"]
    except (KeyError, TypeError):
        choices = None
    if not choices:
        raise VisionError(
            f"多模态 API 返回格式异常：响应中没有 choices（模型 {model}）。"
            "请检查模型 ID 是否正确，详情见 imagemcp.log"
        )

    # 3. 取第一条 message
    try:
        message = choices[0]["message"]
    except (KeyError, IndexError, TypeError):
        raise VisionError(
            f"多模态 API 返回格式异常：响应中没有 message（模型 {model}）。"
            "请检查模型 ID 是否正确，详情见 imagemcp.log"
        )

    content = message.get("content")

    # 4. OpenAI 视觉风格：content 是多个 part 的列表，拼接所有 text part
    if isinstance(content, list):
        parts = [
            part["text"]
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        content = "".join(parts)

    # 5. 内容为空：给出模型名 + 截断的原始响应 + 排查提示
    if not content or not str(content).strip():
        raw = _truncate_raw(data)
        raise VisionError(
            f"多模态 API 返回内容为空（模型 {model}）。原始响应：{raw}。"
            "请检查模型 ID 是否正确，详情见 imagemcp.log"
        )

    return str(content).strip()


def _swap_max_tokens(payload: dict) -> dict:
    """把 max_completion_tokens 换成 max_tokens（部分 OpenAI 兼容 API 不接受前者）。"""
    new_payload = dict(payload)
    tokens = new_payload.pop("max_completion_tokens", None)
    if tokens is not None:
        new_payload["max_tokens"] = tokens
    return new_payload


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
    return _extract_content(data, cfg["model"])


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
            # 自动降级：部分 OpenAI 兼容 API（如 MiMo）拒绝 max_completion_tokens，
            # 返回 HTTP 400 并提示改用 max_tokens；此时换参重试一次。
            if resp.status_code == 400 and (
                "max_completion_tokens" in resp.text or "max_tokens" in resp.text
            ):
                resp = await client.post(
                    url, headers=headers, json=_swap_max_tokens(payload)
                )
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
