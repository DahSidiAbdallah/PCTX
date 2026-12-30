"""A check the packaged app runs on itself before a release.

    PCTX.exe --self-test result.json [--pcsx2 C:\\path\\to\\pcsx2-qt.exe]

The packaged app isn't the same as running from source: PyInstaller changes
the environment, bundles its own Qt and leaves out modules it thinks are
unused. Bugs in that gap (like PCSX2 crashing on start in 1.2.4) never show up
when testing from source, so packaging/build_release.py runs this on the
freshly built PCTX.exe and stops the release if anything fails.

Checks:
  - every PCTX module imports
  - Qt starts and draws SVG (region flags)
  - the Big Picture page and its files are bundled
  - the environment PCTX gives PCSX2 has none of the packaged app's own Qt
    settings
  - with --pcsx2: PCSX2 actually starts with that environment and keeps running
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
import traceback

MODULES = ["achievements", "app_update", "bigpicture", "chd", "cheat_online", "controllers", "crashdoctor",
           "diagnostics", "disc", "discs", "enhancements", "feature_dialogs", "flags", "gamehacking", "hardware",
           "icons", "library_meta", "mega", "memcard", "net", "patches_online", "pcsx2_gameindex", "pcsx2_setup",
           "presets", "saves", "steam", "storage", "texture_catalog", "texture_upscale", "textures_install",
           "theme", "tools_dialogs"]


def _base_dir() -> str:
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def run(out_path: str, pcsx2: str = "") -> int:
    results = []

    def check(name, fn):
        try:
            detail = fn() or ""
            results.append({"check": name, "ok": True, "detail": str(detail)})
        except Exception as e:
            results.append({"check": name, "ok": False, "detail": f"{e}\n{traceback.format_exc(limit=3)}"})

    def modules():
        failed = []
        for m in MODULES:
            try:
                importlib.import_module(m)
            except Exception as e:
                failed.append(f"{m}: {e}")
        if failed:
            raise RuntimeError("; ".join(failed))
        return f"{len(MODULES)} modules"

    check("modules import", modules)

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([sys.argv[0]])

    def svg():
        import flags
        pm = flags.flag_pixmap("NTSC-U", 14)
        if pm is None or pm.isNull():
            raise RuntimeError("SVG flags didn't draw (is the Qt SVG plugin bundled?)")
        return f"{pm.width()}x{pm.height()}"

    check("Qt draws SVG", svg)

    def files():
        base = _base_dir()
        need = ["web/bigpicture.html", "web/sound.js", "app_icon.ico", "texture_sources.json"]
        missing = [n for n in need if not os.path.isfile(os.path.join(base, n))]
        if missing:
            raise RuntimeError("missing: " + ", ".join(missing))
        return "all there"

    check("bundled files", files)

    def env():
        import pcsx2_setup
        e = pcsx2_setup.launch_env()
        bad = [k for k in e if k in pcsx2_setup._OWN_QT_VARS or k.startswith(("_PYI", "_MEIPASS"))]
        own = getattr(sys, "_MEIPASS", "")
        if own:
            norm = os.path.normcase(os.path.normpath(own))
            if any(os.path.normcase(os.path.normpath(d)) == norm for d in e.get("PATH", "").split(os.pathsep) if d):
                bad.append("PATH has PCTX's own folder")
        if bad:
            raise RuntimeError("PCSX2 would inherit: " + ", ".join(bad))
        return "clean"

    check("environment for PCSX2", env)

    if pcsx2:
        def start_pcsx2():
            import pcsx2_setup
            p = subprocess.Popen([pcsx2], cwd=os.path.dirname(pcsx2), env=pcsx2_setup.launch_env())
            time.sleep(8)
            rc = p.poll()
            if rc is not None:
                raise RuntimeError(f"PCSX2 closed after starting (exit code {rc & 0xFFFFFFFF:#x})")
            p.kill()
            p.wait(10)
            return "still running after 8 s"

        check("PCSX2 starts from PCTX", start_pcsx2)

    ok = all(r["ok"] for r in results)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"ok": ok, "frozen": bool(getattr(sys, "frozen", False)), "results": results}, f, indent=2)
    del app
    return 0 if ok else 1


def main_from_argv(argv) -> int:
    i = argv.index("--self-test")
    out = argv[i + 1] if len(argv) > i + 1 else "selftest.json"
    pcsx2 = argv[argv.index("--pcsx2") + 1] if "--pcsx2" in argv and len(argv) > argv.index("--pcsx2") + 1 else ""
    return run(out, pcsx2)
