// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Aivaras Aukselis
package liveactivity;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TimeZone;
import java.util.regex.Pattern;

/**
 * Turns the live template's rows into what the card draws: activities with a state, progress and finish time, and
 * problems with their details, notes and battery. Pure: no Android, no Home Assistant, so it runs in tests.
 */
final class Presenter {
    static final String RUNNING = "running", PAUSED = "paused", DELAYED = "delayed", ATTENTION = "attention",
        FINISHED = "finished";

    private static final Set<String> RUN = set("run", "running", "in_use", "inuse", "program_running", "active");
    private static final Set<String> PAUSE = set("pause", "paused");
    private static final Set<String> DELAY = set("delayedstart", "delayed_start", "waiting_to_start");
    private static final Set<String> ATTEND = set("actionrequired", "action_required", "rinse_hold", "failure", "error");
    private static final Set<String> DONE = set("finished", "program_ended", "end", "ended", "complete", "completed", "done");
    private static final Pattern STATUS_SUFFIX = Pattern.compile(
        "(?i)\\s+(operation\\s*state|operation\\s*status|machine\\s*state|appliance\\s*state|current\\s*status|"
            + "run\\s*state|cycle\\s*state|program\\s*state|program\\s*status|status|state)$");
    private static final Pattern ATTENTION_SUFFIX = Pattern.compile("(?i)[\\s:-]+needs\\s+attention$");
    /** Attributes that say what is wrong, shown as text of their own instead of in the table. */
    private static final Pattern ISSUE_KEY = Pattern.compile(
        "(?i)issue|problem|error|reason|warning|fault|message|description");
    /** A running appliance this long past its expected finish, with nothing updated since, is over. */
    static final long OVERDUE_MS = 3_600_000L;
    /** The same without an expected finish: this long without any update. */
    static final long SILENT_MS = 12 * 3_600_000L;
    private static final Set<String> NOT_A_DETAIL = set("no program", "none", "-", "off");

    /** What the card shows, ready to publish. */
    static final class Result {
        final List<Map<String, Object>> events = new ArrayList<>();
        final List<Map<String, Object>> problems = new ArrayList<>();
        /** Appliances left out because Home Assistant still says they run, but stopped hearing from them. */
        final List<String> stale = new ArrayList<>();
    }

    private final long now;
    private final TimeZone zone;
    private final Locale locale;

    Presenter(long now, TimeZone zone, Locale locale) {
        this.now = now;
        this.zone = zone;
        this.locale = locale;
    }

    /**
     * @param notes the user's notes by entity ID
     * @param dismissed finished activities the user dismissed: entity ID to the time they finished
     */
    Result present(List<?> rows, Map<String, List<String>> notes, Map<String, Long> dismissed) {
        Result out = new Result();
        Map<String, Map<?, ?>> batteries = new LinkedHashMap<>();
        Map<String, List<String>> batteryIds = new LinkedHashMap<>();
        for (Object o : rows) {
            if (!(o instanceof Map)) continue;
            Map<?, ?> r = (Map<?, ?>) o;
            String t = str(r.get("t")), id = str(r.get("id"));
            if (t == null || id == null) continue;
            switch (t) {
                case "prob":
                    out.problems.add(problem(r, notes));
                    break;
                case "bat": {
                    // One entry per device: Battery Notes' own sensor knows the most.
                    String device = str(r.get("dv"));
                    String group = device != null ? device : id;
                    Map<?, ?> kept = batteries.get(group);
                    if (kept == null || score(r) > score(kept)) batteries.put(group, r);
                    batteryIds.computeIfAbsent(group, k -> new ArrayList<>()).add(id);
                    break;
                }
                default: {
                    Map<String, Object> e = event(t, r);
                    if (e == null) continue;
                    if ("app".equals(t) && stale(r, (String) e.get("state"))) {
                        out.stale.add((String) e.get("name"));
                        continue;
                    }
                    Long gone = dismissed.get(id);
                    if (FINISHED.equals(e.get("state")) && gone != null && gone.equals(e.get("since"))) continue;
                    out.events.add(e);
                }
            }
        }
        for (Map.Entry<String, Map<?, ?>> b : batteries.entrySet()) {
            out.problems.add(battery(b.getValue(), batteryIds.get(b.getKey()), notes));
        }
        out.events.sort(EVENT_ORDER);
        out.problems.sort((a, b) -> Long.compare(longOf(b.get("since")), longOf(a.get("since"))));
        for (Map<String, Object> p : out.problems) {
            String line = (String) p.get("line");
            p.put("meta", (line == null || line.isEmpty() ? "" : line + " · ") + ago(longOf(p.get("since"))));
            p.put("ago", ago(longOf(p.get("since"))));
        }
        return out;
    }

