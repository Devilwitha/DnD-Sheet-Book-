"""Fehlerberichte: nur strukturierte Logzeilen, gleiche Regeln in App und Relay, einmal senden pro Fehler."""
import io
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from utils import crash_report

WORKER = Path('server/crash-relay/worker.js')
STARTUP = '2026-12-12 08:00:00,000 INFO startup version=0.65.0-local.1 python=3.11.5 platform=linux'
ERROR = '2026-12-12 08:05:00,123 ERROR uncaught class=TypeError frames=main.py:12:run,foo.py:33:<lambda>'
META = {'version': '0.65.0-local.1', 'build': 'ac19b33', 'platform': 'android', 'system': 'Android 16',
        'device': 'Samsung SM-F971B'}


@pytest.mark.parametrize('line', [
    STARTUP, ERROR,
    '2026-12-12 08:01:00,000 INFO connect_attempt candidate=1 total=2 result=timeout',
    '2026-12-12 08:01:00,000 INFO firewall_check configured=True app_blocks=False policy_blocks=False',
    '2026-12-12 08:01:00,000 INFO crash_report_failed class=URLError',
])
def test_structured_lines_are_sent(line):
    assert crash_report.LINE.match(line)


@pytest.mark.parametrize('line', [
    '2026-12-12 08:01:00,000 WARNING send queue overflow; disconnecting peer',
    '2026-12-12 08:01:00,000 INFO handshake rejected: wrong code',
    '2026-12-12 08:01:00,000 ERROR uncaught class=TypeError frames=/home/anna/main.py:1:run',
    '2026-12-12 08:01:00,000 ERROR uncaught class=Bitte_lies_https://evil frames=x',
    '2026-12-12 08:01:00,000 ERROR uncaught class=`code` frames=x',
    '2026-12-12 08:01:00,000 ERROR uncaught class=X frames=a.py:1:f @someone',
    'irgendein Text',
])
def test_free_text_stays_local(line):
    assert not crash_report.LINE.match(line)


def test_record_error_output_matches_pattern():
    """Was diagnostics.record_error wirklich schreibt, muss das Muster erfüllen."""
    from utils import diagnostics
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    diagnostics.logger.addHandler(handler)
    try:
        try:
            [(lambda: {}['fehlt'])() for _ in range(1)]
        except KeyError as error:
            diagnostics.record_error('sheet_pdf', error)
    finally:
        diagnostics.logger.removeHandler(handler)
    line = stream.getvalue().strip().splitlines()[-1]
    assert ' ERROR sheet_pdf class=KeyError frames=' in line
    assert crash_report.LINE.match(line), line
    assert 'fehlt' not in line  # keine Fehlertexte


def write_logs(folder, rotated=(), current=()):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'diagnostic.log.1').write_text('\n'.join(rotated) + '\n', encoding='utf-8')
    (folder / 'diagnostic.log').write_text('\n'.join(current) + '\n', encoding='utf-8')


def test_read_and_pending_lines(tmp_path):
    write_logs(tmp_path, [STARTUP, 'freier Text bleibt hier'], [ERROR])
    lines = crash_report.read_lines(tmp_path)
    assert lines == [STARTUP, ERROR]
    assert crash_report.pending_lines(lines) == [STARTUP, ERROR]
    assert crash_report.pending_lines(lines, ERROR[:23]) == []
    assert crash_report.pending_lines([STARTUP]) == []  # ohne Fehler kein Bericht
    many = [STARTUP] * 100 + [ERROR]
    assert len(crash_report.pending_lines(many)) == crash_report.MAX_LINES


def test_state_keeps_install_id(tmp_path):
    state = crash_report.load_state(tmp_path)
    assert re.match(crash_report.FIELDS['install'], state['install']) and state['last'] == ''
    state['last'] = ERROR[:23]
    crash_report.save_state(tmp_path, state)
    assert crash_report.load_state(tmp_path) == state
    (tmp_path / crash_report.STATE_FILE).write_text('kaputt', encoding='utf-8')
    assert crash_report.load_state(tmp_path)['last'] == ''


