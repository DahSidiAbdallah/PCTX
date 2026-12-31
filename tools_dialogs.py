"""PCTX's whole-library tool windows: Save Manager, Texture Packs, Storage,
Add Games to Steam and Report a Problem. What they do lives in tools_core.py
(shared with Big Picture), memcard.py, steam.py, storage.py and
diagnostics.py; the look comes from ui_kit.py."""
from __future__ import annotations

import datetime as _dt
import os
import sys
from typing import List, Optional

from PySide6.QtCore import QFile, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

import crashdoctor
import diagnostics
import hardware
import memcard
import pcsx2_setup
import saves
import steam
import storage
import texture_upscale
import theme
import tools_core
import ui_kit
from ui_kit import RichList, SidePanel, button, button_grid, heading, muted, section, stat


def _when(d: Optional[_dt.datetime]) -> str:
    return d.strftime("%d %b %Y, %H:%M") if d else ""


def _kb(n: int) -> str:
    return f"{max(1, round(n / 1024)):,} KB" if n else "0 KB"


def _n(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _settings(lib):
    return lib.parent.settings_tab


def _data_dir(lib) -> str:
    return _settings(lib).user_dir.text().strip()


def _backup_root(lib) -> str:
    return os.path.join(lib.DATA_ROOT, "save_backups")


def _game_name(lib, serial: str) -> str:
    g = lib.games.get(serial)
    return lib.display_title(g) if g else ""


def _open_folder(path: str):
    if path and os.path.exists(path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))


class ToolWindow(QDialog):
    """Base for the tool windows: a heading, a body and a footer with Close."""

    def __init__(self, lib, title: str, subtitle: str, size=(1080, 680), parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.covers = ui_kit.Covers(lib)
        self.setWindowTitle(title)
        self.resize(*size)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(20, 18, 20, 16)
        self.root.setSpacing(14)
        self.head = heading(title, subtitle)
        self.root.addWidget(self.head)
        self.body = QHBoxLayout()
        self.body.setSpacing(16)
        self.root.addLayout(self.body, 1)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(8)
        self.status = muted("")
        self.footer.addWidget(self.status, 1)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.accept)
        self.root.addLayout(self.footer)

    def finish_footer(self):
        self.footer.addWidget(self.close_btn)

    def pcsx2_closed(self) -> bool:
        r = self.lib._running
        if r and r[2].poll() is None:
            QMessageBox.information(self, "Close PCSX2 first",
                                    "PCSX2 is running and has your memory cards open. Close it, then try again.")
            return False
        return True


