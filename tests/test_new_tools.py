"""Memory cards, Steam shortcuts, storage, multi-disc games, update check and
the problem report."""
import os
import struct

import pytest

import app_update
import diagnostics
import discs
import memcard
import steam
import storage


# --------------------------------------------------------------------------- memory cards
def _save(name="BASLUS-21134SAVE", files=None):
    icon_sys = bytearray(964)
    icon_sys[:4] = b"PS2D"
    title = "ＲＥ４ Chapter 1".encode("shift_jis")
    icon_sys[0xC0:0xC0 + len(title)] = title
    files = files or [("icon.sys", bytes(icon_sys)), ("data.bin", os.urandom(5000)), ("tiny", b"x")]
    return memcard.Save(name, [memcard.SaveFile(n, d, created=memcard.now_stamp(), modified=memcard.now_stamp())
                               for n, d in files], created=memcard.now_stamp(), modified=memcard.now_stamp())


def test_new_card_is_empty_and_has_correct_checksums(tmp_path):
    p = str(tmp_path / "Mcd001.ps2")
    memcard.format_card(p)
    c = memcard.open_card(p)
    assert c.saves() == [] and c.free_bytes == (8192 - 41 - 16 - 1) * 1024
    raw = open(p, "rb").read()
    for n in (0, 16, 18, 82):              # superblock, file tables, root directory
        assert raw[n * 528 + 512:n * 528 + 528] == memcard.page_spare(raw[n * 528:n * 528 + 512])


def test_saves_round_trip_through_card_and_psu(tmp_path):
    p = str(tmp_path / "card.ps2")
    memcard.format_card(p)
    a, b = _save(), _save("BASLUS-20892XENO2")
    memcard.open_card(p).write_save(a)
    memcard.open_card(p).write_save(b)
    c = memcard.open_card(p)
    listed = {s.name: s for s in c.saves()}
    assert set(listed) == {a.name, b.name}
    assert listed[a.name].title == "RE4 Chapter 1" and listed[a.name].serial == "SLUS-21134"
    back = c.read_save(a.name)
    assert [(f.name, f.data) for f in back.files] == [(f.name, f.data) for f in a.files]
    again = memcard.from_psu(memcard.to_psu(back))
    assert [(f.name, f.data, f.mode) for f in again.files] == [(f.name, f.data, f.mode) for f in back.files]


def test_replace_and_delete_free_the_space(tmp_path):
    p = str(tmp_path / "card.ps2")
    memcard.format_card(p)
    empty = memcard.open_card(p).free_bytes
    memcard.open_card(p).write_save(_save())
    with pytest.raises(memcard.CardError):
        memcard.open_card(p).write_save(_save())            # already there
    memcard.open_card(p).write_save(_save(), replace=True)
    memcard.open_card(p).delete_save("BASLUS-21134SAVE")
    c = memcard.open_card(p)
    # Everything comes back except the 1 KB the root folder grew by (it never shrinks, as on a PS2).
    assert c.saves() == [] and c.free_bytes == empty - 1024
    memcard.open_card(p).write_save(_save())
    memcard.open_card(p).delete_save("BASLUS-21134SAVE")
    assert memcard.open_card(p).free_bytes == empty - 1024


def test_root_directory_grows_past_its_first_cluster(tmp_path):
    p = str(tmp_path / "card.ps2")
    memcard.format_card(p)
    for i in range(5):                                     # 2 entries per KB: needs more root clusters
        memcard.open_card(p).write_save(_save(f"BASLUS-2000{i}S", [("a", b"1" * 10)]))
    assert len(memcard.open_card(p).saves()) == 5


def test_a_save_too_big_is_refused_and_the_card_is_unchanged(tmp_path):
    p = str(tmp_path / "card.ps2")
    memcard.format_card(p)
    before = open(p, "rb").read()
    with pytest.raises(memcard.CardError, match="enough free space|Not enough"):
        memcard.open_card(p).write_save(_save(files=[("big", b"0" * (9 * 1024 * 1024))]))
    assert open(p, "rb").read() == before


def test_folder_cards(tmp_path):
    card = tmp_path / "Folder.ps2"
    card.mkdir()
    (card / "_pcsx2_superblock").write_bytes(b"")
    c = memcard.open_card(str(card))
    c.write_save(_save())
    assert [s.serial for s in c.saves()] == ["SLUS-21134"]
    assert memcard.list_cards(str(tmp_path)) == [str(card)]
    c.delete_save("BASLUS-21134SAVE")
    assert c.saves() == []


def test_unformatted_card_says_so(tmp_path):
    p = tmp_path / "new.ps2"
    p.write_bytes(b"\xff" * (8192 * 2 * 528))
    with pytest.raises(memcard.CardError, match="formatted"):
        memcard.open_card(str(p))


def test_serial_from_save_folder_name():
    assert memcard.serial_of("BESCES-52412JCA") == "SCES-52412"
    assert memcard.serial_of("BADATA-SYSTEM") == ""


