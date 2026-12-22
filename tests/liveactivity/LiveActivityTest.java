// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Aivaras Aukselis
package liveactivity;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import me.jxl.kiosk.plugins.PluginHost;

/**
 * Runs on a plain JVM. The presenter reads tests/fixtures/live.json, the rows tools/test_templates.py rendered from
 * the real templates, so both sides of the template are tested against the same data.
 */
public final class LiveActivityTest {
    static final TimeZone AMS = TimeZone.getTimeZone("Europe/Amsterdam");
    static int checks;

    public static void main(String[] args) throws Exception {
        TimeZone.setDefault(AMS);
        Locale.setDefault(Locale.UK);
        Map<?, ?> fixture = (Map<?, ?>) Json.parse(new String(Files.readAllBytes(Paths.get("tests/fixtures/live.json")),
            StandardCharsets.UTF_8));
        long now = ((Number) fixture.get("now")).longValue();
        List<?> rows = (List<?>) ((Map<?, ?>) fixture.get("live")).get("rows");
        values();
        presenter(rows, now);
        stale(rows, now);
        issues(rows, now);
        dismissing(rows, now);
        hub(fixture, now);
        System.out.println("LiveActivityTest: " + checks + " checks passed");
    }

    static void values() {
        approx(4500, Values.durationSeconds("1.25", "h"), "hours");
        approx(2100, Values.durationSeconds("35", "min"), "minutes");
        approx(2100, Values.durationSeconds("35", null), "minutes without a unit");
        approx(330, Values.durationSeconds("0:05:30", null), "clock");
        approx(90000, Values.clockSeconds("1 day, 1:00:00"), "a day and an hour");
        check(Double.isNaN(Values.iso("Drying")), "not a time");
        eq("Cotton", Values.human("Cotton"), "already human");
        eq("Eco50", Values.human("Dishcare.Dishwasher.Program.Eco50"), "raw Home Connect key");
        eq("Last seen", Values.human("last_seen"), "attribute key");
        eq("Dishwasher", Presenter.cleanName("Dishwasher Operation State"), "status suffix");
        eq("Tumble dryer", Presenter.cleanName("tumble dryer"), "capitalized");
    }

