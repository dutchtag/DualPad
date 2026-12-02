"""Profiles and app settings, stored as JSON in %APPDATA%\\DualPad."""

import copy
import json
import os
import re
import string
from .i18n import N_, t

APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DualPad")
PROFILE_DIR = os.path.join(APP_DIR, "profiles")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
DEFAULT_NAME = N_("Standaard")


def visible_data_dir():
    """Where Explorer can actually see APP_DIR.

    Python from the Microsoft Store silently redirects writes under %APPDATA% to its private
    package folder. Python itself still sees APP_DIR, but Explorer must be pointed at the copy."""
    import sys
    base = os.path.basename(os.path.normpath(sys.prefix))
    if "WindowsApps" in sys.prefix and base.startswith("PythonSoftwareFoundation."):
        parts = base.split("_")
        family = f"{parts[0]}_{parts[-1]}"
        local = os.environ.get("LOCALAPPDATA", "")
        rel = os.path.relpath(APP_DIR, os.environ.get("APPDATA", APP_DIR))
        candidate = os.path.join(local, "Packages", family, "LocalCache", "Roaming", rel)
        if os.path.isdir(candidate):
            return candidate
    return APP_DIR

# ------------------------------------------------------------------ mapping targets

PAD_TARGETS = [
    "A", "B", "X", "Y", "LB", "RB", "LT", "RT", "BACK", "START", "GUIDE", "LS", "RS",
    "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "TOUCHPAD",
]
MOUSE_TARGETS = ["MOUSE_LEFT", "MOUSE_RIGHT", "MOUSE_MIDDLE", "MOUSE_BACK", "MOUSE_FORWARD",
                 "WHEEL_UP", "WHEEL_DOWN"]
_KEYS = (list(string.ascii_uppercase) + [str(i) for i in range(10)] + [f"F{i}" for i in range(1, 13)] +
         ["SPACE", "ENTER", "ESC", "TAB", "BACKSPACE", "SHIFT", "CTRL", "ALT", "CAPSLOCK",
          "UP", "DOWN", "LEFT", "RIGHT", "HOME", "END", "PAGEUP", "PAGEDOWN", "INSERT", "DELETE",
          "PRINTSCREEN", "WIN", "VOLUME_UP", "VOLUME_DOWN", "MUTE", "PLAY_PAUSE"])
KEY_TARGETS = ["KEY_" + k for k in _KEYS]
ACTION_LABELS = {
    "ACTION_PROFILE_NEXT": N_("Volgend profiel"),
    "ACTION_PROFILE_PREV": N_("Vorig profiel"),
    "ACTION_TOGGLE_GYRO": N_("Gyro aan/uit"),
    "ACTION_TOGGLE_TOUCHPAD": N_("Touchpad-muis aan/uit"),
    "ACTION_TOGGLE_HAPTICS": N_("Geluid naar haptiek aan/uit"),
    "ACTION_TOGGLE_VPAD": N_("Virtuele controller verbinden/verbreken"),
    "ACTION_SCREENSHOT": N_("Schermafbeelding (Win+Shift+S)"),
    "ACTION_GAMEBAR": N_("Xbox Game Bar (Win+G)"),
    "ACTION_ALT_TAB": N_("Wisselen van venster (Alt+Tab)"),
    "ACTION_TASKVIEW": N_("Taakweergave (Win+Tab)"),
    "ACTION_DESKTOP": N_("Bureaublad tonen (Win+D)"),
    "ACTION_CONTROLLER_OFF": N_("Controller uitzetten (Bluetooth)"),
}
ACTION_TARGETS = list(ACTION_LABELS)
ALL_TARGETS = ["none"] + PAD_TARGETS + MOUSE_TARGETS + KEY_TARGETS + ACTION_TARGETS

