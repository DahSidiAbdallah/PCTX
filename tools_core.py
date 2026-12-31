"""What the whole-library tools do, without any UI, so the desktop windows
(tools_dialogs.py) and Big Picture's Tools screen do exactly the same thing.

Saves: every change to a memory card is preceded by a copy of the card.
Texture packs: one overview per game of its pack, its dumped textures and
whether those have been upscaled.
"""
from __future__ import annotations

import os
import shutil
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import memcard
import saves
import storage
import texture_upscale

CARD_COPIES_KEEP = 10


# --------------------------------------------------------------------------- memory cards
def card_copies_dir(backup_root: str, card_path: str) -> str:
    return os.path.join(backup_root, "_cards", os.path.basename(card_path.rstrip("\\/")))


def keep_card_copy(card_path: str, backup_root: str, keep: int = CARD_COPIES_KEEP) -> str:
    """Copy a card before changing it, keeping the newest `keep` copies.
    Returns where this copy went."""
    root = card_copies_dir(backup_root, card_path)
    os.makedirs(root, exist_ok=True)
    name = os.path.basename(card_path.rstrip("\\/"))
    dst = os.path.join(root, time.strftime("%Y-%m-%d %H-%M-%S ") + name)
    n = 2
    while os.path.exists(dst):
        dst = os.path.join(root, time.strftime("%Y-%m-%d %H-%M-%S ") + f"({n}) " + name)
        n += 1
    if os.path.isdir(card_path):
        shutil.copytree(card_path, dst)
    else:
        shutil.copy2(card_path, dst)
    for old in sorted(os.listdir(root))[:-keep]:
        p = os.path.join(root, old)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    return dst


def card_capacity(card) -> int:
    """Bytes a card can hold for saves (0 for folder cards, which grow)."""
    return getattr(card, "alloc_end", 0) * memcard.CLUSTER if isinstance(card, memcard.FileCard) else 0


@dataclass
class CardInfo:
    path: str
    name: str
    slot: int = 0                 # 1 or 2 when PCSX2 has it in a slot
    error: str = ""               # why it can't be read ("" when fine)
    unformatted: bool = False
    free: int = 0
    capacity: int = 0
    saves: List[memcard.SaveInfo] = field(default_factory=list)

    @property
    def used(self) -> int:
        return max(0, self.capacity - self.free) if self.capacity else sum(s.size for s in self.saves)


def list_cards(data_dir: str) -> List[CardInfo]:
    """Every memory card in PCSX2's memcards folder, slot cards first."""
    cards_dir = saves.memcards_dir(data_dir)
    active = [os.path.normcase(p) for p in saves.active_cards(data_dir)]
    out = []
    for p in memcard.list_cards(cards_dir):
        info = CardInfo(p, os.path.basename(p))
        if os.path.normcase(p) in active:
            info.slot = active.index(os.path.normcase(p)) + 1
        try:
            card = memcard.open_card(p)
            info.saves = card.saves()
            info.free = card.free_bytes
            info.capacity = card_capacity(card)
        except memcard.CardError as e:
            info.error = str(e)
            info.unformatted = "isn't a formatted" in info.error
        except OSError as e:
            info.error = str(e)
        out.append(info)
    out.sort(key=lambda c: (c.slot == 0, c.slot, c.name.lower()))
    return out


def write_saves(card_path: str, items: List[memcard.Save], backup_root: str, replace: bool = True) -> str:
    """Put saves on a card (replacing ones with the same folder name when
    `replace`). Copies the card first; returns that copy's path. Raises
    CardError with a plain message when something doesn't fit or fails, after
    which the card is as it was before the save that failed."""
    card = memcard.open_card(card_path)
    if not replace:
        clash = [s.name for s in items if card.has_save(s.name)]
        if clash:
            raise memcard.CardError(f"{os.path.basename(card_path)} already has {', '.join(clash)}.")
    copy = keep_card_copy(card_path, backup_root)
    done = 0
    try:
        for s in items:
            memcard.open_card(card_path).write_save(s, replace=True)
            done += 1
    except (memcard.CardError, OSError) as e:
        raise memcard.CardError(f"{e} ({done} of {len(items)} written; the card as it was is kept in "
                                f"{os.path.dirname(copy)}.)")
    return copy


def delete_saves(card_path: str, names: Iterable[str], backup_root: str) -> str:
    copy = keep_card_copy(card_path, backup_root)
    for n in names:
        memcard.open_card(card_path).delete_save(n)
    return copy


def copy_saves(src_card: str, names: Iterable[str], dest_card: str, backup_root: str) -> int:
    src = memcard.open_card(src_card)
    items = [src.read_save(n) for n in names]
    write_saves(dest_card, items, backup_root, replace=True)
    return len(items)


