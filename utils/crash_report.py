"""Fehlerberichte an den Relay-Server senden (Opt-in unter Optionen › „Fehlerberichte senden“).

Ablauf: Der Server (server/crash-relay, ein Cloudflare Worker) prüft das Format, fasst
gleiche Fehler zusammen und legt ein GitHub-Issue mit dem Label ``crash-report`` an.
Eine geplante Claude-Aufgabe liest diese Issues, behebt den Fehler und veröffentlicht
eine neue Version.

Gesendet werden nur strukturierte Logzeilen (``ereignis schlüssel=wert …``), wie sie
utils/diagnostics.py schreibt: Version, System, Fehlerklasse und Codestellen. Keine
Fehlertexte, Spieltexte, Namen oder Dateipfade. Server und App prüfen dasselbe Muster
(``LINE_PATTERN`` steht gleich in server/crash-relay/worker.js); Zeilen mit freiem Text
bleiben lokal.

Einzige Ausnahme: „Problem melden“ (``report_message``). Dort schreibt der Nutzer selbst eine
Beschreibung und tippt auf „Senden“. Der Server legt sie mit dem Label ``user-report`` an;
die automatische Fehlerbehebung bearbeitet sie erst, wenn der Entwickler sie geprüft und mit dem Label
``freigegeben`` versehen hat. Ungeprüfter freier Text kann ihr so keine Anweisungen geben.

Netzwerk nur im Hintergrund-Thread, pyjnius nur im Hauptthread (``gather_meta``).
"""
import json
import os
import re
import secrets
import threading
import urllib.request
from pathlib import Path

# Adresse des Relay-Servers (server/crash-relay/relay.py auf dem Server des Entwicklers). Genau so, mit www
# und https: Eine Weiterleitung machte aus dem POST ein GET. Ein Build kann sie über build_info.txt
# (report_url=…, aus der Repo-Variable CRASH_REPORT_URL) ersetzen; leer hieße: nicht eingerichtet.
REPORT_URL = 'https://www.bollisoft.ch/dnd-fehlerberichte'

LINE_PATTERN = (r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} (INFO|WARNING|ERROR) [a-z][a-z_]{0,39}'
                r'( [a-z][a-z_]{0,29}=[A-Za-z0-9_.:,<>+\-]{0,500})*$')
LINE = re.compile(LINE_PATTERN)
MAX_LINES = 60
LOG_FILES = ('diagnostic.log.3', 'diagnostic.log.2', 'diagnostic.log.1', 'diagnostic.log')
STATE_FILE = 'report_state.json'
SETTING = 'crash_reports_enabled'
FIELDS = {
    'kind': r'^(crash|export|report)$',
    'version': r'^[0-9A-Za-z.+\-]{1,40}$',
    'build': r'^[0-9a-f]{0,40}$',
    'platform': r'^[a-z0-9]{1,16}$',
    'system': r'^[A-Za-z0-9 .()\-]{0,40}$',
    'device': r'^[A-Za-z0-9 .()+\-]{0,48}$',
    'install': r'^[0-9a-f]{16}$',
}
_ALLOWED = {
    'system': re.compile(r'[^A-Za-z0-9 .()\-]'),
    'device': re.compile(r'[^A-Za-z0-9 .()+\-]'),
}
# Beschreibung bei „Problem melden“ (Feld ``text``, nur bei kind=report): freier Text ohne Steuerzeichen
# (außer Zeilenumbruch), ohne unsichtbare Format- und Richtungszeichen und ohne einzelne Surrogate.
# Server und worker.js prüfen dieselbe Liste; Länge in Zeichen (Codepoints), ohne Leerraum am Rand.
TEXT_FORBIDDEN = (r'\x00-\x09\x0b-\x1f\x7f-\x9f\xad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f'
                  r'\ufeff\ufff9-\ufffb\ud800-\udfff')
TEXT = re.compile('[^' + TEXT_FORBIDDEN + ']*')
MIN_TEXT = 5
MAX_TEXT = 1000