    static void presenter(List<?> rows, long now) {
        Map<String, List<String>> notes = new HashMap<>();
        notes.put("binary_sensor.front_door_battery_low", Collections.singletonList("Spare batteries in the hall drawer"));
        notes.put("binary_sensor.kitchen_leak", Collections.singletonList("Check under the sink"));
        Presenter.Result r = new Presenter(now, AMS, Locale.UK).present(rows, notes, new HashMap<>());

        List<String> order = new ArrayList<>();
        for (Map<String, Object> e : r.events) order.add((String) e.get("key"));
        eq(Arrays.asList("timer.pasta", "sensor.tumble_dryer", "sensor.dishwasher_operation_state",
            "sensor.bosch_hob_operation_state", "sensor.car_charging_state", "vacuum.roborock",
            "sensor.washer_operation_state"), order,
            "running by finish time, then without one, finished last");

        Map<String, Object> dish = find(r.events, "sensor.dishwasher_operation_state");
        eq("Dishwasher", dish.get("name"), "name without the status suffix");
        eq("mdi:dishwasher", dish.get("icon"), "icon from the name");
        eq("running", dish.get("state"), "Run is running");
        approx(0.47, (Double) dish.get("progress"), "progress sensor");
        // 1.25 h left, as of the remaining sensor's last update a minute ago.
        eq(now - 60_000 + 4_500_000, dish.get("finish"), "finish from hours left");
        eq("Drying · Eco 50°C", dish.get("line"), "phase and program");
        check(((List<?>) dish.get("details")).contains(Arrays.asList("Area", "Kitchen")), "area in details");

        // The hob shows once, though its zone 500 runs too, and without a full bar for a power level that never ends.
        Map<String, Object> hob = find(r.events, "sensor.bosch_hob_operation_state");
        eq("Bosch Hob", hob.get("name"), "the device's name");
        eq("mdi:stove", hob.get("icon"), "hob icon");
        eq("Power Level Mode", hob.get("line"), "program");
        check(hob.get("progress") == null && hob.get("finish") == null, "100% with nothing left is no progress");
        approx(0, (Double) hob.get("ring"), "no bar");

        Map<String, Object> dryer = find(r.events, "sensor.tumble_dryer");
        eq("mdi:tumble-dryer", dryer.get("icon"), "dryer icon");
        check(dryer.get("progress") == null && dryer.get("start") != null, "no progress sensor: start for the ring");

        Map<String, Object> washer = find(r.events, "sensor.washer_operation_state");
        eq("finished", washer.get("state"), "finished");
        eq("#4caf50", washer.get("color"), "finished is green");
        eq(Boolean.TRUE, washer.get("dismiss"), "finished can be dismissed");
        approx(1.0, (Double) washer.get("progress"), "finished is full");
        check(washer.get("finish") == null, "no countdown once finished");
        eq("Cotton", washer.get("line"), "program");

        eq("1h 14m", dish.get("left_text"), "time left");
        eq("ready 20:44", dish.get("ready_text"), "ready time");
        approx(0.47, (Double) dish.get("ring"), "ring from the progress sensor");
        eq("12 min ago · Cotton", washer.get("sub"), "finished line");
        check(washer.get("left_text") == null, "nothing left once finished");

        Map<String, Object> pasta = find(r.events, "timer.pasta");
        eq("4 min", pasta.get("left_text"), "timer left");
        approx(0.6, (Double) pasta.get("ring"), "timer ring from its start and finish");
        eq(now + 4 * 60_000, pasta.get("finish"), "timer finish");
        eq(now - 6 * 60_000, pasta.get("start"), "timer start from its duration");

        Map<String, Object> car = find(r.events, "sensor.car_charging_state");
        eq("Charging", car.get("label"), "activity label from its state");
        eq("mdi:car-electric", car.get("icon"), "activity icon from settings");

        eq("Battery 67%", find(r.events, "vacuum.roborock").get("line"), "vacuum battery");

        List<String> problems = new ArrayList<>();
        for (Map<String, Object> p : r.problems) problems.add((String) p.get("key"));
        eq(Arrays.asList("binary_sensor.remote_battery_low", "binary_sensor.kitchen_leak",
            "binary_sensor.attic_door_needs_attention", "binary_sensor.front_door_battery_plus_low"), problems, "one per device, newest first");

        Map<String, Object> remote = find(r.problems, "binary_sensor.remote_battery_low");
        Map<String, Object> door = find(r.problems, "binary_sensor.front_door_battery_plus_low");
        eq("Front door", door.get("name"), "device name for a battery");
        eq("CR1632", door.get("battery"), "battery type");
        eq("Needs CR1632 · 8%", door.get("line"), "what to buy");
        eq("Spare batteries in the hall drawer\nTwist the cover anticlockwise", door.get("note"),
            "the user's note on the device's other battery sensor, then Battery Notes' note");
        eq(Collections.singletonMap("device_id", "dev_door"), door.get("replace"), "can mark replaced");
        check(((List<?>) door.get("details")).contains(Arrays.asList("Last replaced", "14 Mar 2026")), "replaced date");
        check(!((List<?>) door.get("details")).toString().contains("Level"), "the battery block shows the level");
        check(((List<?>) remote.get("details")).contains(Arrays.asList("Level", "5%")), "level without a battery block");

        eq("Battery low · 5%", remote.get("line"), "no Battery Notes");
        check(remote.get("replace") == null, "nothing to mark without Battery Notes");

        Map<String, Object> leak = find(r.problems, "binary_sensor.kitchen_leak");
        eq("Leak sensor · Kitchen", leak.get("line"), "device and area");
        eq("Leak sensor · Kitchen · 2 h ago", leak.get("meta"), "with how long ago");
        eq("#f44336", leak.get("color"), "problems are red");
        eq("#ff9800", door.get("color"), "batteries are amber");
        eq("Check under the sink", leak.get("note"), "user note");
        check(((List<?>) leak.get("details")).contains(Arrays.asList("Last seen", "18:00")), "ISO attribute as a time");
        check(((List<?>) leak.get("details")).contains(Arrays.asList("Model", "Aqara SJCGQ11LM")), "model");
    }

