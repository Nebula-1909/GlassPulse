"""Dark & Mint-Teal Liquid Glass themes and adaptive album-art color extraction."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Tuple

from PIL import Image
from PySide6.QtGui import QColor


@dataclass
class GlassTheme:
    name: str
    is_dark: bool
    bg_base: str
    bg_card: str
    bg_card_hover: str
    border_specular: str
    border_subtle: str
    text_primary: str
    text_secondary: str
    accent: str
    accent_glow: str
    slider_track: str
    popup_bg: str
    acrylic_tint: int


DARK_GLASS = GlassTheme(
    name="Dark Liquid Glass",
    is_dark=True,
    bg_base="rgba(14, 16, 22, 205)",
    bg_card="rgba(255, 255, 255, 14)",
    bg_card_hover="rgba(255, 255, 255, 28)",
    border_specular="rgba(255, 255, 255, 58)",
    border_subtle="rgba(255, 255, 255, 20)",
    text_primary="#F4F6FB",
    text_secondary="#9BA6BC",
    accent="#6EA8FF",
    accent_glow="rgba(110, 168, 255, 72)",
    slider_track="rgba(255, 255, 255, 34)",
    popup_bg="rgba(18, 22, 32, 242)",
    acrylic_tint=0xBB161210,
)

# Mint-Teal Liquid Glass inspired by the user's reference image
LIGHT_GLASS = GlassTheme(
    name="Mint Liquid Glass",
    is_dark=False,
    bg_base="rgba(34, 108, 110, 228)",
    bg_card="rgba(255, 255, 255, 28)",
    bg_card_hover="rgba(255, 255, 255, 48)",
    border_specular="rgba(255, 255, 255, 130)",
    border_subtle="rgba(255, 255, 255, 55)",
    text_primary="#FFFFFF",
    text_secondary="#CFECE8",
    accent="#7CECD6",
    accent_glow="rgba(124, 236, 214, 95)",
    slider_track="rgba(255, 255, 255, 58)",
    popup_bg="rgba(24, 82, 85, 244)",
    acrylic_tint=0xCC6E6C22,
)


def extract_adaptive_colors(image_bytes: bytes | None, is_dark: bool = True) -> Tuple[QColor, QColor]:
    """Extract two harmonious ambient glow colors from album art or video frame."""
    if not image_bytes:
        if is_dark:
            return QColor(90, 145, 255, 95), QColor(175, 95, 255, 80)
        return QColor(135, 245, 215, 130), QColor(72, 195, 185, 110)

    try:
        im = Image.open(BytesIO(image_bytes)).convert("RGB")
        im.thumbnail((48, 48))
        quant = im.quantize(colors=4, method=Image.Quantize.MEDIANCUT)
        palette = quant.getpalette() or []
        colors: list[QColor] = []
        for i in range(0, min(len(palette), 12), 3):
            r, g, b = palette[i], palette[i + 1], palette[i + 2]
            c = QColor(r, g, b)
            h, s, v, _ = c.getHsvF()
            s = min(1.0, max(0.38, s * 1.25))
            v = min(0.95, max(0.45, v)) if is_dark else min(0.95, max(0.60, v))
            c.setHsvF(h if h >= 0 else 0.6, s, v, 0.42 if is_dark else 0.36)
            colors.append(c)
        if len(colors) >= 2:
            return colors[0], colors[1]
        if len(colors) == 1:
            return colors[0], colors[0]
    except Exception:
        pass

    return QColor(90, 145, 255, 95), QColor(175, 95, 255, 80)


def build_stylesheet(theme: GlassTheme) -> str:
    play_fg = "#124245" if not theme.is_dark else "#FFFFFF"
    play_end = "#59C9B8" if not theme.is_dark else "#9A7BFF"
    return f"""
    * {{
        outline: none;
    }}
    QWidget {{
        color: {theme.text_primary};
        font-family: "Segoe UI Variable", "Segoe UI", "Inter", sans-serif;
        font-size: 13px;
        background: transparent;
        outline: none;
    }}
    QLabel#TitleLabel {{
        font-size: 18px;
        font-weight: 700;
        color: {theme.text_primary};
    }}
    QLabel#SubtitleLabel {{
        font-size: 13px;
        color: {theme.text_secondary};
    }}
    QLabel#TimeLabel {{
        font-size: 11px;
        font-weight: 600;
        color: {theme.text_secondary};
    }}
    QPushButton {{
        background-color: {theme.bg_card};
        border: 1px solid {theme.border_subtle};
        border-top: 1px solid {theme.border_specular};
        border-radius: 14px;
        padding: 6px 14px;
        color: {theme.text_primary};
        font-weight: 600;
        outline: none;
    }}
    QPushButton:hover {{
        background-color: {theme.bg_card_hover};
        border: 1px solid {theme.border_specular};
    }}
    QPushButton:pressed {{
        background-color: {theme.accent_glow};
    }}
    QPushButton#PlayButton {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {theme.accent}, stop:1 {play_end});
        color: {play_fg};
        border: 1px solid rgba(255, 255, 255, 160);
        border-radius: 23px;
        padding: 0px;
        outline: none;
    }}
    QPushButton#PlayButton:hover {{
        border: 1px solid rgba(255, 255, 255, 235);
    }}
    QPushButton#PlayButtonSmall {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
            stop:0 {theme.accent}, stop:1 {play_end});
        color: {play_fg};
        border: 1px solid rgba(255, 255, 255, 160);
        border-radius: 18px;
        padding: 0px;
        outline: none;
    }}
    QPushButton#IconBtn {{
        background-color: {theme.bg_card};
        border: 1px solid transparent;
        border-top: 1px solid {theme.border_subtle};
        border-radius: 17px;
        padding: 0px;
        min-width: 34px;
        max-width: 34px;
        min-height: 34px;
        max-height: 34px;
        outline: none;
    }}
    QPushButton#IconBtn:hover {{
        background-color: {theme.bg_card_hover};
        border: 1px solid {theme.border_specular};
    }}
    QPushButton#IconBtn:pressed {{
        background-color: {theme.accent_glow};
    }}
    QSlider::groove:horizontal {{
        height: 5px;
        background: {theme.slider_track};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 {theme.accent}, stop:1 {play_end});
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: none;
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QSlider::groove:vertical {{
        width: 5px;
        background: {theme.slider_track};
        border-radius: 2px;
    }}
    QSlider::add-page:vertical {{
        background: {theme.accent};
        border-radius: 2px;
    }}
    QSlider::handle:vertical {{
        background: #FFFFFF;
        border: none;
        width: 14px;
        height: 14px;
        margin: 0 -5px;
        border-radius: 7px;
    }}
    QListWidget {{
        background-color: transparent;
        border: none;
        padding: 2px 0px;
        outline: none;
    }}
    QListWidget::item {{
        background-color: rgba(255, 255, 255, 8);
        padding: 9px 12px;
        border-radius: 10px;
        margin: 3px 0;
        border: 1px solid transparent;
    }}
    QListWidget::item:hover {{
        background-color: {theme.bg_card_hover};
    }}
    QListWidget::item:selected {{
        background-color: {theme.accent_glow};
        color: {theme.text_primary};
        border: 1px solid {theme.border_specular};
    }}
    QLineEdit {{
        background-color: {theme.bg_card};
        border: 1px solid {theme.border_subtle};
        border-radius: 12px;
        padding: 7px 12px;
        color: {theme.text_primary};
        outline: none;
    }}
    QLineEdit:focus {{
        border: 1px solid {theme.accent};
    }}
    QComboBox {{
        background-color: {theme.bg_card};
        border: 1px solid {theme.border_subtle};
        border-top: 1px solid {theme.border_specular};
        border-radius: 0px;
        padding: 6px 12px;
        color: {theme.text_primary};
        outline: none;
    }}
    QComboBox:hover {{
        background-color: {theme.bg_card_hover};
        border: 1px solid {theme.border_specular};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {theme.popup_bg};
        border: 1px solid {theme.border_specular};
        border-radius: 0px;
        padding: 4px;
        color: {theme.text_primary};
        selection-background-color: {theme.accent_glow};
        selection-color: {theme.text_primary};
        outline: none;
    }}
    QComboBox QAbstractItemView::item {{
        padding: 6px 10px;
        border-radius: 0px;
    }}
    QMenu {{
        background-color: {theme.popup_bg};
        border: 1px solid {theme.border_specular};
        border-radius: 0px;
        padding: 6px;
        color: {theme.text_primary};
    }}
    QMenu::item {{
        padding: 6px 18px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background-color: {theme.accent_glow};
    }}
    QToolTip {{
        background-color: {theme.popup_bg};
        color: {theme.text_primary};
        border: 1px solid {theme.border_specular};
        border-radius: 8px;
        padding: 5px 9px;
    }}
    QScrollBar:vertical {{
        width: 5px;
        background: transparent;
        margin: 4px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {theme.slider_track};
        border-radius: 2px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    """
