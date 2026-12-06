"""Update-Prüfung und Download für das Android-Selbst-Update (ohne Internet)."""
import http.server
import json
import threading

import pytest

from utils import app_update
from utils import android_install


def release(tag, apk=True, draft=False, prerelease=False, url=None, size=10):
    assets = []
    if apk:
        assets.append({'name': f'DnD-Lokal-{tag[1:]}.apk', 'size': size,
                       'browser_download_url': url or f'https://example.invalid/{tag}.apk'})
    assets.append({'name': 'notes.txt', 'size': 1, 'browser_download_url': 'https://example.invalid/n'})
    return {'tag_name': tag, 'name': f'DnD Lokal {tag}', 'body': f'Neu in {tag}',
            'html_url': f'https://example.invalid/releases/{tag}',
            'draft': draft, 'prerelease': prerelease, 'assets': assets}


def test_parse_version_and_compare():
    assert app_update.parse_version('v0.9.1-local.2') == (0, 9, 1, 2)
    assert app_update.parse_version('') == (0,)
    assert app_update.is_newer('v0.9.1-local.1', '0.9.0-local.1')
    assert app_update.is_newer('0.9.0-local.2', '0.9.0-local.1')
    assert app_update.is_newer('0.10.0', '0.9.9-local.9')
    assert not app_update.is_newer('v0.9.0-local.1', '0.9.0-local.1')
    assert not app_update.is_newer('0.8.4-local.1', '0.9.0-local.1')


def test_find_update_picks_highest_published_release_with_apk():
    releases = [
        release('v0.9.3-local.1', draft=True),
        release('v0.9.4-local.1', prerelease=True),
        release('v0.9.5-local.1', apk=False),
        release('v0.9.1-local.1'),
        release('v0.9.2-local.1', size=1234),
        release('v0.8.0-local.1'),
        'kein Release',
    ]
    info = app_update.find_update(releases, '0.9.0-local.1')
    assert info['version'] == '0.9.2-local.1'
    assert info['tag'] == 'v0.9.2-local.1'
    assert info['size'] == 1234
    assert info['url'].endswith('v0.9.2-local.1.apk')
    assert info['notes'] == 'Neu in v0.9.2-local.1'
    assert info['page'].endswith('/v0.9.2-local.1')


def test_find_update_none_when_current_or_insecure():
    assert app_update.find_update([release('v0.9.0-local.1')], '0.9.0-local.1') is None
    insecure = release('v1.0.0', url='http://example.invalid/app.apk')
    assert app_update.find_update([insecure], '0.9.0') is None
    assert app_update.find_update([], '0.9.0') is None


def test_current_version_reads_first_line(tmp_path, monkeypatch):
    (tmp_path / 'version.txt').write_text('0.9.1-local.1\nweitere Zeile\n', encoding='utf-8')
    monkeypatch.setattr(app_update, 'resource_path', lambda name: str(tmp_path / name))
    assert app_update.current_version() == '0.9.1-local.1'
    monkeypatch.setattr(app_update, 'resource_path', lambda name: str(tmp_path / 'fehlt.txt'))
    assert app_update.current_version() == '0'


class _Handler(http.server.BaseHTTPRequestHandler):
    routes = {}

    def do_GET(self):
        status, body, headers = self.routes.get(self.path, (404, b'', {}))
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        if 'Content-Length' not in headers:
            self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    _Handler.routes = {}
    yield f'http://127.0.0.1:{httpd.server_address[1]}', _Handler.routes
    httpd.shutdown()
    httpd.server_close()


