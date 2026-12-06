"""Selbst-Update für Windows-Paket und Quellinstallation (ohne Netz, ohne Kivy)."""
import io
import shutil
import subprocess
import sys
import tarfile
import zipfile

import pytest

from utils import app_update, self_update
from utils.app_update import UpdateError


def make_tarball(path, files, root='Devilwitha-DnD-Sheet-Book-abc123'):
    with tarfile.open(path, 'w:gz') as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f'{root}/{name}' if root else name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


def test_extract_source_archive_replaces_files_and_skips_protected(tmp_path):
    app = tmp_path / 'app'
    (app / '.venv').mkdir(parents=True)
    (app / '.venv' / 'keep').write_text('venv')
    (app / 'main.py').write_text('alt')
    (app / 'eigene.txt').write_text('bleibt')
    archive = make_tarball(tmp_path / 'u.tar.gz', {
        'main.py': b'neu',
        'utils/neu.py': b'x = 1',
        '.venv/keep': b'ueberschrieben?',
        '.git/config': b'nein',
    })
    assert self_update.extract_source_archive(archive, app) == 2
    assert (app / 'main.py').read_text() == 'neu'
    assert (app / 'utils' / 'neu.py').read_text() == 'x = 1'
    assert (app / '.venv' / 'keep').read_text() == 'venv'
    assert not (app / '.git').exists()
    assert (app / 'eigene.txt').read_text() == 'bleibt'


def test_extract_source_archive_rejects_escaping_paths(tmp_path):
    app = tmp_path / 'app'
    app.mkdir()
    archive = tmp_path / 'boese.tar.gz'
    with tarfile.open(archive, 'w:gz') as tar:
        for name in ('root/../../aussen.txt', '/abs/datei.txt'):
            info = tarfile.TarInfo(name)
            info.size = 1
            tar.addfile(info, io.BytesIO(b'x'))
        link = tarfile.TarInfo('root/link')
        link.type = tarfile.SYMTYPE
        link.linkname = '/etc/passwd'
        tar.addfile(link)
    with pytest.raises(UpdateError):
        self_update.extract_source_archive(archive, app)
    assert not (tmp_path / 'aussen.txt').exists()
    assert list(app.iterdir()) == []


def test_extract_source_archive_reports_broken_archive(tmp_path):
    broken = tmp_path / 'kaputt.tar.gz'
    broken.write_bytes(b'kein archiv')
    with pytest.raises(UpdateError):
        self_update.extract_source_archive(broken, tmp_path)


def make_zip(path, files):
    with zipfile.ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def test_prepare_windows_update_finds_exe_and_writes_script(tmp_path):
    install = tmp_path / 'DnDApp'
    install.mkdir()
    package = make_zip(tmp_path / 'u.zip', {'DnDApp.exe': b'exe', '_internal/lib.dll': b'dll',
                                            '../boese.txt': b'x'})
    script = self_update.prepare_windows_update(package, root=install, exe_name='DnDApp.exe', pid=4242)
    try:
        staged = script.parent / 'neu'
        assert (staged / 'DnDApp.exe').read_bytes() == b'exe'
        assert (staged / '_internal' / 'lib.dll').read_bytes() == b'dll'
        assert not (tmp_path / 'boese.txt').exists()
        raw = script.read_bytes()
        assert b'\r\n' in raw and b'\r\r\n' not in raw
        text = raw.decode('utf-8')
        assert 'PID eq 4242' in text
        assert f'robocopy "{staged}" "{install}" /E' in text
        assert f'start "" /D "{install}" "{install}\\DnDApp.exe"' in text
    finally:
        shutil.rmtree(script.parent, ignore_errors=True)


def test_prepare_windows_update_accepts_nested_folder(tmp_path):
    install = tmp_path / 'inst'
    install.mkdir()
    package = make_zip(tmp_path / 'u.zip', {'DnDApp/DnDApp.exe': b'exe'})
    script = self_update.prepare_windows_update(package, root=install, exe_name='DnDApp.exe', pid=1)
    try:
        assert 'neu' in script.read_text(encoding='utf-8')
        assert (script.parent / 'neu' / 'DnDApp' / 'DnDApp.exe').exists()
    finally:
        shutil.rmtree(script.parent, ignore_errors=True)


