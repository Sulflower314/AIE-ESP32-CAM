"""Shared desktop styling and the native camera canvas."""

import ctypes
import math
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from . import console_language as i18n
from .console_language import bind, msg, tr
from .console_material import BASE, BLURPLE, CORAL, MINT, TEXT, paint_focus, paint_material

STYLE = """
QWidget { color: @text; font-family: @families; font-size: @body_size; }
QMainWindow, QDialog, QMenu, QScrollArea, QStackedWidget, QWidget[role="workspace"] { background: @base; }
QLabel[role="title"] { font-size: 28px; font-weight: 500; }
QLabel[role="brand"], QLabel[role="heading"] { font-size: 20px; font-weight: 500; }
QLabel[role="result"] { font-size: 28px; font-weight: 500; }
QLabel[role="section"] { color: #4f5d70; font-weight: 500; }
QLabel[role="power"] { color: #546079; font-size: 25px; font-weight: 500; }
QLabel[tone="active"] { color: #5542cf; }
QLabel[role="muted"] { color: #495568; }
QLabel[tone="good"] { color: #19685f; }
QLabel[tone="bad"] { color: #923742; }
QLabel[tone="wait"] { color: #6b5429; }
QLabel[role="logo"] { color: #4937b1; font-size: 12px; font-weight: 500; }
QPushButton, QLineEdit {
    min-height: 34px; margin: 5px; padding: 0 12px; background: transparent; border: none;
}
QPushButton { font-weight: 500; }
QPushButton[role="primary"], QPushButton[role="danger"] { padding-left: 22px; padding-right: 15px; }
QPushButton[role="primary"], QPushButton[role="nav"]:checked { color: #4937b1; }
QPushButton[role="nav"] { color: #495568; }
QPushButton[role="danger"] { color: #923742; }
QPushButton:disabled, QLineEdit:disabled, QCheckBox:disabled { color: #666f7d; }
QLineEdit { selection-background-color: #4937b1; selection-color: #ffffff; placeholder-text-color: #505c6f; }
QMenu { border: none; padding: 8px; }
QMenu::item { padding: 8px 16px; border-radius: 8px; }
QMenu::item:selected { color: #4937b1; }
QCheckBox { spacing: 8px; min-height: 40px; }
QPlainTextEdit {
    background: @base; color: @text; border: none; padding: 8px;
}
QPlainTextEdit:focus, QTableWidget:focus, QListWidget:focus { border: 1px solid @purple; border-radius: 8px; }
QTableWidget { background: @base; border: none; }
QTableWidget::item { padding: 8px; }
QTableWidget::item:selected { background: @base; color: #4937b1; font-weight: 500; }
QHeaderView::section { background: @base; color: #565f6e; padding: 8px; border: none; font-weight: 500; }
QListWidget { border: none; background: transparent; }
QListWidget::item { padding: 8px 0; }
QListWidget::item:selected { background: @base; color: #4937b1; font-weight: 500; }
QScrollBar:vertical { background: @base; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: #687486; border-radius: 4px; min-height: 32px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
""".replace("@base", BASE).replace("@text", TEXT).replace("@purple", BLURPLE)


def system_animations():
    # SPI_GETCLIENTAREAANIMATION reports the Windows visual effects setting.
    enabled = ctypes.c_int()
    user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
    return bool(user32 and user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0) and enabled.value)


def load_console_fonts():
    directory = Path(__file__).resolve().parents[1] / "shared" / "fonts" / "975yuan"
    for weight in (400, 500):
        path = directory / f"LXGW975YuanSC-{weight}W.ttf"
        if QFontDatabase.addApplicationFont(str(path)) < 0:
            raise RuntimeError(f"无法加载界面字体：{path.name}")


def console_font():
    font = QFont()
    font.setFamilies(["Segoe UI", "LXGW 975 Yuan SC"] if i18n.language == "en" else
                     ["LXGW 975 Yuan SC", "Microsoft YaHei UI", "Segoe UI"])
    font.setPixelSize(16)
    font.setStyleStrategy(QFont.StyleStrategy.NoSubpixelAntialias)
    font.setHintingPreference(QFont.HintingPreference.PreferFullHinting)
    return font


def apply_console_style(app):
    font = console_font()
    app.setFont(font)
    families = ", ".join(f'"{name}"' for name in font.families())
    app.setStyleSheet(STYLE.replace("@families", families).replace("@body_size", f"{font.pixelSize()}px"))


