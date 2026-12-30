"""How much disk space each game takes, and what can go.

Texture packs, AI upscales and texture dumps get big. Per game this counts:

- texture packs: everything in PCSX2's textures/<serial> folder except dumps
- texture dumps: textures/<serial>/dumps, which PCSX2 writes while dumping is on
- save states: PCSX2's sstates/<serial> (...).p2s files
- save backups: the copies PCTX made before playing

Dumps are only needed to make an AI upscale; once every dumped texture has an
upscaled copy in replacements, they can go.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List

import pcsx2_setup
import saves
import texture_upscale

_SERIAL = re.compile(r"^[A-Z]{4}-\d{5}$")


def folder_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


@dataclass
class Usage:
    serial: str
    packs: int = 0
    dumps: int = 0
    states: int = 0
    backups: int = 0
    dumps_upscaled: bool = False
    paths: Dict[str, List[str]] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return self.packs + self.dumps + self.states + self.backups


def textures_dir(data_dir: str) -> str:
    return pcsx2_setup._folder(data_dir, "Textures", "textures")


def dumps_upscaled(tex: str, serial: str) -> bool:
    """Every dumped texture has a copy in replacements (so the dumps did their job)."""
    dumps = texture_upscale.dumped_textures_dir(tex, serial)
    repl = texture_upscale.replacement_textures_dir(tex, serial)
    if not os.path.isdir(dumps) or not os.path.isdir(repl):
        return False
    done = {os.path.basename(p).lower() for p in texture_upscale._dumped_files(repl)}
    dumped = [os.path.basename(p).lower() for p in texture_upscale._dumped_files(dumps)]
    return bool(dumped) and all(d in done for d in dumped)


def usage(data_dir: str, backups_root: str, serial: str) -> Usage:
    u = Usage(serial)
    tex = textures_dir(data_dir)
    game_tex = os.path.join(tex, serial)
    dumps = texture_upscale.dumped_textures_dir(tex, serial)
    if os.path.isdir(game_tex):
        for name in os.listdir(game_tex):
            p = os.path.join(game_tex, name)
            size = folder_size(p) if os.path.isdir(p) else os.path.getsize(p)
            if os.path.normcase(p) == os.path.normcase(dumps):
                u.dumps += size
                u.paths.setdefault("dumps", []).append(p)
            else:
                u.packs += size
                u.paths.setdefault("packs", []).append(p)
        u.dumps_upscaled = u.dumps > 0 and dumps_upscaled(tex, serial)
    for p in saves.game_states(data_dir, serial):
        try:
            u.states += os.path.getsize(p)
            u.paths.setdefault("states", []).append(p)
        except OSError:
            pass
    b = saves._game_root(backups_root, serial)
    if os.path.isdir(b):
        u.backups = folder_size(b)
        u.paths["backups"] = [b]
    return u


def all_usage(data_dir: str, backups_root: str, serials: Iterable[str]) -> List[Usage]:
    """Usage for the given games plus any other game that has files in
    PCSX2's textures folder or in PCTX's backups, biggest first."""
    seen = {s.upper() for s in serials}
    tex = textures_dir(data_dir)
    for root in (tex, backups_root):
        if os.path.isdir(root):
            seen |= {n.upper() for n in os.listdir(root) if _SERIAL.match(n.upper())}
    out = [usage(data_dir, backups_root, s) for s in sorted(seen)]
    return sorted((u for u in out if u.total), key=lambda u: -u.total)


def human(n: int) -> str:
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} bytes" if n else "–"
