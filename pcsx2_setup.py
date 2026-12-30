"""Finding PCSX2 and checking it's ready to play: the program, its data
folder, a BIOS, and how to launch a game. Qt-free so it can be tested and run
on a worker thread.

What PCSX2 2.x expects (from its source, pcsx2-qt/QtHost.cpp and
pcsx2/Pcsx2Config.cpp):

* The program is pcsx2-qt.exe (older builds: pcsx2.exe / pcsx2x64*.exe).
* A "portable.ini" next to it means all data lives in that folder; otherwise
  it's Documents\\PCSX2 on Windows.
* BIOS images go in <data>/bios; the one in use is [Filenames] BIOS in
  <data>/inis/PCSX2.ini.
* Command line: `pcsx2-qt.exe [options] -- <disc image>`. Useful options are
  -fullscreen, -batch (close PCSX2 when the game stops), -nogui (no main
  window), -fastboot and -slowboot.
"""
from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

EXE_NAMES = ("pcsx2-qt.exe", "pcsx2-qtx64.exe", "pcsx2-qtx64-avx2.exe", "pcsx2.exe", "pcsx2x64.exe",
             "pcsx2x64-avx2.exe")
# A real PS2 BIOS dump is 4 MB (some revisions 8 MB with the DVD player ROM).
BIOS_SIZES = (4 * 1024 * 1024, 8 * 1024 * 1024)
BIOS_EXTS = (".bin", ".rom0", ".rom", ".ps2", ".mec", ".nvm")


def _is_exe(path: str) -> bool:
    return os.path.isfile(path) and os.path.basename(path).lower() in EXE_NAMES


def exe_in_folder(folder: str) -> Optional[str]:
    """The PCSX2 program inside `folder` (a user may pick the folder instead)."""
    if not folder or not os.path.isdir(folder):
        return None
    for name in EXE_NAMES:
        p = os.path.join(folder, name)
        if os.path.isfile(p):
            return p
    try:
        for name in os.listdir(folder):
            if name.lower().startswith("pcsx2") and name.lower().endswith(".exe"):
                return os.path.join(folder, name)
    except OSError:
        pass
    return None