# --------------------------------------------------------------------------- Steam
def test_steam_shortcuts_are_added_once_and_keep_others(tmp_path):
    cfg = str(tmp_path / "config")
    os.makedirs(cfg)
    other = {"shortcuts": {"0": {"appid": -5, "AppName": "Something else", "Exe": '"x.exe"', "tags": {}}}}
    with open(os.path.join(cfg, "shortcuts.vdf"), "wb") as f:
        f.write(steam.write_vdf(other))
    cover = tmp_path / "c.png"
    cover.write_bytes(b"png")
    s = steam.Shortcut("Rogue Galaxy", r"C:\PCSX2\pcsx2-qt.exe", r"C:\PCSX2", '-batch -- "D:\\RG.iso"',
                       cover=str(cover))
    assert steam.add_shortcuts(cfg, [s]) == (1, 0)
    assert steam.add_shortcuts(cfg, [s]) == (0, 1)
    data = open(os.path.join(cfg, "shortcuts.vdf"), "rb").read()
    items = steam.read_vdf(data)["shortcuts"]
    assert [v["AppName"] for v in items.values()] == ["Something else", "Rogue Galaxy"]
    assert items["1"]["appid"] & 0xFFFFFFFF == s.appid and items["1"]["tags"] == {"0": "PCSX2"}
    assert steam.write_vdf(steam.read_vdf(data)) == data
    assert os.path.exists(os.path.join(cfg, "grid", f"{s.appid}p.png"))
    assert os.path.exists(os.path.join(cfg, "shortcuts.vdf.pctx-backup"))


# --------------------------------------------------------------------------- storage
def test_storage_counts_and_spots_upscaled_dumps(tmp_path):
    data = tmp_path / "PCSX2"
    tex = data / "textures" / "SLUS-21134"
    (tex / "dumps").mkdir(parents=True)
    (tex / "replacements").mkdir()
    (tex / "dumps" / "a.png").write_bytes(b"1" * 100)
    (tex / "replacements" / "a.png").write_bytes(b"2" * 400)
    (data / "sstates").mkdir()
    (data / "sstates" / "SLUS-21134 (013E349D).01.p2s").write_bytes(b"3" * 50)
    rows = storage.all_usage(str(data), str(tmp_path / "backups"), [])
    assert len(rows) == 1
    u = rows[0]
    assert (u.serial, u.packs, u.dumps, u.states, u.dumps_upscaled) == ("SLUS-21134", 400, 100, 50, True)
    (tex / "dumps" / "b.png").write_bytes(b"1")
    assert not storage.usage(str(data), str(tmp_path / "b"), "SLUS-21134").dumps_upscaled


# --------------------------------------------------------------------------- discs
def test_multi_disc_games_are_grouped():
    games = [("SLUS-21133", "NTSC-U", "Xenosaga Episode II [Disc 2 of 2]"),
             ("SLUS-20892", "NTSC-U", "Xenosaga Episode II [Disc 1 of 2]"),
             ("SLES-82034", "PAL", "Xenosaga Episode II [Disc 1 of 2]"),
             ("SLUS-21134", "NTSC-U", "Resident Evil 4"),
             ("SLUS-00001", "NTSC-U", "Official Demo Disc 2003")]
    assert discs.group(games) == {"SLUS-20892": ["SLUS-20892", "SLUS-21133"]}
    assert discs.disc_info("Final Fantasy XI (Disc 2)") == ("Final Fantasy XI", 2, 0)
    assert discs.disc_info("Jampack Demo Disc 2")[1] == 0
    assert discs.name_for("", "Game", r"D:\Game (Disc 1).iso") == r"D:\Game (Disc 1).iso".split("\\")[-1][:-4]


# --------------------------------------------------------------------------- update check, report
def test_versions():
    assert app_update.is_newer("1.10.0", "1.9.9") and app_update.is_newer("v1.2.6", "1.2.5")
    assert not app_update.is_newer("1.2.5", "1.2.5") and not app_update.is_newer("", "1.0")
    assert app_update.is_due(0) and not app_update.is_due(1000, 1000 + 3600)
    notes = "Intro.\n\n- **Fixed** a thing. More.\n- Second\n\n### Downloads\n- PCTX.zip"
    assert app_update.first_lines(notes) == "• Fixed a thing\n• Second"


def test_report_hides_the_users_name_and_folder():
    text = diagnostics.build_report({
        "pctx": "1.2.6", "settings": {"PCSX2 found": "yes"}, "home": r"C:\Users\Jamie", "user": "Jamie",
        "last_launch": {"game": "RE4", "cmd": [r"C:\Users\Jamie\PCSX2\pcsx2-qt.exe", "--", r"D:\jamie\re4.iso"],
                        "started": 0, "seconds": 0.4, "rc": 0xC0000005 - (1 << 32), "env_removed": ["QT_PLUGIN_PATH"]},
        "log": ["Loaded C:/Users/Jamie/Documents/PCSX2/inis"]})
    assert "Jamie" not in text and "jamie" not in text
    assert "%USERPROFILE%\\PCSX2\\pcsx2-qt.exe" in text and "access violation" in text
    assert "QT_PLUGIN_PATH" in text
    url = diagnostics.issue_url("White window", text)
    assert url.startswith(diagnostics.ISSUES_NEW) and len(url) <= diagnostics.URL_LIMIT
    assert len(diagnostics.issue_url("t", "x" * 50000)) <= diagnostics.URL_LIMIT
