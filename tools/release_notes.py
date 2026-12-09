#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Aivaras Aukselis
"""Prints the section of CHANGELOG.md for one version, for the release notes Kiosk Satellite shows before an update.

Usage: release_notes.py 1.1.0
Sections start with "## v1.1.0" or "## 1.1.0", optionally followed by " - date". A version without a section is an
error, so no release goes out without notes.
"""
import re
import sys
from pathlib import Path


def notes(changelog, version):
    lines = changelog.splitlines()
    heading = re.compile(r'^## v?' + re.escape(version) + r'(\s|$)')
    for i, line in enumerate(lines):
        if heading.match(line):
            body = []
            for rest in lines[i + 1:]:
                if rest.startswith('## '):
                    break
                body.append(rest)
            return '\n'.join(body).strip()
    return None


if __name__ == '__main__':
    version = sys.argv[1]
    text = notes((Path(__file__).resolve().parents[1] / 'CHANGELOG.md').read_text(), version)
    if not text:
        sys.exit(f'CHANGELOG.md has no section for {version}: add "## v{version}" with what changed.')
    print(text)
