#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Aivaras Aukselis
"""Writes assets/cards/live-activity.json, the card's template. Edit the card here, then run this script: the JSON
it writes is long and repetitive, and Python keeps the blocks readable.

The card is as tall as what it shows (Kiosk Satellite 2026.12.10). The plugin works out every text that changes with
time, so the template needs no clock, and expressions are written out here rather than named with `let`.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = "ks://plugin/live-activity/"
GREEN = "#4caf50"

LIVE = "data.live"
READY = "data.live.ready == true"
EV = "(config.show_live != false ? (data.live.events ?? []) : [])"
PR = "(config.show_problems != false ? (data.live.problems ?? []) : [])"
MAX = "(config.max_items ?? 3)"
D = "data.live.detail"
LISTS = "data.live.open == null"


def text(value, **kw):
    return {"type": "text", "text": value, **kw}


def link(command, arg=None):
    path = "'" + LINK + command + ("/' + " + arg if arg else "'")
    return {"action": "navigate", "navigation_path": "=" + path}


def button(label, icon, tap, color="skin.text", visible=None, filled=False):
    """An outlined button; filled for a second-tap confirmation."""
    c = color[1:] if color.startswith("=") else color
    b = {"type": "box", "radius": 18, "padding": [7, 14], "tap": tap,
         "child": {"type": "row", "gap": 6, "children": [
             {"type": "icon", "icon": icon, "size": 18, "color": "#ffffff" if filled else color},
             text(label, size=13, weight="medium", color="#ffffff" if filled else color)]}}
    if filled:
        b["fill"] = color
    else:
        b["border"] = "=alpha(" + c + ", 0.3)"
    if visible:
        b["visible"] = visible
    return b


def ring(item, size, icon_size):
    """The progress ring with the item's icon in it."""
    color = "=" + item + ".color ?? skin.primary"
    return {"type": "stack", "width": size, "height": size, "children": [
        {"type": "arc", "size": size, "width": 4, "start": -90, "sweep": 360, "value": "=" + item + ".ring",
         "color": color, "track": "=alpha(" + item + ".color ?? skin.primary, 0.18)", "animate": 600},
        {"type": "box", "width": size, "height": size, "align": "center",
         "child": {"type": "icon", "icon": "=" + item + ".icon", "size": icon_size, "color": color}}]}


def disc(item, size, icon_size):
    """A problem's icon on a tinted disc."""
    return {"type": "box", "width": size, "height": size, "radius": size / 2, "align": "center",
            "fill": "=alpha(" + item + ".color, 0.18)",
            "child": {"type": "icon", "icon": "=" + item + ".icon", "size": icon_size, "color": "=" + item + ".color"}}


def section(title, items, open_all, color):
    return {"type": "row", "fill": True, "gap": 8, "tap": link("toggle", "'" + open_all + "'"), "children": [
        text(title, size="=size.state", weight="semibold", color="skin.muted"),
        {"type": "box", "radius": 9, "padding": [1, 7], "fill": "=alpha(" + color + ", 0.16)",
         "child": text("=len(" + items + ")", size=11.5, weight="semibold", color="=" + color)},
        {"type": "spacer"}]}


def more(items, open_all):
    return {"type": "box", "radius": 12, "padding": [8, 12], "fill": "=alpha(skin.muted, 0.10)",
            "visible": "=len(" + items + ") > " + MAX, "tap": link("toggle", "'" + open_all + "'"),
            "child": {"type": "row", "gap": 8, "children": [
                text("='+' + (len(" + items + ") - " + MAX + ") + ' more'", size="=size.state", weight="medium", flex=1),
                {"type": "icon", "icon": "mdi:chevron-right", "size": 20, "color": "skin.muted"}]}}


def event_row(e):
    """An activity in the sections: ring, name, badge, time left."""
    return {
        "type": "box", "fill": "skin.box", "radius": "=size.radius", "padding": 10,
        "visible": "=index < " + MAX, "tap": link("toggle", e + ".key"),
        "child": {"type": "row", "gap": 12, "children": [
            ring(e, 42, 21),
            {"type": "column", "flex": 1, "align": "start", "gap": 3, "children": [
                text("=" + e + ".name", size="=size.name", weight="medium", max_lines=1),
                {"type": "row", "gap": 8, "children": [
                    {"type": "box", "radius": 8, "padding": [1, 8], "fill": "=alpha(" + e + ".color ?? skin.primary, 0.16)",
                     "child": text("=" + e + ".label", size=12, weight="semibold", color="=" + e + ".color ?? skin.primary")},
                    text("=" + e + ".sub", size="=size.state", color="skin.muted", max_lines=1, flex=1)]}]},
            {"type": "column", "align": "end", "gap": 1, "visible": "=" + e + ".left_text != null", "children": [
                text("=" + e + ".left_text", size="=size.name * 1.15", weight="semibold"),
                text("=" + e + ".ready_text ?? ''", size=12, color="skin.muted")]},
            button("Done", "mdi:check", link("dismiss", e + ".key"), color="=" + e + ".color", visible="=" + e + ".dismiss")]}}