_PAD_LABELS = {
    "A": "A  (✕)", "B": "B  (○)", "X": "X  (□)", "Y": "Y  (△)",
    "LB": "LB  (L1)", "RB": "RB  (R1)", "LT": N_("LT  (L2 volledig)"), "RT": N_("RT  (R2 volledig)"),
    "BACK": N_("Back  (Create)"), "START": N_("Start  (Options)"), "GUIDE": N_("Guide  (PS)"),
    "LS": N_("Linker stick in"), "RS": N_("Rechter stick in"),
    "DPAD_UP": N_("Pijl omhoog"), "DPAD_DOWN": N_("Pijl omlaag"), "DPAD_LEFT": N_("Pijl links"),
    "DPAD_RIGHT": N_("Pijl rechts"), "TOUCHPAD": N_("Touchpad (alleen DS4)"),
}
_MOUSE_LABELS = {
    "MOUSE_LEFT": N_("Linkermuisknop"), "MOUSE_RIGHT": N_("Rechtermuisknop"), "MOUSE_MIDDLE": N_("Middelste muisknop"),
    "MOUSE_BACK": N_("Muis terug"), "MOUSE_FORWARD": N_("Muis vooruit"),
    "WHEEL_UP": N_("Scrollen omhoog"), "WHEEL_DOWN": N_("Scrollen omlaag"),
}
_KEY_NAMES = {"SPACE": N_("Spatie"), "ESC": N_("Esc"), "BACKSPACE": N_("Backspace"), "CAPSLOCK": N_("Caps Lock"),
              "UP": N_("Pijl ↑"), "DOWN": N_("Pijl ↓"), "LEFT": N_("Pijl ←"), "RIGHT": N_("Pijl →"),
              "PAGEUP": N_("Page Up"), "PAGEDOWN": N_("Page Down"), "PRINTSCREEN": N_("Print Screen"),
              "WIN": N_("Windows-toets"), "VOLUME_UP": N_("Volume +"), "VOLUME_DOWN": N_("Volume −"),
              "MUTE": N_("Geluid uit"), "PLAY_PAUSE": N_("Afspelen/pauze")}


def target_label(target):
    """Translated, human-readable name of a mapping target."""
    if target == "none":
        return t("Niets")
    for table in (_PAD_LABELS, _MOUSE_LABELS, ACTION_LABELS):
        if target in table:
            return t(table[target])
    if target.startswith("KEY_"):
        k = target[4:]
        name = t(_KEY_NAMES[k]) if k in _KEY_NAMES else (k.title() if len(k) > 1 else k)
        return t("Toets {key}", key=name)
    return target


def target_group(target):
    """Group key (Dutch, untranslated: used in comparisons). Translate with t() to show it."""
    if target in PAD_TARGETS:
        return "Controller"
    if target in MOUSE_TARGETS:
        return "Muis"
    if target in KEY_TARGETS:
        return "Toetsenbord"
    if target in ACTION_TARGETS:
        return "Speciaal"
    return ""


# Target label as the *output* controller shows it (what the game displays)
_DS4_TARGET_LABELS = {"A": N_("Kruisje ✕"), "B": N_("Rondje ○"), "X": N_("Vierkantje □"), "Y": N_("Driehoekje △"),
                      "LB": "L1", "RB": "R1", "LT": N_("L2 (volledig)"), "RT": N_("R2 (volledig)"),
                      "BACK": N_("Share"), "START": N_("Options"), "GUIDE": N_("PS-knop"), "LS": "L3", "RS": "R3",
                      "TOUCHPAD": N_("Touchpad-klik")}
_XBOX_TARGET_LABELS = {"A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LB", "RB": "RB",
                       "LT": N_("LT (volledig)"), "RT": N_("RT (volledig)"), "BACK": N_("View"), "START": N_("Menu"),
                       "GUIDE": N_("Xbox-knop"), "LS": N_("LS (stick in)"), "RS": N_("RS (stick in)"),
                       "TOUCHPAD": N_("View (geen touchpad op Xbox)")}