    // Activities.

    private Map<String, Object> event(String t, Map<?, ?> r) {
        String id = str(r.get("id"));
        String s = lower(r.get("s"));
        long since = ms(r.get("lc"));
        String state, label;
        switch (t) {
            case "timer":
                state = "paused".equals(s) ? PAUSED : RUNNING;
                label = state.equals(PAUSED) ? "Paused" : "Running";
                break;
            case "vac":
                if ("error".equals(s)) { state = ATTENTION; label = "Error"; }
                else if ("paused".equals(s)) { state = PAUSED; label = "Paused"; }
                else { state = RUNNING; label = "returning".equals(s) ? "Returning" : "mowing".equals(s) ? "Mowing" : "Cleaning"; }
                break;
            case "run":
                state = RUNNING;
                label = "Running";
                break;
            case "manual":
                state = category(s);
                if (state == null) state = RUNNING;
                label = state.equals(RUNNING) ? capitalize(str(r.get("sl")) != null ? str(r.get("sl")) : s) : label(state);
                break;
            default:
                state = category(s);
                if (state == null) return null;
                label = label(state);
        }
        String name = cleanName(str(r.get("n")));
        Map<String, Object> e = new LinkedHashMap<>();
        e.put("key", id);
        e.put("entity", id);
        e.put("name", name);
        e.put("icon", icon(t, str(r.get("ic")), name + " " + id));
        e.put("state", state);
        e.put("label", label);
        e.put("color", color(state));
        e.put("since", since);

        // Time left and progress.
        Double progress = null;
        Long finish = null, start = null, left = null;
        double p = Values.num(r.get("p"));
        if (Double.isFinite(p)) progress = clamp(p / 100);
        if ("timer".equals(t)) {
            double fa = Values.time(r.get("fa"));
            double du = Values.clockSeconds(r.get("du"));
            if (PAUSED.equals(state)) {
                double rm = Values.clockSeconds(r.get("rm"));
                if (Double.isFinite(rm)) left = Math.round(rm / 60);
                if (Double.isFinite(rm) && du > 0) progress = clamp(1 - rm / du);
            } else if (Double.isFinite(fa)) {
                finish = (long) fa;
                if (du > 0) start = finish - (long) (du * 1000);
            }
        } else {
            double f = Values.time(r.get("f"));
            double rem = Values.iso(String.valueOf(r.get("r")));
            if (!Double.isFinite(rem)) {
                double secs = Values.durationSeconds(r.get("r"), r.get("ru"));
                double at = Values.time(r.get("rt"));
                if (Double.isFinite(secs)) {
                    if (PAUSED.equals(state)) left = Math.round(secs / 60);
                    else rem = (Double.isFinite(at) ? at : now) + secs * 1000;
                }
            }
            double end = Double.isFinite(f) ? f : rem;
            if (Double.isFinite(end) && !FINISHED.equals(state) && !PAUSED.equals(state) && end > now - 2 * 60_000) {
                finish = (long) end;
            }
            if (finish != null && progress == null && since > 0 && since < now) start = since;
        }
        // A program without an end, such as a hob's power level, reports 100% while it runs: no bar, as nothing is
        // counting down.
        if (progress != null && progress >= 1 && !FINISHED.equals(state) && finish == null && left == null) progress = null;
        if (FINISHED.equals(state)) progress = 1.0;
        e.put("progress", progress);
        e.put("start", start);
        e.put("finish", finish);
        e.put("left", left);
        e.put("dismiss", FINISHED.equals(state));
        // What the card shows right now: the plugin redraws it each minute, so the template needs no clock.
        Long minutes = finish != null ? Long.valueOf(Math.max(0, (finish - now) / 60_000)) : left;
        e.put("left_text", minutes == null || FINISHED.equals(state) ? null : duration(minutes));
        e.put("ready_text", FINISHED.equals(state) ? null : finish != null ? "ready " + clock(finish) : left != null ? "left" : null);
        double ring = progress != null ? progress
            : start != null && finish != null && finish > start ? clamp((now - start) / (double) (finish - start)) : 0;
        e.put("ring", ring);

        // The line under the name and the details behind a tap.
        List<String> line = new ArrayList<>();
        String phase = detail(r.get("ph")), program = detail(r.get("pg"));
        if (phase != null) line.add(phase);
        if (program != null && !program.equalsIgnoreCase(phase)) line.add(program);
        double battery = Values.num(r.get("bl"));
        if (Double.isFinite(battery)) line.add("Battery " + Math.round(battery) + "%");
        e.put("line", String.join(" · ", line));
        e.put("sub", FINISHED.equals(state) ? ago(since) + (line.isEmpty() ? "" : " · " + String.join(" · ", line))
            : String.join(" · ", line));

        List<List<String>> details = new ArrayList<>();
        add(details, "Program", program);
        add(details, "Phase", phase);
        if (progress != null && !FINISHED.equals(state)) add(details, "Progress", Math.round(progress * 100) + "%");
        if (FINISHED.equals(state)) add(details, "Finished", when(since));
        else if (since > 0) add(details, "Since", when(since));
        if (finish != null) add(details, "Ready", when(finish));
        if ("timer".equals(t)) add(details, "Duration", str(r.get("du")));
        if (Double.isFinite(battery)) add(details, "Battery", Math.round(battery) + "%");
        add(details, "Device", join(str(r.get("mf")), str(r.get("md"))));
        add(details, "Area", str(r.get("ar")));
        e.put("details", details);
        return e;
    }