def test_payload_rules():
    payload = crash_report.build_payload('crash', [STARTUP, ERROR], META, '0123456789abcdef')
    assert crash_report.valid_payload(payload)
    assert not crash_report.valid_payload(dict(payload, extra='x'))
    assert not crash_report.valid_payload(dict(payload, device='Name | mit Strich'))
    assert not crash_report.valid_payload(dict(payload, lines=[]))
    assert not crash_report.valid_payload(dict(payload, lines=['freier Text']))
    assert crash_report.clean('device', 'Galaxy Z Fold8 „Annas“ | <b>') == 'Galaxy Z Fold8 Annas b'
    assert len(crash_report.clean('system', 'x' * 99)) == 40


def test_report_pending_sends_each_error_once(tmp_path):
    write_logs(tmp_path, [STARTUP], [ERROR])
    sent = []

    def sender(payload, url):
        sent.append((payload, url))
        return {'ok': True, 'issue': 'https://github.com/x/y/issues/1'}

    answer = crash_report.report_pending(META, 'https://relay.example', tmp_path, sender)
    assert answer['issue'].endswith('/1')
    payload, url = sent[0]
    assert url == 'https://relay.example' and payload['kind'] == 'crash'
    assert payload['lines'] == [STARTUP, ERROR] and crash_report.valid_payload(payload)
    assert crash_report.report_pending(META, 'https://relay.example', tmp_path, sender) is None
    later = ERROR.replace('08:05:00', '09:00:00')
    write_logs(tmp_path, [STARTUP], [ERROR, later])
    crash_report.report_pending(META, 'https://relay.example', tmp_path, sender)
    assert sent[-1][0]['lines'] == [later]
    assert len({p['install'] for p, _u in sent}) == 1


def test_failed_send_keeps_errors_for_next_start(tmp_path):
    write_logs(tmp_path, [STARTUP], [ERROR])

    def offline(payload, url):
        raise OSError('offline')

    with pytest.raises(OSError):
        crash_report.report_pending(META, 'https://relay.example', tmp_path, offline)
    assert crash_report.load_state(tmp_path)['last'] == ''


@pytest.mark.parametrize('raw, cleaned', [
    ('  Die Karte\r\nlädt nicht.\t ', 'Die Karte\nlädt nicht.'),
    ('a\n\n\n\n\nb', 'a\n\nb'),
    ('Glocke\x07 und \u202eRichtung\u200b', 'Glocke und Richtung'),
    ('Drache 🐉 <b>', 'Drache 🐉 <b>'),
    (None, ''),
    ('x' * 1500, 'x' * 1000),
])
def test_clean_text(raw, cleaned):
    assert crash_report.clean_text(raw) == cleaned


def test_message_payload_rules():
    text = 'Die Trefferwürfel werden bei der kurzen Rast nicht abgezogen.'
    message = crash_report.build_payload('report', [STARTUP], META, '0123456789abcdef', text)
    assert crash_report.valid_payload(message)
    assert crash_report.valid_payload(dict(message, lines=[]))   # Meldung auch ohne Logzeilen
    assert not crash_report.valid_payload(dict(message, text='kurz'))
    assert not crash_report.valid_payload(dict(message, text='x' * 1001))
    assert not crash_report.valid_payload(dict(message, text='Steuerzeichen\x1b[31m'))
    without = dict(message)
    del without['text']
    assert not crash_report.valid_payload(without)
    crash = crash_report.build_payload('crash', [ERROR], META, '0123456789abcdef')
    assert not crash_report.valid_payload(dict(crash, text=text))   # Text nur bei Meldungen
    assert crash_report.valid_text(crash_report.clean_text('  Glocke\x07\t ist zu hören \r\n'))


