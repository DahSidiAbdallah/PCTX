"""Telling people when a new version of PCTX is out.

Once a day at most, PCTX asks GitHub for its latest release. Nothing is
downloaded: if there's a newer version, PCTX shows a note with a link to the
release page and the person decides.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import net

REPO = "DahSidiAbdallah/PCTX"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
CHECK_EVERY = 24 * 3600


@dataclass
class Release:
    version: str
    url: str
    notes: str = ""


def parse_version(text: str) -> Tuple[int, ...]:
    """'v1.2.5' -> (1, 2, 5). Anything after the numbers (-beta...) is ignored."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str) -> bool:
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def is_due(last_check: float, now: Optional[float] = None) -> bool:
    now = time.time() if now is None else now
    return not last_check or now - last_check >= CHECK_EVERY or now < last_check


def latest_release(timeout: float = 10) -> Optional[Release]:
    """PCTX's newest release on GitHub (None if it can't be reached)."""
    r = net.get(LATEST_API, timeout=timeout, headers={"Accept": "application/vnd.github+json"})
    r.raise_for_status()
    d = r.json()
    if d.get("draft") or d.get("prerelease") or not d.get("tag_name"):
        return None
    return Release(version=d["tag_name"].lstrip("v"), url=d.get("html_url") or RELEASES_PAGE,
                   notes=d.get("body") or "")


def first_lines(notes: str, limit: int = 3) -> str:
    """The release's first few points, plain text, for a short note."""
    out = []
    for line in (notes or "").splitlines():
        line = line.strip()
        if line.startswith("#") and "download" in line.lower():
            break                                   # the list of files isn't news
        if not line.startswith(("- ", "* ")):
            continue
        line = re.sub(r"\*\*(.+?)\*\*", r"\1", line[2:])
        line = re.sub(r"\[(.+?)\]\(.+?\)", r"\1", line)
        out.append(line.split(". ")[0].rstrip("."))
        if len(out) == limit:
            break
    return "\n".join(f"• {x}" for x in out)
