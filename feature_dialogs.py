"""PCTX's helper windows for the library as a whole: the first-run setup
guide, setting up many games at once, update checks, per-game settings with
recommendations, save backups and CHD conversion. The work itself lives on
LibraryView (main.py) and runs on its worker threads; these are only the UI."""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QProgressBar, QPushButton, QRadioButton, QScrollArea, QStackedWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

import chd
import controllers
import enhancements
import hardware
import icons
import pcsx2_setup
import presets
import saves
import theme

PCSX2_SITE = "https://pcsx2.net/downloads/"


def _muted(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setWordWrap(True)
    lab.setObjectName(theme.OBJ_MUTED_LABEL)
    return lab


def _title(text: str) -> QLabel:
    lab = QLabel(text)
    f = lab.font()
    f.setPointSizeF(f.pointSizeF() * 1.5)
    f.setBold(True)
    lab.setFont(f)
    lab.setWordWrap(True)
    return lab


def _status(ok: bool, text: str) -> QLabel:
    lab = QLabel(("\u2714  " if ok else "\u26a0  ") + text)
    lab.setWordWrap(True)
    lab.setObjectName(theme.OBJ_STATUS_SUCCESS if ok else theme.OBJ_STATUS_WARNING)
    return lab


def _split(progress_text: str):
    """'3/10|text' -> (3, 10, 'text')."""
    head, _, text = progress_text.partition("|")
    try:
        a, b = head.split("/")
        return int(a), int(b), text
    except ValueError:
        return 0, 0, progress_text


# =========================================================================== setup guide
class SetupWizard(QDialog):
    """First-run guide: find PCSX2 and its data, the games folder, the
    controller, and whether PCTX should set every game up."""

    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.win = window
        self.t = window.settings_tab
        self.setWindowTitle("Set up PCTX")
        self.resize(720, 560)
        self.found = pcsx2_setup.find_pcsx2([os.path.dirname(self.t.pcsx2_exe.text().strip())])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        self.pages = QStackedWidget()
        lay.addWidget(self.pages, 1)
        self.step = QLabel()
        self.step.setObjectName(theme.OBJ_MUTED_LABEL)
        nav = QHBoxLayout()
        nav.addWidget(self.step)
        nav.addStretch(1)
        self.btn_back = QPushButton("Back")
        self.btn_next = QPushButton("Next")
        self.btn_next.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn_next.setDefault(True)
        self.btn_back.clicked.connect(lambda: self._go(-1))
        self.btn_next.clicked.connect(lambda: self._go(1))
        skip = QPushButton("Skip setup")
        skip.clicked.connect(self.reject)
        nav.addWidget(skip)
        nav.addWidget(self.btn_back)
        nav.addWidget(self.btn_next)
        lay.addLayout(nav)
        for build in (self._page_welcome, self._page_pcsx2, self._page_games, self._page_controller, self._page_finish):
            self.pages.addWidget(build())
        self._go(0)

    # ---- pages ----
    def _page(self, title: str, intro: str):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        v.addWidget(_title(title))
        if intro:
            v.addWidget(_muted(intro))
        return w, v

    def _page_welcome(self):
        w, v = self._page("Welcome to PCTX",
                          "PCTX keeps your PS2 games in one place and sets them up for PCSX2: widescreen and fix "
                          "patches, cheats, HD texture packs, the right settings for your PC and your controller. "
                          "No folders to find, no files to rename.")
        v.addWidget(QLabel("This takes about a minute:"))
        for line in ("1.  Find PCSX2 on this PC", "2.  Add your games", "3.  Check your controller",
                     "4.  Let PCTX set your games up"):
            v.addWidget(QLabel(line))
        v.addStretch(1)
        v.addWidget(_muted("PCTX isn't made by the PCSX2 team. It doesn't include games, BIOS files or PCSX2 itself."))
        return w

    def _page_pcsx2(self):
        w, v = self._page("Where's PCSX2?", "PCTX starts your games in PCSX2 and puts patches, cheats and texture "
                                            "packs into PCSX2's own folders.")
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
        self.exe_box = QComboBox()
        self.exe_box.setEditable(True)
        for p in self.found:
            self.exe_box.addItem(p)
        current = self.t.pcsx2_exe.text().strip()
        if current and self.exe_box.findText(current) < 0:
            self.exe_box.insertItem(0, current)
        self.exe_box.setCurrentText(current or (self.found[0] if self.found else ""))
        self.exe_box.currentTextChanged.connect(self._on_exe_changed)
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse_exe)
        row = QHBoxLayout()
        row.addWidget(self.exe_box, 1)
        row.addWidget(b)
        form.addRow("PCSX2 program:", row)
        self.data_edit = QLineEdit(self.t.user_dir.text().strip())
        bd = QPushButton("Browse…")
        bd.clicked.connect(self._browse_data)
        row2 = QHBoxLayout()
        row2.addWidget(self.data_edit, 1)
        row2.addWidget(bd)
        form.addRow("PCSX2 data folder:", row2)
        self.data_edit.editingFinished.connect(self._refresh_pcsx2)
        v.addLayout(form)
        self.pcsx2_status = QVBoxLayout()
        v.addLayout(self.pcsx2_status)
        self.get_pcsx2 = QPushButton("Get PCSX2 (opens pcsx2.net)")
        self.get_pcsx2.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(PCSX2_SITE)))
        v.addWidget(self.get_pcsx2, 0, Qt.AlignLeft)
        v.addStretch(1)
        if not self.data_edit.text() and self.exe_box.currentText():
            self._on_exe_changed(self.exe_box.currentText())
        self._refresh_pcsx2()
        return w

    def _page_games(self):
        w, v = self._page("Your games", "Choose the folder your PS2 disc images are in (.iso, .bin, .chd, .cso). "
                                        "Subfolders are included. You can add more folders later with Scan Folder.")
        row = QHBoxLayout()
        self.games_edit = QLineEdit(self._guess_games_folder())
        self.games_edit.setPlaceholderText("e.g. D:\\Games\\PS2")
        b = QPushButton("Browse…")
        b.clicked.connect(self._browse_games)
        row.addWidget(self.games_edit, 1)
        row.addWidget(b)
        v.addLayout(row)
        n = len(self.win.library_view.games)
        if n:
            v.addWidget(_status(True, f"Your library already has {n} game(s)."))
        v.addStretch(1)
        return w

    def _page_controller(self):
        w, v = self._page("Your controller", "")
        ctx = self.win.library_view.setup_context()
        self.ctx = ctx
        adv = ctx.get("controller") or {}
        conn = hardware.controllers()
        if conn["xinput"] or conn["other"]:
            v.addWidget(_status(True, f"{conn['xinput'] + conn['other']} controller(s) connected."))
        else:
            v.addWidget(_status(False, "No controller connected right now. That's fine: you can plug one in later."))
        v.addWidget(QLabel(adv.get("text", "")))
        self.use_profile = QCheckBox()
        sug = adv.get("suggest", "")
        self.use_profile.setText(f"Use the \u201c{sug}\u201d controller profile for my games"
                                 + ("" if sug in adv.get("profiles", []) else " (PCTX creates it)"))
        self.use_profile.setChecked(bool(sug) and (conn["xinput"] + conn["other"] > 0))
        self.use_profile.setVisible(bool(sug))
        v.addWidget(self.use_profile)
        v.addWidget(_muted("Your keyboard bindings in PCSX2 stay as they are; a game only uses the profile when "
                           "PCTX sets it for that game (Game Settings > Controller)."))
        gpu = ctx.get("gpu")
        v.addSpacing(10)
        v.addWidget(QLabel(f"Graphics: {gpu.name} ({hardware.TIER_LABEL[gpu.tier]})." if gpu
                           else "Graphics card: not detected; PCTX will assume a mid-range one."))
        v.addStretch(1)
        return w

    def _page_finish(self):
        w, v = self._page("Set your games up", "")
        self.mode_all = QRadioButton("Set every game up for me (recommended)")
        self.mode_all.setChecked(True)
        self.mode_none = QRadioButton("I'll set up games one at a time")
        g = QButtonGroup(w)
        g.addButton(self.mode_all)
        g.addButton(self.mode_none)
        v.addWidget(self.mode_all)
        v.addWidget(_muted("     PCTX finds each game's widescreen and fix patches, a texture pack where one "
                           "downloads directly, and good settings for your PC. You see the list and choose before "
                           "anything is installed."))
        v.addWidget(self.mode_none)
        v.addSpacing(8)
        self.opt_backup = QCheckBox("Back up my saves each time a game starts")
        self.opt_backup.setChecked(self.t.opt_backup.isChecked())
        self.opt_full = QCheckBox("Start games in fullscreen")
        self.opt_full.setChecked(self.t.opt_fullscreen.isChecked())
        v.addWidget(self.opt_backup)
        v.addWidget(self.opt_full)
        v.addStretch(1)
        return w

    # ---- helpers ----
    def _guess_games_folder(self) -> str:
        paths = [g.source_path for g in self.win.library_view.games.values() if g.source_path]
        if paths:
            return os.path.dirname(paths[0])
        for cand in (os.path.join(os.path.expanduser("~"), "Documents", "PS2"), r"D:\PS2", r"D:\Games\PS2"):
            if os.path.isdir(cand):
                return cand
        return ""

    def _browse_exe(self):
        p, _ = QFileDialog.getOpenFileName(self, "Select the PCSX2 program", os.path.expanduser("~"),
                                           "Programs (*.exe);;All files (*)")
        if p:
            self.exe_box.setCurrentText(p)

    def _browse_data(self):
        d = QFileDialog.getExistingDirectory(self, "Select PCSX2's data folder", self.data_edit.text() or os.path.expanduser("~"))
        if d:
            self.data_edit.setText(d)
            self._refresh_pcsx2()

    def _browse_games(self):
        d = QFileDialog.getExistingDirectory(self, "Select your games folder", self.games_edit.text() or os.path.expanduser("~"))
        if d:
            self.games_edit.setText(d)

    def _on_exe_changed(self, text: str):
        exe = text.strip()
        if os.path.isdir(exe):
            exe = pcsx2_setup.exe_in_folder(exe) or exe
        d = pcsx2_setup.data_dir_for(exe) if os.path.isfile(exe) else None
        if d:
            self.data_edit.setText(d)
        self._refresh_pcsx2()

    def _exe(self) -> str:
        exe = self.exe_box.currentText().strip().strip('"')
        if os.path.isdir(exe):
            exe = pcsx2_setup.exe_in_folder(exe) or exe
        return exe

    def _refresh_pcsx2(self):
        if not hasattr(self, "pcsx2_status"):
            return
        while self.pcsx2_status.count():
            item = self.pcsx2_status.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        r = pcsx2_setup.check(self._exe(), self.data_edit.text().strip())
        if os.path.isfile(self._exe()):
            ver = pcsx2_setup.exe_version(self._exe())
            self.pcsx2_status.addWidget(_status(True, "PCSX2 found" + (f" (version {ver})." if ver else ".")))
        if r.bios:
            self.pcsx2_status.addWidget(_status(True, f"{len(r.bios)} BIOS file(s) in PCSX2's bios folder."))
        for p in r.problems:
            self.pcsx2_status.addWidget(_status(False, p))
        self.get_pcsx2.setVisible(not os.path.isfile(self._exe()))

    def _go(self, d: int):
        i = self.pages.currentIndex() + d
        if i >= self.pages.count():
            self._finish()
            return
        i = max(0, i)
        self.pages.setCurrentIndex(i)
        self.btn_back.setEnabled(i > 0)
        self.btn_next.setText("Finish" if i == self.pages.count() - 1 else "Next")
        self.step.setText(f"Step {i + 1} of {self.pages.count()}")

    def _finish(self):
        t = self.t
        exe = self._exe()
        if exe and os.path.isfile(exe):
            t.pcsx2_exe.setText(exe)
            t._save_pcsx2_exe()
        data = self.data_edit.text().strip()
        if data and os.path.isdir(data):
            t.user_dir.setText(data)
            t._update_subs()
        t.opt_backup.setChecked(self.opt_backup.isChecked())
        t.opt_fullscreen.setChecked(self.opt_full.isChecked())
        self.result_folder = self.games_edit.text().strip()
        self.result_setup_all = self.mode_all.isChecked()
        self.result_profile = (self.ctx.get("controller") or {}).get("suggest", "") if self.use_profile.isChecked() else ""
        self.accept()


