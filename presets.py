"""Recommended per-game settings: "Best quality", "Balanced" and "Runs
smoothly", worked out from this PC's graphics card and what PCSX2's game
database says about the game. Qt-free; values are the ones in
enhancements.GRAPHICS_OPTIONS."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from hardware import TIER_HIGH, TIER_LOW, TIER_MID

QUALITY, BALANCED, SMOOTH = "quality", "balanced", "smooth"
PRESETS = [(QUALITY, "Best quality"), (BALANCED, "Balanced"), (SMOOTH, "Runs smoothly")]
PRESET_LABEL = dict(PRESETS)

# Internal resolution per graphics tier and preset.
_UPSCALE = {TIER_HIGH: {QUALITY: "4", BALANCED: "3", SMOOTH: "2"},
            TIER_MID: {QUALITY: "3", BALANCED: "2", SMOOTH: "2"},
            TIER_LOW: {QUALITY: "2", BALANCED: "1", SMOOTH: "1"}}
_ANISO = {QUALITY: "16", BALANCED: "8", SMOOTH: "0"}
_BLEND_DEFAULT = {QUALITY: 2, BALANCED: 1, SMOOTH: 1}


def recommend(preset: str, tier: str, gameindex: Optional[dict] = None,
              widescreen_on: bool = False) -> Tuple[Dict[str, Optional[str]], List[str]]:
    """(values, reasons). values: option key -> value, or None for "leave it to
    PCSX2". reasons: one plain sentence per decision worth explaining."""
    if preset not in PRESET_LABEL:
        preset = BALANCED
    if tier not in _UPSCALE:
        tier = TIER_MID
    raw = (gameindex or {}).get("raw") or {}
    hw = raw.get("gsHWFixes", {})
    speed = raw.get("speedHacks", {})
    reasons: List[str] = []
    v: Dict[str, Optional[str]] = {}

    up = _UPSCALE[tier][preset]
    # Games PCSX2 marks as having upscaling problems look best closer to native.
    if any(k in hw for k in ("nativeScaling", "nativePaletteDraw", "getSkipCount", "beforeDraw")) \
            and int(up) > 2 and preset != QUALITY:
        up = "2"
        reasons.append("Kept at 2x: PCSX2 notes rendering quirks in this game when it's upscaled a lot.")
    v["upscale_multiplier"] = up
    v["MaxAnisotropy"] = _ANISO[preset] if tier != TIER_LOW or preset == QUALITY else "0"
    v["texture_preloading"] = "2"
    v["Renderer"] = None            # PCSX2's automatic choice is right on nearly every PC

    blend = _BLEND_DEFAULT[preset] + (1 if tier == TIER_HIGH and preset == QUALITY else 0)
    rec_blend = hw.get("recommendedBlendingLevel")
    if rec_blend is not None:
        try:
            need = int(rec_blend)
            if need > blend:
                reasons.append(f"Blending accuracy raised to level {need}, which PCSX2 recommends for this game.")
            blend = max(blend, need)
        except ValueError:
            pass
    v["accurate_blending_unit"] = str(min(blend, 5))

    if speed.get("mtvu") == "0":
        v["vuThread"] = "false"
        reasons.append("Multi-threaded VU1 is off: this game doesn't work with it.")
    else:
        v["vuThread"] = "true" if preset != QUALITY or tier != TIER_HIGH else None

    v["AspectRatio"] = "16:9" if widescreen_on else None
    if widescreen_on:
        reasons.append("16:9 picture, to match the widescreen patch that's switched on.")
    v["VsyncEnable"] = None if preset == SMOOTH else "true" if preset == QUALITY else None
    v["OsdShowFPS"] = None

    compat = (gameindex or {}).get("compat") or 0
    if compat and compat <= 3:
        reasons.append("PCSX2 lists this game as not fully playable yet, so it may have problems whatever "
                       "the settings.")
    return v, reasons


def describe(values: Dict[str, Optional[str]], options: List[dict]) -> List[str]:
    """Human lines for a preset's values, e.g. 'Internal resolution: 3x (~1080p)'."""
    by_key = {o["key"]: o for o in options}
    out = []
    for k, val in values.items():
        o = by_key.get(k)
        if not o or val is None:
            continue
        label = next((c["label"] for c in o["choices"] if c["value"] == val), val)
        out.append(f"{o['label']}: {label}")
    return out
