#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Aivaras Aukselis
# Based on tools/test.py from Kiosk Satellite Plugins (https://github.com/jxlarrea/kiosk-satellite-plugins),
# Apache-2.0. Changed: checks the manifest, regenerates and checks the card template, renders the Home Assistant
# templates with Jinja2 and runs this plugin's tests instead of Hello World's.
"""Test the plugin against the SDK without a device."""
import json
import os
import sys
from pathlib import Path
import subprocess
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from android_sdk import android_platform
from community_plugins import validate_manifest

root = Path(__file__).resolve().parents[1]
java_home = os.environ.get('JAVA_HOME')
def tool(name):
    return str(Path(java_home) / 'bin' / name) if java_home else name

manifest = json.loads((root / 'kiosk-satellite-plugin.json').read_text())
validate_manifest(manifest)

# The card template is generated: the committed JSON must match its source.
card = root / 'assets/cards/live-activity.json'
committed = card.read_text()
subprocess.run([sys.executable, str(root / 'tools/card_template.py')], check=True)
if card.read_text() != committed:
    raise SystemExit('assets/cards/live-activity.json was out of date with tools/card_template.py; it is now regenerated')
# Features Kiosk Satellite 2026.12.10 added must not reach a kiosk that is older: minAppVersion has to say so.
from card_template import NEWER_FEATURES
def release(v):
    return tuple(int(x) for x in v.split('.'))
newer = [f for f in NEWER_FEATURES if f in committed]
for c in manifest['dashboard']['cards']:
    if c.get('size', {}).get('rows') == 'auto':
        newer.append('rows: auto')
if newer and release(manifest['minAppVersion']) < (2026, 12, 10):
    raise SystemExit(f'{newer} need minAppVersion 2026.12.10 or later')

# Renders both Home Assistant templates and refreshes tests/fixtures/live.json for the Java tests.
subprocess.run([sys.executable, str(root / 'tools/test_templates.py')], check=True, cwd=root)

sdk_root = Path(os.environ.get('ANDROID_HOME', os.environ.get('ANDROID_SDK_ROOT', str(Path.home() / 'android-sdk'))))
try:
    platform = str(android_platform(sdk_root))
except ValueError as error:
    raise SystemExit(str(error)) from error
sources = [*sorted((root / 'sdk/src').rglob('*.java')), *sorted((root / 'src').rglob('*.java')), *sorted((root / 'tests').rglob('*.java'))]
with tempfile.TemporaryDirectory(prefix='live-activity-test-') as directory:
    subprocess.run([tool('javac'), '--release', '8', '-nowarn', '-cp', platform, '-d', directory, *map(str, sources)], check=True)
    subprocess.run([tool('java'), '-ea', '-cp', os.pathsep.join([directory, platform]), 'liveactivity.LiveActivityTest'], check=True, cwd=root)

subprocess.run([sys.executable, str(root / 'tools/test_android_sdk.py')], check=True)
subprocess.run([sys.executable, str(root / 'tools/test_plugin_manifest.py')], check=True)
subprocess.run([sys.executable, str(root / 'tools/test_plugin_assets.py')], check=True)
