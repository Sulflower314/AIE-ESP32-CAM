"""Render the optional registered name for the two-page OLED display."""

from functools import cache, lru_cache

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    ImageFont = None


# Mirrors OLED_NAME_BYTES in the firmware OLED driver.
NAME_WIDTH = 68
NAME_HEIGHT = 16


@cache
def display_font(size):
    if ImageFont is None:
        print("OLED names need Pillow. Install it with: python -m pip install Pillow", flush=True)
        return None
    for filename in ("NotoSansSC-VF.ttf", "msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc"):
        try:
            font = ImageFont.truetype(filename, size)
        except OSError:
            continue
        return font
    print("OLED names need a CJK font. Install Noto Sans SC or Microsoft YaHei.", flush=True)
    return None


@lru_cache(maxsize=32)
def name_bitmap(name):
    label = " ".join(name.split())
    if not label:
        return b""

    for size in range(NAME_HEIGHT, 11, -1):
        font = display_font(size)
        if font is None:
            return b""
        left, top, right, bottom = font.getbbox(label, anchor="lt")
        if right - left <= NAME_WIDTH and bottom - top <= NAME_HEIGHT:
            break
    else:
        # Long names use an ellipsis at the smallest readable size.
        prefix = label[:NAME_WIDTH]
        while prefix:
            label = prefix + "…"
            left, top, right, bottom = font.getbbox(label, anchor="lt")
            if right - left <= NAME_WIDTH and bottom - top <= NAME_HEIGHT:
                break
            prefix = prefix[:-1]
        if not prefix:
            return b""

    image = Image.new("L", (NAME_WIDTH, NAME_HEIGHT))
    ImageDraw.Draw(image).text((-left, (NAME_HEIGHT - (bottom - top)) // 2 - top),
                              label, font=font, fill=255, anchor="lt")
    pixels = image.load()
    return bytes(
        sum(1 << bit for bit in range(8) if pixels[x, page * 8 + bit] >= 120)
        for page in range(2)
        for x in range(NAME_WIDTH)
    )


