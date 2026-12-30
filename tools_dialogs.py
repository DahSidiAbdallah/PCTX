"""Windows for whole-library tools: the save manager, adding games to Steam,
disk space per game, and the problem report. The work lives in memcard.py,
steam.py, storage.py and diagnostics.py; these are only the UI."""
from __future__ import annotations

import datetime as _dt
import os
import shutil
import sys
import time
from typing import List, Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog,
                               QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)
from PySide6.QtCore import QFile

import crashdoctor
import diagnostics
import hardware
import memcard
import pcsx2_setup
import saves
import steam
import storage
import theme
from feature_dialogs import _muted, _title

CARD_BACKUPS_KEEP = 10


def _when(d: Optional[_dt.datetime]) -> str:
    return d.strftime("%d %b %Y, %H:%M") if d else ""


def _kb(n: int) -> str:
    return f"{max(1, round(n / 1024))} KB" if n else "0 KB"


# =========================================================================== saves
class SaveManagerDialog(QDialog):
    """The saves on each memory card: export, import, copy, delete, restore."""

    def __init__(self, lib, parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.data_dir = lib.parent.settings_tab.user_dir.text().strip()
        self.cards_dir = saves.memcards_dir(self.data_dir)
        self.backup_root = os.path.join(lib.DATA_ROOT, "save_backups")
        game = lib._selected_game()
        self.game_serials = set(lib.discs_of(game.serial)) if game else set()
        self.game_title = (game.title or game.serial) if game else ""
        self.setWindowTitle("Save Manager")
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(_muted("The saves on your PCSX2 memory cards. Before PCTX changes a card it keeps a copy "
                             "of it, so nothing is lost if you change your mind. Close PCSX2 before changing a card."))
        top = QHBoxLayout()
        top.addWidget(QLabel("Memory card:"))
        self.card_box = QComboBox()
        self.card_box.currentIndexChanged.connect(self._load)
        top.addWidget(self.card_box, 1)
        self.only_game = QCheckBox(f"Only {self.game_title}" if game else "Only the selected game")
        self.only_game.setEnabled(bool(game))
        self.only_game.toggled.connect(self._load)
        top.addWidget(self.only_game)
        lay.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Save", "Game", "Size", "Last saved", "Folder"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        h = self.tree.header()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for c in (2, 3, 4):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        lay.addWidget(self.tree, 1)
        self.note = _muted("")
        lay.addWidget(self.note)
        row = QHBoxLayout()
        self.btn_export = QPushButton("Export…")
        self.btn_export.setToolTip("Save the selected saves as .psu files, the format most save sites and tools use")
        self.btn_import = QPushButton("Import…")
        self.btn_import.setToolTip("Put .psu saves (from a save site, or exported earlier) on this card")
        self.btn_copy = QPushButton("Copy to Card…")
        self.btn_delete = QPushButton("Delete")
        self.btn_restore = QPushButton("Restore from Backup…")
        self.btn_restore.setToolTip("Bring back one save from the backups PCTX made before you played")
        folder = QPushButton("Open Folder")
        close = QPushButton("Close")
        self.btn_export.clicked.connect(self._export)
        self.btn_import.clicked.connect(self._import)
        self.btn_copy.clicked.connect(self._copy)
        self.btn_delete.clicked.connect(self._delete)
        self.btn_restore.clicked.connect(self._restore)
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.cards_dir)))
        close.clicked.connect(self.accept)
        for b in (self.btn_export, self.btn_import, self.btn_copy, self.btn_delete, self.btn_restore, folder):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        self._fill_cards()
        if game and any(s.serial in self.game_serials for s in self._saves):
            self.only_game.setChecked(True)

    # ---- cards
    def _fill_cards(self):
        active = {os.path.normcase(p) for p in saves.active_cards(self.data_dir)}
        self.card_box.blockSignals(True)
        self.card_box.clear()
        cards = memcard.list_cards(self.cards_dir)
        for p in cards:
            slot = " (in PCSX2's slot)" if os.path.normcase(p) in active else ""
            self.card_box.addItem(os.path.basename(p) + slot, p)
        # The selected game's saves are most likely on a card in a slot.
        best = next((i for i, p in enumerate(cards) if os.path.normcase(p) in active), 0)
        self.card_box.setCurrentIndex(best)
        self.card_box.blockSignals(False)
        self._load()

    def card_path(self) -> str:
        return self.card_box.currentData() or ""

    def _open(self, path: str):
        try:
            return memcard.open_card(path), ""
        except (memcard.CardError, OSError) as e:
            return None, str(e)

    def _load(self):
        self.tree.clear()
        self._saves: List[memcard.SaveInfo] = []
        self.card, err = self._open(self.card_path()) if self.card_path() else (None, "No memory cards found.")
        if not self.card:
            if "isn't a formatted" in err:
                err += (" A new card stays empty until a game saves to it, or until you format it in the PS2 "
                        "menu (start PCSX2 with System > Start BIOS).")
            self.note.setText(err)
            self._update_buttons()
            return
        try:
            self._saves = self.card.saves()
        except memcard.CardError as e:
            self.note.setText(str(e))
            self._update_buttons()
            return
        shown = [s for s in self._saves if not self.only_game.isChecked() or s.serial in self.game_serials]
        for s in sorted(shown, key=lambda s: s.modified.timestamp() if s.modified else 0, reverse=True):
            g = self.lib.games.get(s.serial)
            game = (g.title or g.serial) if g else s.serial or "–"
            it = QTreeWidgetItem([s.title or s.name, game, _kb(s.size), _when(s.modified), s.name])
            it.setData(0, Qt.UserRole, s.name)
            self.tree.addTopLevelItem(it)
        self.note.setText(f"{len(self._saves)} saves on this card, {self.card.free_bytes // 1024} KB free."
                          + (f" Showing the {len(shown)} for {self.game_title}." if self.only_game.isChecked() else ""))
        self._update_buttons()

    def _chosen(self) -> List[str]:
        return [it.data(0, Qt.UserRole) for it in self.tree.selectedItems()]

    def _update_buttons(self):
        has, sel = self.card is not None, bool(self._chosen())
        for b in (self.btn_export, self.btn_copy, self.btn_delete):
            b.setEnabled(has and sel)
        self.btn_import.setEnabled(has)
        self.btn_restore.setEnabled(bool(self.game_serials) and has)

    # ---- safety
    def _pcsx2_closed(self) -> bool:
        if self.lib._running and self.lib._running[2].poll() is None:
            QMessageBox.information(self, "Close PCSX2 first",
                                    "PCSX2 is running and has this card open. Close it, then try again.")
            return False
        return True

    def _keep_copy(self, path: str) -> str:
        """Copy the card before changing it. Returns where the copy went."""
        root = os.path.join(self.backup_root, "_cards", os.path.basename(path))
        os.makedirs(root, exist_ok=True)
        dst = os.path.join(root, time.strftime("%Y-%m-%d %H-%M-%S ") + os.path.basename(path))
        if os.path.isdir(path):
            shutil.copytree(path, dst)
        else:
            shutil.copy2(path, dst)
        old = sorted(os.listdir(root))[:-CARD_BACKUPS_KEEP]
        for name in old:
            p = os.path.join(root, name)
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        return dst

    def _write(self, card_path: str, items: List[memcard.Save]) -> bool:
        """Put saves on a card, asking before replacing one."""
        card, err = self._open(card_path)
        if not card:
            QMessageBox.warning(self, "Save Manager", err)
            return False
        clash = [s.name for s in items if card.has_save(s.name)]
        if clash and QMessageBox.question(
                self, "Replace saves?", f"{os.path.basename(card_path)} already has {len(clash)} of these saves "
                f"({', '.join(clash[:3])}{'…' if len(clash) > 3 else ''}). Replace them?") != QMessageBox.Yes:
            return False
        copy = self._keep_copy(card_path)
        done = 0
        try:
            for s in items:
                memcard.open_card(card_path).write_save(s, replace=True)
                done += 1
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Save Manager", f"{e}\n\n{done} of {len(items)} were written. The card as it "
                                                      f"was before is kept here:\n{copy}")
            return done > 0
        return True

    # ---- actions
    def _export(self):
        names = self._chosen()
        if not names:
            return
        if len(names) == 1:
            path, _ = QFileDialog.getSaveFileName(self, "Export save", f"{names[0]}.psu", "PS2 saves (*.psu)")
            targets = [(names[0], path)] if path else []
        else:
            folder = QFileDialog.getExistingDirectory(self, "Export saves to")
            targets = [(n, os.path.join(folder, f"{n}.psu")) for n in names] if folder else []
        for name, path in targets:
            try:
                with open(path, "wb") as f:
                    f.write(memcard.to_psu(self.card.read_save(name)))
            except (memcard.CardError, OSError) as e:
                QMessageBox.warning(self, "Export failed", str(e))
                return
        if targets:
            self.note.setText(f"Exported {len(targets)} save{'s' if len(targets) != 1 else ''}.")

    def _import(self):
        if not self._pcsx2_closed():
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Import saves", "", "PS2 saves (*.psu);;All files (*)")
        items = []
        for p in paths:
            if p.lower().endswith((".max", ".cbs", ".xps", ".sps")):
                QMessageBox.information(self, "Not supported yet",
                                        f"{os.path.basename(p)} is in a format PCTX can't read yet. Only .psu saves "
                                        "can be imported for now.")
                continue
            try:
                with open(p, "rb") as f:
                    items.append(memcard.from_psu(f.read()))
            except (memcard.CardError, OSError) as e:
                QMessageBox.warning(self, "Import", f"{os.path.basename(p)}: {e}")
        if items and self._write(self.card_path(), items):
            self.note.setText(f"Imported {len(items)} save{'s' if len(items) != 1 else ''}.")
        self._load()

    def _copy(self):
        names = self._chosen()
        others = [(self.card_box.itemText(i), self.card_box.itemData(i)) for i in range(self.card_box.count())
                  if self.card_box.itemData(i) != self.card_path()]
        if not names or not others:
            if not others:
                QMessageBox.information(self, "Copy to Card", "There's no other memory card to copy to.")
            return
        if not self._pcsx2_closed():
            return
        from PySide6.QtWidgets import QInputDialog
        label, ok = QInputDialog.getItem(self, "Copy to Card", "Copy the selected saves to:",
                                         [t for t, _ in others], 0, False)
        if not ok:
            return
        dest = dict(others)[label]
        items = [self.card.read_save(n) for n in names]
        if self._write(dest, items):
            self.note.setText(f"Copied {len(items)} save{'s' if len(items) != 1 else ''} to {os.path.basename(dest)}.")

    def _delete(self):
        names = self._chosen()
        if not names or not self._pcsx2_closed():
            return
        if QMessageBox.question(self, "Delete saves",
                                f"Delete {len(names)} save{'s' if len(names) != 1 else ''} from "
                                f"{os.path.basename(self.card_path())}?\n\nPCTX keeps a copy of the card as it is "
                                "now, so this can be undone from the save backups folder.") != QMessageBox.Yes:
            return
        self._keep_copy(self.card_path())
        try:
            for n in names:
                memcard.open_card(self.card_path()).delete_save(n)
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Delete failed", str(e))
        self._load()

    def _restore(self):
        if not self._pcsx2_closed():
            return
        found = []      # (label, Save)
        for serial in sorted(self.game_serials):
            for b in saves.list_backups(self.backup_root, serial):
                for card in b.cards:
                    p = os.path.join(b.path, "memcards", card)
                    c, _err = self._open(p)
                    if not c:
                        continue
                    try:
                        for s in c.saves():
                            if s.serial in self.game_serials:
                                found.append((f"{b.label}  ·  {s.title or s.name}  ·  from {card}", c, s.name))
                    except memcard.CardError:
                        continue
        if not found:
            QMessageBox.information(self, "Restore from Backup",
                                    f"There are no backed-up saves for {self.game_title} yet. PCTX backs them up each "
                                    "time you start the game (Settings > Playing).")
            return
        from PySide6.QtWidgets import QInputDialog
        label, ok = QInputDialog.getItem(self, "Restore from Backup", f"Which save of {self.game_title}?",
                                         [f[0] for f in found], 0, False)
        if not ok:
            return
        _l, c, name = next(f for f in found if f[0] == label)
        if self._write(self.card_path(), [c.read_save(name)]):
            self.note.setText(f"Restored {name} to {os.path.basename(self.card_path())}.")
        self._load()


