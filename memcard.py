"""Reading and writing PS2 memory cards, one save at a time.

PCSX2 keeps memory cards in two forms:

- File cards (`Mcd001.ps2`): an image of a real 8 MB (or bigger) card. Pages
  are 512 bytes, usually each followed by 16 spare bytes holding an error
  correcting code. Space is handed out in 1 KB clusters through a FAT, and
  every save is a folder in the card's root directory.
- Folder cards: a normal folder with one subfolder per save.

Saves move between cards and PCTX as `.psu` files (the format uLaunchELF and
most save sites use): the save folder's directory entry, then each file's
entry followed by its data padded to 1 KB.

Every function that changes a card writes the whole card to a temporary
file first and swaps it in at the end, so a failure halfway leaves the card
as it was.
"""

from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
import struct
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional

# Directory entry mode bits
DF_READ, DF_WRITE, DF_EXECUTE = 0x0001, 0x0002, 0x0004
DF_FILE, DF_DIR = 0x0010, 0x0020
DF_0400, DF_HIDDEN, DF_EXISTS = 0x0400, 0x2000, 0x8000
MODE_DIR = 0x8427
MODE_FILE = 0x8497

CLUSTER = 1024
ENTRY = 512
FREE = 0x7FFFFFFF
CHAIN_END = 0xFFFFFFFF
MAGIC = b"Sony PS2 Memory Card Format "

# PS2 timestamps are Japan time.
_JST = _dt.timezone(_dt.timedelta(hours=9))


class CardError(Exception):
    """The card can't be read, or the change doesn't fit."""


# --------------------------------------------------------------------------- small helpers
def _popcount(x: int) -> int:
    return bin(x).count("1")


_PARITY = [_popcount(i) & 1 for i in range(256)]
_COLUMN_MASKS = [sum(_PARITY[b & m] << i for i, m in enumerate((0x55, 0x33, 0x0F, 0x00, 0xAA, 0xCC, 0xF0)))
                 for b in range(256)]


def _ecc128(chunk: bytes) -> bytes:
    """The card's 3-byte error correcting code for 128 bytes."""
    cp, l0, l1 = 0x77, 0x7F, 0x7F
    for i, b in enumerate(chunk):
        cp ^= _COLUMN_MASKS[b]
        if _PARITY[b]:
            l0 ^= ~i
            l1 ^= i
    return bytes((cp, l0 & 0x7F, l1 & 0x7F))


def page_spare(page: bytes) -> bytes:
    """The 16 spare bytes stored after a 512-byte page."""
    return b"".join(_ecc128(page[i:i + 128]) for i in range(0, 512, 128)) + b"\0\0\0\0"


def now_stamp() -> bytes:
    t = _dt.datetime.now(_JST)
    return struct.pack("<xBBBBBH", t.second, t.minute, t.hour, t.day, t.month, t.year)


def stamp_to_datetime(stamp: bytes) -> Optional[_dt.datetime]:
    try:
        sec, mi, hr, day, mon, year = struct.unpack("<xBBBBBH", stamp)
        return _dt.datetime(year, mon, day, hr, mi, sec, tzinfo=_JST).astimezone()
    except (ValueError, struct.error):
        return None


def serial_of(save_name: str) -> str:
    """The game serial a save folder belongs to: 'BASLUS-21134SAVE' -> 'SLUS-21134'."""
    m = re.match(r"^B[AEIK]([A-Z]{4})-?(\d{3})\.?(\d{2})", save_name or "")
    return f"{m.group(1)}-{m.group(2)}{m.group(3)}" if m else ""


def title_of(icon_sys: bytes) -> str:
    """The save's title from its icon.sys (two lines in Shift-JIS)."""
    if len(icon_sys) < 0xC0 + 68 or icon_sys[:4] != b"PS2D":
        return ""
    raw = icon_sys[0xC0:0xC0 + 68]
    for i in range(0, len(raw), 2):          # Shift-JIS, two bytes a character
        if raw[i] == 0:
            raw = raw[:i]
            break
    try:
        text = raw.decode("shift_jis", errors="replace")
    except LookupError:
        return ""
    brk = struct.unpack_from("<H", icon_sys, 6)[0] // 2
    text = text.replace("\0", "")
    if 0 < brk < len(text):
        text = text[:brk].rstrip() + " " + text[brk:].lstrip()
    text = unicodedata.normalize("NFKC", text).replace("\u2212", "-").replace("\u301c", "~")
    return " ".join(text.split())


