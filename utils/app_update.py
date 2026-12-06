"""Prüft GitHub-Releases auf eine neuere App-Version und lädt das Paket herunter.

Ohne Kivy-Import, damit die Logik ohne Bildschirm testbar ist. Die
Installation übernimmt utils/android_install.py (Android) bzw.
utils/self_update.py (Windows-Paket und Quellinstallation).
"""
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

from utils.paths import resource_path

GITHUB_REPO = 'Devilwitha/DnD-Sheet-Book-'
RELEASES_URL = f'https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=20'
USER_AGENT = 'DnD-Lokal-Updater'
MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
CHUNK_SIZE = 64 * 1024

# Release-Datei je Installationsart; None = Quellarchiv des Release-Tags
ASSET_SUFFIXES = {'android': '.apk', 'windows': '-windows.zip', 'source': None}


def update_kind():
    """'android', 'windows' (PyInstaller-Paket), 'source' (aus dem Quellcode) oder None."""
    if os.environ.get('ANDROID_ARGUMENT') or os.environ.get('ANDROID_PRIVATE'):
        return 'android'
    if getattr(sys, 'frozen', False):
        return 'windows' if sys.platform == 'win32' else None
    return 'source'


class UpdateError(Exception):
    """Fehler mit einer Meldung, die direkt angezeigt werden kann."""


class UpdateCancelled(UpdateError):
    pass


def current_version():
    """Erste Zeile von version.txt, z. B. '0.9.1-local.1'."""
    try:
        with open(resource_path('version.txt'), encoding='utf-8') as f:
            return f.readline().strip()
    except OSError:
        return '0'


def parse_version(text):
    """'v0.9.1-local.2' -> (0, 9, 1, 2). Alle Zahlen in ihrer Reihenfolge."""
    numbers = tuple(int(n) for n in re.findall(r'\d+', str(text or '')))
    return numbers or (0,)


def is_newer(candidate, current):
    return parse_version(candidate) > parse_version(current)


def _ssl_context():
    # Android-Python findet die System-Zertifikate nicht: certifi mitliefern.
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _open(url, timeout, accept):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': accept})
    context = _ssl_context() if url.startswith('https:') else None
    return urllib.request.urlopen(request, timeout=timeout, context=context)


def fetch_releases(url=RELEASES_URL, timeout=15):
    try:
        with _open(url, timeout, 'application/vnd.github+json') as response:
            data = json.loads(response.read(2 * 1024 * 1024).decode('utf-8'))
    except urllib.error.HTTPError as e:
        if e.code == 403:
            raise UpdateError('GitHub lehnt zu viele Anfragen ab. Bitte später erneut versuchen.') from e
        raise UpdateError(f'GitHub antwortet mit Fehler {e.code}.') from e
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError('Keine Verbindung zu GitHub. Bitte Internetverbindung prüfen.') from e
    except ValueError as e:
        raise UpdateError('Ungültige Antwort von GitHub.') from e
    if not isinstance(data, list):
        raise UpdateError('Ungültige Antwort von GitHub.')
    return data


def _source_asset(release, tag):
    url = str(release.get('tarball_url') or '')
    if not url.startswith('https://'):
        return None
    return {'name': f'{tag}.tar.gz', 'size': 0, 'browser_download_url': url}


def find_update(releases, current, asset_suffix='.apk'):
    """Neuestes veröffentlichtes Release mit passender Datei, falls neuer als current.

    asset_suffix=None nimmt das Quellarchiv des Tags (für Quellinstallationen).
    """
    best = None
    for release in releases:
        if not isinstance(release, dict) or release.get('draft') or release.get('prerelease'):
            continue
        tag = str(release.get('tag_name') or '')
        if asset_suffix is None:
            asset = _source_asset(release, tag)
        else:
            asset = next((a for a in release.get('assets') or []
                          if isinstance(a, dict)
                          and str(a.get('name', '')).lower().endswith(asset_suffix)
                          and str(a.get('browser_download_url', '')).startswith('https://')), None)
        if not tag or asset is None or not is_newer(tag, current):
            continue
        if best is None or parse_version(tag) > parse_version(best['version']):
            best = {
                'version': tag[1:] if tag[:1] in 'vV' else tag,
                'tag': tag,
                'title': str(release.get('name') or tag),
                'notes': str(release.get('body') or '').strip(),
                'page': str(release.get('html_url') or ''),
                'url': asset['browser_download_url'],
                'file_name': str(asset.get('name')),
                'size': int(asset.get('size') or 0),
            }
    return best


def check_for_update(current=None, asset_suffix='.apk', url=RELEASES_URL):
    """Liefert die Update-Info (dict) oder None, wenn die App aktuell ist."""
    return find_update(fetch_releases(url), current or current_version(), asset_suffix)


def download(url, target_path, expected_size=0, progress=None, cancel_event=None, timeout=30):
    """Lädt url nach target_path. progress(geladen, gesamt) wird je Block aufgerufen."""
    partial = target_path + '.part'
    os.makedirs(os.path.dirname(target_path) or '.', exist_ok=True)
    loaded = 0
    try:
        with _open(url, timeout, 'application/octet-stream') as response, open(partial, 'wb') as out:
            total = int(response.headers.get('Content-Length') or expected_size or 0)
            if total > MAX_DOWNLOAD_BYTES:
                raise UpdateError('Die Update-Datei ist unerwartet groß.')
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise UpdateCancelled('Download abgebrochen.')
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                loaded += len(chunk)
                if loaded > MAX_DOWNLOAD_BYTES:
                    raise UpdateError('Die Update-Datei ist unerwartet groß.')
                out.write(chunk)
                if progress is not None:
                    progress(loaded, total)
        if (expected_size and loaded != expected_size) or (total and loaded != total):
            raise UpdateError('Download unvollständig. Bitte erneut versuchen.')
        os.replace(partial, target_path)
        return target_path
    except UpdateError:
        _remove(partial)
        raise
    except (urllib.error.URLError, OSError) as e:
        _remove(partial)
        raise UpdateError('Download fehlgeschlagen. Bitte Internetverbindung prüfen.') from e


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass
