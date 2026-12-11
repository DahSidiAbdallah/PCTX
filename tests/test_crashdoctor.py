"""The crash troubleshooter: reading PCSX2 crash reports, naming the culprit,
and fixes that only ever touch the PCSX2 folder PCTX uses now."""
import json
import os

import crashdoctor as cd
import enhancements


def _report(path, crash_at, modules, stack=()):
    lines = [f"Exception 0xC0000005 at 0x{crash_at:016X}", "SymInit: whatever"]
    for p, base, size in modules:
        lines.append(f"{p}:{os.path.basename(p)} ({base:016X}), size: {size} (result: 0), SymType: '-exported-'")
    for m in stack:
        lines.append(f"00007FF600001234 ({m}): (filename not available): (function-name not available)")
    open(path, "w", encoding="utf-8").write("\n".join(lines))
    return path


def _pcsx2(tmp_path, addons=("AutoHDR.addon64", "freepie.addon64")):
    d = tmp_path / "PCSX2"
    d.mkdir()
    (d / "pcsx2-qt.exe").write_bytes(b"")
    for a in addons:
        (d / a).write_bytes(b"x")
    return str(d / "pcsx2-qt.exe")


def _layer(tmp_path, name, env):
    p = tmp_path / f"{name}.json"
    p.write_text(json.dumps({"file_format_version": "1.0.0",
                             "layer": {"name": name, "disable_environment": env}}))
    return str(p)


def test_classify():
    assert cd.classify(r"C:\x\AutoHDR.addon64")[0] == "reshade_addon"
    assert cd.classify("ReShade64.dll")[0] == "reshade"
    assert cd.classify("nvspcap64.dll") == ("overlay", "NVIDIA's overlay (ShadowPlay / Instant Replay)")
    assert cd.classify("nvoglv64.dll")[0] == "driver"
    assert cd.classify("pcsx2-qt.exe")[0] == "pcsx2"
    assert cd.classify("ntdll.dll")[0] == "system"


def test_addon_crash_offers_the_addon_in_the_current_folder_only(tmp_path):
    exe = _pcsx2(tmp_path)
    layers = [_layer(tmp_path, "VK_LAYER_reshade", {"DISABLE_VK_LAYER_reshade_1": "1"})]
    # The report names an add-on in another (old) PCSX2 folder.
    rep = _report(str(tmp_path / "crash-1.txt"), 0x7FFF00001000,
                  [(r"C:\Old\PCSX2\AutoHDR.addon64", 0x7FFF00000000, 0x10000)])
    r = cd.parse_report(rep)
    assert r.module.endswith("AutoHDR.addon64")
    hooks = cd.scan(exe, layers)
    d = cd.diagnose(r, hooks, "14")
    off = [f for f in d.fixes if f.kind == "disable_file"]
    assert off and off[0].value == os.path.join(os.path.dirname(exe), "AutoHDR.addon64") and off[0].recommended
    assert any(f.kind == "skip_layer" and f.value == "VK_LAYER_reshade" for f in d.fixes)
    # The add-on isn't in the current folder: nothing to rename.
    exe2 = str(tmp_path / "Other" / "pcsx2-qt.exe")
    os.makedirs(os.path.dirname(exe2))
    assert not [f for f in cd.diagnose(r, cd.scan(exe2, layers), "14").fixes if f.kind == "disable_file"]


def test_done_fixes_arent_offered_again(tmp_path):
    exe = _pcsx2(tmp_path)
    layers = [_layer(tmp_path, "VK_LAYER_reshade", {"DISABLE_VK_LAYER_reshade_1": "1"})]
    rep = _report(str(tmp_path / "crash-1.txt"), 0x7FFF00001000,
                  [(os.path.join(os.path.dirname(exe), "AutoHDR.addon64"), 0x7FFF00000000, 0x10000)])
    hooks = cd.scan(exe, layers)
    d = cd.diagnose(cd.parse_report(rep), hooks, "14", skipped=["VK_LAYER_reshade"])
    assert not any(f.kind == "skip_layer" for f in d.fixes) and "already starts this game without" in d.text
    d = cd.diagnose(cd.parse_report(rep), hooks, "15")       # now on Direct3D 12
    assert not any(f.kind == "renderer" for f in d.fixes)       # never "go back to Vulkan"


