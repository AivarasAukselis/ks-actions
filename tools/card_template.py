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


def _stack(kind, children, gap, **kw):
    """A row or column without gaps around hidden children. The card's column and row put their `gap` even
    around a hidden child, so each child after the first carries its gap as a margin instead, and only when
    something before it can show."""
    out, earlier = [], []
    for i, c in enumerate(children):
        vis = c.get("visible")
        if i == 0 or gap == 0:
            out.append(c)
        else:
            before = None if any(v is None for v in earlier) else " || ".join("(" + v[1:] + ")" for v in earlier)
            m = f"[{gap}, 0, 0, 0]" if kind == "column" else f"[0, 0, 0, {gap}]"
            inner = dict(c)
            inner.pop("visible", None)
            flex = inner.pop("flex", None)
            w = {"type": "box", "margin": json.loads(m) if before is None else "=" + before + " ? " + m + " : 0",
                 "child": inner}
            if vis:
                w["visible"] = vis
            if flex:
                w["flex"] = flex
            out.append(w)
        earlier.append(vis)
    return {"type": kind, "children": out, **kw}


def vstack(children, gap, align="stretch", **kw):
    """Stretch only where the column has a bounded width: as the card's body or a flex child of a row. A column
    beside a flex child in a row gets an unbounded width, and stretching there fails, so it aligns instead."""
    return _stack("column", children, gap, align=align, **kw)


def hstack(children, gap, **kw):
    return _stack("row", children, gap, **kw)


def listed(block, gap):
    """A repeat's item: its gap as a top margin, so items hidden past the limit leave no room."""
    return {**block, "margin": f"=index > 0 ? [{gap}, 0, 0, 0] : 0"}


def button(label, icon, tap, color=None, visible=None):
    """A filled button, as the built-in cards' controls: the skin's box, or the item's color softly."""
    fg = color or "skin.text"
    b = {"type": "box", "radius": 12, "padding": [8, 14], "tap": tap,
         "fill": "=alpha(" + color[1:] + ", 0.2)" if color else "skin.box",
         "child": hstack([
             {"type": "icon", "icon": icon, "size": 18, "color": fg},
             text(label, size="=size.state", weight="semibold", color=fg)], 6)}
    if visible:
        b["visible"] = visible
    return b


def disc(item, scale=1.0):
    """An item's icon on a disc the size of the built-in tiles', tinted with its color as a lit tile's is."""
    size = "=size.disc" if scale == 1 else f"=size.disc * {scale}"
    color = "=" + item + ".color ?? skin.primary"
    return {"type": "box", "width": size, "height": size, "radius": f"=size.disc * {scale / 2}", "align": "center",
            "fill": "=alpha(" + item + ".color ?? skin.primary, 0.2)",
            "child": {"type": "icon", "icon": "=" + item + ".icon", "size": f"=size.disc * {0.6 * scale}", "color": color}}


def name(value):
    return text(value, size="=size.name", weight="semibold", max_lines=1)


def second(value, **kw):
    return text(value, size="=size.state", color="skin.muted", max_lines=1, **kw)


def event_status(e):
    """Running · Drying · Eco 50, as a tile's state line."""
    return "=" + e + ".label + (len(" + e + ".sub ?? '') > 0 ? ' · ' + " + e + ".sub : '')"


def progress(e):
    return {"type": "progress", "value": "=" + e + ".ring", "height": 4, "radius": 2, "animate": 600,
            "color": "=" + e + ".color ?? skin.primary", "track": "=alpha(" + e + ".color ?? skin.primary, 0.18)",
            "visible": "=" + e + ".state != 'finished' && " + e + ".ring > 0"}


def time_left(e, scale="1.1"):
    return vstack([
        text("=" + e + ".left_text", size="=size.name * " + scale, weight="semibold"),
        text("=" + e + ".ready_text ?? ''", size="=size.state", color="skin.muted",
             visible="=" + e + ".ready_text != null")], 1, align="end", visible="=" + e + ".left_text != null")


def section(title, items, open_all):
    return {"type": "box", "tap": link("toggle", "'" + open_all + "'"),
            "child": text("='" + title + " · ' + len(" + items + ")", size="=size.state", weight="semibold",
                          color="skin.muted")}


def more(items, open_all):
    return {"type": "box", "visible": "=len(" + items + ") > " + MAX, "tap": link("toggle", "'" + open_all + "'"),
            "child": hstack([
                second("='+' + (len(" + items + ") - " + MAX + ") + ' more'", flex=1),
                {"type": "icon", "icon": "mdi:chevron-right", "size": 20, "color": "skin.muted"}], 8)}


