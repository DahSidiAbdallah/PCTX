"""Cheats from GameHacking.org, the largest PS2 code database.

GameHacking keeps codes in the formats of the old cheat devices (CodeBreaker,
Action Replay MAX, ...), many of them encrypted. Its export feature decrypts
them and writes a ready-made PCSX2 .pnach, so that is what we use:

  1. search the PS2 list by title  -> rows of (game page, serial)
  2. keep the rows whose serial is exactly the game's serial
  3. read that game page for the ids of its codes
  4. ask the export for all of them as PCSX2 .pnach text

Results are cached per serial for a week, so the site is asked at most a
handful of times per game. Network failures just mean "nothing found".
"""

import json
import os
import re
import time
from typing import Callable, List, Optional, Tuple
from urllib.parse import quote

BASE = "https://gamehacking.org"
SYSTEM_ID = "16"            # GameHacking's id for the PlayStation 2
CACHE_DAYS = 7
MAX_PAGES = 3               # at most this many game pages per lookup

try:
    import requests
except Exception:           # the app still runs without it, just offline
    requests = None

_ROW = re.compile(r'<a href="/game/(\d+)">([^<]*)</a>\s*</td>\s*<td[^>]*>\s*([A-Z]{4}-\d{3,5})\s*</td>', re.S)
_CODE_ID = re.compile(r'value="(\d{4,})" name="codID\[\]"|name="codID\[\]"[^>]*value="(\d{4,})"')


def _norm_serial(s: str) -> str:
    m = re.match(r"^([A-Za-z]{4})[-_ .]?(\d{3})\.?(\d{2,})$", (s or "").strip())
    return f"{m.group(1).upper()}-{m.group(2)}{m.group(3)}" if m else (s or "").strip().upper()


def _session(user_agent: str):
    s = requests.Session()
    s.headers["User-Agent"] = user_agent
    return s


def search(title: str, getter: Callable) -> List[Tuple[str, str, str]]:
    """(game_id, region label, serial) rows for a title search."""
    if not title.strip():
        return []
    html = getter(f"{BASE}/system/ps2/{quote(title.strip())}")
    return [(gid, region.strip(), serial.upper()) for gid, region, serial in _ROW.findall(html or "")]


def code_ids(page_html: str) -> List[str]:
    out = []
    for a, b in _CODE_ID.findall(page_html or ""):
        cid = a or b
        if cid not in out:
            out.append(cid)
    return out


def _cache_path(cache_dir: str, serial: str) -> str:
    return os.path.join(cache_dir, "gamehacking", f"{serial}.json")


def _read_cache(cache_dir: str, serial: str, now: float) -> Optional[dict]:
    try:
        with open(_cache_path(cache_dir, serial), encoding="utf-8") as f:
            data = json.load(f)
        if now - float(data.get("time", 0)) < CACHE_DAYS * 86400:
            return data
    except (OSError, ValueError):
        pass
    return None


def _write_cache(cache_dir: str, serial: str, data: dict) -> None:
    path = _cache_path(cache_dir, serial)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    except OSError:
        pass


def fetch_pnach(serial: str, titles: List[str], cache_dir: str, user_agent: str,
                now: Optional[float] = None, http=None) -> Tuple[str, str]:
    """GameHacking's codes for `serial` as PCSX2 .pnach text.
    Returns (pnach_text, note); pnach_text is '' when there is nothing.
    `titles` are spellings of the game's name to search for, best first.
    `http` (tests) replaces the network: an object with get(url) -> str and
    post(url, data) -> str."""
    serial = _norm_serial(serial)
    now = time.time() if now is None else now
    cached = _read_cache(cache_dir, serial, now) if cache_dir else None
    if cached is not None:
        return cached.get("pnach", ""), cached.get("note", "")
    if http is None:
        if requests is None:
            return "", "requests isn't installed"
        sess = _session(user_agent)

        class _Http:
            def get(self, url):
                r = sess.get(url, timeout=20)
                return r.text if r.status_code == 200 else ""

            def post(self, url, data):
                r = sess.post(url, data=data, timeout=30)
                return r.text if r.status_code == 200 else ""
        http = _Http()

    try:
        ids = []
        for t in [t for t in titles if t][:2]:
            ids = [gid for gid, _region, s in search(t, http.get) if s == serial]
            if ids:
                break
        if not ids:
            result = {"pnach": "", "note": "no entry for this serial"}
        else:
            parts = []
            for gid in ids[:MAX_PAGES]:
                page = http.get(f"{BASE}/game/{gid}")
                cids = code_ids(page)
                if not cids:
                    continue
                text = http.post(f"{BASE}/inc/sub.exportCodes.php", {
                    "format": "PCSX2", "codID": ",".join(cids), "filename": serial,
                    "sysID": SYSTEM_ID, "gamID": gid, "download": "true"})
                if "patch=" in text:
                    parts.append(text)
            result = {"pnach": "\n".join(parts), "note": "" if parts else "its entry has no codes"}
    except Exception as e:      # network trouble: don't cache, try again next time
        return "", f"failed ({e.__class__.__name__})"
    result["time"] = now
    if cache_dir:
        _write_cache(cache_dir, serial, result)
    return result["pnach"], result["note"]
