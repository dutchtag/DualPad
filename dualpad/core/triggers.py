"""Adaptive trigger effects for the DualSense.

Each effect is 11 bytes: one mode byte followed by 10 parameter bytes.
The trigger travel is divided into 10 zones (0 = rest, 9 = fully pressed).
Based on the publicly documented effect layout used by the community
(Nielk1's TriggerEffectGenerator).
"""

EFFECT_LEN = 11

MODE_OFF = 0x05
MODE_FEEDBACK = 0x21
MODE_WEAPON = 0x25
MODE_VIBRATION = 0x26


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


def off():
    return bytes([MODE_OFF] + [0] * 10)


def feedback(position=0, strength=5):
    """Constant resistance from `position` (0-9) to the end, strength 1-8."""
    position = _clamp(position, 0, 9)
    strength = _clamp(strength, 0, 8)
    if strength == 0:
        return off()
    force = (strength - 1) & 0x07
    zones = 0
    forces = 0
    for i in range(position, 10):
        forces |= force << (3 * i)
        zones |= 1 << i
    return bytes([
        MODE_FEEDBACK,
        zones & 0xFF, (zones >> 8) & 0xFF,
        forces & 0xFF, (forces >> 8) & 0xFF, (forces >> 16) & 0xFF, (forces >> 24) & 0xFF,
        0, 0, 0, 0,
    ])


def weapon(start=4, end=7, strength=6):
    """A 'click' like a gun trigger: resistance between start (2-7) and end, then it gives way."""
    start = _clamp(start, 2, 7)
    end = _clamp(end, start + 1, 8)
    strength = _clamp(strength, 0, 8)
    if strength == 0:
        return off()
    zones = (1 << start) | (1 << end)
    return bytes([MODE_WEAPON, zones & 0xFF, (zones >> 8) & 0xFF, strength - 1] + [0] * 7)


def vibration(position=0, amplitude=5, frequency=30):
    """Trigger vibrates from `position` (0-9), amplitude 1-8, frequency in Hz (1-255)."""
    position = _clamp(position, 0, 9)
    amplitude = _clamp(amplitude, 0, 8)
    frequency = _clamp(frequency, 0, 255)
    if amplitude == 0 or frequency == 0:
        return off()
    amp = (amplitude - 1) & 0x07
    zones = 0
    amps = 0
    for i in range(position, 10):
        amps |= amp << (3 * i)
        zones |= 1 << i
    return bytes([
        MODE_VIBRATION,
        zones & 0xFF, (zones >> 8) & 0xFF,
        amps & 0xFF, (amps >> 8) & 0xFF, (amps >> 16) & 0xFF, (amps >> 24) & 0xFF,
        0, 0, frequency, 0,
    ])


# Name -> (builder, parameter spec) used by the GUI and profiles.
EFFECTS = {
    "off": (off, []),
    "feedback": (feedback, [("position", 0, 9, 0), ("strength", 1, 8, 5)]),
    "weapon": (weapon, [("start", 2, 7, 4), ("end", 3, 8, 7), ("strength", 1, 8, 6)]),
    "vibration": (vibration, [("position", 0, 9, 0), ("amplitude", 1, 8, 5), ("frequency", 1, 255, 30)]),
}

EFFECT_LABELS = {
    "off": "Uit",
    "feedback": "Weerstand",
    "weapon": "Wapen (klik)",
    "vibration": "Trillen",
}

PARAM_LABELS = {
    "position": "Begin (0-9)",
    "strength": "Kracht (1-8)",
    "start": "Begin (2-7)",
    "end": "Einde (3-8)",
    "amplitude": "Sterkte (1-8)",
    "frequency": "Frequentie (Hz)",
}


def build(spec):
    """Build effect bytes from a dict like {"mode": "weapon", "start": 4, ...}."""
    mode = (spec or {}).get("mode", "off")
    builder, params = EFFECTS.get(mode, EFFECTS["off"])
    kwargs = {name: spec.get(name, default) for name, _lo, _hi, default in params}
    return builder(**kwargs)
