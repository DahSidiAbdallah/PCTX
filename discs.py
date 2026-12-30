"""Games that come on more than one disc.

Each disc has its own serial, so PCTX finds the discs of one game by their
names: PCSX2's database calls them "Xenosaga Episode II [Disc 1 of 2]", and
disc images are usually named "... (Disc 1)" or "... - Disc 2". Discs whose
names match once the disc number is taken out, in the same region, are one
game: the library shows it once and Play asks which disc.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

# "[Disc 1 of 2]", "(Disc 2)", "(CD1)", " - Disc 2". A bare "Disc 2" inside a
# title isn't enough ("Demo Disc 2" is a game of its own).
_DISC = re.compile(r"(?:[\[(]\s*(?:disc|disk|cd|dvd)\s*[-_ ]?\s*(\d)(?:\s*(?:of|/)\s*(\d))?\s*[\])]"
                   r"|\s-\s*(?:disc|disk|cd|dvd)\s*(\d)(?:\s*(?:of|/)\s*(\d))?\s*$)", re.I)


def disc_info(name: str) -> Tuple[str, int, int]:
    """('Xenosaga Episode II', 1, 2) for 'Xenosaga Episode II [Disc 1 of 2]'.
    Names without a disc number give (name, 0, 0)."""
    if not name:
        return "", 0, 0
    found = None
    for m in _DISC.finditer(name):
        found = m
    if not found:
        return name.strip(), 0, 0
    n = int(found.group(1) or found.group(3))
    total = int(found.group(2) or found.group(4) or 0)
    if not 1 <= n <= 9:
        return name.strip(), 0, 0
    base = (name[:found.start()] + " " + name[found.end():]).strip(" -_.")
    return " ".join(base.split()), n, total


def _key(base: str) -> str:
    return re.sub(r"[\W_]+", "", base.lower())


def group(games: Iterable[Tuple[str, str, str]]) -> Dict[str, List[str]]:
    """games: (serial, region, name) where name is the best name known for the
    disc (database name, else title, else file name). Returns
    {first serial: [serials in disc order]} for every game with 2+ discs."""
    sets: Dict[Tuple[str, str], List[Tuple[int, str]]] = {}
    for serial, region, name in games:
        base, n, _total = disc_info(name)
        if n:
            sets.setdefault((_key(base), region or ""), []).append((n, serial))
    out = {}
    for _k, discs in sets.items():
        discs.sort()
        first = {}
        for n, serial in discs:               # two copies of one disc: keep the first
            first.setdefault(n, serial)
        if len(first) >= 2:
            serials = [first[n] for n in sorted(first)]
            out[serials[0]] = serials
    return out


def name_for(gameindex_name: Optional[str], title: str, path: Optional[str]) -> str:
    """The name most likely to carry the disc number."""
    import os
    for cand in (gameindex_name, title, os.path.splitext(os.path.basename(path or ""))[0]):
        if cand and disc_info(cand)[1]:
            return cand
    return gameindex_name or title or ""
