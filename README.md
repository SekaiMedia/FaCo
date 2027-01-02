# Facade Conductor (FaCo)

**Deutsch** · [English](#english)

Eine Zentrale für Rollläden, Vorhänge und Fenster in Home Assistant.

## Wozu

Wer Rollläden mit einzelnen Automationen steuert, kennt die Folgen: Befehle gehen Raum für
Raum nacheinander raus, Automationen überschreiben sich gegenseitig, und niemand weiß, warum
ein Rollladen gerade so steht. Facade Conductor ersetzt diese Automationen durch eine feste
Rangfolge je Raum:

1. Sicherheit: Alarm, Rauch oder Stromausfall, danach Frost, Sturm und Aussperrschutz an offenen Türen
2. Handbetrieb
3. Fenster gekippt oder offen, auch bei Regen
4. Eigene Situationen, zum Beispiel Fernseher an oder Kinomodus
5. Schlafen
6. Hitzeschutz
7. Tagesablauf

Was weiter oben steht, hat Vorrang. Nur Situationen geben nach: Nachts schließt der Raum trotzdem,
und Schlafen oder Hitzeschutz dürfen weiter abdunkeln.

Die Reihenfolge ist fest, ebenso die höchstens 25 % beim Schlafen. Anpassen lassen sich:

- **Eigene Situationen:** beliebige Entität, beliebiger Zustand, dazu eine feste Position oder
  „halten“.
- **Schlafen und Hitzeschutz** sind optional. Ohne Schlafsensor, Wetter oder Fensterrichtung greifen sie nicht.
- **Positionen, Zeiten und Schwellen** haben Vorgaben, die sich ändern lassen, Positionen auch je Raum.

Über alle Räume wird im selben Takt entschieden, Rollläden mit gleichem Ziel fahren gemeinsam los.
Warum ein Raum so steht, zeigt seine Entität „Grund“.

## So sieht es aus

Die Übersicht zeigt jeden Raum mit Position, Ziel und Grund:

![Übersicht mit acht Räumen, je Raum Position, Ziel und Grund, etwa Hitzeschutz oder Handbetrieb](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/overview-de.png)

Jeder Raum listet, was er auswertet und was er selbst meldet:

![Raumseite Wohnzimmer mit gewählten Entitäten und den Sensoren von Facade Conductor](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/room-de.png)

Die Tageslichtkurve zeigt, wann und warum Tag, Dämmerung und Nacht gewechselt haben:

![Helligkeit der letzten 24 Stunden mit beiden Schwellen und den Wechseln zu Dämmerung, Nacht und Tag](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/daylight-de.png)

Beim Regenschutz steht je Raum, warum er gerade gilt oder nicht:

![Begründung je Raum, darunter Regen und Wind der letzten 24 Stunden mit den Zeiten des Regenschutzes](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/rain-de.png)

Die Bilder zeigen ein erfundenes Haus.

## Was es kann

| Thema | Was passiert | Braucht |
|---|---|---|
| **Tag und Nacht** | Öffnet und schließt nach Uhrzeit und Sonnenstand, mit Sensor nach Helligkeit | nichts, für dunkle Tage einen Helligkeitssensor draußen |
| **Hitze** | Verschattet Räume auf der Sonnenseite, Jalousien stellen die Lamellen schräg | Wetter mit Tagesvorhersage, Fensterrichtung |
| **Abendkühlung** | Lässt warme Räume bis zur Nachtschließung offen | Temperatur im Raum |
| **Fenster und Türen** | Hält einen Spalt zum Lüften frei und schließt nicht vor einer offenen Tür | Fensterkontakt |
| **Regen** | Lässt am offenen Fenster nur einen schmalen Spalt | Regensensor, Fensterkontakt |
| **Frost und Sturm** | Fährt nach Regen bei Frost nicht, zieht Jalousien bei Sturm hoch | Regen und Außentemperatur, für Sturm die Böen |
| **Schlafen und Wecker** | Dunkelt ab, solange jemand schläft, und öffnet zur Weckzeit | Schlafsensor, Weckzeit |
| **Alarm** | Fährt alle Räume bei Alarm, Rauch oder Stromausfall auf eine feste Position | die auslösende Entität |
| **Urlaub** | Fährt jeden Raum leicht versetzt, damit das Haus bewohnt wirkt | nichts |
| **Raumklima** | Zeigt Lüftungsempfehlung und Schimmelrisiko | Temperatur und Feuchte, drinnen und draußen |

Dazu kommen Rollladen-Gruppen für Haus, Etage und Raum, die auch auf Sprache hören, und Meldungen
per Push oder Durchsage, etwa wenn beim Verlassen noch ein Fenster offen ist.

## Installation

Voraussetzungen: Home Assistant ab 2026.9 und Rollläden, die sich auf eine Position in Prozent fahren
lassen. Reine Auf-und-Zu-Rollläden gehen nicht.

[![Facade Conductor in Home Assistant öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SekaiMedia&repository=FaCo&category=integration)

Der Knopf öffnet Facade Conductor direkt in deinem Home Assistant. Von Hand geht es so:

1. Einstellungen, Marketplace öffnen und nach „Facade Conductor“ suchen.
2. Facade Conductor öffnen und installieren. Danach öffnet sich die Einrichtung, sonst unter
   Einstellungen, Geräte und Dienste, Integration hinzufügen: Facade Conductor.
3. Das Haus einrichten. Gefragt wird nur „Wetter für den Hitzeschutz (optional)“: eine Wetter-Entität
   mit Tagesvorhersage. Bleibt das Feld leer, gibt es vorerst keinen Hitzeschutz.
4. In der Seitenleiste „Facade Conductor“ öffnen und unter „Räume“ die Räume anlegen. Die Seite sehen
   nur Administratoren.

Bis Home Assistant 2026.10 heißt der Marketplace HACS: dort ebenso nach „Facade Conductor“ suchen,
herunterladen, Home Assistant neu starten und die Integration hinzufügen.

**Neu eingerichtet läuft alles im Probelauf.** Die Integration rechnet und zeigt je Raum „Grund“ und
„Zielposition“, fährt aber nichts von selbst. So lässt sie sich neben bestehenden Automationen testen.
Meldungen kommen schon, und wer eine Gruppe von Facade Conductor bedient, fährt damit auch jetzt.

Passt alles, die Betriebsart auf „Automatik“ stellen, auf der Seite in der Seitenleiste oder über die
Entität „Betriebsart“. Die alten Automationen für dieselben Rollläden dann ausschalten.

### Aktualisieren

Ein Update installieren und Home Assistant neu starten. Die Einstellungen bleiben erhalten.

### Versionen und Betas

Stabil seit `2026.11.0`. Die Nummer nennt Jahr und Monat, in dem eine Version erschien, nicht die nötige
Home-Assistant-Version. Eine Beta wird stabil, wenn sie mindestens eine Woche ohne Eingriff im Betrieb
lief, auch mit der neuen Home-Assistant-Version des Monats.

Betas vorab testen:

- **Ab Home Assistant 2026.12:** im Marketplace Facade Conductor öffnen und „Vorabversionen einschließen“
  bestätigen. Wer sie später wieder ausschließt, behält die installierte Beta, bis eine neuere stabile
  Version erscheint.
- **In 2026.11:** unter Geräte und Dienste, Marketplace, Gerät Facade Conductor die Entität
  „Vorabversion“ aktivieren und einschalten.
- **Mit HACS:** bei Facade Conductor „Beta-Versionen anzeigen“ einschalten und am Gerät den Schalter
  „Vorabversion“ aktivieren.

## Einstellungen

Alle Einstellungen für Haus und Räume, mit Bedeutung und Vorgabe: [docs/einstellungen.md](docs/einstellungen.md).

## Geräte, Entitäten und Problemlösung

Was funktioniert, welche Entitäten es gibt, was nicht geht und was hilft, wenn etwas nicht stimmt:
[docs/hilfe.md](docs/hilfe.md).

## Aktionen für Automationen

| Aktion | Wirkung | Felder |
|---|---|---|
| `facade_conductor.pause` | Setzt Räume in Handbetrieb, bis zur nächsten Tagesphase oder bis `resume` | `entity_id` |
| `facade_conductor.resume` | Beendet den Handbetrieb. Ohne `entity_id` endet auch ein Alarm, außer ein Melder löst noch aus | `entity_id` |
| `facade_conductor.wake` | Beendet Nacht und Schlafen bis mittags, danach jeweils für eine Stunde | `entity_id` |
| `facade_conductor.alarm` | Fährt alle Räume auf eine Position, wie ein Sicherheits-Auslöser | `position` |

- `entity_id` (optional): eine Entität je Raum, etwa sein Schalter „Handbetrieb“. Leer heißt alle
  Räume. Gehört eine davon zu keinem Raum, bricht die Aktion mit einer Meldung ab und ändert nichts.
- `position` (optional): 0 ist zu, 100 ist offen. Ohne Position endet der Alarm.

Gefahren wird auch durch eine Aktion nur in der Betriebsart „Automatik“.

```yaml
actions:
  - action: facade_conductor.pause
    data:
      entity_id: switch.wohnzimmer_handbetrieb
```

## Heizung bei offenem Fenster

Jeder Raum mit Fensterkontakt bekommt den Sensor „Heizung pausieren“. Er geht an, wenn Fenster oder
Tür seit 2 Minuten offen oder gekippt sind, und beim Schließen sofort wieder aus. Fällt der Kontakt kurz
aus, gilt bis zu 10 Minuten der letzte Stand. Die Betriebsart spielt keine Rolle, der Sensor arbeitet
auch im Probelauf.

Eine Heizautomation kann ihn so abfragen, die Entitäten sind Platzhalter:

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

Das Beispiel stellt nach dem Schließen immer auf Heizen, auch wenn das Thermostat vorher aus war. Wer
die Heizung im Sommer abschaltet, ergänzt eine Bedingung.

Thermostate mit eigenem Eingang für offene Fenster, etwa über Zigbee2MQTT, lassen sich auch direkt
damit füttern. Schimmel ist bewusst kein Grund zum Pausieren: Weniger Heizen macht die kälteste
Stelle der Wand feuchter.

## Entfernen

1. Automationen und Skripte umstellen, die eine Aktion oder Entität von Facade Conductor benutzen.
2. Einstellungen, Geräte und Dienste, Facade Conductor: am Eintrag die drei Punkte, „Löschen“. Damit
   verschwinden Räume, Entitäten, Einstellungen und die Seite in der Seitenleiste. Die Rollläden
   bleiben stehen, wie sie sind.
3. Im Marketplace Facade Conductor öffnen, oben rechts die drei Punkte, deinstallieren. Mit HACS
   ebenso: Facade Conductor öffnen, die drei Punkte, „Entfernen“.
4. Home Assistant neu starten.

## Hilfe und Mitmachen

Fragen, Fehler und Ideen bitte als [Issue](https://github.com/SekaiMedia/FaCo/issues). Bei Fehlern
hilft die Diagnose: am Eintrag die drei Punkte, „Diagnose herunterladen“.

---

## English

One controller for shutters, curtains and windows in Home Assistant.

**Why:** Separate automations send commands room by room, overwrite each other and never
tell you why a shutter is where it is. Facade Conductor replaces them with a fixed priority per room:

1. Safety: alarm, smoke or power failure, then frost, storm and lockout protection at open doors
2. Manual mode
3. Window tilted or open, also in the rain
4. Your own situations, for example TV on or cinema mode
5. Sleep
6. Heat protection
7. Daily schedule

Whatever is higher up wins. Only situations give way: the room still closes at night, and sleep or heat
protection may darken it further.

The order is fixed, and so is the limit of 25 % during sleep. You can adjust:

- **Your own situations:** any entity, any state, with a fixed position or "hold".
- **Sleep and heat protection** are optional. Without a sleep sensor, weather or window direction they do
  not apply.
- **Positions, times and thresholds** have defaults you can change, positions also per room.

All rooms are decided in the same cycle, and shutters with the same
target start together. The entity "Reason" of each room tells you why it is where it is.

**What it looks like:** the overview shows each room with position, target and reason.

![Overview with eight rooms, each with position, target and reason such as heat protection or manual](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/overview-en.png)

Each room lists what it evaluates and what it reports itself.

![Living room page with the chosen entities and the sensors of Facade Conductor](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/room-en.png)

The daylight curve shows when and why day, dusk and night changed.

![Brightness of the last 24 hours with both thresholds and the changes to dusk, night and day](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/daylight-en.png)

Rain protection explains for each room why it applies or not.

![Reason per room, below it rain and wind of the last 24 hours with the times of rain protection](https://raw.githubusercontent.com/SekaiMedia/FaCo/main/docs/images/rain-en.png)

The pictures show an invented house.

**What it does:**

| Topic | What happens | Needs |
|---|---|---|
| **Day and night** | Opens and closes by time and sun position, with a sensor by brightness | nothing, for dark days an outdoor brightness sensor |
| **Heat** | Shades rooms on the sunny side, venetian blinds tilt their slats | weather with a daily forecast, window direction |
| **Evening cooling** | Keeps warm rooms open until night closing | room temperature |
| **Windows and doors** | Keeps a gap for ventilation and does not close in front of an open door | window contact |
| **Rain** | Leaves only a small gap at an open window | rain sensor, window contact |
| **Frost and storm** | Does not move in frost after rain, raises venetian blinds in a storm | rain and outdoor temperature, gusts for storms |
| **Sleep and alarm clock** | Darkens while someone sleeps and opens at the alarm time | sleep sensor, alarm time |
| **Alarm** | Moves all rooms to a fixed position on alarm, smoke or power failure | the triggering entity |
| **Vacation** | Moves each room slightly staggered so the house looks lived in | nothing |
| **Room climate** | Shows ventilation advice and mould risk | temperature and humidity, inside and outside |

There are also cover groups for the house, each floor and each room that listen to voice commands, and
messages as push or announcement, for example when a window is still open as you leave.

**Installation:**

You need Home Assistant 2026.9 or newer and shutters that can move to a position in percent. Shutters with
only open and close do not work.

[![Open Facade Conductor in Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=SekaiMedia&repository=FaCo&category=integration)

The button opens Facade Conductor directly in your Home Assistant. To do it by hand:

1. Go to Settings, Marketplace and search for "Facade Conductor".
2. Open Facade Conductor and install it. The setup opens afterwards; otherwise add the integration
   under Settings, Devices & services.
3. Set up the house. The only field is "Weather for heat protection (optional)": a weather entity with a
   daily forecast. If it stays empty, there is no heat protection for now.
4. Open "Facade Conductor" in the sidebar and add your rooms under "Rooms". Only administrators see this
   page.

Up to Home Assistant 2026.10 the Marketplace is called HACS: search for "Facade Conductor" there as
well, download it, restart Home Assistant and add the integration.

**New setups start in dry run.** Reasons and target positions are shown, but nothing moves by itself, so you
can test it next to existing automations. Messages already arrive, and if you operate one of Facade
Conductor's groups, it does move. When everything fits, switch the operating mode to "Automatic" on the page
in the sidebar or with the entity "Operating mode", and turn off the old automations for the same shutters.

**Updating:** install the update and restart Home Assistant. Your settings are kept.

**Versions and betas:** stable since `2026.11.0`. The number is the year and month of the release, not the
Home Assistant version it needs. A beta becomes stable after running for at least a week without
intervention, including with the new Home Assistant version of the month. To get betas:

- **From Home Assistant 2026.12:** open Facade Conductor in the Marketplace and confirm "Include
  pre-releases". If you exclude them again later, an installed beta stays until a newer stable version is out.
- **In 2026.11:** enable the "Pre-release" entity on the Facade Conductor device under Settings,
  Devices & services, Marketplace and turn it on.
- **With HACS:** enable "Show beta versions" and the "Pre-release" switch on the device.

**Settings:** all settings for house and rooms, with meaning and default: [docs/settings.md](docs/settings.md).

**Devices, entities and troubleshooting:** what works, which entities there are, what does not work
and what helps if something is wrong: [docs/help.md](docs/help.md).

**Actions for automations:**

| Action | Effect | Fields |
|---|---|---|
| `facade_conductor.pause` | Puts rooms into manual mode, until the next phase of the day or until `resume` | `entity_id` |
| `facade_conductor.resume` | Ends manual mode. Without `entity_id`, an alarm ends too, unless a detector is still triggered | `entity_id` |
| `facade_conductor.wake` | Ends night and sleep until noon, after noon for one hour at a time | `entity_id` |
| `facade_conductor.alarm` | Moves all rooms to a position, like a safety trigger | `position` |

- `entity_id` (optional): one entity per room, such as its "Manual" switch. Empty means all
  rooms. If one of them belongs to no room, the action stops with a message and changes nothing.
- `position` (optional): 0 is closed, 100 is open. Without a position the alarm ends.

Actions, too, only move shutters in the operating mode "Automatic".

**Heating:** each room with a window contact gets the sensor "Pause heating". It turns on when a
window or door has been open or tilted for 2 minutes and off as soon as it closes, in every operating mode.
A heating automation can use it like the [example above](#heizung-bei-offenem-fenster). That example always
switches to heating after closing, even if the thermostat was off before: add a condition if you turn the
heating off in summer. Mould risk is deliberately no reason to pause: less heating makes the coldest spot of
the wall damper.

**Removal:**

1. Adapt automations and scripts that use an action or entity of Facade Conductor.
2. Settings, Devices & services, Facade Conductor: open the three dots of the entry and choose
   "Delete". This removes rooms, entities, settings and the sidebar page. The shutters stay as they are.
3. Open Facade Conductor in the Marketplace, open the three dots in the top right corner and
   uninstall it. In HACS likewise: open Facade Conductor, the three dots, "Remove".
4. Restart Home Assistant.

**Help:** please open an [issue](https://github.com/SekaiMedia/FaCo/issues).

---

Eine Integration von HiiragiSensei @ [SekaiMedia](https://sekaimedia.de) ·
Lizenz: [Apache 2.0](LICENSE)