    static final long MIN = 60_000, HOUR = 60 * MIN;

    /** The dishwasher's row, with other values; whether it shows. */
    static boolean shows(List<?> rows, long now, Object... changes) {
        Map<String, Object> row = new HashMap<>();
        for (Object o : rows) {
            if (!"sensor.dishwasher_operation_state".equals(((Map<?, ?>) o).get("id"))) continue;
            for (Map.Entry<?, ?> e : ((Map<?, ?>) o).entrySet()) row.put((String) e.getKey(), e.getValue());
        }
        for (int i = 0; i < changes.length; i += 2) row.put((String) changes[i], changes[i + 1]);
        Presenter.Result r = new Presenter(now, AMS, Locale.UK).present(Collections.singletonList(row), new HashMap<>(), new HashMap<>());
        check(r.events.size() + r.stale.size() == 1, "shown or stale");
        return r.events.size() == 1;
    }

    static void stale(List<?> rows, long now) {
        // 1.25 h left, updated a minute ago.
        check(shows(rows, now), "running");
        check(shows(rows, now + 2 * HOUR), "a little late is not stale");
        check(!shows(rows, now + 3 * HOUR), "well past its finish and silent");
        check(shows(rows, now + 3 * HOUR, "up", now + 3 * HOUR - 5 * MIN), "late, but still updating");
        check(!shows(rows, now, "r", null, "up", now - 13 * HOUR), "no finish: silent for half a day");
        check(shows(rows, now, "r", "0", "rt", now - 3 * HOUR, "up", now - 3 * HOUR), "zero left is no finish time");
        check(shows(rows, now, "s", "paused", "up", now - 48 * HOUR), "paused stays");
        check(shows(rows, now, "s", "finished", "up", now - 48 * HOUR), "finished stays until dismissed");
        check(shows(rows, now, "up", null), "unknown update time");
        // A real freeze: the last update came at 18:48:36 with 3h 22m left, and the state stayed "run" overnight.
        long froze = (long) Values.iso("2026-12-21T17:48:36Z");
        Object[] last = {"p", "10.0", "r", "3.36666666666667", "ru", "h", "rt", froze, "up", froze};
        check(shows(rows, (long) Values.iso("2026-12-21T22:00:00+01:00"), last), "frozen, but due at 22:10");
        check(shows(rows, (long) Values.iso("2026-12-21T23:10:00+01:00"), last), "within the hour after");
        check(!shows(rows, (long) Values.iso("2026-12-21T23:11:00+01:00"), last), "hidden an hour after it was due");
        check(!shows(rows, (long) Values.iso("2026-12-22T08:00:00+01:00"), last), "hidden the next morning");
    }

    static void issues(List<?> rows, long now) {
        Map<String, Object> attic = find(new Presenter(now, AMS, Locale.UK).present(rows, new HashMap<>(), new HashMap<>()).problems,
            "binary_sensor.attic_door_needs_attention");
        eq("Attic Door", attic.get("name"), "the section already says needs attention");
        eq("Measurement stuck +1 · Attic · 6 h ago", attic.get("meta"), "what is wrong in the list");
        eq(Arrays.asList(
            Arrays.asList("Measurement stuck", "Voltage stuck at 3000 for 5 days, while the other values of this sensor went on changing"),
            Arrays.asList(null, "Low signal")), attic.get("issues"), "title and text");
        check(!attic.get("details").toString().contains("Issues"), "not in the table too");
        eq(Arrays.asList("a, b", "it's", "cut…"), Values.listItems("['a, b', \"it's\", 'cut"), "a list as text");
        check(Values.listItems("[kitchen]") == null && Values.listItems("Offline") == null, "not a list");
    }

