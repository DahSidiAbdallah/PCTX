"""The "Report a problem" text: what someone helping needs to know.

It gathers versions, the exact command PCTX last used to start PCSX2, how
PCSX2 exited, PCSX2's last log lines and its latest crash report. Before it's
shown, the user's own name and home folder are replaced with placeholders,
so the text is safe to paste in public.
"""

from __future__ import annotations

import getpass
import os
import platform
import re
import sys
import time
import urllib.parse
from typing import Dict, List, Optional

ISSUES_NEW = "https://github.com/DahSidiAbdallah/PCTX/issues/new"
URL_LIMIT = 7000          # browsers and GitHub cope with this much in a link


def anonymize(text: str, home: Optional[str] = None, user: Optional[str] = None) -> str:
    """Swap the user's home folder and account name for placeholders."""
    home = home if home is not None else os.path.expanduser("~")
    try:
        user = user if user is not None else getpass.getuser()
    except Exception:
        user = ""
    if home and len(home) > 3:
        for form in {home, home.replace("\\", "/"), home.replace("/", "\\")}:
            text = re.sub(re.escape(form), "%USERPROFILE%", text, flags=re.I)
    if user and len(user) > 2:
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(user)}(?![A-Za-z0-9])", "<user>", text, flags=re.I)
    return text


def exit_code_text(rc: Optional[int]) -> str:
    if rc is None:
        return "still running"
    u = rc & 0xFFFFFFFF
    known = {0xC0000005: "access violation (a crash)", 0xC0000409: "stack buffer overrun (a crash)",
             0xC0000135: "a DLL is missing", 0xC000007B: "a DLL is the wrong kind (32/64-bit)",
             0xC0000142: "a DLL failed to start", 0x40010004: "ended by Windows"}
    if u in known:
        return f"0x{u:08X}, {known[u]}"
    return str(rc) if u < 0x10000 else f"0x{u:08X}"


def tail(path: str, lines: int = 40) -> List[str]:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()[-20000:].splitlines()[-lines:]
    except OSError:
        return []


def build_report(info: Dict) -> str:
    """Turn what PCTX gathered (see MainWindow.problem_report_info) into text."""
    out = ["### What happened", "", "(Describe what you did and what went wrong.)", "",
           "### Versions",
           f"- PCTX {info.get('pctx', '?')} ({'installed or portable build' if info.get('frozen') else 'from source'})",
           f"- PCSX2 {info.get('pcsx2_version') or 'version unknown'}",
           f"- {info.get('windows') or platform.platform()}"]
    if info.get("gpu"):
        out.append(f"- Graphics: {info['gpu']}")
    out += ["", "### Settings"]
    for k, v in (info.get("settings") or {}).items():
        out.append(f"- {k}: {v}")
    last = info.get("last_launch")
    out += ["", "### Last time PCTX started PCSX2"]
    if last:
        out += [f"- When: {time.strftime('%Y-%m-%d %H:%M', time.localtime(last['started']))}",
                f"- Game: {last.get('game', '?')}",
                f"- Command: `{' '.join(last.get('cmd') or [])}`",
                f"- Ran for: {last['seconds']:.1f} s" if last.get("seconds") is not None else "- Ran for: (still running)",
                f"- Exit code: {exit_code_text(last.get('rc'))}"]
        if last.get("env_removed"):
            out.append(f"- Left out of PCSX2's environment: {', '.join(last['env_removed'])}")
    else:
        out.append("- Not since PCTX was opened.")
    if info.get("layers"):
        out += ["", "### Programs that hook into PCSX2", *[f"- {x}" for x in info["layers"]]]
    if info.get("crash"):
        out += ["", "### Latest PCSX2 crash report", "```", *info["crash"], "```"]
    if info.get("log"):
        out += ["", "### End of PCSX2's log", "```", *info["log"], "```"]
    return anonymize("\n".join(out), info.get("home"), info.get("user"))


def issue_url(title: str, body: str) -> str:
    """A link that opens a new GitHub issue with the report filled in. If it's
    too long for a link, the body asks the person to paste it instead."""
    q = {"title": title, "body": body}
    url = f"{ISSUES_NEW}?{urllib.parse.urlencode(q)}"
    if len(url) > URL_LIMIT:
        short = body.split("### Latest PCSX2 crash report")[0].split("### End of PCSX2's log")[0]
        short += "\n\n(The full report is on my clipboard; pasting it below.)\n"
        url = f"{ISSUES_NEW}?{urllib.parse.urlencode({'title': title, 'body': short})}"
        if len(url) > URL_LIMIT:
            url = f"{ISSUES_NEW}?{urllib.parse.urlencode({'title': title})}"
    return url


def windows_version() -> str:
    try:
        v = sys.getwindowsversion()
        name = "Windows 11" if v.build >= 22000 else "Windows 10" if v.major == 10 else f"Windows {v.major}"
        return f"{name} (build {v.build})"
    except AttributeError:
        return platform.platform()
