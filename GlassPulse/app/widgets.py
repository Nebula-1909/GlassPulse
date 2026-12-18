"""Custom Liquid Glass UI widgets: adaptive glow canvas, glass cards, visualizer, and equalizer."""

from __future__ import annotations

import math
import random
from typing import Optional

from PySide6.QtCore import Qt, QTimer, QPointF, QRectF, Signal
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QAudioDevice, QMediaDevices, QVideoFrame, QVideoSink
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.icons import get_icon
from app.theme import DARK_GLASS, GlassTheme



class JumpSlider(QSlider):
    """QSlider that immediately jumps to the clicked position (horizontal or vertical)."""

    clicked_value = Signal(int)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if self.orientation() == Qt.Orientation.Horizontal:
                w = max(1, self.width())
                ratio = max(0.0, min(1.0, pos.x() / w))
                val = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            else:
                h = max(1, self.height())
                ratio = max(0.0, min(1.0, 1.0 - (pos.y() / h)))
                val = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            self.setSliderDown(True)
            self.setValue(val)
            self.clicked_value.emit(val)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.isSliderDown() and (event.buttons() & Qt.MouseButton.LeftButton):
            pos = event.position()
            if self.orientation() == Qt.Orientation.Horizontal:
                w = max(1, self.width())
                ratio = max(0.0, min(1.0, pos.x() / w))
                val = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            else:
                h = max(1, self.height())
                ratio = max(0.0, min(1.0, 1.0 - (pos.y() / h)))
                val = round(self.minimum() + ratio * (self.maximum() - self.minimum()))
            self.setValue(val)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isSliderDown():
            self.setSliderDown(False)
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class LiquidGlassCanvas(QWidget):
    """Frameless outer Liquid Glass surface with adaptive animated ambient glow and specular rim."""

    def __init__(
        self,
        theme: GlassTheme = DARK_GLASS,
        radius: int = 0,
        base_alpha: Optional[int] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.theme = theme
        self.radius = radius
        self.base_alpha = base_alpha
        self._color1 = QColor(90, 145, 255, 105)
        self._color2 = QColor(175, 95, 255, 90)
        self._phase = 0.0
        self._paused = False
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._tick)
        self._anim_timer.start(65)

    def set_ambient_paused(self, paused: bool) -> None:
        self._paused = paused
        if paused:
            self._anim_timer.stop()
        elif not self._anim_timer.isActive():
            self._anim_timer.start(65)

    def set_theme(self, theme: GlassTheme) -> None:
        self.theme = theme
        self.update()

    def set_adaptive_colors(self, c1: QColor, c2: QColor) -> None:
        self._color1 = c1
        self._color2 = c2
        self.update()

    def _tick(self) -> None:
        if self._paused or not self.isVisible():
            return
        self._phase = (self._phase + 0.035) % math.tau
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.radius > 0:
            path = QPainterPath()
            path.addRoundedRect(rect, self.radius, self.radius)
            p.setClipPath(path)

        alpha = self.base_alpha if self.base_alpha is not None else (208 if self.theme.is_dark else 232)

        if self.theme.is_dark:
            p.fillRect(rect, QColor(14, 16, 24, alpha))
        else:
            # Mint-teal diagonal liquid gradient matching reference image
            bg_grad = QLinearGradient(0, 0, rect.width(), rect.height())
            bg_grad.setColorAt(0.0, QColor(110, 206, 195, alpha))
            bg_grad.setColorAt(0.5, QColor(42, 134, 136, alpha))
            bg_grad.setColorAt(1.0, QColor(16, 68, 76, alpha))
            p.fillRect(rect, bg_grad)

        # Animated adaptive ambient orbs
        w, h = rect.width(), rect.height()
        cx1 = w * (0.28 + 0.07 * math.sin(self._phase))
        cy1 = h * (0.30 + 0.05 * math.cos(self._phase * 0.8))
        g1 = QRadialGradient(QPointF(cx1, cy1), max(w, h) * 0.52)
        c1_start = QColor(self._color1)
        c1_start.setAlpha(95 if self.theme.is_dark else 110)
        c1_end = QColor(self._color1)
        c1_end.setAlpha(0)
        g1.setColorAt(0.0, c1_start)
        g1.setColorAt(1.0, c1_end)
        p.fillRect(rect, g1)

        cx2 = w * (0.75 + 0.07 * math.cos(self._phase * 0.9))
        cy2 = h * (0.72 + 0.05 * math.sin(self._phase * 1.1))
        g2 = QRadialGradient(QPointF(cx2, cy2), max(w, h) * 0.48)
        c2_start = QColor(self._color2)
        c2_start.setAlpha(85 if self.theme.is_dark else 95)
        c2_end = QColor(self._color2)
        c2_end.setAlpha(0)
        g2.setColorAt(0.0, c2_start)
        g2.setColorAt(1.0, c2_end)
        p.fillRect(rect, g2)

        # Subtle top-down liquid sheen
        sheen = QLinearGradient(0, 0, 0, h * 0.45)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 24 if self.theme.is_dark else 42))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(rect, sheen)

        # Specular glass rim border
        p.setClipping(False)
        rim_grad = QLinearGradient(0, 0, w, h)
        if self.theme.is_dark:
            rim_grad.setColorAt(0.0, QColor(255, 255, 255, 115))
            rim_grad.setColorAt(0.5, QColor(255, 255, 255, 32))
            rim_grad.setColorAt(1.0, QColor(255, 255, 255, 70))
        else:
            rim_grad.setColorAt(0.0, QColor(255, 255, 255, 175))
            rim_grad.setColorAt(0.5, QColor(255, 255, 255, 75))
            rim_grad.setColorAt(1.0, QColor(255, 255, 255, 140))

        p.setPen(QPen(rim_grad, 1.2))
        if self.radius > 0:
            p.drawRoundedRect(rect, self.radius, self.radius)
        else:
            p.drawRect(rect)


