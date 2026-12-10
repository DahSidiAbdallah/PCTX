"""Controller setup for PCSX2: what controller 1 is bound to, and a ready-made
profile for a standard gamepad that games can be pointed at.

PCSX2 2.x keeps bindings in PCSX2.ini [Pad1] ("Cross = SDL-0/FaceSouth") and
in controller profiles, inputprofiles/<name>.ini, that a game picks with
[EmuCore] InputProfileName in its settings file. Binding names are from
pcsx2/SIO/Pad/PadDualshock2.cpp and SDL names from
pcsx2/Input/SDLInputSource.cpp (GetGenericBindingMapping). Nothing here
changes the user's own PCSX2.ini bindings."""
from __future__ import annotations

import os
import re
from typing import Dict, List

import enhancements

PROFILE_NAME = "Gamepad (PCTX)"

# The DualShock 2 mapped the way PCSX2's own "Automatic mapping" maps an SDL
# gamepad; works for Xbox, PlayStation and most USB pads.
_SDL_DS2 = [
    ("Up", "DPadUp"), ("Right", "DPadRight"), ("Down", "DPadDown"), ("Left", "DPadLeft"),
    ("Triangle", "FaceNorth"), ("Circle", "FaceEast"), ("Cross", "FaceSouth"), ("Square", "FaceWest"),
    ("Select", "Back"), ("Start", "Start"), ("L1", "LeftShoulder"), ("L2", "+LeftTrigger"),
    ("R1", "RightShoulder"), ("R2", "+RightTrigger"), ("L3", "LeftStick"), ("R3", "RightStick"),
    ("Analog", "Guide"), ("LUp", "-LeftY"), ("LRight", "+LeftX"), ("LDown", "+LeftY"), ("LLeft", "-LeftX"),
    ("RUp", "-RightY"), ("RRight", "+RightX"), ("RDown", "+RightY"), ("RLeft", "-RightX"),
    ("LargeMotor", "LargeMotor"), ("SmallMotor", "SmallMotor"),
]


def profile_text(index: int = 0) -> str:
    pad = "\n".join(f"{k} = SDL-{index}/{v}" for k, v in _SDL_DS2)
    return ("[InputSources]\nKeyboard = true\nMouse = true\nSDL = true\nXInput = false\nDInput = false\n\n"
            "[Pad]\nMultitapPort1 = false\nMultitapPort2 = false\n\n"
            "[Pad1]\nType = DualShock2\n" + pad + "\nAxisScale = 1.33\nLargeMotorScale = 1\nSmallMotorScale = 1\n"
            "Deadzone = 0\nButtonDeadzone = 0\nPressureModifier = 0.5\n\n[Pad2]\nType = None\n")


def profile_path(data_dir: str, name: str = PROFILE_NAME) -> str:
    return os.path.join(data_dir, "inputprofiles", f"{name}.ini")


def make_profile(data_dir: str, name: str = PROFILE_NAME) -> str:
    """Write the standard gamepad profile (replacing an older PCTX one). Returns its name."""
    path = profile_path(data_dir, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".pctx-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(profile_text())
    os.replace(tmp, path)
    return name


def _sources(bindings: Dict[str, str]) -> List[str]:
    kinds = set()
    for v in bindings.values():
        dev = v.split("/", 1)[0].split("-", 1)[0] if "/" in v else ""
        if dev:
            kinds.add({"Pointer": "Mouse"}.get(dev, dev))
    return sorted(kinds)


def pad1_sources(ini_or_profile: str) -> List[str]:
    """Kinds of input controller 1 is bound to: 'Keyboard', 'Mouse', 'SDL', 'XInput', 'DInput'."""
    vals = enhancements.read_values(ini_or_profile, "Pad1")
    binds = {k: v for k, v in vals.items() if k in dict(_SDL_DS2)}
    return _sources(binds)


def gamepad_profiles(data_dir: str) -> List[str]:
    """Controller profiles whose controller 1 uses a gamepad."""
    out = []
    for name in enhancements.input_profiles(data_dir):
        if {"SDL", "XInput", "DInput"} & set(pad1_sources(profile_path(data_dir, name))):
            out.append(name)
    return out


def advice(data_dir: str, ini: str, connected: bool) -> dict:
    """{'global': [...sources], 'profiles': [...gamepad profiles], 'suggest': name or '', 'text': str}"""
    glob = pad1_sources(ini) if ini and os.path.isfile(ini) else []
    pads = gamepad_profiles(data_dir) if data_dir else []
    uses_pad = bool({"SDL", "XInput", "DInput"} & set(glob))
    if uses_pad:
        return {"global": glob, "profiles": pads, "suggest": "",
                "text": "PCSX2 already uses a gamepad for controller 1, so games don't need their own profile."}
    named = sorted(pads, key=lambda n: 0 if re.search(r"xbox|dual ?shock|dual ?sense|controller|gamepad|pad", n, re.I) else 1)
    suggest = PROFILE_NAME if PROFILE_NAME in pads else (named[0] if named else PROFILE_NAME)
    if connected:
        text = (f"A controller is plugged in, but PCSX2's controller 1 uses {', '.join(glob) or 'nothing'}. "
                f"Point games at the “{suggest}” profile to play with it"
                + ("" if suggest in pads else " (PCTX creates it)") + ".")
    else:
        text = ("PCSX2's controller 1 uses " + (", ".join(glob) or "nothing") + ". Plug in a controller and "
                f"choose the “{suggest}” profile to use it.")
    return {"global": glob, "profiles": pads, "suggest": suggest, "text": text}