    /**
     * Whether an appliance only seems to run: when one is switched off or loses its connection during a program, Home
     * Assistant can keep its last state for days. Its status, progress, time left, phase and program all stand still
     * then, well past the time it should have been ready.
     */
    private boolean stale(Map<?, ?> r, String state) {
        long updated = ms(r.get("up"));
        if (!RUNNING.equals(state) || updated <= 0) return false;
        long silent = now - updated;
        double end = Values.time(r.get("f"));
        if (!Double.isFinite(end)) end = Values.iso(String.valueOf(r.get("r")));
        if (!Double.isFinite(end)) {
            // Zero left is no expectation: a hob's power level reports it while it cooks.
            double left = Values.durationSeconds(r.get("r"), r.get("ru")), at = Values.time(r.get("rt"));
            if (left > 0 && Double.isFinite(at)) end = at + left * 1000;
        }
        if (Double.isFinite(end) && silent > OVERDUE_MS && now - end > OVERDUE_MS) return true;
        return silent > SILENT_MS && !(end > now);
    }

    static String category(String s) {
        if (s == null) return null;
        if (RUN.contains(s)) return RUNNING;
        if (PAUSE.contains(s)) return PAUSED;
        if (DELAY.contains(s)) return DELAYED;
        if (ATTEND.contains(s)) return ATTENTION;
        if (DONE.contains(s)) return FINISHED;
        return null;
    }

    private static String label(String state) {
        switch (state) {
            case PAUSED: return "Paused";
            case DELAYED: return "Delayed start";
            case ATTENTION: return "Needs attention";
            case FINISHED: return "Finished";
            default: return "Running";
        }
    }

