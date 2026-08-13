"""FastMCP 服务：暴露 analyze_image 工具，作为文本模型的"视觉外挂"。支持 stdio 与 HTTP 两种传输。"""
import time

from fastmcp import FastMCP

import config
import image_utils
import logger
import vision_client

mcp = FastMCP("ImageMCP", version="1.0")


@mcp.tool()
async def analyze_image(image: str, question: str) -> str:
    """使用多模态视觉模型 analyze 图片并回答问题。图片支持本地文件路径、http(s) URL 或 base64 data URI。"""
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
        data_uri = image_utils.to_data_uri(image)
        result = await vision_client.chat_with_image(data_uri, question, cfg)
        logger.log_call("analyze_image", image, question, result, True,
                        (time.perf_counter() - start) * 1000)
        return result
    except (image_utils.ImageError, vision_client.VisionError) as e:
        logger.log_call("analyze_image", image, question, str(e), False,
                        (time.perf_counter() - start) * 1000)
        return str(e)


if __name__ == "__main__":
    mcp.run()