def _registry_locations() -> List[str]:
    """Install folders from Windows' "installed apps" list."""
    out: List[str] = []
    try:
        import winreg
    except ImportError:
        return out
    roots = [(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
             (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")]
    for hive, path in roots:
        try:
            key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        with key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                        name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                        if "pcsx2" not in name.lower():
                            continue
                        for value in ("InstallLocation", "DisplayIcon"):
                            try:
                                v = str(winreg.QueryValueEx(sub, value)[0]).strip('"').split(",")[0]
                                out.append(v if os.path.isdir(v) else os.path.dirname(v))
                            except OSError:
                                pass
                except OSError:
                    continue
    return out


def candidate_folders(extra: Iterable[str] = ()) -> List[str]:
    home = os.path.expanduser("~")
    env = os.environ
    folders = list(extra) + _registry_locations() + [
        os.path.join(env.get("ProgramFiles", r"C:\Program Files"), "PCSX2"),
        os.path.join(env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "PCSX2"),
        os.path.join(env.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local")), "Programs", "PCSX2"),
        os.path.join(home, "PCSX2"), r"C:\PCSX2", r"C:\Emulators\PCSX2", r"D:\PCSX2", r"D:\Emulators\PCSX2",
    ]
    # Portable copies often sit one level down in Downloads, Desktop or Documents.
    for base in ("Downloads", "Desktop", "Documents", "Games", "Emulators"):
        root = os.path.join(home, base)
        try:
            for name in os.listdir(root):
                if "pcsx2" in name.lower():
                    folders.append(os.path.join(root, name))
        except OSError:
            pass
    seen, out = set(), []
    for f in folders:
        k = os.path.normcase(os.path.abspath(f)) if f else ""
        if k and k not in seen:
            seen.add(k)
            out.append(f)
    return out


def find_pcsx2(extra: Iterable[str] = ()) -> List[str]:
    """Every PCSX2 program found in the usual places, best guess first."""
    found: List[str] = []
    for folder in candidate_folders(extra):
        exe = exe_in_folder(folder)
        if not exe:
            # a portable zip extracted into its own subfolder
            try:
                for sub in os.listdir(folder):
                    exe = exe_in_folder(os.path.join(folder, sub))
                    if exe:
                        break
            except OSError:
                pass
        if exe and exe not in found:
            found.append(exe)
    # pcsx2-qt first: older builds are rarely what someone wants today
    found.sort(key=lambda p: (0 if "qt" in os.path.basename(p).lower() else 1))
    return found


def data_dir_for(exe: str) -> Optional[str]:
    """The folder PCSX2 keeps its data in, for this program."""
    if exe:
        d = os.path.dirname(os.path.abspath(exe))
        if os.path.isfile(os.path.join(d, "portable.ini")) or os.path.isfile(os.path.join(d, "portable.txt")):
            return d
    docs = os.path.join(os.path.expanduser("~"), "Documents", "PCSX2")
    return docs if os.path.isdir(docs) else None


def ini_path(data_dir: str) -> str:
    return os.path.join(data_dir, "inis", "PCSX2.ini")


def read_ini_value(path: str, section: str, key: str) -> Optional[str]:
    cur = None
    try:
        with open(path, "r", encoding="utf-8-sig", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if s.startswith("[") and s.endswith("]"):
                    cur = s[1:-1].strip()
                elif cur == section and "=" in s and not s.startswith((";", "#")):
                    k, v = s.split("=", 1)
                    if k.strip() == key:
                        return v.strip()
    except OSError:
        return None
    return None


def _folder(data_dir: str, key: str, default: str) -> str:
    """A PCSX2 data subfolder, honouring a [Folders] override in PCSX2.ini."""
    v = read_ini_value(ini_path(data_dir), "Folders", key) if data_dir else None
    if v:
        return v if os.path.isabs(v) else os.path.join(data_dir, v)
    return os.path.join(data_dir, default)


def bios_dir(data_dir: str) -> str:
    return _folder(data_dir, "Bios", "bios")


def find_bios(data_dir: str) -> List[str]:
    """BIOS images in PCSX2's bios folder (by size and extension; PCSX2 itself
    checks the contents when it starts)."""
    d = bios_dir(data_dir) if data_dir else ""
    out = []
    try:
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            if os.path.isfile(p) and name.lower().endswith(BIOS_EXTS) and os.path.getsize(p) in BIOS_SIZES:
                out.append(p)
    except OSError:
        pass
    return out


@dataclass
class Readiness:
    exe: str = ""
    data_dir: str = ""
    has_ini: bool = False         # PCSX2 has been run (and set up) at least once
    bios: List[str] = field(default_factory=list)
    bios_selected: str = ""
    problems: List[str] = field(default_factory=list)

    @property
    def can_play(self) -> bool:
        return bool(self.exe) and os.path.isfile(self.exe) and not self.problems


def check(exe: str, data_dir: str) -> Readiness:
    """What's in place for playing games from PCTX, and what still isn't."""
    r = Readiness(exe=exe or "", data_dir=data_dir or "")
    if not exe or not os.path.isfile(exe):
        r.problems.append("PCSX2 isn't set yet. Choose the PCSX2 program (pcsx2-qt.exe).")
    if not data_dir or not os.path.isdir(data_dir):
        r.problems.append("PCSX2's data folder wasn't found. Start PCSX2 once so it creates it, or choose it.")
        return r
    ini = ini_path(data_dir)
    r.has_ini = os.path.isfile(ini)
    r.bios = find_bios(data_dir)
    r.bios_selected = read_ini_value(ini, "Filenames", "BIOS") or ""
    if not r.bios:
        r.problems.append("No PS2 BIOS found. PCSX2 needs a BIOS dumped from your own console; put it in "
                          f"{bios_dir(data_dir)} and pick it in PCSX2's setup. (PCTX can't provide one.)")
    elif not r.has_ini:
        r.problems.append("PCSX2 hasn't been set up yet. Open it once and finish its first-run setup.")
    return r


# Set by the packaged PCTX for its own Qt. PCSX2 is a Qt program too, and if it
# inherits these it loads PCTX's Qt plugins (a different Qt version) and crashes
# right after its window opens.
_OWN_QT_VARS = ("QT_API", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_PLATFORM",
                "QTWEBENGINEPROCESS_PATH", "QTWEBENGINE_RESOURCES_PATH", "QTWEBENGINE_LOCALES_PATH",
                "QTWEBENGINE_CHROMIUM_FLAGS", "QTWEBENGINE_DISABLE_SANDBOX")


def launch_env(base: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """The environment to start PCSX2 with: PCTX's own, minus what the packaged
    app added for itself (its Qt settings and its folder on PATH)."""
    env = dict(os.environ if base is None else base)
    for k in _OWN_QT_VARS:
        env.pop(k, None)
    for k in list(env):
        if k.startswith("_PYI") or k.startswith("_MEIPASS"):
            env.pop(k)
    own = getattr(sys, "_MEIPASS", None)
    if own and env.get("PATH"):
        norm = os.path.normcase(os.path.normpath(own))
        env["PATH"] = os.pathsep.join(d for d in env["PATH"].split(os.pathsep)
                                      if d and os.path.normcase(os.path.normpath(d)) != norm)
    return env


def launch_command(exe: str, disc: str, fullscreen: bool = False, batch: bool = False,
                   fast_boot: Optional[bool] = None) -> List[str]:
    """The command that starts `disc` in PCSX2."""
    cmd = [exe]
    if fullscreen:
        cmd.append("-fullscreen")
    if batch:
        cmd.append("-batch")
    if fast_boot is True:
        cmd.append("-fastboot")
    elif fast_boot is False:
        cmd.append("-slowboot")
    # Library paths can mix slashes (D:/Games\x.iso). PCSX2 opens files
    # through Windows' long-path form, which doesn't turn / into \, so
    # it would say the file doesn't exist.
    cmd += ["--", os.path.abspath(os.path.normpath(disc))]
    return cmd


_VERSION = re.compile(r"(\d+)\.(\d+)(?:\.(\d+))?")


def exe_version(exe: str) -> str:
    """PCSX2's version from the program's file properties, e.g. '2.2.0' ('' if unknown)."""
    try:
        import ctypes
        from ctypes import wintypes
        size = ctypes.windll.version.GetFileVersionInfoSizeW(exe, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        ctypes.windll.version.GetFileVersionInfoW(exe, 0, size, buf)
        p, n = ctypes.c_void_p(), wintypes.UINT()
        if ctypes.windll.version.VerQueryValueW(buf, "\\StringFileInfo\\040904b0\\ProductVersion",
                                               ctypes.byref(p), ctypes.byref(n)) and n.value:
            m = _VERSION.search(ctypes.wstring_at(p, n.value))
            if m:
                return ".".join(x for x in m.groups() if x)
    except Exception:
        pass
    return ""
