// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Aivaras Aukselis
package liveactivity;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import me.jxl.kiosk.plugins.PluginHost;

/**
 * Keeps the card's data: discovers the entities in Home Assistant every 10 minutes with a one-shot template, follows
 * them with a live template subscription, and publishes what the card shows as card data {@code live}. All state
 * lives on the hub's own thread.
 */
final class Hub {
    static final String DATA_KEY = "live";
    static final long DISCOVER_EVERY_MS = 10 * 60_000L;
    static final long COLLAPSE_AFTER_MS = 2 * 60_000L;
    static final long RETRY_MS = 60_000L;
    static final long LAST_FINISHED_MS = 12 * 3_600_000L;

    /** Where the hub reads its template files. */
    interface Templates { String read(String name) throws java.io.IOException; }

    private final PluginHost host;
    private final Templates templates;
    private final ScheduledExecutorService exec;
    private volatile boolean stopped;

    private Settings settings = Settings.from(Collections.emptyMap());
    private Map<String, Object> discovery;
    private List<?> rows = Collections.emptyList();
    private boolean loaded, lite;
    private String error;
    private String discoverKey, liveKey;
    private int next;
    /** The item or list the card shows instead of its sections ("@events", "@problems" or a key), and where back goes. */
    private String open, parent;
    private String notice;
    private long noticeUntil;
    private ScheduledFuture<?> collapse, retry, clear;
    private final Map<String, Long> dismissed = new HashMap<>();
    private List<Map<String, Object>> lastProblems = new ArrayList<>();
    private final Map<String, Long> finishedSince = new HashMap<>();
    private String lastName;
    private long lastAt;
    private String lastStatus = "";
    /** For tests: the time the presenter uses. */
    long fixedNow;

