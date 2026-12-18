"""Windows Core Audio helper to switch the system-wide default playback device (for browsers & apps)."""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, Structure, byref, c_int, c_uint, c_ulong, c_void_p, c_wchar_p
from ctypes import wintypes


class GUID(Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", wintypes.BYTE * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "GUID":
        s = s.strip("{}").replace("-", "")
        d1 = int(s[0:8], 16)
        d2 = int(s[8:12], 16)
        d3 = int(s[12:16], 16)
        d4 = (wintypes.BYTE * 8)(*[int(s[16 + i * 2 : 18 + i * 2], 16) for i in range(8)])
        return cls(d1, d2, d3, d4)


class PROPERTYKEY(Structure):
    _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]


class PROPVARIANT(Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("wReserved1", wintypes.WORD),
        ("wReserved2", wintypes.WORD),
        ("wReserved3", wintypes.WORD),
        ("pwszVal", c_wchar_p),
        ("pad", c_void_p),
    ]


CLSID_MMDeviceEnumerator = GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")

CLSID_PolicyConfigClient = GUID.from_str("{870af99c-171d-4f9e-af0d-e63df40c2bc9}")
IID_IPolicyConfig = GUID.from_str("{f8679f50-850a-41cf-9c72-430f290290c8}")
IID_IPolicyConfigVista = GUID.from_str("{568b9108-44bf-40b4-9006-86afe5b5a620}")

PKEY_Device_FriendlyName = PROPERTYKEY(
    GUID.from_str("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14
)

CLSCTX_ALL = 0x17
E_RENDER = 0
DEVICE_STATE_ACTIVE = 0x00000001
STGM_READ = 0
VT_LPWSTR = 31


def _vtbl_fn(obj_ptr: c_void_p, index: int, restype, *argtypes):
    vtbl = ctypes.cast(obj_ptr, POINTER(POINTER(c_void_p))).contents
    fn_type = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    return fn_type(vtbl[index])


def _release(obj_ptr: c_void_p) -> None:
    if obj_ptr:
        try:
            _vtbl_fn(obj_ptr, 2, c_ulong)(obj_ptr)
        except Exception:
            pass


def _find_endpoint_id(ole32, device_id_hint: str, description_hint: str) -> str:
    """Resolve the Windows WASAPI endpoint ID matching QAudioDevice id or description."""
    enum_ptr = c_void_p()
    hr = ole32.CoCreateInstance(
        byref(CLSID_MMDeviceEnumerator),
        None,
        CLSCTX_ALL,
        byref(IID_IMMDeviceEnumerator),
        byref(enum_ptr),
    )
    if hr != 0 or not enum_ptr:
        return device_id_hint

    coll_ptr = c_void_p()
    try:
        # IMMDeviceEnumerator::EnumAudioEndpoints (vtable 3)
        hr = _vtbl_fn(enum_ptr, 3, c_int, c_uint, c_uint, POINTER(c_void_p))(
            enum_ptr, E_RENDER, DEVICE_STATE_ACTIVE, byref(coll_ptr)
        )
        if hr != 0 or not coll_ptr:
            return device_id_hint

        count = c_uint(0)
        _vtbl_fn(coll_ptr, 3, c_int, POINTER(c_uint))(coll_ptr, byref(count))

        desc_low = (description_hint or "").strip().lower()
        id_low = (device_id_hint or "").strip().lower()
        matched_by_name = ""

        for i in range(count.value):
            dev_ptr = c_void_p()
            if _vtbl_fn(coll_ptr, 4, c_int, c_uint, POINTER(c_void_p))(coll_ptr, i, byref(dev_ptr)) != 0:
                continue
            try:
                ep_id_ptr = c_wchar_p()
                ep_id = ""
                if _vtbl_fn(dev_ptr, 5, c_int, POINTER(c_wchar_p))(dev_ptr, byref(ep_id_ptr)) == 0 and ep_id_ptr.value:
                    ep_id = ep_id_ptr.value
                    ole32.CoTaskMemFree(ep_id_ptr)

                if ep_id and id_low and (ep_id.lower() == id_low or id_low in ep_id.lower()):
                    return ep_id

                # Fallback: match by PKEY_Device_FriendlyName
                prop_ptr = c_void_p()
                if _vtbl_fn(dev_ptr, 4, c_int, c_uint, POINTER(c_void_p))(dev_ptr, STGM_READ, byref(prop_ptr)) == 0 and prop_ptr:
                    try:
                        pv = PROPVARIANT()
                        if _vtbl_fn(prop_ptr, 5, c_int, POINTER(PROPERTYKEY), POINTER(PROPVARIANT))(
                            prop_ptr, byref(PKEY_Device_FriendlyName), byref(pv)
                        ) == 0:
                            if pv.vt == VT_LPWSTR and pv.pwszVal:
                                fname = pv.pwszVal.strip().lower()
                                if desc_low and (fname == desc_low or desc_low in fname or fname in desc_low):
                                    matched_by_name = ep_id
                            ole32.PropVariantClear(byref(pv))
                    finally:
                        _release(prop_ptr)
            finally:
                _release(dev_ptr)

        if matched_by_name:
            return matched_by_name
    finally:
        _release(coll_ptr)
        _release(enum_ptr)

    return device_id_hint


def set_system_default_audio_device(device_id_hint: str, description_hint: str = "") -> bool:
    """Switch the Windows default audio playback endpoint so browsers & other apps switch too."""
    if sys.platform != "win32":
        return False

    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED

    endpoint_id = _find_endpoint_id(ole32, device_id_hint, description_hint)
    if not endpoint_id:
        return False

    for iid in (IID_IPolicyConfig, IID_IPolicyConfigVista):
        policy_ptr = c_void_p()
        hr = ole32.CoCreateInstance(
            byref(CLSID_PolicyConfigClient),
            None,
            CLSCTX_ALL,
            byref(iid),
            byref(policy_ptr),
        )
        if hr == 0 and policy_ptr:
            try:
                # IPolicyConfig::SetDefaultEndpoint (vtable 13) for roles:
                # 0 = eConsole, 1 = eMultimedia, 2 = eCommunications
                set_def = _vtbl_fn(policy_ptr, 13, c_int, c_wchar_p, c_int)
                ok = True
                for role in (0, 1, 2):
                    if set_def(policy_ptr, endpoint_id, role) != 0:
                        ok = False
                if ok:
                    return True
            finally:
                _release(policy_ptr)

    return False