def problem_row(p):
    return {
        "type": "box", "radius": "=size.radius", "padding": 10, "fill": "=alpha(" + p + ".color, 0.10)",
        "visible": "=index < " + MAX, "tap": link("toggle", p + ".key"),
        "child": {"type": "row", "gap": 12, "children": [
            disc(p, 40, 22),
            {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
                text("=" + p + ".name", size="=size.name", weight="medium", max_lines=1),
                text("=" + p + ".meta", size="=size.state", color="skin.muted", max_lines=1)]},
            {"type": "icon", "icon": "mdi:chevron-right", "size": 22, "color": "skin.muted"}]}}


def compact_row(item, kind):
    """One line per item in a full list."""
    lead = ring(item, 32, 16) if kind == "event" else disc(item, 32, 17)
    right = item + ".left_text ?? " + item + ".label" if kind == "event" else item + ".ago"
    return {"type": "box", "radius": 10, "padding": [6, 8], "visible": "=index < 12", "tap": link("toggle", item + ".key"),
            "fill": "skin.box" if kind == "event" else "=alpha(" + item + ".color, 0.08)",
            "child": {"type": "row", "gap": 10, "children": [
                lead, text("=" + item + ".name", size="=size.state", weight="medium", max_lines=1, flex=1),
                text("=" + right, size=12.5, color="skin.muted", max_lines=1)]}}


def back_header(title, count):
    return {"type": "row", "gap": 10, "children": [
        {"type": "box", "width": 34, "height": 34, "radius": 17, "align": "center", "fill": "=alpha(skin.muted, 0.14)",
         "tap": link("back"), "child": {"type": "icon", "icon": "mdi:arrow-left", "size": 20}},
        text(title, size="=size.name", weight="medium", flex=1, max_lines=1),
        text(count, size="=size.state", color="skin.muted")]}


def details(items, limit):
    return {"type": "repeat", "items": items, "as": "row", "direction": "column", "gap": 3,
            "template": {"type": "row", "align": "start", "visible": "=index < " + str(limit), "children": [
                {"type": "box", "width": 112, "child": text("=row[0]", size="=size.state", color="skin.muted")},
                text("=row[1]", size="=size.state", max_lines=1, flex=1)]}}


# The sections: running now, all quiet, needs attention.
LIST_VIEW = {"type": "column", "align": "stretch", "gap": 12, "visible": "=" + READY + " && " + LISTS, "children": [
    {"type": "column", "align": "stretch", "gap": 8, "visible": "=len(" + EV + ") > 0", "children": [
        section("Running now", EV, "@events", "skin.primary"),
        {"type": "repeat", "items": "=" + EV, "as": "e", "direction": "column", "gap": 8, "template": event_row("e")},
        more(EV, "@events")]},
    {"type": "row", "gap": 14,
     "visible": "=len(" + EV + ") == 0 && config.show_live != false && config.show_quiet != false",
     "children": [
         {"type": "box", "width": 44, "height": 44, "radius": 22, "align": "center",
          "fill": "=len(" + PR + ") == 0 ? alpha('" + GREEN + "', 0.16) : alpha(skin.muted, 0.14)",
          "child": {"type": "icon", "icon": "=len(" + PR + ") == 0 ? 'mdi:check-circle-outline' : 'mdi:sleep'", "size": 24,
                    "color": "=len(" + PR + ") == 0 ? '" + GREEN + "' : skin.muted"}},
         {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
             text("=len(" + PR + ") == 0 ? 'All quiet' : 'Nothing running'", size="=size.name", weight="medium"),
             text("=" + LIVE + ".last_text ?? (len(" + PR + ") == 0 ? 'Nothing is running and nothing needs attention' : 'No appliance or timer is running')",
                  size="=size.state", color="skin.muted", max_lines=2)]}]},
    {"type": "column", "align": "stretch", "gap": 8, "visible": "=len(" + PR + ") > 0", "children": [
        section("Needs attention", PR, "@problems", "'#f44336'"),
        {"type": "repeat", "items": "=" + PR, "as": "p", "direction": "column", "gap": 8, "template": problem_row("p")},
        more(PR, "@problems")]},
]}

ALL_EVENTS = {"type": "column", "align": "stretch", "gap": 6, "visible": "=data.live.open == '@events'", "children": [
    back_header("Running now", "=len(" + EV + ")"),
    {"type": "repeat", "items": "=" + EV, "as": "e", "direction": "column", "gap": 6, "template": compact_row("e", "event")}]}