# =========================================================================== Steam
class SteamDialog(QDialog):
    """Add games to Steam as shortcuts that start PCSX2 straight into them."""

    def __init__(self, lib, parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.steam = steam.steam_dir()
        self.setWindowTitle("Add Games to Steam")
        self.resize(720, 600)
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Add games to Steam"))
        lay.addWidget(_muted("Each game becomes a non-Steam game in your Steam library, with its cover, and starts "
                             "PCSX2 straight into it, so you can play from Steam Big Picture with a controller. "
                             "PCTX doesn't have to be open."))
        row = QHBoxLayout()
        row.addWidget(QLabel("Steam account:"))
        self.account = QComboBox()
        for a in steam.accounts(self.steam) if self.steam else []:
            self.account.addItem(a.name + (" (signed in last)" if a.recent else ""), a)
        row.addWidget(self.account, 1)
        lay.addLayout(row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Game", "Already in Steam"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        sel = QHBoxLayout()
        for text, on in (("Select all", True), ("Select none", False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, on=on: self._select_all(on))
            sel.addWidget(b)
        sel.addStretch(1)
        lay.addLayout(sel)
        t = lib.parent.settings_tab
        self.fullscreen = QCheckBox("Start in fullscreen")
        self.fullscreen.setChecked(True)
        self.batch = QCheckBox("Close PCSX2 when the game is closed (back to Steam)")
        self.batch.setChecked(t.opt_batch.isChecked())
        lay.addWidget(self.fullscreen)
        lay.addWidget(self.batch)
        self.note = _muted("")
        lay.addWidget(self.note)
        btns = QHBoxLayout()
        btns.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        self.btn_add = QPushButton("Add to Steam")
        self.btn_add.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn_add.clicked.connect(self._add)
        btns.addWidget(close)
        btns.addWidget(self.btn_add)
        lay.addLayout(btns)
        self.account.currentIndexChanged.connect(self._fill)
        self._fill()

    def _games(self):
        """(name, GameEntry) for every playable disc, one row per disc."""
        out = []
        for g in sorted(self.lib.games.values(), key=lambda g: (g.title or g.serial).upper()):
            if not g.source_path:
                continue
            discs = self.lib.discs_of(g.serial)
            name = self.lib.display_title(self.lib.games[discs[0]]) if len(discs) > 1 else self.lib.display_title(g)
            if len(discs) > 1:
                name = f"{name} (Disc {discs.index(g.serial) + 1})"
            out.append((name, g))
        return out

    def _fill(self):
        self.tree.clear()
        a = self.account.currentData()
        existing = set(steam.existing_names(a.config(self.steam))) if a else set()
        for name, g in self._games():
            it = QTreeWidgetItem([name, "Yes" if name in existing else ""])
            it.setCheckState(0, Qt.Unchecked if name in existing else Qt.Checked)
            it.setData(0, Qt.UserRole, g.serial)
            self.tree.addTopLevelItem(it)
        if not self.steam:
            self.note.setText("Steam isn't installed on this PC (or PCTX couldn't find it).")
        elif not a:
            self.note.setText("Sign in to Steam once on this PC, then try again.")
        else:
            self.note.setText("Games already in Steam are updated if you tick them again.")
        self.btn_add.setEnabled(bool(self.steam and a))

    def _select_all(self, on: bool):
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, Qt.Checked if on else Qt.Unchecked)

    def _add(self):
        t = self.lib.parent.settings_tab
        exe = t.pcsx2_exe.text().strip()
        if not exe or not os.path.isfile(exe):
            QMessageBox.warning(self, "PCSX2 not set", "Choose the PCSX2 program under Settings > PCSX2 first.")
            return
        if steam.is_running():
            QMessageBox.information(self, "Close Steam first",
                                    "Steam rewrites its list of non-Steam games when it closes, so it would undo "
                                    "this. Close Steam (Steam > Exit, not just the window), then press Add again.")
            return
        a = self.account.currentData()
        names = dict((n, g) for n, g in self._games())
        chosen = []
        for i in range(self.tree.topLevelItemCount()):
            it = self.tree.topLevelItem(i)
            if it.checkState(0) == Qt.Checked:
                chosen.append(it.text(0))
        if not chosen:
            return
        import bigpicture
        from main import cover_cache_path
        shortcuts = []
        for name in chosen:
            g = names[name]
            cmd = pcsx2_setup.launch_command(exe, g.source_path, fullscreen=self.fullscreen.isChecked(),
                                             batch=self.batch.isChecked())
            options = " ".join(f'"{x}"' if " " in x or not x.startswith("-") else x for x in cmd[1:])
            cover = cover_cache_path(g.serial, self.lib.COVER_CACHE_DIR)
            hero = bigpicture.backdrop_path(cover)
            shortcuts.append(steam.Shortcut(name, os.path.normpath(exe), os.path.dirname(os.path.normpath(exe)),
                                            options, icon=os.path.normpath(exe),
                                            cover=cover if os.path.isfile(cover) else "",
                                            hero=hero if hero and os.path.isfile(hero) else ""))
        try:
            added, updated = steam.add_shortcuts(a.config(self.steam), shortcuts)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Couldn't add to Steam", str(e))
            return
        parts = []
        if added:
            parts.append(f"added {added} game{'s' if added != 1 else ''}")
        if updated:
            parts.append(f"updated {updated}")
        QMessageBox.information(self, "Added to Steam", f"PCTX {' and '.join(parts)}. Start Steam and they'll be "
                                "in your library (look for the PCSX2 collection).")
        self._fill()


# =========================================================================== storage
class StorageDialog(QDialog):
    """Disk space per game, and clearing what isn't needed."""

    COLS = ["Game", "Texture packs", "Texture dumps", "Save states", "Save backups", "Total"]

    def __init__(self, lib, parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.data_dir = lib.parent.settings_tab.user_dir.text().strip()
        self.backup_root = os.path.join(lib.DATA_ROOT, "save_backups")
        self.rows: List[storage.Usage] = []
        self.setWindowTitle("Storage")
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(_muted("How much space each game's files take. Texture dumps are only needed to make an AI "
                             "upscale: once a game's dumps are upscaled, they can go. Deleted files go to the "
                             "Recycle Bin."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(self.COLS)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, len(self.COLS)):
            self.tree.header().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.note = _muted("Adding up…")
        lay.addWidget(self.bar)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        self.btn_dumps = QPushButton("Delete Dumps")
        self.btn_dumps.clicked.connect(self._delete_dumps)
        self.btn_upscaled = QPushButton("Delete All Upscaled Dumps")
        self.btn_upscaled.setToolTip("Dumps of every game whose dumped textures all have an upscaled copy")
        self.btn_upscaled.clicked.connect(self._delete_upscaled)
        self.btn_backups = QPushButton("Keep Newest Backup Only")
        self.btn_backups.clicked.connect(self._trim_backups)
        self.btn_open = QPushButton("Open Folder")
        self.btn_open.clicked.connect(self._open)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for b in (self.btn_dumps, self.btn_upscaled, self.btn_backups, self.btn_open):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(close)
        lay.addLayout(row)
        self._update_buttons()
        self._scan()

    def _scan(self):
        self.bar.setVisible(True)
        serials = list(self.lib.games)
        self.lib._run_task(lambda _p: storage.all_usage(self.data_dir, self.backup_root, serials),
                           self._scanned, busy=False)

    def _scanned(self, rows, error):
        self.bar.setVisible(False)
        if error:
            self.note.setText(f"Couldn't add up the files: {error}")
            return
        self.rows = rows or []
        self.tree.clear()
        for u in self.rows:
            g = self.lib.games.get(u.serial)
            name = self.lib.display_title(g) if g else f"{u.serial} (not in your library)"
            dumps = storage.human(u.dumps) + ("  (upscaled)" if u.dumps_upscaled else "")
            it = QTreeWidgetItem([name, storage.human(u.packs), dumps, storage.human(u.states),
                                  storage.human(u.backups), storage.human(u.total)])
            for c in range(1, 6):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
            it.setData(0, Qt.UserRole, u.serial)
            self.tree.addTopLevelItem(it)
        total = sum(u.total for u in self.rows)
        dumps = sum(u.dumps for u in self.rows)
        self.note.setText(f"{len(self.rows)} games use {storage.human(total)}, of which {storage.human(dumps)} "
                          "is texture dumps.")
        self._update_buttons()

    def _selected(self) -> List[storage.Usage]:
        by = {u.serial: u for u in self.rows}
        return [by[it.data(0, Qt.UserRole)] for it in self.tree.selectedItems() if it.data(0, Qt.UserRole) in by]

    def _update_buttons(self):
        sel = self._selected()
        self.btn_dumps.setEnabled(any(u.dumps for u in sel))
        self.btn_backups.setEnabled(any(u.backups for u in sel))
        self.btn_open.setEnabled(len(sel) == 1)
        self.btn_upscaled.setEnabled(any(u.dumps_upscaled for u in self.rows))

    def _trash(self, paths: List[str]) -> int:
        n = 0
        for p in paths:
            if os.path.exists(p) and QFile.moveToTrash(p):
                n += 1
        return n

    def _delete_dumps(self, which: Optional[List[storage.Usage]] = None):
        which = which or [u for u in self._selected() if u.dumps]
        if not which:
            return
        not_done = [u for u in which if not u.dumps_upscaled]
        size = storage.human(sum(u.dumps for u in which))
        warn = ("\n\nSome of these games haven't been upscaled yet, so their dumps would have to be made again by "
                "playing with dumping on." if not_done else "")
        if QMessageBox.question(self, "Delete texture dumps",
                                f"Move {size} of texture dumps from {len(which)} game{'s' if len(which) != 1 else ''} "
                                f"to the Recycle Bin?{warn}") != QMessageBox.Yes:
            return
        self._trash([p for u in which for p in u.paths.get("dumps", [])])
        self._scan()

    def _delete_upscaled(self):
        self._delete_dumps([u for u in self.rows if u.dumps_upscaled])

    def _trim_backups(self):
        sel = [u for u in self._selected() if u.backups]
        if not sel:
            return
        if QMessageBox.question(self, "Save backups", "Keep only the newest save backup of the selected games and "
                                "move the older ones to the Recycle Bin?") != QMessageBox.Yes:
            return
        for u in sel:
            old = saves.list_backups(self.backup_root, u.serial)[1:]
            self._trash([b.path for b in old])
        self._scan()

    def _open(self):
        sel = self._selected()
        if not sel:
            return
        u = sel[0]
        p = os.path.join(storage.textures_dir(self.data_dir), u.serial)
        if not os.path.isdir(p):
            p = saves._game_root(self.backup_root, u.serial)
        if os.path.isdir(p):
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))


# =========================================================================== problem report
def gather_report(win) -> dict:
    """Everything the report needs, from the main window."""
    lib, t = win.library_view, win.settings_tab
    exe, data_dir = t.pcsx2_exe.text().strip(), t.user_dir.text().strip()
    info = {"pctx": getattr(sys.modules.get("main") or sys.modules.get("__main__"), "APP_VERSION", "?"),
            "frozen": bool(getattr(sys, "frozen", False)), "windows": diagnostics.windows_version()}
    if exe and os.path.isfile(exe):
        info["pcsx2_version"] = pcsx2_setup.exe_version(exe)
    try:
        g = hardware.best_gpu()
        if g:
            info["gpu"] = g.name + (f", {g.vram_mb // 1024} GB" if g.vram_mb >= 1024 else "")
    except Exception:
        pass
    info["settings"] = {
        "PCSX2 found": "yes" if exe and os.path.isfile(exe) else "no",
        "PCSX2 data folder set": "yes" if data_dir and os.path.isdir(data_dir) else "no",
        "Start games in fullscreen": "on" if t.opt_fullscreen.isChecked() else "off",
        "Close PCSX2 when the game is closed": "on" if t.opt_batch.isChecked() else "off",
        "Minimize PCTX while a game runs": "on" if t.opt_minimize.isChecked() else "off",
    }
    info["last_launch"] = getattr(lib, "last_launch", None)
    if exe and os.path.isfile(exe):
        try:
            hooks = crashdoctor.scan(exe)
            info["layers"] = [l.label for l in hooks.layers] + (["ReShade"] if hooks.reshade else [])
        except Exception:
            pass
    reports = crashdoctor.crash_reports(data_dir)
    if reports:
        info["crash"] = [f"({os.path.basename(reports[0])})"] + diagnostics.tail(reports[0], 25)
    log = os.path.join(data_dir, "logs", "emulog.txt") if data_dir else ""
    if log and os.path.isfile(log):
        info["log"] = diagnostics.tail(log, 40)
    return info


class ReportDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.setWindowTitle("Report a Problem")
        self.resize(820, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Report a problem"))
        lay.addWidget(_muted("This is what helps someone find the cause: versions, how PCTX started PCSX2 last time, "
                             "how PCSX2 closed, and the end of its log. Your name and user folder are replaced with "
                             "placeholders. Add what you did at the top, then copy it or open a GitHub issue."))
        self.text = QPlainTextEdit(diagnostics.build_report(gather_report(win)))
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        lay.addWidget(self.text, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        copy = QPushButton("Copy")
        copy.clicked.connect(self._copy)
        issue = QPushButton("Open a GitHub Issue")
        issue.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        issue.setToolTip("Copies the report and opens a new issue with it filled in (you can still edit it there)")
        issue.clicked.connect(self._issue)
        for b in (close, copy, issue):
            row.addWidget(b)
        lay.addLayout(row)

    def _copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.setWindowTitle("Report a Problem (copied)")

    def _issue(self):
        self._copy()
        body = self.text.toPlainText()
        first = next((l.strip() for l in body.split("### What happened", 1)[-1].splitlines()
                      if l.strip() and not l.startswith("(") and not l.startswith("#")), "")
        title = first[:80] if first else "Problem: "
        QDesktopServices.openUrl(QUrl(diagnostics.issue_url(title, body)))
