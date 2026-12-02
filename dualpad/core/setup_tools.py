"""Checking and installing the drivers/tools DualPad relies on.

- ViGEmBus  (virtual Xbox controller driver)   - official GitHub release, signed by Nefarius
- HidHide   (hides the real controller)         - official GitHub release, signed by Nefarius
- hidusbf   (USB polling rate)                  - only opens the download page (manual install)
- Python packages hidapi + vgamepad             - installed with pip

Downloads are checked two ways before they run:
  1. SHA-256 must match the digest GitHub publishes for the release asset (when available)
  2. The Windows Authenticode signature must be valid and issued to Nefarius
The installer then runs with a normal Windows UAC prompt that the user approves.
"""

import ctypes
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
import webbrowser
from .i18n import N_, t

USER_AGENT = "DualPad-setup"
# Not under %TEMP%/%APPDATA%: Microsoft Store Python redirects writes there to a private folder,
# and the elevated installer (a separate process) would not find the file.
DOWNLOAD_DIR = os.path.join(os.path.expanduser("~"), "DualPad", "downloads")

COMPONENTS = {
    "vigembus": {
        "label": N_("ViGEmBus (virtuele Xbox-controller)"),
        "repo": "nefarius/ViGEmBus",
        "service": "ViGEmBus",
        "asset_hint": ("vigembus", ".exe"),
        "signer": "Nefarius",
    },
    "hidhide": {
        "label": N_("HidHide (echte controller verbergen voor games)"),
        "repo": "nefarius/HidHide",
        "service": "HidHide",
        "asset_hint": ("hidhide", ".exe"),
        "signer": "Nefarius",
    },
}

HIDUSBF_URL = "https://github.com/LordOfMice/hidusbf"
HIDHIDE_CLI_CANDIDATES = [
    r"C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe",
    r"C:\Program Files\Nefarius Software Solutions e.U\HidHide\x64\HidHideCLI.exe",
]
PIP_PACKAGES = ["hidapi", "vgamepad", "PySide6-Essentials", "PyAudioWPatch", "numpy", "scipy"]
_MODULES = {"hidapi": "hid", "vgamepad": "vgamepad", "PySide6-Essentials": "PySide6",
            "PyAudioWPatch": "pyaudiowpatch", "numpy": "numpy", "scipy": "scipy"}

NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# ---------------------------------------------------------------- checks

def python_packages_ok():
    return {pkg: importlib.util.find_spec(mod) is not None for pkg, mod in _MODULES.items()}


def service_installed(name):
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                       rf"SYSTEM\CurrentControlSet\Services\{name}"))
        return True
    except OSError:
        return False


def component_installed(key):
    return service_installed(COMPONENTS[key]["service"])


def hidusbf_installed():
    return service_installed("hidusbf")


def hidhide_cli():
    for p in HIDHIDE_CLI_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def real_executable():
    """Real image path of this process (the Store Python alias points elsewhere)."""
    try:
        k32 = ctypes.windll.kernel32
        buf = ctypes.create_unicode_buffer(32768)
        size = ctypes.c_ulong(len(buf))
        if k32.QueryFullProcessImageNameW(k32.GetCurrentProcess(), 0, buf, ctypes.byref(size)):
            return buf.value
    except Exception:
        pass
    return sys.executable


# ---------------------------------------------------------------- pip

def install_python_packages(log):
    cmd = [sys.executable, "-m", "pip", "install", "--upgrade"] + PIP_PACKAGES
    log(t("Uitvoeren: {cmd}", cmd=" ".join(cmd)))
    proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    for line in (proc.stdout + proc.stderr).splitlines()[-15:]:
        log("  " + line)
    if proc.returncode != 0:
        raise RuntimeError(t("pip install is mislukt (zie log)."))
    log(t("Python-pakketten geïnstalleerd. Start DualPad opnieuw om ze te laden."))


# ---------------------------------------------------------------- GitHub download

def latest_asset(repo, hint):
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                               "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    words, ext = hint
    candidates = [a for a in data.get("assets", [])
                  if a["name"].lower().endswith(ext) and words in a["name"].lower()]
    if not candidates:
        raise RuntimeError(t("Geen installatiebestand gevonden in de laatste release van {repo}.", repo=repo))
    # Prefer x64 builds when there is a choice
    candidates.sort(key=lambda a: ("x64" not in a["name"].lower(), len(a["name"])))
    a = candidates[0]
    digest = a.get("digest") or ""
    sha = digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else None
    return {"name": a["name"], "url": a["browser_download_url"], "sha256": sha,
            "size": a.get("size", 0), "tag": data.get("tag_name", "?")}


def download(asset, log):
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    dest = os.path.join(DOWNLOAD_DIR, os.path.basename(asset["name"]))
    log(t("Downloaden: {name} ({kb} KB, versie {tag})", name=asset['name'], kb=asset['size'] // 1024,
          tag=asset['tag']))
    req = urllib.request.Request(asset["url"], headers={"User-Agent": USER_AGENT})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            h.update(chunk)
            f.write(chunk)
    got = h.hexdigest()
    if asset["sha256"]:
        if got != asset["sha256"]:
            os.remove(dest)
            raise RuntimeError(t("SHA-256 klopt niet met GitHub. Bestand verwijderd, niet uitgevoerd."))
        log(t("SHA-256 gecontroleerd: klopt met GitHub."))
    else:
        log(t("GitHub gaf geen SHA-256 voor dit bestand (sha256: {sha}…). Handtekening wordt wel gecontroleerd.",
              sha=got[:16]))
    return dest