ALL_PROBLEMS = {"type": "column", "align": "stretch", "gap": 6, "visible": "=data.live.open == '@problems'", "children": [
    back_header("Needs attention", "=len(" + PR + ")"),
    {"type": "repeat", "items": "=" + PR, "as": "p", "direction": "column", "gap": 6, "template": compact_row("p", "problem")}]}

# One item, in place of the sections.
DETAIL = {"type": "column", "align": "stretch", "gap": 12, "visible": "=" + D + " != null", "children": [
    {"type": "row", "gap": 12, "children": [
        {"type": "box", "width": 34, "height": 34, "radius": 17, "align": "center", "fill": "=alpha(skin.muted, 0.14)",
         "tap": link("back"), "child": {"type": "icon", "icon": "mdi:arrow-left", "size": 20}},
        {"type": "box", "visible": "=" + D + ".type == 'event'", "child": ring(D, 46, 23)},
        {"type": "box", "visible": "=" + D + ".type == 'problem'", "child": disc(D, 44, 24)},
        {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
            text("=" + D + ".name", size="=size.name", weight="medium", max_lines=1),
            text("=" + D + ".type == 'event' ? " + D + ".label + (len(" + D + ".sub ?? '') > 0 ? ' · ' + " + D + ".sub : '') : " + D + ".meta",
                 size="=size.state", color="skin.muted", max_lines=1)]},
        {"type": "column", "align": "end", "gap": 1, "visible": "=" + D + ".left_text != null", "children": [
            text("=" + D + ".left_text", size="=size.name * 1.3", weight="semibold"),
            text("=" + D + ".ready_text ?? ''", size=12, color="skin.muted")]}]},
    {"type": "row", "gap": 12, "visible": "=" + D + ".battery != null", "children": [
        {"type": "box", "radius": 12, "padding": [8, 14], "fill": "=alpha(" + D + ".color, 0.18)",
         "child": {"type": "column", "align": "start", "children": [
             text("Batteries", size=11.5, color="skin.muted"),
             text("=" + D + ".battery", size="=size.name * 1.35", weight="bold", color="=" + D + ".color")]}},
        {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
            text("=" + D + ".level != null ? 'Battery at ' + " + D + ".level : 'Battery low'", size="=size.state", weight="medium"),
            text("Buy these before it runs out", size="=size.state", color="skin.muted", max_lines=2)]}]},
    {"type": "row", "gap": 8, "align": "start", "visible": "=" + D + ".note != null", "children": [
        {"type": "icon", "icon": "mdi:note-text-outline", "size": 18, "color": "skin.muted"},
        text("=" + D + ".note", size="=size.state", max_lines=3, flex=1)]},
    details("=" + D + ".details", 6),
    text("=" + LIVE + ".notice", size="=size.state", color="skin.primary", visible="=" + LIVE + ".notice != null", max_lines=2),
    {"type": "row", "gap": 8, "children": [
        button("Batteries replaced", "mdi:battery-sync-outline",
               {**link("replace", D + ".key"),
                "confirmation": {"text": "='Mark the batteries of ' + " + D + ".name + ' as replaced today?'"}},
               color="=" + D + ".color", visible="=" + D + ".replace != null"),
        button("Done", "mdi:check", link("dismiss", D + ".key"), color="=" + D + ".color ?? skin.primary",
               visible="=" + D + ".dismiss == true"),
        button("Details", "mdi:information-outline", {"action": "more-info", "entity": "=" + D + ".entity"})]}]}

CARD = {
    "type": "box", "padding": "=size.inset ?? 12",
    "child": {"type": "column", "align": "stretch", "gap": 12, "children": [
        text("=config.title", size="=size.name", weight="medium", visible="=len(config.title ?? '') > 0 && " + LISTS),
        {"type": "row", "gap": 10, "visible": "=!(" + READY + ")", "children": [
            {"type": "icon", "icon": "mdi:progress-clock", "size": 22, "color": "skin.muted"},
            text("=data.live.error ?? 'Looking for what is running…'", size="=size.state", color="skin.muted",
                 max_lines=3, flex=1)]},
        text("=data.live.error", size=12, color="#f44336", max_lines=2,
             visible="=" + READY + " && data.live.error != null && " + LISTS),
        LIST_VIEW,
        ALL_EVENTS,
        ALL_PROBLEMS,
        DETAIL,
    ]},
}

# What Kiosk Satellite releases before 2026.12.10 do not draw. tools/test.py checks that minAppVersion allows them.
NEWER_FEATURES = ['"let"', '=>', '"popup"', '"confirmation"', 'slice(', 'player.']

if __name__ == "__main__":
    out = ROOT / "assets/cards/live-activity.json"
    out.write_text(json.dumps(CARD, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")