def event_row(e):
    """An activity, laid out as a tile: disc, name, state line with a progress bar, then the time left."""
    return listed({
        "type": "box", "visible": "=index < " + MAX, "tap": link("toggle", e + ".key"),
        "child": hstack([
            disc(e),
            vstack([name("=" + e + ".name"), second(event_status(e)), progress(e)], 4, flex=1),
            time_left(e),
            button("Done", "mdi:check", link("dismiss", e + ".key"), color="=" + e + ".color",
                   visible="=" + e + ".dismiss == true")], 12)}, 14)


def problem_row(p):
    return listed({
        "type": "box", "visible": "=index < " + MAX, "tap": link("toggle", p + ".key"),
        "child": hstack([
            disc(p),
            vstack([name("=" + p + ".name"), second("=" + p + ".meta")], 2, flex=1),
            {"type": "icon", "icon": "mdi:chevron-right", "size": 22, "color": "skin.muted"}], 12)}, 14)


def compact_row(item, kind):
    """One line per item in a full list."""
    right = item + ".left_text ?? " + item + ".label" if kind == "event" else item + ".ago"
    return listed({
        "type": "box", "visible": "=index < 12", "tap": link("toggle", item + ".key"),
        "child": hstack([
            disc(item, 0.75),
            text("=" + item + ".name", size="=size.state", weight="semibold", max_lines=1, flex=1),
            second("=" + right)], 10)}, 10)


def back_button():
    return {"type": "box", "width": "=size.disc", "height": "=size.disc", "radius": "=size.disc / 2",
            "align": "center", "fill": "skin.box", "tap": link("back"),
            "child": {"type": "icon", "icon": "mdi:arrow-left", "size": "=size.disc * 0.5"}}


def full_list(title, items, row, kind):
    return vstack([
        hstack([back_button(), text(title, size="=size.name", weight="semibold", max_lines=1, flex=1),
                second("=len(" + items + ")")], 12),
        {"type": "repeat", "items": "=" + items, "as": "x", "direction": "column", "template": row("x", kind)}],
        12, visible="=data.live.open == '" + ("@events" if kind == "event" else "@problems") + "'")


def details(items, limit):
    return {"type": "repeat", "items": items, "as": "row", "direction": "column",
            "template": listed({"type": "box", "visible": "=index < " + str(limit), "child": hstack([
                {"type": "box", "width": 112, "child": second("=row[0]")},
                text("=row[1]", size="=size.state", max_lines=3, flex=1)], 0, align="start")}, 4)}


def issues(items):
    """What is wrong, each with a mark, its title if it has one and its text in full."""
    return {"type": "repeat", "items": items, "as": "issue", "direction": "column",
            "visible": "=len(" + items[1:] + ") > 0",
            "template": listed(hstack([
                {"type": "icon", "icon": "mdi:alert-circle-outline", "size": 18, "color": "=" + D + ".color"},
                vstack([
                    text("=issue[0] ?? ''", size="=size.state", weight="semibold", max_lines=2,
                         visible="=issue[0] != null"),
                    text("=issue[1]", size="=size.state", max_lines=5,
                         color="=issue[0] != null ? skin.muted : skin.text")], 2, flex=1)], 8, align="start"), 10)}


# The sections: running now, all quiet, needs attention.
QUIET = hstack([
    {"type": "box", "width": "=size.disc", "height": "=size.disc", "radius": "=size.disc / 2", "align": "center",
     "fill": "=len(" + PR + ") == 0 ? alpha('" + GREEN + "', 0.2) : skin.box",
     "child": {"type": "icon", "icon": "=len(" + PR + ") == 0 ? 'mdi:check-circle-outline' : 'mdi:sleep'",
               "size": "=size.disc * 0.6", "color": "=len(" + PR + ") == 0 ? '" + GREEN + "' : skin.muted"}},
    vstack([name("=len(" + PR + ") == 0 ? 'All quiet' : 'Nothing running'"),
            text("=" + LIVE + ".last_text ?? (len(" + PR + ") == 0 ? 'Nothing is running and nothing needs attention' : 'No appliance or timer is running')",
                 size="=size.state", color="skin.muted", max_lines=2)], 2, flex=1)], 12,
    visible="=len(" + EV + ") == 0 && config.show_live != false && config.show_quiet != false")