def check_signature(path, signer):
    ps = (f"$s = Get-AuthenticodeSignature -LiteralPath '{path}'; "
          "[pscustomobject]@{Status=[string]$s.Status; "
          "Subject=[string]$s.SignerCertificate.Subject} | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    info = json.loads(out or "{}")
    if info.get("Status") != "Valid" or signer.lower() not in (info.get("Subject") or "").lower():
        raise RuntimeError(t("Digitale handtekening niet in orde ({status}, {subject}). Niet uitgevoerd.",
                             status=info.get('Status'), subject=info.get('Subject')))
    return info["Subject"]


def run_elevated(path, args=None, wait=True):
    """Run with a UAC prompt. Returns the exit code (non-zero if the user said no)."""
    arg_part = ""
    if args:
        quoted = ",".join("'" + a.replace("'", "''") + "'" for a in args)
        arg_part = f" -ArgumentList {quoted}"
    ps = (f"try {{ $p = Start-Process -FilePath '{path}'{arg_part} -Verb RunAs "
          f"{'-Wait ' if wait else ''}-PassThru; "
          f"{'exit $p.ExitCode' if wait else 'exit 0'} }} catch {{ exit 1223 }}")
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                          creationflags=NO_WINDOW).returncode


def install_component(key, log):
    c = COMPONENTS[key]
    log("--- " + t(c['label']) + " ---")
    asset = latest_asset(c["repo"], c["asset_hint"])
    path = download(asset, log)
    subject = check_signature(path, c["signer"])
    log(t("Handtekening geldig: {signer}", signer=subject))
    log(t("Installatieprogramma starten. Klik op 'Ja' in de Windows-melding…"))
    code = run_elevated(path)
    if code == 1223:
        raise RuntimeError(t("Installatie geannuleerd (geen toestemming gegeven)."))
    if code not in (0, 3010):
        raise RuntimeError(t("Installatieprogramma stopte met code {code}.", code=code))
    if code == 3010 or not component_installed(key):
        log(t("Klaar. Start je pc opnieuw op om het af te ronden."))
    else:
        log(t("Klaar."))


# ---------------------------------------------------------------- HidHide configuration

def dualsense_instance_ids():
    ps = ("Get-PnpDevice -PresentOnly -Class HIDClass | "
          "Where-Object { $_.InstanceId -match "
          "'(VID_054C&PID_(0CE6|0DF2|05C4|09CC|0BA0))|(VID&0002054C_PID&(0CE6|0DF2|05C4|09CC|0BA0))' } | "
          "Select-Object -ExpandProperty InstanceId")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                         capture_output=True, text=True, creationflags=NO_WINDOW).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def _run_cli_elevated(cli_args_list, log):
    cli = hidhide_cli()
    if not cli:
        raise RuntimeError(t("HidHideCLI.exe niet gevonden. Installeer HidHide eerst."))
    lines = ["$ErrorActionPreference = 'Stop'"]
    for args in cli_args_list:
        quoted = " ".join("'" + a.replace("'", "''") + "'" for a in args)
        lines.append(f"& '{cli}' {quoted}")
    script = os.path.join(DOWNLOAD_DIR, "hidhide-config.ps1")
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write("\r\n".join(lines) + "\r\n")
    code = run_elevated("powershell.exe",
                        ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script])
    if code == 1223:
        raise RuntimeError(t("Geannuleerd (geen toestemming gegeven)."))
    if code != 0:
        raise RuntimeError(t("HidHideCLI stopte met code {code}.", code=code))


def hidhide_hide_controllers(log):
    ids = dualsense_instance_ids()
    if not ids:
        raise RuntimeError(t("Geen DualSense gevonden. Sluit de controller eerst aan."))
    exe = real_executable()
    folder = os.path.dirname(exe)
    # register both the console and the windowless Python so either way of starting works
    exes = [exe] + [os.path.join(folder, n) for n in
                    ("python.exe", "pythonw.exe", "python3.13.exe", "pythonw3.13.exe")
                    if os.path.join(folder, n).lower() != exe.lower()
                    and os.path.exists(os.path.join(folder, n))]
    cmds = []
    for e in exes:
        log(t("DualPad toegang geven: {path}", path=e))
        cmds.append(["--app-reg", e])
    for i in ids:
        log(t("Verbergen voor games: {device}", device=i))
        cmds.append(["--dev-hide", i])
    cmds.append(["--cloak-on"])
    _run_cli_elevated(cmds, log)
    log(t("Klaar. Games zien nu alleen de virtuele Xbox-controller. "
        "Koppel de controller even los en weer aan als hij nog dubbel verschijnt."))


def hidhide_unhide_controllers(log):
    ids = dualsense_instance_ids()
    cmds = [["--dev-unhide", i] for i in ids] + [["--cloak-off"]]
    _run_cli_elevated(cmds, log)
    log(t("Klaar. De echte controller is weer zichtbaar voor alle programma's."))


# ---------------------------------------------------------------- hidusbf

def open_hidusbf_page():
    webbrowser.open(HIDUSBF_URL)


HIDUSBF_GUIDE = (
    "hidusbf verhoogt de USB-pollingrate (bijv. 250 → 1000 Hz). Werkt alleen via USB.\n"
    "1. Download het zip-bestand van de pagina die opent en pak het uit.\n"
    "2. Start in de map 'DRIVER' het bestand Setup.exe als administrator.\n"
    "3. Vink 'Show all devices' aan en kies 'Wireless Controller' (054C:0CE6).\n"
    "4. Kies bij 'Rate' 1000 Hz, klik 'Install service' en daarna 'Restart'.\n"
    "5. Controleer het resultaat op het tabblad Controller: 'meldingen per seconde'.\n"
    "Let op: sommige virusscanners waarschuwen voor dit programma, en op pc's met\n"
    "strenge driverbeveiliging (Memory Integrity) werkt het soms niet."
)