def test_prepare_windows_update_rejects_wrong_package(tmp_path):
    install = tmp_path / 'inst'
    install.mkdir()
    package = make_zip(tmp_path / 'u.zip', {'Anderes.exe': b'exe'})
    with pytest.raises(UpdateError, match='DnDApp.exe'):
        self_update.prepare_windows_update(package, root=install, exe_name='DnDApp.exe', pid=1)
    broken = tmp_path / 'kaputt.zip'
    broken.write_bytes(b'kein zip')
    with pytest.raises(UpdateError):
        self_update.prepare_windows_update(broken, root=install, exe_name='DnDApp.exe', pid=1)


def test_windows_script_escapes_percent(tmp_path):
    text = self_update.windows_update_script(tmp_path / 'a%b', tmp_path / 'ziel', 'DnDApp.exe', 7, tmp_path)
    assert 'a%%b' in text


git = pytest.mark.skipif(shutil.which('git') is None, reason='git fehlt')


def run(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def git_release(tmp_path):
    origin = tmp_path / 'origin'
    origin.mkdir()
    run('git', 'init', '-q', '-b', 'beta', cwd=origin)
    run('git', 'config', 'user.email', 't@example.invalid', cwd=origin)
    run('git', 'config', 'user.name', 'Test', cwd=origin)
    (origin / 'version.txt').write_text('0.1.0\n')
    run('git', 'add', '.', cwd=origin)
    run('git', 'commit', '-q', '-m', 'eins', cwd=origin)
    clone = tmp_path / 'clone'
    run('git', 'clone', '-q', str(origin), str(clone), cwd=tmp_path)
    (origin / 'version.txt').write_text('0.2.0\n')
    run('git', 'commit', '-q', '-am', 'zwei', cwd=origin)
    run('git', 'tag', 'v0.2.0', cwd=origin)
    return clone


@git
def test_update_git_checkout_switches_to_release_tag(git_release):
    assert self_update.is_git_checkout(git_release)
    self_update.update_git_checkout('v0.2.0', git_release)
    assert (git_release / 'version.txt').read_text() == '0.2.0\n'


@git
def test_update_git_checkout_refuses_local_changes(git_release):
    (git_release / 'version.txt').write_text('eigene Änderung\n')
    with pytest.raises(UpdateError, match='eigene Änderungen'):
        self_update.update_git_checkout('v0.2.0', git_release)
    assert (git_release / 'version.txt').read_text() == 'eigene Änderung\n'


@git
def test_update_git_checkout_validates_tag(git_release):
    for tag in ('--upload-pack=x', '', 'v1 2', 'a/../b'):
        with pytest.raises(UpdateError):
            self_update.update_git_checkout(tag, git_release)


def test_restart_command_reuses_interpreter_and_arguments(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['main.py', '--x'])
    monkeypatch.delattr(sys, 'frozen', raising=False)
    assert self_update.restart_command() == [sys.executable, 'main.py', '--x']
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    assert self_update.restart_command() == [sys.executable, '--x']


def test_install_requirements_outside_venv_only_hints(tmp_path, monkeypatch):
    (tmp_path / 'requirements_linux.txt').write_text('kivy\n')
    (tmp_path / 'requirements_windows.txt').write_text('kivy\n')
    monkeypatch.setattr(self_update, 'in_virtualenv', lambda: False)
    hint = self_update.install_requirements(tmp_path)
    assert 'pip install -r requirements_' in hint


def test_update_kind(monkeypatch):
    monkeypatch.delenv('ANDROID_ARGUMENT', raising=False)
    monkeypatch.delenv('ANDROID_PRIVATE', raising=False)
    monkeypatch.delattr(sys, 'frozen', raising=False)
    assert app_update.update_kind() == 'source'
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert app_update.update_kind() == 'windows'
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert app_update.update_kind() is None
    monkeypatch.setenv('ANDROID_PRIVATE', '/data')
    assert app_update.update_kind() == 'android'
