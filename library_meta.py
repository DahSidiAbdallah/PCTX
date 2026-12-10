"""Per-game data that isn't about the disc itself: favorites, collections,
play time and play history. Qt-free.

Play time comes from two places:
* PCSX2's own `inis/playtime.dat`, which PCSX2 updates whenever a game runs,
  however it was started. Each line is the serial padded to 32 characters,
  then total seconds played and the last-played time (Unix seconds), each
  padded to 20 (pcsx2/GameList.cpp). This is the authoritative total.
* PCTX's own session log, one (start, end) pair per run that PCTX launched.
  It provides the history list and a fallback total when PCSX2 has no entry.
"""
from __future__ import annotations

import json
import os
import time
from typing import Dict, Iterable, List, Optional, Tuple

MAX_SESSIONS = 50          # kept per game


def read_pcsx2_playtime(data_dir: str) -> Dict[str, Tuple[int, int]]:
    """serial -> (total seconds, last played Unix time) from PCSX2's playtime.dat."""
    out: Dict[str, Tuple[int, int]] = {}
    if not data_dir:
        return out
    path = os.path.join(data_dir, "inis", "playtime.dat")
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            out[parts[0].upper()] = (int(parts[1]), int(parts[2]))
        except ValueError:
            continue
    return out


def format_duration(seconds: float) -> str:
    seconds = int(seconds or 0)
    if seconds < 60:
        return "under a minute" if seconds else "never"
    h, m = divmod(seconds // 60, 60)
    if not h:
        return f"{m} min"
    return f"{h} h {m:02d} min" if m else f"{h} h"


class LibraryMeta:
    """A small JSON file next to the library list. Every change is saved at once
    (atomically), so nothing is lost if the app is closed abruptly."""

    def __init__(self, path: str):
        self.path = path
        self.favorites: set = set()
        self.collections: Dict[str, List[str]] = {}
        self.sessions: Dict[str, List[List[float]]] = {}
        self.added: Dict[str, float] = {}
        self.migrated = False
        self._load()

    # ---- storage ----
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        self.favorites = set(d.get("favorites") or [])
        self.collections = {str(k): list(dict.fromkeys(v)) for k, v in (d.get("collections") or {}).items()}
        self.sessions = {k: [list(s) for s in v] for k, v in (d.get("sessions") or {}).items()}
        self.added = {k: float(v) for k, v in (d.get("added") or {}).items()}
        self.migrated = bool(d.get("migrated"))

    def save(self):
        d = {"favorites": sorted(self.favorites), "collections": self.collections, "sessions": self.sessions,
             "added": self.added, "migrated": self.migrated}
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, self.path)

    def migrate(self, favorites: Iterable[str], last_played: Dict[str, float]):
        """One-time import of the favorites / last-played that older versions
        kept in the app settings."""
        if self.migrated:
            return
        self.favorites |= set(favorites)
        for serial, t in last_played.items():
            if t and serial not in self.sessions:
                self.sessions[serial] = [[float(t), float(t)]]
        self.migrated = True
        self.save()

    # ---- favorites ----
    def set_favorite(self, serial: str, on: bool) -> bool:
        (self.favorites.add if on else self.favorites.discard)(serial)
        self.save()
        return on

    # ---- collections ----
    def collections_of(self, serial: str) -> List[str]:
        return [name for name, members in self.collections.items() if serial in members]

    def create_collection(self, name: str) -> Optional[str]:
        """Returns an error message, or None."""
        name = " ".join((name or "").split())
        if not name:
            return "Give the collection a name."
        if len(name) > 40:
            return "That name is too long (40 characters at most)."
        if any(n.lower() == name.lower() for n in self.collections):
            return f"There's already a collection called {name}."
        self.collections[name] = []
        self.save()
        return None

    def rename_collection(self, old: str, new: str) -> Optional[str]:
        if old not in self.collections:
            return "That collection doesn't exist."
        new = " ".join((new or "").split())
        if not new:
            return "Give the collection a name."
        if new.lower() != old.lower() and any(n.lower() == new.lower() for n in self.collections):
            return f"There's already a collection called {new}."
        self.collections = {(new if k == old else k): v for k, v in self.collections.items()}
        self.save()
        return None

    def delete_collection(self, name: str):
        self.collections.pop(name, None)
        self.save()

    def set_collections(self, serial: str, names: Iterable[str]):
        """Make `serial` a member of exactly these collections."""
        names = set(names)
        for name, members in self.collections.items():
            if name in names and serial not in members:
                members.append(serial)
            elif name not in names and serial in members:
                members.remove(serial)
        self.save()

    def forget(self, serial: str):
        """A game left the library: drop it from favorites and collections, but
        keep its play history in case it comes back."""
        self.favorites.discard(serial)
        for members in self.collections.values():
            if serial in members:
                members.remove(serial)
        self.save()

    # ---- play time ----
    def mark_added(self, serials: Iterable[str], when: Optional[float] = None):
        when = time.time() if when is None else when
        changed = False
        for s in serials:
            if s not in self.added:
                self.added[s] = when
                changed = True
        if changed:
            self.save()

    def record_session(self, serial: str, start: float, end: float):
        if end - start < 5:          # a crash at boot or a mis-click isn't a session
            return
        log = self.sessions.setdefault(serial, [])
        log.append([round(start, 1), round(end, 1)])
        del log[:-MAX_SESSIONS]
        self.save()

    def play_stats(self, serial: str, pcsx2: Dict[str, Tuple[int, int]]) -> dict:
        """{'total': seconds, 'last': unix time or 0, 'sessions': [[start, end], ...] newest first}."""
        own = self.sessions.get(serial, [])
        own_total = sum(max(0.0, e - s) for s, e in own)
        own_last = max((e for _s, e in own), default=0.0)
        p_total, p_last = pcsx2.get(serial.upper(), (0, 0))
        return {"total": max(p_total, own_total), "last": max(p_last, own_last),
                "sessions": sorted(own, key=lambda x: -x[0])}
