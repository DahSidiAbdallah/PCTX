"""RetroAchievements for the library: which RetroAchievements game a disc is
(by its RetroAchievements hash, see disc.ra_hash), and the player's progress
in it. Uses the public Web API with the player's own username and web API key
(from retroachievements.org > Settings > Keys). Responses are cached, as the
API's documentation asks. Qt-free.

Endpoints (api-docs.retroachievements.org):
* API_GetGameList.php?i=21&h=1&f=1   PS2 games that have achievements, with hashes
* API_GetGameInfoAndUserProgress.php?g=<id>&u=<user>   one game, with progress
"""
from __future__ import annotations

import json
import os
import time
from typing import Callable, Dict, Optional
import net

API = "https://retroachievements.org/API/"
PS2_CONSOLE = 21           # RC_CONSOLE_PLAYSTATION_2 in rcheevos/include/rc_consoles.h
LIST_TTL = 7 * 24 * 3600
PROGRESS_TTL = 30 * 60
SITE = "https://retroachievements.org"


class RAError(Exception):
    pass


def _get(endpoint: str, params: dict, user_agent: str, http=None) -> object:
    if http is not None:
        return http(endpoint, params)
    import requests
    r = net.get(API + endpoint, params=params, headers={"User-Agent": user_agent}, timeout=30)
    if r.status_code == 401:
        raise RAError("RetroAchievements didn't accept the username or web API key.")
    if r.status_code == 429:
        raise RAError("RetroAchievements is limiting requests right now; try again in a minute.")
    r.raise_for_status()
    return r.json()


def _cache(cache_dir: str, name: str) -> str:
    d = os.path.join(cache_dir, "retroachievements")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def _read(path: str, ttl: float, now: float):
    try:
        if now - os.path.getmtime(path) < ttl:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    return None


def _write(path: str, data) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def hash_index(cache_dir: str, api_key: str, user_agent: str, now: Optional[float] = None, http=None) -> Dict[str, dict]:
    """hash (lower-case MD5) -> {'id', 'title'} for every PS2 game with achievements."""
    now = now or time.time()
    path = _cache(cache_dir, "ps2_games.json")
    data = _read(path, LIST_TTL, now)
    if data is None:
        rows = _get("API_GetGameList.php", {"i": PS2_CONSOLE, "h": 1, "f": 1, "y": api_key}, user_agent, http)
        if not isinstance(rows, list):
            raise RAError("RetroAchievements sent an unexpected answer.")
        data = {}
        for g in rows:
            for h in g.get("Hashes") or []:
                data[str(h).lower()] = {"id": g.get("ID"), "title": g.get("Title", "")}
        _write(path, data)
    return data


def progress(cache_dir: str, game_id: int, user: str, api_key: str, user_agent: str,
             now: Optional[float] = None, http=None) -> dict:
    """The game's achievements and the player's progress, ready for display:
    {'id','title','url','total','earned','points','pointsEarned','achievements':[...]}"""
    now = now or time.time()
    path = _cache(cache_dir, f"progress_{game_id}_{user.lower()}.json")
    raw = _read(path, PROGRESS_TTL, now)
    if raw is None:
        raw = _get("API_GetGameInfoAndUserProgress.php", {"g": game_id, "u": user, "y": api_key}, user_agent, http)
        if not isinstance(raw, dict):
            raise RAError("RetroAchievements sent an unexpected answer.")
        _write(path, raw)
    items = []
    for a in (raw.get("Achievements") or {}).values():
        earned = a.get("DateEarnedHardcore") or a.get("DateEarned")
        items.append({"title": a.get("Title", ""), "description": a.get("Description", ""),
                      "points": int(a.get("Points") or 0), "earned": earned or "",
                      "hardcore": bool(a.get("DateEarnedHardcore")),
                      "badge": f"https://media.retroachievements.org/Badge/{a.get('BadgeName')}.png"
                      if a.get("BadgeName") else "", "order": int(a.get("DisplayOrder") or 0)})
    items.sort(key=lambda a: (not a["earned"], a["order"], a["title"]))
    return {"id": game_id, "title": raw.get("Title", ""), "url": f"{SITE}/game/{game_id}",
            "total": len(items), "earned": sum(1 for a in items if a["earned"]),
            "points": sum(a["points"] for a in items),
            "pointsEarned": sum(a["points"] for a in items if a["earned"]), "achievements": items}


def for_game(cache_dir: str, ra_hash: str, user: str, api_key: str, user_agent: str, http=None) -> Optional[dict]:
    """Progress for a disc, or None if RetroAchievements has no set for it."""
    if not ra_hash:
        return None
    game = hash_index(cache_dir, api_key, user_agent, http=http).get(ra_hash.lower())
    if not game:
        return None
    return progress(cache_dir, int(game["id"]), user, api_key, user_agent, http=http)


def pcsx2_enabled(ini: str) -> bool:
    import pcsx2_setup
    return (pcsx2_setup.read_ini_value(ini, "Achievements", "Enabled") or "").lower() in ("true", "1")
