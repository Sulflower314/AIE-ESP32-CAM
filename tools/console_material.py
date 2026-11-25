"""Native Qt painting for the StyleKit neumorphism surfaces."""

from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPen

BASE = "#e0e5ec"
SHADOW = "#b8bcc2"
HIGHLIGHT = "#ffffff"
TEXT = "#3d4451"
BLURPLE = "#6d5dfc"
CORAL = "#ff6b6b"
MINT = "#4ecdc4"


@lru_cache(maxsize=72)
def material_image(width, height, radius, margin, inset, depth, focused):
    scale = 3
    mask = Image.new("L", (width * scale, height * scale))
    ImageDraw.Draw(mask).rounded_rectangle(
        (margin * scale, margin * scale, (width - margin) * scale - 1, (height - margin) * scale - 1),
        radius=radius * scale, fill=255,
    )
    mask = mask.resize((width, height), Image.Resampling.LANCZOS)
    if depth == 0:
        base = Image.new("RGBA", mask.size, BASE)
        base.putalpha(mask)
        return qt_image(base)

    padding = 3 * depth + 1
    padded = Image.new("L", (width + 2 * padding, height + 2 * padding))
    padded.paste(mask, (padding, padding))
    softened = padded.filter(ImageFilter.GaussianBlur(max(2, depth)))
    fade = falloff(width, height, margin) if not inset and margin else None
    image = Image.new("RGBA", mask.size)
    base = Image.new("RGBA", mask.size, BASE)
    base.putalpha(mask)
    if inset:
        image.alpha_composite(base)
    for color, offset, opacity in (
        (BLURPLE if focused and inset else SHADOW, depth, 0.30 if focused and inset else 1.0),
        (HIGHLIGHT, -depth, 1.0),
    ):
        start = padding - offset
        shade = softened.crop((start, start, start + width, start + height))
        if inset:
            shade = ImageChops.multiply(mask, ImageChops.invert(shade))
        elif fade is not None:
            shade = ImageChops.multiply(shade, fade)
        if opacity < 1:
            shade = shade.point(lambda value: round(value * opacity))
        layer = Image.new("RGBA", mask.size, color)
        layer.putalpha(shade)
        image.alpha_composite(layer)
    if not inset:
        image.alpha_composite(base)
    return qt_image(image)


def falloff(width, height, margin):
    def ramp(length):
        return [round(255 * min(index, length - 1 - index, margin) / margin) for index in range(length)]

    columns = Image.new("L", (width, 1))
    columns.putdata(ramp(width))
    rows = Image.new("L", (1, height))
    rows.putdata(ramp(height))
    return ImageChops.multiply(columns.resize((width, height)), rows.resize((width, height)))


def qt_image(image):
    return QImage(image.tobytes(), image.width, image.height, QImage.Format.Format_RGBA8888).copy()


def paint_material(painter, rect, *, radius, margin, inset=False, depth=8, focused=False):
    width, height = rect.width(), rect.height()
    if width <= margin * 2 or height <= margin * 2:
        return
    # Stretch the center of large surfaces while keeping the corners at their natural size.
    edge = radius + margin + 2 * depth
    source_w, source_h = min(width, 2 * edge + 1), min(height, 2 * edge + 1)
    image = material_image(source_w, source_h, radius, margin, inset, depth, focused)
    if (width, height) == (source_w, source_h):
        painter.drawImage(rect.topLeft(), image)
        return
    source_x, dest_x = slice_edges(source_w, width, edge)
    source_y, dest_y = slice_edges(source_h, height, edge)
    for sx, sw, dx, dw in zip(source_x, source_x[1:], dest_x, dest_x[1:]):
        for sy, sh, dy, dh in zip(source_y, source_y[1:], dest_y, dest_y[1:]):
            source = QRectF(sx, sy, sw - sx, sh - sy)
            target = QRectF(rect.x() + dx, rect.y() + dy, dw - dx, dh - dy)
            painter.drawImage(target, image, source)


def slice_edges(source, target, edge):
    if source == target:
        return (0, source), (0, target)
    return (0, edge, source - edge, source), (0, edge, target - edge, target)


def paint_focus(painter, rect):
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(BLURPLE), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    center = rect.center().x()
    baseline = rect.bottom() - 7
    painter.drawLine(center - 10, baseline, center + 10, baseline)
