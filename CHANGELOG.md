# Changelog

Each version's section becomes its release notes, which Kiosk Satellite shows before an update.

## v1.1.3 - 2026-12-22

- **No more appliances stuck on Running**: when Home Assistant keeps an appliance's last state for days, such as a dishwasher that lost its connection during a program, the card hides it an hour after it should have been ready, or after 12 hours without any update when it has no finish time. The plugin's page in Plugin Manager names what is hidden.
- **Readable issues**: tapping a problem lists each of its issues with a title and its whole text, in place of one cut-off line of code. Other long details wrap too.
- **What is wrong, in the list**: a problem's line starts with its first issue, such as "Measurement stuck · Attic", and names no longer repeat "Needs attention".

## v1.1.2 - 2026-12-10

- **One row per appliance**: a device with several status sensors, such as a hob with one for each cooking zone, showed once for every sensor that was running. It now shows once, from its own status or else a running zone's, with that sensor's own progress, time left and program.
- **No full bar without a countdown**: a hob in power level mode reports 100% while it cooks, which drew a full bar. A running appliance at 100% with no time left now shows none.

## v1.1.1 - 2026-12-09

- **No more empty space** above and below the items: hidden parts of the card left their spacing behind.
- **Looks like your other cards**: items are laid out as the built-in tiles, with the skin's disc, a semibold name and the state as grey text, a thin progress bar under it in place of the ring and badge, and buttons filled like the climate card's.

## v1.1.0 - 2026-12-09

Needs Kiosk Satellite 2026.12.10 or newer.

- **Details in the card.** Tap an item and the card shows its details in place of the sections: your notes, device, area, how long, and for low batteries the batteries to buy. The back arrow, or two minutes without a tap, brings the sections back.
- **+N more.** Each section shows up to **Items per section** items (4 by default, a new card setting); tap **+N more** or a section's title for the full list.
- **The card sizes itself** to what it shows: small when all is quiet, taller when things run or break.
- **Batteries replaced** asks with Kiosk Satellite's confirmation first, then says when Battery Notes has recorded it.
- Countdowns, ready times and "12 min ago" refresh every minute.

## v1.0.0 - 2026-12-09

First release: what is running now, with progress and time left, and what needs attention, found in Home Assistant by themselves.
