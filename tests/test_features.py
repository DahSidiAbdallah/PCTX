"""Setup, presets, controllers, save backups, CHD and RetroAchievements."""
import hashlib
import os
import time

import pytest

import achievements
import chd
import controllers
import disc
import enhancements
import hardware
import pcsx2_setup
import presets
import saves
from tests.test_enhancements import make_bin, make_iso


def _pcsx2(tmp_path, ini_text=""):
    data = tmp_path / "PCSX2"
    (data / "inis").mkdir(parents=True)
    (data / "inis" / "PCSX2.ini").write_text(ini_text)
    return str(data)


# ---------------------------------------------------------------- PCSX2 setup
def test_finds_exe_in_folder_and_portable_data(tmp_path):
    exe = tmp_path / "pcsx2" / "pcsx2-qt.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"MZ")
    assert pcsx2_setup.exe_in_folder(str(exe.parent)) == str(exe)
    assert str(exe) in pcsx2_setup.find_pcsx2([str(exe.parent)])
    (exe.parent / "portable.ini").write_text("")
    assert pcsx2_setup.data_dir_for(str(exe)) == str(exe.parent)


def test_readiness_needs_exe_and_bios(tmp_path):
    data = _pcsx2(tmp_path, "[Filenames]\nBIOS = scph.bin\n")
    r = pcsx2_setup.check("", data)
    assert not r.can_play and any("PCSX2 isn't set" in p for p in r.problems)
    assert any("BIOS" in p for p in r.problems)
    bios = os.path.join(data, "bios")
    os.makedirs(bios)
    with open(os.path.join(bios, "scph.bin"), "wb") as f:
        f.write(b"\0" * 4 * 1024 * 1024)
    exe = tmp_path / "pcsx2-qt.exe"
    exe.write_bytes(b"MZ")
    r = pcsx2_setup.check(str(exe), data)
    assert r.can_play and r.bios_selected == "scph.bin"


def test_launch_command():
    assert pcsx2_setup.launch_command("p.exe", r"C:\g.iso", fullscreen=True, batch=True) == \
        ["p.exe", "-fullscreen", "-batch", "--", r"C:\g.iso"]
    # mixed slashes from the library become a plain Windows path for PCSX2
    assert pcsx2_setup.launch_command("p.exe", "D:/Isos and Roms/PS2 games\\Astro Boy.iso")[-1] == \
        r"D:\Isos and Roms\PS2 games\Astro Boy.iso"


# ---------------------------------------------------------------- hardware + presets
@pytest.mark.parametrize("name,tier", [("NVIDIA GeForce RTX 4070", "high"), ("NVIDIA GeForce RTX 3050 6GB Laptop GPU", "mid"),
                                       ("Intel(R) Iris(R) Xe Graphics", "low"), ("AMD Radeon RX 6700 XT", "high"),
                                       ("NVIDIA GeForce GTX 1660 SUPER", "mid")])
def test_gpu_tiers(name, tier):
    assert hardware.gpu_tier(name) == tier


def test_presets_follow_the_game_database():
    gi = {"compat": 5, "raw": {"gsHWFixes": {"recommendedBlendingLevel": "4"}, "speedHacks": {"mtvu": "0"}}}
    v, why = presets.recommend(presets.BALANCED, "mid", gi, widescreen_on=True)
    assert v["upscale_multiplier"] == "2" and v["accurate_blending_unit"] == "4"
    assert v["vuThread"] == "false" and v["AspectRatio"] == "16:9"
    assert any("Blending" in w for w in why) and any("VU1" in w for w in why)
    q, _ = presets.recommend(presets.QUALITY, "high", None)
    assert q["upscale_multiplier"] == "4" and q["MaxAnisotropy"] == "16"
    values = {k: x for k, x in v.items() if x is not None}
    for k, x in values.items():                       # every value is valid for its option
        o = next(o for o in enhancements.GRAPHICS_OPTIONS if o["key"] == k)
        assert x in {c for c, _l in o["choices"]}


def test_game_settings_include_emulation_and_controller(tmp_path):
    data = _pcsx2(tmp_path, "[EmuCore/Speedhacks]\nvuThread = true\n")
    os.makedirs(os.path.join(data, "inputprofiles"))
    open(os.path.join(data, "inputprofiles", "Xbox 360.ini"), "w").write("[Pad1]\nCross = SDL-0/FaceSouth\n")
    gs = os.path.join(data, "gamesettings", "SLUS-20946_ABCDEF12.ini")
    enhancements.set_graphics(gs, {"vuThread": "false", "InputProfileName": "Xbox 360", "accurate_blending_unit": "3"})
    st = {o["key"]: o for o in enhancements.graphics_state(gs, pcsx2_setup.ini_path(data))}
    assert st["vuThread"]["value"] == "false" and st["vuThread"]["globalLabel"] == "On"
    assert st["vuThread"]["group"] == "Emulation" and st["InputProfileName"]["group"] == "Controller"
    assert st["InputProfileName"]["value"] == "Xbox 360"
    assert enhancements.read_values(gs, "EmuCore")["InputProfileName"] == "Xbox 360"