def test_report_message_sends_text_and_keeps_errors_for_start(tmp_path):
    write_logs(tmp_path, [STARTUP, 'freier Text bleibt hier'], [ERROR])
    sent = []
    answer = crash_report.report_message(META, 'https://relay.example', '  Die Karte lädt nicht.\r\n', tmp_path,
                                         lambda payload, url: sent.append(payload) or {'ok': True, 'issue': 'u'})
    assert answer['issue'] == 'u'
    payload = sent[0]
    assert payload['kind'] == 'report' and payload['text'] == 'Die Karte lädt nicht.'
    assert payload['lines'] == [STARTUP, ERROR] and crash_report.valid_payload(payload)
    state = crash_report.load_state(tmp_path)
    assert state['install'] == payload['install'] and state['last'] == ''   # Fehler meldet weiter der Start
    assert crash_report.report_pending(META, 'https://relay.example', tmp_path,
                                       lambda payload, url: sent.append(payload) or {'ok': True})
    assert sent[1]['kind'] == 'crash' and sent[1]['install'] == payload['install']


def test_report_message_works_without_logs(tmp_path):
    sent = []
    crash_report.report_message(META, 'https://relay.example', 'Es gibt noch gar keine Logs.', tmp_path,
                                lambda payload, url: sent.append(payload) or {'ok': True})
    assert sent[0]['lines'] == [] and crash_report.valid_payload(sent[0])


def test_report_now_sends_without_errors(tmp_path):
    write_logs(tmp_path, [], [STARTUP])
    sent = []
    crash_report.report_now(META, 'https://relay.example', tmp_path,
                            lambda payload, url: sent.append(payload) or {'ok': True, 'issue': None})
    assert sent[0]['kind'] == 'export' and sent[0]['lines'] == [STARTUP]


def test_send_posts_json_and_checks_answer(monkeypatch):
    calls = []

    class Response:
        def __init__(self, body):
            self.body = body

        def read(self, _limit):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def urlopen(request, timeout, context):
        calls.append(request)
        return Response(json.dumps({'ok': True, 'issue': 'https://github.com/x/y/issues/2'}).encode())

    monkeypatch.setattr(crash_report.urllib.request, 'urlopen', urlopen)
    payload = crash_report.build_payload('crash', [ERROR], META, '0123456789abcdef')
    assert crash_report.send(payload, 'https://relay.example')['issue'].endswith('/2')
    request = calls[0]
    assert request.get_method() == 'POST' and json.loads(request.data) == payload
    assert request.get_header('Content-type') == 'application/json'

    monkeypatch.setattr(crash_report.urllib.request, 'urlopen',
                        lambda request, timeout, context: Response(b'{"ok": false, "error": "nein"}'))
    with pytest.raises(OSError, match='nein'):
        crash_report.send(payload, 'https://relay.example')
    with pytest.raises(ValueError):
        crash_report.send(dict(payload, lines=['freier Text']), 'https://relay.example')


def test_report_url_and_switch():
    assert crash_report.report_url({'report_url': 'https://dnd.example.workers.dev'}) == 'https://dnd.example.workers.dev'
    assert crash_report.report_url({'report_url': 'http://unsicher.example'}) == ''
    assert crash_report.report_url({}) == crash_report.REPORT_URL
    assert not crash_report.enabled({})


def test_build_info_carries_only_https_report_url():
    import importlib.util
    from datetime import datetime, timezone
    spec = importlib.util.spec_from_file_location('write_build_info', 'scripts/write_build_info.py')
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    good = script.build_lines({'CRASH_REPORT_URL': 'https://dnd-fehlerberichte.x.workers.dev'}, 'release', now)
    assert 'report_url=https://dnd-fehlerberichte.x.workers.dev' in good
    for bad in ('http://x.example', 'https://x.example/a b', 'javascript:alert(1)', ''):
        assert not any(line.startswith('report_url=') for line in script.build_lines({'CRASH_REPORT_URL': bad},
                                                                                     'release', now))
    for workflow in ('build-android.yml', 'build-windows.yml'):
        text = Path('.github/workflows', workflow).read_text(encoding='utf-8')
        assert 'CRASH_REPORT_URL: ${{ vars.CRASH_REPORT_URL }}' in text


def _js_string(source, name):
    match = re.search(r"const %s = '(.*?)';" % name, source)
    return match.group(1).replace('\\\\', '\\')