def target_label_for(target, emulation):
    """Label of a target in the language of the controller games see."""
    if emulation == "ds4" and target in _DS4_TARGET_LABELS:
        return t(_DS4_TARGET_LABELS[target])
    if emulation == "xbox360" and target in _XBOX_TARGET_LABELS:
        return t(_XBOX_TARGET_LABELS[target])
    return target_label(target)


DEFAULT_MAPPING = {
    "cross": "A", "circle": "B", "square": "X", "triangle": "Y",
    "l1": "LB", "r1": "RB", "l2": "none", "r2": "none",
    "create": "BACK", "options": "START", "l3": "LS", "r3": "RS",
    "ps": "GUIDE", "touchpad": "TOUCHPAD", "mute": "none",
    "dpad_up": "DPAD_UP", "dpad_down": "DPAD_DOWN",
    "dpad_left": "DPAD_LEFT", "dpad_right": "DPAD_RIGHT",
}

STICK_DEFAULT = {"deadzone": 6, "outer": 2, "anti_deadzone": 0, "curve": "linear", "invert_y": False}
CURVES = {"linear": 1.0, "smooth": 1.5, "precise": 2.2, "fast": 0.7}
CURVE_LABELS = {"linear": N_("Lineair"), "smooth": N_("Soepel"), "precise": N_("Precies"), "fast": N_("Snel")}

DEFAULT_PROFILE = {
    "name": DEFAULT_NAME,
    "games": [],
    "emulation": "xbox360",              # xbox360 | ds4 | off
    "mapping": DEFAULT_MAPPING,
    "left_stick": STICK_DEFAULT,
    "right_stick": STICK_DEFAULT,
    "trigger_deadzone": 2,
    "trigger_max": 100,                  # % of travel that already counts as fully pressed
    "rumble_strength": 100,
    "led": [40, 110, 255],
    "led_mode": "static",               # static | battery | off
    "led_brightness": 0,
    "player_leds": 4,
    "charge_pulse": True,
    "low_battery_flash": True,
    "left_trigger": {"mode": "off"},
    "right_trigger": {"mode": "off"},
    "gyro": {
        "enabled": False,
        "output": "mouse",               # mouse | stick
        "activation": "hold",            # always | hold | toggle
        "button": "l2",
        "sens_x": 8.0,
        "sens_y": 8.0,
        "smoothing": 30,
        "invert_x": False,
        "invert_y": False,
        "stick_min": 15,                 # % output floor in stick mode (beats game deadzones)
    },
    "touchpad": {
        "mouse": False,
        "sensitivity": 1.0,
        "tap_click": True,
        "scroll": True,
    },
    "haptics": {
        "enabled": False,
        "mode": "auto",                  # auto | haptic | rumble
        "strength": 60,
        "focus": "bass",                 # bass | balanced
    },
}


def _merge(defaults, data):
    """Deep merge `data` onto `defaults`, keeping only known keys and default types."""
    out = copy.deepcopy(defaults)
    if not isinstance(data, dict):
        return out
    for k, dv in defaults.items():
        if k not in data:
            continue
        v = data[k]
        if isinstance(dv, dict) and k != "mapping" and not k.endswith("_trigger"):
            out[k] = _merge(dv, v)
        elif isinstance(dv, bool):
            out[k] = bool(v)
        elif isinstance(dv, (int, float)) and not isinstance(dv, bool):
            try:
                out[k] = type(dv)(v)
            except (TypeError, ValueError):
                pass
        else:
            out[k] = copy.deepcopy(v)
    return out


