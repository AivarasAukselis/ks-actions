// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Aivaras Aukselis
package liveactivity;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import me.jxl.kiosk.plugins.KioskPlugin;
import me.jxl.kiosk.plugins.PluginHost;

/**
 * Live Activity: brings the Live activity card for native dashboards. The card's template draws everything; this
 * plugin finds and follows the entities in Home Assistant and publishes what the card shows. The card's rows call
 * the toggle and dismiss commands through ks://plugin/live-activity/... links.
 */
public final class LiveActivityPlugin implements KioskPlugin {
    private Hub hub;

    @Override public void start(PluginHost host, Map<String, Object> settings) {
        hub = new Hub(host, name -> read(host, "templates/" + name));
        hub.start(settings);
    }

    @Override public void configure(Map<String, Object> settings) {
        if (hub != null) hub.configure(settings);
    }

    @Override public void execute(String command, Map<String, Object> arguments) {
        if (hub != null) hub.execute(command, arguments);
    }

    @Override public void onEvent(String event, Map<String, Object> payload) {
        if (hub != null) hub.onEvent(event, payload);
    }

    @Override public void stop() {
        if (hub != null) hub.stop();
        hub = null;
    }

    private static String read(PluginHost host, String name) throws IOException {
        try (InputStream in = host.openAsset(name)) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            return new String(out.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
