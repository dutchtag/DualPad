"""Polling rate: precise measurement, and raising it.

USB:  needs the hidusbf filter driver (github.com/LordOfMice/hidusbf). Its drivers are signed by
      Microsoft (attestation signing). The NOPATCH build for Windows 8.1+ (AMD64_AS\\NOPATCH) also
      works with Memory Integrity on; if the rate does not go up (the DualSense is a USB 2.0
      High Speed device, bInterval 6 = 4 ms), the patching build needs Memory Integrity off.
      The rate itself is chosen in hidusbf's own Setup window; there is no documented silent mode,
      so DualPad downloads, verifies and opens it, and guides the user through the clicks.
Bluetooth (DualShock 4): the report interval is part of every output report (see ds4.py).
"""

import collections
import os
import shutil
import statistics
import threading
import time
import urllib.request
import zipfile
from .i18n import N_, t

HIDUSBF_ZIP_URL = "https://raw.githubusercontent.com/LordOfMice/hidusbf/master/hidusbf.zip"
HIDUSBF_PAGE = "https://github.com/LordOfMice/hidusbf"
SONY_USB_KEYS = ("VID_054C&PID_0CE6", "VID_054C&PID_0DF2", "VID_054C&PID_05C4", "VID_054C&PID_09CC")
USER_AGENT = "DualPad-setup"

# Outside %APPDATA%/%TEMP% on purpose: Microsoft Store Python redirects writes there to a private
# folder that elevated helper processes (and Explorer) cannot see.
TOOLS_DIR = os.path.join(os.path.expanduser("~"), "DualPad", "hulpmiddelen")


class RateMeter:
    """Report timing: rate, average interval and jitter, plus a per-second history for a graph."""

    def __init__(self, window=1000, history=90):
        self._times = collections.deque(maxlen=window)
        self.history = collections.deque(maxlen=history)   # Hz per second
        self._lock = threading.Lock()
        self._sec_start = None
        self._sec_count = 0

    def add(self, t=None):
        t = time.perf_counter() if t is None else t
        with self._lock:
            self._times.append(t)
            if self._sec_start is None:
                self._sec_start = t
            self._sec_count += 1
            if t - self._sec_start >= 1.0:
                self.history.append(self._sec_count / (t - self._sec_start))
                self._sec_start, self._sec_count = t, 0

    def stats(self, last=500):
        """dict(hz, interval_ms, jitter_ms, min_ms, max_ms) over the most recent reports, or None."""
        with self._lock:
            ts = list(self._times)[-last:]
        if len(ts) < 20:
            return None
        iv = [(b - a) * 1000 for a, b in zip(ts, ts[1:])]
        iv = [x for x in iv if x < 100]         # ignore pauses (controller asleep, debugger, …)
        if len(iv) < 10:
            return None
        mean = statistics.fmean(iv)
        # spread without the most extreme 1% on each side: one hiccup (Windows or Python busy for a
        # moment) should not make a steady controller look unsteady
        srt = sorted(iv)
        cut = len(srt) // 100
        core = srt[cut:len(srt) - cut] if cut else srt
        return {"hz": 1000 / mean if mean else 0, "interval_ms": mean, "jitter_ms": statistics.pstdev(core),
                "min_ms": min(iv), "max_ms": max(iv)}


def nominal(hz):
    """Snap a measured rate to the rate it is meant to be (250, 500, 1000, …)."""
    for n in (8000, 4000, 2000, 1000, 500, 333, 250, 200, 125, 62, 31):
        if abs(hz - n) / n < 0.08:
            return n
    return round(hz)


# ------------------------------------------------------------------ hidusbf status

def _reg_multi(key, name):
    import winreg
    try:
        v, _t = winreg.QueryValueEx(key, name)
        return [s.lower() for s in (v or [])] if isinstance(v, list) else [str(v).lower()]
    except OSError:
        return []


