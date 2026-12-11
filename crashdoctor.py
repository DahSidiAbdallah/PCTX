"""Why did PCSX2 crash, and what to do about it.

PCSX2 writes `crash-<date>.txt` into its data folder when it crashes, with
the address it crashed at and every module loaded. Most crashes on a working
PCSX2 come from something injected into it: ReShade and its add-ons, an
overlay (Steam, RivaTuner, Discord, OBS, NVIDIA's), or the graphics driver.
This module reads those reports, names the culprit in plain words, and lists
the programs that hook into PCSX2 -- including Vulkan "implicit layers",
which load into every Vulkan program and can each be switched off for a
single launch with an environment variable, without touching their files.
"""
from __future__ import annotations

import glob
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------- who's who
# (module-name pattern, kind, friendly name). Kinds: reshade_addon, reshade,
# overlay, capture, driver, pcsx2, system.
_MODULES: List[Tuple[str, str, str]] = [
    (r"\.addon(64|32)?$", "reshade_addon", "a ReShade add-on"),
    (r"^reshade(64|32)?(\s.*)?\.dll$", "reshade", "ReShade"),
    (r"^nvspcap(64)?\.dll$", "overlay", "NVIDIA's overlay (ShadowPlay / Instant Replay)"),
    (r"^nvidia share|^nvcamera", "overlay", "NVIDIA's overlay"),
    (r"^rtss|^rtsshooks", "overlay", "RivaTuner Statistics Server (MSI Afterburner's overlay)"),
    (r"^gameoverlayrenderer(64)?\.dll$|^steamoverlayvulkanlayer", "overlay", "the Steam overlay"),
    (r"fossilize", "overlay", "Steam's shader pre-caching"),
    (r"^discordhook(64)?\.dll$|^discord_overlay", "overlay", "the Discord overlay"),
    (r"^graphics-hook(64|32)?\.dll$|obs-vulkan|^we-obs", "capture", "OBS game capture"),
    (r"^renderdoc", "capture", "RenderDoc"),
    (r"^(evr|xsplit|bdcam|action_x64|mirillis)", "capture", "a screen recorder"),
    (r"^specialk|^skif", "overlay", "Special K"),
    (r"^(nvoglv64|nvoglv32|nvwgf2umx|nvwgf2um|nvd3dumx|nvgpucomp64|nvvkcompiler|nvlddmkm|nvapi64)", "driver",
     "the NVIDIA graphics driver"),
    (r"^(amdvlk64|amdxc64|atiumd|atio6axx|atidxx64|amdihk64|aticfx64)", "driver", "the AMD graphics driver"),
    (r"^(igvk64|igd10iumd64|igd12umd64|igxelpicd64|ig\d+icd64|igc64|intelocl)", "driver", "the Intel graphics driver"),
    (r"^vulkan-1\.dll$", "driver", "Vulkan's loader (usually a layer or the driver)"),
    (r"^pcsx2", "pcsx2", "PCSX2 itself"),
    (r"^(ntdll|kernelbase|kernel32|ucrtbase|msvcrt|msvcp|vcruntime|user32|win32u|combase|ole32|"
     r"d3d11|d3d12|dxgi|d3d12core|dxcore|gdi32|opengl32|apphelp|ac\w+)\.dll$", "system", "Windows"),
]

# Vulkan layers by name -> friendly label
_LAYER_LABELS = [
    (r"reshade", "ReShade"),
    (r"steam_overlay", "Steam overlay"),
    (r"steam_fossilize", "Steam shader pre-caching"),
    (r"renderdoc", "RenderDoc"),
    (r"rtss", "RivaTuner (MSI Afterburner overlay)"),
    (r"obs", "OBS game capture"),
    (r"nvidia|nv_optimus|nv_present", "NVIDIA layer"),
    (r"amd|amdvlk", "AMD layer"),
    (r"overwolf", "Overwolf overlay"),
    (r"bandicam", "Bandicam"),
    (r"epic", "Epic Games overlay"),
    (r"discord", "Discord overlay"),
]
# Layers that are part of the driver -- never suggested for turning off.
_DRIVER_LAYERS = re.compile(r"nvidia|nv_optimus|nv_present|amd_switchable|amdvlk|khronos_validation|mesa", re.I)

