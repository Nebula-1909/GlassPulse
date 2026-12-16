"""Crisp SF-Symbols / Liquid Glass style vector icons drawn with QPainter."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def get_icon(name: str, color: str = "#F4F6FB", size: int = 20) -> QIcon:
    """Render a crisp 2x-DPI vector QIcon for the given icon name and hex color."""
    scale = 2
    px = size * scale
    pm = QPixmap(px, px)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s * 0.22

    if name == "play":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.34, s * 0.24)
        path.lineTo(s * 0.78, s * 0.50)
        path.lineTo(s * 0.34, s * 0.76)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "pause":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        w = s * 0.14
        h = s * 0.50
        y = s * 0.25
        p.drawRoundedRect(QRectF(s * 0.30, y, w, h), 2.0, 2.0)
        p.drawRoundedRect(QRectF(s * 0.56, y, w, h), 2.0, 2.0)

    elif name == "next":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        path = QPainterPath()
        path.moveTo(s * 0.24, s * 0.26)
        path.lineTo(s * 0.62, s * 0.50)
        path.lineTo(s * 0.24, s * 0.74)
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(QRectF(s * 0.68, s * 0.26, s * 0.10, s * 0.48), 1.5, 1.5)

    elif name == "prev":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.26, s * 0.10, s * 0.48), 1.5, 1.5)
        path = QPainterPath()
        path.moveTo(s * 0.76, s * 0.26)
        path.lineTo(s * 0.38, s * 0.50)
        path.lineTo(s * 0.76, s * 0.74)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "shuffle":
        p.drawLine(QPointF(m, s * 0.34), QPointF(s * 0.44, s * 0.34))
        p.drawLine(QPointF(s * 0.44, s * 0.34), QPointF(s * 0.60, s * 0.66))
        p.drawLine(QPointF(s * 0.60, s * 0.66), QPointF(s - m, s * 0.66))
        p.drawLine(QPointF(m, s * 0.66), QPointF(s * 0.44, s * 0.66))
        p.drawLine(QPointF(s * 0.44, s * 0.66), QPointF(s * 0.60, s * 0.34))
        p.drawLine(QPointF(s * 0.60, s * 0.34), QPointF(s - m, s * 0.34))
        p.drawLine(QPointF(s * 0.70, s * 0.24), QPointF(s - m, s * 0.34))
        p.drawLine(QPointF(s * 0.70, s * 0.44), QPointF(s - m, s * 0.34))
        p.drawLine(QPointF(s * 0.70, s * 0.56), QPointF(s - m, s * 0.66))
        p.drawLine(QPointF(s * 0.70, s * 0.76), QPointF(s - m, s * 0.66))

    elif name in ("repeat", "repeat_one"):
        p.drawRoundedRect(QRectF(m, s * 0.30, s - 2 * m, s * 0.40), 4.0, 4.0)
        p.drawLine(QPointF(s * 0.66, s * 0.20), QPointF(s * 0.76, s * 0.30))
        p.drawLine(QPointF(s * 0.66, s * 0.40), QPointF(s * 0.76, s * 0.30))
        if name == "repeat_one":
            p.drawLine(QPointF(s * 0.50, s * 0.40), QPointF(s * 0.50, s * 0.60))

    elif name == "volume":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.42)
        path.lineTo(s * 0.36, s * 0.42)
        path.lineTo(s * 0.52, s * 0.26)
        path.lineTo(s * 0.52, s * 0.74)
        path.lineTo(s * 0.36, s * 0.58)
        path.lineTo(s * 0.22, s * 0.58)
        path.closeSubpath()
        p.drawPath(path)
        p.drawArc(QRectF(s * 0.48, s * 0.34, s * 0.24, s * 0.32), -55 * 16, 110 * 16)
        p.drawArc(QRectF(s * 0.50, s * 0.24, s * 0.34, s * 0.52), -55 * 16, 110 * 16)

    elif name == "mute":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.42)
        path.lineTo(s * 0.36, s * 0.42)
        path.lineTo(s * 0.52, s * 0.26)
        path.lineTo(s * 0.52, s * 0.74)
        path.lineTo(s * 0.36, s * 0.58)
        path.lineTo(s * 0.22, s * 0.58)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.64, s * 0.38), QPointF(s * 0.82, s * 0.62))
        p.drawLine(QPointF(s * 0.82, s * 0.38), QPointF(s * 0.64, s * 0.62))

    elif name == "equalizer":
        # Classic 3 vertical slider tracks with distinct circular knobs
        thin_pen = QPen(c, 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        for x_ratio, y_knob in [(0.24, 0.36), (0.50, 0.64), (0.76, 0.32)]:
            x = s * x_ratio
            ky = s * y_knob
            r = s * 0.11
            p.setPen(thin_pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            if ky - r > s * 0.18:
                p.drawLine(QPointF(x, s * 0.18), QPointF(x, ky - r))
            if ky + r < s * 0.82:
                p.drawLine(QPointF(x, ky + r), QPointF(x, s * 0.82))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawEllipse(QPointF(x, ky), r, r)

    elif name == "add_files":
        p.drawLine(QPointF(s * 0.50, s * 0.24), QPointF(s * 0.50, s * 0.76))
        p.drawLine(QPointF(s * 0.24, s * 0.50), QPointF(s * 0.76, s * 0.50))

    elif name == "save":
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.56), 3.0, 3.0)
        p.drawRect(QRectF(s * 0.34, s * 0.22, s * 0.28, s * 0.18))
        p.drawRect(QRectF(s * 0.32, s * 0.54, s * 0.36, s * 0.24))

    elif name == "trash":
        p.drawLine(QPointF(s * 0.24, s * 0.32), QPointF(s * 0.76, s * 0.32))
        p.drawLine(QPointF(s * 0.40, s * 0.22), QPointF(s * 0.60, s * 0.22))
        p.drawRoundedRect(QRectF(s * 0.30, s * 0.32, s * 0.40, s * 0.46), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.43, s * 0.42), QPointF(s * 0.43, s * 0.68))
        p.drawLine(QPointF(s * 0.57, s * 0.42), QPointF(s * 0.57, s * 0.68))

    elif name == "sun":
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.18, s * 0.18)
        for dx, dy in [(0, -1), (0, 1), (-1, 0), (1, 0), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)]:
            p.drawLine(
                QPointF(s * 0.50 + dx * s * 0.27, s * 0.50 + dy * s * 0.27),
                QPointF(s * 0.50 + dx * s * 0.35, s * 0.50 + dy * s * 0.35),
            )

    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(QPointF(s * 0.50, s * 0.50), s * 0.26, s * 0.26)
        cut = QPainterPath()
        cut.addEllipse(QPointF(s * 0.60, s * 0.40), s * 0.22, s * 0.22)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawPath(path.subtracted(cut))

    elif name == "minimize":
        p.drawLine(QPointF(s * 0.28, s * 0.52), QPointF(s * 0.72, s * 0.52))

    elif name == "maximize":
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.26, s * 0.48, s * 0.48), 2.5, 2.5)

    elif name == "close":
        p.drawLine(QPointF(s * 0.30, s * 0.30), QPointF(s * 0.70, s * 0.70))
        p.drawLine(QPointF(s * 0.70, s * 0.30), QPointF(s * 0.30, s * 0.70))

    elif name == "restore":
        p.drawRoundedRect(QRectF(s * 0.24, s * 0.32, s * 0.46, s * 0.44), 2.5, 2.5)
        p.drawLine(QPointF(s * 0.34, s * 0.24), QPointF(s * 0.76, s * 0.24))
        p.drawLine(QPointF(s * 0.76, s * 0.24), QPointF(s * 0.76, s * 0.64))

    elif name == "music":
        p.drawEllipse(QPointF(s * 0.34, s * 0.70), s * 0.11, s * 0.09)
        p.drawEllipse(QPointF(s * 0.68, s * 0.64), s * 0.11, s * 0.09)
        p.drawLine(QPointF(s * 0.45, s * 0.70), QPointF(s * 0.45, s * 0.28))
        p.drawLine(QPointF(s * 0.79, s * 0.64), QPointF(s * 0.79, s * 0.22))
        p.drawLine(QPointF(s * 0.45, s * 0.28), QPointF(s * 0.79, s * 0.22))

    p.end()
    return QIcon(pm)
