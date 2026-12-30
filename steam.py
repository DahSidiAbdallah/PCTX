"""Adding games to Steam as non-Steam shortcuts.

Steam keeps non-Steam games in `userdata/<account>/config/shortcuts.vdf`, a
small binary key/value file, and their artwork in `config/grid`, named after
each shortcut's id. Each shortcut PCTX adds starts PCSX2 straight into the
game, so it works from Steam Big Picture or a Steam Deck-style setup without
PCTX open.

Steam rewrites shortcuts.vdf when it exits, so changes must be made while
Steam is closed. The old file is kept as shortcuts.vdf.pctx-backup.
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import zlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

STEAMID64_BASE = 76561197960265728
TAG = "PCSX2"


# --------------------------------------------------------------------------- binary VDF
def read_vdf(data: bytes) -> dict:
    pos = 0

    def cstr() -> str:
        nonlocal pos
        end = data.index(b"\0", pos)
        s = data[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return s

    def mapping() -> dict:
        nonlocal pos
        out = {}
        while True:
            if pos >= len(data):
                raise ValueError("shortcuts.vdf ends early")
            t = data[pos]
            pos += 1
            if t == 0x08:
                return out
            key = cstr()
            if t == 0x00:
                out[key] = mapping()
            elif t == 0x01:
                out[key] = cstr()
            elif t == 0x02:
                out[key] = struct.unpack_from("<i", data, pos)[0]
                pos += 4
            elif t == 0x07:
                out[key] = ("u64", struct.unpack_from("<Q", data, pos)[0])
                pos += 8
            else:
                raise ValueError(f"unknown value type {t} in shortcuts.vdf")

    return mapping() if data else {}


def write_vdf(d: dict) -> bytes:
    out = bytearray()

    def mapping(m: dict):
        for k, v in m.items():
            key = k.encode("utf-8") + b"\0"
            if isinstance(v, dict):
                out.extend(b"\x00" + key)
                mapping(v)
            elif isinstance(v, tuple) and v[0] == "u64":
                out.extend(b"\x07" + key + struct.pack("<Q", v[1]))
            elif isinstance(v, int):
                out.extend(b"\x02" + key + struct.pack("<i", v))
            else:
                out.extend(b"\x01" + key + str(v).encode("utf-8") + b"\0")
        out.extend(b"\x08")

    mapping(d)
    return bytes(out)


# --------------------------------------------------------------------------- Steam on this PC
def steam_dir() -> str:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = winreg.QueryValueEx(k, "SteamPath")[0]
            if p and os.path.isdir(p):
                return os.path.normpath(p)
    except OSError:
        pass
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if os.path.isdir(p):
            return p
    return ""


@dataclass
class Account:
    id: str          # the userdata folder name (32-bit account id)
    name: str
    recent: bool = False

    def config(self, steam: str) -> str:
        return os.path.join(steam, "userdata", self.id, "config")


def accounts(steam: str) -> List[Account]:
    """Steam accounts that have signed in on this PC, most recent first."""
    ud = os.path.join(steam, "userdata")
    ids = [d for d in os.listdir(ud) if d.isdigit() and d != "0"] if os.path.isdir(ud) else []
    names: Dict[str, Tuple[str, bool]] = {}
    try:
        text = open(os.path.join(steam, "config", "loginusers.vdf"), encoding="utf-8", errors="replace").read()
        for sid, body in re.findall(r'"(\d{17})"\s*\{(.*?)\}', text, re.S):
            name = re.search(r'"PersonaName"\s*"([^"]*)"', body)
            recent = re.search(r'"MostRecent"\s*"1"', body) is not None
            names[str(int(sid) - STEAMID64_BASE)] = (name.group(1) if name else "", recent)
    except (OSError, ValueError):
        pass
    out = [Account(i, names.get(i, ("", False))[0] or f"Account {i}", names.get(i, ("", False))[1]) for i in ids]
    return sorted(out, key=lambda a: (not a.recent, a.name.lower()))


def is_running() -> bool:
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq steam.exe", "/NH"], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=10)
        return "steam.exe" in r.stdout.lower()
    except (OSError, subprocess.SubprocessError):
        return False


# --------------------------------------------------------------------------- shortcuts
@dataclass
class Shortcut:
    name: str
    exe: str
    start_dir: str
    options: str
    icon: str = ""
    cover: str = ""        # portrait cover (Steam's library capsule)
    hero: str = ""         # wide background

    @property
    def appid(self) -> int:
        """Steam's id for a non-Steam shortcut (unsigned)."""
        return zlib.crc32((f'"{self.exe}"' + self.name).encode("utf-8")) | 0x80000000