def test_find_update_per_platform():
    with_windows = release('v0.9.3-local.1')
    with_windows['assets'].append({'name': 'DnD-Lokal-0.9.3-local.1-windows.zip', 'size': 5,
                                   'browser_download_url': 'https://example.invalid/w.zip'})
    with_windows['tarball_url'] = 'https://api.github.invalid/tarball/v0.9.3-local.1'
    only_apk = release('v0.9.4-local.1')
    releases = [with_windows, only_apk]

    windows = app_update.find_update(releases, '0.9.1-local.1', app_update.ASSET_SUFFIXES['windows'])
    assert windows['version'] == '0.9.3-local.1'
    assert windows['url'] == 'https://example.invalid/w.zip'

    android = app_update.find_update(releases, '0.9.1-local.1', app_update.ASSET_SUFFIXES['android'])
    assert android['version'] == '0.9.4-local.1'

    source = app_update.find_update(releases, '0.9.1-local.1', app_update.ASSET_SUFFIXES['source'])
    assert source['tag'] == 'v0.9.3-local.1'
    assert source['url'] == 'https://api.github.invalid/tarball/v0.9.3-local.1'


def test_check_for_update_over_http(server):
    base, routes = server
    routes['/releases'] = (200, json.dumps([release('v0.9.2-local.1')]).encode(), {})
    info = app_update.check_for_update('0.9.1-local.1', url=base + '/releases')
    assert info['version'] == '0.9.2-local.1'
    assert app_update.check_for_update('0.9.2-local.1', url=base + '/releases') is None


@pytest.mark.parametrize('status, body, text', [
    (403, b'{}', 'zu viele Anfragen'),
    (500, b'{}', 'Fehler 500'),
    (200, b'kein json', 'Ungültige Antwort'),
    (200, b'{"message": "x"}', 'Ungültige Antwort'),
])
def test_fetch_releases_errors_are_readable(server, status, body, text):
    base, routes = server
    routes['/releases'] = (status, body, {})
    with pytest.raises(app_update.UpdateError, match=text):
        app_update.fetch_releases(base + '/releases')


def test_fetch_releases_without_connection():
    with pytest.raises(app_update.UpdateError, match='Keine Verbindung'):
        app_update.fetch_releases('http://127.0.0.1:9/releases', timeout=2)


def test_download_writes_file_and_reports_progress(server, tmp_path):
    base, routes = server
    payload = bytes(range(256)) * 1000
    routes['/app.apk'] = (200, payload, {})
    calls = []
    target = str(tmp_path / 'sub' / 'update.apk')
    app_update.download(base + '/app.apk', target, len(payload), progress=lambda a, b: calls.append((a, b)))
    with open(target, 'rb') as f:
        assert f.read() == payload
    assert calls[-1] == (len(payload), len(payload))
    assert not (tmp_path / 'sub' / 'update.apk.part').exists()


def test_download_rejects_wrong_size(server, tmp_path):
    base, routes = server
    routes['/app.apk'] = (200, b'x' * 100, {})
    target = str(tmp_path / 'update.apk')
    with pytest.raises(app_update.UpdateError, match='unvollständig'):
        app_update.download(base + '/app.apk', target, expected_size=999)
    assert not (tmp_path / 'update.apk').exists()
    assert not (tmp_path / 'update.apk.part').exists()


def test_download_can_be_cancelled(server, tmp_path):
    base, routes = server
    routes['/app.apk'] = (200, b'x' * (app_update.CHUNK_SIZE * 4), {})
    cancel = threading.Event()
    cancel.set()
    target = str(tmp_path / 'update.apk')
    with pytest.raises(app_update.UpdateCancelled):
        app_update.download(base + '/app.apk', target, cancel_event=cancel)
    assert not (tmp_path / 'update.apk.part').exists()


def test_download_missing_file(server, tmp_path):
    base, _routes = server
    with pytest.raises(app_update.UpdateError, match='Download fehlgeschlagen'):
        app_update.download(base + '/fehlt.apk', str(tmp_path / 'update.apk'))


def test_install_failure_texts():
    assert 'abgebrochen' in android_install.failure_text(android_install.STATUS_FAILURE_ABORTED)
    assert 'signiert' in android_install.failure_text(android_install.STATUS_FAILURE_CONFLICT)
    assert 'Speicher' in android_install.failure_text(android_install.STATUS_FAILURE_STORAGE)
    assert android_install.failure_text(1, 'Grund') == 'Installation fehlgeschlagen.\nGrund'
