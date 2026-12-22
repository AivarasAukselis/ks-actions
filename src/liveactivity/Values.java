// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Aivaras Aukselis
package liveactivity;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Reading the loose values Home Assistant states hold: numbers, ISO times, durations, raw program keys. */
final class Values {
    private Values() {}

    private static final Pattern CLOCK = Pattern.compile("(?:(\\d+) days?, )?(\\d+):(\\d{2})(?::(\\d{2})(?:\\.\\d+)?)?");

    /** A state that says nothing: unknown, unavailable, empty. */
    static boolean blank(Object v) {
        if (v == null) return true;
        String s = v.toString().trim().toLowerCase(Locale.ROOT);
        return s.isEmpty() || s.equals("unknown") || s.equals("unavailable") || s.equals("none") || s.equals("null");
    }

    static String text(Object v) { return blank(v) ? null : v.toString().trim(); }

    static double num(Object v) {
        if (v instanceof Number) return ((Number) v).doubleValue();
        if (blank(v)) return Double.NaN;
        try { return Double.parseDouble(v.toString().trim()); } catch (NumberFormatException e) { return Double.NaN; }
    }

    /** Epoch ms from seconds (as templates give them), ms or ISO text; NaN when it is none of those. */
    static double time(Object v) {
        if (v instanceof Number) {
            double n = ((Number) v).doubleValue();
            return n < 1e11 ? n * 1000 : n;
        }
        return blank(v) ? Double.NaN : iso(v.toString());
    }

    /** ISO 8601 with an offset or Z, with or without fractions. Android 7 has no java.time. */
    static double iso(String text) {
        String s = text.trim().replace(' ', 'T');
        if (!s.matches("\\d{4}-\\d{2}-\\d{2}T.*")) return Double.NaN;
        s = s.replaceAll("(\\d{2}:\\d{2}:\\d{2})\\.\\d+", "$1");
        if (s.endsWith("Z")) s = s.substring(0, s.length() - 1) + "+00:00";
        // Without an offset, such as Zigbee2MQTT's last_seen, the time is local.
        for (String pattern : new String[] {"yyyy-MM-dd'T'HH:mm:ssXXX", "yyyy-MM-dd'T'HH:mmXXX",
                                            "yyyy-MM-dd'T'HH:mm:ss", "yyyy-MM-dd'T'HH:mm"}) {
            try {
                SimpleDateFormat f = new SimpleDateFormat(pattern, Locale.US);
                f.setLenient(false);
                java.text.ParsePosition at = new java.text.ParsePosition(0);
                java.util.Date d = f.parse(s, at);
                if (d != null && at.getIndex() == s.length()) return d.getTime();
            } catch (IllegalArgumentException ignored) {
                // Next pattern.
            }
        }
        return Double.NaN;
    }

    /** Seconds in "H:MM:SS", "MM:SS"-less "H:MM", or "1 day, 2:00:00", as timers and durations show them. */
    static double clockSeconds(Object v) {
        if (blank(v)) return Double.NaN;
        Matcher m = CLOCK.matcher(v.toString().trim());
        if (!m.matches()) return Double.NaN;
        double days = m.group(1) == null ? 0 : Double.parseDouble(m.group(1));
        double h = Double.parseDouble(m.group(2)), min = Double.parseDouble(m.group(3));
        double s = m.group(4) == null ? 0 : Double.parseDouble(m.group(4));
        return days * 86400 + h * 3600 + min * 60 + s;
    }

    /** Seconds in a duration state with its unit; minutes when the unit is missing. */
    static double durationSeconds(Object value, Object unit) {
        double clock = clockSeconds(value);
        if (Double.isFinite(clock)) return clock;
        double n = num(value);
        if (!Double.isFinite(n)) return Double.NaN;
        String u = unit == null ? "" : unit.toString().trim().toLowerCase(Locale.ROOT);
        switch (u) {
            case "s": case "sec": case "second": case "seconds": return n;
            case "h": case "hr": case "hour": case "hours": return n * 3600;
            case "d": case "day": case "days": return n * 86400;
            case "ms": return n / 1000;
            default: return n * 60;
        }
    }

    /**
     * The items of a list written as text, as Python or JSON prints it: "['a', \"b's\"]". A list cut short keeps what
     * is there, its last item ending in "…". Null when the text is not such a list.
     */
    static List<String> listItems(String text) {
        String s = text == null ? "" : text.trim();
        if (!s.startsWith("['") && !s.startsWith("[\"")) return null;
        List<String> out = new ArrayList<>();
        int i = 1;
        while (i < s.length()) {
            char quote = s.charAt(i++);
            if (quote != '\'' && quote != '"') continue;
            StringBuilder item = new StringBuilder();
            boolean closed = false;
            while (i < s.length() && !closed) {
                char c = s.charAt(i++);
                if (c == quote) closed = true;
                else if (c == '\\' && i < s.length()) {
                    char e = s.charAt(i++);
                    item.append(e == 'n' || e == 't' ? ' ' : e);
                } else item.append(c);
            }
            String value = item.toString().trim();
            if (!value.isEmpty()) out.add(closed ? value : value + "…");
        }
        return out;
    }

    /** "laundry_care_washer_program_cotton" stays as Home Assistant translated it; a raw key gets its last part. */
    static String human(Object v) {
        String s = text(v);
        if (s == null) return null;
        if (!s.contains(" ") && s.contains(".")) s = s.substring(s.lastIndexOf('.') + 1);
        if (!s.contains(" ") && s.contains("_")) s = s.replace('_', ' ');
        if (s.isEmpty()) return null;
        return Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }
}