# --------------------------------------------------------------------------- saves
@dataclass
class SaveFile:
    name: str
    data: bytes
    mode: int = MODE_FILE
    created: bytes = b""
    modified: bytes = b""


@dataclass
class Save:
    """One save folder and its files."""
    name: str
    files: List[SaveFile] = field(default_factory=list)
    mode: int = MODE_DIR
    created: bytes = b""
    modified: bytes = b""

    @property
    def size(self) -> int:
        return sum(len(f.data) for f in self.files)

    @property
    def title(self) -> str:
        for f in self.files:
            if f.name.lower() == "icon.sys":
                return title_of(f.data)
        return ""

    @property
    def serial(self) -> str:
        return serial_of(self.name)

    @property
    def when(self) -> Optional[_dt.datetime]:
        return stamp_to_datetime(self.modified) if self.modified else None

    def clusters_needed(self) -> int:
        dir_clusters = -(-(len(self.files) + 2) * ENTRY // CLUSTER)
        return dir_clusters + sum(max(1, -(-len(f.data) // CLUSTER)) for f in self.files)


@dataclass
class SaveInfo:
    """A save as listed on a card (without reading its files)."""
    name: str
    title: str
    size: int
    modified: Optional[_dt.datetime]

    @property
    def serial(self) -> str:
        return serial_of(self.name)


def _entry(mode: int, length: int, created: bytes, cluster: int, dir_entry: int, modified: bytes,
           name: str, attr: int = 0) -> bytes:
    e = struct.pack("<HHI8sII8sI28s32s", mode, 0, length, created or now_stamp(), cluster, dir_entry,
                    modified or now_stamp(), attr, b"", name.encode("ascii", "replace")[:31])
    return e + b"\0" * (ENTRY - len(e))


def _parse_entry(e: bytes) -> dict:
    mode, _, length, created, cluster, dir_entry, modified, attr = struct.unpack_from("<HHI8sII8sI", e)
    name = e[64:96].split(b"\0")[0].decode("ascii", "replace")
    return {"mode": mode, "length": length, "created": created, "cluster": cluster,
            "dir_entry": dir_entry, "modified": modified, "attr": attr, "name": name}


# --------------------------------------------------------------------------- .psu
def to_psu(save: Save) -> bytes:
    out = [_entry(save.mode, len(save.files) + 2, save.created, 0, 0, save.modified, save.name),
           _entry(MODE_DIR, 0, save.created, 0, 0, save.modified, "."),
           _entry(MODE_DIR, 0, save.created, 0, 0, save.modified, "..")]
    for f in save.files:
        out.append(_entry(f.mode, len(f.data), f.created, 0, 0, f.modified, f.name))
        out.append(f.data + b"\0" * (-len(f.data) % CLUSTER))
    return b"".join(out)


def from_psu(data: bytes) -> Save:
    if len(data) < ENTRY * 3:
        raise CardError("That isn't a .psu save (it's too short).")
    top = _parse_entry(data[:ENTRY])
    if not top["mode"] & DF_DIR or not top["name"] or top["length"] < 2:
        raise CardError("That isn't a .psu save.")
    save = Save(top["name"], mode=top["mode"], created=top["created"], modified=top["modified"])
    pos = ENTRY
    for i in range(top["length"]):
        if pos + ENTRY > len(data):
            raise CardError("The .psu file is cut short.")
        e = _parse_entry(data[pos:pos + ENTRY])
        pos += ENTRY
        if i < 2 or not e["mode"] & DF_FILE:
            continue
        body = data[pos:pos + e["length"]]
        if len(body) < e["length"]:
            raise CardError("The .psu file is cut short.")
        save.files.append(SaveFile(e["name"], body, e["mode"], e["created"], e["modified"]))
        pos += e["length"] + (-e["length"] % CLUSTER)
    return save


# --------------------------------------------------------------------------- cards
class FileCard:
    """A PCSX2 `.ps2` memory card image."""

    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            self.raw = bytearray(f.read())
        if not self.raw.startswith(MAGIC):
            raise CardError(f"{os.path.basename(path)} isn't a formatted PS2 memory card.")
        sb = bytes(self.raw[:ENTRY])
        self.page_len, self.pages_per_cluster = struct.unpack_from("<HH", sb, 0x28)
        (self.clusters_per_card, self.alloc_offset, self.alloc_end,
         self.root_cluster) = struct.unpack_from("<IIII", sb, 0x30)
        self.ifc = struct.unpack_from("<32I", sb, 0x50)
        if self.page_len != 512 or self.pages_per_cluster != 2:
            raise CardError(f"{os.path.basename(path)} uses a card layout PCTX doesn't know.")
        pages = self.clusters_per_card * self.pages_per_cluster
        if len(self.raw) == pages * 528:
            self.raw_page = 528
        elif len(self.raw) == pages * 512:
            self.raw_page = 512
        else:
            raise CardError(f"{os.path.basename(path)} has an unexpected size.")
        self._dirty_pages = set()
        self._fat: List[int] = []
        try:
            for n in range(self.alloc_end):
                fat_abs, off = self._fat_slot(n)
                self._fat.append(struct.unpack_from("<I", self._cluster(fat_abs), off)[0])
        except (struct.error, IndexError):
            raise CardError(f"{os.path.basename(path)} has a damaged file table.")

    # -- pages and clusters
    def _page(self, n: int) -> bytes:
        o = n * self.raw_page
        return bytes(self.raw[o:o + 512])

    def _set_page(self, n: int, data: bytes):
        o = n * self.raw_page
        self.raw[o:o + 512] = data
        self._dirty_pages.add(n)

    def _cluster(self, abs_c: int) -> bytes:
        return self._page(abs_c * 2) + self._page(abs_c * 2 + 1)

    def _set_cluster(self, abs_c: int, data: bytes):
        data = data + b"\0" * (CLUSTER - len(data))
        self._set_page(abs_c * 2, data[:512])
        self._set_page(abs_c * 2 + 1, data[512:])

    # -- FAT
    def _fat_slot(self, n: int):
        per = CLUSTER // 4
        fat_cluster_index = n // per
        indirect = self._cluster(self.ifc[fat_cluster_index // per])
        fat_abs = struct.unpack_from("<I", indirect, (fat_cluster_index % per) * 4)[0]
        return fat_abs, (n % per) * 4

    def fat(self, n: int) -> int:
        return self._fat[n]

    def _set_fat(self, n: int, value: int):
        fat_abs, off = self._fat_slot(n)
        c = bytearray(self._cluster(fat_abs))
        struct.pack_into("<I", c, off, value)
        self._set_cluster(fat_abs, bytes(c))
        self._fat[n] = value

    def chain(self, start: int) -> List[int]:
        out, c = [], start
        while c != CHAIN_END and len(out) <= self.alloc_end:
            if not 0 <= c < self.alloc_end:
                raise CardError("The card's file table is damaged.")
            out.append(c)
            v = self.fat(c)
            if v == CHAIN_END:
                break
            if not v & 0x80000000:
                raise CardError("The card's file table is damaged.")
            c = v & 0x7FFFFFFF
        return out

    def _read_chain(self, start: int, length: Optional[int] = None) -> bytes:
        data = b"".join(self._cluster(self.alloc_offset + c) for c in self.chain(start))
        return data if length is None else data[:length]

    def free_clusters(self) -> List[int]:
        return [c for c in range(self.alloc_end) if not self.fat(c) & 0x80000000]

    @property
    def free_bytes(self) -> int:
        return len(self.free_clusters()) * CLUSTER

    def _alloc(self, free: List[int], n: int) -> List[int]:
        if n > len(free):
            raise CardError("There isn't enough free space on this memory card.")
        got = [free.pop(0) for _ in range(n)]
        for a, b in zip(got, got[1:] + [None]):
            self._set_fat(a, CHAIN_END if b is None else (0x80000000 | b))
        return got

    def _write_chain(self, clusters: List[int], data: bytes):
        for i, c in enumerate(clusters):
            self._set_cluster(self.alloc_offset + c, data[i * CLUSTER:(i + 1) * CLUSTER])

    # -- directories
    def _dir(self, cluster: int, count: Optional[int] = None) -> List[dict]:
        """Entries of a directory. The root's count is in its own '.' entry;
        a save folder's is in its entry in the root."""
        data = self._read_chain(cluster)
        if count is None:
            count = _parse_entry(data[:ENTRY])["length"]
        return [_parse_entry(data[i * ENTRY:(i + 1) * ENTRY]) for i in range(min(count, len(data) // ENTRY))]

    def _root(self) -> List[dict]:
        return self._dir(self.root_cluster)

    def _save_entries(self) -> List[tuple]:
        return [(i, e) for i, e in enumerate(self._root())
                if i >= 2 and e["mode"] & DF_EXISTS and e["mode"] & DF_DIR]

    def saves(self) -> List[SaveInfo]:
        out = []
        for _, e in self._save_entries():
            try:
                files = self._dir(e["cluster"], e["length"])[2:]
                title, size = "", 0
                for f in files:
                    if f["mode"] & DF_EXISTS and f["mode"] & DF_FILE:
                        size += f["length"]
                        if f["name"].lower() == "icon.sys":
                            title = title_of(self._read_chain(f["cluster"], f["length"]))
            except CardError:
                title, size = "(damaged)", 0
            out.append(SaveInfo(e["name"], title, size, stamp_to_datetime(e["modified"])))
        return out

    def read_save(self, name: str) -> Save:
        for _, e in self._save_entries():
            if e["name"] == name:
                save = Save(name, mode=e["mode"], created=e["created"], modified=e["modified"])
                for f in self._dir(e["cluster"], e["length"])[2:]:
                    if f["mode"] & DF_EXISTS and f["mode"] & DF_FILE:
                        save.files.append(SaveFile(f["name"], self._read_chain(f["cluster"], f["length"]),
                                                   f["mode"], f["created"], f["modified"]))
                return save
        raise CardError(f"There's no save called {name} on this card.")

    def has_save(self, name: str) -> bool:
        return any(e["name"] == name for _, e in self._save_entries())

    def _free_chain(self, start: int):
        for c in self.chain(start):
            self._set_fat(c, FREE)

    def _delete(self, name: str) -> bool:
        root = self._root()
        for i, e in enumerate(root):
            if i >= 2 and e["mode"] & DF_EXISTS and e["mode"] & DF_DIR and e["name"] == name:
                for f in self._dir(e["cluster"], e["length"])[2:]:
                    if f["mode"] & DF_EXISTS and f["mode"] & DF_FILE and f["cluster"] < self.alloc_end:
                        self._free_chain(f["cluster"])
                self._free_chain(e["cluster"])
                self._set_root_entry(i, struct.pack("<H", e["mode"] & ~DF_EXISTS))
                return True
        return False

    def _set_root_entry(self, index: int, head: bytes = b"", whole: bytes = b""):
        clusters = self.chain(self.root_cluster)
        c = clusters[index * ENTRY // CLUSTER]
        data = bytearray(self._cluster(self.alloc_offset + c))
        off = (index * ENTRY) % CLUSTER
        if whole:
            data[off:off + ENTRY] = whole
        else:
            data[off:off + len(head)] = head
        self._set_cluster(self.alloc_offset + c, bytes(data))

    def _write(self, save: Save, replace: bool):
        if self.has_save(save.name):
            if not replace:
                raise CardError(f"This card already has {save.name}.")
            self._delete(save.name)
        free = self.free_clusters()
        root = self._root()
        slot = next((i for i, e in enumerate(root) if i >= 2 and not e["mode"] & DF_EXISTS), len(root))
        extra_root = 0
        if slot == len(root) and (slot + 1) * ENTRY > len(self.chain(self.root_cluster)) * CLUSTER:
            extra_root = 1
        if save.clusters_needed() + extra_root > len(free):
            need = (save.clusters_needed() + extra_root) * CLUSTER
            raise CardError(f"Not enough free space: {save.name} needs {need // 1024} KB, the card has "
                            f"{len(free)} KB free.")
        # files
        entries = []
        for f in save.files:
            n = max(1, -(-len(f.data) // CLUSTER))
            cl = self._alloc(free, n)
            self._write_chain(cl, f.data)
            entries.append(_entry(f.mode, len(f.data), f.created, cl[0], 0, f.modified, f.name))
        # the save's own directory
        dir_data = (_entry(MODE_DIR, 0, save.created, self.root_cluster, slot, save.modified, ".") +
                    _entry(MODE_DIR, 0, save.created, 0, 0, save.modified, "..") + b"".join(entries))
        dcl = self._alloc(free, -(-len(dir_data) // CLUSTER))
        self._write_chain(dcl, dir_data)
        # its entry in the root directory
        if extra_root:
            last = self.chain(self.root_cluster)[-1]
            new = self._alloc(free, 1)[0]
            self._set_fat(last, 0x80000000 | new)
            self._set_cluster(self.alloc_offset + new, b"")
        self._set_root_entry(slot, whole=_entry(save.mode | DF_EXISTS, len(save.files) + 2, save.created,
                                                 dcl[0], 0, save.modified or now_stamp(), save.name))
        if slot == len(root):
            dot = bytearray(self._read_chain(self.root_cluster)[:ENTRY])
            struct.pack_into("<I", dot, 4, len(root) + 1)
            self._set_root_entry(0, whole=bytes(dot))

    def _commit(self):
        if self.raw_page == 528:
            for n in self._dirty_pages:
                o = n * 528
                self.raw[o + 512:o + 528] = page_spare(bytes(self.raw[o:o + 512]))
        tmp = self.path + ".pctx-tmp"
        with open(tmp, "wb") as f:
            f.write(self.raw)
        os.replace(tmp, self.path)
        self._dirty_pages.clear()

    def write_save(self, save: Save, replace: bool = False):
        self._write(save, replace)
        self._commit()

    def delete_save(self, name: str):
        if not self._delete(name):
            raise CardError(f"There's no save called {name} on this card.")
        self._commit()


class FolderCard:
    """A PCSX2 folder memory card: one subfolder per save."""

    def __init__(self, path: str):
        self.path = path

    def _names(self) -> List[str]:
        return sorted(n for n in os.listdir(self.path)
                      if os.path.isdir(os.path.join(self.path, n)) and not n.startswith("_pcsx2"))

    def saves(self) -> List[SaveInfo]:
        out = []
        for n in self._names():
            d = os.path.join(self.path, n)
            files = [f for f in os.listdir(d) if os.path.isfile(os.path.join(d, f)) and not f.startswith("_pcsx2")]
            title = ""
            if "icon.sys" in files:
                with open(os.path.join(d, "icon.sys"), "rb") as fh:
                    title = title_of(fh.read())
            size = sum(os.path.getsize(os.path.join(d, f)) for f in files)
            when = _dt.datetime.fromtimestamp(os.path.getmtime(d)).astimezone()
            out.append(SaveInfo(n, title, size, when))
        return out

    def has_save(self, name: str) -> bool:
        return name in self._names()

    def read_save(self, name: str) -> Save:
        d = os.path.join(self.path, name)
        if not os.path.isdir(d):
            raise CardError(f"There's no save called {name} on this card.")
        save = Save(name, created=now_stamp(), modified=now_stamp())
        for f in sorted(os.listdir(d)):
            p = os.path.join(d, f)
            if os.path.isfile(p) and not f.startswith("_pcsx2"):
                with open(p, "rb") as fh:
                    save.files.append(SaveFile(f, fh.read(), created=now_stamp(), modified=now_stamp()))
        return save

    def write_save(self, save: Save, replace: bool = False):
        if not re.fullmatch(r"[^\\/:*?\"<>|]+", save.name) or save.name in (".", ".."):
            raise CardError(f"{save.name} isn't a name a save folder can have.")
        d = os.path.join(self.path, save.name)
        if os.path.exists(d):
            if not replace:
                raise CardError(f"This card already has {save.name}.")
        tmp = d + ".pctx-tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        for f in save.files:
            if os.path.basename(f.name) != f.name or f.name in (".", ".."):
                raise CardError(f"The save has a file PCTX won't write: {f.name}")
            with open(os.path.join(tmp, f.name), "wb") as fh:
                fh.write(f.data)
        if os.path.exists(d):
            shutil.rmtree(d)
        os.replace(tmp, d)

    def delete_save(self, name: str):
        d = os.path.join(self.path, name)
        if not os.path.isdir(d):
            raise CardError(f"There's no save called {name} on this card.")
        shutil.rmtree(d)

    @property
    def free_bytes(self) -> int:
        return 8 * 1024 * 1024 - sum(s.size for s in self.saves())


def open_card(path: str):
    return FolderCard(path) if os.path.isdir(path) else FileCard(path)


def list_cards(memcards_dir: str) -> List[str]:
    """Memory cards in PCSX2's memcards folder: .ps2 files and folder cards."""
    if not os.path.isdir(memcards_dir):
        return []
    out = []
    for n in sorted(os.listdir(memcards_dir), key=str.lower):
        p = os.path.join(memcards_dir, n)
        if os.path.isfile(p) and n.lower().endswith(".ps2"):
            out.append(p)
        elif os.path.isdir(p) and (n.lower().endswith(".ps2") or
                                   os.path.exists(os.path.join(p, "_pcsx2_superblock"))):
            out.append(p)
    return out


def format_card(path: str):
    """Write a new, empty, formatted 8 MB card (the layout PS2 cards and
    PCSX2 use: 1 KB clusters, FAT in clusters 9-40, saves from cluster 41)."""
    clusters, alloc_offset, ifc_cluster, fat_first, fat_count = 8192, 41, 8, 9, 32
    alloc_end = clusters - alloc_offset - 16          # the last two erase blocks are spare
    pages = clusters * 2
    raw = bytearray(b"\xff" * (pages * 528))
    sb = bytearray(512)
    sb[0:28] = MAGIC
    sb[28:35] = b"1.2.0.0"
    struct.pack_into("<HHHH", sb, 0x28, 512, 2, 16, 0xFF00)
    struct.pack_into("<IIIIII", sb, 0x30, clusters, alloc_offset, alloc_end, 0, 1023, 1022)
    struct.pack_into("<32I", sb, 0x50, ifc_cluster, *([0] * 31))
    struct.pack_into("<32I", sb, 0xD0, *([0xFFFFFFFF] * 32))
    sb[0x150:0x152] = b"\x02\x2b"
    for i in range(0x152, 512):
        sb[i] = 0xFF if i >= 0x184 else 0

    def put_cluster(c: int, data: bytes):
        data = data + b"\0" * (CLUSTER - len(data))
        for half in (0, 1):
            n = c * 2 + half
            page = data[half * 512:(half + 1) * 512]
            raw[n * 528:n * 528 + 512] = page
            raw[n * 528 + 512:n * 528 + 528] = page_spare(page)

    put_cluster(0, bytes(sb) + b"\xff" * 512)
    put_cluster(ifc_cluster, struct.pack("<256I", *([fat_first + i for i in range(fat_count)] +
                                                    [0xFFFFFFFF] * (256 - fat_count))))
    fat = [FREE] * alloc_end + [CHAIN_END] * (fat_count * 256 - alloc_end)
    fat[0] = CHAIN_END                                 # the root directory
    for i in range(fat_count):
        put_cluster(fat_first + i, struct.pack("<256I", *fat[i * 256:(i + 1) * 256]))
    stamp = now_stamp()
    put_cluster(alloc_offset, _entry(MODE_DIR, 2, stamp, 0, 0, stamp, ".") +
                _entry(0xA426, 0, stamp, 0, 0, stamp, ".."))
    tmp = path + ".pctx-tmp"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, path)