class PickDialog(QDialog):
    """Choose one row from a list drawn with covers (instead of a plain dropdown)."""

    def __init__(self, parent, covers, title: str, subtitle: str, rows: List[tuple], ok: str = "Choose"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 480)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        lay.addWidget(heading(title, subtitle))
        self.list = RichList(covers, 36)
        for key, row in rows:
            self.list.add(key, row)
        self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _it: self.accept())
        lay.addWidget(self.list, 1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        go = button(ok, primary=True, slot=self.accept)
        btns.addWidget(cancel)
        btns.addWidget(go)
        lay.addLayout(btns)

    @classmethod
    def choose(cls, parent, covers, title, subtitle, rows, ok="Choose"):
        if not rows:
            return None
        d = cls(parent, covers, title, subtitle, rows, ok)
        if d.exec() != QDialog.Accepted:
            return None
        keys = d.list.keys()
        return keys[0] if keys else None


# =========================================================================== Save Manager
class SaveManagerDialog(ToolWindow):
    """The saves on each memory card: export, import, copy, delete, restore."""

    def __init__(self, lib, parent=None, serial: Optional[str] = None):
        super().__init__(lib, "Save Manager",
                         "The saves on your PCSX2 memory cards. PCTX keeps a copy of a card before it changes "
                         "anything on it, so nothing is lost if you change your mind.", parent=parent)
        self.data_dir = _data_dir(lib)
        self.cards_dir = saves.memcards_dir(self.data_dir)
        self.backup_root = _backup_root(lib)
        game = lib.games.get(serial) if serial else lib._selected_game()
        self.game_serials = set(lib.discs_of(game.serial)) if game else set()
        self.game_title = lib.display_title(game) if game else ""
        self.cards: List[tools_core.CardInfo] = []

        # left: memory cards
        left = QVBoxLayout()
        left.setSpacing(8)
        left.addWidget(self._caption("Memory cards"))
        self.card_list = RichList(self.covers, 0)
        self.card_list.setFixedWidth(250)
        self.card_list.itemSelectionChanged.connect(self._load_saves)
        left.addWidget(self.card_list, 1)
        self.meter = ui_kit.Meter()
        self.meter_text = muted("")
        left.addWidget(self.meter)
        left.addWidget(self.meter_text)
        self.body.addLayout(left)

        # middle: saves
        mid = QVBoxLayout()
        mid.setSpacing(8)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search saves…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search, 1)
        self.only_game = QCheckBox(f"Only {self.game_title.replace('&', '&&')}" if game else "Only the selected game")
        self.only_game.setEnabled(bool(game))
        self.only_game.toggled.connect(self._filter)
        bar.addWidget(self.only_game)
        mid.addLayout(bar)
        self.list = RichList(self.covers, 40, multi=True)
        self.list.itemSelectionChanged.connect(self._show_selected)
        mid.addWidget(self.list, 1)
        self.empty = ui_kit.empty_state("")
        mid.addWidget(self.empty, 1)
        self.body.addLayout(mid, 1)

        # right: the selected save
        self.panel = SidePanel(320)
        sec, l = section("Save")
        self.save_stats = QHBoxLayout()
        self.stat_size, self.stat_when = stat("", "Size"), stat("", "Last saved")
        self.save_stats.addWidget(self.stat_size)
        self.save_stats.addWidget(self.stat_when)
        self.save_stats.addStretch(1)
        l.addLayout(self.save_stats)
        self.save_files = muted("")
        self.save_files.setTextInteractionFlags(Qt.TextSelectableByMouse)
        l.addWidget(self.save_files)
        self.btn_export = button("Export…", "export", self._export, tip="Save as .psu files, the format "
                                                                        "save sites and other tools use")
        self.btn_copy = button("Copy to Card…", "copy", self._copy)
        self.btn_delete = button("Delete", "remove", self._delete)
        l.addWidget(button_grid([self.btn_export, self.btn_copy, self.btn_delete], 2))
        self.panel.content.addWidget(sec)
        sec2, l2 = section("Backups")
        self.backup_note = muted("")
        l2.addWidget(self.backup_note)
        self.btn_restore = button("Restore an Older Save…", "history", self._restore)
        l2.addWidget(self.btn_restore)
        self.panel.content.addWidget(sec2)
        self.body.addWidget(self.panel)

        self.btn_import = button("Import Saves…", "import", self._import,
                                 tip="Put .psu saves (from a save site, or exported earlier) on this card")
        self.btn_folder = button("Open Cards Folder", "folder", lambda: _open_folder(self.cards_dir))
        self.btn_copies = button("Card Copies", "history", self._open_copies,
                                 tip="The copies PCTX keeps of each card before changing it")
        self.footer.insertWidget(0, self.btn_folder)
        self.footer.insertWidget(0, self.btn_copies)
        self.footer.insertWidget(0, self.btn_import)
        self.finish_footer()
        self._load_cards()
        if self.game_serials and any(s.serial in self.game_serials for c in self.cards for s in c.saves):
            self.only_game.setChecked(True)

    @staticmethod
    def _caption(text: str) -> QLabel:
        l = QLabel(text.upper())
        l.setObjectName("detailsHead")
        return l

    # ---- cards
    def _load_cards(self, keep: str = ""):
        keep = keep or self.card_path()
        self.cards = tools_core.list_cards(self.data_dir)
        self.card_list.blockSignals(True)
        self.card_list.clear()
        for c in self.cards:
            badges = []
            if c.slot:
                badges.append((f"Slot {c.slot}", "highlight"))
            if c.unformatted:
                badges.append(("Not formatted", "warning"))
            elif c.error:
                badges.append(("Can't read", "danger"))
            sub = "Empty" if c.unformatted else ("" if c.error else _n(len(c.saves), "save"))
            if os.path.isdir(c.path):
                sub += " · folder card"
            self.card_list.add(c.path, {"title": os.path.splitext(c.name)[0] if not os.path.isdir(c.path) else c.name,
                                        "sub": sub, "badges": badges})
        self.card_list.blockSignals(False)
        if not self.card_list.select_key(keep) and self.card_list.count():
            self.card_list.setCurrentRow(0)
        if not self.cards:
            self._load_saves()

    def card(self) -> Optional[tools_core.CardInfo]:
        p = self.card_path()
        return next((c for c in self.cards if c.path == p), None)

    def card_path(self) -> str:
        keys = self.card_list.keys() if hasattr(self, "card_list") else []
        return keys[0] if keys else ""

    def _load_saves(self):
        c = self.card()
        self.list.clear()
        if c and c.capacity:
            self.meter.set_fraction(c.used / c.capacity)
            self.meter_text.setText(f"{storage.human(c.used)} used · {storage.human(c.free)} free")
        else:
            self.meter.set_fraction(0)
            self.meter_text.setText(f"{storage.human(c.used)} in saves" if c and not c.error else "")
        self.meter.setVisible(bool(c and c.capacity))
        for s in sorted(c.saves if c else [], key=lambda s: s.modified.timestamp() if s.modified else 0, reverse=True):
            game = _game_name(self.lib, s.serial)
            sub = " · ".join(x for x in (game if game and game.lower() != (s.title or "").lower() else "",
                                        s.name) if x)
            self.list.add(s.name, {"title": s.title or s.name, "sub": sub, "serial": s.serial,
                                   "value": _kb(s.size), "value2": _when(s.modified),
                                   "search": f"{s.title} {game} {s.name} {s.serial}".lower(),
                                   "game": s.serial in self.game_serials})
        self._filter()

    def _filter(self):
        c = self.card()
        needle = self.search.text().strip().lower()
        only = self.only_game.isChecked()
        shown = 0
        for i in range(self.list.count()):
            it = self.list.item(i)
            row = it.data(ui_kit.ROW_ROLE)
            hide = (needle and needle not in row["search"]) or (only and not row["game"])
            it.setHidden(bool(hide))
            shown += not hide
        if not c:
            msg = "No memory cards yet. PCSX2 makes one the first time a game saves."
        elif c.unformatted:
            msg = ("This card is empty and not formatted yet. A game formats it the first time it saves, or you "
                   "can format it in the PS2 menu (System > Start BIOS in PCSX2).")
        elif c.error:
            msg = c.error
        elif not c.saves:
            msg = "No saves on this card yet."
        elif not shown:
            msg = f"No saves of {self.game_title} on this card." if only and not needle else "No saves match."
        else:
            msg = ""
        self.empty.setText(msg)
        self.empty.setVisible(bool(msg))
        self.list.setVisible(not msg)
        self.btn_import.setEnabled(bool(c and not c.error))
        first = next((i for i in range(self.list.count()) if not self.list.item(i).isHidden()), None)
        if first is not None and not [it for it in self.list.selectedItems() if not it.isHidden()]:
            self.list.setCurrentRow(first)
        self._show_selected()

    def _chosen(self) -> List[str]:
        return [it.data(ui_kit.KEY_ROLE) for it in self.list.selectedItems() if not it.isHidden()]

    def _info(self, name: str) -> Optional[memcard.SaveInfo]:
        c = self.card()
        return next((s for s in c.saves if s.name == name), None) if c else None

    def _show_selected(self):
        names = self._chosen()
        if not names:
            self.panel.show_empty("Select a save to see it here." if self.list.count() else "")
            self.panel.set_cover(None)
            return
        self.panel.show_content()
        if len(names) == 1:
            s = self._info(names[0])
            game = _game_name(self.lib, s.serial)
            self.panel.set_cover(self.covers.get(s.serial, 150, 200, self.devicePixelRatioF(), 8))
            self.panel.title.setText(s.title or s.name)
            self.panel.meta.setText(" · ".join(x for x in (game, s.serial, s.name) if x))
            self.stat_size.set(_kb(s.size))
            self.stat_when.set(s.modified.strftime("%d %b %Y") if s.modified else "–")
            try:
                files = memcard.open_card(self.card_path()).read_save(s.name).files
                self.save_files.setText(_n(len(files), "file") + ": " + ", ".join(f.name for f in files[:6])
                                        + ("…" if len(files) > 6 else ""))
            except (memcard.CardError, OSError):
                self.save_files.setText("")
        else:
            infos = [self._info(n) for n in names]
            self.panel.set_cover(None)
            self.panel.title.setText(f"{len(names)} saves selected")
            self.panel.meta.setText("")
            self.stat_size.set(_kb(sum(s.size for s in infos)))
            self.stat_when.set("–")
            self.save_files.setText("")
        serials = {s.serial for s in (self._info(n) for n in names) if s and s.serial}
        game_serials = set()
        for ser in serials:
            game_serials |= set(self.lib.discs_of(ser)) if ser in self.lib.games else {ser}
        self._restore_for = game_serials
        self.backup_note.setText("PCTX backs up a game's saves each time you start it from PCTX. Bring back one "
                                 "of those without touching the rest of the card.")
        self.btn_restore.setEnabled(len(serials) == 1)
        others = len(self.cards) > 1
        self.btn_copy.setEnabled(others)
        self.btn_copy.setToolTip("" if others else "There's no other memory card to copy to.")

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
        try:
            card = memcard.open_card(self.card_path())
            for name, path in targets:
                with open(path, "wb") as f:
                    f.write(memcard.to_psu(card.read_save(name)))
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Export failed", str(e))
            return
        if targets:
            self.status.setText(f"Exported {_n(len(targets), 'save')}.")

    def _write(self, card_path: str, items: List[memcard.Save]) -> bool:
        try:
            card = memcard.open_card(card_path)
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Save Manager", str(e))
            return False
        clash = [s.name for s in items if card.has_save(s.name)]
        if clash and QMessageBox.question(
                self, "Replace saves?", f"{os.path.basename(card_path)} already has "
                f"{_n(len(clash), 'save')} with the same name ({', '.join(clash[:3])}"
                f"{'…' if len(clash) > 3 else ''}). Replace {'it' if len(clash) == 1 else 'them'}?") != QMessageBox.Yes:
            return False
        try:
            tools_core.write_saves(card_path, items, self.backup_root, replace=True)
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Save Manager", str(e))
            return False
        return True

    def _import(self):
        if not self.pcsx2_closed():
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Import saves", "", "PS2 saves (*.psu);;All files (*)")
        items = []
        for p in paths:
            if p.lower().endswith((".max", ".cbs", ".xps", ".sps")):
                QMessageBox.information(self, "Not supported yet",
                                        f"{os.path.basename(p)} is in a format PCTX can't read yet. Only .psu "
                                        "saves can be imported for now.")
                continue
            try:
                with open(p, "rb") as f:
                    items.append(memcard.from_psu(f.read()))
            except (memcard.CardError, OSError) as e:
                QMessageBox.warning(self, "Import", f"{os.path.basename(p)}: {e}")
        if items and self._write(self.card_path(), items):
            self.status.setText(f"Imported {_n(len(items), 'save')}.")
        self._load_cards()

    def _copy(self):
        names = self._chosen()
        if not names or not self.pcsx2_closed():
            return
        rows = [(c.path, {"title": c.name, "sub": ("Not formatted" if c.unformatted else _n(len(c.saves), "save")),
                          "badges": [(f"Slot {c.slot}", "highlight")] if c.slot else [],
                          "value": f"{storage.human(c.free)} free" if not c.error else ""})
                for c in self.cards if c.path != self.card_path() and not c.error]
        if not rows:
            QMessageBox.information(self, "Copy to Card", "There's no other formatted memory card to copy to.")
            return
        dest = PickDialog.choose(self, self.covers, "Copy to which card?",
                                 f"{_n(len(names), 'save')} from {os.path.basename(self.card_path())}", rows, "Copy")
        if not dest:
            return
        items = [memcard.open_card(self.card_path()).read_save(n) for n in names]
        if self._write(dest, items):
            self.status.setText(f"Copied {_n(len(items), 'save')} to {os.path.basename(dest)}.")
            self._load_cards()

    def _delete(self):
        names = self._chosen()
        if not names or not self.pcsx2_closed():
            return
        if QMessageBox.question(self, "Delete saves",
                                f"Delete {_n(len(names), 'save')} from {os.path.basename(self.card_path())}?\n\n"
                                "PCTX keeps a copy of the card as it is now (Card Copies), so this can be "
                                "undone.") != QMessageBox.Yes:
            return
        try:
            tools_core.delete_saves(self.card_path(), names, self.backup_root)
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Delete failed", str(e))
        self.status.setText(f"Deleted {_n(len(names), 'save')}.")
        self._load_cards()

    def _restore(self):
        serials = getattr(self, "_restore_for", set())
        if not serials or not self.pcsx2_closed():
            return
        found = tools_core.backed_up_saves(self.backup_root, serials)
        if not found:
            QMessageBox.information(self, "Restore an Older Save",
                                    "There are no backed-up saves of this game yet. PCTX backs them up each time "
                                    "you start the game from PCTX (Settings > Playing).")
            return
        rows = [(i, {"title": b.title or b.name, "sub": f"Backed up {b.label} · from {b.card_name}",
                     "serial": memcard.serial_of(b.name), "value": _when(b.modified)}) for i, b in enumerate(found)]
        i = PickDialog.choose(self, self.covers, "Restore an older save",
                              f"It goes on {os.path.basename(self.card_path())}, replacing the save with the same "
                              "name. The card is copied first.", rows, "Restore")
        if i is None:
            return
        try:
            tools_core.restore_save(found[i], self.card_path(), self.backup_root)
        except (memcard.CardError, OSError) as e:
            QMessageBox.warning(self, "Restore failed", str(e))
            return
        self.status.setText(f"Restored {found[i].title or found[i].name}.")
        self._load_cards()

    def _open_copies(self):
        p = tools_core.card_copies_dir(self.backup_root, self.card_path()) if self.card_path() else ""
        if p and os.path.isdir(p):
            _open_folder(p)
        else:
            QMessageBox.information(self, "Card Copies", "PCTX hasn't needed to copy this card yet. It makes a "
                                    "copy each time it changes the card.")