# =========================================================================== whole-library setup
class LibrarySetupDialog(QDialog):
    """Set up many games at once: look first, show what would happen, then do it."""

    def __init__(self, lib, serials: List[str], title: str = "Set up my games", profile: str = "", parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.serials = [s for s in serials if s in lib.games]
        self.plans: List[dict] = []
        self.ctx = lib.setup_context()
        self.setWindowTitle(title)
        self.resize(980, 640)
        lay = QVBoxLayout(self)
        lay.addWidget(_title(title))
        gpu = self.ctx.get("gpu")
        lay.addWidget(_muted(f"{len(self.serials)} game(s). PCTX looks up each one, shows you what it would do, and "
                             "installs only what you keep ticked. Nothing that's switched on now gets switched off."))
        opts = QGroupBox("What to set up")
        of = QVBoxLayout(opts)
        self.cb_patches = QCheckBox("Recommended patches: widescreen, no-interlacing and bug fixes for each exact disc")
        self.cb_textures = QCheckBox("The best HD texture pack, where one downloads directly (packs can be several GB)")
        self.cb_cheats = QCheckBox("Cheat lists, installed switched off so you can turn on the ones you want")
        self.cb_settings = QCheckBox("Settings for this PC:")
        for cb, on in ((self.cb_patches, True), (self.cb_textures, True), (self.cb_cheats, False), (self.cb_settings, True)):
            cb.setChecked(on)
        of.addWidget(self.cb_patches)
        of.addWidget(self.cb_textures)
        of.addWidget(self.cb_cheats)
        row = QHBoxLayout()
        row.addWidget(self.cb_settings)
        self.preset_box = QComboBox()
        for key, label in presets.PRESETS:
            self.preset_box.addItem(label, key)
        self.preset_box.setCurrentIndex(self.preset_box.findData(presets.BALANCED))
        row.addWidget(self.preset_box)
        row.addWidget(_muted(f"for {gpu.name}" if gpu else "(graphics card not detected: mid-range assumed)"), 1)
        of.addLayout(row)
        adv = self.ctx.get("controller") or {}
        self.cb_profile = QCheckBox()
        sug = profile or adv.get("suggest", "")
        self.profile = sug
        self.cb_profile.setText(f"Controller: use the \u201c{sug}\u201d profile" if sug else "")
        self.cb_profile.setVisible(bool(sug))
        self.cb_profile.setChecked(bool(profile))
        of.addWidget(self.cb_profile)
        lay.addWidget(opts)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Game", "Patches", "Texture pack", "Cheats", "Settings"])
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, 5):
            self.tree.header().setSectionResizeMode(c, QHeaderView.ResizeToContents)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.bar)
        lay.addWidget(self.note)
        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.reject)
        self.btn_go = QPushButton("Look up my games")
        self.btn_go.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn_go.clicked.connect(self._next)
        btns.addWidget(self.btn_close)
        btns.addWidget(self.btn_go)
        lay.addLayout(btns)
        self._stage = "plan"
        self.preset_box.currentIndexChanged.connect(self._fill)
        self.cb_settings.toggled.connect(self._fill)
        if not self.serials:
            self.btn_go.setEnabled(False)
            self.note.setText("There are no games to set up.")

    def _opts(self) -> dict:
        return {"patches": self.cb_patches.isChecked(), "textures": self.cb_textures.isChecked(),
                "cheats": self.cb_cheats.isChecked(), "settings": self.cb_settings.isChecked(),
                "preset": self.preset_box.currentData(), "tier": self.ctx.get("tier", "mid"),
                "profile": self.profile if self.cb_profile.isChecked() else "",
                "data_dir": self.ctx.get("data_dir", "")}

    def _progress(self, text: str):
        a, b, t = _split(text)
        if b:
            self.bar.setRange(0, b)
            self.bar.setValue(a)
        self.note.setText(t)

    def _busy(self, on: bool):
        self.bar.setVisible(on)
        if on:
            self.bar.setRange(0, 0)
        self.btn_go.setEnabled(not on)
        for w in (self.cb_patches, self.cb_textures, self.cb_cheats, self.cb_settings, self.preset_box, self.cb_profile):
            w.setEnabled(not on)

    def _next(self):
        if self._stage == "plan":
            self._busy(True)
            opts = self._opts()
            self.lib._run_task(lambda progress: self.lib.plan_library_setup(self.serials, opts, progress),
                               self._planned, self._progress)
        elif self._stage == "apply":
            chosen = [p for p, it in zip(self.plans, self._items) if it.checkState(0) == Qt.Checked and "o" in p]
            if not chosen:
                return
            self._busy(True)
            opts = self._opts()
            self.lib._run_task(lambda progress: self.lib.apply_library_setup(chosen, opts, progress),
                               self._applied, self._progress)
        else:
            self.accept()

    def _planned(self, plans, error):
        self._busy(False)
        if error:
            self.note.setText(f"Couldn't look up the games: {error}")
            return
        self.plans = plans or []
        # the preset depends on the chosen level, so recompute for display
        self._fill()
        n_ok = sum(1 for p in self.plans if "o" in p)
        self.note.setText(f"Here's what PCTX would do for {n_ok} game(s). Untick any game to leave it as it is.")
        self._stage = "apply"
        self.btn_go.setText(f"Set up {n_ok} game(s)")

    def _fill(self):
        if not self.plans:
            return
        opts = self._opts()
        self.tree.clear()
        self._items = []
        for p in self.plans:
            if "o" in p:
                game = self.lib.games.get(p["serial"])
                ws = "16:9" if p["preset"].get("AspectRatio") == "16:9" else ""
                values, reasons = self.lib.preset_for(game, opts["preset"], opts["tier"], bool(ws))
                p["preset"], p["reasons"] = values, reasons
                up = {"1": "native", "2": "2x", "3": "3x", "4": "4x"}.get(values.get("upscale_multiplier") or "", "")
                gfx = (f"{presets.PRESET_LABEL[opts['preset']]}, {up}" if opts["settings"] else "") if p["has_crc"] \
                    else "needs the disc's CRC"
                tex = "already installed" if p["texture_installed"] else (p["texture"] or "none that downloads directly")
                it = QTreeWidgetItem([p["title"], p["patches"] or "none needed", tex,
                                      str(p["cheats"]) if p["cheats"] else "\u2013", gfx])
                it.setCheckState(0, Qt.Checked)
                if reasons:
                    it.setToolTip(4, "\n".join(reasons))
            else:
                it = QTreeWidgetItem([p["title"], f"couldn't look it up: {p.get('error')}", "", "", ""])
                it.setFlags(it.flags() & ~Qt.ItemIsUserCheckable)
            self.tree.addTopLevelItem(it)
            self._items.append(it)

    def _applied(self, lines, error):
        self._busy(False)
        self.tree.clear()
        for line in (lines or [f"Something went wrong: {error}"]):
            title, _, rest = line.partition(": ")
            self.tree.addTopLevelItem(QTreeWidgetItem([title, rest]))
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        self.note.setText("Done. Start any game and it plays with its new setup.")
        self._stage = "done"
        self.btn_go.setText("Close")
        self.btn_close.setVisible(False)
        self.lib._save_library()
        self.lib._refresh_library(clear_status=True)