def hidusbf_status():
    """{'service': bool, 'filtered': bool, 'devices': [instance paths]} for connected Sony USB devices."""
    import winreg
    from .setup_tools import service_installed
    result = {"service": service_installed("hidusbf"), "filtered": False, "devices": []}
    base = r"SYSTEM\CurrentControlSet\Enum\USB"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return result
    with root:
        i = 0
        while True:
            try:
                dev = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not any(dev.upper().startswith(k) for k in SONY_USB_KEYS):
                continue
            try:
                dk = winreg.OpenKey(root, dev)
            except OSError:
                continue
            with dk:
                j = 0
                while True:
                    try:
                        inst = winreg.EnumKey(dk, j)
                    except OSError:
                        break
                    j += 1
                    try:
                        with winreg.OpenKey(dk, inst) as ik:
                            filters = _reg_multi(ik, "UpperFilters") + _reg_multi(ik, "LowerFilters")
                    except OSError:
                        continue
                    path = f"USB\\{dev}\\{inst}"
                    result["devices"].append(path)
                    if "hidusbf" in filters:
                        result["filtered"] = True
    return result


# ------------------------------------------------------------------ hidusbf download

def _pick_variant(names, patched):
    """From the zip listing, the folder with the 64-bit Windows 8.1+ driver (NOPATCH unless asked)."""
    want = ("amd64_as/" + ("" if patched else "nopatch/"))
    sys_files = [n for n in names if n.lower().endswith("hidusbf.sys")]
    for n in sys_files:
        folder = n.lower().rsplit("/", 1)[0] + "/"
        if folder.endswith(want) and (patched is False or "nopatch" not in folder):
            return n.rsplit("/", 1)[0]
    return None


def prepare_hidusbf(log, patched=False):
    """Download hidusbf, verify the driver's signature, lay out SETUP.EXE next to the right driver.

    Returns the path of SETUP.EXE (ready to start elevated)."""
    from .setup_tools import check_signature
    os.makedirs(TOOLS_DIR, exist_ok=True)
    zpath = os.path.join(TOOLS_DIR, "hidusbf.zip")
    log(t("hidusbf downloaden van github.com/LordOfMice/hidusbf …"))
    req = urllib.request.Request(HIDUSBF_ZIP_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r, open(zpath, "wb") as f:
        shutil.copyfileobj(r, f)
    return layout_hidusbf(zpath, log, patched)


def layout_hidusbf(zpath, log, patched=False):
    """Unpack a downloaded hidusbf.zip into a ready-to-run folder. Returns the path of SETUP.EXE."""
    from .setup_tools import check_signature
    if not zipfile.is_zipfile(zpath):
        raise RuntimeError(t("De download is geen geldig zip-bestand."))
    work = os.path.join(TOOLS_DIR, "hidusbf")
    shutil.rmtree(work, ignore_errors=True)
    if os.path.exists(work):
        # still in use (hidusbf Setup from an earlier attempt is open): use a fresh folder
        work = os.path.join(TOOLS_DIR, f"hidusbf_{int(time.time())}")
    extracted = os.path.join(TOOLS_DIR, "hidusbf_zip")
    shutil.rmtree(extracted, ignore_errors=True)
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        for n in names:                                   # refuse paths that escape the folder
            if n.startswith(("/", "\\")) or ".." in n.replace("\\", "/").split("/"):
                raise RuntimeError(t("Onveilig pad in het zip-bestand; gestopt."))
        z.extractall(extracted)
    setup = next((n for n in names if n.lower().endswith("setup.exe")), None)
    variant = _pick_variant(names, patched)
    if not setup or not variant:
        raise RuntimeError(t("Onverwachte inhoud van hidusbf.zip (setup of driver niet gevonden). "
                           "Gebruik de knop 'Downloadpagina' om het handmatig te doen."))
    log(t("Driver-variant: {variant}", variant=variant))
    # Keep hidusbf's own folder layout: the INF installs the driver from the AMD64_AS\ subfolder
    # next to it ([SourceDisksFiles.amd64] hidusbf.sys=1,amd64_as), and Setup needs SX64.EXE.
    # The variant is chosen like the bundled nopatch.cmd does: copy that build into AMD64_AS\.
    setup_dir = setup.rsplit("/", 1)[0] if "/" in setup else ""
    shutil.copytree(os.path.join(extracted, setup_dir), work)
    arch_dir = variant.rsplit("/", 1)[0] if not patched else variant
    arch = os.path.join(extracted, *arch_dir.split("/"))
    target = os.path.join(work, os.path.relpath(arch, os.path.join(extracted, setup_dir)))
    if not patched:
        shutil.copy2(os.path.join(extracted, *variant.split("/"), _case(os.path.join(extracted, *variant.split("/")),
                                                                         "hidusbf.sys")),
                     os.path.join(target, _case(target, "hidusbf.sys")))
    if not any(f.lower() == "sx64.exe" for f in os.listdir(work)):
        log(t("Let op: hulpbestand SX64.EXE niet gevonden in de download."))
    sys_path = os.path.join(target, _case(target, "hidusbf.sys"))
    subject = check_signature(sys_path, "Microsoft")
    log(t("Driver ({path}) digitaal ondertekend door: {signer}", path=os.path.relpath(sys_path, work),
          signer=subject))
    setup_path = os.path.join(work, setup.rsplit("/", 1)[-1])
    try:
        log(t("Setup ondertekend door: {signer}", signer=check_signature(setup_path, "")))
    except RuntimeError:
        log(t("Let op: Setup.exe zelf heeft geen geldige handtekening (de driver wel)."))
    return setup_path


def prepared_driver():
    """The verified hidusbf.sys from the newest prepared folder, or None."""
    if not os.path.isdir(TOOLS_DIR):
        return None
    folders = sorted((os.path.join(TOOLS_DIR, d) for d in os.listdir(TOOLS_DIR)
                      if d.lower().startswith("hidusbf") and not d.lower().endswith("_zip")),
                     key=os.path.getmtime, reverse=True)
    for f in folders:
        if os.path.isdir(f) and os.path.isdir(os.path.join(f, _case(f, "AMD64_AS"))):
            arch = os.path.join(f, _case(f, "AMD64_AS"))
            path = os.path.join(arch, _case(arch, "hidusbf.sys"))
            if os.path.isfile(path):
                return path
    return None


def _run_admin_script(lines, log, name):
    """Run PowerShell lines elevated (one UAC prompt); their output comes back through a log file."""
    from .setup_tools import run_elevated
    os.makedirs(TOOLS_DIR, exist_ok=True)
    out = os.path.join(TOOLS_DIR, f"{name}.log")
    script = os.path.join(TOOLS_DIR, f"{name}.ps1")
    if os.path.exists(out):
        os.remove(out)
    body = ["$ErrorActionPreference = 'Continue'", f"$log = '{out}'",
            "function Say($t) { Add-Content -LiteralPath $log -Value $t -Encoding UTF8 }"] + lines
    with open(script, "w", encoding="utf-8-sig", newline="\r\n") as f:
        f.write("\n".join(body) + "\n")
    code = run_elevated("powershell.exe", ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script])
    if code == 1223:
        raise RuntimeError(t("Geannuleerd: geen toestemming gegeven."))
    result = []
    if os.path.exists(out):
        with open(out, encoding="utf-8-sig", errors="replace") as f:
            result = [ln.rstrip() for ln in f if ln.strip()]
    for ln in result:
        log(_translate_script_line(ln))
    return result