# =========================================================================== Texture Packs
class TexturePacksDialog(ToolWindow):
    """Every game's texture pack, dumped textures and AI upscale in one place."""

    FILTERS = [("all", "All games"), ("pack", "With a texture pack"), ("dumps", "With dumped textures"),
               ("none", "Nothing yet")]

    def __init__(self, lib, serial: Optional[str] = None, parent=None):
        super().__init__(lib, "Texture Packs",
                         "The texture pack and dumped textures of each game. To find and install packs online, "
                         "use a game's Enhancements.", parent=parent)
        self.data_dir = _data_dir(lib)
        self.tex = storage.textures_dir(self.data_dir) if self.data_dir else ""
        self.info: dict = {}

        left = QVBoxLayout()
        left.setSpacing(8)
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search games…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        bar.addWidget(self.search, 1)
        self.kind = QComboBox()
        for k, label in self.FILTERS:
            self.kind.addItem(label, k)
        self.kind.currentIndexChanged.connect(self._filter)
        bar.addWidget(self.kind)
        left.addLayout(bar)
        self.list = RichList(self.covers, 40)
        self.list.itemSelectionChanged.connect(self._show_selected)
        left.addWidget(self.list, 1)
        self.empty = ui_kit.empty_state("")
        left.addWidget(self.empty, 1)
        self.body.addLayout(left, 1)

        self.panel = SidePanel(350)
        # texture pack
        sec, l = section("Texture pack")
        self.pack_state = QLabel()
        self.pack_state.setWordWrap(True)
        self.pack_state.setTextFormat(Qt.RichText)
        l.addWidget(self.pack_state)
        row = QHBoxLayout()
        self.stat_files, self.stat_size = stat("", "Textures"), stat("", "Size")
        row.addWidget(self.stat_files)
        row.addWidget(self.stat_size)
        row.addStretch(1)
        self.pack_stats = QWidget()
        self.pack_stats.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        l.addWidget(self.pack_stats)
        self.btn_pack_open = button("Open Folder", "folder", lambda: self._open("pack"))
        self.btn_pack_remove = button("Remove", "remove", self._remove_pack)
        self.btn_zip = button("Install ZIP/7z…", "download", lambda: self._install(archive=True),
                              tip="Install a texture pack you downloaded as this game's pack")
        self.btn_dir = button("Install Folder…", "folder", lambda: self._install(archive=False))
        l.addWidget(button_grid([self.btn_pack_open, self.btn_pack_remove, self.btn_zip, self.btn_dir], 2))
        self.btn_find = button("Find Packs Online…", "enhance", self._find_online,
                               tip="Opens this game's Enhancements on the Texture Packs tab")
        l.addWidget(self.btn_find)
        self.panel.content.addWidget(sec)
        # dumps
        sec2, l2 = section("Dumped textures")
        self.dump_state = QLabel()
        self.dump_state.setWordWrap(True)
        self.dump_state.setTextFormat(Qt.RichText)
        l2.addWidget(self.dump_state)
        self.btn_dump_open = button("Open Folder", "folder", lambda: self._open("dumps"))
        self.btn_dump_delete = button("Delete Dumps", "remove", self._delete_dumps)
        l2.addWidget(button_grid([self.btn_dump_open, self.btn_dump_delete], 2))
        self.btn_upscale = button("Make an AI Upscale…", "enhance", self._find_online,
                                  tip="Upscale this game's dumped textures (Enhancements > Texture Packs)")
        l2.addWidget(self.btn_upscale)
        self.panel.content.addWidget(sec2)
        # PCSX2
        sec3, l3 = section("In PCSX2")
        self.opt_replace = QCheckBox("Load texture packs")
        self.opt_replace.setToolTip("PCSX2's \"Load texture replacements\". Packs do nothing while it's off.")
        self.opt_dump = QCheckBox("Dump textures while playing")
        self.opt_dump.setToolTip("Saves each game's original textures as you play, for an AI upscale. It slows "
                                 "PCSX2 down, so turn it off again afterwards.")
        self.opt_replace.toggled.connect(lambda on: self._set_option("LoadTextureReplacements", on))
        self.opt_dump.toggled.connect(lambda on: self._set_option("DumpReplaceableTextures", on))
        l3.addWidget(self.opt_replace)
        l3.addWidget(self.opt_dump)
        self.opt_note = muted("These apply to every game.")
        l3.addWidget(self.opt_note)
        self.panel.content.addWidget(sec3)
        self.body.addWidget(self.panel)

        self.btn_folder = button("Open Textures Folder", "folder", lambda: _open_folder(self.tex))
        self.footer.insertWidget(0, self.btn_folder)
        self.finish_footer()
        self._want = serial
        self._load_options()
        self._scan()

    # ---- data
    def _scan(self):
        if not self.tex:
            self.status.setText("Set PCSX2's data folder in Settings first.")
            self._fill()
            return
        self.status.setText("Looking through your texture folders…")
        serials = list(self.lib.games)
        self.lib._run_task(lambda _p: tools_core.texture_overview(self.tex, serials), self._scanned, busy=False)

    def _scanned(self, info, error):
        if error:
            self.status.setText(f"Couldn't read the textures folder: {error}")
            return
        self.info = info or {}
        packs = sum(1 for t in self.info.values() if t.has_pack)
        total = sum(t.pack_bytes + t.dump_bytes for t in self.info.values())
        self.status.setText(f"{_n(packs, 'game')} with a texture pack · {storage.human(total)} in all")
        self._fill()

    def _row(self, serial: str) -> dict:
        t = self.info.get(serial) or tools_core.TextureInfo(serial)
        name = _game_name(self.lib, serial) or f"{serial} (not in your library)"
        badges, bits = [], [serial]
        if t.linked_from:
            badges.append((f"Shares {t.linked_from}'s pack", "tag"))
        elif t.has_pack:
            badges.append(("Texture pack", "success"))
            bits.append(_n(t.pack_files, "texture"))
        if t.has_dumps:
            badges.append(("Upscaled" if t.upscaled else f"{t.dump_files:,} dumped", "highlight" if t.upscaled
                           else "warning"))
        total = t.pack_bytes + t.dump_bytes
        return {"title": name, "sub": " · ".join(bits), "serial": serial, "badges": badges,
                "value": storage.human(total) if total else "", "dim": not (t.has_pack or t.has_dumps),
                "kind": "pack" if t.has_pack else ("dumps" if t.has_dumps else "none"),
                "dumps": t.has_dumps, "search": f"{name} {serial}".lower()}

    def _fill(self):
        keep = (self.list.keys() or [self._want])[0]
        self.list.clear()
        serials = set(self.lib.games) | set(self.info)
        # the later discs of a set share the first disc's entry
        hidden = {s for ss in getattr(self.lib, "disc_sets", {}).values() for s in ss[1:]}
        rows = [self._row(s) for s in serials if s not in hidden or (self.info.get(s) and
                                                                      (self.info[s].has_pack or self.info[s].has_dumps))]
        rows.sort(key=lambda r: (r["kind"] == "none", r["title"].upper()))
        for r in rows:
            self.list.add(r["serial"], r)
        self._filter()
        if keep:
            self.list.select_key(keep)
        self._want = None

    def _filter(self):
        needle = self.search.text().strip().lower()
        kind = self.kind.currentData()
        shown = 0
        for i in range(self.list.count()):
            it = self.list.item(i)
            r = it.data(ui_kit.ROW_ROLE)
            ok = (not needle or needle in r["search"]) and (
                kind == "all" or (kind == "pack" and r["kind"] == "pack") or (kind == "dumps" and r["dumps"])
                or (kind == "none" and r["kind"] == "none"))
            it.setHidden(not ok)
            shown += ok
        self.empty.setText("No games match." if self.list.count() else "Your library is empty.")
        self.empty.setVisible(not shown)
        self.list.setVisible(bool(shown))
        if shown and not [it for it in self.list.selectedItems() if not it.isHidden()]:
            first = next(i for i in range(self.list.count()) if not self.list.item(i).isHidden())
            self.list.setCurrentRow(first)
        self._show_selected()

    def serial(self) -> str:
        keys = [it.data(ui_kit.KEY_ROLE) for it in self.list.selectedItems() if not it.isHidden()]
        return keys[0] if keys else ""

    def _show_selected(self):
        s = self.serial()
        if not s:
            self.panel.show_empty("Select a game.")
            self.panel.set_cover(None)
            return
        self.panel.show_content()
        t = self.info.get(s) or tools_core.TextureInfo(s)
        from main import region_for_serial
        self.panel.set_cover(self.covers.get(s, 150, 200, self.devicePixelRatioF(), 8))
        self.panel.title.setText(_game_name(self.lib, s) or s)
        self.panel.meta.setText(" · ".join(x for x in (s, region_for_serial(s)) if x))
        c = theme.CLASSIC
        if t.linked_from:
            self.pack_state.setText(f"<span style='color:{c['tag']}'>●</span> Uses the pack installed for "
                                    f"<b>{t.linked_from}</b>, without a copy. Removing it here only unlinks it.")
        elif t.has_pack:
            self.pack_state.setText(f"<span style='color:{c['success']}'>●</span> Installed")
        else:
            self.pack_state.setText(f"<span style='color:{c['muted']}'>○</span> No texture pack installed.")
        if t.variants:
            self.pack_state.setText(self.pack_state.text() + f"<br><span style='color:{c['muted']}'>Also in the "
                                    f"folder: {', '.join(t.variants)} (PCSX2 only reads replacements).</span>")
        self.pack_stats.setVisible(t.has_pack)
        self.stat_files.set(f"{t.pack_files:,}")
        self.stat_size.set(storage.human(t.pack_bytes))
        self.btn_pack_open.setEnabled(t.has_pack)
        self.btn_pack_remove.setEnabled(t.has_pack)
        self.btn_pack_remove.setText("Unlink" if t.linked_from else "Remove")
        in_lib = s in self.lib.games
        self.btn_find.setEnabled(in_lib)
        self.btn_upscale.setEnabled(in_lib and t.has_dumps)
        if t.has_dumps:
            extra = (" All of them have an upscaled copy, so they can go." if t.upscaled else
                     " Make an AI upscale from them, or delete them if you don't need them.")
            self.dump_state.setText(f"<b>{t.dump_files:,}</b> textures, {storage.human(t.dump_bytes)}.{extra}")
        else:
            self.dump_state.setText(f"<span style='color:{c['muted']}'>None. Turn on \"Dump textures while "
                                    "playing\" below and play for a while to make some.</span>")
        self.btn_dump_open.setEnabled(t.has_dumps)
        self.btn_dump_delete.setEnabled(t.has_dumps)

    def _load_options(self):
        ini = _settings(self.lib)._ini_path()
        from main import ini_get_bool
        for cb, key in ((self.opt_replace, "LoadTextureReplacements"), (self.opt_dump, "DumpReplaceableTextures")):
            v = ini_get_bool(ini, key, "EmuCore/GS") if os.path.isfile(ini) else None
            cb.blockSignals(True)
            cb.setChecked(bool(v))
            cb.setEnabled(os.path.isfile(ini))
            cb.blockSignals(False)
        if not os.path.isfile(ini):
            self.opt_note.setText("PCSX2's settings file wasn't found. Check PCSX2's data folder in Settings.")

    def _set_option(self, key: str, on: bool):
        from main import ini_set_bool
        if not ini_set_bool(_settings(self.lib)._ini_path(), key, on, "EmuCore/GS"):
            QMessageBox.warning(self, "Texture Packs", "Couldn't change PCSX2's settings. Is PCSX2 open? Close it "
                                "and try again.")
            self._load_options()

    # ---- actions
    def _open(self, which: str):
        s = self.serial()
        d = (texture_upscale.replacement_textures_dir(self.tex, s) if which == "pack"
             else texture_upscale.dumped_textures_dir(self.tex, s))
        _open_folder(os.path.realpath(d))

    def _remove_pack(self):
        s = self.serial()
        t = self.info.get(s)
        if not t or not t.has_pack:
            return
        d = texture_upscale.replacement_textures_dir(self.tex, s)
        name = _game_name(self.lib, s) or s
        if t.linked_from:
            if QMessageBox.question(self, "Unlink texture pack", f"Stop {name} using {t.linked_from}'s pack? The "
                                    "pack itself stays installed.") != QMessageBox.Yes:
                return
            texture_upscale.remove_pack_dir(d)
        else:
            if QMessageBox.question(self, "Remove texture pack",
                                    f"Move {name}'s texture pack ({storage.human(t.pack_bytes)}) to the Recycle "
                                    "Bin?") != QMessageBox.Yes:
                return
            if not QFile.moveToTrash(d):
                texture_upscale.remove_pack_dir(d)
        self.lib._refresh_library()
        self._rescan_one(s)

    def _delete_dumps(self):
        s = self.serial()
        t = self.info.get(s)
        if not t or not t.has_dumps:
            return
        warn = "" if t.upscaled else ("\n\nThey haven't all been upscaled, so to make an upscale later you'd "
                                      "have to play with dumping on again.")
        if QMessageBox.question(self, "Delete dumped textures", f"Move {t.dump_files:,} dumped textures "
                                f"({storage.human(t.dump_bytes)}) to the Recycle Bin?{warn}") != QMessageBox.Yes:
            return
        QFile.moveToTrash(texture_upscale.dumped_textures_dir(self.tex, s))
        self._rescan_one(s)

    def _install(self, archive: bool):
        s = self.serial()
        if not s:
            return
        if archive:
            src, _ = QFileDialog.getOpenFileName(self, "Texture pack", "", "Archives (*.zip *.7z *.rar);;All files (*)")
        else:
            src = QFileDialog.getExistingDirectory(self, "Texture pack folder")
        if not src:
            return
        t = self.info.get(s)
        if t and t.has_pack and QMessageBox.question(
                self, "Replace texture pack", "This game already has a texture pack. Replace it?") != QMessageBox.Yes:
            return
        self.status.setText("Installing the texture pack…")
        for b in (self.btn_zip, self.btn_dir):
            b.setEnabled(False)

        def done(err, error):
            for b in (self.btn_zip, self.btn_dir):
                b.setEnabled(True)
            err = err or (str(error) if error else "")
            if err:
                self.status.setText("")
                QMessageBox.warning(self, "Couldn't install the pack", err)
                return
            self.status.setText("Texture pack installed.")
            if not self.opt_replace.isChecked() and self.opt_replace.isEnabled():
                self.opt_replace.setChecked(True)
            self.lib._refresh_library()
            self._rescan_one(s)
        self.lib._run_task(lambda _p: tools_core.install_pack(src, self.tex, s), done, busy=False)

    def _rescan_one(self, s: str):
        self.info[s] = tools_core.texture_info(self.tex, s)
        for i in range(self.list.count()):
            it = self.list.item(i)
            if it.data(ui_kit.KEY_ROLE) == s:
                it.setData(ui_kit.ROW_ROLE, self._row(s))
        self._filter()

    def _find_online(self):
        s = self.serial()
        if s in self.lib.games:
            self.accept()
            self.lib._selected_serial = s
            self.lib.select_serial(s) if hasattr(self.lib, "select_serial") else None
            QTimer.singleShot(0, lambda: self.lib._sync_selected(tab="textures"))