# =========================================================================== updates
class UpdatesDialog(QDialog):
    def __init__(self, lib, parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.items: List[dict] = []
        self.setWindowTitle("Check for Updates")
        self.resize(820, 520)
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Updates for your games"))
        lay.addWidget(_muted("Checks the patches, cheats and texture packs PCTX installed for newer versions. "
                             "Updating keeps whatever you have switched on."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Game", "What's new"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.bar = QProgressBar()
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.bar)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        self.btn = QPushButton("Update selected")
        self.btn.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn.setEnabled(False)
        self.btn.clicked.connect(self._update)
        row.addWidget(close)
        row.addWidget(self.btn)
        lay.addLayout(row)
        self.bar.setRange(0, 0)
        QTimer.singleShot(0, lambda: lib._run_task(lib.check_updates, self._checked, self._progress))

    def _progress(self, text):
        a, b, t = _split(text)
        if b:
            self.bar.setRange(0, b)
            self.bar.setValue(a)
        self.note.setText(t)

    def _checked(self, items, error):
        self.bar.setVisible(False)
        if error:
            self.note.setText(f"Couldn't check: {error}")
            return
        self.items = items or []
        for it in self.items:
            row = QTreeWidgetItem([it["title"], it["what"]])
            row.setCheckState(0, Qt.Checked)
            self.tree.addTopLevelItem(row)
        self.note.setText(f"{len(self.items)} update(s) available." if self.items else "Everything is up to date.")
        self.btn.setEnabled(bool(self.items))

    def _update(self):
        chosen = [it for i, it in enumerate(self.items) if self.tree.topLevelItem(i).checkState(0) == Qt.Checked]
        if not chosen:
            return
        self.btn.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, len(chosen))
        self.lib._run_task(lambda progress: self.lib.apply_updates(chosen, progress), self._done, self._progress)

    def _done(self, lines, error):
        self.bar.setVisible(False)
        self.tree.clear()
        for line in (lines or [f"Update failed: {error}"]):
            title, _, rest = line.partition(": ")
            self.tree.addTopLevelItem(QTreeWidgetItem([title, rest]))
        self.note.setText("Done.")
        self.lib._refresh_library(clear_status=True)


# =========================================================================== per-game settings
class GameSettingsDialog(QDialog):
    """Every per-game PCSX2 setting that matters, grouped, each starting at
    "Global (...)", with a one-click recommendation for this PC."""

    def __init__(self, lib, game, options: List[dict], data_dir: str, widescreen_on: bool, parent=None):
        super().__init__(parent or lib.window())
        self.lib, self.game, self.data_dir = lib, game, data_dir
        self.widescreen_on = widescreen_on
        self.setWindowTitle(f"Game Settings \u00b7 {game.title or game.serial}")
        self.resize(640, 720)
        lay = QVBoxLayout(self)
        lay.addWidget(_muted("These override PCSX2's own settings for this game only and apply the next time it "
                             "starts. \u201cGlobal\u201d means PCSX2's setting is used."))
        ctx = lib.setup_context()
        self.tier = ctx.get("tier", "mid")
        rec = QFrame()
        rec.setObjectName("recommendBox")
        rl = QVBoxLayout(rec)
        head = QHBoxLayout()
        head.addWidget(QLabel("<b>Recommended for this PC</b>"))
        self.preset_box = QComboBox()
        for key, label in presets.PRESETS:
            self.preset_box.addItem(label, key)
        self.preset_box.setCurrentIndex(self.preset_box.findData(presets.BALANCED))
        head.addWidget(self.preset_box)
        use = QPushButton("Use")
        use.clicked.connect(self._use_preset)
        head.addWidget(use)
        head.addStretch(1)
        rl.addLayout(head)
        gpu = ctx.get("gpu")
        self.rec_note = _muted(f"Based on your {gpu.name} and what PCSX2's database says about this game."
                               if gpu else "Based on what PCSX2's database says about this game.")
        rl.addWidget(self.rec_note)
        lay.addWidget(rec)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        bl = QVBoxLayout(body)
        bl.setContentsMargins(0, 0, 0, 0)
        self.boxes: Dict[str, QComboBox] = {}
        for group in enhancements.GROUPS:
            opts = [o for o in options if o.get("group", "Graphics") == group]
            box = QGroupBox(group)
            form = QFormLayout(box)
            form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if group == "Controller":
                adv = ctx.get("controller") or {}
                if adv.get("text"):
                    form.addRow(_muted(adv["text"]))
                if adv.get("suggest") and adv["suggest"] not in adv.get("profiles", []) and data_dir:
                    mk = QPushButton(f"Create the \u201c{controllers.PROFILE_NAME}\u201d profile")
                    mk.clicked.connect(self._make_profile)
                    form.addRow(mk)
                if not opts:
                    form.addRow(_muted("No PCSX2 controller profiles yet. Make one in PCSX2 (Settings > Controllers > "
                                       "Profiles) or create PCTX's standard one above."))
            for o in opts:
                self._add_option(form, o)
            bl.addWidget(box)
        bl.addStretch(1)
        lay.addWidget(scroll, 1)
        row = QHBoxLayout()
        reset = QPushButton("Use global settings for everything")
        reset.clicked.connect(lambda: [b.setCurrentIndex(0) for b in self.boxes.values()])
        row.addWidget(reset)
        row.addStretch(1)
        btns = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Save).setObjectName(theme.OBJ_SUCCESS_BUTTON)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        row.addWidget(btns)
        lay.addLayout(row)

    def _add_option(self, form, o):
        box = QComboBox()
        box.addItem(f"Global ({o['globalLabel']})", None)
        for c in o["choices"]:
            box.addItem(c["label"], c["value"])
        i = box.findData(o["value"]) if o["value"] is not None else 0
        box.setCurrentIndex(max(0, i))
        box.setToolTip(o["tip"])
        box.setMinimumWidth(240)
        self.boxes[o["key"]] = box
        lab = QLabel(o["label"] + ":")
        lab.setToolTip(o["tip"])
        form.addRow(lab, box)

    def _make_profile(self):
        controllers.make_profile(self.data_dir)
        box = self.boxes.get("InputProfileName")
        if box is None:
            QMessageBox.information(self, "Controller profile", f"Created \u201c{controllers.PROFILE_NAME}\u201d. "
                                    "Open Game Settings again to pick it.")
            return
        if box.findData(controllers.PROFILE_NAME) < 0:
            box.addItem(controllers.PROFILE_NAME, controllers.PROFILE_NAME)
        box.setCurrentIndex(box.findData(controllers.PROFILE_NAME))

    def _use_preset(self):
        values, reasons = self.lib.preset_for(self.game, self.preset_box.currentData(), self.tier, self.widescreen_on)
        for k, v in values.items():
            box = self.boxes.get(k)
            if box is not None and v is not None:
                i = box.findData(v)
                if i >= 0:
                    box.setCurrentIndex(i)
        self.rec_note.setText("\n".join(reasons) if reasons else
                              f"{presets.PRESET_LABEL[self.preset_box.currentData()]} settings filled in. Save to keep them.")

    def values(self) -> Dict[str, Optional[str]]:
        return {k: b.currentData() for k, b in self.boxes.items()}