# Culprit (friendly name) -> the Vulkan layer that brings it in, if any.
_CULPRIT_LAYER = [("Steam overlay", "steam_overlay"), ("Steam's shader", "fossilize"), ("RivaTuner", "rtss"),
                  ("OBS", "obs"), ("RenderDoc", "renderdoc"), ("Discord", "discord"), ("Special K", "special")]

RENDERERS = {"-1": "Automatic", "14": "Vulkan", "15": "Direct3D 12", "3": "Direct3D 11", "12": "OpenGL",
             "13": "Software"}
VULKAN, D3D12, D3D11 = "14", "15", "3"


def classify(module: str) -> Tuple[str, str]:
    """(kind, friendly name) for a module file name or path."""
    name = os.path.basename(module or "").lower()
    for pat, kind, label in _MODULES:
        if re.search(pat, name):
            if kind == "reshade_addon":
                return kind, f"the ReShade add-on “{os.path.basename(module)}”"
            return kind, label
    return "unknown", os.path.basename(module) or "an unknown module"


# ---------------------------------------------------------------- crash reports
@dataclass
class CrashReport:
    path: str
    when: float
    code: str = ""
    address: int = 0
    module: str = ""                       # full path of the module it crashed in
    stack: List[str] = field(default_factory=list)   # module names from the stack, top first
    modules: List[str] = field(default_factory=list)  # every loaded module (paths)

    @property
    def label(self) -> str:
        return time.strftime("%b %d, %Y %H:%M", time.localtime(self.when))


_HEAD = re.compile(r"Exception (0x[0-9A-Fa-f]+) at 0x([0-9A-Fa-f]+)")
_MOD = re.compile(r"^(.+?):[^:()]+ \(([0-9A-Fa-f]{16})\), size: (\d+)")
_FRAME = re.compile(r"^[0-9A-Fa-f]{16} \(([^)]+)\):")


def crash_reports(data_dir: str, since: float = 0.0) -> List[str]:
    """PCSX2's crash reports in its data folder, newest first."""
    if not data_dir:
        return []
    out = [p for p in glob.glob(os.path.join(data_dir, "crash-*.txt")) if os.path.getmtime(p) >= since]
    return sorted(out, key=os.path.getmtime, reverse=True)


def parse_report(path: str) -> Optional[CrashReport]:
    try:
        text = open(path, encoding="utf-8", errors="ignore").read()
    except OSError:
        return None
    r = CrashReport(path=path, when=os.path.getmtime(path))
    m = _HEAD.search(text)
    if m:
        r.code, r.address = m.group(1), int(m.group(2), 16)
    for line in text.splitlines():
        mm = _MOD.match(line)
        if mm:
            mod, base, size = mm.group(1), int(mm.group(2), 16), int(mm.group(3))
            r.modules.append(mod)
            if r.address and base <= r.address < base + size:
                r.module = mod
            continue
        fm = _FRAME.match(line)
        if fm:
            r.stack.append(fm.group(1).strip())
    return r


@dataclass
class Fix:
    kind: str                 # skip_layer | renderer | disable_file | open_folder | update_driver
    label: str
    detail: str = ""
    value: str = ""           # layer name, renderer value, or file path
    recommended: bool = False


@dataclass
class Diagnosis:
    culprit_kind: str
    culprit: str
    title: str
    text: str
    fixes: List[Fix] = field(default_factory=list)