# The elevated script writes these fixed (Dutch) prefixes; they are translated when shown.
_SCRIPT_PREFIXES = [N_("Driver gekopieerd: "), N_("Service aangemaakt: "), N_("Service bestond al"),
                    N_("Filter verwijderd van "), N_("Klaar. Steek de kabel van de controller opnieuw in.")]


def _translate_script_line(line):
    for p in _SCRIPT_PREFIXES:
        if line.startswith(p):
            return t(p) + line[len(p):]
    return line


def install_service(log):
    """What hidusbf's 'Install Service' does (see HIDUSBF_AS.INF): copy the driver to
    System32\\drivers and register kernel service 'hidusbf' (demand start). Then try to load it,
    so a blocked driver shows up now instead of as a dead controller after a restart.
    Returns True when Windows loaded the driver."""
    from .setup_tools import check_signature
    sys_path = prepared_driver()
    if not sys_path:
        raise RuntimeError(t("Nog geen voorbereide hidusbf-driver. Klik eerst op 'hidusbf downloaden en openen'."))
    log(t("Driver: {path}", path=sys_path))
    log(t("Handtekening: {signer}", signer=check_signature(sys_path, "Microsoft")))
    log(t("Windows vraagt nu om toestemming…"))
    lines = _run_admin_script([
        f"Copy-Item -LiteralPath '{sys_path}' -Destination \"$env:SystemRoot\\System32\\drivers\\hidusbf.sys\" -Force",
        "Say ('Driver gekopieerd: ' + (Test-Path \"$env:SystemRoot\\System32\\drivers\\hidusbf.sys\"))",
        "if (-not (Get-Service hidusbf -ErrorAction SilentlyContinue)) {",
        "  $c = sc.exe create hidusbf type= kernel start= demand error= normal "
        "binPath= System32\\drivers\\hidusbf.sys DisplayName= \"USB Mouse Rate Adjuster Lower Filter by SweetLow\"",
        "  Say ('Service aangemaakt: ' + ($c -join ' ').Trim()) } else { Say 'Service bestond al' }",
        "$s = sc.exe start hidusbf 2>&1",
        "Say ('LAADTEST: ' + (($s | Out-String) -replace '\\s+', ' ').Trim())",
    ], log, "hidusbf-install")
    test = " ".join(ln for ln in lines if ln.startswith("LAADTEST"))
    if "RUNNING" in test or "1056" in test:                 # running, or already running
        log(t("Windows laadt de driver: in orde. Je kunt nu op Restart klikken of de kabel opnieuw insteken."))
        return True
    if "577" in test or "1275" in test or "0xc0000428" in test.lower():
        log(t("Windows blokkeert de driver (handtekening of Geheugenintegriteit). NIET herstarten; "
              "klik op 'Alles terugzetten'."))
        return False
    log(t("De laadtest gaf geen duidelijk 'in orde'. Herstart nog niet; stuur de regels hierboven door."))
    return False