    static void dismissing(List<?> rows, long now) {
        Map<String, Long> dismissed = new HashMap<>();
        Presenter.Result before = new Presenter(now, AMS, Locale.UK).present(rows, new HashMap<>(), dismissed);
        long since = (Long) find(before.events, "sensor.washer_operation_state").get("since");
        dismissed.put("sensor.washer_operation_state", since);
        Presenter.Result after = new Presenter(now, AMS, Locale.UK).present(rows, new HashMap<>(), dismissed);
        check(find(after.events, "sensor.washer_operation_state") == null, "dismissed finish is hidden");
        dismissed.put("sensor.washer_operation_state", since - 1);
        Presenter.Result again = new Presenter(now, AMS, Locale.UK).present(rows, new HashMap<>(), dismissed);
        check(find(again.events, "sensor.washer_operation_state") != null, "a new finish shows again");
    }

    @SuppressWarnings("unchecked")
    static void hub(Map<?, ?> fixture, long now) throws Exception {
        FakeHost host = new FakeHost();
        Hub hub = new Hub(host, name -> new String(Files.readAllBytes(Paths.get("assets/templates/" + name)), StandardCharsets.UTF_8));
        hub.fixedNow = now;
        Map<String, Object> settings = new HashMap<>();
        settings.put("runningSensors", true);
        Map<String, Object> note = new HashMap<>();
        note.put("entity", "binary_sensor.kitchen_leak");
        note.put("note", "Check under the sink");
        settings.put("notes", Collections.singletonList(note));
        settings.put("ignore", Collections.singletonList(Collections.singletonMap("entity", "binary_sensor.ignored_problem")));
        hub.start(settings);
        hub.drain();
        eq(1, host.subscriptions.size(), "discovery first");
        Map<String, Object> discover = host.subscriptions.get("discover-1");
        Map<?, ?> vars = (Map<?, ?>) discover.get("variables");
        eq(Boolean.TRUE, ((Map<?, ?>) vars.get("opts")).get("running"), "options reach discovery");
        eq(Collections.singletonList("binary_sensor.ignored_problem"), vars.get("ignore"), "ignore list");
        check(((String) discover.get("template")).contains("states.sensor"), "discovery template from assets");
        eq(Boolean.FALSE, host.lastData().get("ready"), "not ready before the first result");

        hub.onEvent("ks.ha.subscription.discover-1", result(fixture.get("discovery")));
        hub.drain();
        check(!host.subscriptions.containsKey("discover-1"), "discovery does not stay subscribed");
        Map<String, Object> live = host.subscriptions.get("live-2");
        check(live != null, "live subscription");
        eq(fixture.get("discovery"), ((Map<?, ?>) live.get("variables")).get("d"), "live follows what discovery found");

        hub.onEvent("ks.ha.subscription.live-2", result(fixture.get("live")));
        hub.drain();
        Map<String, Object> data = host.lastData();
        eq(Boolean.TRUE, data.get("ready"), "ready");
        eq(7, ((List<?>) data.get("events")).size(), "events published");
        eq(4, ((List<?>) data.get("problems")).size(), "problems published");
        eq("Washing machine finished at 19:18", data.get("last_text"), "last finished");

        // A tap shows an item in place of the sections; back closes it.
        hub.execute("toggle", args("binary_sensor.kitchen_leak"));
        hub.drain();
        eq("binary_sensor.kitchen_leak", host.lastData().get("open"), "tap opens details");
        Map<?, ?> detail = (Map<?, ?>) host.lastData().get("detail");
        eq("problem", detail.get("type"), "detail of a problem");
        eq("Check under the sink", detail.get("note"), "with its note");
        hub.execute("back", new HashMap<>());
        hub.drain();
        eq(null, host.lastData().get("open"), "back closes it");
        eq(null, host.lastData().get("detail"), "no detail");

        // From the full list, back returns to the list.
        hub.execute("toggle", args("@problems"));
        hub.execute("toggle", args("binary_sensor.front_door_battery_plus_low"));
        hub.drain();
        eq("@problems", host.lastData().get("parent"), "opened from the full list");
        hub.execute("back", new HashMap<>());
        hub.drain();
        eq("@problems", host.lastData().get("open"), "back to the full list");
        hub.execute("toggle", args("@problems"));
        hub.drain();
        eq(null, host.lastData().get("open"), "the list closes like an item");

        // Batteries replaced (the card asks first) calls Battery Notes.
        hub.execute("toggle", args("binary_sensor.front_door_battery_plus_low"));
        hub.execute("replace", args("binary_sensor.front_door_battery_plus_low"));
        hub.drain();
        hub.drain(); // The answer is handled in a task of its own.
        eq(1, host.calls.size(), "calls Battery Notes");
        eq("set_battery_replaced", host.calls.get(0).get("service"), "Battery Notes action");
        eq(Collections.singletonMap("device_id", "dev_door"), host.calls.get(0).get("service_data"), "for the device");
        check(String.valueOf(host.lastData().get("notice")).contains("Front door"), "says it is done");
        hub.execute("replace", args("binary_sensor.remote_battery_low"));
        hub.drain();
        eq(1, host.calls.size(), "no Battery Notes, nothing to call");
        hub.execute("back", new HashMap<>());

        hub.execute("dismiss", args("sensor.washer_operation_state"));
        hub.drain();
        eq(6, ((List<?>) host.lastData().get("events")).size(), "dismissed");

        // A template error reaches the card and the plugin page.
        Map<String, Object> error = new HashMap<>();
        error.put("type", "event");
        error.put("event", new HashMap<>(Collections.singletonMap("error", "UndefinedError: boom")));
        hub.onEvent("ks.ha.subscription.live-2", error);
        hub.drain();
        check(String.valueOf(host.lastData().get("error")).contains("boom"), "error published");
        check(host.status.contains("boom"), "error on the plugin page");

        // Settings that change discovery discover again.
        settings.put("timers", false);
        hub.configure(settings);
        hub.drain();
        check(host.subscriptions.containsKey("discover-3"), "new discovery on settings change");
        hub.stop();
    }