def _culprit(r: CrashReport) -> Tuple[str, str, str]:
    """(kind, friendly name, module path) of what crashed: the faulting module,
    or for a crash inside Windows, the first non-Windows module on the stack."""
    if r.module:
        kind, label = classify(r.module)
        if kind != "system":
            return kind, label, r.module
    by_name = {os.path.splitext(os.path.basename(m))[0].lower(): m for m in r.modules}
    for frame in r.stack:
        path = by_name.get(frame.lower(), frame)
        kind, label = classify(path if os.path.splitext(path)[1] else path + ".dll")
        if kind not in ("system", "unknown"):
            return kind, label, path
    if r.module:
        return "system", "Windows", r.module
    return "unknown", "something unknown", ""


# ---------------------------------------------------------------- what's hooked in
@dataclass
class Layer:
    name: str
    label: str
    json_path: str
    disable_env: Dict[str, str]
    driver: bool = False


@dataclass
class Hooks:
    layers: List[Layer] = field(default_factory=list)
    reshade_vulkan: bool = False       # ReShade's Vulkan layer is installed and on for PCSX2
    reshade_proxy: List[str] = field(default_factory=list)    # dxgi.dll etc. next to pcsx2
    addons: List[str] = field(default_factory=list)            # active ReShade add-ons
    addons_off: List[str] = field(default_factory=list)        # ones PCTX (or someone) turned off

    @property
    def reshade(self) -> bool:
        return self.reshade_vulkan or bool(self.reshade_proxy)

    def layer(self, pattern: str) -> Optional[Layer]:
        return next((l for l in self.layers if re.search(pattern, l.name, re.I)), None)


