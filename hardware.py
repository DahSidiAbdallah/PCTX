"""What this PC has that matters for PCSX2 settings: the graphics card (how
far games can be upscaled) and connected game controllers. Read from the
registry and the XInput / WinMM APIs, so it's quick and needs nothing extra."""
from __future__ import annotations

import ctypes
import os
import re
from dataclasses import dataclass
from typing import List, Optional

TIER_HIGH, TIER_MID, TIER_LOW = "high", "mid", "low"
TIER_LABEL = {TIER_HIGH: "a fast graphics card", TIER_MID: "a mid-range graphics card",
              TIER_LOW: "integrated or older graphics"}

_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


@dataclass
class Gpu:
    name: str
    vram_mb: int = 0

    @property
    def tier(self) -> str:
        return gpu_tier(self.name, self.vram_mb)


def gpus() -> List[Gpu]:
    """Display adapters Windows knows about (virtual/remote ones left out)."""
    out: List[Gpu] = []
    try:
        import winreg
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS)
    except (ImportError, OSError):
        return out
    with root:
        for i in range(winreg.QueryInfoKey(root)[0]):
            sub = winreg.EnumKey(root, i)
            if not sub.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub) as k:
                    name = str(winreg.QueryValueEx(k, "DriverDesc")[0])
                    vram = 0
                    for value in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                        try:
                            raw = winreg.QueryValueEx(k, value)[0]
                            vram = int.from_bytes(raw, "little") if isinstance(raw, bytes) else int(raw)
                            break
                        except OSError:
                            continue
            except OSError:
                continue
            if re.search(r"basic display|remote|virtual|parsec|meta|citrix|hyper-v|idd|spacedesk", name, re.I):
                continue
            out.append(Gpu(name=name, vram_mb=vram // (1024 * 1024)))
    # the dedicated card first
    out.sort(key=lambda g: ({TIER_HIGH: 0, TIER_MID: 1, TIER_LOW: 2}[g.tier], -g.vram_mb))
    return out


def best_gpu() -> Optional[Gpu]:
    g = gpus()
    return g[0] if g else None


def gpu_tier(name: str, vram_mb: int = 0) -> str:
    """Rough class of a graphics card for PCSX2's hardware renderer."""
    n = (name or "").lower()
    if re.search(r"rtx\s?(20[6-8]0|30[6-9]0|40[6-9]0|50\d0)|rx\s?(6[6-9]\d0|7[6-9]\d0|9\d{3})|arc\s?b5|arc\s?a7", n):
        return TIER_HIGH
    if re.search(r"rtx\s?(2050|3050|4050)|gtx\s?(10[6-8]0|16\d0|9[78]0)|rx\s?(5[5-9]\d|5[5-7]00|6[45]00|7600)|"
                 r"vega\s?(56|64)|arc\s?a[35]|radeon\s?(780m|880m|890m)", n):
        return TIER_MID
    if re.search(r"intel|uhd|iris|hd graphics|vega\s?\d\b|radeon\(tm\) graphics|radeon graphics|gt\s?\d{3,4}|"
                 r"mx\s?\d{3}|gtx\s?(7\d0|9[56]0|10[35]0)", n):
        return TIER_LOW
    if vram_mb >= 7000:
        return TIER_HIGH
    if vram_mb >= 3500:
        return TIER_MID
    return TIER_LOW


# ---------------------------------------------------------------- controllers
class _XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_uint32), ("wButtons", ctypes.c_uint16),
                ("bLeftTrigger", ctypes.c_uint8), ("bRightTrigger", ctypes.c_uint8),
                ("sThumbLX", ctypes.c_int16), ("sThumbLY", ctypes.c_int16),
                ("sThumbRX", ctypes.c_int16), ("sThumbRY", ctypes.c_int16)]


class _JOYINFOEX(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in ("dwSize", "dwFlags", "dwXpos", "dwYpos", "dwZpos", "dwRpos",
                                               "dwUpos", "dwVpos", "dwButtons", "dwButtonNumber", "dwPOV",
                                               "dwReserved1", "dwReserved2")]


def controllers() -> dict:
    """{'xinput': n, 'other': n}: Xbox-style pads, and other game controllers
    (DualShock/DualSense, generic USB pads) seen through WinMM."""
    xinput = other = 0
    if os.name != "nt":
        return {"xinput": 0, "other": 0}
    try:
        xi = None
        for dll in ("xinput1_4", "xinput1_3", "xinput9_1_0"):
            try:
                xi = getattr(ctypes.windll, dll)
                break
            except OSError:
                continue
        if xi is not None:
            for i in range(4):
                st = _XINPUT_STATE()
                if xi.XInputGetState(i, ctypes.byref(st)) == 0:
                    xinput += 1
    except Exception:
        pass
    try:
        winmm = ctypes.windll.winmm
        n = winmm.joyGetNumDevs()
        joys = 0
        for i in range(min(n, 16)):
            info = _JOYINFOEX()
            info.dwSize = ctypes.sizeof(_JOYINFOEX)
            info.dwFlags = 0xFF   # JOY_RETURNALL
            if winmm.joyGetPosEx(i, ctypes.byref(info)) == 0:
                joys += 1
        other = max(0, joys - xinput)   # XInput pads show up in WinMM too
    except Exception:
        pass
    return {"xinput": xinput, "other": other}


def has_controller() -> bool:
    c = controllers()
    return bool(c["xinput"] or c["other"])
