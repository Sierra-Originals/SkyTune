"""Tuning profiles for every Windows game: the same read, review and apply flow SkyTune uses for MSFS.

A game profile is a plain list of driver and in-game settings that were chosen in advance.
SkyTune reads the game's current values from its NVIDIA driver profile, shows exactly what
would change and only writes after the review is confirmed. Nothing here touches game files.
"""
import datetime
import json
import os
from pathlib import Path
from uuid import uuid4

from trimline_nvidia import SETTINGS as DRIVER_SETTINGS, label as driver_label, choices as driver_choices, \
    targets as driver_targets

# Game settings that do not live in a driver profile. They are recorded with each test so a
# profile is a complete description of how a game was tuned, and checked against the test.
INGAME_FIELDS = {
    "resolution": ("Resolution", "2560x1440"),
    "upscaler": ("Upscaler", "DLSS Quality / FSR Quality / TAA"),
    "framegen": ("Frame generation", "Off / 2x / 3x / 4x"),
    "vsync": ("In-game V-Sync", "Off / On"),
    "preset": ("Graphics preset", "Low / Medium / High / Ultra / Custom"),
    "notes": ("Extra settings", "Shadow quality, ray tracing, texture quality…"),
}

# Driver controls each preset changes. Values are the keys used by trimline_nvidia.SETTINGS.
PRESETS = {
    "competitive": {
        "name": "Competitive · lowest input lag",
        "summary": "Lowest latency for shooters and racing: maximum GPU clocks, driver V-Sync off, texture filtering trimmed for frames.",
        "driver": {"power": "maximum", "vsync": "off", "texture_quality": "high_performance",
                   "trilinear": "on", "aniso_samples": "on", "refresh_rate": "highest"},
    },
    "balanced": {
        "name": "Balanced · smooth and sharp",
        "summary": "A safe everyday profile: maximum clocks, driver V-Sync off, quality texture filtering and a 60 FPS driver cap to steady frame times.",
        "driver": {"power": "maximum", "vsync": "off", "texture_quality": "quality", "fps": "60"},
    },
    "cinematic": {
        "name": "Cinematic · best image",
        "summary": "For screenshots and story games: highest texture filtering quality, driver V-Sync on and no driver frame cap.",
        "driver": {"power": "normal", "vsync": "on", "texture_quality": "high_quality", "fps": "off",
                   "refresh_rate": "highest"},
    },
    "laptop": {
        "name": "Laptop · cool and quiet",
        "summary": "Leaves power management to the driver and caps background frames so the GPU stays cooler while alt-tabbed.",
        "driver": {"power": "normal", "vsync": "application", "texture_quality": "quality",
                   "background_fps": "30"},
    },
    "streaming": {
        "name": "Streaming · steady capture",
        "summary": "Keeps the GPU from throttling during capture: maximum clocks, driver V-Sync off and a 60 FPS cap so OBS sees even frames.",
        "driver": {"power": "maximum", "vsync": "off", "texture_quality": "quality", "fps": "60",
                   "background_fps": "30"},
    },
}


def preset_list():
    return [{"id": key, "name": value["name"], "summary": value["summary"],
             "settings": [DRIVER_SETTINGS[item][1] for item in value["driver"]]}
            for key, value in PRESETS.items()]


def driver_choices_for_profile():
    """Driver controls offered when editing a custom game profile."""
    return [{"id": key, "label": title, "choices": driver_choices(key), "help": TIPS.get(key, "")}
            for key, (_identifier, title, _values) in DRIVER_SETTINGS.items()]


TIPS = {
    "power": "Maximum performance may increase power use and temperature. Compare it in the same scene.",
    "vsync": "Controls driver synchronisation for this profile. Check it alongside the game's own V-Sync.",
    "fps": "A driver cap limits output. Choose Off or a value from 1 to 1000 FPS.",
    "background_fps": "Limits the game while it is in the background. Alt-tabbing during a recording can affect results.",
    "texture_quality": "Quality favours filtering detail. Performance levels allow filtering shortcuts.",
    "trilinear": "Allows a filtering optimisation that can trade some texture blending for performance.",
    "aniso_samples": "Allows fewer anisotropic samples in eligible rendering paths.",
    "negative_lod": "Clamp can reduce texture shimmering where the game honours this driver preference.",
    "refresh_rate": "Requests the highest available refresh rate in eligible display modes.",
}


def clean_ingame(values):
    if not isinstance(values, dict):
        raise ValueError("Choose the game settings for this profile.")
    result = {}
    for key, (_label, _hint) in INGAME_FIELDS.items():
        raw = values.get(key, "")
        if not isinstance(raw, str) or len(raw) > 120 or any(ord(c) < 32 and c not in "\n\t" for c in raw):
            raise ValueError("Enter game settings of up to 120 characters.")
        raw = raw.strip()
        if raw:
            result[key] = raw
    return result


