# Geräte, Entitäten und Problemlösung

**Deutsch** · [English](help.md) · [Zurück zur README](../README.md)

## Was funktioniert

| Gerät | Geht | Bemerkung |
|---|---|---|
| Rollladen mit Positionsangabe | ja | Jede Cover-Entität, die sich auf eine Position fahren lässt, gleich von welchem Hersteller |
| Jalousie, Raffstore | ja | Mit einstellbaren Lamellen auch schräg bei Hitze, bei Sturm fahren sie hoch |
| Vorhang | ja | Wenn die Geräteklasse „Vorhang“ ist: tagsüber offen, abends zu, ohne Lüftungsspalt und ohne Hitzeschutz |
| Rollladen nur mit Auf und Zu | nein | Facade Conductor fährt immer auf eine Position |
| Cover-Gruppe von Home Assistant | besser nicht | Trage die einzelnen Rollläden ein, gleiche Ziele fahren trotzdem gleichzeitig |
| Fensterkontakt | ja | Ein Kontakt mit offen und zu, ein Griff mit gekippt oder ein zusätzlicher Kippsensor |
| Schlafsensor | ja | Ein Sensor oder Schalter mit an und aus, oder eine Steckdose mit Leistungsmessung |
| Regen und Wind | ja | Regen als Stärke in mm/h oder als Melder. Ein Zähler in mm geht nicht, er fällt nach dem Regen nicht auf null |

## Entitäten

Je Raum:

| Entität | Zeigt | Gibt es |
|---|---|---|
| **Grund** | Warum der Rollladen gerade so steht | immer, unter Diagnose |
| **Zielposition** | Wohin er soll, auch im Probelauf | immer, unter Diagnose |
| **Nächste Fahrt** | Nächster Nachtbeginn oder Morgen. Die Dämmerung hängt vom Licht ab und steht nicht dabei | mit Rollladen, unter Diagnose |
| **Handbetrieb** | An, solange die Automatik den Raum in Ruhe lässt, längstens bis zur nächsten Tagesphase und auch über einen Neustart hinweg. Ausschalten gibt ihn zurück | immer |
| **Rollläden** | Alle Rollläden des Raums zusammen, auch für Sprache | mit Rollladen |
| **Fenster** | Zu, gekippt oder offen, wie es in die Entscheidung eingeht | mit Fensterkontakt |
| **Heizung pausieren** | An, wenn das Fenster seit 2 Minuten offen ist | mit Fensterkontakt |
| **Schlafen** | Ob der Raum gerade als schlafend gilt | mit Schlafsensor |
| **Lüftungsempfehlung** | Lüften, kühlen, zu lassen oder egal | mit Temperatur und Feuchte im Raum. Einen Wert gibt es erst mit Temperatur und Feuchte draußen |
| **Schimmelrisiko** | An der kältesten Stelle der Wand | mit Temperatur und Feuchte im Raum. Einen Wert gibt es erst mit Temperatur draußen |

Fürs Haus:

| Entität | Zeigt |
|---|---|
| **Betriebsart** | Aus, Probelauf oder Automatik |
| **Urlaub** | Jeder Raum folgt dem Tagesablauf leicht versetzt |
| **Alle Rollläden** | Alle Räume zusammen, auch für Sprache |
| **Rollläden** mit Namen der Etage | Alle Räume der Etage, wenn Home Assistant die Etage kennt |

Wer in der Automatik über eine dieser Gruppen fährt, setzt die Räume in Handbetrieb. Im Probelauf und bei
„Aus“ fahren die Gruppen auch, dann ohne Handbetrieb.

## Wie oft gerechnet wird

- Fenster, Türen, Schlafen, Sicherheit, Situationen, Wecker und Sonnenstand wirken nach 2 Sekunden.
- Temperatur, Helligkeit, Wind und Schlafen über Leistungsmessung werden einmal in der Minute gelesen.
- Die Helligkeit zählt als Mittel über 10 Minuten, und ein Wechsel muss 5 Minuten gelten, bei stark
  schwankendem Licht 10. Kurze Wolken lösen deshalb keine Fahrt aus.
- Die Wettervorhersage wird alle 30 Minuten geholt, nach einem Fehler jede Minute. Bis dahin gilt die
  letzte von heute.
- Kommt ein Rollladen nicht an, geht der Befehl nach einer Minute noch einmal hinaus. Meldet er sich
  15 Minuten lang nicht, steht er bei den Reparaturen.

## Wenn ein Sensor nichts meldet

- **Fenster und Türen:** Bis zu 10 Minuten gilt der letzte Stand, auch für die Fahrten. Danach zählt das
  Fenster als zu.
- **Rauchmelder und andere Auslöser:** Fällt einer aus, während er ausgelöst hat, bleibt der Alarm bestehen,
  bis er sich wieder meldet oder die Aktion `facade_conductor.resume` ohne `entity_id` ihn beendet.
- **Personen:** Unbekannt zählt als zu Hause. Wer kein Gerät zugeordnet hat, zählt nicht mit. Ohne solche
  Personen gilt das Haus als bewohnt.