def clean(field, value):
    """Wert auf die erlaubten Zeichen und Länge kürzen (wie der Server es verlangt)."""
    value = ' '.join(_ALLOWED[field].sub('', str(value or '')).split())
    return value[:40 if field == 'system' else 48]


def clean_text(text):
    """Beschreibung säubern: Zeilenenden vereinheitlichen, verbotene Zeichen weg, höchstens MAX_TEXT Zeichen."""
    text = str(text or '').replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ')
    text = re.sub('[' + TEXT_FORBIDDEN + ']', '', text)
    text = '\n'.join(line.rstrip() for line in text.split('\n'))
    return re.sub(r'\n{3,}', '\n\n', text).strip()[:MAX_TEXT].strip()


def valid_text(text):
    return (isinstance(text, str) and len(text) <= MAX_TEXT and len(text.strip()) >= MIN_TEXT
            and TEXT.fullmatch(text) is not None)


def report_url(build_info=None):
    if build_info is None:
        from utils import device_info
        build_info = device_info.read_build_info(os.path.join(device_info.app_root(), 'build_info.txt'))
    url = (build_info.get('report_url') or REPORT_URL).strip()
    return url if url.startswith('https://') else ''


def enabled(settings):
    return bool(settings.get(SETTING, False)) and bool(report_url())


def logs_dir():
    from utils.paths import get_user_saves_dir
    return Path(get_user_saves_dir('logs'))


def read_lines(folder):
    """Alle strukturierten Logzeilen, älteste zuerst; alles andere bleibt lokal."""
    lines = []
    for name in LOG_FILES:
        path = Path(folder) / name
        if not path.is_file() or path.is_symlink():
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        lines += [line for line in text.splitlines() if len(line) <= 600 and LINE.match(line)]
    return lines


def pending_lines(lines, since=''):
    """Zeilen seit dem letzten Bericht, nur wenn ein Fehler darunter ist (höchstens MAX_LINES)."""
    new = [line for line in lines if line[:23] > since]
    if not any(' ERROR ' in line for line in new):
        return []
    return new[-MAX_LINES:]


def load_state(folder):
    try:
        state = json.loads((Path(folder) / STATE_FILE).read_text(encoding='utf-8'))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    if not re.match(FIELDS['install'], str(state.get('install', ''))):
        state['install'] = secrets.token_hex(8)
    state.setdefault('last', '')
    return state


def save_state(folder, state):
    path = Path(folder) / STATE_FILE
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state), encoding='utf-8')
    os.replace(tmp, path)


def gather_meta():
    """Version, Build, System und Gerät; im Hauptthread aufrufen (Android: pyjnius)."""
    from utils import device_info
    from kivy.utils import platform
    info = device_info.read_build_info(os.path.join(device_info.app_root(), 'build_info.txt'))
    meta = {'version': device_info.safe(device_info._read_version, ''),
            'build': re.sub(r'[^0-9a-f]', '', info.get('commit', '').lower())[:40],
            'platform': re.sub(r'[^a-z0-9]', '', str(platform).lower())[:16] or 'unknown'}
    if platform == 'android':
        details = device_info._try(device_info.android_details) or {}
        meta['device'] = device_info.join_name(details.get('manufacturer'), details.get('model'))
        meta['system'] = f"Android {details['release']}" if details.get('release') else ''
    else:
        meta['device'] = device_info.safe(lambda: device_info.desktop_model(platform), '')
        meta['system'] = device_info.safe(lambda: device_info.os_text(platform), '')
    meta['device'] = clean('device', meta['device'])
    meta['system'] = clean('system', meta['system'])
    return meta


def build_payload(kind, lines, meta, install, text=None):
    payload = {'kind': kind, 'install': install, 'lines': list(lines)[-MAX_LINES:]}
    for key in ('version', 'build', 'platform', 'system', 'device'):
        payload[key] = meta.get(key, '')
    if text is not None:
        payload['text'] = text
    return payload