def normalize(p):
    p = p or {}
    out = _merge(DEFAULT_PROFILE, p)
    # profiles from version 1 kept stick settings flat
    for side in ("left", "right"):
        if f"{side}_deadzone" in p and f"{side}_stick" not in p:
            out[f"{side}_stick"]["deadzone"] = int(p[f"{side}_deadzone"])
        if f"invert_{side[0]}y" in p and f"{side}_stick" not in p:
            out[f"{side}_stick"]["invert_y"] = bool(p[f"invert_{side[0]}y"])
        if out[f"{side}_stick"]["curve"] not in CURVES:
            out[f"{side}_stick"]["curve"] = "linear"
    if p.get("battery_led") and "led_mode" not in p:
        out["led_mode"] = "battery"
    mapping = dict(DEFAULT_MAPPING)
    for k, v in (p.get("mapping") or {}).items():
        if k in DEFAULT_MAPPING and v in ALL_TARGETS:
            mapping[k] = v
    out["mapping"] = mapping
    for side in ("left_trigger", "right_trigger"):
        if not isinstance(out[side], dict):
            out[side] = {"mode": "off"}
    if out["emulation"] not in ("xbox360", "ds4", "off"):
        out["emulation"] = "xbox360"
    if out["led_mode"] not in ("static", "battery", "off"):
        out["led_mode"] = "static"
    out["led"] = [max(0, min(255, int(c))) for c in (list(out["led"]) + [0, 0, 0])[:3]]
    out["games"] = sorted({str(g).strip().lower() for g in out["games"] if str(g).strip()})
    out["name"] = str(out["name"]).strip() or DEFAULT_NAME
    return out


def display_name(name):
    """How a profile name is shown. The default profile is stored as 'Standaard' but shown translated."""
    return t(DEFAULT_NAME) if name == DEFAULT_NAME else name


def _safe_name(name):
    return re.sub(r"[^\w\- ]", "_", name).strip() or "profiel"


def profile_path(name):
    return os.path.join(PROFILE_DIR, _safe_name(name) + ".json")


def list_profiles():
    os.makedirs(PROFILE_DIR, exist_ok=True)
    profiles = []
    for fn in sorted(os.listdir(PROFILE_DIR), key=str.lower):
        if fn.lower().endswith(".json"):
            try:
                with open(os.path.join(PROFILE_DIR, fn), encoding="utf-8") as f:
                    profiles.append(normalize(json.load(f)))
            except (OSError, ValueError):
                pass
    if not any(p["name"] == DEFAULT_NAME for p in profiles):
        default = normalize({})
        save_profile(default)
        profiles.insert(0, default)
    profiles.sort(key=lambda p: (p["name"] != DEFAULT_NAME, p["name"].lower()))
    return profiles


def save_profile(p):
    os.makedirs(PROFILE_DIR, exist_ok=True)
    p = normalize(p)
    tmp = profile_path(p["name"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, indent=2, ensure_ascii=False)
    os.replace(tmp, profile_path(p["name"]))
    return p


def delete_profile(name):
    path = profile_path(name)
    if os.path.exists(path):
        os.remove(path)


def export_profile(p, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(normalize(p), f, indent=2, ensure_ascii=False)


def import_profile(path, existing_names):
    with open(path, encoding="utf-8") as f:
        p = normalize(json.load(f))
    base, n = p["name"], 2
    lower = {x.lower() for x in existing_names}
    while p["name"].lower() in lower:
        p["name"] = f"{base} ({n})"
        n += 1
    return save_profile(p)


DEFAULT_SETTINGS = {
    "profile": DEFAULT_NAME,
    "auto_switch": True,
    "notify_switch": True,
    "start_minimized": False,
    "close_to_tray": True,
    "tray_hint_shown": False,
    "vpad_mode": "games",          # always | games | manual: when the virtual controller is plugged in
    "vpad_linger": 60,             # seconds to stay connected after the game loses focus
    "xbox_input": True,            # read Xbox (XInput) controllers too
    "ps4_input": True,             # read DualShock 4 controllers too
    "notify_connect": True,
    "notify_battery": True,
    "idle_off_minutes": 0,         # Bluetooth: switch the controller off after inactivity (0 = never)
    "ds4_bt_poll_ms": 4,           # DualShock 4 over Bluetooth: report interval (4 ms = 250 Hz)
    "language": "",                # nl | en | tr; empty = follow Windows
}


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return _merge(DEFAULT_SETTINGS, json.load(f))
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULT_SETTINGS)


def save_settings(s):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)
