"""The requests Big Picture's Tools screen makes: saves, texture packs,
storage, Steam, problem reports and PCTX updates. Same work as the desktop
windows (tools_core.py and friends), answered as JSON for the page."""
from __future__ import annotations

import os
from typing import Any, Callable, Dict, Tuple

import app_update
import diagnostics
import memcard
import saves
import steam
import storage
import texture_upscale
import tools_core


def methods(lib) -> Tuple[Dict[str, Callable], Dict[str, Callable]]:
    """(sync, async) request handlers for BigPictureView.set_methods."""
    t = getattr(lib, "_bp_tools", None)
    if t is None:          # one instance, so state (backup list, release) is shared by both sets
        t = lib._bp_tools = Tools(lib)
    sync = {
        "tools.cards": t.cards,
        "tools.save_copy": t.save_copy,
        "tools.save_delete": t.save_delete,
        "tools.save_backups": t.save_backups,
        "tools.save_restore": t.save_restore,
        "tools.texture_remove": t.texture_remove,
        "tools.dumps_delete": t.dumps_delete,
        "tools.texture_option": t.texture_option,
        "tools.storage_dumps": t.storage_dumps,
        "tools.storage_trim": t.storage_trim,
        "tools.steam": t.steam,
        "tools.steam_add": t.steam_add,
        "tools.report": t.report,
        "tools.report_copy": t.report_copy,
        "tools.report_issue": t.report_issue,
        "tools.open_release": t.open_release,
    }
    asynchronous = {
        "tools.textures": t.textures,
        "tools.storage": t.storage,
        "tools.update": t.update,
    }
    return sync, asynchronous