def test_overlay_crash_matches_its_own_layer(tmp_path):
    exe = _pcsx2(tmp_path, ())
    layers = [_layer(tmp_path, "VK_LAYER_VALVE_steam_overlay", {"DISABLE_VK_LAYER_VALVE_steam_overlay_1": "1"}),
              _layer(tmp_path, "VK_LAYER_RTSS", {"DISABLE_RTSS_LAYER": "1"})]
    hooks = cd.scan(exe, layers)
    nv = cd.parse_report(_report(str(tmp_path / "c1.txt"), 0x7FFF00001000,
                                 [(r"C:\Windows\nvspcap64.dll", 0x7FFF00000000, 0x10000)]))
    d = cd.diagnose(nv, hooks, "14")
    assert not any(f.kind == "skip_layer" for f in d.fixes)          # NVIDIA's overlay has no layer
    assert d.fixes[0].kind == "renderer" and d.fixes[0].recommended
    rt = cd.parse_report(_report(str(tmp_path / "c2.txt"), 0x7FFF00001000,
                                 [(r"C:\RTSS\RTSSHooks64.dll", 0x7FFF00000000, 0x10000)]))
    d = cd.diagnose(rt, hooks, "14")
    assert d.fixes[0].kind == "skip_layer" and d.fixes[0].value == "VK_LAYER_RTSS"


def test_crash_in_windows_blames_the_stack(tmp_path):
    rep = _report(str(tmp_path / "crash.txt"), 0x7FF800001000,
                  [(r"C:\Windows\System32\ntdll.dll", 0x7FF800000000, 0x100000),
                   (r"C:\PCSX2\pcsx2-qt.exe", 0x7FF600000000, 0x1000000)], stack=["ntdll", "pcsx2-qt"])
    assert cd.diagnose(cd.parse_report(rep), cd.Hooks()).culprit_kind == "pcsx2"


def test_disable_enable_and_launch_env(tmp_path):
    exe = _pcsx2(tmp_path)
    p = os.path.join(os.path.dirname(exe), "AutoHDR.addon64")
    off = cd.disable_file(p)
    assert off.endswith(".off") and not os.path.exists(p)
    hooks = cd.scan(exe, [])
    assert [os.path.basename(a) for a in hooks.addons] == ["freepie.addon64"] and hooks.addons_off == [off]
    assert cd.enable_file(off) == p and os.path.exists(p)
    hooks = cd.scan(exe, [_layer(tmp_path, "VK_LAYER_reshade", {"DISABLE_VK_LAYER_reshade_1": "1"}),
                          _layer(tmp_path, "VK_LAYER_RTSS", {"DISABLE_RTSS_LAYER": "1"})])
    assert cd.launch_env(["VK_LAYER_reshade"], hooks, base={"A": "1"}) == {"A": "1", "DISABLE_VK_LAYER_reshade_1": "1"}


def test_reshade_layer_only_counts_for_its_listed_programs(tmp_path):
    exe = _pcsx2(tmp_path, ())
    lay = _layer(tmp_path, "VK_LAYER_reshade", {"DISABLE_VK_LAYER_reshade_1": "1"})
    (tmp_path / "ReShadeApps.ini").write_text("Apps=C:\\Games\\other.exe\n")
    assert not cd.scan(exe, [lay]).reshade_vulkan
    (tmp_path / "ReShadeApps.ini").write_text(f"Apps={exe}\n")
    assert cd.scan(exe, [lay]).reshade_vulkan


def test_installed_texture_pack_isnt_recommended_again():
    packs = [{"name": "HD pack", "confidence": "catalog", "direct_url": "https://x/p.zip"}]
    assert enhancements.recommend([], packs).texture == 0
    rec = enhancements.recommend([], packs, textures_installed=True)
    assert rec.texture == -1 and not rec.summary


def test_sharing_a_pack_between_versions(tmp_path):
    import texture_upscale as tu
    T = str(tmp_path)
    src = tu.replacement_textures_dir(T, "SCES-54552")
    os.makedirs(os.path.join(src, "sub"))
    open(os.path.join(src, "sub", "a.png"), "wb").write(b"x" * 10)
    os.makedirs(os.path.join(T, "SCES-54552", "Xbox Layout"))
    os.makedirs(tu.replacement_textures_dir(T, "SCUS-97490"))           # empty folder left by PCSX2
    info = tu.pack_info(T, "SCES-54552")
    assert (info["files"], info["bytes"], info["variants"]) == (1, 10, ["Xbox Layout"])
    dst = tu.link_pack(T, "SCES-54552", "SCUS-97490")
    assert tu.is_link(dst) and tu.pack_info(T, "SCUS-97490")["linked_from"] == "SCES-54552"
    tu.remove_pack_dir(dst)                                              # only the link goes
    assert not os.path.lexists(dst) and tu.pack_info(T, "SCES-54552")["files"] == 1
    os.makedirs(dst)
    open(os.path.join(dst, "mine.png"), "w").close()
    try:
        tu.link_pack(T, "SCES-54552", "SCUS-97490")
        assert False, "replaced a folder that has textures"
    except FileExistsError:
        pass
