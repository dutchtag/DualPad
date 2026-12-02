<p align="center"><img src="assets/banner.png" alt="DualPad" width="820"></p>

<p align="center">
  <b>Use your PlayStation or Xbox controller on Windows: adaptive triggers, real haptics, gyro aiming,
  1000 Hz polling and full button remapping, in one clean app.</b><br>
  English · Nederlands · Türkçe
</p>

---

## Features

| | |
|---|---|
| **Works in every game** | Your controller shows up as an **Xbox 360** or **DualShock 4** controller (via ViGEmBus). By default it only connects **while a game is running**, so Steam doesn't see an extra controller the moment DualPad starts. |
| **Click-to-map buttons** | Click a button on the drawn DualSense / DualShock 4 / Xbox controller, then the button the game should get. Or map it to a key, mouse button or a special action (switch profile, screenshot, Game Bar, toggle gyro, …). |
| **Adaptive triggers** | Resistance, weapon click and vibration on L2/R2, with a live zone view and presets. |
| **Real haptics** | Turns game and music audio into haptic feedback on the DualSense voice coils (USB), or into rumble (Bluetooth). Game rumble is mixed in. |
| **Gyro aiming** | As mouse or right stick, on hold / toggle / always, with smoothing, auto drift correction and calibration. |
| **Touchpad as mouse** | Move, tap to click, two-finger right click and scrolling. |
| **1000 Hz polling** | Live polling rate measurement and a guided, verified setup of [hidusbf](https://github.com/LordOfMice/hidusbf) to raise USB polling to 500/1000 Hz. |
| **Profiles** | Per-game profiles that switch automatically when the game is in the foreground. Import/export. |
| **Solutions page** | A quick check that watches for common problems (missing driver, Steam taking over the touchpad, another controller tool running, …) with one-click fixes. |
| **Three languages** | English (default), Dutch and Turkish, switchable live in Settings. |

Supported controllers: **DualSense** (PS5), **DualSense Edge**, **DualShock 4** (PS4) over USB or Bluetooth,
and **Xbox** controllers (XInput).

<p align="center">
  <img src="docs/screenshots/overview.png" width="49%"> <img src="docs/screenshots/buttons.png" width="49%"><br>
  <img src="docs/screenshots/triggers.png" width="49%"> <img src="docs/screenshots/polling.png" width="49%">
</p>

## Download and install

1. Download **`DualPad.exe`** from the [latest release](../../releases/latest). No installation and no Python needed.
2. Start it. Windows SmartScreen may say *"Windows protected your PC"* because the app is new and not code-signed:
   click **More info → Run anyway**.
3. Go to **Settings → Drivers** and install **ViGEmBus** (needed for the virtual controller). DualPad downloads it from
   the official GitHub release, checks its SHA-256 and digital signature, and Windows asks for permission.
4. Optional: **HidHide** to hide the real controller from games (prevents double input).

Requirements: Windows 10 or 11 (64-bit).

DualPad stores its settings in `%APPDATA%\DualPad`. To remove it, delete `DualPad.exe` and that folder.

## Raising the polling rate (optional)

USB controllers report at 250 Hz by default. On the **Polling rate** page DualPad downloads hidusbf (driver signed by
Microsoft), checks it, and guides you through the setup. Its **Install service** button installs the driver and tests
that Windows loads it *before* the controller restarts, and **Undo everything** removes it again. This only works over
USB. Use it at your own risk: it changes a driver setting of your controller.

## Run from source

```powershell
git clone https://github.com/<you>/dualpad.git
cd dualpad
python -m pip install -r requirements.txt
pythonw DualPad.pyw
```

Tests: `python -m unittest discover -s tests` (69 tests: protocols, mapping, gyro, touchpad, profiles,
polling, translations, UI).

Build the `.exe` yourself:

```powershell
python -m pip install pyinstaller
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

This runs the tests, builds `dist\DualPad.exe` and a release zip. `DualPad.exe --selftest report.txt` checks that every
bundled part (controller access, virtual controller, audio, filters, Qt, translations) loads.

### Project layout

```
dualpad/core   controllers (DualSense, DualShock 4, Xbox), engine, gyro/touchpad, haptics, virtual pad, Windows
dualpad/ui     Qt interface: theme, widgets, drawn controllers, pages
packaging      PyInstaller spec and build script
tools          asset generator (logo, icon, banner)
tests          unit and UI tests
```

Translations live in `dualpad/core/i18n_*.py` as `(Dutch, English, Turkish)` tuples; a test fails if any text in
the code is missing a translation.

## Credits

- [ViGEmBus](https://github.com/nefarius/ViGEmBus) and [HidHide](https://github.com/nefarius/HidHide) by Nefarius
  (downloaded at runtime, not bundled)
- [hidusbf](https://github.com/LordOfMice/hidusbf) by SweetLow (downloaded at runtime, not bundled)
- Report layouts follow the Linux `hid-playstation` driver; adaptive trigger effects follow the community
  documentation by Nielk1.
- Bundled libraries are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Disclaimer

DualPad is an independent project and is not affiliated with, endorsed or sponsored by Sony Interactive
Entertainment or Microsoft. PlayStation, DualSense and DualShock are trademarks of Sony Interactive Entertainment Inc.
Xbox is a trademark of Microsoft Corporation.

## License

[MIT](LICENSE)
