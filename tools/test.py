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
# Layout rules the card's blocks need on the kiosk.
def walk(block, path, visit):
    if isinstance(block, dict):
        visit(block, path)
        for k, v in block.items():
            walk(v, f'{path}.{k}', visit)
    elif isinstance(block, list):
        for i, v in enumerate(block):
            walk(v, f'{path}[{i}]', visit)

def unwrap(b):
    while isinstance(b, dict) and b.get('type') == 'box' and 'child' in b and 'width' not in b:
        b = b['child']
    return b

layout = []
def check_layout(b, path):
    kids = [c for c in b.get('children', []) if isinstance(c, dict)] if b.get('type') in ('row', 'column') else []
    # Rows and columns put their gap even around a hidden child: such gaps leave empty space on the card.
    if b.get('gap') and any('visible' in c for c in kids):
        layout.append(f'{path}: a gap around a child that can hide')
    if b.get('type') == 'repeat' and b.get('gap') and 'index <' in json.dumps(b.get('template')):
        layout.append(f'{path}: a repeat gap around items that can hide')
    # A column that stretches, beside a flex child in a row, gets an unbounded width and fails to draw.
    if b.get('type') == 'row':
        for i, c in enumerate(kids):
            inner = unwrap(c)
            if not c.get('flex') and inner.get('type') == 'column' and inner.get('align') == 'stretch':
                layout.append(f'{path}.children[{i}]: a stretching column in a row')
walk(json.loads(committed), 'card', check_layout)
if layout:
    raise SystemExit('Card layout:\n  ' + '\n  '.join(layout))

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
