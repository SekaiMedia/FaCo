# Einstellungen

**Deutsch** · [English](settings.md) · [Zurück zur README](../README.md)

Alles steht auf der Seite „Facade Conductor“ in der Seitenleiste, für das Haus unter „Einstellungen“
und für jeden Raum unter „Räume“. Das Wichtigste lässt sich auch unter Einstellungen, Geräte und
Dienste, Facade Conductor bei „Konfigurieren“ ändern. Positionen sind Prozent: 0 ist zu, 100 ist offen.

## Betriebsart

| Einstellung | Bedeutung |
|---|---|
| **Aus** | Es fährt nichts, und es kommen keine Meldungen. „Heizung pausieren“, Lüftungsempfehlung und Schimmelrisiko arbeiten weiter. |
| **Probelauf** | Rechnet, zeigt an und meldet, fährt aber nichts von selbst. Vorgabe nach der Einrichtung. |
| **Automatik** | Steuert die Rollläden. |

Bedienst du selbst eine der Rollladen-Gruppen von Facade Conductor, fährt sie in jeder Betriebsart.

## Haus

### Tagesablauf

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Morgens ab** | Ab dann öffnen die Räume, sobald es hell ist | 07:00 |
| **Nachts ab** | Ab dann schließen die Räume | 23:00 |
| **Tag** | Position bei Tageslicht | 100 % |
| **Dunkler Tag** | Position, wenn es dunkel ist, obwohl die Sonne mindestens 5° hoch steht. Braucht den Tageslicht-Sensor | leer, also wie Dämmerung |
| **Dämmerung** | Position, wenn es abends dunkel wird, und morgens vor dem Hellwerden | 25 % |
| **Nacht** | Position nach der Nachtschließung | 0 % |

### Tageslicht

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Tageslicht-Sensor draußen** | Helligkeit im Freien. Ohne Sensor zählt der Sonnenstand | leer |
| **Dunkel unter (lx)** | Darunter gilt es als dunkel | 2500 |
| **Hell über (lx)** | Darüber gilt es als hell, muss größer sein als „Dunkel unter“ | 4000 |

### Urlaub

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Urlaub jetzt an** | Jeder Raum folgt dem Tagesablauf bis zu 20 Minuten später und steht tagsüber und in der Dämmerung bis zu 10 % anders | aus |
| **Automatisch, wenn alle so viele Stunden weg sind (0 = nur per Schalter)** | Urlaub beginnt von selbst | 0 |

### Fenster

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Fenster gekippt** | So weit bleibt der Rollladen mindestens offen | 25 % |
| **Fenster ganz offen** | So weit fährt der Rollladen auf. Nachts und beim Schlafen gilt stattdessen „Fenster gekippt“, außer an Türen mit Aussperrschutz | 100 % |

### Hitzeschutz

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Wetter mit Vorhersage** | Liefert den Höchstwert für heute. Ohne Wetter kein Hitzeschutz | aus der Einrichtung |
| **Heißer Tag ab (°C)** | Liegt der Höchstwert darüber, gilt Hitzeschutz | 23 |
| **Hitzeschutz** | Position der Räume, auf deren Seite gerade die Sonne steht, bis 45° neben der Fensterrichtung. Jalousien fahren ganz herunter und stellen die Lamellen schräg | 70 % |

### Wetter: Frost, Regen, Wind

Sensoren dürfen auch in °F, in/h, m/s oder mph messen, Facade Conductor rechnet um. Die Schwellen stehen
immer in °C, mm/h und km/h.

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Außentemperatur** | Für Frostschutz, Abendkühlung und Raumklima. Hat es in den letzten 12 Stunden geregnet, fährt bei 0 °C oder kälter nichts, bis es über 1 °C warm ist. Nur Sicherheits-Auslöser fahren trotzdem | leer |
| **Außenfeuchte** | Für die Lüftungsempfehlung | leer |
| **Regen** | Regenstärke, etwa in mm/h, oder ein Regenmelder, für Frost- und Regenschutz | leer |
| **Regenschutz ab Regenstärke (mm/h)** | Ab dieser Stärke gilt der Schutz bei gekipptem Fenster. Bei ganz offenem gilt er bei jedem Regen | 2,5 |
| **Windrichtung** | Regen zählt nur, wenn er auf das Fenster weht | leer |
| **Windstärke** | Windgeschwindigkeit, nicht die Böen | leer |
| **Regen weht herein ab Windgeschwindigkeit (km/h)** | Darunter fällt der Regen senkrecht. 0 heißt, der Wind zählt nicht | 5 |
| **Regenspalt** | Position, wenn Regen ins offene Fenster weht. Türen mit Aussperrschutz bleiben offen, dort kommt auf Wunsch eine Meldung | 10 % |
| **Böen** | Für Jalousien und Raffstores | leer |
| **Hochfahren ab (km/h)** | Ab diesen Böen fahren Jalousien hoch und bleiben oben, bis es 10 Minuten ruhiger war | 50 |
| **Lamellen bei Hitzeschutz (%)** | Stellung der Lamellen bei Hitze | 50 |

### Sicherheit

Auslöser wie Alarmanlage, Rauchmelder oder Stromausfall fahren alle Räume, vor allem anderen: auch bei
Frost und **auch vor einer offenen Tür**. Wer bei „Haus leer“ 0 einträgt, kann also jemanden auf der
Terrasse aussperren. Je Auslöser:

| Einstellung | Bedeutung |
|---|---|
| **Wenn** | Die Entität |
| **Zustände, mit Komma getrennt** | Wann sie auslöst, etwa `on` oder `triggered` |
| **Jemand zu Hause** | Position dann, leer heißt nichts tun |
| **Haus leer** | Position dann, leer heißt nichts tun |

