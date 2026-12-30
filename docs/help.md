# Devices, entities and troubleshooting

[Deutsch](hilfe.md) · **English** · [Back to the README](../README.md#english)

## What works

| Device | Works | Note |
|---|---|---|
| Shutter with a position | yes | Any cover entity that can move to a position, from any manufacturer |
| Venetian blind | yes | With adjustable slats it also tilts against the sun, and it goes up in a storm |
| Curtain | yes | If its device class is "curtain": open during the day, closed in the evening, without a ventilation gap or heat protection |
| Shutter with only open and close | no | Facade Conductor always moves to a position |
| Cover group of Home Assistant | better not | Add the single shutters, matching targets still move at the same time |
| Window contact | yes | A contact with open and closed, a handle that knows tilted, or an additional tilt sensor |
| Sleep sensor | yes | A sensor or switch with on and off, or a plug with power measurement |
| Rain and wind | yes | Rain as intensity in mm/h or as a detector. A counter in mm does not work, it does not return to zero after the rain |

## Entities

Per room:

| Entity | Shows | Available |
|---|---|---|
| **Reason** | Why the shutter is where it is | always, under diagnostics |
| **Target position** | Where it should go, also in dry run | always, under diagnostics |
| **Next move** | Next start of the night or morning. Dusk depends on the light and is not included | with a shutter, under diagnostics |
| **Manual** | On while the automation leaves the room alone, at most until the next phase of the day and also across a restart. Turning it off hands the room back | always |
| **Shutters** | All shutters of the room together, also for voice | with a shutter |
| **Window** | Closed, tilted or open, as it counts for the decision | with a window contact |
| **Pause heating** | On when the window has been open for 2 minutes | with a window contact |
| **Sleep** | Whether the room currently counts as asleep | with a sleep sensor |
| **Ventilation advice** | Ventilate, cool, keep closed or no difference | with temperature and humidity in the room. It only has a value with outdoor temperature and humidity |
| **Mould risk** | At the coldest spot of the wall | with temperature and humidity in the room. It only has a value with the outdoor temperature |

For the house:

| Entity | Shows |
|---|---|
| **Operating mode** | Off, dry run or automatic |
| **Vacation** | Each room follows the daily schedule slightly staggered |
| **All shutters** | All rooms together, also for voice |
| **Shutters** with the name of the floor | All rooms of the floor, if Home Assistant knows the floor |

In automatic, moving one of these groups puts its rooms into manual mode. In dry run and when "Off" the groups
move as well, without manual mode.

## How often it decides

- Windows, doors, sleep, safety, situations, alarm clock and sun position take effect after 2 seconds.
- Temperature, brightness, wind and sleep by power measurement are read once a minute.
- Brightness counts as a 10 minute average, and a change must last 5 minutes, or 10 when the light varies a
  lot. Short clouds therefore move nothing.
- The weather forecast is fetched every 30 minutes, after an error every minute. Until then the last
  one from today counts.
- If a shutter does not arrive, the command is sent once more after a minute. If it does not respond
  for 15 minutes, it shows up in Repairs.

## When a sensor reports nothing

- **Windows and doors:** the last state counts for up to 10 minutes, for the moves too. After that the
  window counts as closed.
- **Smoke detectors and other triggers:** if one fails while it is triggered, the alarm stays until it
  reports again or the action `facade_conductor.resume` without `entity_id` ends it.
- **Persons:** unknown counts as at home. A person without a device does not count. Without such persons
  the house counts as occupied.
- **Outdoor temperature:** active frost protection stays until 12 hours after the last rain.
- **Temperature and humidity in the room or the outdoor temperature:** ventilation advice and mould risk are
  unavailable meanwhile.

## What leaves the house

Everything is calculated in your Home Assistant. Only what other services need goes out:

- Push messages usually use the push service of the Home Assistant app. They contain room and device names, and the
  name of the person when leaving.
- Announcements go to the service of the chosen speaker.
- Your weather integration fetches the forecast, and the map for the window direction loads map images.

## Examples

The entities are placeholders.

Report a risk of mould:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.bathroom_mould_risk
    to: high
    for: "06:00:00"
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: Risk of mould in the bathroom. Please heat and ventilate.
```

A button at the bed ends the night in the bedroom:

```yaml
triggers:
  - trigger: state
    entity_id: input_button.good_morning
actions:
  - action: facade_conductor.wake
    data:
      entity_id: switch.bedroom_manual
```

An example for heating with an open window is in the [README](../README.md#heizung-bei-offenem-fenster).

## Limitations

- **Moves by hand** are only noticed if the shutter reports another position afterwards. In the first
  2 minutes after a move of Facade Conductor, a movement counts as part of that move.
- **Frost protection** only remembers rain since the last start of Home Assistant.
- **Heat protection** needs a weather entity with a daily forecast and the window direction. It works with the
  position of the sun, not with actual sunshine: it does not know clouds, roofs, trees or neighbouring houses.
- **One area, one room:** there is one room per area of Home Assistant, and each shutter should only
  be in one room.
- **Compass:** measuring the window direction with the phone needs a secure connection (https). Otherwise use
  the map.
- **The page in the sidebar** is only visible to administrators.
- **Push messages** only reach phones with the Home Assistant app that are assigned to a person.
- **Once per Home Assistant:** a second house cannot be added.

## If something is wrong

| Problem | Look here |
|---|---|
| **Nothing moves** | Is the operating mode "Automatic"? A new setup starts in "Dry run". |
| **One room does not move** | The entity "Reason" tells you: end manual mode with its switch, frost protection waits until it thaws. Otherwise the minimum time of 20 minutes between two moves may still be running. |
| **A room keeps going into manual mode** | Usually an old automation or the manufacturer moves the same shutter. Turn it off. |
| **Entities are unavailable** | The operating mode is "Off", or no shutter of the room can be reached. "Manual" only exists in automatic. For ventilation advice and mould risk a reading is missing, often the outdoor one. |
| **No heat protection** | Weather chosen? Today's high above the threshold? Window direction set? Is the sun on this side right now? Does the log say "Wetterprognose" and "nicht lesbar" (forecast not readable)? |
| **Rain protection without rain, or the other way round** | Protection stays for a while after the last rain, dry means 15 minutes without rain. The page of the room has a sentence with the readings, the graph under Settings, Weather shows the last 24 hours. |
| **No push message** | Turn on the event under Settings, Messages. The person needs a phone with the app, under "When leaving" you can send a test message. |
| **Shutter in Repairs** | It has not responded for 15 minutes: check its power, radio and its own integration. |

If that does not help, please open an [issue](https://github.com/SekaiMedia/FaCo/issues) and attach
the diagnostics: Settings, Devices & services, Facade Conductor, the three dots of the entry,
"Download diagnostics". Persons and alarm clocks are redacted in it, **room names and entities are
not**. An issue is public, so look through the file first.
