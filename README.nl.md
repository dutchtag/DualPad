# DualPad

Een eigen programma voor de PS5-controller (DualSense) op Windows.

## Starten
Dubbelklik op **`Start DualPad.bat`**. De eerste keer installeert het de onderdelen die nog ontbreken.
Daarna kun je ook **`DualPad.pyw`** gebruiken. DualPad draait door in het systeemvak (rechtsonder).
Start je het een tweede keer, dan komt het venster dat al open is naar voren.

## Wat het kan
Werkt met **DualSense (PS5)**, **DualShock 4 (PS4)** en **Xbox-controllers**. Wat een controller
niet heeft (bijvoorbeeld adaptieve triggers op een Xbox-controller), meldt DualPad op die pagina.

| Pagina | Functies |
|---|---|
| Overzicht | Getekende controller van jouw model, batterij, verbinding, pollingrate, virtuele controller (verbinden of loskoppelen), Bluetooth-controller uitzetten |
| Knoppen | Klik links op een knop van je controller en rechts op de knop die de game krijgt (Xbox- of PS4-indeling). Ook toetsen, muisknoppen en speciale acties |
| Pollingrate | Live meting (Hz, interval, spreiding, grafiek). Verhogen naar 500/1000 Hz via USB met hidusbf (downloaden, controleren en openen met stappenplan); PS4 via Bluetooth instelbaar tot 1000 Hz |
| Sticks en triggers | Dode zone, buitenrand, anti-dode zone, reactiecurve, Y omkeren, triggerbereik (met live voorbeeld) |
| Adaptieve triggers | Weerstand, wapen (klik) en trillen voor L2/R2, met voorbeelden en zones die live meebewegen |
| Trilling en haptiek | Trilsterkte, en geluid naar **echte haptiek** (trilspoelen, via USB) of naar de trilmotoren (ook via Bluetooth) |
| Lampje | Kleur, batterijkleur, pulseren tijdens laden, waarschuwing bij bijna lege batterij, spelerlampjes |
| Gyro | Richten als muis of als rechter stick, activeren met een knop, gevoeligheid, gladstrijken, kalibreren |
| Touchpad | Als laptop-touchpad: bewegen, tikken om te klikken, rechtsklik met twee vingers, scrollen |
| Profielen | Meerdere profielen, automatisch wisselen per game, importeren en exporteren |
| Instellingen | Taal, starten met Windows, systeemvak, wanneer de virtuele controller verbindt, PS4/Xbox herkennen, meldingen, automatisch uitzetten, drivers, HidHide |
| Oplossingen | Snelle controle die automatisch meekijkt (controller, drivers, virtuele controller, andere programma's, Steam, hidusbf, haptiek) en 15 veelvoorkomende problemen met stappen en knoppen die meteen naar de oplossing gaan, met zoekfunctie |

## Taal
DualPad is er in het **Nederlands, Engels en Turks** (Instellingen → Taal). Bij de eerste start volgt
het de taal van Windows. Wisselen gaat meteen, zonder herstart.

De controller verschijnt in games als een **Xbox 360**- of een **DualShock 4**-controller (via ViGEmBus).
Standaard gebeurt dat pas **tijdens een game** (een programma op volledig scherm, of een game die aan
een profiel is gekoppeld). Daardoor ziet Steam niet meteen een extra controller zodra DualPad start.
Je kunt dit wijzigen in *Altijd* of *Handmatig*.

**Speciale acties** (te koppelen aan elke knop): volgend of vorig profiel, gyro, touchpad-muis of
haptiek aan/uit, virtuele controller verbinden, schermafbeelding, Xbox Game Bar, Alt+Tab,
taakweergave, bureaublad, controller uitzetten.

## Drivers (pagina Instellingen)
- **ViGEmBus**: nodig voor de virtuele controller.
- **HidHide**: optioneel. Verbergt de echte controller voor games, zodat ze geen dubbele invoer krijgen.
- **hidusbf**: optioneel, voor een hogere USB-pollingrate. Op de pagina **Pollingrate** downloadt DualPad
  het, controleert de handtekening van de driver (Microsoft) en opent de setup. Daarin kies je zelf de
  rate. Downloads komen in `%USERPROFILE%\DualPad`.

Downloads komen alleen van de officiële GitHub-releases. Ze worden gecontroleerd op SHA-256 en een
digitale handtekening, en Windows vraagt altijd eerst om toestemming.

## Let op
- Gebruik DualPad **niet tegelijk** met DS4Windows, DSX of Steam Input voor dezelfde game. Dan krijg
  je dubbele invoer. Als zo'n programma draait, zie je op het Overzicht een waarschuwing met een knop
  om het te sluiten.
- Echte haptiek werkt alleen via USB. Via Bluetooth gebruikt DualPad automatisch de trilmotoren.
  Zolang echte haptiek aan staat, zet DualPad de trilling uit games om naar haptiek, want de
  controller negeert dan de gewone trilling.
- Beweegt het touchpad de muis terwijl *Touchpad als muis* uit staat? Dan doet **Steam** dat
  (desktopindeling). De pagina Touchpad legt uit hoe je dat uitzet.
- Bij geluid naar haptiek mag de controller niet je standaard-geluidsapparaat zijn in Windows.

## Gegevens
Profielen, instellingen en het logbestand staan in `%APPDATA%\DualPad`. Gebruik je Python uit de
Microsoft Store, dan zet Windows ze stilletjes in de eigen map van die Python. De knop
**Gegevensmap openen** (onder Instellingen) opent altijd de juiste map.

## Opbouw
```
dualpad/core   werking: DualSense/PS4/Xbox, engine, gyro/touchpad, haptiek, virtuele controller, Windows
dualpad/ui     interface (Qt): thema, widgets, getekende controllers, pagina's
tests          69 tests voor protocollen, mapping, gyro, touchpad, profielen, pollingrate, vertalingen en interface
```

Vertalingen staan in `dualpad/core/i18n_core.py`, `i18n_ui.py` en `i18n_solutions.py` als
(Nederlands, Engels, Turks). Een test controleert dat elke tekst in de code beide vertalingen heeft.

Tests uitvoeren: `python -m unittest discover -s tests`