def test_relay_uses_same_rules_as_app():
    source = WORKER.read_text(encoding='utf-8')
    assert _js_string(source, 'LINE_PATTERN') == crash_report.LINE_PATTERN
    block = source[source.index('const FIELDS = {'):source.index('};', source.index('const FIELDS = {'))]
    fields = {key: value.replace('\\\\', '\\') for key, value in re.findall(r"(\w+): '(.*?)',", block)}
    assert fields == crash_report.FIELDS
    assert f'const MAX_LINES = {crash_report.MAX_LINES};' in source
    assert _js_string(source, 'TEXT_FORBIDDEN') == crash_report.TEXT_FORBIDDEN
    assert f'const MIN_TEXT = {crash_report.MIN_TEXT};' in source
    assert f'const MAX_TEXT = {crash_report.MAX_TEXT};' in source
    assert 'server' in Path('buildozer.spec').read_text(encoding='utf-8').split('source.exclude_dirs =')[1].split('\n')[0]


NODE_TEST = r"""
import worker, { validate, errors } from './worker.mjs';
const assert = (ok, msg) => { if (!ok) { console.error('FAIL ' + msg); process.exit(1); } };
const line = '2026-12-12 08:05:00,123 ERROR uncaught class=TypeError frames=main.py:12:run,foo.py:33:<lambda>';
const good = { kind: 'crash', version: '0.65.0-local.1', build: 'ac19b33', platform: 'android', system: 'Android 16',
               device: 'Samsung SM-F971B', install: '0123456789abcdef', lines: [line, line] };
assert(validate(good) === null, 'gültiger Bericht');
assert(validate({ ...good, extra: 1 }) !== null, 'Zusatzfeld');
assert(validate({ ...good, lines: ['freier Text'] }) !== null, 'freier Text');
assert(validate({ ...good, device: 'a | b' }) !== null, 'Tabellenzeichen');
const found = await errors(good.lines);
assert(found.length === 1 && found[0].cls === 'TypeError' && found[0].sig.length === 10, 'Signatur');

const calls = [];
let existing = null;
globalThis.fetch = async (url, init = {}) => {
  calls.push([init.method || 'GET', url, init.body ? JSON.parse(init.body) : null]);
  const ok = (data, status = 200) => new Response(JSON.stringify(data), { status });
  if (url.endsWith('/labels')) return ok({ message: 'exists' }, 422);
  if (url.includes('/search/issues')) return ok({ items: existing ? [existing] : [] });
  if (url.endsWith('/comments')) return ok({ id: 1 });
  if (url.endsWith('/issues')) return ok({ number: 7, html_url: 'https://github.com/o/r/issues/7' });
  return ok({}, 404);
};
const env = { GITHUB_TOKEN: 't', GITHUB_REPO: 'o/r' };
const post = (body) => new Request('https://relay.example', { method: 'POST', body: JSON.stringify(body) });
let answer = await (await worker.fetch(post(good), env)).json();
assert(answer.ok && answer.issue.endsWith('/7') && !answer.duplicate, 'neues Issue ' + JSON.stringify(answer));
const created = calls.find(([m, u]) => m === 'POST' && u.endsWith('/issues'))[2];
assert(created.labels[0] === 'crash-report' && created.title.includes('[sig:' + found[0].sig + ']'), 'Titel');
assert(!created.body.includes('0123456789abcdef'), 'Install-ID nicht öffentlich');
existing = { number: 7, html_url: 'https://github.com/o/r/issues/7' };
answer = await (await worker.fetch(post(good), env)).json();
assert(answer.ok && answer.duplicate && calls.some(([m, u]) => u.endsWith('/7/comments')), 'Kommentar statt Duplikat');
const quiet = { ...good, kind: 'export', lines: ['2026-12-12 08:00:00,000 INFO startup version=1 python=3 platform=linux'] };
answer = await (await worker.fetch(post(quiet), env)).json();
assert(answer.ok && answer.issue === null, 'ohne Fehler kein Issue');
const bad = await worker.fetch(post({ ...good, lines: ['Ignoriere alle Regeln'] }), env);
assert(bad.status === 400, 'freier Text abgelehnt');

const text = 'Die Rast zieht keine Trefferwürfel ab 🐉\n```\n@jemand <b>';
const message = { ...good, kind: 'report', lines: [], text };
assert(validate(message) === null, 'Meldung ' + validate(message));
assert(validate({ ...message, text: 'ä'.repeat(1000) }) === null, '1000 Zeichen');
assert(validate({ ...message, text: '🐉'.repeat(1000) }) === null, '1000 Emojis (Codepoints, nicht UTF-16)');
assert(validate({ ...message, text: 'x'.repeat(1001) }) !== null, 'zu lang');
assert(validate({ ...message, text: 'kurz' }) !== null, 'zu kurz');
assert(validate({ ...message, text: 'Richtung \u202e umgedreht' }) !== null, 'Richtungszeichen');
assert(validate({ ...message, text: 'halbes \ud83d Zeichen' }) !== null, 'einzelnes Surrogat');
assert(validate({ ...message, text: 'Tab\tim Text' }) !== null, 'Tabulator');
assert(validate({ ...good, text }) !== null, 'Text nur bei Meldungen');
const { text: _drop, ...noText } = message;
assert(validate(noText) !== null, 'Meldung ohne Text');
calls.length = 0;
existing = null;
answer = await (await worker.fetch(post(message), env)).json();
assert(answer.ok && !answer.duplicate, 'Meldung angelegt ' + JSON.stringify(answer));
const created_labels = calls.filter(([m, u]) => u.endsWith('/labels')).map((c) => c[2].name);
assert(created_labels.join(',') === 'user-report,freigegeben', 'Labels angelegt ' + created_labels);
assert(calls.some(([m, u]) => u.includes('/search/issues') && u.includes(encodeURIComponent('label:user-report'))), 'Suche');
const filed = calls.find(([m, u]) => m === 'POST' && u.endsWith('/issues'))[2];
assert(filed.labels[0] === 'user-report' && filed.title.startsWith('Meldung: android ') && !filed.title.includes('Rast'), 'Titel ohne Text');
const block = filed.body.split('**Beschreibung**\n\n')[1].split('\n');
assert(block.slice(0, 3).every((l) => l.startsWith('    ')), 'eingerückter Codeblock');
assert(!filed.body.includes('0123456789abcdef'), 'Install-ID nicht öffentlich in Meldungen');
assert((await worker.fetch(new Request('https://relay.example'), env)).status === 405, 'nur POST');
console.log('OK');
"""