class KeyboardFocus:
    keyboard_focus = False

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                                                 Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)
        self.update()

    def mousePressEvent(self, event):
        self.keyboard_focus = False
        super().mousePressEvent(event)
        self.update()


class MaterialButton(KeyboardFocus, QPushButton):
    def __init__(self, text):
        super().__init__()
        bind(self, text)
        self.depth = 8
        self.hover = QVariantAnimation(self)
        self.hover.setDuration(200)
        self.hover.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hover.valueChanged.connect(self.set_depth)

    def set_depth(self, value):
        self.depth = value
        self.update()

    def animate_depth(self, value):
        self.hover.stop()
        if system_animations():
            self.hover.setStartValue(self.depth)
            self.hover.setEndValue(value)
            self.hover.start()
        else:
            self.set_depth(value)

    def enterEvent(self, event):
        super().enterEvent(event)
        self.animate_depth(4)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.animate_depth(8)

    def paintEvent(self, event):
        role = self.property("role")
        with QPainter(self) as painter:
            inset = self.isDown() or self.isChecked()
            depth = 4 if inset else self.depth
            if not self.isEnabled():
                depth = 2
            elif role == "nav" and not inset and not self.underMouse():
                depth = 0
            if not self.property("segment"):
                paint_material(painter, self.rect(), radius=16, margin=6, inset=inset, depth=depth)
            if self.isEnabled() and role in ("primary", "danger"):
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(BLURPLE if role == "primary" else CORAL))
                painter.drawEllipse(QPointF(18, self.height() / 2), 3, 3)
            if self.hasFocus() and self.keyboard_focus:
                paint_focus(painter, self.rect())
        super().paintEvent(event)


class ChoiceButton(MaterialButton):
    def __init__(self, text):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def initStyleOption(self, option):
        super().initStyleOption(option)
        option.text = self.fontMetrics().elidedText(option.text, Qt.TextElideMode.ElideRight,
                                                     max(0, self.width() - 38))


class LineEdit(KeyboardFocus, QLineEdit):
    def paintEvent(self, event):
        with QPainter(self) as painter:
            paint_material(painter, self.rect(), radius=16, margin=5, inset=True,
                           depth=6 if self.isEnabled() else 2, focused=False)
            if self.hasFocus() and self.keyboard_focus:
                paint_focus(painter, self.rect())
        super().paintEvent(event)


