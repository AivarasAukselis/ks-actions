# Live Activity

A native dashboard card for [Kiosk Satellite](https://github.com/jxlarrea/kiosk-satellite) that answers two questions at a glance: **what is running now**, and **what needs attention**.

- **Running now**: dishwashers, washing machines, dryers, ovens, timers, vacuums and anything else you add, each with a progress ring, its phase and program, the time left and when it will be ready. Finished appliances stay until you tap **Done** or empty them.
- **All quiet**: when nothing runs, the card says so, with the last thing that finished.
- **Needs attention**: problem sensors and low batteries, newest first. Tap one and the card shows its details: your notes, its device and area, how long it has been wrong, and for batteries, which ones to buy, with a **Batteries replaced** button.

It finds the entities in Home Assistant by itself. No YAML and no per-appliance setup.

![A mock of the card](docs/mock.png)

*The picture is an HTML mock of the card in a dark skin's colors. On the kiosk Kiosk Satellite draws it in your dashboard's skin, with the built-in tiles' disc and type sizes.*

## What it finds

| Section | Found automatically | Shows |
| --- | --- | --- |
| Running now | **Appliances**: a sensor whose state is a program state such as `Run`, `in_use`, `DelayedStart`, `Pause`, `ActionRequired` or `Finished`. It is recognized by its name (`*_operation_state`, `*_machine_state`, `*_current_status`, `*_program_state` and similar) or by an `options` list containing a running state. That covers Home Connect (core and custom), Miele, LG ThinQ and others | Progress, time left and ready time, phase, program, device |
| | The appliance's other entities, from the same device, or from the same name prefix when there is no device: `*progress*`, `*remaining*`, `*finish*`, `*phase*`, `*program*` | |
| | One row per device: a device with several status sensors, such as a hob with one per cooking zone, shows once, from its own sensor or else a running zone's | |
| | **Timers** while active or paused | Countdown, duration |
| | **Vacuums and lawn mowers** while cleaning, mowing, returning, paused or in error | Battery |
| | **Running binary sensors** (off by default: often busy) | Running since |
| Needs attention | **Problem binary sensors** while on | What is wrong (from attributes such as `issues`), device, model, area, since, the sensor's other attributes |
| | **Battery binary sensors** while on, including Battery Notes' `*_battery_plus_low` | Battery type and quantity, level, last replaced, Battery Notes' note |

An appliance that Home Assistant still reports as running, but that stopped updating, is hidden: an hour after it should have been ready, or after 12 hours without an update when it has no finish time.

When a device has both its own battery-low sensor and Battery Notes', the card shows it once, with Battery Notes' details.

Time left accepts all common forms: a finish timestamp, a remaining time as a timestamp, or a number in s, min, h or d (minutes when it has no unit). A remaining time in hours, such as `1.25`, becomes `1h 15m` and counts down every minute.

## Reading the card

Items look like the built-in tiles: an icon on a tinted disc, the name, and the state as grey text. Running items have a thin progress bar under their state and the time left on the right.

| State | Disc | State text |
| --- | --- | --- |
| Running | Your skin's primary color | Running (or Cleaning, Mowing, Charging...), the phase and program |
| Delayed start | Grey | Delayed start |
| Paused | Amber, with the time that was left | Paused |
| Needs attention | Red | Needs attention or Error |
| Finished | Green, with **Done** | Finished, and how long ago |

Problems are red and low batteries amber.

Each section shows up to **Items per section** items, then a **+N more** row. Tap an item and the card shows its details in place of the sections; tap a section's title or **+N more** for the full list. The arrow, or two minutes without a tap, brings the sections back. The card is as tall as what it shows, so it is small when all is quiet.

## Requirements

- **Kiosk Satellite 2026.12.10 or newer**, with a native dashboard. The card sizes itself to its content and asks before marking batteries replaced; both need 2026.12.10. Older releases refuse the plugin.
- Home Assistant. Battery Notes is optional, for battery types and the **Batteries replaced** button.

## Installation

[![Install in Kiosk Satellite](https://kiosksatellite.com/img/badges/plugin-add.svg)](https://kiosksatellite.com/redirect/plugin/?repository=AivarasAukselis/ks-actions)

Or, in Kiosk Satellite:

1. Open **Settings > Plugin Manager** and turn on **Enable Plugins**.
2. Choose **Add plugin**, paste `https://github.com/AivarasAukselis/ks-actions` and choose **Preview**.
3. Review the plugin, choose **Trust and install**, then turn it on.

Then edit a native dashboard, choose **Add card** and pick **Live activity** under Information.

Kiosk Satellite installs the latest stable release. A new version in `kiosk-satellite-plugin.json`, pushed to `main` with its section in [CHANGELOG.md](CHANGELOG.md), is published by the **Publish release** workflow; see [Releases](#releases). Every push also builds a ZIP you can download from the run under [Actions](https://github.com/AivarasAukselis/ks-actions/actions) and install with **Plugin Manager > Developer Tools > Install from ZIP**.

## Settings

### Plugin settings (Plugin Manager)

These apply to every Live activity card on the kiosk.

| Setting | Default | Meaning |
| --- | --- | --- |
| Appliances | On | Find appliances by their program state |
| Timers | On | Timer helpers while they run or are paused |
| Vacuums and mowers | On | While they clean, mow, return or report an error |
| Running sensors | Off | Binary sensors of the running class |
| Other activities | None | Anything else: a name, an icon, a state entity, the states that count as live (such as `charging`; empty means anything but off, idle, standby, unknown or unavailable), and optional progress, time left and detail entities |
| Problem sensors | On | Problem binary sensors while on |
| Low batteries | On | Battery-low sensors, with Battery Notes details when present |
| Notes | None | A note per entity, shown when you tap it: what to do, what to buy, where it is |
| Never show | None | Entities the card leaves out wherever it finds them |

### Card settings

| Setting | Default | Meaning |
| --- | --- | --- |
| Title | None | A heading over the card |
| Show what is running | On | The Running now section and the quiet state |
| Show what needs attention | On | The Needs attention section |
| Items per section | 4 | How many items each section shows before **+N more** |
| Say when all is quiet | On | The All quiet / Nothing running line when nothing runs |

Two cards with different switches make a Running now card and a Needs attention card.

## How it works

The plugin talks only to your Home Assistant, through Kiosk Satellite's connection and token, and sends nothing anywhere else.

1. **Discovery** renders `assets/templates/discover.jinja` once, and again every 10 minutes and when settings change. It walks the sensor, binary sensor, timer, vacuum and lawn mower domains and returns entity IDs only. It is not kept subscribed, so Home Assistant does not re-render it on every state change in the house.
2. **Live** subscribes to `assets/templates/live.jinja` with those IDs. Home Assistant renders it again only when one of them changes, and it returns only what is live or wrong, with device, area and Battery Notes details.
3. The plugin turns those rows into the card's data. The card counts down and fills the rings itself each minute, without asking Home Assistant.

Taps run the plugin's `toggle`, `back`, `dismiss` and `replace` commands through `ks://plugin/live-activity/...` links; **Batteries replaced** asks with Kiosk Satellite's confirmation first. The **refresh** command looks for new entities at once; it can be mapped to a gesture or a dashboard button.

The plugin's page in Plugin Manager shows how many appliances, timers, problem and battery sensors it watches, or what went wrong.

## Troubleshooting

| What you see | Check |
| --- | --- |
| Looking for what is running… stays | The plugin is off, or Kiosk Satellite cannot reach Home Assistant |
| An appliance never shows | Its status sensor's name or options don't match. Add it under **Other activities** |
| A running appliance is missing | The plugin's page in Plugin Manager names it when it stopped updating. Reload its integration in Home Assistant |
| Something shows that you don't care about | Add it under **Never show** |
| No time left | The appliance has no remaining or finish entity, or it is named differently. Set **Time left or finish time** in **Other activities** |

## Development

```sh
pip install jinja2
python3 tools/test.py          # manifest checks, card template, Home Assistant templates, JVM tests
python3 tools/card_template.py # writes assets/cards/live-activity.json from its Python source
python3 tools/build.py         # builds dist/live-activity-<version>.zip (needs Android build-tools)
```

`tools/test_templates.py` renders both Home Assistant templates with Jinja2 against a small stand-in for Home Assistant. Its fixtures are a Home Connect dishwasher and washer, a Miele dryer, Battery Notes, a timer and a vacuum. It writes the live rows to `tests/fixtures/live.json`, which the Java tests read, so both sides of the template are tested with the same data.

| File | Role |
| --- | --- |
| `assets/templates/discover.jinja` | Finds the entities |
| `assets/templates/live.jinja` | Reports what is live or wrong |
| `tools/card_template.py` | Source of the card's template, `assets/cards/live-activity.json` |
| `src/liveactivity/Hub.java` | Subscriptions, commands, card data |
| `src/liveactivity/Presenter.java` | Rows to activities and problems: states, time left, progress, details, notes |

## Releases

1. Set the new `version` in `kiosk-satellite-plugin.json`, such as `1.2.0`.
2. Add `## v1.2.0 - date` to `CHANGELOG.md` with what changed. It becomes the release notes Kiosk Satellite shows before an update.
3. Push to `main`. **Publish release** runs the tests, builds the package, tags the commit `v1.2.0` and publishes the release with the manifest, ZIP and checksum. A push that keeps the version publishes nothing.

A release published by hand still works: **Release** (`build.yml`) builds and attaches the package to it.

## Author

Aivaras Aukselis ([@AivarasAukselis](https://github.com/AivarasAukselis)).

## License

Copyright 2026 Aivaras Aukselis. Licensed under the [Apache License 2.0](LICENSE).

The SDK interfaces in `sdk/` and most of the build tooling in `tools/` and `.github/workflows/` come from [Kiosk Satellite Plugins](https://github.com/jxlarrea/kiosk-satellite-plugins) by Xavier Larrea and Kiosk Satellite contributors, also under Apache-2.0. [NOTICE](NOTICE) lists each reused file and which ones were changed. The SDK interfaces are only compiled against and are not part of the plugin package.

This is an independent plugin for [Kiosk Satellite](https://github.com/jxlarrea/kiosk-satellite), which has its own license. It is not affiliated with Kiosk Satellite, Home Assistant, Battery Notes, Home Connect, BSH or Miele.