    /** Null for running: the card uses the skin's primary color. */
    private static String color(String state) {
        switch (state) {
            case PAUSED: return "#ffa000";
            case DELAYED: return "#9e9e9e";
            case ATTENTION: return "#f44336";
            case FINISHED: return "#4caf50";
            default: return null;
        }
    }

    private static final Comparator<Map<String, Object>> EVENT_ORDER = (a, b) -> {
        List<String> order = Arrays.asList(ATTENTION, RUNNING, DELAYED, PAUSED, FINISHED);
        int c = Integer.compare(order.indexOf(a.get("state")), order.indexOf(b.get("state")));
        if (c != 0) return c;
        if (FINISHED.equals(a.get("state"))) return Long.compare(longOf(b.get("since")), longOf(a.get("since")));
        long fa = a.get("finish") == null ? Long.MAX_VALUE : (Long) a.get("finish");
        long fb = b.get("finish") == null ? Long.MAX_VALUE : (Long) b.get("finish");
        c = Long.compare(fa, fb);
        return c != 0 ? c : String.valueOf(a.get("name")).compareToIgnoreCase(String.valueOf(b.get("name")));
    };

    // Problems.

    private Map<String, Object> problem(Map<?, ?> r, Map<String, List<String>> notes) {
        String id = str(r.get("id"));
        Map<String, Object> p = base(r, "problem", str(r.get("n")), str(r.get("ic")) != null ? str(r.get("ic")) : "mdi:alert-circle-outline");
        String area = str(r.get("ar")), device = str(r.get("dn"));
        String name = ATTENTION_SUFFIX.matcher((String) p.get("name")).replaceAll("");
        p.put("name", name);
        p.put("line", device != null && !name.toLowerCase(locale).contains(device.toLowerCase(locale))
            ? join(device, area == null ? null : "· " + area) : area == null ? "" : area);
        List<List<String>> details = new ArrayList<>();
        add(details, "Device", device);
        add(details, "Model", join(str(r.get("mf")), str(r.get("md"))));
        add(details, "Area", area);
        add(details, "Since", when(ms(r.get("lc"))));
        List<List<String>> issues = new ArrayList<>();
        Object at = r.get("at");
        if (at instanceof List) {
            for (Object kv : (List<?>) at) {
                if (!(kv instanceof List) || ((List<?>) kv).size() < 2) continue;
                String key = str(((List<?>) kv).get(0));
                Object raw = ((List<?>) kv).get(1);
                if (key == null || Values.blank(raw)) continue;
                String value = raw.toString().trim();
                List<String> items = raw instanceof List ? texts((List<?>) raw) : Values.listItems(value);
                boolean issue = ISSUE_KEY.matcher(key).find();
                if (issue && (items != null || value.contains(" "))) {
                    for (String item : items != null ? items : Collections.singletonList(value)) issues.add(issue(item));
                    continue;
                }
                if (items != null) value = String.join(", ", items);
                double t = Values.iso(value);
                add(details, Values.human(key), Double.isFinite(t) ? when((long) t) : value);
            }
        }
        p.put("details", details);
        p.put("issues", issues);
        // The list says what is wrong too, when that is short: "Measurement stuck +1 · Attic".
        String first = issues.isEmpty() ? null : issues.get(0).get(0) != null ? issues.get(0).get(0) : issues.get(0).get(1);
        if (first != null && first.length() <= 30) {
            String line = (String) p.get("line");
            p.put("line", first + (issues.size() > 1 ? " +" + (issues.size() - 1) : "") + (line.isEmpty() ? "" : " · " + line));
        }
        p.put("note", notes(Collections.singletonList(id), notes, null));
        return p;
    }

    /** "Measurement stuck: voltage stuck at 3000" as a title and a text; the title is null when there is none. */
    static List<String> issue(String text) {
        int colon = text.indexOf(": ");
        if (colon < 1 || colon > 40 || text.substring(colon + 2).trim().isEmpty()) return Arrays.asList(null, capitalize(text));
        return Arrays.asList(capitalize(text.substring(0, colon).trim()), capitalize(text.substring(colon + 2).trim()));
    }