# =========================================================================== save backups
class SaveBackupsDialog(QDialog):
    def __init__(self, lib, game, parent=None):
        super().__init__(parent or lib.window())
        self.lib, self.game = lib, game
        self.root = os.path.join(lib.DATA_ROOT, "save_backups")
        self.data_dir = lib.parent.settings_tab.user_dir.text().strip()
        self.setWindowTitle(f"Save Backups \u00b7 {game.title or game.serial}")
        self.resize(720, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(_muted("Each backup holds the memory cards PCSX2 had in its slots and this game's save states. "
                             f"The newest {saves.KEEP} are kept. Close PCSX2 before restoring one."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["When", "Why", "Memory cards", "Save states", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        row = QHBoxLayout()
        now = QPushButton("Back up now")
        now.clicked.connect(self._backup_now)
        folder = QPushButton("Open folder")
        folder.clicked.connect(lambda: (os.makedirs(self.root, exist_ok=True),
                                        QDesktopServices.openUrl(QUrl.fromLocalFile(self.root))))
        self.btn_restore = QPushButton("Restore")
        self.btn_restore.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn_restore.clicked.connect(self._restore)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        for b in (now, folder):
            row.addWidget(b)
        row.addStretch(1)
        row.addWidget(close)
        row.addWidget(self.btn_restore)
        lay.addLayout(row)
        self._load()

    def _load(self):
        self.tree.clear()
        self.backups = saves.list_backups(self.root, self.game.serial)
        for b in self.backups:
            self.tree.addTopLevelItem(QTreeWidgetItem([b.label, b.reason, ", ".join(b.cards) or "\u2013",
                                                       str(len(b.states)), f"{b.size / 1048576:.1f} MB"]))
        if self.backups:
            self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.btn_restore.setEnabled(bool(self.backups))

    def _backup_now(self):
        if not self.data_dir:
            return
        b = saves.backup(self.root, self.data_dir, self.game.serial, self.game.title, reason="Made by hand")
        if b is None:
            QMessageBox.information(self, "Save Backups", "Nothing changed since the last backup (or there's nothing "
                                                          "to back up yet).")
        self._load()

    def _restore(self):
        i = self.tree.indexOfTopLevelItem(self.tree.currentItem()) if self.tree.currentItem() else -1
        if i < 0:
            return
        b = self.backups[i]
        if QMessageBox.question(self, "Restore backup",
                                f"Put back the saves from {b.label}?\n\nThis replaces {', '.join(b.cards) or 'no cards'}"
                                f" and {len(b.states)} save state(s). What's there now is backed up first, so you "
                                "can undo this.") != QMessageBox.Yes:
            return
        try:
            done = saves.restore(b, self.root, self.data_dir)
        except OSError as e:
            QMessageBox.warning(self, "Restore failed", f"Couldn't restore: {e}\n\nIs PCSX2 still running?")
            return
        QMessageBox.information(self, "Restored", f"Restored {len(done)} file(s).")
        self._load()


# =========================================================================== CHD
class ChdDialog(QDialog):
    def __init__(self, lib, parent=None):
        super().__init__(parent or lib.window())
        self.lib = lib
        self.setWindowTitle("Shrink Disc Images")
        self.resize(860, 600)
        self._cancel = False
        lay = QVBoxLayout(self)
        lay.addWidget(_title("Shrink your disc images to CHD"))
        lay.addWidget(_muted("CHD is a compressed disc format PCSX2 plays directly; it often saves 30\u201360% of the "
                             "space. Each image is checked after converting, and only then is the original removed."))
        self.chd_row = QHBoxLayout()
        lay.addLayout(self.chd_row)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Game", "Disc image", "Size"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.tree, 1)
        self.recycle = QCheckBox("Move each original to the Recycle Bin once its CHD is checked")
        self.recycle.setChecked(True)
        lay.addWidget(self.recycle)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        lay.addWidget(self.bar)
        lay.addWidget(self.note)
        row = QHBoxLayout()
        row.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self._close)
        self.btn = QPushButton("Convert selected")
        self.btn.setObjectName(theme.OBJ_SUCCESS_BUTTON)
        self.btn.clicked.connect(self._convert)
        row.addWidget(self.btn_close)
        row.addWidget(self.btn)
        lay.addLayout(row)
        self._fill_chdman()
        self.games = []
        for g in sorted(lib.games.values(), key=lambda g: (g.title or g.serial).lower()):
            if chd.can_convert(g.source_path or ""):
                size = sum(os.path.getsize(f) for f in chd.related_files(g.source_path) if os.path.isfile(f))
                it = QTreeWidgetItem([g.title or g.serial, g.source_path, f"{size / 1e9:.2f} GB"])
                it.setCheckState(0, Qt.Checked)
                self.tree.addTopLevelItem(it)
                self.games.append(g.serial)
        if not self.games:
            self.note.setText("No disc images to convert: they're already CHD (or CSO), or their drive isn't connected.")
            self.btn.setEnabled(False)

    def _fill_chdman(self):
        while self.chd_row.count():
            w = self.chd_row.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.chdman = self.lib.parent.settings_tab.chdman_path()
        if self.chdman:
            self.chd_row.addWidget(_status(True, f"chdman: {self.chdman}"), 1)
        else:
            self.chd_row.addWidget(_status(False, "PCTX needs chdman.exe, the converter from MAME. Download MAME from its "
                                                  "official site, then choose chdman.exe from it."), 1)
            get = QPushButton("Get chdman")
            get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(chd.CHDMAN_PAGE)))
            pick = QPushButton("Choose chdman.exe…")
            pick.clicked.connect(self._pick)
            self.chd_row.addWidget(get)
            self.chd_row.addWidget(pick)

    def _pick(self):
        self.lib.parent.settings_tab._browse_chdman()
        self._fill_chdman()

    def _close(self):
        if self.bar.isVisible():
            self._cancel = True
            self.note.setText("Stopping after the current step…")
            return
        self.reject()

    def _convert(self):
        if not self.chdman:
            self.note.setText("Choose chdman.exe first.")
            return
        chosen = [s for i, s in enumerate(self.games) if self.tree.topLevelItem(i).checkState(0) == Qt.Checked]
        if not chosen:
            return
        self.btn.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, 100)
        self.btn_close.setText("Stop")
        recycle = self.recycle.isChecked()
        self.lib._run_task(lambda progress: self.lib.convert_to_chd(chosen, self.chdman, recycle, progress,
                                                                    lambda: self._cancel),
                           self._done, self._progress)

    def _progress(self, text):
        n, total, rest = _split(text)
        pct, _, title = rest.partition("|")
        try:
            self.bar.setValue(int(pct.rstrip("%")))
        except ValueError:
            pass
        self.note.setText(f"Converting {title} ({n} of {total})\u2026")

    def _done(self, lines, error):
        self.bar.setVisible(False)
        self.btn_close.setText("Close")
        self.tree.clear()
        self.tree.setHeaderLabels(["Game", "Result"])
        for line in (lines or [f"Conversion failed: {error}"]):
            title, _, rest = line.partition(": ")
            self.tree.addTopLevelItem(QTreeWidgetItem([title, rest]))
        self.note.setText("Done." if not self._cancel else "Stopped.")
        self.lib._save_library()
        self.lib._refresh_library(clear_status=True)


