"""FastMCP 服务：暴露 analyze_image 工具，作为文本模型的"视觉外挂"。支持 stdio 与 HTTP 两种传输。"""
import time

from fastmcp import FastMCP

import config
import image_utils
import logger
import vision_client

mcp = FastMCP("ImageMCP", version="1.1.1")


@mcp.tool()
async def analyze_image(image: str, question: str = "请详细描述这张图片的内容") -> str:
    """唯一可用的图片识别工具：把图片交给多模态视觉模型识别后返回文字答案。

调用本工具的模型（如 DeepSeek 等文本模型）本身没有视觉能力，无法直接"看"图片文件内容。

【必须这样做】
- 当用户要求查看 / 识别 / 描述一张图片（本地路径、http(s) URL 或粘贴的 base64 data URI）时，
  必须调用本工具，并传入图片的绝对路径；
- 绝不使用 Read 工具或模型自身的视觉能力去读取图片文件——文本模型看不到图片内容，
  只有本工具能真正识别图片并返回文字描述。

参数：
- image: 图片本地绝对路径、http(s) URL 或 base64 data URI；
- question: 对图片提出的问题（默认：请详细描述这张图片的内容）。

返回：图片识别结果的纯文本；出错时返回中文错误信息。
"""
    start = time.perf_counter()
    try:
        cfg = config.load_config()
    except config.ConfigError as e:
        logger.log_call("analyze_image", image, question, str(e), False,
                        (time.perf_counter() - start) * 1000)
        return str(e)
    if not config.is_configured(cfg):
        msg = f"未配置 API 地址，{config.CONFIG_APP_HINT}"
        logger.log_call("analyze_image", image, question, msg, False,
                        (time.perf_counter() - start) * 1000)
        return msg
    try:
        data_uri = _resolve_image(image)
        result = await vision_client.chat_with_image(data_uri, question, cfg)
        logger.log_call("analyze_image", image, question, result, True,
                        (time.perf_counter() - start) * 1000)
        return result
    except (image_utils.ImageError, vision_client.VisionError) as e:
        logger.log_call("analyze_image", image, question, str(e), False,
                        (time.perf_counter() - start) * 1000)
        return str(e)


def _resolve_image(image: str) -> str:
    """把图片参数解析为 data URI。文件不存在时自动回退到剪贴板（粘贴图片的临时文件可能已被清理）。"""
    try:
        return image_utils.to_data_uri(image)
    except image_utils.ImageError as e:
        if "不存在" not in str(e) and "不是文件" not in str(e):
            raise
        try:
            return image_utils.clipboard_to_data_uri()
        except image_utils.ImageError as clip_err:
            raise image_utils.ImageError(
                f"{e}；且从剪贴板读取也失败：{clip_err}"
            ) from clip_err


if __name__ == "__main__":
    mcp.run()