    private static List<String> texts(List<?> values) {
        List<String> out = new ArrayList<>();
        for (Object v : values) if (!Values.blank(v)) out.add(v.toString().trim());
        return out;
    }

    private Map<String, Object> battery(Map<?, ?> r, List<String> ids, Map<String, List<String>> notes) {
        String device = str(r.get("dn"));
        String name = device != null ? device : str(r.get("n"));
        Map<String, Object> p = base(r, "battery", name, "mdi:battery-alert-variant-outline");
        String type = str(r.get("bt"));
        double level = Values.num(r.get("lvl"));
        String levelText = Double.isFinite(level) ? Math.round(level) + "%" : null;
        p.put("battery", type);
        p.put("level", levelText);
        p.put("line", (type != null ? "Needs " + type : "Battery low") + (levelText != null ? " · " + levelText : ""));
        List<List<String>> details = new ArrayList<>();
        // With a battery type the card's battery block already shows the type and the level.
        if (type == null) add(details, "Level", levelText);
        double replaced = Values.time(r.get("rep"));
        if (Double.isFinite(replaced)) add(details, "Last replaced", date((long) replaced));
        add(details, "Model", join(str(r.get("mf")), str(r.get("md"))));
        add(details, "Area", str(r.get("ar")));
        add(details, "Low since", when(ms(r.get("lc"))));
        p.put("details", details);
        p.put("note", notes(ids, notes, str(r.get("note"))));
        // Battery Notes can record the new batteries.
        if (Boolean.TRUE.equals(r.get("bn"))) {
            Map<String, Object> data = new LinkedHashMap<>();
            if (str(r.get("dv")) != null) data.put("device_id", str(r.get("dv")));
            else if (str(r.get("src")) != null) data.put("source_entity_id", str(r.get("src")));
            if (!data.isEmpty()) p.put("replace", data);
        }
        return p;
    }

    private Map<String, Object> base(Map<?, ?> r, String kind, String name, String icon) {
        Map<String, Object> p = new LinkedHashMap<>();
        String id = str(r.get("id"));
        p.put("key", id);
        p.put("entity", id);
        p.put("kind", kind);
        p.put("name", name != null ? name : id);
        p.put("icon", icon);
        p.put("since", ms(r.get("lc")));
        p.put("color", "battery".equals(kind) ? "#ff9800" : "#f44336");
        p.put("battery", null);
        p.put("issues", Collections.emptyList());
        p.put("replace", null);
        return p;
    }

    private static int score(Map<?, ?> r) {
        return (Boolean.TRUE.equals(r.get("bn")) ? 2 : 0) + (r.get("rep") != null ? 1 : 0);
    }

    private static String notes(List<String> ids, Map<String, List<String>> notes, String own) {
        Set<String> out = new java.util.LinkedHashSet<>();
        for (String id : ids) {
            List<String> n = notes.get(id);
            if (n != null) out.addAll(n);
        }
        if (own != null && !own.trim().isEmpty()) out.add(own.trim());
        return out.isEmpty() ? null : String.join("\n", out);
    }

    // Helpers.

    static String cleanName(String n) {
        if (n == null) return "Activity";
        String s = STATUS_SUFFIX.matcher(n.trim()).replaceAll("").trim();
        return capitalize(s.isEmpty() ? n.trim() : s);
    }

