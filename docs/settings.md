# Settings

[Deutsch](einstellungen.md) · **English** · [Back to the README](../README.md#english)

Everything is on the "Facade Conductor" page in the sidebar: the house under "Settings", each room
under "Rooms". The essentials can also be changed under Settings, Devices & services, Facade
Conductor with "Configure". Positions are percentages: 0 is closed, 100 is open.

## Operating mode

| Setting | Meaning |
|---|---|
| **Off** | Nothing moves and no messages are sent. "Pause heating", ventilation advice and mould risk keep working. |
| **Dry run** | Calculates, shows and sends messages, but moves nothing by itself. Default after setup. |
| **Automatic** | Controls the shutters. |

If you operate one of Facade Conductor's cover groups yourself, it moves in every operating mode.

## House

### Daily schedule

| Setting | Meaning | Default |
|---|---|---|
| **Morning from** | From then on rooms open as soon as it is light | 07:00 |
| **Night from** | From then on rooms close | 23:00 |
| **Day** | Position in daylight | 100 % |
| **Dark day** | Position when it is dark although the sun is at least 5° high. Needs the daylight sensor | empty, like dusk |
| **Dusk** | Position when it gets dark in the evening, and in the morning before it gets light | 25 % |
| **Night** | Position after night closing | 0 % |

### Daylight

| Setting | Meaning | Default |
|---|---|---|
| **Outdoor daylight sensor** | Brightness outdoors. Without a sensor the sun position counts | empty |
| **Dark below (lx)** | Below this it counts as dark | 2500 |
| **Light above (lx)** | Above this it counts as light, must be higher than "Dark below" | 4000 |

### Vacation

| Setting | Meaning | Default |
|---|---|---|
| **Vacation on now** | Each room follows the schedule up to 20 minutes later and differs by up to 10 % during the day and at dusk | off |
| **Automatically when everyone has been away this many hours (0 = switch only)** | Vacation starts by itself | 0 |

### Windows

| Setting | Meaning | Default |
|---|---|---|
| **Window tilted** | The shutter stays open at least this far | 25 % |
| **Window fully open** | The shutter opens this far. At night and during sleep "Window tilted" applies instead, except at doors with lockout protection | 100 % |

### Heat protection

| Setting | Meaning | Default |
|---|---|---|
| **Weather with forecast** | Provides today's high. Without weather there is no heat protection | from setup |
| **Hot day from (°C)** | If the high is above this, heat protection applies | 23 |
| **Heat protection** | Position of the rooms on the side the sun is on, up to 45° beside the window direction. Venetian blinds go all the way down and tilt their slats | 70 % |

### Weather: frost, rain, wind

Sensors may also measure in °F, in/h, m/s or mph, Facade Conductor converts them. The thresholds are
always in °C, mm/h and km/h.

| Setting | Meaning | Default |
|---|---|---|
| **Outdoor temperature** | For frost protection, evening cooling and room climate. If it rained in the last 12 hours, nothing moves at 0 °C or colder until it is above 1 °C. Only safety triggers still move | empty |
| **Outdoor humidity** | For the ventilation advice | empty |
| **Rain** | Rain rate, for example in mm/h, or a rain detector, for frost and rain protection | empty |
| **Rain protection from rain rate (mm/h)** | From this rate on, protection applies to a tilted window. A fully open one is protected in any rain | 2.5 |
| **Wind direction** | Rain only counts when it blows at the window | empty |
| **Wind speed** | Wind speed, not the gusts | empty |
| **Rain blows in from wind speed (km/h)** | Below this, rain falls straight down. 0 means the wind does not count | 5 |
| **Rain gap** | Position when rain blows into an open window. Doors with lockout protection stay open, a message is available instead | 10 % |
| **Gusts** | For venetian blinds | empty |
| **Raise from (km/h)** | Venetian blinds go up from these gusts and stay up until it has been calmer for 10 minutes | 50 |
| **Slats during heat protection (%)** | Slat position in the heat | 50 |

### Safety

Triggers such as an alarm system, smoke detector or power failure move all rooms before anything else: also
in frost and **also in front of an open door**. Entering 0 for "House empty" can therefore lock someone out
on the terrace. Per trigger:

| Setting | Meaning |
|---|---|
| **When** | The entity |
| **States, separated by commas** | When it triggers, such as `on` or `triggered` |
| **Someone home** | Position then, empty means do nothing |
| **House empty** | Position then, empty means do nothing |

### When leaving

| Setting | Meaning | Default |
|---|---|---|
| **Warn when the last person leaves and something is still open** | Push after 2 minutes to the person leaving. If a door is still open after 7 minutes and nobody answered, everyone else gets it | on |
| **Watched doors and windows** | Only what should be closed when leaving | none |
| **Household** | Who counts and gets messages | all persons |

### Messages

Each occasion can be chosen as push and as announcement. Default: push for "unreachable", nothing else.
Announcements stay silent at night and while someone sleeps, push messages always arrive.

| Setting | Meaning | Default |
|---|---|---|
| **Shutter unreachable for 15 minutes** | A shutter does not respond | push |
| **Room switches to manual mode** | Someone moved it by hand | off |
| **Safety trigger moves the shutters** | The only announcement also made at night and during sleep | off |
| **Rain on an open door or window** | Rain blows in | off |
| **Window open long in the cold, or too hot outside** | Air or close | off |
| **Alarm armed, but something still open** | When arming | off |
| **Humid for long, muggy with open window, mould risk** | Room climate | off |
| **Speaker for rooms without their own** | Where announcements go otherwise. Safety and "Alarm armed" are only announced here, without it they stay silent | empty |
| **Alarm system** | For the message when arming | empty |
| **Cold below (°C)** | From when an open window counts as cold | 12 |

### Voice control

| Setting | Meaning | Default |
|---|---|---|
| **whole house**, **per floor**, **per room** | Which groups are created as covers | all three |
| **Voice names** | Further names per group that Assist listens to | empty |

### Movement

| Setting | Meaning | Default |
|---|---|---|
| **Minimum time between two moves (minutes)** | Prevents back and forth. Safety, manual mode and open windows never wait, nor does shading in the heat | 20 |

## Room

A new room starts with its area. Facade Conductor suggests shutters and window contact.

| Setting | Meaning | Default |
|---|---|---|
| **Shutters and curtains** | What this room moves, several in sync | from the area |
| **Window contact** | Contact, handle or contact with three states | from the area |
| **Tilt sensor, optional** | Separate sensor for tilted | empty |
| **Contact open means** | Whether a simple contact means tilted or fully open | tilted |
| **Shutter in front of a door (lockout protection)** | With the door open, the shutter never goes below "Window fully open", even at night and in the rain. Exception: safety triggers | on if the contact is a door |
| **Situations** | While an entity has a state, the room holds or moves to a fixed position. "Night" still applies at night, sleep and heat protection darken further | none |
| **Window faces** | Direction for heat and rain protection, also by map or phone compass | not set |
| **Corner room: direction per shutter** | Degrees if a window faces elsewhere | like the room |
| **Room temperature** | For evening cooling and room climate | empty |
| **Keep open from (°C)** | If it is this warm in the evening, the shutter stays open to cool down, until "Night from" | 24 |
| **Only keep open when it is cooler outside** | Needs the outdoor temperature | off |
| **Humidity in the room** | For ventilation advice and mould risk | empty |
| **Wall insulation** | 0.3 to 1, less for poorly insulated old buildings | 0.7 |
| **Sensor on the wall, optional** | Measures the coldest spot, replaces the estimate | empty |
| **Detect sleep** | While on or drawing power, the shutter is at most 25 % open and curtains are closed. This value is fixed | empty |
| **Asleep from (watts)** | Only with a power sensor | 5 |
| **Awake only after (minutes)** | Getting up briefly does not wake the room | at once |
| **Sleep does not apply here from** … **until** | Period in which sleep does not count | empty |
| **Alarm time** | Ends night and sleep until noon. If the alarm belongs to a person's phone, it only counts while they are home | empty |
| **Lead time (minutes)** | Open this much earlier | 0 |
| **If it is still dark then** | Open a gap or wait until it is light | open a gap |
| **Speaker** | Where announcements for this room go | like the house |
| **Positions in this room** | Only what should differ here | like the house |
