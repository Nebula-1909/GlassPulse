"""Main GlassPulse Liquid Glass window with uniform gaps, vertical volume bar, and headphone auto-switch."""

from __future__ import annotations

import random
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtMultimedia import (
    QAudioDevice,
    QAudioOutput,
    QMediaDevices,
    QMediaMetaData,
    QMediaPlayer,
    QtAudio,
)
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.icons import get_icon
from app.pip_window import PipWindow
from app.theme import (
    DARK_GLASS,
    LIGHT_GLASS,
    GlassTheme,
    build_stylesheet,
    extract_adaptive_colors,
)
from app.widgets import (
    EqualizerDialog,
    GlassCard,
    JumpSlider,
    LiquidGlassCanvas,
    SpectrumVisualizer,
    VideoFrameWidget,
)
from app.win_audio import set_system_default_audio_device
from app.win_glass import apply_windows_glass

AUDIO_EXTS = {".mp3", ".flac", ".wav", ".ogg", ".m4a", ".aac", ".opus", ".wma"}
VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".webm", ".mov", ".wmv", ".m4v"}
ALL_MEDIA_EXTS = AUDIO_EXTS | VIDEO_EXTS


def fmt_ms(ms: int) -> str:
    sec = max(0, ms // 1000)
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class GlassPulseWindow(QMainWindow):
    """Main Liquid Glass media player window."""

    smtc_command = Signal(str, str)

    def __init__(self, tray_popup, app_icon: QIcon) -> None:
        super().__init__()
        self.theme: GlassTheme = DARK_GLASS
        self.tray_popup = tray_popup
        self.app_icon = app_icon
        self._drag_pos = None
        self._playlist: list[Path] = []
        self._current_index: int = -1
        self._shuffle: bool = False
        self._repeat_mode: int = 0
        self._is_video: bool = False
        self._current_cover: Optional[QPixmap] = None
        self._eq_values: list[int] = [0] * 10
        self._playback_speed: float = 1.0
        self._seeking: bool = False
        self._anim: Optional[QPropertyAnimation] = None
        self._geom_anim: Optional[QPropertyAnimation] = None
        self._normal_geom: Optional[QRect] = None
        self._manual_device: bool = False
        self._active_smtc = None

        self.setWindowTitle("GlassPulse — Liquid Glass Media Player")
        self.setWindowIcon(app_icon)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.resize(1040, 650)
        self.setMinimumSize(780, 520)

        # Multimedia engine + automatic headphone / audio output switcher
        self.media_devices = QMediaDevices(self)
        self.media_devices.audioOutputsChanged.connect(self._on_audio_outputs_changed)
        self.audio_output = QAudioOutput(QMediaDevices.defaultAudioOutput())
        self.audio_output.setVolume(0.75)
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_output)

        self.pip_win = PipWindow(theme=self.theme)
        self.pip_win.play_pause_clicked.connect(self.toggle_play_pause)
        self.pip_win.next_clicked.connect(self.next_track)
        self.pip_win.prev_clicked.connect(self.prev_track)
        self.pip_win.restore_clicked.connect(self.exit_pip)

        self._build_ui()
        self._wire_player()
        self._wire_shortcuts()
        self._apply_theme(DARK_GLASS)

    def _build_ui(self) -> None:
        self.canvas = LiquidGlassCanvas(theme=self.theme, radius=0)
        self.setCentralWidget(self.canvas)

        GAP = 14
        self._root_layout = QVBoxLayout(self.canvas)
        root = self._root_layout
        root.setContentsMargins(GAP, GAP, GAP, GAP)
        root.setSpacing(GAP)

        # Top Titlebar
        self.titlebar_widget = QWidget()
        titlebar = QHBoxLayout(self.titlebar_widget)
        titlebar.setContentsMargins(0, 0, 0, 0)
        titlebar.setSpacing(8)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(self.app_icon.pixmap(22, 22))
        titlebar.addWidget(logo_lbl)

        app_lbl = QLabel("GlassPulse")
        app_lbl.setStyleSheet("font-size: 15px; font-weight: 700; letter-spacing: 0.4px;")
        titlebar.addWidget(app_lbl)

        titlebar.addStretch()

        self.eq_btn = QPushButton(" Эквалайзер")
        self.eq_btn.setIconSize(QSize(16, 16))
        self.eq_btn.clicked.connect(self.open_equalizer)

        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("IconBtn")
        self.theme_btn.setIconSize(QSize(18, 18))
        self.theme_btn.setToolTip("Переключить Dark / Mint Liquid Glass")
        self.theme_btn.clicked.connect(self.toggle_theme)

        self.min_btn = QPushButton()
        self.min_btn.setObjectName("IconBtn")
        self.min_btn.setIconSize(QSize(16, 16))
        self.min_btn.clicked.connect(self.animate_minimize)

        self.max_btn = QPushButton()
        self.max_btn.setObjectName("IconBtn")
        self.max_btn.setIconSize(QSize(16, 16))
        self.max_btn.clicked.connect(self._toggle_maximize)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("IconBtn")
        self.close_btn.setIconSize(QSize(16, 16))
        self.close_btn.setToolTip("Свернуть в трей")
        self.close_btn.clicked.connect(self.animate_hide_to_tray)

        for w in [
            self.eq_btn,
            self.theme_btn,
            self.min_btn,
            self.max_btn,
            self.close_btn,
        ]:
            titlebar.addWidget(w)
        root.addWidget(self.titlebar_widget)

        # Body Area: Left (Stage + Controls) | Playlist | Vertical Volume Bar — uniform 14px gaps!
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(GAP)

        # Left column: Stage Card + Bottom Controls Card
        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(GAP)

        self.stage_card = GlassCard(theme=self.theme, radius=18)
        stage_layout = QVBoxLayout(self.stage_card)
        stage_layout.setContentsMargins(16, 16, 16, 16)
        stage_layout.setSpacing(12)

        self.media_stack = QStackedWidget()

        audio_page = QWidget()
        ap_layout = QVBoxLayout(audio_page)
        ap_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ap_layout.setSpacing(14)

        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(210, 210)
        self.cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_lbl.setStyleSheet(
            "border-radius: 22px; background: rgba(255,255,255,20); "
            "border: 1px solid rgba(255,255,255,75);"
        )
        ap_layout.addWidget(self.cover_lbl, alignment=Qt.AlignmentFlag.AlignCenter)

        self.track_title = QLabel("Перетащите музыку или видео сюда")
        self.track_title.setObjectName("TitleLabel")
        self.track_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.track_title.setWordWrap(True)

        self.track_artist = QLabel("Поддержка MP3, FLAC, WAV, MP4, MKV, AVI, WebM")
        self.track_artist.setObjectName("SubtitleLabel")
        self.track_artist.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.visualizer = SpectrumVisualizer(bars=32)

        ap_layout.addWidget(self.track_title)
        ap_layout.addWidget(self.track_artist)
        ap_layout.addWidget(self.visualizer)

        video_page = QWidget()
        vp_layout = QVBoxLayout(video_page)
        vp_layout.setContentsMargins(0, 0, 0, 0)
        self.video_widget = VideoFrameWidget(radius=12)
        self.video_widget.setMinimumHeight(280)
        vp_layout.addWidget(self.video_widget)

        self.media_stack.addWidget(audio_page)
        self.media_stack.addWidget(video_page)
        stage_layout.addWidget(self.media_stack, 1)
        left_col.addWidget(self.stage_card, 1)

        # Controls Card
        self.controls_card = GlassCard(theme=self.theme, radius=18)
        ctrl_root = QVBoxLayout(self.controls_card)
        ctrl_root.setContentsMargins(16, 12, 16, 12)
        ctrl_root.setSpacing(10)

        seek_row = QHBoxLayout()
        self.time_cur = QLabel("00:00")
        self.time_cur.setObjectName("TimeLabel")
        self.seek_slider = JumpSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.seek_slider.sliderReleased.connect(self._on_seek_released)
        self.seek_slider.clicked_value.connect(self._on_seek_jump)
        self.time_tot = QLabel("00:00")
        self.time_tot.setObjectName("TimeLabel")

        seek_row.addWidget(self.time_cur)
        seek_row.addWidget(self.seek_slider, 1)
        seek_row.addWidget(self.time_tot)
        ctrl_root.addLayout(seek_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        self.shuffle_btn = QPushButton()
        self.shuffle_btn.setObjectName("IconBtn")
        self.shuffle_btn.setIconSize(QSize(18, 18))
        self.shuffle_btn.setCheckable(True)
        self.shuffle_btn.clicked.connect(self._toggle_shuffle)

        self.repeat_btn = QPushButton()
        self.repeat_btn.setObjectName("IconBtn")
        self.repeat_btn.setIconSize(QSize(18, 18))
        self.repeat_btn.clicked.connect(self._cycle_repeat)

        btn_row.addWidget(self.shuffle_btn)
        btn_row.addWidget(self.repeat_btn)
        btn_row.addStretch()

        self.prev_btn = QPushButton()
        self.prev_btn.setObjectName("IconBtn")
        self.prev_btn.setIconSize(QSize(20, 20))
        self.prev_btn.clicked.connect(self.prev_track)

        self.play_btn = QPushButton()
        self.play_btn.setObjectName("PlayButton")
        self.play_btn.setFixedSize(46, 46)
        self.play_btn.setIconSize(QSize(22, 22))
        self.play_btn.clicked.connect(self.toggle_play_pause)

        self.next_btn = QPushButton()
        self.next_btn.setObjectName("IconBtn")
        self.next_btn.setIconSize(QSize(20, 20))
        self.next_btn.clicked.connect(self.next_track)

        btn_row.addWidget(self.prev_btn)
        btn_row.addWidget(self.play_btn)
        btn_row.addWidget(self.next_btn)
        btn_row.addStretch()

        ctrl_root.addLayout(btn_row)
        left_col.addWidget(self.controls_card)

        body_row.addLayout(left_col, 3)

        # Middle-Right: Redesigned Clean Playlist Card
        self.playlist_card = GlassCard(theme=self.theme, radius=18)
        self.playlist_card.setFixedWidth(290)
        pl_layout = QVBoxLayout(self.playlist_card)
        pl_layout.setContentsMargins(14, 14, 14, 14)
        pl_layout.setSpacing(10)

        pl_hdr = QHBoxLayout()
        pl_title_col = QVBoxLayout()
        pl_title_col.setSpacing(1)
        pl_title = QLabel("Плейлист")
        pl_title.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.pl_count_lbl = QLabel("0 треков")
        self.pl_count_lbl.setObjectName("SubtitleLabel")
        self.pl_count_lbl.setStyleSheet("font-size: 11px;")
        pl_title_col.addWidget(pl_title)
        pl_title_col.addWidget(self.pl_count_lbl)
        pl_hdr.addLayout(pl_title_col)
        pl_hdr.addStretch()

        self.add_pl_btn = QPushButton()
        self.add_pl_btn.setObjectName("IconBtn")
        self.add_pl_btn.setIconSize(QSize(16, 16))
        self.add_pl_btn.setToolTip("Добавить файлы")
        self.add_pl_btn.clicked.connect(self.open_files)

        self.save_pl_btn = QPushButton()
        self.save_pl_btn.setObjectName("IconBtn")
        self.save_pl_btn.setIconSize(QSize(16, 16))
        self.save_pl_btn.setToolTip("Объединить файлы в плейлист")
        self.save_pl_btn.clicked.connect(self.merge_playlist_files)

        self.clear_pl_btn = QPushButton()
        self.clear_pl_btn.setObjectName("IconBtn")
        self.clear_pl_btn.setIconSize(QSize(16, 16))
        self.clear_pl_btn.setToolTip("Удалить текущий трек")
        self.clear_pl_btn.clicked.connect(self.remove_current_track)

        pl_hdr.addWidget(self.add_pl_btn)
        pl_hdr.addWidget(self.save_pl_btn)
        pl_hdr.addWidget(self.clear_pl_btn)
        pl_layout.addLayout(pl_hdr)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Поиск треков...")
        self.search_input.textChanged.connect(self._filter_playlist)
        pl_layout.addWidget(self.search_input)

        self.playlist_stack = QStackedWidget()
        self.pl_empty_lbl = QLabel("Плейлист пуст\n\nНажмите + или перетащите\nаудио и видео файлы")
        self.pl_empty_lbl.setObjectName("SubtitleLabel")
        self.pl_empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.playlist_widget = QListWidget()
        self.playlist_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.playlist_widget.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.playlist_widget.itemClicked.connect(self._on_playlist_double_click)
        self.playlist_widget.itemDoubleClicked.connect(self._on_playlist_double_click)

        self.playlist_stack.addWidget(self.pl_empty_lbl)
        self.playlist_stack.addWidget(self.playlist_widget)
        pl_layout.addWidget(self.playlist_stack, 1)

        body_row.addWidget(self.playlist_card)

        # Far-Right: Vertical Glass Volume Pill (inspired by reference image)
        self.volume_card = GlassCard(theme=self.theme, radius=18)
        self.volume_card.setFixedWidth(56)
        vol_layout = QVBoxLayout(self.volume_card)
        vol_layout.setContentsMargins(8, 14, 8, 14)
        vol_layout.setSpacing(10)
        vol_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.mute_btn = QPushButton()
        self.mute_btn.setObjectName("IconBtn")
        self.mute_btn.setIconSize(QSize(18, 18))
        self.mute_btn.clicked.connect(self._toggle_mute)

        self.vol_slider = JumpSlider(Qt.Orientation.Vertical)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(75)
        self.vol_slider.valueChanged.connect(self._on_volume_changed)

        self.vol_pct_lbl = QLabel("75%")
        self.vol_pct_lbl.setObjectName("TimeLabel")
        self.vol_pct_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        vol_layout.addWidget(self.mute_btn, alignment=Qt.AlignmentFlag.AlignHCenter)
        vol_layout.addWidget(self.vol_slider, 1, alignment=Qt.AlignmentFlag.AlignHCenter)
        vol_layout.addWidget(self.vol_pct_lbl, alignment=Qt.AlignmentFlag.AlignHCenter)

        body_row.addWidget(self.volume_card)
        root.addLayout(body_row, 1)

    # --- Audio Output / Headphone Switching ---
    def _on_audio_outputs_changed(self) -> None:
        if not self._manual_device:
            self._switch_audio_device(QMediaDevices.defaultAudioOutput(), manual=False)

    def _switch_audio_device(self, device: QAudioDevice, manual: bool = True) -> None:
        self._manual_device = manual
        if device is None or device.isNull():
            return

        # Resolve fresh QAudioDevice instance by ID
        target_dev = device
        for d in QMediaDevices.audioOutputs():
            if d.id() == device.id():
                target_dev = d
                break

        if manual:
            try:
                dev_id_str = bytes(target_dev.id()).decode("utf-8", errors="ignore")
                set_system_default_audio_device(dev_id_str, target_dev.description())
            except Exception:
                pass

        state = self.player.playbackState()
        was_playing = state == QMediaPlayer.PlaybackState.PlayingState
        was_paused = state == QMediaPlayer.PlaybackState.PausedState
        pos = self.player.position()
        src = self.player.source()
        muted = self.audio_output.isMuted()

        # Recreate QAudioOutput so Qt6 FFmpeg/WASAPI backend binds to the new Windows endpoint
        old_out = self.audio_output
        new_out = QAudioOutput(target_dev, self)
        new_out.setMuted(muted)

        self.player.setAudioOutput(None)
        if src.isValid() and not src.isEmpty():
            self.player.stop()

        self.audio_output = new_out
        self.player.setAudioOutput(new_out)
        self._on_volume_changed(self.vol_slider.value())
        old_out.deleteLater()

        if src.isValid() and not src.isEmpty():
            self.player.setSource(src)
            self.player.setPlaybackRate(self._playback_speed)
            if pos > 0:
                self.player.setPosition(pos)
            if was_playing:
                self.player.play()
            elif was_paused:
                self.player.pause()

    def _on_volume_changed(self, v: int) -> None:
        linear = QtAudio.convertVolume(
            v / 100.0,
            QtAudio.VolumeScale.LogarithmicVolumeScale,
            QtAudio.VolumeScale.LinearVolumeScale,
        )
        self.audio_output.setVolume(linear)
        self.vol_pct_lbl.setText(f"{v}%")

    # --- Smooth Minimize / Restore / Tray Animations ---
    def _run_opacity_anim(self, start: float, end: float, duration: int, on_finished=None) -> None:
        if self._anim is not None:
            self._anim.stop()
        self._anim = QPropertyAnimation(self, b"windowOpacity")
        self._anim.setDuration(duration)
        self._anim.setStartValue(start)
        self._anim.setEndValue(end)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        if on_finished:
            self._anim.finished.connect(on_finished)
        self._anim.start()

    def animate_minimize(self) -> None:
        def _do_min() -> None:
            self.showMinimized()
            self.setWindowOpacity(1.0)

        self._run_opacity_anim(1.0, 0.0, 170, _do_min)

    def animate_hide_to_tray(self) -> None:
        def _do_hide() -> None:
            self.hide()
            self.setWindowOpacity(1.0)

        self._run_opacity_anim(1.0, 0.0, 170, _do_hide)

    def animate_restore(self) -> None:
        self.setWindowOpacity(0.0)
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._run_opacity_anim(0.0, 1.0, 210)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            if not self.isMinimized() and self.isVisible() and self.windowOpacity() < 0.99:
                self._run_opacity_anim(0.0, 1.0, 210)

    def keyPressEvent(self, event) -> None:
        vk = event.nativeVirtualKey()
        if event.key() == Qt.Key.Key_P or vk == 0x50:
            self.enter_pip()
            event.accept()
            return
        if event.key() == Qt.Key.Key_F or vk == 0x46:
            self._toggle_fullscreen()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self._toggle_fullscreen()
            event.accept()
            return
        super().keyPressEvent(event)

    def _refresh_icons(self) -> None:
        fg = self.theme.text_primary
        play_fg = "#124245" if not self.theme.is_dark else "#FFFFFF"
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        self.eq_btn.setIcon(get_icon("equalizer", fg, 16))
        self.theme_btn.setIcon(get_icon("sun" if self.theme.is_dark else "moon", fg, 18))
        self.min_btn.setIcon(get_icon("minimize", fg, 16))
        self.max_btn.setIcon(get_icon("maximize", fg, 16))
        self.close_btn.setIcon(get_icon("close", fg, 16))

        self.add_pl_btn.setIcon(get_icon("add_files", fg, 16))
        self.save_pl_btn.setIcon(get_icon("save", fg, 16))
        self.clear_pl_btn.setIcon(get_icon("trash", fg, 16))

        self.shuffle_btn.setIcon(get_icon("shuffle", fg, 18))
        rep_icon = "repeat_one" if self._repeat_mode == 2 else "repeat"
        self.repeat_btn.setIcon(get_icon(rep_icon, fg, 18))
        self.prev_btn.setIcon(get_icon("prev", fg, 20))
        self.play_btn.setIcon(get_icon("pause" if playing else "play", play_fg, 22))
        self.next_btn.setIcon(get_icon("next", fg, 20))
        self.mute_btn.setIcon(get_icon("mute" if self.audio_output.isMuted() else "volume", fg, 18))

        if not self._current_cover or self._current_cover.isNull():
            self.cover_lbl.setPixmap(get_icon("music", fg, 72).pixmap(72, 72))

    def _wire_player(self) -> None:
        self.player.setVideoSink(self.video_widget.sink)
        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self.player.metaDataChanged.connect(self._on_metadata_changed)

    def _wire_shortcuts(self) -> None:
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, self.toggle_play_pause)
        QShortcut(QKeySequence(Qt.Key.Key_Right), self, lambda: self.player.setPosition(self.player.position() + 5000))
        QShortcut(QKeySequence(Qt.Key.Key_Left), self, lambda: self.player.setPosition(max(0, self.player.position() - 5000)))
        QShortcut(QKeySequence(Qt.Key.Key_M), self, self._toggle_mute)
        QShortcut(QKeySequence(Qt.Key.Key_F), self, self._toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_P), self, self.enter_pip)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self, self.remove_current_track)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        apply_windows_glass(int(self.winId()), dark=self.theme.is_dark, acrylic_tint=self.theme.acrylic_tint)

    def _apply_theme(self, theme: GlassTheme) -> None:
        self.theme = theme
        self.setStyleSheet(build_stylesheet(theme))
        self.canvas.set_theme(theme)
        self.stage_card.set_theme(theme)
        self.playlist_card.set_theme(theme)
        self.controls_card.set_theme(theme)
        self.volume_card.set_theme(theme)
        self.tray_popup.set_theme(theme)
        self.pip_win.set_theme(theme)
        c1, c2 = extract_adaptive_colors(None, is_dark=theme.is_dark)
        self.canvas.set_adaptive_colors(c1, c2)
        self.visualizer.set_accent(c1)
        self._refresh_icons()
        if self.isVisible():
            apply_windows_glass(int(self.winId()), dark=theme.is_dark, acrylic_tint=theme.acrylic_tint)

    def toggle_theme(self) -> None:
        self._apply_theme(LIGHT_GLASS if self.theme.is_dark else DARK_GLASS)

    def open_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите аудио или видео",
            "",
            "Медиафайлы (*.mp3 *.flac *.wav *.ogg *.m4a *.aac *.mp4 *.mkv *.avi *.webm *.mov *.m3u);;Все файлы (*.*)",
        )
        if not files:
            return
        self.add_media_paths([Path(f) for f in files], auto_play=(self._current_index == -1))

    def _update_playlist_meta(self) -> None:
        n = len(self._playlist)
        self.pl_count_lbl.setText(f"{n} треков" if n != 1 else "1 трек")
        self.playlist_stack.setCurrentIndex(1 if n > 0 else 0)

    def add_media_paths(self, paths: list[Path], auto_play: bool = False) -> None:
        expanded: list[Path] = []
        for p in paths:
            if p.is_dir():
                expanded.extend(sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in ALL_MEDIA_EXTS))
            elif p.suffix.lower() == ".m3u" and p.exists():
                for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        mp = Path(line)
                        if mp.exists():
                            expanded.append(mp)
            elif p.suffix.lower() in ALL_MEDIA_EXTS:
                expanded.append(p)

        if not expanded:
            return

        start_idx = len(self._playlist)
        for p in expanded:
            self._playlist.append(p)
            item = QListWidgetItem(p.name)
            item.setIcon(get_icon("music", self.theme.text_secondary, 16))
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            self.playlist_widget.addItem(item)

        self._update_playlist_meta()
        if auto_play:
            self.play_index(start_idx)

    def remove_current_track(self) -> None:
        """Delete the currently playing track (or selected row if idle) from the playlist."""
        if not self._playlist:
            return

        if 0 <= self._current_index < len(self._playlist):
            idx = self._current_index
            was_playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        else:
            idx = self.playlist_widget.currentRow()
            was_playing = False
            if idx < 0:
                idx = 0

        if not (0 <= idx < len(self._playlist)):
            return

        self._playlist.pop(idx)
        self.playlist_widget.takeItem(idx)
        self._update_playlist_meta()

        if not self._playlist:
            self.player.stop()
            self._current_index = -1
            self._current_cover = None
            self._is_video = False
            self.track_title.setText("Перетащите музыку или видео сюда")
            self.track_artist.setText("Поддержка MP3, FLAC, WAV, MP4, MKV, AVI, WebM")
            self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 72).pixmap(72, 72))
            self.media_stack.setCurrentIndex(0)
            self.canvas.set_ambient_paused(False)
            self.video_widget.clear()
            self._sync_external_views()
            return

        next_idx = min(idx, len(self._playlist) - 1)
        if was_playing:
            self.play_index(next_idx)
        else:
            self._current_index = next_idx
            self.playlist_widget.setCurrentRow(next_idx)
            path = self._playlist[next_idx]
            self.track_title.setText(path.stem)
            self.track_artist.setText("Видео" if path.suffix.lower() in VIDEO_EXTS else "Аудио")
            self._sync_external_views()

    def merge_playlist_files(self) -> None:
        """Select multiple media or .m3u files and merge them into the current playlist (skipping duplicates)."""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите файлы для объединения в плейлист",
            "",
            "Медиа и плейлисты (*.mp3 *.flac *.wav *.ogg *.m4a *.aac *.mp4 *.mkv *.avi *.webm *.mov *.m3u);;Все файлы (*.*)",
        )
        if not files:
            return

        existing = {p.resolve() for p in self._playlist if p.exists()}
        to_add: list[Path] = []
        for f in files:
            p = Path(f)
            if p.suffix.lower() == ".m3u" and p.exists():
                for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        mp = Path(line)
                        if mp.exists():
                            rp = mp.resolve()
                            if rp not in existing:
                                existing.add(rp)
                                to_add.append(mp)
            elif p.suffix.lower() in ALL_MEDIA_EXTS and p.exists():
                rp = p.resolve()
                if rp not in existing:
                    existing.add(rp)
                    to_add.append(p)

        if to_add:
            self.add_media_paths(to_add, auto_play=(self._current_index == -1))

    def clear_playlist(self) -> None:
        self.player.stop()
        self._playlist.clear()
        self.playlist_widget.clear()
        self._current_index = -1
        self._current_cover = None
        self.track_title.setText("Перетащите музыку или видео сюда")
        self.track_artist.setText("Поддержка MP3, FLAC, WAV, MP4, MKV, AVI, WebM")
        self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 72).pixmap(72, 72))
        self.media_stack.setCurrentIndex(0)
        self.canvas.set_ambient_paused(False)
        self.video_widget.clear()
        self._update_playlist_meta()

    def save_playlist(self) -> None:
        if not self._playlist:
            return
        out, _ = QFileDialog.getSaveFileName(self, "Сохранить плейлист", "playlist.m3u", "M3U Playlist (*.m3u)")
        if out:
            Path(out).write_text("\n".join(str(p) for p in self._playlist), encoding="utf-8")

    def _filter_playlist(self, text: str) -> None:
        q = text.lower().strip()
        for i in range(self.playlist_widget.count()):
            item = self.playlist_widget.item(i)
            item.setHidden(bool(q) and q not in item.text().lower())

    def _on_playlist_double_click(self, item: QListWidgetItem) -> None:
        self.play_index(self.playlist_widget.row(item))

    def play_index(self, index: int) -> None:
        if not (0 <= index < len(self._playlist)):
            return
        self._current_index = index
        self.playlist_widget.setCurrentRow(index)
        path = self._playlist[index]
        self._is_video = path.suffix.lower() in VIDEO_EXTS

        self.media_stack.setCurrentIndex(1 if self._is_video else 0)
        self.canvas.set_ambient_paused(self._is_video)
        self.track_title.setText(path.stem)
        self.track_artist.setText("Видео" if self._is_video else "Аудио")
        self._current_cover = None
        self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 72).pixmap(72, 72))

        c1, c2 = extract_adaptive_colors(None, is_dark=self.theme.is_dark)
        self.canvas.set_adaptive_colors(c1, c2)
        self.visualizer.set_accent(c1)

        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.setPlaybackRate(self._playback_speed)
        self.player.play()
        self._sync_external_views()


    def update_smtc_mirror(self, sessions: list) -> None:
        """When local player is idle, mirror active Windows media (browser/Spotify) in the main stage."""
        if self._current_index >= 0:
            self._active_smtc = None
            return

        playing_sessions = [s for s in sessions if s.is_playing]
        target = playing_sessions[0] if playing_sessions else (sessions[0] if sessions else None)
        self._active_smtc = target

        play_fg = "#124245" if not self.theme.is_dark else "#FFFFFF"
        if target is None:
            self.track_title.setText("Перетащите музыку или видео сюда")
            self.track_artist.setText("Поддержка MP3, FLAC, WAV, MP4, MKV, AVI, WebM")
            self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 72).pixmap(72, 72))
            self.visualizer.set_active(False)
            self.play_btn.setIcon(get_icon("play", play_fg, 22))
            return

        self.media_stack.setCurrentIndex(0)
        self.canvas.set_ambient_paused(False)
        self.video_widget.clear()
        self.track_title.setText(target.title)
        self.track_artist.setText(f"{target.artist} • {target.app_name}")
        self.visualizer.set_active(target.is_playing)
        self.play_btn.setIcon(get_icon("pause" if target.is_playing else "play", play_fg, 22))

        if target.thumbnail_bytes:
            pix = QPixmap()
            if pix.loadFromData(target.thumbnail_bytes):
                self.cover_lbl.setPixmap(
                    pix.scaled(210, 210, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                )
                c1, c2 = extract_adaptive_colors(target.thumbnail_bytes, is_dark=self.theme.is_dark)
                self.canvas.set_adaptive_colors(c1, c2)
                self.visualizer.set_accent(c1)
        else:
            self.cover_lbl.setPixmap(get_icon("music", self.theme.text_primary, 72).pixmap(72, 72))

    def toggle_play_pause(self) -> None:
        if self._current_index == -1 and self._active_smtc is not None:
            self.smtc_command.emit(self._active_smtc.session_id, "play_pause")
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self._current_index == -1 and self._playlist:
                self.play_index(0)
            else:
                self.player.play()

    def next_track(self) -> None:
        if self._current_index == -1 and self._active_smtc is not None:
            self.smtc_command.emit(self._active_smtc.session_id, "next")
            return
        if not self._playlist:
            return
        if self._shuffle and len(self._playlist) > 1:
            nxt = random.randrange(len(self._playlist))
        else:
            nxt = (self._current_index + 1) % len(self._playlist)
        self.play_index(nxt)

    def prev_track(self) -> None:
        if self._current_index == -1 and self._active_smtc is not None:
            self.smtc_command.emit(self._active_smtc.session_id, "prev")
            return
        if not self._playlist:
            return
        if self.player.position() > 3500:
            self.player.setPosition(0)
            return
        self.play_index((self._current_index - 1) % len(self._playlist))

    def _toggle_shuffle(self) -> None:
        self._shuffle = self.shuffle_btn.isChecked()
        self.shuffle_btn.setStyleSheet(
            f"background-color: {self.theme.accent_glow};" if self._shuffle else ""
        )

    def _cycle_repeat(self) -> None:
        self._repeat_mode = (self._repeat_mode + 1) % 3
        self.repeat_btn.setIcon(get_icon("repeat_one" if self._repeat_mode == 2 else "repeat", self.theme.text_primary, 18))
        self.repeat_btn.setStyleSheet(
            f"background-color: {self.theme.accent_glow};" if self._repeat_mode > 0 else ""
        )

    def _toggle_mute(self) -> None:
        muted = not self.audio_output.isMuted()
        self.audio_output.setMuted(muted)
        self.mute_btn.setIcon(get_icon("mute" if muted else "volume", self.theme.text_primary, 18))

    def _on_seek_jump(self, val: int) -> None:
        self._seeking = True
        self.player.setPosition(val)
        self.time_cur.setText(fmt_ms(val))

    def _on_seek_released(self) -> None:
        self._seeking = False
        self.player.setPosition(self.seek_slider.value())

    def _on_position_changed(self, pos: int) -> None:
        if not self._seeking:
            self.seek_slider.setValue(pos)
        self.time_cur.setText(fmt_ms(pos))

    def _on_duration_changed(self, dur: int) -> None:
        self.seek_slider.setRange(0, dur)
        self.time_tot.setText(fmt_ms(dur))

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        play_fg = "#124245" if not self.theme.is_dark else "#FFFFFF"
        self.play_btn.setIcon(get_icon("pause" if playing else "play", play_fg, 22))
        self.visualizer.set_active(playing and not self._is_video)
        self._sync_external_views()

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            if self._repeat_mode == 2:
                self.player.setPosition(0)
                self.player.play()
            elif self._repeat_mode == 1 or self._current_index + 1 < len(self._playlist):
                self.next_track()

    def _on_metadata_changed(self) -> None:
        md = self.player.metaData()
        title = md.value(QMediaMetaData.Key.Title)
        artist = md.value(QMediaMetaData.Key.ContributingArtist) or md.value(QMediaMetaData.Key.AlbumArtist)
        if title:
            self.track_title.setText(str(title))
        if artist:
            if isinstance(artist, (list, tuple)):
                artist = ", ".join(str(a) for a in artist)
            self.track_artist.setText(str(artist))

        cover_img = md.value(QMediaMetaData.Key.ThumbnailImage) or md.value(QMediaMetaData.Key.CoverArtImage)
        if cover_img is not None:
            pix = QPixmap.fromImage(cover_img)
            if not pix.isNull():
                self._current_cover = pix
                self.cover_lbl.setPixmap(
                    pix.scaled(210, 210, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                )
                from PySide6.QtCore import QBuffer, QIODevice

                buf = QBuffer()
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                pix.save(buf, "PNG")
                c1, c2 = extract_adaptive_colors(bytes(buf.data()), is_dark=self.theme.is_dark)
                self.canvas.set_adaptive_colors(c1, c2)
                self.visualizer.set_accent(c1)

        self._sync_external_views()

    def _sync_external_views(self) -> None:
        playing = self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        title = self.track_title.text()
        sub = self.track_artist.text()
        self.tray_popup.update_builtin(title, sub, playing, self._current_cover, has_media=(self._current_index >= 0))
        self.pip_win.set_media_info(title, sub, self._is_video, playing, self._current_cover)

    def open_equalizer(self) -> None:
        dlg = EqualizerDialog(
            theme=self.theme,
            current_speed=self._playback_speed,
            eq_values=self._eq_values,
            current_device=self.audio_output.device(),
            parent=self,
        )
        dlg.setStyleSheet(build_stylesheet(self.theme))
        dlg.speed_changed.connect(self._set_speed)
        dlg.audio_device_changed.connect(lambda dev: self._switch_audio_device(dev, manual=True))
        dlg.exec()
        self._eq_values = dlg.eq_values

    def _set_speed(self, speed: float) -> None:
        self._playback_speed = speed
        self.player.setPlaybackRate(speed)

    def enter_pip(self) -> None:
        if self._is_video:
            self.player.setVideoSink(self.pip_win.video_widget.sink)
        self._sync_external_views()
        self.hide()
        self.pip_win.animate_show()

    def exit_pip(self) -> None:
        self.pip_win.hide()
        if self._is_video:
            self.player.setVideoSink(self.video_widget.sink)
        self.animate_restore()

    def _toggle_maximize(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        target_max = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

        if self._geom_anim is not None:
            self._geom_anim.stop()

        if self.isMaximized():
            restore_rect = self._normal_geom or QRect(
                target_max.center().x() - 520,
                target_max.center().y() - 325,
                1040,
                650,
            )
            self.showNormal()
            self.setGeometry(target_max)
            self._geom_anim = QPropertyAnimation(self, b"geometry")
            self._geom_anim.setDuration(230)
            self._geom_anim.setStartValue(target_max)
            self._geom_anim.setEndValue(restore_rect)
            self._geom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._geom_anim.start()
        else:
            self._normal_geom = self.geometry()
            self._geom_anim = QPropertyAnimation(self, b"geometry")
            self._geom_anim.setDuration(230)
            self._geom_anim.setStartValue(self._normal_geom)
            self._geom_anim.setEndValue(target_max)
            self._geom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._geom_anim.finished.connect(self.showMaximized)
            self._geom_anim.start()

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.titlebar_widget.show()
            self.playlist_card.show()
            self._root_layout.setContentsMargins(14, 14, 14, 14)
            self._root_layout.setSpacing(14)
            self.showNormal()
        else:
            self.titlebar_widget.hide()
            self.playlist_card.hide()
            self._root_layout.setContentsMargins(8, 8, 8, 8)
            self._root_layout.setSpacing(8)
            self.showFullScreen()

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        self.add_media_paths(paths, auto_play=(self._current_index == -1))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 56:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos and event.buttons() == Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
