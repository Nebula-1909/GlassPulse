"""GlassPulse — Modern Liquid Glass Media Player for Windows."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

from app.main_window import GlassPulseWindow
from app.smtc_monitor import SMTCMonitor, SystemMediaSession
from app.theme import DARK_GLASS, build_stylesheet
from app.tray_popup import TrayController, TrayMediaPopup

SINGLE_INSTANCE_KEY = "GlassPulse_SingleInstance_Socket_v1"


class NoFocusStyle(QProxyStyle):
    """Suppresses Windows/Qt dotted focus rectangles on all buttons and controls."""

    def drawPrimitive(self, element, option, painter, widget=None):
        if element == QStyle.PrimitiveElement.PE_FrameFocusRect:
            return
        super().drawPrimitive(element, option, painter, widget)


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def notify_existing_instance(cli_files: list[str]) -> bool:
    """If GlassPulse is already running (e.g. in tray), send SHOW/files and return True."""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if socket.waitForConnected(250):
        payload = json.dumps({"action": "show", "files": cli_files}).encode("utf-8")
        socket.write(payload)
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def main() -> int:
    cli_files = [str(Path(arg).resolve()) for arg in sys.argv[1:] if Path(arg).exists()]

    app = QApplication(sys.argv)

    # Single-instance check: if already running in tray, restore it instead of opening a second window
    if notify_existing_instance(cli_files):
        return 0

    app.setStyle(NoFocusStyle("Fusion"))
    app.setApplicationName("GlassPulse")
    app.setOrganizationName("GlassPulse")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(build_stylesheet(DARK_GLASS))

    icon_file = resource_path("assets/icon.png")
    app_icon = QIcon(str(icon_file)) if icon_file.exists() else QIcon()
    app.setWindowIcon(app_icon)

    tray_popup = TrayMediaPopup(theme=DARK_GLASS)
    window = GlassPulseWindow(tray_popup=tray_popup, app_icon=app_icon)

    smtc = SMTCMonitor()
    smtc.sessions_updated.connect(tray_popup.update_smtc_sessions)
    smtc.sessions_updated.connect(window.update_smtc_mirror)
    tray_popup.smtc_command.connect(smtc.send_command)
    window.smtc_command.connect(smtc.send_command)
    tray_popup.popup_opened.connect(smtc.request_refresh)

    tray_popup.builtin_play_pause.connect(window.toggle_play_pause)
    tray_popup.builtin_next.connect(window.next_track)
    tray_popup.builtin_prev.connect(window.prev_track)

    def show_main() -> None:
        if window.pip_win.isVisible():
            window.exit_pip()
        else:
            window.animate_restore()

    def quit_app() -> None:
        smtc.stop()
        server.close()
        app.quit()

    # Local server to listen for re-launches while in tray
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server = QLocalServer()
    server.listen(SINGLE_INSTANCE_KEY)

    def on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if not conn:
            return
        conn.waitForReadyRead(250)
        raw = bytes(conn.readAll()).decode("utf-8", errors="ignore")
        conn.close()
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {}
        files = [Path(f) for f in data.get("files", []) if Path(f).exists()]
        if files:
            window.add_media_paths(files, auto_play=True)
        show_main()

    server.newConnection.connect(on_new_connection)

    tray_popup.open_main_requested.connect(show_main)
    tray = TrayController(app_icon, tray_popup, on_open_main=show_main, on_quit=quit_app)

    def update_tray_tooltip(sessions: list[SystemMediaSession]) -> None:
        playing = [s for s in sessions if s.is_playing]
        if playing:
            s = playing[0]
            tray.set_tooltip(f"GlassPulse • {s.app_name}: {s.title}")
        else:
            tray.set_tooltip("GlassPulse — Медиаплеер")

    smtc.sessions_updated.connect(update_tray_tooltip)
    smtc.start()

    if cli_files:
        window.add_media_paths([Path(f) for f in cli_files], auto_play=True)

    window.animate_restore()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
