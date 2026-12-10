"""Shrinking disc images to CHD, a compressed format PCSX2 plays directly.
Conversion is done by chdman, the official converter from the MAME project
(PCTX doesn't ship it; it finds it or the user points to it). Qt-free.

* DVD games (.iso) -> `chdman createdvd`
* CD games (.cue/.bin, or a lone .bin, which gets a .cue written for it)
  -> `chdman createcd`
* Every result is checked with `chdman verify` before anything else happens.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import Callable, Iterable, List, Optional

import disc

CHDMAN_PAGE = "https://www.mamedev.org/release.html"
CONVERTIBLE = (".iso", ".bin", ".cue", ".img")
_PROGRESS = re.compile(r"(\d+(?:\.\d+)?)% complete")
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def find_chdman(extra_dirs: Iterable[str] = ()) -> Optional[str]:
    for d in list(extra_dirs) + [os.path.join(os.path.expanduser("~"), ".pcsx2_manager", "tools")]:
        if not d:
            continue
        p = d if d.lower().endswith(".exe") else os.path.join(d, "chdman.exe")
        if os.path.isfile(p):
            return p
    return shutil.which("chdman")


def can_convert(path: str) -> bool:
    return bool(path) and os.path.isfile(path) and path.lower().endswith(CONVERTIBLE)


def target_path(path: str) -> str:
    return os.path.splitext(path)[0] + ".chd"


def _cue_for_bin(bin_path: str) -> Optional[str]:
    """A .cue sitting next to a .bin, or one written for a single-track bin."""
    for cand in (os.path.splitext(bin_path)[0] + ".cue",):
        if os.path.isfile(cand):
            return cand
    try:
        r = disc._Reader(bin_path)
        kind, offset = r.kind, r.raw_offset
        r.close()
    except Exception:
        return None
    if kind != "raw":
        return None
    mode = "MODE2/2352" if offset == 24 else "MODE1/2352"
    cue = os.path.splitext(bin_path)[0] + ".pctx.cue"
    with open(cue, "w", encoding="utf-8") as f:
        f.write(f'FILE "{os.path.basename(bin_path)}" BINARY\n  TRACK 01 {mode}\n    INDEX 01 00:00:00\n')
    return cue


def command(chdman: str, src: str, dst: str) -> Optional[List[str]]:
    low = src.lower()
    if low.endswith(".iso"):
        return [chdman, "createdvd", "-i", src, "-o", dst]
    if low.endswith(".cue"):
        return [chdman, "createcd", "-i", src, "-o", dst]
    if low.endswith((".bin", ".img")):
        cue = _cue_for_bin(src)
        if cue:
            return [chdman, "createcd", "-i", cue, "-o", dst]
        # a .bin that's really a 2048-byte-sector DVD image
        return [chdman, "createdvd", "-i", src, "-o", dst]
    return None


def _run(cmd: List[str], on_percent: Callable[[float], None], cancelled: Callable[[], bool]) -> int:
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=_NO_WINDOW)
    buf = b""
    while True:
        if cancelled():
            p.kill()
            p.wait()
            return -1
        ch = p.stdout.read(1)
        if not ch:
            break
        if ch in (b"\r", b"\n"):
            m = _PROGRESS.search(buf.decode("ascii", "ignore"))
            if m:
                on_percent(float(m.group(1)))
            buf = b""
        else:
            buf += ch
    return p.wait()


class ChdError(Exception):
    pass


def convert(chdman: str, src: str, on_percent: Callable[[float], None] = lambda _p: None,
            cancelled: Callable[[], bool] = lambda: False) -> str:
    """Convert `src` and verify the result. Returns the .chd path. The original
    is left in place; the caller decides what happens to it."""
    dst = target_path(src)
    if os.path.exists(dst):
        raise ChdError(f"{os.path.basename(dst)} already exists.")
    cmd = command(chdman, src, dst)
    if not cmd:
        raise ChdError("This kind of disc image can't be converted.")
    try:
        code = _run(cmd, lambda p: on_percent(p * 0.85), cancelled)
        if code != 0:
            raise ChdError("Cancelled." if code == -1 else f"chdman stopped with error {code}.")
        on_percent(85.0)
        code = _run([chdman, "verify", "-i", dst], lambda p: on_percent(85 + p * 0.15), cancelled)
        if code != 0:
            raise ChdError("Cancelled." if code == -1 else "The new CHD didn't pass chdman's check.")
    except Exception:
        try:
            os.remove(dst)
        except OSError:
            pass
        raise
    finally:
        cue = os.path.splitext(src)[0] + ".pctx.cue"
        if os.path.isfile(cue):
            try:
                os.remove(cue)
            except OSError:
                pass
    on_percent(100.0)
    return dst


def related_files(src: str) -> List[str]:
    """The original image and its companions (a .cue and the .bin files it lists)."""
    out = [src]
    if src.lower().endswith(".cue"):
        try:
            text = open(src, encoding="utf-8", errors="ignore").read()
            for name in re.findall(r'FILE\s+"([^"]+)"', text, re.I):
                p = os.path.join(os.path.dirname(src), name)
                if os.path.isfile(p):
                    out.append(p)
        except OSError:
            pass
    elif src.lower().endswith(".bin"):
        cue = os.path.splitext(src)[0] + ".cue"
        if os.path.isfile(cue):
            out.append(cue)
    return out


def to_recycle_bin(paths: List[str]) -> bool:
    """Move files to the Windows Recycle Bin (so they can be restored)."""
    if os.name != "nt" or not paths:
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    FO_DELETE, FOF_ALLOWUNDO, FOF_NOCONFIRMATION, FOF_SILENT, FOF_NOERRORUI = 3, 0x40, 0x10, 0x4, 0x400
    op = SHFILEOPSTRUCTW(wFunc=FO_DELETE, pFrom="\0".join(os.path.abspath(p) for p in paths) + "\0\0",
                         fFlags=FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted
