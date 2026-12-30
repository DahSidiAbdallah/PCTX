"""PCSX2's own per-game database (GameIndex.yaml).

PCSX2 ships this file and applies what it says automatically: a compatibility
rating for every known game, plus game fixes, clamping/rounding modes and
hardware-renderer fixes for the games that need them, each with a comment
saying what it fixes. PCTX shows that on a game's page so you can see how
well a game runs and what PCSX2 is already doing about its known problems,
without having to set anything yourself.

The file is ~3 MB, so it's downloaded in the background, cached for a week,
and read with a small line scanner instead of a full YAML parse.
"""

import os
import re
import threading
import time
from typing import Callable, Dict, List, Optional
import net

URL = "https://raw.githubusercontent.com/PCSX2/pcsx2/master/bin/resources/GameIndex.yaml"
CACHE_NAME = "GameIndex.yaml"
CACHE_DAYS = 7

# PCSX2's compatibility scale (pcsx2/GameDatabase.h)
COMPAT = {0: "Unknown", 1: "Doesn't boot", 2: "Intro only", 3: "Menus only", 4: "In-game, with problems",
          5: "Playable", 6: "Perfect"}

# PCSX2's Blending Accuracy levels (Graphics > Rendering)
BLENDING = {0: "Minimum", 1: "Basic", 2: "Medium", 3: "High", 4: "Full", 5: "Maximum"}

# Sections whose entries are fixes PCSX2 applies, and how to name them.
_SECTIONS = {"gameFixes": "Game fix", "gsHWFixes": "Renderer fix", "clampModes": "Clamping",
             "roundModes": "Rounding", "speedHacks": "Speed hack"}

_index: Dict[str, int] = {}
_lines: List[str] = []
_state = {"loading": False, "error": ""}
_lock = threading.Lock()


def _split_comment(line: str):
    body, _, comment = line.partition("#")
    return body.strip(), comment.strip()


def _build(text: str) -> None:
    global _lines, _index
    lines = text.splitlines()
    index = {}
    for i, line in enumerate(lines):
        if line and not line[0].isspace() and line.endswith(":") and not line.startswith("#"):
            index[line[:-1].strip().strip('"').upper()] = i
    with _lock:
        _lines, _index = lines, index


def loaded() -> bool:
    return bool(_index)


def load_text(text: str) -> None:
    """Use `text` as the database (tests, or a cached copy)."""
    _build(text)


def name(serial: str) -> str:
    """The game's name in PCSX2's database ('' if unknown)."""
    with _lock:
        start = _index.get((serial or "").upper())
        lines = _lines
    if start is None:
        return ""
    for line in lines[start + 1:start + 6]:
        body, _why = _split_comment(line)
        m = re.match(r'^name:\s*"?(.*?)"?\s*$', body) if line.startswith('  ') and not line.startswith('   ') else None
        if m:
            return m.group(1)
    return ""


def info(serial: str) -> Optional[dict]:
    """{'compat': int, 'compatLabel': str, 'fixes': [{'kind','what','why'}]}
    for `serial`, or None when the database isn't loaded or lacks the game."""
    with _lock:
        start = _index.get((serial or "").upper())
        lines = _lines
    if start is None:
        return None
    compat, fixes, section, raw = 0, [], None, {}
    for line in lines[start + 1:]:
        if line and not line[0].isspace():
            break                                   # next game
        if not line.strip() or line.strip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        body, why = _split_comment(line)
        if indent == 2:
            key, _, value = body.partition(":")
            section = key if key in _SECTIONS else None
            if key == "compat":
                try:
                    compat = int(value.strip())
                except ValueError:
                    pass
        elif indent == 4 and section:
            what = body[1:].strip() if body.startswith("-") else body
            key, _, value = what.partition(":")
            raw.setdefault(section, {})[key.strip()] = value.strip()
            if key.strip() == "recommendedBlendingLevel":
                # Not applied for you: PCSX2 only suggests it, so say so.
                try:
                    level = BLENDING.get(int(value.strip()), value.strip())
                except ValueError:
                    level = value.strip()
                fixes.append({"kind": "Recommended", "what": f"Blending Accuracy: {level}", "why": why})
            else:
                fixes.append({"kind": _SECTIONS[section], "what": what, "why": why})
    # `raw`: section -> {key: value} as written, e.g. raw["speedHacks"]["mtvu"] == "0",
    # for code that needs the values rather than the descriptions.
    return {"compat": compat, "compatLabel": COMPAT.get(compat, "Unknown"), "fixes": fixes, "raw": raw}


def load_async(cache_dir: str, user_agent: str, on_done: Callable[[], None] = lambda: None) -> None:
    """Load the cached copy at once if there is one, and refresh it in a
    background thread when it's missing or older than a week. `on_done` runs
    (on that thread) once fresh data is in."""
    path = os.path.join(cache_dir, CACHE_NAME)
    fresh = False
    try:
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                _build(f.read())
            fresh = time.time() - os.path.getmtime(path) < CACHE_DAYS * 86400
    except OSError:
        pass
    if fresh or _state["loading"]:
        return
    _state["loading"] = True

    def work():
        try:
            import requests
            r = net.get(URL, timeout=60, headers={"User-Agent": user_agent})
            r.raise_for_status()
            text = r.text
            if "compat:" not in text:
                raise ValueError("unexpected content")
            os.makedirs(cache_dir, exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
            _build(text)
            _state["error"] = ""
            on_done()
        except Exception as e:
            _state["error"] = str(e)
        finally:
            _state["loading"] = False

    threading.Thread(target=work, name="pcsx2-gameindex", daemon=True).start()
