#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Aivaras Aukselis
"""Writes assets/cards/live-activity.json, the card's template. Edit the card here, then run this script: the JSON
it writes is long and repetitive, and Python keeps the blocks readable."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = "ks://plugin/live-activity/"
RED, AMBER, GREEN = "#f44336", "#ff9800", "#4caf50"


def text(value, **kw):
    return {"type": "text", "text": value, **kw}


def button(label, icon, tap, visible=None, color="skin.text"):
    b = {"type": "box", "radius": 18, "padding": [7, 14], "border": "=alpha(" + color_expr(color) + ", 0.3)",
         "tap": tap,
         "child": {"type": "row", "gap": 6, "children": [
             {"type": "icon", "icon": icon, "size": 18, "color": color},
             text(label, size=13, weight="medium", color=color)]}}
    if visible:
        b["visible"] = visible
    return b


def color_expr(c):
    return c[1:] if c.startswith("=") else ("skin.text" if c == "skin.text" else "'" + c + "'")


def details(items):
    """Label and value rows: items is an expression for a list of [label, value]."""
    return {"type": "repeat", "items": items, "as": "row", "direction": "column", "gap": 4,
            "template": {"type": "row", "align": "start", "children": [
                {"type": "box", "width": 116, "child": text("=row[0]", size="=size.state", color="skin.muted")},
                text("=row[1]", size="=size.state", max_lines=2, flex=1)]}}


def section(title, count, color):
    return {"type": "row", "fill": True, "gap": 8, "children": [
        text(title, size="=size.state", weight="semibold", color="skin.muted"),
        {"type": "box", "radius": 9, "padding": [1, 7], "fill": "=alpha(" + color + ", 0.16)",
         "child": text("=str(" + count + ")", size=11.5, weight="semibold", color="=" + color)},
        {"type": "spacer"}]}


# One running, paused, finished... activity.
EVENT = {
    "type": "box", "fill": "skin.box", "radius": "=size.radius", "padding": 12,
    "tap": {"action": "navigate", "navigation_path": "='" + LINK + "toggle/' + e.key"},
    "let": {
        "c": "=e.color ?? skin.primary",
        "mins": "=e.finish != null ? max(0, minutes_until(e.finish)) : e.left",
        "prog": "=e.progress != null ? e.progress : ((e.start != null && e.finish != null) ? clamp((now.ms - e.start) / (e.finish - e.start), 0, 1) : 0)",
        "is_open": "=data.live.open == e.key",
    },
    "child": {"type": "column", "align": "stretch", "gap": 10, "children": [
        {"type": "row", "gap": 12, "children": [
            {"type": "stack", "width": 46, "height": 46, "children": [
                {"type": "arc", "size": 46, "width": 4, "start": -90, "sweep": 360, "value": "=prog",
                 "color": "=c", "track": "=alpha(c, 0.18)", "animate": 600},
                {"type": "box", "width": 46, "height": 46, "align": "center",
                 "child": {"type": "icon", "icon": "=e.icon", "size": 22, "color": "=c"}}]},
            {"type": "column", "flex": 1, "align": "start", "gap": 4, "children": [
                text("=e.name", size="=size.name", weight="medium", max_lines=1),
                {"type": "row", "gap": 8, "children": [
                    {"type": "box", "radius": 8, "padding": [2, 8], "fill": "=alpha(c, 0.16)",
                     "child": text("=e.label", size=12, weight="semibold", color="=c")},
                    text("=e.state == 'finished' ? ago(e.since) + (len(e.line) > 0 ? ' · ' + e.line : '') : e.line",
                         size="=size.state", color="skin.muted", max_lines=1, flex=1)]}]},
            {"type": "column", "align": "end", "gap": 1, "visible": "=e.state != 'finished' && mins != null", "children": [
                text("=mins >= 60 ? floor(mins / 60) + 'h ' + pad(mins % 60, 2) + 'm' : (mins < 1 ? '<1 min' : mins + ' min')",
                     size="=size.name * 1.2", weight="semibold"),
                text("=e.finish != null ? 'ready ' + time(e.finish) : 'left'", size=12, color="skin.muted")]},
            dict(button("Done", "mdi:check", {"action": "navigate", "navigation_path": "='" + LINK + "dismiss/' + e.key"},
                        visible="=e.dismiss", color="=c"))]},
        {"type": "column", "align": "stretch", "gap": 10, "visible": "=is_open", "children": [
            details("=e.details"),
            {"type": "row", "gap": 8, "children": [
                button("Details", "mdi:information-outline", {"action": "more-info", "entity": "=e.entity"})]}]}]},
}

# A problem or a low battery.
PROBLEM = {
    "type": "box", "radius": "=size.radius", "padding": 12, "fill": "=alpha(c, 0.10)",
    "tap": {"action": "navigate", "navigation_path": "='" + LINK + "toggle/' + p.key"},
    "let": {
        "c": "=p.kind == 'battery' ? '" + AMBER + "' : '" + RED + "'",
        "is_open": "=data.live.open == p.key",
    },
    "child": {"type": "column", "align": "stretch", "gap": 12, "children": [
        {"type": "row", "gap": 12, "children": [
            {"type": "box", "width": 40, "height": 40, "radius": 20, "align": "center", "fill": "=alpha(c, 0.18)",
             "child": {"type": "icon", "icon": "=p.icon", "size": 22, "color": "=c"}},
            {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
                text("=p.name", size="=size.name", weight="medium", max_lines=1),
                text("=(len(p.line ?? '') > 0 ? p.line + ' · ' : '') + ago(p.since)", size="=size.state",
                     color="skin.muted", max_lines=1)]},
            {"type": "icon", "icon": "=is_open ? 'mdi:chevron-up' : 'mdi:chevron-down'", "size": 22, "color": "skin.muted"}]},
        {"type": "column", "align": "stretch", "gap": 12, "visible": "=is_open", "children": [
            {"type": "row", "gap": 12, "visible": "=p.battery != null", "children": [
                {"type": "box", "radius": 12, "padding": [8, 14], "fill": "=alpha(c, 0.18)",
                 "child": {"type": "column", "align": "start", "children": [
                     text("Batteries", size=11.5, color="skin.muted"),
                     text("=p.battery", size="=size.name * 1.35", weight="bold", color="=c")]}},
                {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
                    text("=p.level != null ? 'Battery at ' + p.level : 'Battery low'", size="=size.state", weight="medium"),
                    text("Buy these before it runs out", size="=size.state", color="skin.muted", max_lines=2)]}]},
            {"type": "row", "gap": 8, "align": "start", "visible": "=p.note != null", "children": [
                {"type": "icon", "icon": "mdi:note-text-outline", "size": 18, "color": "skin.muted"},
                text("=p.note", size="=size.state", max_lines=8, flex=1)]},
            details("=p.details"),
            {"type": "row", "gap": 8, "children": [
                button("Batteries replaced", "mdi:battery-sync-outline",
                       {"action": "perform-action", "perform_action": "battery_notes.set_battery_replaced",
                        "data": "=p.replace",
                        "confirmation": {"text": "='Mark the batteries of ' + p.name + ' as replaced today?'"}},
                       visible="=p.replace != null", color="=c"),
                button("Details", "mdi:information-outline", {"action": "more-info", "entity": "=p.entity"})]}]}]},
}

CARD = {
    "type": "box", "padding": "=size.inset ?? 12",
    "let": {
        "ev": "=config.show_live != false ? (data.live.events ?? []) : []",
        "pr": "=config.show_problems != false ? (data.live.problems ?? []) : []",
        "ready": "=data.live.ready == true",
    },
    "child": {"type": "column", "align": "stretch", "gap": 14, "children": [
        text("=config.title", size="=size.name", weight="medium", visible="=len(config.title ?? '') > 0"),
        {"type": "row", "gap": 10, "visible": "=!ready", "children": [
            {"type": "icon", "icon": "mdi:progress-clock", "size": 22, "color": "skin.muted"},
            text("=data.live.error ?? 'Looking for what is running…'", size="=size.state", color="skin.muted",
                 max_lines=3, flex=1)]},
        text("=data.live.error", size=12, color=RED, max_lines=3,
             visible="=ready && data.live.error != null"),
        # Running now.
        {"type": "column", "align": "stretch", "gap": 8, "visible": "=ready && len(ev) > 0", "children": [
            section("Running now", "len(ev)", "skin.primary"),
            {"type": "repeat", "items": "=ev", "as": "e", "direction": "column", "gap": 8, "template": EVENT}]},
        # All quiet.
        {"type": "row", "gap": 14, "visible": "=ready && len(ev) == 0 && config.show_live != false && config.show_quiet != false",
         "let": {"calm": "=len(pr) == 0"},
         "children": [
             {"type": "box", "width": 46, "height": 46, "radius": 23, "align": "center",
              "fill": "=calm ? alpha('" + GREEN + "', 0.16) : alpha(skin.muted, 0.14)",
              "child": {"type": "icon", "icon": "=calm ? 'mdi:check-circle-outline' : 'mdi:sleep'", "size": 24,
                        "color": "=calm ? '" + GREEN + "' : skin.muted"}},
             {"type": "column", "flex": 1, "align": "start", "gap": 2, "children": [
                 text("=calm ? 'All quiet' : 'Nothing running'", size="=size.name", weight="medium"),
                 text("=data.live.last != null ? data.live.last.name + ' finished at ' + time(data.live.last.at) : (calm ? 'Nothing is running and nothing needs attention' : 'No appliance or timer is running')",
                      size="=size.state", color="skin.muted", max_lines=2)]}]},
        # Needs attention.
        {"type": "column", "align": "stretch", "gap": 8, "visible": "=ready && len(pr) > 0", "children": [
            section("Needs attention", "len(pr)", "'" + RED + "'"),
            {"type": "repeat", "items": "=pr", "as": "p", "direction": "column", "gap": 8, "template": PROBLEM}]},
    ]},
}

if __name__ == "__main__":
    out = ROOT / "assets/cards/live-activity.json"
    out.write_text(json.dumps(CARD, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")
