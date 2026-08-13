"""生成 ImageMCP 托盘图标与 .ico 图标文件（程序内生成，无需外部图片文件）。"""
from PIL import Image, ImageDraw


def create_icon(size: int = 64) -> Image.Image:
    """画一个蓝色圆底 + 白色眼睛/镜头样式的图标。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 蓝色圆角底
    r = size // 4
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=r, fill=(47, 107, 255, 255))
    # 白色镜头外圈
    cx, cy = size // 2, size // 2
    d.ellipse((size * 0.18, size * 0.18, size * 0.82, size * 0.82), fill=(255, 255, 255, 255))
    # 蓝色瞳孔
    d.ellipse((size * 0.32, size * 0.32, size * 0.68, size * 0.68), fill=(47, 107, 255, 255))
    # 高光点
    d.ellipse((size * 0.42, size * 0.40, size * 0.50, size * 0.48), fill=(255, 255, 255, 255))
    return img


def create_ico(path: str, sizes=(16, 24, 32, 48, 64, 128, 256)) -> str:
    """生成多尺寸 .ico 文件（用于 PyInstaller --icon 与窗口/任务栏图标）。"""
    img = create_icon(256).resize((256, 256), Image.LANCZOS)
    img.save(path, format="ICO", sizes=[(s, s) for s in sizes])
    return path
