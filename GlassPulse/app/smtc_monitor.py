"""Windows System Media Transport Controls (SMTC) monitor & low-latency controller."""

from __future__ import annotations

import asyncio
import sys
import threading
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QObject, Signal

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
    )
    from winrt.windows.storage.streams import DataReader, Buffer, InputStreamOptions

    HAS_WINRT = True
except ImportError:
    HAS_WINRT = False


APP_NAME_MAP = {
    "chrome": "Google Chrome",
    "msedge": "Microsoft Edge",
    "firefox": "Firefox",
    "opera": "Opera",
    "brave": "Brave",
    "spotify": "Spotify",
    "telegram": "Telegram",
    "yandex": "Яндекс Музыка",
    "vlc": "VLC",
    "foobar2000": "foobar2000",
    "discord": "Discord",
    "itunes": "Apple Music / iTunes",
    "applemusic": "Apple Music",
    "wmplayer": "Windows Media Player",
    "zune": "Медиаплеер Windows",
}


def friendly_app_name(aumid: str) -> str:
    low = (aumid or "").lower()
    for key, label in APP_NAME_MAP.items():
        if key in low:
            return label
    clean = (aumid or "Windows Media").split("!")[0].split(".")[-1]
    if clean.endswith(".exe"):
        clean = clean[:-4]
    return clean.capitalize() or "Windows Media"


@dataclass
class SystemMediaSession:
    session_id: str
    app_name: str
    title: str
    artist: str
    album: str
    is_playing: bool
    thumbnail_bytes: bytes = b""
    media_type: str = "media"
    aumid: str = ""


class SMTCMonitor(QObject):
    """Polls Windows SMTC in a dedicated asyncio thread with thumbnail caching and instant wake."""

    sessions_updated = Signal(list)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._wake_event: Optional[asyncio.Event] = None
        self._manager = None
        self._sessions_cache: dict[str, object] = {}
        self._thumb_cache: dict[tuple[str, str, str], bytes] = {}

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._loop and self._loop.is_running():
            if self._wake_event:
                self._loop.call_soon_threadsafe(self._wake_event.set)
            self._loop.call_soon_threadsafe(self._loop.stop)

    def _run_loop(self) -> None:
        if sys.platform != "win32" or not HAS_WINRT:
            return
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._wake_event = asyncio.Event()
        try:
            self._loop.run_until_complete(self._poll_loop())
        except Exception:
            pass
        finally:
            self._loop.close()

    async def _read_thumbnail(self, thumb_ref) -> bytes:
        if not thumb_ref:
            return b""
        try:
            stream = await thumb_ref.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 4 * 1024 * 1024:
                return b""
            buf = Buffer(size)
            await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
            reader = DataReader.from_buffer(buf)
            data = bytearray(size)
            reader.read_bytes(data)
            return bytes(data)
        except Exception:
            return b""

    async def _poll_loop(self) -> None:
        try:
            self._manager = await SessionManager.request_async()
        except Exception:
            return

        while self._running:
            try:
                raw_sessions = self._manager.get_sessions()
                result: list[SystemMediaSession] = []
                new_cache: dict[str, object] = {}

                for idx, session in enumerate(raw_sessions):
                    try:
                        aumid = session.source_app_user_model_id or f"session_{idx}"
                        if "glasspulse" in aumid.lower():
                            continue

                        info = session.get_playback_info()
                        is_playing = info.playback_status == PlaybackStatus.PLAYING

                        props = await session.try_get_media_properties_async()
                        title = (props.title or "").strip() if props else ""
                        artist = (props.artist or "").strip() if props else ""
                        album = (props.album_title or "").strip() if props else ""

                        if not title and not artist:
                            if not is_playing:
                                continue
                            title = friendly_app_name(aumid)

                        cache_key = (aumid, title, artist)
                        if cache_key in self._thumb_cache:
                            thumb_bytes = self._thumb_cache[cache_key]
                        else:
                            thumb_bytes = b""
                            if props and props.thumbnail:
                                thumb_bytes = await self._read_thumbnail(props.thumbnail)
                            self._thumb_cache[cache_key] = thumb_bytes

                        sid = f"{aumid}::{idx}"
                        new_cache[sid] = session
                        result.append(
                            SystemMediaSession(
                                session_id=sid,
                                app_name=friendly_app_name(aumid),
                                title=title or "Без названия",
                                artist=artist or friendly_app_name(aumid),
                                album=album,
                                is_playing=is_playing,
                                thumbnail_bytes=thumb_bytes,
                                aumid=aumid,
                            )
                        )
                    except Exception:
                        continue

                self._sessions_cache = new_cache
                self.sessions_updated.emit(result)
            except Exception:
                pass

            if self._wake_event:
                self._wake_event.clear()
                try:
                    await asyncio.wait_for(self._wake_event.wait(), timeout=1.2)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(1.2)

    def send_command(self, session_id: str, command: str) -> None:
        """Send 'play_pause', 'next', or 'prev' immediately and wake poll loop."""
        if not self._loop or not self._running:
            return
        session = self._sessions_cache.get(session_id)
        if not session:
            return

        async def _exec() -> None:
            try:
                if command == "play_pause":
                    await session.try_toggle_play_pause_async()
                elif command == "next":
                    await session.try_skip_next_async()
                elif command == "prev":
                    await session.try_skip_previous_async()
                await asyncio.sleep(0.08)
                if self._wake_event:
                    self._wake_event.set()
            except Exception:
                pass

        asyncio.run_coroutine_threadsafe(_exec(), self._loop)

    def request_refresh(self) -> None:
        """Wake the poll loop immediately (e.g. when tray popup opens)."""
        if self._loop and self._running and self._wake_event:
            self._loop.call_soon_threadsafe(self._wake_event.set)