# =========================================================================== Storage
class StorageDialog(ToolWindow):
    """Disk space per game, and clearing what isn't needed."""

    def __init__(self, lib, parent=None):
        super().__init__(lib, "Storage",
                         "How much space each game's files take. Texture dumps are only needed to make an AI "
                         "upscale, so once a game's dumps are upscaled they can go. Deleted files go to the "
                         "Recycle Bin.", size=(900, 660), parent=parent)
        self.data_dir = _data_dir(lib)
        self.backup_root = _backup_root(lib)
        self.rows: List[storage.Usage] = []
        col = QVBoxLayout()
        col.setSpacing(10)
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.t_total, self.t_packs, self.t_dumps, self.t_other = (stat("…", "In all"), stat("…", "Texture packs"),
                                                                  stat("…", "Texture dumps"),
                                                                  stat("…", "Save states and backups"))
        for t in (self.t_total, self.t_packs, self.t_dumps, self.t_other):
            box, l = section("")
            box.head.hide()
            l.addWidget(t)
            tiles.addWidget(box, 1)
        col.addLayout(tiles)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setFixedHeight(4)
        self.bar.setTextVisible(False)
        col.addWidget(self.bar)
        self.list = RichList(self.covers, 36, multi=True)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        col.addWidget(self.list, 1)
        self.body.addLayout(col, 1)
        self.btn_dumps = button("Delete Dumps", "remove", self._delete_dumps)
        self.btn_upscaled = button("Delete All Upscaled Dumps", "remove", self._delete_upscaled,
                                   tip="Dumps of every game whose dumped textures all have an upscaled copy")
        self.btn_backups = button("Keep Newest Backup Only", "history", self._trim_backups)
        self.btn_open = button("Open Folder", "folder", self._open)
        for b in (self.btn_open, self.btn_backups, self.btn_upscaled, self.btn_dumps):
            self.footer.insertWidget(0, b)
        self.status.hide()
        self.finish_footer()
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
            self.t_total.set("–")
            QMessageBox.warning(self, "Storage", f"Couldn't add up the files: {error}")
            return
        self.rows = rows or []
        keep = self.list.keys()
        self.list.clear()
        for u in self.rows:
            name = _game_name(self.lib, u.serial) or f"{u.serial} (not in your library)"
            parts = [f"Packs {storage.human(u.packs)}" if u.packs else "",
                     f"Dumps {storage.human(u.dumps)}" if u.dumps else "",
                     f"States {storage.human(u.states)}" if u.states else "",
                     f"Backups {storage.human(u.backups)}" if u.backups else ""]
            badges = [("Dumps upscaled", "highlight")] if u.dumps_upscaled else []
            self.list.add(u.serial, {"title": name, "sub": "  ·  ".join(p for p in parts if p), "serial": u.serial,
                                     "badges": badges, "value": storage.human(u.total)})
        for k in keep:
            self.list.select_key(k)
        self.t_total.set(storage.human(sum(u.total for u in self.rows)))
        self.t_packs.set(storage.human(sum(u.packs for u in self.rows)))
        self.t_dumps.set(storage.human(sum(u.dumps for u in self.rows)))
        self.t_other.set(storage.human(sum(u.states + u.backups for u in self.rows)))
        self._update_buttons()

    def _selected(self) -> List[storage.Usage]:
        by = {u.serial: u for u in self.rows}
        return [by[k] for k in self.list.keys() if k in by]

    def _update_buttons(self):
        sel = self._selected()
        self.btn_dumps.setEnabled(any(u.dumps for u in sel))
        self.btn_backups.setEnabled(any(u.backups for u in sel))
        self.btn_open.setEnabled(len(sel) == 1)
        self.btn_upscaled.setEnabled(any(u.dumps_upscaled for u in self.rows))

    @staticmethod
    def _trash(paths: List[str]) -> int:
        return sum(1 for p in paths if os.path.exists(p) and QFile.moveToTrash(p))

    def _delete_dumps(self, which: Optional[List[storage.Usage]] = None):
        which = which or [u for u in self._selected() if u.dumps]
        if not which:
            return
        not_done = [u for u in which if not u.dumps_upscaled]
        size = storage.human(sum(u.dumps for u in which))
        warn = ("\n\nSome of these games haven't been upscaled yet, so their dumps would have to be made again by "
                "playing with dumping on." if not_done else "")
        if QMessageBox.question(self, "Delete texture dumps",
                                f"Move {size} of texture dumps from {_n(len(which), 'game')} to the Recycle Bin?"
                                f"{warn}") != QMessageBox.Yes:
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
            self._trash([b.path for b in saves.list_backups(self.backup_root, u.serial)[1:]])
        self._scan()

    def _open(self):
        sel = self._selected()
        if not sel:
            return
        u = sel[0]
        p = os.path.join(storage.textures_dir(self.data_dir), u.serial)
        if not os.path.isdir(p):
            p = saves._game_root(self.backup_root, u.serial)
        _open_folder(p)