- **Außentemperatur:** Ein aktiver Frostschutz bleibt bis 12 Stunden nach dem letzten Regen.
- **Temperatur und Feuchte im Raum oder Temperatur draußen:** Lüftungsempfehlung und Schimmelrisiko sind so
  lange nicht verfügbar.

## Was das Haus verlässt

Gerechnet wird nur in deinem Home Assistant. Nach außen geht, was andere Dienste dafür brauchen:

- Push-Meldungen laufen meist über den Push-Dienst der Home-Assistant-App. Darin stehen Raum- und Gerätenamen,
  beim Verlassen auch der Name der Person.
- Durchsagen gehen an den Dienst des gewählten Lautsprechers.
- Deine Wetter-Integration ruft die Vorhersage ab, die Karte zum Festlegen der Fensterrichtung lädt
  Kartenbilder.

## Beispiele

Die Entitäten sind Platzhalter.

Schimmelgefahr melden:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.bad_schimmelrisiko
    to: high
    for: "06:00:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.mein_handy
    data:
      message: Im Bad droht Schimmel. Bitte heizen und lüften.
```

Ein Taster am Bett beendet die Nacht im Schlafzimmer:

```yaml
triggers:
  - trigger: state
    entity_id: input_button.guten_morgen
actions:
  - action: facade_conductor.wake
    data:
      entity_id: switch.schlafzimmer_handbetrieb
```

Für die Heizung bei offenem Fenster steht ein Beispiel in der [README](../README.md#heizung-bei-offenem-fenster).

## Grenzen

- **Von Hand gefahren** erkennt Facade Conductor nur, wenn der Rollladen danach eine andere Position
  meldet. In den ersten 2 Minuten nach einer eigenen Fahrt zählt eine Bewegung als Teil dieser Fahrt.
- **Frostschutz** merkt sich Regen nur seit dem letzten Start von Home Assistant.
- **Hitzeschutz** braucht eine Wetter-Entität mit Tagesvorhersage und die Fensterrichtung. Er rechnet mit
  dem Sonnenstand, nicht mit der Sonne am Fenster: Wolken, Dächer, Bäume und Nachbarhäuser kennt er nicht.
- **Ein Bereich, ein Raum:** Je Bereich von Home Assistant gibt es einen Raum, und jeder Rollladen
  sollte nur in einem Raum stehen.
- **Kompass:** Die Fensterrichtung lässt sich nur über eine sichere Verbindung (https) mit dem Handy messen.
  Sonst hilft die Karte.
- **Die Seite in der Seitenleiste** sehen nur Administratoren.
- **Push** kommt nur auf Handys mit der Home-Assistant-App, die einer Person zugeordnet sind.
- **Einmal je Home Assistant:** Ein zweites Haus lässt sich nicht anlegen.

## Wenn etwas nicht stimmt

| Problem | Schau hier |
|---|---|
| **Es fährt nichts** | Steht die Betriebsart auf „Automatik“? Neu eingerichtet ist es „Probelauf“. |
| **Ein Raum fährt nicht** | Die Entität „Grund“ sagt es: „Handbetrieb“ beendest du mit dem Schalter, „Frostschutz“ wartet, bis es taut. Sonst kann der Mindestabstand von 20 Minuten noch laufen. |
| **Ein Raum geht ständig in Handbetrieb** | Meist fährt eine alte Automation oder der Hersteller denselben Rollladen. Schalte sie aus. |
| **Entitäten sind nicht verfügbar** | Die Betriebsart ist „Aus“, oder kein Rollladen des Raums ist erreichbar. „Handbetrieb“ gibt es nur in der Automatik. Bei Lüftungsempfehlung und Schimmelrisiko fehlt ein Messwert, oft der von draußen. |
| **Kein Hitzeschutz** | Wetter gewählt? Höchstwert über der Schwelle? Fensterrichtung gesetzt? Steht die Sonne gerade auf dieser Seite? Steht im Protokoll, dass die Wetterprognose nicht lesbar ist? |
| **Regenschutz, obwohl es nicht regnet, oder umgekehrt** | Der Schutz bleibt nach dem letzten Regen noch eine Weile, trocken heißt 15 Minuten ohne Regen. Auf der Seite des Raums steht ein Satz mit den Messwerten, der Graph unter Einstellungen, Wetter zeigt die letzten 24 Stunden. |
| **Keine Push-Meldung** | Unter Einstellungen, Meldungen den Anlass einschalten. Die Person braucht ein Handy mit der App, unter „Beim Verlassen“ lässt sich eine Testmeldung schicken. |
| **Rollladen bei den Reparaturen** | Er meldet sich seit 15 Minuten nicht: Strom, Funk und seine eigene Integration prüfen. |

Hilft das nicht, öffne bitte ein [Issue](https://github.com/SekaiMedia/FaCo/issues) und hänge die
Diagnose an: Einstellungen, Geräte und Dienste, Facade Conductor, am Eintrag die drei Punkte,
„Diagnose herunterladen“. Personen und Wecker sind darin geschwärzt, **Raumnamen und Entitäten
nicht**. Ein Issue ist öffentlich, sieh die Datei vorher durch.