    static String icon(String t, String own, String hint) {
        if (own != null) return own;
        String h = hint.toLowerCase(Locale.ROOT);
        if (t.equals("timer")) return "mdi:timer-outline";
        if (h.contains("dishwasher")) return "mdi:dishwasher";
        if (h.contains("dryer") || h.contains("droger")) return "mdi:tumble-dryer";
        if (h.contains("wash") || h.contains("wasmachine")) return "mdi:washing-machine";
        if (h.contains("oven") || h.contains("stove") || h.contains("cook") || h.contains("hob")) return "mdi:stove";
        if (h.contains("microwave")) return "mdi:microwave";
        if (h.contains("coffee")) return "mdi:coffee-maker";
        if (h.contains("fridge") || h.contains("freezer") || h.contains("refrigerator")) return "mdi:fridge";
        if (h.contains("mower")) return "mdi:robot-mower";
        if (t.equals("vac") || h.contains("vacuum")) return "mdi:robot-vacuum";
        if (h.contains("printer")) return "mdi:printer-3d";
        if (h.contains("car") || h.contains("charg")) return "mdi:car-electric";
        return t.equals("run") ? "mdi:play-circle-outline" : "mdi:progress-clock";
    }

    private String when(long ms) {
        if (ms <= 0) return null;
        Calendar a = Calendar.getInstance(zone), b = Calendar.getInstance(zone);
        a.setTimeInMillis(ms);
        b.setTimeInMillis(now);
        boolean today = a.get(Calendar.YEAR) == b.get(Calendar.YEAR) && a.get(Calendar.DAY_OF_YEAR) == b.get(Calendar.DAY_OF_YEAR);
        return format(today ? "HH:mm" : "EEE d MMM, HH:mm", ms);
    }

    private String date(long ms) { return format("d MMM yyyy", ms); }

    /** "1h 05m", "14 min", "<1 min". */
    static String duration(long minutes) {
        if (minutes < 1) return "<1 min";
        if (minutes < 60) return minutes + " min";
        return (minutes / 60) + "h " + String.format(Locale.US, "%02d", minutes % 60) + "m";
    }

    /** "20:44", or "Thu 07:30" when it is not today. */
    private String clock(long ms) {
        Calendar a = Calendar.getInstance(zone), b = Calendar.getInstance(zone);
        a.setTimeInMillis(ms);
        b.setTimeInMillis(now);
        boolean today = a.get(Calendar.YEAR) == b.get(Calendar.YEAR) && a.get(Calendar.DAY_OF_YEAR) == b.get(Calendar.DAY_OF_YEAR);
        return format(today ? "HH:mm" : "EEE HH:mm", ms);
    }

    /** "just now", "12 min ago", "3 h ago", "2 days ago". */
    String ago(long ms) {
        if (ms <= 0) return "";
        long m = Math.max(0, (now - ms) / 60_000);
        if (m < 1) return "just now";
        if (m < 60) return m + " min ago";
        if (m < 24 * 60) return (m / 60) + " h ago";
        long d = m / (24 * 60);
        return d + (d == 1 ? " day ago" : " days ago");
    }

    private String format(String pattern, long ms) {
        SimpleDateFormat f = new SimpleDateFormat(pattern, locale);
        f.setTimeZone(zone);
        return f.format(new Date(ms));
    }

    private static String detail(Object v) {
        String s = Values.human(v);
        return s == null || NOT_A_DETAIL.contains(s.toLowerCase(Locale.ROOT)) ? null : s;
    }

    private static void add(List<List<String>> rows, String label, String value) {
        if (value != null && !value.trim().isEmpty()) rows.add(Arrays.asList(label, value));
    }

    private static String join(String a, String b) {
        if (a == null) return b;
        if (b == null) return a;
        return a + " " + b;
    }

    private static double clamp(double v) { return Math.max(0, Math.min(1, v)); }

    private static long ms(Object v) {
        double t = Values.time(v);
        return Double.isFinite(t) ? (long) t : 0;
    }

    private static long longOf(Object v) { return v instanceof Number ? ((Number) v).longValue() : 0; }

    private static String str(Object v) { return Values.text(v); }

    private static String lower(Object v) {
        String s = Values.text(v);
        return s == null ? null : s.toLowerCase(Locale.ROOT);
    }

    static String capitalize(String s) {
        if (s == null || s.isEmpty()) return s;
        return Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }

    private static Set<String> set(String... values) { return new HashSet<>(Arrays.asList(values)); }
}
