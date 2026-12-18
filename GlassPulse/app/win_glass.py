"""Windows 11 DWM Liquid Glass helper and window/browser-tab activation utility."""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, byref, c_int, c_ulong, c_void_p, wintypes

from app.win_audio import GUID, _release, _vtbl_fn

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_SYSTEMBACKDROP_TYPE = 38

DWMWCP_DONOTROUND = 1
DWMSBT_TRANSIENTWINDOW = 3  # Acrylic

CLSID_CUIAutomation = GUID.from_str("{ff48dba4-60ef-4201-aa87-54103eef594e}")
IID_IUIAutomation = GUID.from_str("{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}")
UIA_TabItemControlTypeId = 50019
UIA_DocumentControlTypeId = 50030
UIA_SelectionItemPatternId = 10010

BROWSER_KEYS = ("msedge", "chrome", "firefox", "opera", "brave", "yandex")


def apply_windows_glass(hwnd: int, dark: bool = True, acrylic_tint: int | None = None) -> None:
    """Apply native Windows 11 Acrylic with square corners."""
    if sys.platform != "win32" or not hwnd:
        return

    try:
        build = sys.getwindowsversion().build
    except Exception:
        build = 0

    if build < 22000:
        return

    try:
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1 if dark else 0)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark_val),
            ctypes.sizeof(dark_val),
        )

        corner_val = ctypes.c_int(DWMWCP_DONOTROUND)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner_val),
            ctypes.sizeof(corner_val),
        )

        backdrop_val = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
        dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_SYSTEMBACKDROP_TYPE,
            ctypes.byref(backdrop_val),
            ctypes.sizeof(backdrop_val),
        )
    except Exception:
        pass


def _activate_hwnd(user32, hwnd: int) -> None:
    SW_RESTORE = 9
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)


def _select_browser_tab_uia(hwnd: int, title_hint: str) -> bool:
    """Find and select a browser tab whose title matches title_hint via UI Automation."""
    if not title_hint:
        return False
    ole32 = ctypes.windll.ole32
    oleaut32 = ctypes.windll.oleaut32
    ole32.CoInitializeEx(None, 0x2)

    uia = c_void_p()
    hr = ole32.CoCreateInstance(
        byref(CLSID_CUIAutomation),
        None,
        0x17,  # CLSCTX_ALL
        byref(IID_IUIAutomation),
        byref(uia),
    )
    if hr != 0 or not uia:
        return False

    needle = title_hint.strip().lower()[:24]
    words = [w for w in needle.split() if len(w) >= 3][:3]
    walker = c_void_p()
    root_el = c_void_p()
    try:
        # IUIAutomation::get_ControlViewWalker (vtable 14)
        if _vtbl_fn(uia, 14, c_int, POINTER(c_void_p))(uia, byref(walker)) != 0 or not walker:
            return False
        # IUIAutomation::ElementFromHandle (vtable 6)
        if _vtbl_fn(uia, 6, c_int, wintypes.HWND, POINTER(c_void_p))(uia, wintypes.HWND(hwnd), byref(root_el)) != 0 or not root_el:
            return False

        get_first_child = _vtbl_fn(walker, 4, c_int, c_void_p, POINTER(c_void_p))
        get_next_sib = _vtbl_fn(walker, 6, c_int, c_void_p, POINTER(c_void_p))

        visited = 0

        def _walk(el: c_void_p, depth: int) -> bool:
            nonlocal visited
            visited += 1
            if visited > 350 or depth > 8:
                return False

            ctype = c_int(0)
            _vtbl_fn(el, 21, c_int, POINTER(c_int))(el, byref(ctype))

            if ctype.value == UIA_DocumentControlTypeId:
                return False

            if ctype.value == UIA_TabItemControlTypeId:
                bstr_name = c_void_p()
                if _vtbl_fn(el, 23, c_int, POINTER(c_void_p))(el, byref(bstr_name)) == 0 and bstr_name:
                    name = (ctypes.wstring_at(bstr_name.value) or "").lower()
                    oleaut32.SysFreeString(bstr_name)
                    matched = needle in name or (words and all(w in name for w in words))
                    if matched:
                        pat = c_void_p()
                        if _vtbl_fn(el, 16, c_int, c_int, POINTER(c_void_p))(
                            el, UIA_SelectionItemPatternId, byref(pat)
                        ) == 0 and pat:
                            try:
                                _vtbl_fn(pat, 3, c_int)(pat)  # Select()
                                return True
                            finally:
                                _release(pat)
                return False

            child = c_void_p()
            if get_first_child(walker, el, byref(child)) == 0 and child:
                cur = child
                while cur:
                    if _walk(cur, depth + 1):
                        _release(cur)
                        return True
                    nxt = c_void_p()
                    get_next_sib(walker, cur, byref(nxt))
                    _release(cur)
                    cur = nxt
            return False

        return _walk(root_el, 0)
    except Exception:
        return False
    finally:
        _release(root_el)
        _release(walker)
        _release(uia)


def focus_app_window(aumid: str, title_hint: str = "") -> bool:
    """Find and bring to foreground the Windows app window (and exact browser tab) for SMTC."""
    if sys.platform != "win32":
        return False

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    low_aumid = (aumid or "").lower()
    is_browser = any(bk in low_aumid for bk in BROWSER_KEYS)

    proc_hints = []
    for key, exes in [
        ("msedge", ["msedge"]),
        ("chrome", ["chrome"]),
        ("firefox", ["firefox"]),
        ("opera", ["opera"]),
        ("brave", ["brave"]),
        ("spotify", ["spotify"]),
        ("telegram", ["telegram"]),
        ("yandex", ["yandex"]),
        ("vlc", ["vlc"]),
        ("discord", ["discord"]),
        ("zune", ["microsoft.media.player", "mediaplayer", "zune"]),
        ("mediaplayer", ["microsoft.media.player", "mediaplayer"]),
        ("wmplayer", ["wmplayer"]),
        ("foobar2000", ["foobar2000"]),
        ("applemusic", ["applemusic"]),
        ("itunes", ["itunes"]),
    ]:
        if key in low_aumid:
            proc_hints.extend(exes)

    if not proc_hints:
        raw = low_aumid.split("!")[0].split(".")[-1].replace(".exe", "")
        if raw:
            proc_hints.append(raw)

    title_low = (title_hint or "").lower()[:24]
    candidates: list[tuple[int, int]] = []  # (score, hwnd)

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _get_proc_name(pid: int) -> str:
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not hproc:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                return buf.value.lower()
        finally:
            kernel32.CloseHandle(hproc)
        return ""

    def _enum_cb(hwnd: int, _lparam: int) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True

        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        wtitle = buf.value.lower()

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pname = _get_proc_name(pid.value)

        score = 0
        if any(h in pname for h in proc_hints):
            score += 10
        elif any(h in wtitle for h in proc_hints):
            score += 5

        if score > 0 and title_low and title_low in wtitle:
            score += 20

        if score > 0:
            candidates.append((score, hwnd))
        return True

    user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)
    if not candidates:
        return False

    candidates.sort(key=lambda x: x[0], reverse=True)

    # If exact window title already matches (e.g. active browser tab or native player)
    if candidates[0][0] >= 25:
        _activate_hwnd(user32, candidates[0][1])
        return True

    # For browsers, search background tabs across candidate windows via UI Automation
    if is_browser and title_hint:
        for _score, hwnd in candidates:
            if _select_browser_tab_uia(hwnd, title_hint):
                _activate_hwnd(user32, hwnd)
                return True

    _activate_hwnd(user32, candidates[0][1])
    return True
