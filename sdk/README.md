# Kiosk Satellite plugin SDK

The interfaces in `src/me/jxl/kiosk/plugins/` are copied unmodified from
[Kiosk Satellite Plugins](https://github.com/jxlarrea/kiosk-satellite-plugins/tree/7cba873fcb942b5c8b6c6095280cab9e852d72b4/sdk/src/me/jxl/kiosk/plugins)
at commit `7cba873`, by Xavier Larrea and Kiosk Satellite contributors, under the
[Apache License 2.0](../LICENSE).

They are a compile-time dependency only. `tools/build.py` compiles against them and leaves them out of the plugin
package; Kiosk Satellite supplies them at runtime. To update them, copy the same directory from a newer commit of
that repository and run `python3 tools/check-sdk.py /path/to/kiosk-satellite`.