# =========================================================================== Steam
def steam_shortcuts(lib, serials: List[str], fullscreen: bool, batch: bool) -> List[steam.Shortcut]:
    """Steam shortcuts that start PCSX2 straight into each game."""
    import bigpicture
    from main import cover_cache_path
    exe = os.path.normpath(_settings(lib).pcsx2_exe.text().strip())
    out = []
    for name, g in steam_games(lib):
        if g.serial not in serials:
            continue
        cmd = pcsx2_setup.launch_command(exe, g.source_path, fullscreen=fullscreen, batch=batch)
        options = " ".join(f'"{x}"' if " " in x or not x.startswith("-") else x for x in cmd[1:])
        cover = cover_cache_path(g.serial, lib.COVER_CACHE_DIR)
        hero = bigpicture.backdrop_path(cover)
        out.append(steam.Shortcut(name, exe, os.path.dirname(exe), options, icon=exe,
                                  cover=cover if os.path.isfile(cover) else "",
                                  hero=hero if hero and os.path.isfile(hero) else ""))
    return out


def steam_games(lib):
    """(name in Steam, GameEntry) for every playable disc, one row per disc."""
    out = []
    for g in sorted(lib.games.values(), key=lambda g: lib.display_title(g).upper()):
        if not g.source_path:
            continue
        discs = lib.discs_of(g.serial)
        name = lib.display_title(lib.games[discs[0]]) if len(discs) > 1 else lib.display_title(g)
        if len(discs) > 1:
            name = f"{name} (Disc {discs.index(g.serial) + 1})"
        out.append((name, g))
    return out