def revert_all(log):
    """Undo everything: remove the hidusbf filter from Sony controllers, delete the service and driver."""
    log(t("Windows vraagt nu om toestemming…"))
    _run_admin_script([
        "$keys = Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\USB' | "
        "Where-Object { $_.PSChildName -match '^VID_054C&PID_(0CE6|0DF2|05C4|09CC)' } | ForEach-Object { Get-ChildItem $_.PSPath }",
        "foreach ($k in $keys) { foreach ($n in 'LowerFilters','UpperFilters') {",
        "  $v = (Get-ItemProperty -LiteralPath $k.PSPath -Name $n -ErrorAction SilentlyContinue).$n",
        "  if ($v -and ($v -contains 'hidusbf')) { $rest = @($v | Where-Object { $_ -ne 'hidusbf' })",
        "    if ($rest.Count) { Set-ItemProperty -LiteralPath $k.PSPath -Name $n -Value $rest -Type MultiString }",
        "    else { Remove-ItemProperty -LiteralPath $k.PSPath -Name $n }",
        "    Say ('Filter verwijderd van ' + $k.PSChildName) } } }",
        "sc.exe stop hidusbf | Out-Null",
        "$d = sc.exe delete hidusbf 2>&1; Say ('Service: ' + (($d | Out-String).Trim()))",
        "Remove-Item \"$env:SystemRoot\\System32\\drivers\\hidusbf.sys\" -Force -ErrorAction SilentlyContinue",
        "Say 'Klaar. Steek de kabel van de controller opnieuw in.'",
    ], log, "hidusbf-revert")


def _case(folder, name):
    """The real spelling of `name` inside `folder` (zip contents mix upper and lower case)."""
    for f in os.listdir(folder):
        if f.lower() == name.lower():
            return f
    return name


HIDUSBF_STEPS = [
    N_("Sluit Steam even af (Steam houdt de controller vast). DualPad laat hem zelf los."),
    N_("Klik in Windows op Ja om hidusbf Setup te openen."),
    N_("Laat alle apparaten zien (de optie 'All Devices')."),
    N_("Kies de rij 'USB Composite Device' waarbij onder Child Name(s) 'DualSense Wireless Controller' staat "
    "(bij PS4: 'Wireless Controller'). Maak de kolom breder om het te lezen. Alleen via USB-kabel."),
    N_("Maak het venster groter, kies bij 'Rate' 1000 Hz (of 500 Hz) en vink 'Filter On Device' aan."),
    N_("Klik hier in DualPad op 'Service installeren' (doet hetzelfde als 'Install Service', maar test ook of "
    "Windows de driver laadt). Wacht op 'in orde'."),
    N_("Klik in hidusbf op 'Restart'. Geeft dat een foutmelding (vaak omdat Windows-audio de controller vasthoudt), "
    "steek dan de USB-kabel van de controller opnieuw in."),
    N_("Klik hier op 'Controller weer verbinden' en kijk bovenaan: de pollingrate hoort nu omhoog te gaan."),
]
HIDUSBF_UNDO = (N_("Terugzetten: open hidusbf Setup opnieuw, kies je controller, haal het vinkje bij 'Filter On Device' "
                "weg en klik op 'Restart'."))
