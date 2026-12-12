"""Schreibt build_info.txt mit Angaben zum CI-Build (Lauf, Branch, Commit, Zeit).

Die App zeigt sie unter „Gerät und System“ (utils/device_info.py), damit klar ist,
aus welchem Stand eine APK oder ein Windows-Paket stammt. Lokal fehlt die Datei;
dann zeigt die App den Git-Stand des Quellcodes.

Aufruf (in der CI vor dem Bauen): python scripts/write_build_info.py <art>
<art> ist z. B. release, debug oder windows.
"""
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Adresse des Relay-Servers für Fehlerberichte (Repo-Variable CRASH_REPORT_URL, siehe server/crash-relay)
URL = re.compile(r'^https://[A-Za-z0-9.\-]+(/[A-Za-z0-9._\-/]*)?$')


def build_lines(env, kind, now):
    values = {
        'run': env.get('GITHUB_RUN_NUMBER', ''),
        'branch': env.get('GITHUB_HEAD_REF') or env.get('GITHUB_REF_NAME', ''),
        'commit': env.get('GITHUB_SHA', ''),
        'kind': kind,
        'date': now.strftime('%d.%m.%Y %H:%M UTC'),
        'report_url': report_url(env.get('CRASH_REPORT_URL', '')),
    }
    return [f'{key}={value}' for key, value in values.items() if value]


def report_url(value):
    value = (value or '').strip()
    return value if URL.match(value) else ''


def main(argv):
    kind = argv[1] if len(argv) > 1 else ''
    lines = build_lines(os.environ, kind, datetime.now(timezone.utc))
    path = os.path.join(ROOT, 'build_info.txt')
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('\n'.join(lines) + '\n')
    print('build_info.txt:', ', '.join(lines))


if __name__ == '__main__':
    main(sys.argv)