def _signed(u: int) -> int:
    return u - (1 << 32) if u >= 1 << 31 else u


def _entry(s: Shortcut, old: Optional[dict]) -> dict:
    e = dict(old or {})
    e.update({
        "appid": _signed(s.appid), "AppName": s.name, "Exe": f'"{s.exe}"', "StartDir": f'"{s.start_dir}"',
        "icon": s.icon or e.get("icon", ""), "ShortcutPath": e.get("ShortcutPath", ""),
        "LaunchOptions": s.options, "IsHidden": e.get("IsHidden", 0),
        "AllowDesktopConfig": e.get("AllowDesktopConfig", 1), "AllowOverlay": e.get("AllowOverlay", 1),
        "OpenVR": e.get("OpenVR", 0), "Devkit": e.get("Devkit", 0), "DevkitGameID": e.get("DevkitGameID", ""),
        "DevkitOverrideAppID": e.get("DevkitOverrideAppID", 0), "LastPlayTime": e.get("LastPlayTime", 0),
        "FlatpakAppID": e.get("FlatpakAppID", ""),
    })
    tags = dict(e.get("tags") or {})
    if TAG not in tags.values():
        tags[str(len(tags))] = TAG
    e["tags"] = tags
    return e


def add_shortcuts(config_dir: str, shortcuts: List[Shortcut]) -> Tuple[int, int]:
    """Add (or update) shortcuts and their artwork. Returns (added, updated)."""
    path = os.path.join(config_dir, "shortcuts.vdf")
    data = b""
    if os.path.isfile(path):
        with open(path, "rb") as f:
            data = f.read()
    root = read_vdf(data) if data else {"shortcuts": {}}
    items = root.setdefault("shortcuts", {})
    by_id = {(v.get("appid", 0) & 0xFFFFFFFF): k for k, v in items.items() if isinstance(v, dict)}
    by_name = {(v.get("AppName"), v.get("LaunchOptions")): k for k, v in items.items() if isinstance(v, dict)}
    added = updated = 0
    for s in shortcuts:
        key = by_id.get(s.appid) or by_name.get((s.name, s.options))
        if key is None:
            key = str(max((int(k) for k in items if k.isdigit()), default=-1) + 1)
            items[key] = _entry(s, None)
            added += 1
        else:
            items[key] = _entry(s, items[key])
            updated += 1
        _artwork(config_dir, s)
    os.makedirs(config_dir, exist_ok=True)
    if data and not os.path.exists(path + ".pctx-backup"):
        shutil.copy2(path, path + ".pctx-backup")
    tmp = path + ".pctx-tmp"
    with open(tmp, "wb") as f:
        f.write(write_vdf(root))
    os.replace(tmp, path)
    return added, updated


def _artwork(config_dir: str, s: Shortcut):
    grid = os.path.join(config_dir, "grid")
    os.makedirs(grid, exist_ok=True)
    for src, name in ((s.cover, f"{s.appid}p"), (s.hero, f"{s.appid}_hero")):
        if src and os.path.isfile(src):
            ext = os.path.splitext(src)[1].lower() or ".png"
            for old in (".png", ".jpg", ".jpeg"):
                p = os.path.join(grid, name + old)
                if old != ext and os.path.exists(p):
                    os.remove(p)
            shutil.copyfile(src, os.path.join(grid, name + ext))


def existing_names(config_dir: str) -> List[str]:
    path = os.path.join(config_dir, "shortcuts.vdf")
    try:
        with open(path, "rb") as f:
            items = read_vdf(f.read()).get("shortcuts", {})
        return [v.get("AppName", "") for v in items.values() if isinstance(v, dict)]
    except (OSError, ValueError):
        return []