    static Map<String, Object> args(String arg) {
        return Collections.singletonMap("args", Collections.singletonList(arg));
    }

    static Map<String, Object> result(Object value) {
        Map<String, Object> payload = new HashMap<>();
        payload.put("type", "event");
        payload.put("event", Collections.singletonMap("result", value));
        return payload;
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> find(List<Map<String, Object>> list, String key) {
        for (Map<String, Object> m : list) if (key.equals(m.get("key"))) return m;
        return null;
    }

    static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
        checks++;
    }

    static void eq(Object expected, Object actual, String what) {
        boolean same = expected == null ? actual == null : expected.equals(actual)
            || (expected instanceof Number && actual instanceof Number
                && ((Number) expected).doubleValue() == ((Number) actual).doubleValue());
        if (!same) throw new AssertionError(what + ": expected " + expected + " but was " + actual);
        checks++;
    }

    static void approx(double expected, double actual, String what) {
        if (Math.abs(expected - actual) > 1e-6) throw new AssertionError(what + ": expected " + expected + " but was " + actual);
        checks++;
    }

    static final class FakeHost implements PluginHost {
        final Map<String, Map<String, Object>> subscriptions = new LinkedHashMap<>();
        final List<Map<String, Object>> published = new ArrayList<>();
        final List<Map<String, Object>> calls = new ArrayList<>();
        String status = "";

        Map<String, Object> lastData() { return published.get(published.size() - 1); }

        @Override public synchronized void haSubscribe(String key, Map<String, Object> message, CommandCallback callback) {
            subscriptions.put(key, message);
            callback.onResult(true, null, null);
        }
        @Override public synchronized void haUnsubscribe(String key) { subscriptions.remove(key); }
        @Override public synchronized void haCall(Map<String, Object> message, CommandCallback callback) {
            calls.add(message);
            callback.onResult(true, null, null);
        }
        @Override public synchronized void publishCardData(String key, Map<String, Object> data) {
            if (!"live".equals(key)) throw new AssertionError("data key " + key);
            published.add(data);
        }
        @Override public void status(String message, boolean error) { status = message; }
        @Override public void showWindow(String title, String message, String buttonLabel) { }
        @Override public void hideWindow() { }
        @Override public void log(String message) { System.out.println("log: " + message); }
    }
}
