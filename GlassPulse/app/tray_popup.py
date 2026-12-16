"""System Tray icon and dynamic-height Liquid Glass media popup (built-in + Windows SMTC)."""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from app.icons import get_icon
from app.smtc_monitor import SystemMediaSession
from app.theme import DARK_GLASS, GlassTheme
from app.widgets import GlassCard, LiquidGlassCanvas
from app.win_glass import apply_windows_glass, focus_app_window



class ClickableGlassCard(GlassCard):
    """GlassCard that emits clicked() when pressed outside child buttons."""

    clicked = Signal()

    def __init__(self, theme: GlassTheme = DARK_GLASS, radius: int = 14, parent: Optional[QWidget] = None) -> None:
        super().__init__(theme=theme, radius=radius, parent=parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, QPushButton):
                self.clicked.emit()
                event.accept()
                return
        super().mouseReleaseEvent(event)


class TrayMediaPopup(QWidget):
    """Floating Liquid Glass popup above the Windows system tray that expands dynamically."""

    builtin_play_pause = Signal()
    builtin_next = Signal()
    builtin_prev = Signal()
    open_main_requested = Signal()
    smtc_command = Signal(str, str)
    popup_opened = Signal()

    def __init__(self, theme: GlassTheme = DARK_GLASS, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self._builtin_playing = False
        self._builtin_active = False
        self._last_sessions: list[SystemMediaSession] = []
        self._fade_anim: Optional[QPropertyAnimation] = None

        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(420)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.canvas = LiquidGlassCanvas(theme=theme, radius=0)
        root.addWidget(self.canvas)

        main_layout = QVBoxLayout(self.canvas)
        main_layout.setContentsMargins(14, 14, 14, 14)
        main_layout.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        lbl = QLabel("Медиацентр")
        lbl.setObjectName("TitleLabel")
        lbl.setStyleSheet("font-size: 15px; font-weight: 700;")
        hdr.addWidget(lbl)
        hdr.addStretch()

        open_btn = QPushButton("Открыть плеер")
        open_btn.setStyleSheet("padding: 5px 12px; font-size: 11px; border-radius: 12px;")
        open_btn.clicked.connect(self._on_open_main)
        hdr.addWidget(open_btn)
        main_layout.addLayout(hdr)

        # Built-in GlassPulse player card (hidden when idle AND external SMTC media is active)
        self.builtin_card = ClickableGlassCard(theme=theme, radius=14)
        self.builtin_card.clicked.connect(self._on_open_main)
        bc_layout = QHBoxLayout(self.builtin_card)
        bc_layout.setContentsMargins(10, 10, 10, 10)
        bc_layout.setSpacing(10)

        self.builtin_cover = QLabel()
        self.builtin_cover.setFixedSize(46, 46)
        self.builtin_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.builtin_cover.setStyleSheet("border-radius: 12px; background: rgba(255,255,255,22);")
        bc_layout.addWidget(self.builtin_cover)

        info_col = QVBoxLayout()
        info_col.setSpacing(2)
        badge = QLabel("GLASSPULSE")
        badge.setStyleSheet("font-size: 9px; font-weight: 700; letter-spacing: 1px; color: #6EA8FF;")
        self.builtin_title = QLabel("Ничего не воспроизводится")
        self.builtin_title.setStyleSheet("font-size: 13px; font-weight: 600;")
        self.builtin_sub = QLabel("Выберите трек или видео")
        self.builtin_sub.setObjectName("SubtitleLabel")
        self.builtin_sub.setStyleSheet("font-size: 11px;")
        info_col.addWidget(badge)
        info_col.addWidget(self.builtin_title)
        info_col.addWidget(self.builtin_sub)
        bc_layout.addLayout(info_col, 1)

        self.prev_b = QPushButton()
        self.prev_b.setObjectName("IconBtn")
        self.prev_b.setIconSize(QSize(16, 16))
        self.prev_b.clicked.connect(self.builtin_prev.emit)

        self.builtin_play_btn = QPushButton()
        self.builtin_play_btn.setObjectName("PlayButtonSmall")
        self.builtin_play_btn.setFixedSize(36, 36)
        self.builtin_play_btn.setIconSize(QSize(18, 18))
        self.builtin_play_btn.clicked.connect(self.builtin_play_pause.emit)

        self.next_b = QPushButton()
        self.next_b.setObjectName("IconBtn")
        self.next_b.setIconSize(QSize(16, 16))
        self.next_b.clicked.connect(self.builtin_next.emit)

        bc_layout.addWidget(self.prev_b)
        bc_layout.addWidget(self.builtin_play_btn)
        bc_layout.addWidget(self.next_b)
        main_layout.addWidget(self.builtin_card)

        # Dynamic Windows SMTC sessions container (no horizontal scrollbar, grows vertically)
        self.smtc_scroll = QScrollArea()
        self.smtc_scroll.setWidgetResizable(True)
        self.smtc_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.smtc_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.smtc_scroll.hide()

        self.smtc_container = QWidget()
        self.smtc_layout = QVBoxLayout(self.smtc_container)
        self.smtc_layout.setContentsMargins(0, 0, 0, 0)
        self.smtc_layout.setSpacing(8)

        self.smtc_scroll.setWidget(self.smtc_container)
        main_layout.addWidget(self.smtc_scroll)

        self._refresh_icons()

    def _refresh_icons(self) -> None:
        fg = self.theme.text_primary
        self.prev_b.setIcon(get_icon("prev", fg, 16))
        self.next_b.setIcon(get_icon("next", fg, 16))
        self.builtin_play_btn.setIcon(get_icon("pause" if self._builtin_playing else "play", "#FFFFFF", 18))
        if not self.builtin_cover.pixmap() or self.builtin_cover.pixmap().isNull():
            self.builtin_cover.setPixmap(get_icon("music", fg, 22).pixmap(22, 22))

    def _on_open_main(self) -> None:
        self.hide()
        self.open_main_requested.emit()

    def _on_smtc_card_clicked(self, sess: SystemMediaSession) -> None:
        self.hide()
        focus_app_window(sess.aumid, sess.title)

    def set_theme(self, theme: GlassTheme) -> None:
        self.theme = theme
        self.canvas.set_theme(theme)
        self.builtin_card.set_theme(theme)
        self._refresh_icons()
        if self._last_sessions:
            self.update_smtc_sessions(self._last_sessions)
        if self.isVisible():
            apply_windows_glass(int(self.winId()), dark=theme.is_dark, acrylic_tint=theme.acrylic_tint)

    def _sync_visibility_and_size(self) -> None:
        # Show GlassPulse card if it has media loaded/playing OR if no external SMTC media exists
        show_builtin = self._builtin_active or not self._last_sessions
        self.builtin_card.setVisible(show_builtin)

        screen = QGuiApplication.primaryScreen()
        max_h = (screen.availableGeometry().height() - 60) if screen else 720
        self.setMaximumHeight(max_h)

        if self._last_sessions:
            # Each card ~68px + 8px spacing; expand vertically up to screen limit
            needed_h = len(self._last_sessions) * 74
            avail_for_smtc = max(140, max_h - (140 if show_builtin else 70))
            self.smtc_scroll.setFixedHeight(min(needed_h, avail_for_smtc))
            self.smtc_scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAsNeeded
                if needed_h > avail_for_smtc
                else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            self.smtc_scroll.show()
        else:
            self.smtc_scroll.hide()

        self.adjustSize()
        if self.isVisible() and screen:
            avail = screen.availableGeometry()
            self.move(avail.right() - self.width() - 12, avail.bottom() - self.height() - 12)

    def update_builtin(
        self,
        title: str,
        subtitle: str,
        is_playing: bool,
        cover: Optional[QPixmap] = None,
        has_media: bool = False,
    ) -> None:
        self._builtin_playing = is_playing
        self._builtin_active = has_media or is_playing
        self.builtin_title.setText(title[:28] + ("…" if len(title) > 28 else ""))
        self.builtin_sub.setText(subtitle[:32] + ("…" if len(subtitle) > 32 else ""))
        self.builtin_play_btn.setIcon(get_icon("pause" if is_playing else "play", "#FFFFFF", 18))
        if cover and not cover.isNull():
            self.builtin_cover.setPixmap(
                cover.scaled(46, 46, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self.builtin_cover.setPixmap(get_icon("music", self.theme.text_primary, 22).pixmap(22, 22))
        self._sync_visibility_and_size()

    def update_smtc_sessions(self, sessions: list[SystemMediaSession]) -> None:
        self._last_sessions = sessions
        while self.smtc_layout.count():
            item = self.smtc_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        fg = self.theme.text_primary
        for s in sessions:
            card = ClickableGlassCard(theme=self.theme, radius=14)
            card.clicked.connect(lambda sess=s: self._on_smtc_card_clicked(sess))
            card.setFixedHeight(64)
            row = QHBoxLayout(card)
            row.setContentsMargins(10, 8, 10, 8)
            row.setSpacing(8)

            thumb = QLabel()
            thumb.setFixedSize(42, 42)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("border-radius: 10px; background: rgba(255,255,255,20);")
            if s.thumbnail_bytes:
                pix = QPixmap()
                if pix.loadFromData(s.thumbnail_bytes):
                    thumb.setPixmap(
                        pix.scaled(42, 42, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                    )
            else:
                thumb.setPixmap(get_icon("music", fg, 20).pixmap(20, 20))
            row.addWidget(thumb)

            col = QVBoxLayout()
            col.setSpacing(1)
            app_lbl = QLabel(s.app_name.upper())
            app_lbl.setStyleSheet("font-size: 9px; font-weight: 700; letter-spacing: 0.8px; color: #9EC5FF;")
            t_lbl = QLabel(s.title[:26] + ("…" if len(s.title) > 26 else ""))
            t_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")
            a_lbl = QLabel(s.artist[:28] + ("…" if len(s.artist) > 28 else ""))
            a_lbl.setObjectName("SubtitleLabel")
            a_lbl.setStyleSheet("font-size: 11px;")
            col.addWidget(app_lbl)
            col.addWidget(t_lbl)
            col.addWidget(a_lbl)
            row.addLayout(col, 1)

            p_btn = QPushButton()
            p_btn.setObjectName("IconBtn")
            p_btn.setIcon(get_icon("prev", fg, 15))
            p_btn.setIconSize(QSize(15, 15))
            p_btn.clicked.connect(lambda _=False, sid=s.session_id: self.smtc_command.emit(sid, "prev"))

            pp_btn = QPushButton()
            pp_btn.setObjectName("IconBtn")
            pp_btn.setIcon(get_icon("pause" if s.is_playing else "play", fg, 16))
            pp_btn.setIconSize(QSize(16, 16))

            def _on_smtc_pp(_=False, sess=s, btn=pp_btn, color=fg):
                sess.is_playing = not sess.is_playing
                btn.setIcon(get_icon("pause" if sess.is_playing else "play", color, 16))
                self.smtc_command.emit(sess.session_id, "play_pause")

            pp_btn.clicked.connect(_on_smtc_pp)

            n_btn = QPushButton()
            n_btn.setObjectName("IconBtn")
            n_btn.setIcon(get_icon("next", fg, 15))
            n_btn.setIconSize(QSize(15, 15))
            n_btn.clicked.connect(lambda _=False, sid=s.session_id: self.smtc_command.emit(sid, "next"))

            row.addWidget(p_btn)
            row.addWidget(pp_btn)
            row.addWidget(n_btn)
            self.smtc_layout.addWidget(card)

        self._sync_visibility_and_size()

    def show_above_tray(self) -> None:
        self.popup_opened.emit()
        self._sync_visibility_and_size()
        screen = QGuiApplication.primaryScreen()
        if screen:
            avail = screen.availableGeometry()
            x = avail.right() - self.width() - 12
            y = avail.bottom() - self.height() - 12
            self.move(x, y)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        apply_windows_glass(int(self.winId()), dark=self.theme.is_dark, acrylic_tint=self.theme.acrylic_tint)

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(160)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()


class TrayController:
    """Manages QSystemTrayIcon, context menu, and TrayMediaPopup."""

    def __init__(self, icon: QIcon, popup: TrayMediaPopup, on_open_main, on_quit) -> None:
        self.popup = popup
        self.tray = QSystemTrayIcon(icon)
        self.tray.setToolTip("GlassPulse — Медиаплеер")

        menu = QMenu()
        menu.aboutToShow.connect(
            lambda: apply_windows_glass(int(menu.winId()), dark=self.popup.theme.is_dark)
        )
        act_open = QAction("Открыть GlassPulse", menu)
        act_open.triggered.connect(on_open_main)
        act_popup = QAction("Медиацентр в трее", menu)
        act_popup.triggered.connect(self.popup.show_above_tray)
        act_quit = QAction("Выход", menu)
        act_quit.triggered.connect(on_quit)

        menu.addAction(act_open)
        menu.addAction(act_popup)
        menu.addSeparator()
        menu.addAction(act_quit)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if self.popup.isVisible():
                self.popup.hide()
            else:
                self.popup.show_above_tray()

    def set_tooltip(self, text: str) -> None:
        self.tray.setToolTip(text[:120])