class Toggle(KeyboardFocus, QCheckBox):
    def __init__(self, text, *, master=False):
        super().__init__()
        bind(self, text)
        self.master = master
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if master:
            self.setFixedSize(178, 96)
        self.position = 0.0
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(280)
        self.slide.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.slide.valueChanged.connect(self.set_position)
        self.toggled.connect(self.move_knob)

    def set_position(self, value):
        self.position = value
        self.update()

    def move_knob(self, checked):
        target = float(checked)
        self.slide.stop()
        if system_animations() and self.isVisible():
            self.slide.setStartValue(self.position)
            self.slide.setEndValue(target)
            self.slide.start()
        else:
            self.set_position(target)

    def hitButton(self, point):
        return self.rect().contains(point)

    def sizeHint(self):
        if self.master:
            return QSize(178, 96)
        return QSize(76 + self.fontMetrics().horizontalAdvance(self.text()), 46)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, event):
        painter = QPainter(self)
        width, height = (158, 78) if self.master else (66, 36)
        track = QRect(10 if self.master else 2, (self.height() - height) // 2, width, height)
        paint_material(painter, track, radius=height // 2, margin=0, inset=True, depth=10 if self.master else 6)
        knob_size = height - 4
        knob = QRect(track.x() + 2 + round(self.position * (width - height)), track.y() + 2,
                     knob_size, knob_size)
        paint_material(painter, knob, radius=knob_size // 2, margin=9 if self.master else 4,
                       depth=7 if self.master else 4)
        color = "#5542cf" if self.isChecked() else "#4f5d70"
        painter.setPen(QColor(color if self.isEnabled() else "#666f7d"))
        if self.master:
            font = console_font()
            font.setWeight(QFont.Weight.Medium)
            painter.setFont(font)
            painter.drawText(knob, Qt.AlignmentFlag.AlignCenter, "ON" if self.isChecked() else "OFF")
        else:
            painter.drawText(self.rect().adjusted(76, 0, 0, 0),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.hasFocus() and self.keyboard_focus:
            paint_focus(painter, self.rect())


class ProgressBar(QProgressBar):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(16)

    def paintEvent(self, event):
        painter = QPainter(self)
        paint_material(painter, self.rect(), radius=8, margin=0, inset=True, depth=3)
        span = self.maximum() - self.minimum()
        fraction = (self.value() - self.minimum()) / span if span else 0
        if fraction > 0:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(MINT if fraction >= 1 else BLURPLE))
            painter.drawRoundedRect(QRectF(4, 4, (self.width() - 8) * fraction, 8), 4, 4)


class Segments(QWidget):
    changed = Signal(int)

    def __init__(self, names, index=0, *, sliding=False):
        super().__init__()
        self.position = float(index)
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(150)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self.set_position)
        self.sliding = sliding
        self.group = QButtonGroup(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 3, 6, 3)
        row.setSpacing(0)
        for i, name in enumerate(names):
            item = MaterialButton(name)
            item.setProperty("role", "nav")
            item.setProperty("segment", True)
            item.setCheckable(True)
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(item, i)
            row.addWidget(item, 1)
        self.group.button(index).setChecked(True)
        self.group.idToggled.connect(self.item_toggled)
        self.group.idClicked.connect(self.changed)

    def select(self, index):
        self.group.button(index).setChecked(True)

    def item_toggled(self, index, checked):
        if not checked:
            return
        self.motion.stop()
        if self.sliding and self.isVisible() and system_animations():
            self.motion.setStartValue(self.position)
            self.motion.setEndValue(float(index))
            self.motion.start()
        else:
            self.set_position(float(index))

    def set_position(self, position):
        self.position = position
        self.update()

    def paintEvent(self, event):
        with QPainter(self) as painter:
            first = int(self.position)
            fraction = self.position - first
            left = self.group.button(first).geometry()
            right = self.group.button(min(first + 1, len(self.group.buttons()) - 1)).geometry()
            selection = QRect(round(left.x() + fraction * (right.x() - left.x())), left.y(),
                              round(left.width() + fraction * (right.width() - left.width())), left.height())
            paint_material(painter, selection, radius=15, margin=4, inset=True, depth=4)


class InlineChoices(QWidget):
    """Present device or profile choices within the form, preserving the selected value."""
    changed = Signal()

    def __init__(self, empty, prompt):
        super().__init__()
        self.empty, self.prompt = empty, prompt
        self.value = None
        self.options = []
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(1)
        self.display = label()
        self.display.setWordWrap(True)
        self.layout_box.addWidget(self.display)
        self.trigger = ChoiceButton(prompt)
        self.trigger.clicked.connect(self.expand)
        self.layout_box.addWidget(self.trigger)
        self.items = QWidget()
        self.rows = QVBoxLayout(self.items)
        self.rows.setContentsMargins(8, 0, 0, 0)
        self.rows.setSpacing(0)
        self.layout_box.addWidget(self.items)
        self.refresh()

    def replace_options(self, options, selected):
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.options = options
        for name, value in options:
            title = msg("{}", name) if value else name
            item = ChoiceButton(title)
            bind(item, title, "setToolTip")
            item.setProperty("role", "nav")
            item.clicked.connect(lambda _, v=value: self.choose(v))
            item.setCheckable(True)
            self.rows.addWidget(item)
        self.value = selected
        self.refresh()

    def refresh(self):
        chosen = self.prompt if self.options else self.empty
        for index, (name, value) in enumerate(self.options):
            self.rows.itemAt(index).widget().setChecked(value == self.value)
            if value == self.value:
                chosen = msg("{}", name) if value else name
        can_choose = len(self.options) > 1 or (bool(self.options) and self.value is None)
        self.trigger.setVisible(can_choose)
        self.display.setVisible(not can_choose)
        bind(self.display, chosen)
        bind(self.trigger, chosen, "setToolTip")
        bind(self.trigger, msg("{}  ▾", chosen if isinstance(chosen, i18n.Message) else msg(chosen)))
        self.items.hide()

    def expand(self):
        self.items.setVisible(self.items.isHidden())

    def choose(self, value):
        self.value = value
        self.refresh()
        self.trigger.setFocus(Qt.FocusReason.OtherFocusReason)
        self.changed.emit()


def label(text="", role=None):
    widget = QLabel()
    bind(widget, text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    return widget


def note(text=""):
    widget = label(text, "muted")
    widget.setWordWrap(True)
    return widget


def status(widget, text, tone=""):
    bind(widget, text)
    if widget.property("tone") != tone:
        widget.setProperty("tone", tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def button(text, slot, role=None):
    widget = MaterialButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if role:
        widget.setProperty("role", role)
    widget.clicked.connect(slot)
    return widget


class SoftPanel(QFrame):
    def paintEvent(self, event):
        with QPainter(self) as painter:
            paint_material(painter, self.rect(), radius=24, margin=15, depth=9)


def panel(role="surface"):
    widget = SoftPanel() if role == "surface" else QFrame()
    margin = 34 if role == "surface" else 0
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(16)
    return widget, layout


class VideoView(QWidget):
    def __init__(self, empty="摄像头预览"):
        super().__init__()
        self.image = None
        self.box = None
        self.guide = None
        self.overlay = ""
        self.tone = ""
        self.empty = empty
        self.backdrop = None
        self.backdrop_key = None
        self.setMinimumSize(270, 170)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        bind(self, "摄像头实时预览", "setAccessibleName")

    def show_frame(self, image=None, box=None, guide=None, overlay="", tone=""):
        self.image, self.box, self.guide = image, box, guide
        self.overlay, self.tone = overlay, tone
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        ratio = self.devicePixelRatioF()
        key = self.size(), ratio
        if key != self.backdrop_key:
            self.backdrop = QPixmap(self.size() * ratio)
            self.backdrop.setDevicePixelRatio(ratio)
            self.backdrop.fill(Qt.GlobalColor.transparent)
            with QPainter(self.backdrop) as background:
                background.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                paint_material(background, self.rect(), radius=24, margin=0, inset=True)
            self.backdrop_key = key
        painter.drawPixmap(0, 0, self.backdrop)
        if self.image is None:
            cx, cy = self.width() // 2, self.height() // 2 - 16
            # A shutter at rest represents the physical camera before any frame arrives.
            size = min(128, self.height() - 70)
            for diameter, inset, margin, depth in ((size, False, 12, 8), (int(size*.62), True, 0, 5)):
                ring = QRect(cx-diameter//2, cy-diameter//2, diameter, diameter)
                paint_material(painter, ring, radius=diameter//2, margin=margin, inset=inset, depth=depth)
            painter.setPen(QPen(QColor("#8f9bb0"), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for blade in range(6):
                angle = math.tau * blade / 6
                next_angle = angle + math.tau / 6
                inside = QPointF(cx + size * .10 * math.cos(angle), cy + size * .10 * math.sin(angle))
                tip = QPointF(cx + size * .10 * math.cos(next_angle), cy + size * .10 * math.sin(next_angle))
                painter.drawLine(inside, tip + (tip - inside) * 1.65)
            area = QRect(12, cy + size//2 + 4, self.width()-24, 30)
            painter.setPen(QColor("#565f6e"))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             tr(self.overlay or self.empty))
            return

        scale = min((self.width() - 16) / self.image.width(), (self.height() - 16) / self.image.height())
        width, height = self.image.width() * scale, self.image.height() * scale
        target = QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)
        boundary = QPainterPath()
        boundary.addRoundedRect(target, 16, 16)
        painter.save()
        painter.setClipPath(boundary)
        painter.drawImage(target, self.image)
        if self.guide:
            left, top, right, bottom = self.guide
            painter.setPen(QPen(QColor(BLURPLE), 2))
            painter.drawRoundedRect(QRectF(target.x() + left * width, target.y() + top * height,
                                          (right - left) * width, (bottom - top) * height), 5, 5)
        if self.box:
            x, y, box_width, box_height = self.box
            color = {"good": MINT, "bad": CORAL}.get(self.tone, BLURPLE)
            painter.setPen(QPen(QColor(color), 2.3))
            painter.drawRoundedRect(QRectF(target.x() + x * scale, target.y() + y * scale,
                                          box_width * scale, box_height * scale), 4, 4)
        painter.restore()
        if self.overlay:
            painter.setFont(console_font())
            box_width = min(self.width() - 24, painter.fontMetrics().horizontalAdvance(tr(self.overlay)) + 24)
            badge = QRectF(12, 12, box_width, 29)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(BASE))
            painter.drawRoundedRect(badge, 16, 16)
            painter.setPen(QColor(TEXT))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, tr(self.overlay))