def valid_payload(payload):
    """Dieselben Regeln wie der Server: unbekannte Felder oder freier Text werden abgelehnt.

    Nur eine Meldung (kind=report) trägt eine Beschreibung (``text``) und darf ohne Logzeilen kommen."""
    report = payload.get('kind') == 'report'
    if set(payload) != set(FIELDS) | {'lines'} | ({'text'} if report else set()):
        return False
    if not all(isinstance(payload[key], str) and re.match(rule, payload[key]) for key, rule in FIELDS.items()):
        return False
    if report and not valid_text(payload['text']):
        return False
    lines = payload['lines']
    return (isinstance(lines, list) and (0 if report else 1) <= len(lines) <= MAX_LINES
            and all(isinstance(line, str) and len(line) <= 600 and LINE.match(line) for line in lines))


def send(payload, url, timeout=15):
    """POST an den Relay-Server; Antwort ``{"ok": true, "issue": "<url>", "duplicate": bool}``."""
    if not valid_payload(payload):
        raise ValueError('Bericht entspricht nicht dem erlaubten Format.')
    from utils.app_update import _ssl_context
    data = json.dumps(payload).encode('utf-8')
    request = urllib.request.Request(url, data=data, method='POST', headers={
        'Content-Type': 'application/json', 'User-Agent': 'DnD-Lokal-Fehlerbericht'})
    context = _ssl_context() if url.startswith('https:') else None
    with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
        answer = json.loads(response.read(64 * 1024).decode('utf-8') or '{}')
    if not answer.get('ok'):
        raise OSError(answer.get('error') or 'Server hat den Bericht abgelehnt.')
    return answer


def report_pending(meta, url, folder=None, sender=send):
    """Neue Fehler seit dem letzten Bericht senden. Rückgabe: Serverantwort oder None."""
    folder = folder or logs_dir()
    state = load_state(folder)
    lines = pending_lines(read_lines(folder), state['last'])
    if not lines:
        return None
    answer = sender(build_payload('crash', lines, meta, state['install']), url)
    state['last'] = lines[-1][:23]
    save_state(folder, state)
    return answer


def report_now(meta, url, folder=None, sender=send):
    """„Technische Logs exportieren“: die letzten Zeilen sofort senden, auch ohne Fehler."""
    folder = folder or logs_dir()
    state = load_state(folder)
    lines = read_lines(folder)[-MAX_LINES:]
    if not lines:
        return None
    answer = sender(build_payload('export', lines, meta, state['install']), url)
    state['last'] = max(state['last'], lines[-1][:23])
    save_state(folder, state)
    return answer


def report_message(meta, url, text, folder=None, sender=send):
    """„Problem melden“: eine selbst geschriebene Beschreibung mit den letzten Logzeilen senden, auch wenn
    die App keinen Fehler bemerkt hat. Gilt als eigene Zustimmung, braucht also den Schalter nicht.

    Lässt ``last`` unverändert: Fehler in diesen Zeilen meldet der Start weiterhin als crash-report."""
    folder = folder or logs_dir()
    state = load_state(folder)
    answer = sender(build_payload('report', read_lines(folder)[-MAX_LINES:], meta, state['install'],
                                  clean_text(text)), url)
    save_state(folder, state)
    return answer


def run_in_background(job, done=None):
    """``job()`` im Hintergrund; ``done(ergebnis, fehler)`` danach im Hauptthread."""
    def worker():
        result, error = None, None
        try:
            result = job()
        except Exception as exc:
            error = exc
            # Nur als INFO: Ein Sendefehler (offline) ist kein App-Fehler und soll keinen Bericht auslösen.
            from utils.diagnostics import logger
            logger.info('crash_report_failed class=%s', type(exc).__name__)
        if done is not None:
            from kivy.clock import Clock
            Clock.schedule_once(lambda _dt: done(result, error))
    thread = threading.Thread(target=worker, name='crash-report', daemon=True)
    thread.start()
    return thread


def send_pending_on_start(settings):
    """Beim Start: neue Fehler aus der letzten Sitzung melden, wenn eingeschaltet."""
    if not enabled(settings):
        return None
    meta, url = gather_meta(), report_url()
    return run_in_background(lambda: report_pending(meta, url))