    Hub(PluginHost host, Templates templates) {
        this.host = host;
        this.templates = templates;
        this.exec = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "live-activity-hub");
            t.setDaemon(true);
            return t;
        });
    }

    void start(Map<String, Object> raw) {
        post(() -> {
            settings = Settings.from(raw);
            publish();
            discover();
        });
        exec.scheduleWithFixedDelay(() -> safely(this::discover), DISCOVER_EVERY_MS, DISCOVER_EVERY_MS, TimeUnit.MILLISECONDS);
        // Countdowns and "12 min ago" change every minute without a state change: redraw on the minute.
        long now = System.currentTimeMillis();
        exec.scheduleAtFixedRate(() -> safely(this::publish), 60_000 - now % 60_000 + 500, 60_000, TimeUnit.MILLISECONDS);
    }

    void configure(Map<String, Object> raw) {
        post(() -> {
            Settings next = Settings.from(raw);
            Settings was = settings;
            settings = next;
            if (!next.discoveryEquals(was)) discover();
            else if (!next.manual.equals(was.manual)) subscribeLive();
            else publish();
        });
    }

    void stop() {
        stopped = true;
        exec.shutdownNow();
    }

    /** Runs a command from a card's ks://plugin link or a gesture. */
    void execute(String command, Map<String, Object> arguments) {
        Object args = arguments == null ? null : arguments.get("args");
        String arg = args instanceof List && !((List<?>) args).isEmpty() ? String.valueOf(((List<?>) args).get(0)) : null;
        post(() -> {
            switch (command) {
                case "toggle":
                    if (arg == null) {
                        show(null, null);
                    } else if (arg.startsWith("@")) {
                        show(arg.equals(open) ? null : arg, null);
                    } else if (arg.equals(open)) {
                        show(parent, null);
                    } else {
                        // From a full list, back returns to it.
                        show(arg, open != null && open.startsWith("@") ? open : null);
                    }
                    break;
                case "back":
                    show(parent, null);
                    break;
                case "dismiss":
                    if (arg != null && finishedSince.containsKey(arg)) {
                        dismissed.put(arg, finishedSince.get(arg));
                        if (arg.equals(open)) show(parent, null);
                        else publish();
                    }
                    break;
                case "replace":
                    replace(arg);
                    break;
                case "refresh":
                    discover();
                    break;
                default:
                    host.log("Unknown command " + command);
            }
        });
    }

    /** Shows an item or a full list in the card, or the sections again; closes by itself after two minutes. */
    private void show(String what, String back) {
        open = what;
        parent = what == null ? null : back;
        if (collapse != null) collapse.cancel(false);
        if (open != null) {
            collapse = exec.schedule(() -> safely(() -> show(null, null)), COLLAPSE_AFTER_MS, TimeUnit.MILLISECONDS);
        }
        publish();
    }

    /** Battery Notes' set_battery_replaced. The card's button asks with Kiosk Satellite's confirmation first. */
    private void replace(String key) {
        Map<String, Object> problem = key == null ? null : find(lastProblems, key);
        Object data = problem == null ? null : problem.get("replace");
        if (!(data instanceof Map)) return;
        Map<String, Object> message = new LinkedHashMap<>();
        message.put("type", "call_service");
        message.put("domain", "battery_notes");
        message.put("service", "set_battery_replaced");
        message.put("service_data", new LinkedHashMap<>((Map<?, ?>) data));
        String name = String.valueOf(problem.get("name"));
        host.haCall(message, (ok, result, err) -> post(() -> {
            notice = ok ? "Batteries of " + name + " marked as replaced" : "Could not mark them replaced: " + err;
            noticeUntil = now() + 8_000;
            schedulePublish(8_500);
            publish();
        }));
    }

    private void schedulePublish(long delay) {
        if (clear != null) clear.cancel(false);
        clear = exec.schedule(() -> safely(this::publish), delay, TimeUnit.MILLISECONDS);
    }

    private static Map<String, Object> find(List<Map<String, Object>> list, String key) {
        for (Map<String, Object> m : list) if (key.equals(m.get("key"))) return m;
        return null;
    }

    void onEvent(String event, Map<String, Object> payload) {
        if (!event.startsWith("ks.ha.subscription.")) return;
        String key = event.substring("ks.ha.subscription.".length());
        post(() -> subscriptionEvent(key, payload));
    }

    // Hub thread from here on.

    private void discover() {
        if (discoverKey != null) host.haUnsubscribe(discoverKey);
        String key = "discover-" + (++next);
        discoverKey = key;
        Map<String, Object> variables = new HashMap<>();
        variables.put("opts", settings.discoveryOptions());
        variables.put("ignore", new ArrayList<>(settings.ignore));
        subscribe(key, "discover.jinja", variables);
    }

    private void subscribeLive() {
        if (discovery == null) return;
        if (liveKey != null) host.haUnsubscribe(liveKey);
        String key = "live-" + (++next);
        liveKey = key;
        Map<String, Object> variables = new HashMap<>();
        variables.put("d", discovery);
        variables.put("manual", settings.manualVariables());
        variables.put("lite", lite);
        subscribe(key, "live.jinja", variables);
    }

    private void subscribe(String key, String file, Map<String, Object> variables) {
        String template;
        try {
            template = templates.read(file);
        } catch (java.io.IOException e) {
            fail("Could not read " + file + ": " + e.getMessage());
            return;
        }
        Map<String, Object> message = new LinkedHashMap<>();
        message.put("type", "render_template");
        message.put("template", template);
        message.put("variables", variables);
        message.put("report_errors", true);
        message.put("strict", false);
        host.haSubscribe(key, message, (ok, data, err) -> post(() -> {
            if (ok) return;
            if (key.equals(discoverKey)) discoverKey = null;
            if (key.equals(liveKey)) liveKey = null;
            fail("Home Assistant: " + err);
            scheduleRetry();
        }));
    }

    private void subscriptionEvent(String key, Map<String, Object> payload) {
        boolean isDiscover = key.equals(discoverKey), isLive = key.equals(liveKey);
        if (!isDiscover && !isLive) return;
        Object type = payload.get("type");
        if ("event".equals(type) && payload.get("event") instanceof Map) {
            Map<?, ?> e = (Map<?, ?>) payload.get("event");
            if (e.containsKey("error")) {
                if (!"WARNING".equals(e.get("level"))) fail("Template: " + e.get("error"));
                return;
            }
            Object result = e.get("result");
            if (result instanceof String) {
                try { result = Json.parse(((String) result).trim()); } catch (RuntimeException ex) { fail("Unreadable result"); return; }
            }
            if (!(result instanceof Map)) return;
            if (isDiscover) {
                // One answer is all discovery needs: it reads whole domains, so it is not left running.
                host.haUnsubscribe(key);
                discoverKey = null;
                @SuppressWarnings("unchecked") Map<String, Object> found = (Map<String, Object>) result;
                if (!found.equals(discovery) || liveKey == null) {
                    discovery = found;
                    subscribeLive();
                }
            } else {
                Object r = ((Map<?, ?>) result).get("rows");
                rows = r instanceof List ? (List<?>) r : Collections.emptyList();
                loaded = true;
                error = null;
                publish();
            }
        } else if ("too_large".equals(type) && isLive && !lite) {
            // Leave out the problems' attributes and try again.
            lite = true;
            subscribeLive();
        } else if ("ended".equals(type)) {
            if (isLive) liveKey = null;
            if (isDiscover) discoverKey = null;
            scheduleRetry();
        }
    }

    private long now() { return fixedNow > 0 ? fixedNow : System.currentTimeMillis(); }

    private void scheduleRetry() {
        if (retry != null && !retry.isDone()) return;
        retry = exec.schedule(() -> safely(() -> {
            if (discovery == null || discoverKey == null && liveKey == null) discover();
            else if (liveKey == null) subscribeLive();
        }), RETRY_MS, TimeUnit.MILLISECONDS);
    }

    private void fail(String message) {
        error = message;
        publish();
    }

    private void publish() {
        long now = now();
        Presenter.Result r = new Presenter(now, TimeZone.getDefault(), Locale.getDefault())
            .present(rows, settings.notes, dismissed);
        for (Map<String, Object> e : r.events) {
            if (!Presenter.FINISHED.equals(e.get("state"))) continue;
            long since = (Long) e.get("since");
            finishedSince.put((String) e.get("key"), since);
            if (since >= lastAt) {
                lastAt = since;
                lastName = (String) e.get("name");
            }
        }
        List<Map<String, Object>> events = settings.showLive ? r.events : new ArrayList<>();
        lastProblems = r.problems;
        // An item that resolved itself while open: back to where it was opened from.
        Map<String, Object> detail = null;
        if (open != null && !open.startsWith("@")) {
            Map<String, Object> e = find(events, open), p = find(r.problems, open);
            if (e != null) { detail = new LinkedHashMap<>(e); detail.put("type", "event"); }
            else if (p != null) { detail = new LinkedHashMap<>(p); detail.put("type", "problem"); }
            else { open = parent; parent = null; }
        }
        if (notice != null && now > noticeUntil) notice = null;
        Map<String, Object> data = new LinkedHashMap<>();
        data.put("ready", loaded);
        data.put("events", events);
        // Issue texts can be long and card data is limited: only the open item needs them.
        List<Map<String, Object>> listed = new ArrayList<>();
        for (Map<String, Object> p : r.problems) {
            Map<String, Object> copy = new LinkedHashMap<>(p);
            copy.remove("issues");
            listed.add(copy);
        }
        data.put("problems", listed);
        data.put("open", open);
        data.put("parent", parent);
        data.put("detail", detail);
        data.put("notice", notice);
        data.put("error", error);
        String last = null;
        if (lastName != null && now - lastAt < LAST_FINISHED_MS) {
            java.text.SimpleDateFormat f = new java.text.SimpleDateFormat("HH:mm", Locale.getDefault());
            f.setTimeZone(TimeZone.getDefault());
            last = lastName + " finished at " + f.format(new java.util.Date(lastAt));
        }
        data.put("last_text", last);
        try {
            host.publishCardData(DATA_KEY, data);
        } catch (RuntimeException ex) {
            host.log("Card data refused: " + ex.getMessage());
        }
        status(events.size(), r.problems.size(), r.stale);
    }

    private void status(int events, int problems, List<String> stale) {
        String text = error != null ? error
            : !loaded ? "Looking for entities in Home Assistant"
            : events + (events == 1 ? " activity, " : " activities, ") + problems + (problems == 1 ? " problem" : " problems")
                + (discovery == null ? "" : ". Watching " + count("app") + " appliances, " + count("timer") + " timers, "
                    + count("prob") + " problem and " + count("bat") + " battery sensors")
                + (stale.isEmpty() ? "" : ". Hidden, no longer updating: " + String.join(", ", stale));
        if (text.equals(lastStatus)) return;
        lastStatus = text;
        try { host.status(text, error != null); } catch (RuntimeException ignored) { /* Stopped. */ }
    }

    private int count(String key) {
        Object v = discovery.get(key);
        return v instanceof List ? ((List<?>) v).size() : 0;
    }

    private void post(Runnable task) {
        if (stopped) return;
        try { exec.execute(() -> safely(task)); } catch (RuntimeException ignored) { /* Shut down. */ }
    }

    private void safely(Runnable task) {
        if (stopped) return;
        try {
            task.run();
        } catch (RuntimeException e) {
            if (!stopped) {
                try { host.log("Live activity: " + e); } catch (RuntimeException ignored) { /* Revoked. */ }
            }
        }
    }

    /** For tests: waits for queued work. */
    void drain() throws InterruptedException {
        CountDownLatch done = new CountDownLatch(1);
        exec.execute(done::countDown);
        done.await(5, TimeUnit.SECONDS);
    }

    /** The plugin's settings, as the hub uses them. */
    static final class Settings {
        boolean appliances, timers, vacuums, running, problems, batteries, showLive = true;
        final List<Map<String, Object>> manual = new ArrayList<>();
        final Map<String, List<String>> notes = new HashMap<>();
        final List<String> ignore = new ArrayList<>();

        static Settings from(Map<String, Object> raw) {
            Settings s = new Settings();
            s.appliances = bool(raw.get("appliances"), true);
            s.timers = bool(raw.get("timers"), true);
            s.vacuums = bool(raw.get("vacuums"), true);
            s.running = bool(raw.get("runningSensors"), false);
            s.problems = bool(raw.get("problems"), true);
            s.batteries = bool(raw.get("batteries"), true);
            for (Map<?, ?> row : rows(raw.get("activities"))) {
                String entity = Values.text(row.get("entity"));
                if (entity == null) continue;
                Map<String, Object> m = new LinkedHashMap<>();
                m.put("entity", entity);
                List<String> states = new ArrayList<>();
                String list = Values.text(row.get("states"));
                if (list != null) {
                    for (String part : list.split(",")) {
                        if (!part.trim().isEmpty()) states.add(part.trim().toLowerCase(Locale.ROOT));
                    }
                }
                m.put("states", states);
                for (String k : Arrays.asList("name", "icon", "progress", "remaining", "detail")) {
                    String v = Values.text(row.get(k));
                    m.put(k, v == null ? "" : v);
                }
                s.manual.add(m);
            }
            for (Map<?, ?> row : rows(raw.get("notes"))) {
                String entity = Values.text(row.get("entity")), note = Values.text(row.get("note"));
                if (entity != null && note != null) s.notes.computeIfAbsent(entity, k -> new ArrayList<>()).add(note);
            }
            for (Map<?, ?> row : rows(raw.get("ignore"))) {
                String entity = Values.text(row.get("entity"));
                if (entity != null && !s.ignore.contains(entity)) s.ignore.add(entity);
            }
            return s;
        }

        Map<String, Object> discoveryOptions() {
            Map<String, Object> o = new LinkedHashMap<>();
            o.put("appliances", appliances);
            o.put("timers", timers);
            o.put("vacuums", vacuums);
            o.put("running", running);
            o.put("problems", problems);
            o.put("batteries", batteries);
            return o;
        }

        List<Map<String, Object>> manualVariables() { return new ArrayList<>(manual); }

        boolean discoveryEquals(Settings o) {
            return discoveryOptions().equals(o.discoveryOptions()) && ignore.equals(o.ignore);
        }

        private static List<Map<?, ?>> rows(Object v) {
            List<Map<?, ?>> out = new ArrayList<>();
            if (v instanceof List) for (Object o : (List<?>) v) if (o instanceof Map) out.add((Map<?, ?>) o);
            return out;
        }

        private static boolean bool(Object v, boolean fallback) { return v instanceof Boolean ? (Boolean) v : fallback; }
    }
}