# =========================================================================== crash doctor
class CrashDoctorDialog(QDialog):
    """Why PCSX2 crashed, one-click fixes, and what's hooked into PCSX2."""
    DRIVER_PAGES = {"NVIDIA": "https://www.nvidia.com/drivers", "AMD": "https://www.amd.com/support",
                    "Intel": "https://www.intel.com/content/www/us/en/support/detect.html"}

    def __init__(self, lib, game=None, report: Optional[str] = None, parent=None):
        import crashdoctor
        super().__init__(parent or lib.window())
        self.cd, self.lib, self.game = crashdoctor, lib, game
        t = lib.parent.settings_tab
        self.exe, self.data_dir = t.pcsx2_exe.text().strip(), t.user_dir.text().strip()
        self.setWindowTitle("Troubleshoot PCSX2")
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.reports = crashdoctor.crash_reports(self.data_dir)
        row = QHBoxLayout()
        row.addWidget(QLabel("Crash:"))
        self.pick = QComboBox()
        for p in self.reports:
            r = crashdoctor.parse_report(p)
            d = crashdoctor.diagnose(r, crashdoctor.scan(self.exe)) if r else None
            self.pick.addItem(f"{r.label} \u00b7 {d.title}" if d else os.path.basename(p), p)
        if report and self.pick.findData(report) >= 0:
            self.pick.setCurrentIndex(self.pick.findData(report))
        row.addWidget(self.pick, 1)
        lay.addLayout(row)
        self.pick.setVisible(bool(self.reports))
        self.body = QVBoxLayout()
        lay.addLayout(self.body)
        lay.addWidget(_title("What's hooked into PCSX2"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        self.hooks_box = QVBoxLayout(inner)
        self.hooks_box.setContentsMargins(0, 0, 0, 0)
        scroll.setWidget(inner)
        lay.addWidget(scroll, 1)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(close, 0, Qt.AlignRight)
        self.pick.currentIndexChanged.connect(lambda _i: self._refresh())
        self._refresh()

    def _clear(self, box):
        while box.count():
            it = box.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()

    def _refresh(self):
        cd = self.cd
        self.hooks = cd.scan(self.exe)
        self._clear(self.body)
        path = self.pick.currentData()
        if not path:
            self.body.addWidget(_status(True, "PCSX2 hasn't left any crash reports."))
        else:
            r = cd.parse_report(path)
            renderer = self.lib.game_renderer(self.game.serial) if self.game else ""
            d = cd.diagnose(r, self.hooks, renderer, self.lib.skip_layers_for(self.game.serial) if self.game else ())
            self.body.addWidget(_title(d.title))
            if self.game:
                self.body.addWidget(_muted(f"Fixes below apply to {self.game.title or self.game.serial}."))
            self.body.addWidget(QLabel(d.text, wordWrap=True))
            for f in d.fixes:
                if f.kind in ("renderer", "reset_game") and not self.game:
                    continue
                b = QPushButton(f.label + ("  (recommended)" if f.recommended else ""))
                if f.recommended:
                    b.setObjectName(theme.OBJ_SUCCESS_BUTTON)
                b.clicked.connect(lambda _c=False, f=f: self._apply(f))
                self.body.addWidget(b, 0, Qt.AlignLeft)
                if f.detail:
                    self.body.addWidget(_muted("     " + f.detail))
        self._clear(self.hooks_box)
        skip_all = set(self.lib.skip_layers_for(""))
        for l in self.hooks.layers:
            if l.driver or not l.disable_env:
                continue
            the = "" if l.label == "ReShade" else "the "
            cb = QCheckBox(f"Start PCSX2 without {the}{l.label} (all games, when started from PCTX)")
            cb.setChecked(l.name in skip_all)
            cb.toggled.connect(lambda on, n=l.name: self.lib.set_skip_layer("*", n, on))
            self.hooks_box.addWidget(cb)
        for a in self.hooks.addons + self.hooks.addons_off:
            on = not re.search(r"\.off\d*$", a)
            base = re.sub(r"\.off\d*$", "", os.path.basename(a))
            cb = QCheckBox(f"ReShade add-on: {base}" + ("" if on else " (turned off)"))
            cb.setChecked(on)
            cb.toggled.connect(lambda v, a=a: self._toggle_addon(a, v))
            self.hooks_box.addWidget(cb)
        if not self.hooks.layers and not self.hooks.addons:
            self.hooks_box.addWidget(_status(True, "Nothing extra is hooked into PCSX2."))
        self.hooks_box.addStretch(1)

    def _toggle_addon(self, path, on):
        try:
            self.cd.enable_file(path) if on else self.cd.disable_file(path)
        except OSError as e:
            QMessageBox.warning(self, "Couldn't change it", f"{e}\n\nIs PCSX2 still running?")
        QTimer.singleShot(0, self._refresh)

    def _apply(self, f):
        import enhancements as enh
        lib, g = self.lib, self.game
        if f.kind == "disable_file":
            if QMessageBox.question(self, "Turn off add-on", f"Rename {os.path.basename(f.value)} so ReShade "
                                    "skips it? You can turn it back on here.") != QMessageBox.Yes:
                return
            self._toggle_addon(f.value, False)
            return
        if f.kind == "skip_layer":
            lib.set_skip_layer(g.serial if g else "*", f.value, True)
            done = "Done. PCTX will start this game without it."
        elif f.kind in ("renderer", "reset_game"):
            path, err = lib.graphics_path(g.serial)
            if err:
                QMessageBox.warning(self, "Can't change settings", err)
                return
            if f.kind == "renderer":
                enh.set_graphics(path, {"Renderer": f.value})
            else:
                enh.set_graphics(path, {o["key"]: None for o in enh.GRAPHICS_OPTIONS})
            done = "Saved. It applies the next time the game starts."
        elif f.kind == "update_driver":
            gpu = hardware.best_gpu()
            url = next((u for k, u in self.DRIVER_PAGES.items() if gpu and k.lower() in gpu.name.lower()),
                       self.DRIVER_PAGES["NVIDIA"])
            QDesktopServices.openUrl(QUrl(url))
            return
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(f.value))
            return
        QMessageBox.information(self, "Troubleshoot PCSX2", done)
        self._refresh()