# ---------------------------------------------------------------- controllers
def test_controller_profile_and_advice(tmp_path):
    data = _pcsx2(tmp_path, "[Pad1]\nType = DualShock2\nCross = Keyboard/Space\nCircle = Pointer-0/RightButton\n")
    ini = pcsx2_setup.ini_path(data)
    assert controllers.pad1_sources(ini) == ["Keyboard", "Mouse"]
    a = controllers.advice(data, ini, connected=True)
    assert a["suggest"] == controllers.PROFILE_NAME and "creates it" in a["text"]
    controllers.make_profile(data)
    assert controllers.gamepad_profiles(data) == [controllers.PROFILE_NAME]
    pad = enhancements.read_values(controllers.profile_path(data), "Pad1")
    assert pad["Cross"] == "SDL-0/FaceSouth" and pad["L2"] == "SDL-0/+LeftTrigger" and pad["LUp"] == "SDL-0/-LeftY"


# ---------------------------------------------------------------- save backups
def test_backup_skip_unchanged_restore_and_prune(tmp_path):
    data = _pcsx2(tmp_path, "[MemoryCards]\nSlot1_Enable = true\nSlot1_Filename = Mcd001.ps2\nSlot2_Enable = false\n")
    cards = os.path.join(data, "memcards")
    states = os.path.join(data, "sstates")
    os.makedirs(cards)
    os.makedirs(states)
    card = os.path.join(cards, "Mcd001.ps2")
    open(card, "wb").write(b"save-1")
    open(os.path.join(states, "SLUS-20946 (ABCDEF12).01.p2s"), "wb").write(b"state")
    open(os.path.join(states, "SCUS-97481 (11111111).01.p2s"), "wb").write(b"other game")
    root = str(tmp_path / "backups")
    b = saves.backup(root, data, "SLUS-20946", "Game")
    assert b and b.cards == ["Mcd001.ps2"] and b.states == ["SLUS-20946 (ABCDEF12).01.p2s"]
    assert saves.backup(root, data, "SLUS-20946") is None              # nothing changed
    open(card, "wb").write(b"save-2-corrupted")
    os.utime(card, (time.time() + 5, time.time() + 5))
    restored = saves.restore(b, root, data)
    assert "Mcd001.ps2" in restored and open(card, "rb").read() == b"save-1"
    assert len(saves.list_backups(root, "SLUS-20946")) == 2           # the restore backed up the bad card first
    assert saves.prune(root, "SLUS-20946", keep=1) == 1


# ---------------------------------------------------------------- CHD
def test_chd_commands_and_cue_for_lone_bin(tmp_path):
    iso = tmp_path / "g.iso"
    iso.write_bytes(make_iso(b"\x7fELF" + b"\0" * 60))
    assert chd.command("chdman", str(iso), "g.chd")[:2] == ["chdman", "createdvd"]
    b = tmp_path / "cd.bin"
    b.write_bytes(make_bin(make_iso(b"\x7fELF" + b"\0" * 60)))
    cmd = chd.command("chdman", str(b), "cd.chd")
    assert cmd[1] == "createcd" and cmd[3].endswith(".pctx.cue")
    assert "BINARY" in open(cmd[3]).read()
    assert chd.target_path(str(iso)).endswith("g.chd")


def test_chd_convert_with_fake_chdman(tmp_path, monkeypatch):
    iso = tmp_path / "g.iso"
    iso.write_bytes(b"x" * 4096)
    calls = []

    def fake_run(cmd, on_percent, cancelled):
        calls.append(cmd[1])
        if cmd[1] == "createdvd":
            open(cmd[-1], "wb").write(b"MComprHD")
        on_percent(100.0)
        return 0
    monkeypatch.setattr(chd, "_run", fake_run)
    seen = []
    out = chd.convert("chdman", str(iso), seen.append)
    assert os.path.isfile(out) and calls == ["createdvd", "verify"] and seen[-1] == 100.0
    with pytest.raises(chd.ChdError):
        chd.convert("chdman", str(iso))                                   # already exists


# ---------------------------------------------------------------- RetroAchievements
def test_ra_hash_matches_rcheevos_definition(tmp_path):
    elf = b"\x7fELF" + bytes(range(256)) * 20
    p = tmp_path / "g.iso"
    p.write_bytes(make_iso(elf))
    assert disc.ra_hash(str(p)) == hashlib.md5(b"SLUS_209.46" + elf).hexdigest()
    b = tmp_path / "g.bin"
    b.write_bytes(make_bin(make_iso(elf)))
    assert disc.ra_hash(str(b)) == hashlib.md5(b"SLUS_209.46" + elf).hexdigest()


def test_achievements_progress_with_fake_api(tmp_path):
    calls = []

    def http(endpoint, params):
        calls.append(endpoint)
        if endpoint == "API_GetGameList.php":
            assert params["i"] == 21 and params["h"] == 1
            return [{"ID": 42, "Title": "Game", "Hashes": ["ABC123"]}]
        return {"Title": "Game", "Achievements": {
            "1": {"Title": "First", "Points": 5, "DateEarned": "2026-01-01 10:00:00", "BadgeName": "111", "DisplayOrder": 1},
            "2": {"Title": "Second", "Points": 10, "DisplayOrder": 2}}}
    r = achievements.for_game(str(tmp_path), "abc123", "me", "key", "ua", http=http)
    assert r["total"] == 2 and r["earned"] == 1 and r["pointsEarned"] == 5 and r["points"] == 15
    assert r["achievements"][0]["title"] == "First" and r["url"].endswith("/game/42")
    achievements.for_game(str(tmp_path), "abc123", "me", "key", "ua", http=http)
    assert calls == ["API_GetGameList.php", "API_GetGameInfoAndUserProgress.php"]          # cached
    assert achievements.for_game(str(tmp_path), "nothere", "me", "key", "ua", http=http) is None