class SteamDialog(ToolWindow):
    """Add games to Steam as shortcuts that start PCSX2 straight into them."""

    def __init__(self, lib, parent=None):
        super().__init__(lib, "Add Games to Steam",
                         "Each game becomes a non-Steam game in your Steam library, with its cover, and starts "
                         "PCSX2 straight into it. Play from Steam Big Picture with a controller; PCTX doesn't have "
                         "to be open.", size=(820, 700), parent=parent)
        self.steam = steam.steam_dir()
        col = QVBoxLayout()
        col.setSpacing(10)
        row = QHBoxLayout()
        row.addWidget(QLabel("Steam account"))
        self.account = QComboBox()
        for a in steam.accounts(self.steam) if self.steam else []:
            self.account.addItem(a.name + ("  (signed in last)" if a.recent else ""), a)
        row.addWidget(self.account, 1)
        row.addSpacing(12)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search games…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        row.addWidget(self.search, 1)
        col.addLayout(row)
        self.list = RichList(self.covers, 34)
        self.list.itemChanged.connect(lambda _it: self._count())
        col.addWidget(self.list, 1)
        sel = QHBoxLayout()
        for text, on in (("Select All", True), ("Select None", False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, on=on: self._select_all(on))
            sel.addWidget(b)
        sel.addSpacing(16)
        self.fullscreen = QCheckBox("Start in fullscreen")
        self.fullscreen.setChecked(True)
        self.batch = QCheckBox("Close PCSX2 when the game is closed")
        self.batch.setToolTip("You're back in Steam as soon as you quit the game.")
        self.batch.setChecked(_settings(lib).opt_batch.isChecked())
        sel.addWidget(self.fullscreen)
        sel.addWidget(self.batch)
        sel.addStretch(1)
        col.addLayout(sel)
        self.body.addLayout(col, 1)
        self.btn_add = button("Add to Steam", "steam", self._add, primary=True)
        self.finish_footer()
        self.footer.addWidget(self.btn_add)
        self.account.currentIndexChanged.connect(self._fill)
        self._fill()

    def _fill(self):
        self.list.blockSignals(True)
        self.list.clear()
        a = self.account.currentData()
        existing = set(steam.existing_names(a.config(self.steam))) if a else set()
        for name, g in steam_games(self.lib):
            there = name in existing
            self.list.add(g.serial, {"title": name, "sub": g.serial, "serial": g.serial,
                                     "badges": [("In Steam", "success")] if there else []},
                          checkable=True, checked=not there)
        self.list.blockSignals(False)
        self.btn_add.setEnabled(bool(self.steam and a))
        if not self.steam:
            self.status.setText("Steam isn't installed on this PC (or PCTX couldn't find it).")
        elif not a:
            self.status.setText("Sign in to Steam once on this PC, then try again.")
        self._filter()

    def _filter(self):
        needle = self.search.text().strip().lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(bool(needle) and needle not in it.data(ui_kit.ROW_ROLE)["title"].lower())
        self._count()

    def _count(self):
        if self.steam and self.account.currentData():
            n = len(self.list.checked_keys())
            self.status.setText(f"{_n(n, 'game')} selected. Games already in Steam are updated if you tick them.")
            self.btn_add.setEnabled(n > 0)

    def _select_all(self, on: bool):
        for i in range(self.list.count()):
            if not self.list.item(i).isHidden():
                self.list.item(i).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _add(self):
        exe = _settings(self.lib).pcsx2_exe.text().strip()
        if not exe or not os.path.isfile(exe):
            QMessageBox.warning(self, "PCSX2 not set", "Choose the PCSX2 program under Settings > PCSX2 first.")
            return
        if steam.is_running():
            QMessageBox.information(self, "Close Steam first",
                                    "Steam rewrites its list of non-Steam games when it closes, so it would undo "
                                    "this. Close Steam (Steam > Exit, not just the window), then press Add again.")
            return
        serials = self.list.checked_keys()
        if not serials:
            return
        try:
            added, updated = steam.add_shortcuts(self.account.currentData().config(self.steam),
                                                 steam_shortcuts(self.lib, serials, self.fullscreen.isChecked(),
                                                                 self.batch.isChecked()))
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Couldn't add to Steam", str(e))
            return
        QMessageBox.information(self, "Added to Steam", steam_result(added, updated))
        self._fill()


def steam_result(added: int, updated: int) -> str:
    parts = ([f"added {_n(added, 'game')}"] if added else []) + ([f"updated {updated}"] if updated else [])
    return (f"PCTX {' and '.join(parts) or 'had nothing to change'}. Start Steam and they'll be in your library, "
            "in a PCSX2 collection.")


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
        "Mode": "Big Picture" if win.ui_mode == theme.MODE_BIG_PICTURE else "Classic",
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


def open_issue(body: str):
    """Copy the report and open a pre-filled GitHub issue."""
    QApplication.clipboard().setText(body)
    first = next((l.strip() for l in body.split("### What happened", 1)[-1].splitlines()
                  if l.strip() and not l.startswith("(") and not l.startswith("#")), "")
    QDesktopServices.openUrl(QUrl(diagnostics.issue_url(first[:80] if first else "Problem: ", body)))


class ReportDialog(QDialog):
    def __init__(self, win, parent=None):
        super().__init__(parent or win)
        self.setWindowTitle("Report a Problem")
        self.resize(820, 680)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        lay.addWidget(heading("Report a problem",
                              "What helps find the cause: versions, how PCTX last started PCSX2, how PCSX2 closed "
                              "and the end of its log. Your name and user folder are replaced with placeholders. "
                              "Say what you did at the top, then copy it or open a GitHub issue."))
        self.text = QPlainTextEdit(diagnostics.build_report(gather_report(win)))
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        c = theme.CLASSIC
        self.text.setStyleSheet(f"QPlainTextEdit {{ background: {c['base']}; border: 1px solid {c['section_border']};"
                                f" border-radius: 6px; padding: 8px; }}")
        lay.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.note = muted("")
        row.addWidget(self.note, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        copy = button("Copy", "copy", self._copy)
        issue = button("Open a GitHub Issue", "launch", self._issue, primary=True,
                       tip="Copies the report and opens a new issue with it filled in (you can still edit it there)")
        for b in (close, copy, issue):
            row.addWidget(b)
        lay.addLayout(row)

    def _copy(self):
        QApplication.clipboard().setText(self.text.toPlainText())
        self.note.setText("Copied.")

    def _issue(self):
        open_issue(self.text.toPlainText())
        self.note.setText("Copied, and opened GitHub in your browser.")