def plan_game(profile, snapshot):
    """Work out which driver settings a game profile would change, using the live profile snapshot."""
    wanted = profile.get("driver") if isinstance(profile.get("driver"), dict) else {}
    if set(wanted) - DRIVER_SETTINGS.keys():
        raise ValueError("This profile uses a driver control SkyTune does not offer.")
    choices = {key: choice for key, choice in wanted.items() if choice != "keep"}
    skipped = []
    if profile.get("preset") and profile.get("preset") != "custom":
        for key in list(choices):
            if snapshot["settings"].get(key) is None:
                skipped.append(DRIVER_SETTINGS[key][1])
                choices.pop(key)
    proposed = driver_targets(choices, snapshot)
    return proposed, skipped


def change_rows(proposed, snapshot):
    return [{"key": key, "label": DRIVER_SETTINGS[key][1],
             "before": driver_label(key, snapshot["settings"].get(key)),
             "after": "Use global / driver default" if target.get("inherit") else driver_label(key, target)}
            for key, target in proposed.items()]


def store_dir(base):
    return Path(base) / "game-profiles"


def list_profiles(base):
    folder = store_dir(base)
    rows = []
    for file in sorted(folder.glob("*.json")):
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows.append({"id": data.get("id", ""), "name": data.get("name", ""), "game": data.get("game", ""),
                     "preset": data.get("preset", ""), "note": data.get("note", ""),
                     "driver": data.get("driver", {}), "ingame": data.get("ingame", {}),
                     "created": data.get("created", "")})
    return rows


def save_profile(base, profile):
    folder = store_dir(base)
    folder.mkdir(parents=True, exist_ok=True)
    name = str(profile.get("name", "")).strip()
    if not name or len(name) > 80:
        raise ValueError("Give the profile a name of up to 80 characters.")
    game = str(profile.get("game", "")).strip()
    if not game or len(game) > 80:
        raise ValueError("Choose the game this profile is for.")
    driver = profile.get("driver") if isinstance(profile.get("driver"), dict) else {}
    if set(driver) - DRIVER_SETTINGS.keys():
        raise ValueError("This profile uses a driver control SkyTune does not offer.")
    for key, choice in driver.items():
        if not isinstance(choice, str) or len(choice) > 40:
            raise ValueError("Choose a driver setting from the list.")
    record = {"id": profile.get("id") or uuid4().hex, "name": name, "game": game,
              "preset": str(profile.get("preset", ""))[:40], "note": str(profile.get("note", ""))[:400],
              "driver": dict(driver), "ingame": clean_ingame(profile.get("ingame", {})),
              "created": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")}
    file = folder / (record["id"] + ".json")
    temporary = file.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2), encoding="utf-8")
    os.replace(temporary, file)
    return record


def delete_profile(base, profile_id):
    file = store_dir(base) / (str(profile_id) + ".json")
    if not file.is_file():
        raise ValueError("Choose a saved game profile.")
    file.unlink()
    return True

DISPLAY_KEYS = ("resolution", "upscaler", "framegen", "vsync", "preset")


def display_advice(hardware, ingame, description=None):
    """Plain checks of the in-game settings recorded with a profile, against this PC.

    description is the display control list from trimline_display.describe(), or None.
    Returns notes; it never changes anything.
    """
    notes = []
    gpu = (hardware or {}).get("gpu") or ""
    vram = (hardware or {}).get("vram_gb") or 0
    dlss, framegen, _message = __import__("msfs_tweaker").dlss_support(gpu)
    upscaler = str(ingame.get("upscaler", ""))
    if upscaler and dlss is False and "DLSS" in upscaler.upper():
        notes.append("This profile lists DLSS, but " + (gpu or "this graphics card") + " does not support it. Use TAA or FSR instead.")
    if upscaler and dlss is True and "FSR" in upscaler.upper():
        notes.append("An NVIDIA RTX card is installed; DLSS is available for this game as well as FSR.")
    mode = str(ingame.get("framegen", ""))
    if mode and mode.lower() not in ("off", "none", "") and framegen is False and "DLSS" in mode.upper():
        notes.append("NVIDIA DLSS frame generation needs an RTX 40 or 50 card. Choose AMD FSR frame generation or Off.")
    resolution = str(ingame.get("resolution", ""))
    if vram and vram <= 8 and resolution:
        notes.append("With " + ("%.0f GB" % vram) + " of video memory, keep textures at High or lower when playing at " + resolution + ".")
    if description:
        current_aa = None
        for row in description.get("controls", []):
            if row.get("path") == "Video/AntiAliasing":
                current_aa = row.get("current")
        if current_aa and upscaler and current_aa.upper() not in upscaler.upper() and upscaler.upper() not in current_aa.upper():
            notes.append("MSFS is set to " + str(current_aa) + " but this profile records " + upscaler + ". Match them in the game's own graphics menu.")
        if not description.get("dlss", False) and upscaler.upper().startswith("DLSS"):
            notes.append("Windows GPU scheduling and a current NVIDIA driver are needed for DLSS in MSFS.")
    return notes


def game_display_advice(hardware, ingame, hags=None):
    """Checks for games without a MSFS-style settings file."""
    notes = display_advice(hardware, ingame)
    if str(ingame.get("framegen", "")).lower() not in ("off", "none", "") and hags is False:
        notes.append("Windows GPU scheduling (HAGS) is off, so NVIDIA DLSS frame generation will be unavailable until it is enabled.")
    return notes
