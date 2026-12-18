"""Picture-in-Picture (PiP) compact always-on-top mini-player window."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSizeGrip, QVBoxLayout, QWidget

from app.icons import get_icon
from app.theme import DARK_GLASS, GlassTheme
from app.widgets import GlassCard, LiquidGlassCanvas, VideoFrameWidget
from app.win_glass import apply_windows_glass


class PipWindow(QWidget):
    """Compact floating always-on-top Liquid Glass mini-player for audio & video."""

    play_pause_clicked = Signal()
    next_clicked = Signal()
    prev_clicked = Signal()
    restore_clicked = Signal()

    def __init__(self, theme: GlassTheme = DARK_GLASS, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._is_playing = False
        self._drag_pos = None
        self._resize_edge: Optional[str] = None
        self._resize_start_geom = None
        self._resize_start_pos = None
        self._fade_anim: Optional[QPropertyAnimation] = None

        self.setWindowTitle("GlassPulse PiP")
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(220, 130)
        self.setMouseTracking(True)
        self.resize(300, 180)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.canvas = LiquidGlassCanvas(theme=theme, radius=0)
        root.addWidget(self.canvas)

        outer = QVBoxLayout(self.canvas)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)

        self.inner_card = GlassCard(theme=theme, radius=12)
        layout = QVBoxLayout(self.inner_card)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        self.video_widget = VideoFrameWidget(radius=10)
        self.video_widget.setMinimumHeight(85)
        self.video_widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.video_widget.hide()
        layout.addWidget(self.video_widget, 1)

        self.audio_row = QWidget()
        ar_layout = QHBoxLayout(self.audio_row)
        ar_layout.setContentsMargins(2, 2, 2, 2)
        ar_layout.setSpacing(8)

        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(42, 42)
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_lbl.setStyleSheet("border-radius: 10px; background: rgba(255,255,255,22);")
        ar_layout.addWidget(self.cover_lbl)

        txt_col = QVBoxLayout()
        txt_col.setSpacing(1)
        self.title_lbl = QLabel("Ничего не играет")
        self.title_lbl.setObjectName("TitleLabel")
        self.title_lbl.setStyleSheet("font-size: 12px; font-weight: 700;")
        self.artist_lbl = QLabel("GlassPulse")
        self.artist_lbl.setObjectName("SubtitleLabel")
        self.artist_lbl.setStyleSheet("font-size: 10px;")
        txt_col.addWidget(self.title_lbl)
        txt_col.addWidget(self.artist_lbl)
        ar_layout.addLayout(txt_col, 1)

        layout.addWidget(self.audio_row)

        # Compact centered controls (restore button removed; press P to return)
        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)

        self.prev_btn = QPushButton()
        self.prev_btn.setObjectName("IconBtn")
        self.prev_btn.setIconSize(QSize(16, 16))
        self.prev_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.prev_btn.clicked.connect(self.prev_clicked.emit)

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayButtonSmall")
        self.play_btn.setFixedSize(36, 36)
        self.play_btn.setIconSize(QSize(18, 18))
        self.play_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.play_btn.clicked.connect(self.play_pause_clicked.emit)

        self.next_btn = QPushButton()
        self.next_btn.setObjectName("IconBtn")
        self.next_btn.setIconSize(QSize(16, 16))
        self.next_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_btn.clicked.connect(self.next_clicked.emit)

        ctrl.addStretch()
        ctrl.addWidget(self.prev_btn)
        ctrl.addWidget(self.play_btn)
        ctrl.addWidget(self.next_btn)
        ctrl.addStretch()
        self.size_grip = QSizeGrip(self)
        self.size_grip.setFixedSize(14, 14)
        self.size_grip.setToolTip("Потяните, чтобы изменить размер")
        ctrl.addWidget(self.size_grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(ctrl)

        outer.addWidget(self.inner_card)

        sc_p = QShortcut(QKeySequence(Qt.Key.Key_P), self, self.restore_clicked.emit)
        sc_p.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc_sp = QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.play_pause_clicked.emit)
        sc_sp.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

        self._refresh_icons()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_P or event.nativeVirtualKey() == 0x50:
            self.restore_clicked.emit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space or event.nativeVirtualKey() == 0x20:
            self.play_pause_clicked.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def animate_show(self) -> None:
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(190)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()

    def _refresh_icons(self) -> None:
        fg = self.theme.text_primary
        play_fg = "#124245" if not self.theme.is_dark else "#FFFFFF"
        self.prev_btn.setIcon(get_icon("prev", fg, 16))
        self.next_btn.setIcon(get_icon("next", fg, 16))
        self.play_btn.setIcon(get_icon("pause" if self._is_playing else "play", play_fg, 18))
        if not self.cover_lbl.pixmap() or self.cover_lbl.pixmap().isNull():
            self.cover_lbl.setPixmap(get_icon("music", fg, 20).pixmap(20, 20))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_glass(int(self.winId()), dark=self.theme.is_dark, acrylic_tint=self.theme.acrylic_tint)

    def set_theme(self, theme: GlassTheme) -> None:
        self.theme = theme
        self.canvas.set_theme(theme)
        self.inner_card.set_theme(theme)
        self._refresh_icons()
        if self.isVisible():
            apply_windows_glass(int(self.winId()), dark=theme.is_dark, acrylic_tint=theme.acrylic_tint)

    def set_media_info(self, title: str, artist: str, is_video: bool, is_playing: bool, cover: Optional[QPixmap] = None) -> None:
        self._is_playing = is_playing
        play_fg = "#124245" if not self.theme.is_dark else "#FFFFFF"
        self.title_lbl.setText(title[:22] + ("…" if len(title) > 22 else ""))
        self.artist_lbl.setText(artist[:24] + ("…" if len(artist) > 24 else ""))
        self.play_btn.setIcon(get_icon("pause" if is_playing else "play", play_fg, 18))
        self.video_widget.setVisible(is_video)
        self.audio_row.setVisible(not is_video)
        if cover and not cover.isNull():
            self.cover_lbl.setPixmap(
                cover.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 20).pixmap(20, 20))

    def _detect_edge(self, pos) -> Optional[str]:
        m = 8
        w, h = self.width(), self.height()
        left = pos.x() <= m
        right = pos.x() >= w - m
        top = pos.y() <= m
        bottom = pos.y() >= h - m
        if right and bottom:
            return "rb"
        if left and bottom:
            return "lb"
        if right and top:
            return "rt"
        if left and top:
            return "lt"
        if right:
            return "r"
        if left:
            return "l"
        if bottom:
            return "b"
        if top:
            return "t"
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._detect_edge(event.position().toPoint())
            if edge:
                self._resize_edge = edge
                self._resize_start_geom = self.geometry()
                self._resize_start_pos = event.globalPosition().toPoint()
                self._drag_pos = None
            else:
                self._resize_edge = None
                self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._resize_edge and self._resize_start_geom and event.buttons() == Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            g = self._resize_start_geom
            x, y, w, h = g.x(), g.y(), g.width(), g.height()
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if "r" in self._resize_edge:
                w = max(min_w, g.width() + delta.x())
            if "b" in self._resize_edge:
                h = max(min_h, g.height() + delta.y())
            if "l" in self._resize_edge:
                new_w = max(min_w, g.width() - delta.x())
                x = g.right() + 1 - new_w
                w = new_w
            if "t" in self._resize_edge:
                new_h = max(min_h, g.height() - delta.y())
                y = g.bottom() + 1 - new_h
                h = new_h
            self.setGeometry(x, y, w, h)
            return

        if self._drag_pos and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            return

        edge = self._detect_edge(event.position().toPoint())
        if edge in ("rb", "lt"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edge in ("lb", "rt"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edge in ("l", "r"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edge in ("t", "b"):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        self._resize_edge = None
        self._resize_start_geom = None
        self._resize_start_pos = None