def _registry_layers() -> List[str]:
    try:
        import winreg
    except ImportError:
        return []
    out = []
    for root, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Khronos\Vulkan\ImplicitLayers"),
                      (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Khronos\Vulkan\ImplicitLayers")):
        try:
            with winreg.OpenKey(root, sub) as k:
                i = 0
                while True:
                    try:
                        name, value, _t = winreg.EnumValue(k, i)
                    except OSError:
                        break
                    i += 1
                    if value == 0 and name not in out:     # 0 = enabled
                        out.append(name)
        except OSError:
            continue
    return out


def read_layer(json_path: str) -> Optional[Layer]:
    try:
        with open(json_path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    layers = [d["layer"]] if isinstance(d.get("layer"), dict) else d.get("layers") or []
    if not layers or not isinstance(layers[0], dict):
        return None
    l = layers[0]
    name = l.get("name") or os.path.basename(json_path)
    label = next((lab for pat, lab in _LAYER_LABELS if re.search(pat, name, re.I)), name)
    env = l.get("disable_environment") or {}
    return Layer(name=name, label=label, json_path=json_path,
                 disable_env={str(k): str(v) for k, v in env.items()} if isinstance(env, dict) else {},
                 driver=bool(_DRIVER_LAYERS.search(name)))


def _reshade_apps(json_path: str) -> List[str]:
    ini = os.path.join(os.path.dirname(json_path), "ReShadeApps.ini")
    try:
        text = open(ini, encoding="utf-8-sig", errors="ignore").read()
    except OSError:
        return []
    m = re.search(r"^Apps=(.*)$", text, re.M)
    return [a.strip().lower() for a in (m.group(1).split(",") if m else []) if a.strip()]


def _is_reshade_dll(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            data = f.read(8 * 1024 * 1024)
    except OSError:
        return False
    return b"ReShade" in data or "ReShade".encode("utf-16-le") in data


def scan(exe: str, layer_jsons: Optional[List[str]] = None) -> Hooks:
    """What's hooked into PCSX2 on this PC (or into the PCSX2 at `exe`)."""
    h = Hooks()
    folder = os.path.dirname(exe) if exe else ""
    for path in (layer_jsons if layer_jsons is not None else _registry_layers()):
        l = read_layer(path)
        if not l or any(x.name == l.name for x in h.layers):
            continue
        if re.search("reshade", l.name, re.I):
            apps = _reshade_apps(path)
            # ReShade's installer lists the programs it's on for; no list = everything.
            if apps and exe and os.path.normcase(os.path.abspath(exe)).lower() not in \
                    {os.path.normcase(os.path.abspath(a)).lower() for a in apps}:
                continue
            h.reshade_vulkan = True
        h.layers.append(l)
    if folder and os.path.isdir(folder):
        for proxy in ("dxgi.dll", "d3d11.dll", "d3d12.dll", "opengl32.dll", "d3d9.dll", "ReShade64.dll"):
            p = os.path.join(folder, proxy)
            if os.path.isfile(p) and _is_reshade_dll(p):
                h.reshade_proxy.append(p)
        for pat in ("*.addon64", "*.addon"):
            h.addons += sorted(glob.glob(os.path.join(folder, pat)))
        for pat in ("*.addon64.off", "*.addon.off"):
            h.addons_off += sorted(glob.glob(os.path.join(folder, pat)))
    return h


# ---------------------------------------------------------------- the diagnosis
def diagnose(r: CrashReport, hooks: Hooks, renderer: str = "", skipped=()) -> Diagnosis:
    """Plain-words explanation and the fixes worth offering, best first.
    `renderer` is the value PCSX2 uses for this game (per-game, else global)."""
    kind, label, path = _culprit(r)
    rname = RENDERERS.get(renderer, "")
    other = D3D12 if renderer in (VULKAN, "-1", "") else VULKAN
    fixes: List[Fix] = []
    reshade = hooks.layer("reshade")

    if kind == "reshade_addon":
        title = "A ReShade add-on crashed PCSX2"
        text = (f"PCSX2 crashed inside {label}. ReShade loads every add-on in PCSX2's folder when PCSX2 starts, "
                "and this one doesn't get along with it.")
        # Act only on the add-on in the PCSX2 folder PCTX uses now, never on the
        # path in the report (PCSX2 may have moved since).
        name = os.path.basename(path).lower()
        here = next((a for a in hooks.addons if os.path.basename(a).lower() == name), None)
        if here:
            fixes.append(Fix("disable_file", f"Turn off {os.path.basename(here)}",
                             "Renames the file so ReShade skips it. Your other add-ons and shaders keep working, "
                             "and you can turn it back on here.", here, recommended=True))
        elif any(os.path.basename(a).lower().startswith(name + ".off") for a in hooks.addons_off):
            text += " It's turned off now, so this crash shouldn't happen again."
        if reshade and renderer in (VULKAN, "-1", ""):
            fixes.append(Fix("skip_layer", "Start this game without ReShade",
                             "PCTX starts PCSX2 with ReShade switched off. Nothing is changed or deleted.",
                             reshade.name))
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game",
                         f"ReShade is only set up for Vulkan on this PC, so it doesn't load with {RENDERERS[other]}."
                         if hooks.reshade_vulkan and other != VULKAN else "", other))
    elif kind == "reshade":
        title = "ReShade crashed PCSX2"
        text = "PCSX2 crashed inside ReShade, which adds graphics effects on top of games."
        if reshade:
            fixes.append(Fix("skip_layer", "Start this game without ReShade",
                             "PCTX starts PCSX2 with ReShade switched off. Nothing is changed or deleted.",
                             reshade.name, recommended=True))
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game", "", other,
                         recommended=not reshade))
    elif kind in ("overlay", "capture"):
        title = f"{label[0].upper() + label[1:]} crashed PCSX2"
        text = (f"PCSX2 crashed inside {label}. Overlays and recorders hook into every game's graphics, "
                "and this one tripped over PCSX2's.")
        pat = next((lp for key, lp in _CULPRIT_LAYER if key in label), None)
        layer = next((l for l in hooks.layers if pat and re.search(pat, l.name, re.I) and l.disable_env), None)
        if layer and renderer in (VULKAN, "-1", ""):
            fixes.append(Fix("skip_layer", f"Start this game without the {layer.label}",
                             "Only for PCSX2, only when PCTX starts it. Nothing is changed or deleted.",
                             layer.name, recommended=True))
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game",
                         "Some overlays only break with one graphics API.", other, recommended=not layer))
        if "NVIDIA" in label:
            text += " Turning off NVIDIA's in-game overlay (NVIDIA app > Settings > Features) stops it for good."
    elif kind == "driver":
        title = "The graphics driver crashed"
        text = (f"PCSX2 crashed inside {label}" + (f" while using {rname}" if rname else "") +
                ". Switching the graphics API usually gets around it; an up-to-date driver often fixes it.")
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game", "", other, recommended=True))
        fixes.append(Fix("update_driver", "Update the graphics driver", "", ""))
        for l in hooks.layers:
            if not l.driver and l.disable_env and renderer in (VULKAN, "-1", ""):
                fixes.append(Fix("skip_layer", f"Start this game without the {l.label}",
                                 "Programs that hook into Vulkan can upset the driver too.", l.name))
    elif kind == "pcsx2":
        title = "PCSX2 crashed"
        text = ("The crash happened in PCSX2 itself. That usually means a setting this game doesn't like, "
                "or a bug in this PCSX2 version.")
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game", "", other, recommended=True))
        fixes.append(Fix("reset_game", "Go back to PCSX2's global settings for this game",
                         "Removes this game's own graphics and emulation overrides.", ""))
    else:
        title = "PCSX2 crashed"
        text = f"PCSX2 crashed inside {label}."
        fixes.append(Fix("renderer", f"Use {RENDERERS[other]} for this game", "", other, recommended=True))

    # Things hooked into Vulkan are the usual suspects even when the report blames Windows.
    if kind in ("system", "unknown") and renderer in (VULKAN, "-1", ""):
        for l in hooks.layers:
            if not l.driver and l.disable_env:
                fixes.append(Fix("skip_layer", f"Start this game without the {l.label}", "", l.name))
    # What's already done isn't offered again.
    on_vulkan = renderer in (VULKAN, "-1", "")
    done = []
    for f in list(fixes):
        if f.kind == "skip_layer" and f.value in skipped:
            fixes.remove(f)
            l = next((x for x in hooks.layers if x.name == f.value), None)
            done.append(f"PCTX already starts this game without the {l.label if l else f.value}.")
        elif f.kind == "renderer" and kind in ("reshade_addon", "reshade", "overlay", "capture") and not on_vulkan:
            # The hooks above load through Vulkan: going back to it would bring the crash back.
            fixes.remove(f)
            done.append(f"This game now uses {RENDERERS.get(renderer, 'another graphics API')}, which "
                        + ("ReShade isn't set up for here." if "ReShade" in title else "avoids it."))
    if done:
        text += "\n\n" + " ".join(done)
        for f in fixes:
            f.recommended = False
    fixes.append(Fix("open_folder", "Show the crash report", "", r.path))
    return Diagnosis(kind, label, title, text, fixes)


# ---------------------------------------------------------------- doing the fixes
def disable_file(path: str) -> str:
    """Rename an add-on so ReShade skips it. Returns the new path."""
    dst = path + ".off"
    n = 1
    while os.path.exists(dst):
        n += 1
        dst = f"{path}.off{n}"
    os.replace(path, dst)
    return dst


def enable_file(path: str) -> str:
    """Undo disable_file."""
    dst = re.sub(r"\.off\d*$", "", path)
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.replace(path, dst)
    return dst


def launch_env(layer_names: List[str], hooks: Hooks, base: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    """Environment for PCSX2 with those Vulkan layers switched off."""
    env = dict(os.environ if base is None else base)
    for l in hooks.layers:
        if l.name in layer_names:
            env.update(l.disable_env)
    return env
