# Facade Conductor (FaCo)

**Deutsch** · [English](#english)

Eine Zentrale für Rollläden, Vorhänge und Fenster in Home Assistant.

## Wozu

Wer Rollläden mit einzelnen Automationen steuert, kennt die Folgen: Befehle gehen Raum für
Raum nacheinander raus, Automationen überschreiben sich gegenseitig, und niemand weiß, warum
ein Rollladen gerade so steht. Facade Conductor ersetzt diese Automationen durch eine feste
Rangfolge je Raum:

1. Sicherheit (Alarm, Rauch, Stromausfall, Schutz vor Wind und Frost, Aussperrschutz an offenen Türen)
2. Handbetrieb
3. Fenster gekippt oder offen
4. Situationen managen, etwa Fernseher an, Kinomodus und mehr
5. Schlafen
6. Hitzeschutz
7. Tagesablauf

Die oberste Stufe, die gerade zutrifft, gewinnt. Alle Räume werden im selben Takt entschieden,
gleiche Ziele fahren gleichzeitig, und jeder Raum zeigt als Entität, warum er so steht.

## Stand

Stabil seit `2026.11.0`. Eingerichtet werden Haus und Räume, gerechnet wird mit Tagesablauf, Fenster, Schlafen,
Hitzeschutz und Handbetrieb. Je Raum gibt es Grund, Zielposition, Fenster, Schlafen und einen
Schalter für den Handbetrieb. Geht die letzte Person und eine gewählte Tür oder ein Fenster ist
offen, kommt eine Push-Meldung. Situationen wie „Fernseher an“ oder ein Kinomodus halten einen Raum
oder fahren ihn auf eine feste Position. Ist ein Raum abends warm, bleibt er zum Abkühlen offen, auf
Wunsch nur, wenn es draußen kühler ist. Die Helligkeit zählt als Mittel über 10 Minuten, damit eine
Wolke keine Fahrt auslöst. Nach Regen bei Frost fährt nichts, damit kein Rollladen festfriert.
Alarmanlage, Rauchmelder oder Stromausfall fahren alle Räume, getrennt für „jemand zu Hause“ und
„Haus leer“. Ein Wecker öffnet einen Raum zur Weckzeit, wenn die Person zu Hause ist. Eigene
Rollladen-Gruppen fürs Haus, je Etage und je Raum fahren auch per Sprache im Gleichlauf, jede
Ebene ist abwählbar und bekommt eigene Sprachnamen. Vorhänge werden erkannt und bekommen eigene
Regeln, die Fensterrichtung lässt sich auf einer Karte oder mit dem Kompass des Handys festlegen,
im Eckzimmer auch je Rollladen.
Auf Wunsch kommen Meldungen per Push oder Durchsage, wenn ein Rollladen nicht erreichbar ist oder
ein Raum in Handbetrieb geht, und bei Sicherheit auch nachts. Ein nicht erreichbarer Rollladen steht
zusätzlich bei den Reparaturen. Weht Regen ins offene Fenster, fährt der Rollladen auf einen
Regenspalt; Jalousien stellen bei Hitze ihre Lamellen schräg und fahren bei Sturm hoch. Im Urlaub
folgt jeder Raum dem Tagesablauf leicht versetzt, damit das Haus bewohnt wirkt. Fenster mit Griff
oder Kippsensor kennen gekippt und ganz offen. Hinweise melden Dauerkippen bei Kälte, zu viel Hitze
von draußen und offene Fenster beim Scharfschalten der Alarmanlage. Je Raum gibt es eine
Lüftungsempfehlung, ein Schimmelrisiko und die nächste Fahrt. Automationen rufen Facade Conductor
über die Aktionen `pause`, `resume`, `wake` und `alarm` auf, statt selbst zu fahren.

Versionen folgen dem Kalender wie bei Home Assistant: `2026.11.0` ist die Version vom November,
`2026.11.0-beta.1` eine Beta dafür. Die Nummer sagt, wann eine Version erschien, nicht für welche
Home-Assistant-Version sie gilt. Eine Beta wird stabil, wenn sie mindestens eine Woche ohne
Eingriff im Betrieb lief, auch mit der neuen Home-Assistant-Version des Monats.

## Installation

Ab Home Assistant 2026.11 über den Marketplace:

1. Einstellungen, Marketplace, oben rechts den Knopf zum Hinzufügen per Link wählen.
2. Als GitHub-Link `SekaiMedia/FaCo` eintragen und hinzufügen. Ist GitHub noch nicht verbunden,
   fragt der Marketplace danach. Die Verbindung liest nur Öffentliches.
3. Facade Conductor öffnen und installieren. Danach öffnet sich die Einrichtung, sonst unter
   Einstellungen, Geräte und Dienste, Integration hinzufügen: Facade Conductor.
4. Das Haus einrichten. Danach erscheint „Facade Conductor“ in der Seitenleiste: Dort zeigt die
   Übersicht jeden Raum mit Position und Grund, unter „Räume“ werden Räume angelegt und eingestellt.

Neue Versionen findet der Marketplace bei solchen Repositories alle 48 Stunden.

Bis Home Assistant 2026.10 mit HACS: oben rechts die drei Punkte, „Benutzerdefinierte Repositories“,
den Link `https://github.com/SekaiMedia/FaCo` einfügen, als Typ „Integration“ wählen, Facade
Conductor herunterladen, Home Assistant neu starten und die Integration hinzufügen.

Wer Betas vorab testen möchte: ab Home Assistant 2026.12 im Marketplace Facade Conductor öffnen und
„Vorabversionen einschließen“ bestätigen. Wer sie später wieder ausschließt, behält die installierte
Beta, bis eine neuere stabile Version erscheint. In 2026.11 unter Geräte und Dienste, Marketplace,
Gerät Facade Conductor die Entität „Vorabversion“ aktivieren und einschalten. Mit HACS bei Facade
Conductor „Beta-Versionen anzeigen“ einschalten und am Gerät den Schalter „Vorabversion“ aktivieren.

**Neu eingerichtet läuft alles im Probelauf.** Die Integration rechnet und zeigt je Raum
„Grund“ und „Zielposition“, fährt aber nichts. So lässt sie sich neben bestehenden
Automationen testen. Erst mit der Betriebsart „Automatik“ steuert sie die Rollläden. Dann
sollten die alten Automationen für dieselben Rollläden aus sein.

## Heizung bei offenem Fenster

Jeder Raum mit Fensterkontakt bekommt den Sensor „Heizung pausieren“. Er ist an, wenn Fenster oder
Tür seit 2 Minuten offen oder gekippt sind, und geht beim Schließen sofort wieder aus. Kontakt, Griff
und Kippsensor sind darin schon zusammengeführt. Meldet der Kontakt kurz nichts, etwa bei einem
Funkaussetzer, bleibt der letzte Stand bis zu 10 Minuten stehen. Er gilt auch im Probelauf. Eine Heizautomation kann
ihn abfragen, die Entitäten unten sind Platzhalter:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.wohnzimmer_heizung_pausieren
    to: ["on", "off"]
    not_from: ["unavailable", "unknown"]  # ein Neustart schaltet die Heizung nicht um
actions:
  - action: climate.set_hvac_mode
    target:
      entity_id: climate.wohnzimmer
    data:
      hvac_mode: "{{ 'off' if trigger.to_state.state == 'on' else 'heat' }}"
```

Thermostate mit eigenem Eingang für offene Fenster, etwa über Zigbee2MQTT, lassen sich auch direkt
damit füttern. Schimmel ist bewusst kein Grund zum Pausieren: weniger Heizen macht die kälteste
Stelle der Wand feuchter.

## Hilfe und Mitmachen

Fragen, Fehler und Ideen bitte als [Issue](https://github.com/SekaiMedia/FaCo/issues).

---

## English

One controller for shutters, curtains and windows in Home Assistant.

**Why:** Separate automations send commands room by room, overwrite each other and never
tell you why a shutter is where it is. Facade Conductor replaces them with a fixed priority
per room (safety including lockout protection at open doors, manual, window, situations such as TV on or cinema mode,
sleep, heat protection, daily schedule), decides
all rooms in the same cycle, moves matching targets at the same time and exposes the reason
as an entity.

**Status:** stable since `2026.11.0`. Houses and rooms can be set up; daily schedule, windows, sleep, heat protection
and manual moves are handled; each room has entities for reason, target position, window, sleep
and a manual switch. When the last person leaves while a chosen door or window is open, a push
message is sent. Situations such as "TV on" or a cinema mode hold a room or move it to a fixed
position. A room that is warm in the evening stays open to cool down, optionally only when it is cooler
outside. Brightness is averaged over 10 minutes so a cloud does not move anything, and after rain in
frost nothing moves so no shutter freezes. Alarm, smoke or power failure move
all rooms, an alarm clock opens a room at wake-up time while its person is home, group covers for
the house, each floor and each room work by voice (each level optional, with its own voice names),
curtains get their own rules and the window direction can be set on a map or with the phone's
compass, per shutter in corner rooms. Optional push messages or announcements report unreachable
shutters, manual mode and safety, the latter also at night; unreachable shutters also show up in
Repairs. Rain blowing into an open window moves the shutter to a rain gap, venetian blinds tilt
their slats against the sun and go up in a storm, and a vacation mode staggers each room's schedule
so the house looks lived in. Window handles or tilt sensors tell tilted from fully open; hints report
constant tilting in the cold, heat from outside and open windows when the alarm is armed. Each room
gets ventilation advice, a mould risk and its next move, and automations call the actions `pause`,
`resume`, `wake` and `alarm` instead of moving shutters themselves. Versions follow the calendar like Home Assistant: `2026.11.0` is the November release.

**Installation:**

From Home Assistant 2026.11 through the Marketplace:

1. Go to Settings, Marketplace and select "Add from link" in the top right corner.
2. Enter `SekaiMedia/FaCo` as "GitHub link" and select "Add". If GitHub is not connected yet, the
   Marketplace asks you to connect it. The connection only reads public information.
3. Open Facade Conductor and install it. The setup opens afterwards; otherwise add the integration
   under Settings, Devices & services.

The Marketplace checks repositories added this way for new versions every 48 hours. Up to Home
Assistant 2026.10 with HACS: tap the three dots in the top right corner, choose "Custom
repositories", paste `https://github.com/SekaiMedia/FaCo`, choose "Integration" as type, download
Facade Conductor, restart Home Assistant and add the integration.

Rooms are added and adjusted on the Facade Conductor page in
the sidebar. New setups start in **dry run**: reasons and target positions
are shown, nothing moves until you switch the operating mode to automatic. To test betas early,
open Facade Conductor in the Marketplace from Home Assistant 2026.12 and confirm "Include
pre-releases". If you exclude them again later, an installed beta stays until a newer stable version
is out. In 2026.11, enable the "Pre-release" entity on the Facade Conductor device under Settings,
Devices & services, Marketplace and turn it on. In HACS, enable "Show beta versions" and the
"Pre-release" switch on the device.

**Heating:** each room with a window contact gets the sensor "Pause heating". It turns on when a
window or door has been open or tilted for 2 minutes and off as soon as it closes, also in dry run.
A heating automation can use it like the example above. Mould risk is deliberately no reason to
pause: less heating makes the coldest spot of the wall damper.

**Help:** please open an [issue](https://github.com/SekaiMedia/FaCo/issues).

---

Eine Integration von HiiragiSensei @ [SekaiMedia](https://sekaimedia.de) ·
Lizenz: [Apache 2.0](LICENSE)