class Tools:
    def __init__(self, lib):
        self.lib = lib
        self._backups = []
        self._release = None

    # ---- helpers
    @property
    def data_dir(self) -> str:
        return self.lib.parent.settings_tab.user_dir.text().strip()

    @property
    def backup_root(self) -> str:
        return os.path.join(self.lib.DATA_ROOT, "save_backups")

    @property
    def tex(self) -> str:
        return storage.textures_dir(self.data_dir) if self.data_dir else ""

    def _cover(self, serial: str) -> str:
        import bigpicture
        from main import cover_cache_path
        return bigpicture.cover_url(cover_cache_path(serial, self.lib.COVER_CACHE_DIR)) if serial else ""

    def _name(self, serial: str) -> str:
        g = self.lib.games.get(serial)
        return self.lib.display_title(g) if g else ""

    def _busy(self) -> str:
        r = self.lib._running
        if r and r[2].poll() is None:
            return "Close the game first: PCSX2 has your memory cards open."
        return ""

    def _need_data(self) -> str:
        return "" if self.data_dir and os.path.isdir(self.data_dir) else \
            "Set PCSX2's data folder first (Settings > PCSX2)."

    def _run(self, fn: Callable[[], Any], reply):
        def done(result, error):
            reply({"error": str(error)} if error else result)
        self.lib._run_task(lambda _p: fn(), done, busy=False)

    # ---- saves
    def cards(self, a: dict) -> dict:
        if err := self._need_data():
            return {"error": err}
        out = []
        for c in tools_core.list_cards(self.data_dir):
            items = sorted(c.saves, key=lambda s: s.modified.timestamp() if s.modified else 0, reverse=True)
            out.append({
                "path": c.path, "name": c.name, "slot": c.slot, "error": c.error, "unformatted": c.unformatted,
                "free": storage.human(c.free), "used": storage.human(c.used), "capacity": c.capacity,
                "fill": (c.used / c.capacity) if c.capacity else 0,
                "saves": [{"name": s.name, "title": s.title or s.name, "game": self._name(s.serial),
                           "serial": s.serial, "size": f"{max(1, round(s.size / 1024)):,} KB",
                           "when": s.modified.strftime("%d %b %Y") if s.modified else "",
                           "cover": self._cover(s.serial),
                           "discs": list(self.lib.discs_of(s.serial)) if s.serial in self.lib.games else [s.serial]}
                          for s in items]})
        return {"cards": out}

    def save_copy(self, a: dict) -> dict:
        if err := self._busy():
            return {"error": err}
        try:
            n = tools_core.copy_saves(a["card"], a["names"], a["dest"], self.backup_root)
        except (memcard.CardError, OSError) as e:
            return {"error": str(e)}
        return {"ok": True, "message": f"Copied {n} save{'s' if n != 1 else ''} to {os.path.basename(a['dest'])}."}

    def save_delete(self, a: dict) -> dict:
        if err := self._busy():
            return {"error": err}
        try:
            tools_core.delete_saves(a["card"], a["names"], self.backup_root)
        except (memcard.CardError, OSError) as e:
            return {"error": str(e)}
        return {"ok": True, "message": "Deleted. PCTX kept a copy of the card first."}

    def save_backups(self, a: dict) -> dict:
        self._backups = tools_core.backed_up_saves(self.backup_root, a.get("serials") or [])
        return {"backups": [{"i": i, "title": b.title or b.name, "label": b.label, "card": b.card_name,
                             "when": b.modified.strftime("%d %b %Y, %H:%M") if b.modified else ""}
                            for i, b in enumerate(self._backups)]}

    def save_restore(self, a: dict) -> dict:
        if err := self._busy():
            return {"error": err}
        try:
            b = self._backups[int(a["i"])]
            tools_core.restore_save(b, a["card"], self.backup_root)
        except (IndexError, KeyError, ValueError):
            return {"error": "That backup is gone. Open the list again."}
        except (memcard.CardError, OSError) as e:
            return {"error": str(e)}
        return {"ok": True, "message": f"Restored {b.title or b.name}."}

    # ---- texture packs
    def textures(self, a: dict, reply):
        if err := self._need_data():
            return reply({"error": err})
        tex, serials = self.tex, list(self.lib.games)

        def work():
            info = tools_core.texture_overview(tex, serials)
            hidden = {s for ss in getattr(self.lib, "disc_sets", {}).values() for s in ss[1:]}
            games = []
            for s, ti in info.items():
                if s in hidden and not (ti.has_pack or ti.has_dumps):
                    continue
                games.append({"serial": s, "title": self._name(s) or s, "inLibrary": s in self.lib.games,
                              "cover": self._cover(s), "packFiles": ti.pack_files,
                              "packSize": storage.human(ti.pack_bytes) if ti.pack_bytes else "",
                              "linked": ti.linked_from, "dumpFiles": ti.dump_files,
                              "dumpSize": storage.human(ti.dump_bytes) if ti.dump_bytes else "",
                              "upscaled": ti.upscaled})
            games.sort(key=lambda g: (not (g["packFiles"] or g["dumpFiles"]), g["title"].upper()))
            return {"games": games, **self._options()}
        self._run(work, reply)

    def _options(self) -> dict:
        from main import ini_get_bool
        ini = self.lib.parent.settings_tab._ini_path()
        ok = os.path.isfile(ini)
        return {"iniFound": ok,
                "replace": bool(ok and ini_get_bool(ini, "LoadTextureReplacements", "EmuCore/GS")),
                "dump": bool(ok and ini_get_bool(ini, "DumpReplaceableTextures", "EmuCore/GS"))}

    def texture_option(self, a: dict) -> dict:
        from main import ini_set_bool
        key = a.get("key")
        if key not in ("LoadTextureReplacements", "DumpReplaceableTextures"):
            return {"error": "Unknown option."}
        if not ini_set_bool(self.lib.parent.settings_tab._ini_path(), key, bool(a.get("on")), "EmuCore/GS"):
            return {"error": "Couldn't change PCSX2's settings. Is the data folder right?"}
        return self._options()

    def texture_remove(self, a: dict) -> dict:
        from PySide6.QtCore import QFile
        s = a.get("serial", "")
        d = texture_upscale.replacement_textures_dir(self.tex, s)
        if not os.path.lexists(d):
            return {"error": "There's no texture pack to remove."}
        linked = texture_upscale.is_link(d)
        if linked or not QFile.moveToTrash(d):
            texture_upscale.remove_pack_dir(d)
        self.lib._refresh_library()
        return {"ok": True, "message": "Unlinked." if linked else "Texture pack moved to the Recycle Bin."}

    def dumps_delete(self, a: dict) -> dict:
        from PySide6.QtCore import QFile
        d = texture_upscale.dumped_textures_dir(self.tex, a.get("serial", ""))
        if not os.path.isdir(d):
            return {"error": "There are no dumped textures."}
        if not QFile.moveToTrash(d):
            return {"error": "Couldn't move them to the Recycle Bin."}
        return {"ok": True, "message": "Dumped textures moved to the Recycle Bin."}

    # ---- storage
    def storage(self, a: dict, reply):
        if err := self._need_data():
            return reply({"error": err})
        data_dir, root, serials = self.data_dir, self.backup_root, list(self.lib.games)

        def work():
            rows = storage.all_usage(data_dir, root, serials)
            return {"games": [{"serial": u.serial, "title": self._name(u.serial) or u.serial, "cover": self._cover(u.serial),
                               "total": storage.human(u.total), "packs": storage.human(u.packs) if u.packs else "",
                               "dumps": storage.human(u.dumps) if u.dumps else "", "upscaled": u.dumps_upscaled,
                               "states": storage.human(u.states) if u.states else "",
                               "backups": storage.human(u.backups) if u.backups else "",
                               "nBackups": len(saves.list_backups(root, u.serial)) if u.backups else 0}
                              for u in rows],
                    "total": storage.human(sum(u.total for u in rows)),
                    "packs": storage.human(sum(u.packs for u in rows)),
                    "dumpsTotal": storage.human(sum(u.dumps for u in rows)),
                    "other": storage.human(sum(u.states + u.backups for u in rows)),
                    "upscaledCount": sum(1 for u in rows if u.dumps_upscaled)}
        self._run(work, reply)

    def storage_dumps(self, a: dict) -> dict:
        from PySide6.QtCore import QFile
        n = 0
        for s in a.get("serials") or []:
            u = storage.usage(self.data_dir, self.backup_root, s)
            if a.get("upscaledOnly") and not u.dumps_upscaled:
                continue
            for p in u.paths.get("dumps", []):
                n += bool(os.path.exists(p) and QFile.moveToTrash(p))
        return {"ok": True, "message": f"Moved the texture dumps of {n} game{'s' if n != 1 else ''} to the Recycle Bin."}

    def storage_trim(self, a: dict) -> dict:
        from PySide6.QtCore import QFile
        old = saves.list_backups(self.backup_root, a.get("serial", ""))[1:]
        n = sum(1 for b in old if QFile.moveToTrash(b.path))
        return {"ok": True, "message": f"Moved {n} older backup{'s' if n != 1 else ''} to the Recycle Bin."}

    # ---- Steam
    def steam(self, a: dict) -> dict:
        import tools_dialogs
        root = steam.steam_dir()
        accounts = steam.accounts(root) if root else []
        acc = next((x for x in accounts if str(x.id) == str(a.get("account"))), accounts[0] if accounts else None)
        existing = set(steam.existing_names(acc.config(root))) if acc else set()
        t = self.lib.parent.settings_tab
        return {"installed": bool(root), "running": steam.is_running(),
                "accounts": [{"id": str(x.id), "name": x.name, "recent": x.recent} for x in accounts],
                "account": str(acc.id) if acc else "",
                "exe": bool(t.pcsx2_exe.text().strip() and os.path.isfile(t.pcsx2_exe.text().strip())),
                "batch": t.opt_batch.isChecked(),
                "games": [{"serial": g.serial, "name": name, "cover": self._cover(g.serial), "inSteam": name in existing}
                          for name, g in tools_dialogs.steam_games(self.lib)]}

    def steam_add(self, a: dict) -> dict:
        import tools_dialogs
        root = steam.steam_dir()
        if not root:
            return {"error": "Steam isn't installed on this PC."}
        if steam.is_running():
            return {"error": "Close Steam first (Steam > Exit). It rewrites this list when it closes.", "running": True}
        acc = next((x for x in steam.accounts(root) if str(x.id) == str(a.get("account"))), None)
        if not acc:
            return {"error": "Choose a Steam account."}
        exe = self.lib.parent.settings_tab.pcsx2_exe.text().strip()
        if not exe or not os.path.isfile(exe):
            return {"error": "Choose the PCSX2 program first (Settings > PCSX2)."}
        try:
            added, updated = steam.add_shortcuts(acc.config(root), tools_dialogs.steam_shortcuts(
                self.lib, a.get("serials") or [], bool(a.get("fullscreen", True)), bool(a.get("batch", True))))
        except (OSError, ValueError) as e:
            return {"error": str(e)}
        return {"ok": True, "message": tools_dialogs.steam_result(added, updated)}

    # ---- problem report, updates
    def report(self, a: dict) -> dict:
        import tools_dialogs
        return {"text": diagnostics.build_report(tools_dialogs.gather_report(self.lib.parent))}

    def report_copy(self, a: dict) -> dict:
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(a.get("text", ""))
        return {"ok": True}

    def report_issue(self, a: dict) -> dict:
        import tools_dialogs
        tools_dialogs.open_issue(a.get("text", ""))
        return {"ok": True}

    def update(self, a: dict, reply):
        from main import APP_VERSION

        def work():
            rel = app_update.latest_release()
            if rel is None:
                return {"error": "Couldn't reach GitHub right now. Try again later."}
            self._release = rel
            return {"current": APP_VERSION, "latest": rel.version, "newer": app_update.is_newer(rel.version, APP_VERSION),
                    "notes": app_update.first_lines(rel.notes, 5)}
        self._run(work, reply)

    def open_release(self, a: dict) -> dict:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(self._release.url if self._release else app_update.RELEASES_PAGE))
        return {"ok": True}