@dataclass
class BackedUpSave:
    label: str          # when the backup was made
    card_path: str      # the card inside the backup
    card_name: str
    name: str           # save folder
    title: str
    modified: object = None


def backed_up_saves(backup_root: str, serials: Iterable[str]) -> List[BackedUpSave]:
    """Saves of these games found in PCTX's pre-play backups, newest first."""
    want = set(serials)
    out: List[BackedUpSave] = []
    for serial in sorted(want):
        for b in saves.list_backups(backup_root, serial):
            for card_name in b.cards:
                p = os.path.join(b.path, "memcards", card_name)
                try:
                    for s in memcard.open_card(p).saves():
                        if s.serial in want:
                            out.append(BackedUpSave(b.label, p, card_name, s.name, s.title, s.modified))
                except (memcard.CardError, OSError):
                    continue
    # ...and the copies PCTX made of a card before changing it (deleted saves live on there)
    cards_root = os.path.join(backup_root, "_cards")
    for card_dir in sorted(os.listdir(cards_root)) if os.path.isdir(cards_root) else []:
        d = os.path.join(cards_root, card_dir)
        for copy in sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []:
            try:
                made = time.strftime("%d %b %Y, %H:%M", time.strptime(copy[:19], "%Y-%m-%d %H-%M-%S"))
            except ValueError:
                made = copy
            p = os.path.join(d, copy)
            try:
                for s in memcard.open_card(p).saves():
                    if s.serial in want:
                        out.append(BackedUpSave(f"Copy of {card_dir} from {made}", p, card_dir, s.name, s.title, s.modified))
            except (memcard.CardError, OSError):
                continue
    seen, unique = set(), []
    for b in out:            # the same version is often in several copies: list it once
        k = (b.name, str(b.modified))
        if k not in seen:
            seen.add(k)
            unique.append(b)
    return unique


def restore_save(b: BackedUpSave, dest_card: str, backup_root: str) -> None:
    write_saves(dest_card, [memcard.open_card(b.card_path).read_save(b.name)], backup_root, replace=True)


# --------------------------------------------------------------------------- texture packs
@dataclass
class TextureInfo:
    serial: str
    pack_files: int = 0
    pack_bytes: int = 0
    linked_from: str = ""
    variants: List[str] = field(default_factory=list)
    dump_files: int = 0
    dump_bytes: int = 0
    upscaled: bool = False       # every dumped texture has an upscaled copy

    @property
    def has_pack(self) -> bool:
        return self.pack_files > 0

    @property
    def has_dumps(self) -> bool:
        return self.dump_files > 0


def _count(d: str) -> Tuple[int, int]:
    files = size = 0
    if os.path.isdir(d):
        for r, _dirs, fs in os.walk(d):
            for f in fs:
                files += 1
                try:
                    size += os.path.getsize(os.path.join(r, f))
                except OSError:
                    pass
    return files, size


def texture_info(textures_dir: str, serial: str) -> TextureInfo:
    p = texture_upscale.pack_info(textures_dir, serial)
    df, db = _count(texture_upscale.dumped_textures_dir(textures_dir, serial))
    return TextureInfo(serial, p["files"], p["bytes"], p["linked_from"], p["variants"], df, db,
                       df > 0 and storage.dumps_upscaled(textures_dir, serial))


def texture_overview(textures_dir: str, serials: Iterable[str]) -> Dict[str, TextureInfo]:
    """Info for the given serials plus any serial-named folder in textures/."""
    names = set(serials)
    if os.path.isdir(textures_dir):
        for d in os.listdir(textures_dir):
            if not d.startswith(("_", ".")) and os.path.isdir(os.path.join(textures_dir, d)) and \
                    storage._SERIAL.match(d.upper()):
                names.add(d.upper())
    return {s: texture_info(textures_dir, s) for s in names}


def install_pack(src: str, textures_dir: str, serial: str, progress: Optional[Callable] = None) -> str:
    """Install a pack from a folder or archive as this game's pack, replacing
    any it had. Returns "" or an error message."""
    from textures_install import perform_pack_installs
    game_dir = os.path.join(textures_dir, serial)
    os.makedirs(game_dir, exist_ok=True)
    rep = texture_upscale.replacement_textures_dir(textures_dir, serial)
    if texture_upscale.is_link(rep):
        texture_upscale.remove_pack_dir(rep)
    n, failures = perform_pack_installs([(serial, src)], game_dir, target_hint="replacements",
                                        progress_cb=(lambda c, t, d: progress(d)) if progress else None)
    if failures:
        return failures[0][2]
    return "" if n else "No textures were found in it."