class GlassCard(QFrame):
    """Inner frosted glass panel with specular top highlight."""

    def __init__(self, theme: GlassTheme = DARK_GLASS, radius: int = 16, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.radius = radius

    def set_theme(self, theme: GlassTheme) -> None:
        self.theme = theme
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        fill = QColor(255, 255, 255, 16) if self.theme.is_dark else QColor(255, 255, 255, 32)
        p.setBrush(fill)

        rim = QLinearGradient(0, 0, 0, rect.height())
        if self.theme.is_dark:
            rim.setColorAt(0.0, QColor(255, 255, 255, 68))
            rim.setColorAt(0.25, QColor(255, 255, 255, 22))
            rim.setColorAt(1.0, QColor(255, 255, 255, 18))
        else:
            rim.setColorAt(0.0, QColor(255, 255, 255, 145))
            rim.setColorAt(0.4, QColor(255, 255, 255, 65))
            rim.setColorAt(1.0, QColor(255, 255, 255, 85))

        p.setPen(QPen(rim, 1.0))
        p.drawRoundedRect(rect, self.radius, self.radius)


class SpectrumVisualizer(QWidget):
    """Smooth glass-bar audio visualizer reactive to playback state."""

    def __init__(self, bars: int = 28, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._bars = bars
        self._levels = [0.12] * bars
        self._targets = [0.12] * bars
        self._active = False
        self._accent = QColor(110, 168, 255, 200)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(40)
        self.setFixedHeight(38)

    def set_active(self, active: bool) -> None:
        self._active = active

    def set_accent(self, color: QColor) -> None:
        c = QColor(color)
        c.setAlpha(215)
        self._accent = c

    def _step(self) -> None:
        if not self.isVisible():
            return
        for i in range(self._bars):
            if self._active:
                if random.random() < 0.35:
                    center_weight = 1.0 - abs(i - self._bars / 2) / (self._bars * 0.7)
                    self._targets[i] = max(0.15, min(1.0, random.uniform(0.2, 0.95) * center_weight + 0.12))
            else:
                self._targets[i] = 0.08
            self._levels[i] += (self._targets[i] - self._levels[i]) * 0.25
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        gap = 4
        bar_w = max(3.0, (w - gap * (self._bars - 1)) / self._bars)

        for i, lvl in enumerate(self._levels):
            bh = max(4.0, lvl * (h - 4))
            x = i * (bar_w + gap)
            y = h - bh
            grad = QLinearGradient(x, y, x, h)
            grad.setColorAt(0.0, QColor(255, 255, 255, 230))
            grad.setColorAt(0.35, self._accent)
            bot_c = QColor(self._accent)
            bot_c.setAlpha(60)
            grad.setColorAt(1.0, bot_c)
            p.setBrush(grad)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(x, y, bar_w, bh), bar_w / 2, bar_w / 2)


EQ_BANDS = ["32", "64", "125", "250", "500", "1K", "2K", "4K", "8K", "16K"]
EQ_PRESETS: dict[str, list[int]] = {
    "Flat (Ровный)": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Bass Boost (Глубокий бас)": [7, 6, 4, 2, 0, 0, 1, 2, 3, 3],
    "Electronic (Электроника)": [5, 4, 1, 0, -2, 2, 1, 3, 5, 6],
    "Vocal (Чистый вокал)": [-2, -2, 0, 2, 5, 6, 4, 2, 0, -1],
    "Rock (Рок)": [4, 3, 1, -1, -2, 1, 3, 4, 5, 4],
    "Late Night (Ночной)": [2, 1, 0, 1, 2, 2, 1, -1, -3, -4],
}


class EqualizerDialog(QDialog):
    """Liquid Glass 10-band Equalizer, Speed & Audio Output selector with lower transparency."""

    speed_changed = Signal(float)
    audio_device_changed = Signal(object)

    def __init__(
        self,
        theme: GlassTheme,
        current_speed: float = 1.0,
        eq_values: Optional[list[int]] = None,
        current_device: Optional[QAudioDevice] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Эквалайзер и звук — GlassPulse")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(580, 400)

        self.eq_values = list(eq_values) if eq_values else [0] * 10
        self._sliders: list[QSlider] = []
        self._drag_pos = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        # Lower transparency (base_alpha=242) for clear readability
        self.canvas = LiquidGlassCanvas(theme=theme, radius=0, base_alpha=242)
        root.addWidget(self.canvas)

        layout = QVBoxLayout(self.canvas)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(14)

        hdr = QHBoxLayout()
        title = QLabel("Эквалайзер и аудио")
        title.setObjectName("TitleLabel")
        hdr.addWidget(title)
        hdr.addStretch()

        self.preset_box = QComboBox()
        self.preset_box.addItems(list(EQ_PRESETS.keys()))
        self.preset_box.currentTextChanged.connect(self._apply_preset)
        hdr.addWidget(self.preset_box)

        close_btn = QPushButton()
        close_btn.setObjectName("IconBtn")
        close_btn.setIcon(get_icon("close", theme.text_primary, 16))
        close_btn.clicked.connect(self.accept)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        eq_card = GlassCard(theme=theme, radius=16)
        eq_layout = QHBoxLayout(eq_card)
        eq_layout.setContentsMargins(16, 14, 16, 12)
        eq_layout.setSpacing(10)

        for idx, band in enumerate(EQ_BANDS):
            col = QVBoxLayout()
            col.setAlignment(Qt.AlignmentFlag.AlignCenter)
            val_lbl = QLabel(f"{self.eq_values[idx]:+d}")
            val_lbl.setObjectName("TimeLabel")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

            slider = JumpSlider(Qt.Orientation.Vertical)
            slider.setRange(-10, 10)
            slider.setValue(self.eq_values[idx])
            slider.setMinimumHeight(140)
            slider.valueChanged.connect(lambda v, i=idx, l=val_lbl: self._on_band_changed(i, v, l))

            freq_lbl = QLabel(band)
            freq_lbl.setObjectName("TimeLabel")
            freq_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

            col.addWidget(val_lbl)
            col.addWidget(slider, alignment=Qt.AlignmentFlag.AlignCenter)
            col.addWidget(freq_lbl)
            eq_layout.addLayout(col)
            self._sliders.append(slider)

        layout.addWidget(eq_card)

        bottom = QHBoxLayout()
        bottom.setSpacing(12)

        bottom.addWidget(QLabel("Скорость:"))
        self.speed_box = QComboBox()
        for spd in ["0.5x", "0.75x", "1.0x", "1.25x", "1.5x", "2.0x"]:
            self.speed_box.addItem(spd)
        self.speed_box.setCurrentText(f"{current_speed}x")
        self.speed_box.currentTextChanged.connect(
            lambda txt: self.speed_changed.emit(float(txt.replace("x", "")))
        )
        bottom.addWidget(self.speed_box)

        bottom.addWidget(QLabel("Выход:"))
        self.dev_box = QComboBox()
        self._devices = QMediaDevices.audioOutputs()
        active_idx = 0
        cur_id = current_device.id() if current_device else None
        for idx, dev in enumerate(self._devices):
            self.dev_box.addItem(dev.description())
            if cur_id and dev.id() == cur_id:
                active_idx = idx
        self.dev_box.setCurrentIndex(active_idx)
        self.dev_box.currentIndexChanged.connect(self._on_device_changed)
        bottom.addWidget(self.dev_box, 1)

        layout.addLayout(bottom)

    def _on_band_changed(self, idx: int, val: int, lbl: QLabel) -> None:
        self.eq_values[idx] = val
        lbl.setText(f"{val:+d}")

    def _apply_preset(self, name: str) -> None:
        vals = EQ_PRESETS.get(name)
        if not vals:
            return
        for s, v in zip(self._sliders, vals):
            s.setValue(v)

    def _on_device_changed(self, index: int) -> None:
        if 0 <= index < len(self._devices):
            self.audio_device_changed.emit(self._devices[index])

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None


class VideoFrameWidget(QWidget):
    """Fast, flicker-free QVideoSink renderer (zero frame-queue freezes, no Win11 black flicker)."""

    def __init__(self, radius: int = 0, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.radius = radius
        self._frame_img: Optional[QImage] = None
        self._pending_frame: Optional[QVideoFrame] = None
        self._update_scheduled = False
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def clear(self) -> None:
        self._pending_frame = None
        self._frame_img = None
        self._update_scheduled = False
        self.update()

    def _on_frame(self, frame: QVideoFrame) -> None:
        if not frame.isValid():
            return
        # Keep only the newest frame; avoids converting/stacking skipped frames on CPU
        self._pending_frame = frame
        if not self._update_scheduled:
            self._update_scheduled = True
            self.update()

    def paintEvent(self, event) -> None:
        self._update_scheduled = False
        if self._pending_frame is not None:
            img = self._pending_frame.toImage()
            self._pending_frame = None
            if not img.isNull():
                self._frame_img = img

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        w = self.width()
        h = self.height()
        p.fillRect(0, 0, w, h, QColor(8, 10, 14))

        if self._frame_img is not None and not self._frame_img.isNull():
            iw = self._frame_img.width()
            ih = self._frame_img.height()
            if iw > 0 and ih > 0 and w > 0 and h > 0:
                scale = min(w / iw, h / ih)
                dw = iw * scale
                dh = ih * scale
                x = (w - dw) * 0.5
                y = (h - dh) * 0.5
                p.drawImage(QRectF(x, y, dw, dh), self._frame_img)