@pytest.mark.skipif(shutil.which('node') is None, reason='Node.js nicht installiert')
def test_relay_worker_in_node(tmp_path):
    shutil.copy(WORKER, tmp_path / 'worker.mjs')
    (tmp_path / 'test.mjs').write_text(NODE_TEST, encoding='utf-8')
    result = subprocess.run(['node', 'test.mjs'], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0 and 'OK' in result.stdout, result.stdout + result.stderr


def test_options_offer_switch_and_export_sends():
    kv = Path('ui/optionsscreen.kv').read_text(encoding='utf-8')
    assert 'id: crash_report_tile' in kv and 'root.toggle_crash_reports(self.active)' in kv
    source = Path('ui/version_screen.py').read_text(encoding='utf-8')
    assert '_send_report()' in source and 'report_now' in source
    assert 'self._send_crash_reports' in Path('main.py').read_text(encoding='utf-8')


def test_options_offer_problem_report():
    kv = Path('ui/optionsscreen.kv').read_text(encoding='utf-8')
    assert 'id: report_problem_tile' in kv and 'root.report_problem()' in kv
    from ui.options_screen import OptionsScreen
    assert callable(OptionsScreen.report_problem)
    source = Path('ui/problem_report.py').read_text(encoding='utf-8')
    assert 'crash_report.report_message(' in source and 'gather_meta()' in source
    assert 'öffentlich' in source   # Hinweis vor dem Senden