LIST_VIEW = vstack([
    vstack([section("Running now", EV, "@events"),
            {"type": "repeat", "items": "=" + EV, "as": "e", "direction": "column", "template": event_row("e")},
            more(EV, "@events")], 10, visible="=len(" + EV + ") > 0"),
    QUIET,
    vstack([section("Needs attention", PR, "@problems"),
            {"type": "repeat", "items": "=" + PR, "as": "p", "direction": "column", "template": problem_row("p")},
            more(PR, "@problems")], 10, visible="=len(" + PR + ") > 0"),
], 18, visible="=" + READY + " && " + LISTS)

ALL_EVENTS = full_list("Running now", EV, compact_row, "event")
ALL_PROBLEMS = full_list("Needs attention", PR, compact_row, "problem")

# One item, in place of the sections.
DETAIL = vstack([
    hstack([
        back_button(),
        disc(D),
        vstack([name("=" + D + ".name"),
                second("=" + D + ".type == 'event' ? " + event_status(D)[1:] + " : " + D + ".meta")], 2, flex=1),
        time_left(D, "1.3")], 12),
    {"type": "progress", "value": "=" + D + ".ring", "height": 4, "radius": 2, "animate": 600,
     "color": "=" + D + ".color ?? skin.primary", "track": "=alpha(" + D + ".color ?? skin.primary, 0.18)",
     "visible": "=" + D + ".type == 'event' && " + D + ".state != 'finished' && " + D + ".ring > 0"},
    hstack([
        {"type": "box", "radius": 12, "padding": [8, 14], "fill": "=alpha(" + D + ".color, 0.2)",
         "child": vstack([
             second("Batteries"),
             text("=" + D + ".battery", size="=size.name * 1.35", weight="bold", color="=" + D + ".color")], 0,
             align="start")},
        vstack([text("=" + D + ".level != null ? 'Battery at ' + " + D + ".level : 'Battery low'", size="=size.state",
                     weight="semibold"),
                second("Buy these before it runs out")], 2, flex=1)], 12,
        visible="=" + D + ".battery != null"),
    hstack([{"type": "icon", "icon": "mdi:note-text-outline", "size": 18, "color": "skin.muted"},
            text("=" + D + ".note", size="=size.state", max_lines=3, flex=1)], 8,
           align="start", visible="=" + D + ".note != null"),
    issues("=(" + D + ".issues ?? [])"),
    details("=" + D + ".details", 6),
    text("=" + LIVE + ".notice", size="=size.state", color="skin.primary", max_lines=2,
         visible="=" + LIVE + ".notice != null"),
    hstack([
        button("Batteries replaced", "mdi:battery-sync-outline",
               {**link("replace", D + ".key"),
                "confirmation": {"text": "='Mark the batteries of ' + " + D + ".name + ' as replaced today?'"}},
               color="=" + D + ".color", visible="=" + D + ".replace != null"),
        button("Done", "mdi:check", link("dismiss", D + ".key"), color="=" + D + ".color ?? skin.primary",
               visible="=" + D + ".dismiss == true"),
        button("Details", "mdi:information-outline", {"action": "more-info", "entity": "=" + D + ".entity"})], 8),
], 14, visible="=" + D + " != null")

CARD = {
    "type": "box", "padding": "=size.inset ?? 12",
    "child": vstack([
        text("=config.title", size="=size.name", weight="semibold",
             visible="=len(config.title ?? '') > 0 && " + LISTS),
        hstack([{"type": "icon", "icon": "mdi:progress-clock", "size": 22, "color": "skin.muted"},
                text("=data.live.error ?? 'Looking for what is running…'", size="=size.state", color="skin.muted",
                     max_lines=3, flex=1)], 10, visible="=!(" + READY + ")"),
        text("=data.live.error", size="=size.state", color="#f44336", max_lines=2,
             visible="=" + READY + " && data.live.error != null && " + LISTS),
        LIST_VIEW,
        ALL_EVENTS,
        ALL_PROBLEMS,
        DETAIL,
    ], 14),
}

# What Kiosk Satellite releases before 2026.12.10 do not draw. tools/test.py checks that minAppVersion allows them.
NEWER_FEATURES = ['"let"', '=>', '"popup"', '"confirmation"', 'slice(', 'player.']

if __name__ == "__main__":
    out = ROOT / "assets/cards/live-activity.json"
    out.write_text(json.dumps(CARD, indent=1, ensure_ascii=False) + "\n")
    print(f"Wrote {out.relative_to(ROOT)} ({out.stat().st_size} bytes)")