### Beim Verlassen

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Warnen, wenn die letzte Person geht und noch etwas offen ist** | Push nach 2 Minuten an die Person, die geht. Ist nach 7 Minuten noch eine Tür offen und keine Antwort da, bekommen ihn alle anderen | an |
| **Überwachte Türen und Fenster** | Nur was beim Gehen zu sein soll | keine |
| **Haushalt** | Wer zählt und Meldungen bekommt | alle Personen |

### Meldungen

Jeder Anlass lässt sich einzeln als Push und als Durchsage wählen. Vorgabe: Push bei „nicht
erreichbar“, sonst nichts. Durchsagen schweigen nachts und solange jemand schläft, Push kommt immer.

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Rollladen 15 Minuten nicht erreichbar** | Ein Rollladen meldet sich nicht | Push |
| **Raum geht in Handbetrieb** | Jemand hat von Hand gefahren | aus |
| **Sicherheits-Auslöser fährt die Rollläden** | Als einzige Durchsage auch nachts und beim Schlafen | aus |
| **Regen auf offene Tür oder offenes Fenster** | Es weht herein | aus |
| **Fenster lange offen bei Kälte, oder draußen zu heiß** | Lüften oder schließen | aus |
| **Alarm scharf, aber noch etwas offen** | Beim Scharfschalten | aus |
| **Lange feucht, schwül bei offenem Fenster, Schimmelgefahr** | Raumklima | aus |
| **Lautsprecher für Räume ohne eigenen** | Wo Durchsagen sonst ankommen. Sicherheit und „Alarm scharf“ sagt nur dieser an, ohne ihn bleiben sie stumm | leer |
| **Alarmanlage** | Für die Meldung beim Scharfschalten | leer |
| **Kalt unter (°C)** | Ab wann ein offenes Fenster als Kälte zählt | 12 |

### Sprachsteuerung

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **ganzes Haus**, **je Etage**, **je Raum** | Welche Gruppen als Rollläden angelegt werden | alle drei |
| **Sprachnamen** | Weitere Namen je Gruppe, auf die Assist hört | leer |

### Fahrverhalten

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Mindestabstand zwischen zwei Fahrten (Minuten)** | Verhindert Hin und Her. Sicherheit, Handbetrieb und offene Fenster warten nie, Abdunkeln bei Hitze auch nicht | 20 |

## Raum

Ein neuer Raum beginnt mit seinem Bereich. Facade Conductor schlägt Rollläden und Fensterkontakt
vor.

| Einstellung | Bedeutung | Vorgabe |
|---|---|---|
| **Rollläden und Vorhänge** | Was dieser Raum fährt, mehrere im Gleichlauf | aus dem Bereich |
| **Fensterkontakt** | Kontakt, Griff oder Kontakt mit drei Zuständen | aus dem Bereich |
| **Kippsensor, optional** | Eigener Sensor für gekippt | leer |
| **Kontakt offen bedeutet** | Ob ein einfacher Kontakt gekippt oder ganz offen meint | gekippt |
| **Rollladen vor einer Tür (Aussperrschutz)** | Bei offener Tür fährt der Rollladen nie unter „Fenster ganz offen“, auch nachts und bei Regen. Ausnahme: Sicherheits-Auslöser | an, wenn der Kontakt eine Tür ist |
| **Situationen** | Solange eine Entität einen Zustand hat, hält der Raum oder fährt auf eine feste Position. Nachts gilt trotzdem „Nacht“, Schlafen und Hitzeschutz dunkeln weiter ab | keine |
| **Fenster zeigt nach** | Richtung für Hitze- und Regenschutz, auch per Karte oder Handy-Kompass | keine Angabe |
| **Eckzimmer: Richtung je Rollladen** | Gradzahl, wenn ein Fenster woandershin zeigt | wie der Raum |
| **Temperatur im Raum** | Für Abendkühlung und Raumklima | leer |
| **Offen lassen ab (°C)** | Ist es abends so warm, bleibt der Rollladen zum Abkühlen offen, bis „Nachts ab“ | 24 |
| **Nur offen lassen, wenn es draußen kühler ist** | Braucht die Außentemperatur | aus |
| **Feuchte im Raum** | Für Lüftungsempfehlung und Schimmelrisiko | leer |
| **Dämmung der Wand** | 0,3 bis 1, schlecht gedämmte Altbauten weniger | 0,7 |
| **Sensor an der Wand, optional** | Misst die kälteste Stelle, ersetzt die Schätzung | leer |
| **Schlafen erkennen** | Solange an oder unter Strom, steht der Rollladen höchstens 25 % offen, Vorhänge sind zu. Dieser Wert ist fest | leer |
| **Schläft ab (Watt)** | Nur bei einem Leistungssensor | 5 |
| **Wach erst nach (Minuten)** | Kurzes Aufstehen weckt den Raum nicht | sofort |
| **Schlafen gilt hier nicht ab** … **bis** | Zeitraum, in dem Schlafen nicht zählt | leer |
| **Weckzeit** | Beendet Nacht und Schlafen bis mittags. Gehört der Wecker zum Handy einer Person, zählt er nur, wenn sie zu Hause ist | leer |
| **Vorlauf (Minuten)** | So viel früher öffnen | 0 |
| **Ist es dann noch dunkel** | Spalt öffnen oder warten, bis es hell ist | Spalt öffnen |
| **Lautsprecher** | Wo Durchsagen für diesen Raum ankommen | wie im Haus |
| **Positionen in diesem Raum** | Nur was hier anders sein soll | wie im Haus |
