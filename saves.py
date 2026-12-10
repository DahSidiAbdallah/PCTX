"""Save backups: before a game starts, copy the memory cards PCSX2 has in its
slots and that game's save states, so a corrupted card or a bad overwrite
can be undone. Backups live in PCTX's own folder, one per play session, and
only the newest few are kept. Qt-free.

PCSX2 2.x: cards are [MemoryCards] Slot1_Filename / Slot2_Filename (enabled
with SlotN_Enable) in PCSX2.ini, inside the memcards folder; a card can be a
.ps2 file or a folder. Save states are sstates/<SERIAL> (<CRC>).<n>.p2s."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from dataclasses import dataclass
from typing import List, Optional

import pcsx2_setup

KEEP = 5
MANIFEST = "backup.json"


def memcards_dir(data_dir: str) -> str:
    return pcsx2_setup._folder(data_dir, "MemoryCards", "memcards")


def sstates_dir(data_dir: str) -> str:
    return pcsx2_setup._folder(data_dir, "Savestates", "sstates")


def active_cards(data_dir: str) -> List[str]:
    """The memory card files/folders PCSX2 has in its two slots."""
    ini = pcsx2_setup.ini_path(data_dir)
    out = []
    for slot in (1, 2):
        enabled = (pcsx2_setup.read_ini_value(ini, "MemoryCards", f"Slot{slot}_Enable") or "true").lower()
        name = pcsx2_setup.read_ini_value(ini, "MemoryCards", f"Slot{slot}_Filename") or f"Mcd00{slot}.ps2"
        if enabled not in ("true", "1"):
            continue
        p = name if os.path.isabs(name) else os.path.join(memcards_dir(data_dir), name)
        if os.path.exists(p) and p not in out:
            out.append(p)
    return out


def game_states(data_dir: str, serial: str) -> List[str]:
    d = sstates_dir(data_dir)
    try:
        return sorted(os.path.join(d, f) for f in os.listdir(d)
                      if f.upper().startswith(f"{serial.upper()} (") and f.lower().endswith(".p2s"))
    except OSError:
        return []


def _signature(paths: List[str]) -> str:
    """Changes whenever any of the files changes (size + modified time)."""
    h = hashlib.sha1()
    for p in sorted(paths):
        if os.path.isdir(p):
            for root, _d, files in os.walk(p):
                for f in sorted(files):
                    st = os.stat(os.path.join(root, f))
                    h.update(f"{os.path.relpath(os.path.join(root, f), p)}|{st.st_size}|{st.st_mtime_ns}".encode())
        elif os.path.isfile(p):
            st = os.stat(p)
            h.update(f"{os.path.basename(p)}|{st.st_size}|{st.st_mtime_ns}".encode())
    return h.hexdigest()


@dataclass
class Backup:
    path: str
    serial: str
    title: str
    made: float
    cards: List[str]
    states: List[str]
    size: int
    reason: str = ""

    @property
    def label(self) -> str:
        return time.strftime("%d %b %Y, %H:%M", time.localtime(self.made))


def _game_root(root: str, serial: str) -> str:
    return os.path.join(root, serial.upper())


def backup(root: str, data_dir: str, serial: str, title: str = "", reason: str = "Before playing",
           keep: int = KEEP) -> Optional[Backup]:
    """Back up the cards in use and this game's save states. Returns None when
    there's nothing to back up or nothing changed since the last backup."""
    cards, states = active_cards(data_dir), game_states(data_dir, serial)
    if not cards and not states:
        return None
    sig = _signature(cards + states)
    previous = list_backups(root, serial)
    if previous and _read_manifest(previous[0].path).get("signature") == sig:
        return None
    made = time.time()
    dest = os.path.join(_game_root(root, serial), time.strftime("%Y%m%d-%H%M%S", time.localtime(made)))
    base, n = dest, 1
    while os.path.exists(dest):
        n += 1
        dest = f"{base}-{n}"
    os.makedirs(os.path.join(dest, "memcards"))
    os.makedirs(os.path.join(dest, "sstates"))
    size = 0
    for p in cards:
        target = os.path.join(dest, "memcards", os.path.basename(p))
        if os.path.isdir(p):
            shutil.copytree(p, target)
            size += sum(os.path.getsize(os.path.join(r, f)) for r, _d, fs in os.walk(target) for f in fs)
        else:
            shutil.copy2(p, target)
            size += os.path.getsize(target)
    for p in states:
        shutil.copy2(p, os.path.join(dest, "sstates", os.path.basename(p)))
        size += os.path.getsize(p)
    info = {"serial": serial.upper(), "title": title, "made": made, "reason": reason, "signature": sig,
            "cards": [os.path.basename(p) for p in cards], "states": [os.path.basename(p) for p in states],
            "size": size, "memcards_dir": memcards_dir(data_dir), "sstates_dir": sstates_dir(data_dir)}
    with open(os.path.join(dest, MANIFEST), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    prune(root, serial, keep)
    return _load(dest)


def _read_manifest(path: str) -> dict:
    try:
        with open(os.path.join(path, MANIFEST), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _load(path: str) -> Optional[Backup]:
    m = _read_manifest(path)
    if not m:
        return None
    return Backup(path=path, serial=m.get("serial", ""), title=m.get("title", ""), made=m.get("made", 0),
                  cards=m.get("cards", []), states=m.get("states", []), size=m.get("size", 0),
                  reason=m.get("reason", ""))


def list_backups(root: str, serial: str) -> List[Backup]:
    """This game's backups, newest first."""
    d = _game_root(root, serial)
    try:
        items = [_load(os.path.join(d, n)) for n in os.listdir(d)]
    except OSError:
        return []
    return sorted((b for b in items if b), key=lambda b: -b.made)


def prune(root: str, serial: str, keep: int = KEEP) -> int:
    old = list_backups(root, serial)[keep:]
    for b in old:
        shutil.rmtree(b.path, ignore_errors=True)
    return len(old)


def restore(b: Backup, root: str, data_dir: str) -> List[str]:
    """Put a backup's cards and save states back. What's there now is backed
    up first, so a restore can itself be undone. Returns the files restored."""
    backup(root, data_dir, b.serial, b.title, reason="Before restoring an older backup", keep=KEEP + 1)
    done = []
    cards_to, states_to = memcards_dir(data_dir), sstates_dir(data_dir)
    os.makedirs(cards_to, exist_ok=True)
    os.makedirs(states_to, exist_ok=True)
    for name in b.cards:
        src, dst = os.path.join(b.path, "memcards", name), os.path.join(cards_to, name)
        if os.path.isdir(src):
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        elif os.path.isfile(src):
            shutil.copy2(src, dst)
        else:
            continue
        done.append(name)
    for name in b.states:
        src = os.path.join(b.path, "sstates", name)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(states_to, name))
            done.append(name)
    return done
