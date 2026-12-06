"""Selbst-Update für Desktop-Installationen, ohne Kivy-Import.

- Windows (PyInstaller-Paket): Das Release-ZIP wird entpackt. Ein kleines
  Batch-Skript wartet, bis die App beendet ist, kopiert die neuen Dateien in
  den Programmordner und startet die App neu.
- Quellinstallation (Linux/Raspberry Pi, auch Windows ohne Paket): Ein
  git-Checkout wechselt auf den Release-Tag, sonst wird das Quellarchiv des
  Tags über den Programmordner entpackt. Danach werden die Python-Pakete der
  virtuellen Umgebung aktualisiert und die App startet sich neu.

Benutzerdaten liegen getrennt vom Programmordner (utils.paths.user_data_dir)
und werden nicht berührt.
"""
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from utils.app_update import UpdateError

TAG_PATTERN = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')
SKIP_TOP_LEVEL = {'.git', '.venv', 'venv', '.buildozer', 'bin', 'build', 'dist'}
MAX_MEMBER_BYTES = 200 * 1024 * 1024


def app_root():
    """Programmordner: Ordner der EXE (Paket) bzw. Repository-Wurzel (Quellcode)."""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def restart_command():
    if getattr(sys, 'frozen', False):
        return [sys.executable, *sys.argv[1:]]
    return [sys.executable, *sys.argv]


def restart_app():
    """Ersetzt den laufenden Prozess durch einen Neustart (gleiche PID unter Linux)."""
    command = restart_command()
    os.execv(command[0], command)


def _safe_relative(name, strip_first=False):
    """Archivpfad -> relativer Pfad oder None, wenn er aus dem Ziel führen würde."""
    parts = [p for p in PurePosixPath(name.replace('\\', '/')).parts if p not in ('', '.')]
    if strip_first:
        parts = parts[1:]
    if not parts or any(p == '..' or ':' in p for p in parts) or name.startswith(('/', '\\')):
        return None
    return Path(*parts)


def _write_atomic(source_stream, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix='.update-')
    try:
        with os.fdopen(fd, 'wb') as out:
            shutil.copyfileobj(source_stream, out, 1024 * 1024)
        os.replace(tmp, target)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


# -- Quellinstallation --------------------------------------------------------
def is_git_checkout(root=None):
    root = Path(root or app_root())
    return (root / '.git').exists() and shutil.which('git') is not None


def _git(root, *args, timeout=120):
    try:
        return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True,
                              timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise UpdateError('git konnte nicht ausgeführt werden.') from e


def update_git_checkout(tag, root=None):
    """Wechselt einen sauberen git-Checkout auf den Release-Tag."""
    root = Path(root or app_root())
    if not TAG_PATTERN.match(tag or ''):
        raise UpdateError('Ungültige Versionsbezeichnung.')
    status = _git(root, 'status', '--porcelain', '--untracked-files=no')
    if status.returncode != 0:
        raise UpdateError('Der Programmordner ist kein gültiger git-Checkout.')
    if status.stdout.strip():
        raise UpdateError('Der Programmordner enthält eigene Änderungen.\n'
                          'Bitte das Update selbst mit git durchführen.')
    fetch = _git(root, 'fetch', '--force', 'origin', f'refs/tags/{tag}:refs/tags/{tag}', timeout=600)
    if fetch.returncode != 0:
        raise UpdateError('Das Update konnte nicht von GitHub geladen werden.')
    checkout = _git(root, '-c', 'advice.detachedHead=false', 'checkout', '--detach', tag)
    if checkout.returncode != 0:
        raise UpdateError('Das Update konnte nicht eingespielt werden.')


def extract_source_archive(archive, root=None):
    """Entpackt ein GitHub-Quellarchiv (tar.gz, ein Wurzelordner) über root.

    Nur normale Dateien; Links, absolute Pfade und '..' werden übersprungen,
    ebenso .git, .venv und Build-Ordner. Jede Datei wird atomar ersetzt.
    """
    root = Path(root or app_root())
    written = 0
    try:
        with tarfile.open(archive, 'r:gz') as tar:
            for member in tar:
                if not member.isfile() or member.size > MAX_MEMBER_BYTES:
                    continue
                rel = _safe_relative(member.name, strip_first=True)
                if rel is None or rel.parts[0] in SKIP_TOP_LEVEL:
                    continue
                source = tar.extractfile(member)
                if source is None:
                    continue
                with source:
                    _write_atomic(source, root / rel)
                written += 1
    except (tarfile.TarError, OSError) as e:
        raise UpdateError('Das Update-Archiv konnte nicht entpackt werden.') from e
    if not written:
        raise UpdateError('Das Update-Archiv ist leer.')
    return written


def requirements_file(root=None):
    root = Path(root or app_root())
    name = 'requirements_windows.txt' if sys.platform == 'win32' else 'requirements_linux.txt'
    path = root / name
    return path if path.exists() else root / 'requirements.txt'


def in_virtualenv():
    return sys.prefix != getattr(sys, 'base_prefix', sys.prefix)


def install_requirements(root=None, timeout=1800):
    """Aktualisiert die Pakete der virtuellen Umgebung. Liefert einen Hinweis oder None."""
    req = requirements_file(root)
    if not req.exists():
        return None
    if not in_virtualenv():
        return ('Python-Pakete wurden nicht aktualisiert (keine virtuelle Umgebung).\n'
                f'Bei Bedarf: pip install -r {req.name}')
    try:
        result = subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
                                 '-q', '-r', str(req)], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is None or result.returncode != 0:
        return ('Die Python-Pakete konnten nicht aktualisiert werden.\n'
                f'Bei Startproblemen: pip install -r {req.name}')
    return None


# -- Windows-Paket ------------------------------------------------------------
def _extract_zip(zip_path, target):
    try:
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                if info.is_dir() or info.file_size > MAX_MEMBER_BYTES:
                    continue
                rel = _safe_relative(info.filename)
                if rel is None:
                    continue
                with archive.open(info) as source:
                    _write_atomic(source, target / rel)
    except (zipfile.BadZipFile, OSError) as e:
        raise UpdateError('Das Update-Paket ist beschädigt. Bitte erneut versuchen.') from e


def _find_package_dir(extracted, exe_name):
    """Ordner im entpackten Paket, der die EXE enthält (Wurzel oder eine Ebene tiefer)."""
    candidates = [extracted, *sorted(p for p in extracted.iterdir() if p.is_dir())]
    for folder in candidates:
        if (folder / exe_name).is_file():
            return folder
    return None


def _check_writable(folder):
    probe = folder / '.dndlocal-update-probe'
    try:
        probe.write_bytes(b'')
        probe.unlink()
    except OSError as e:
        raise UpdateError('Keine Schreibrechte im Programmordner.\n'
                          f'{folder}\nBitte das Update von der Download-Seite installieren.') from e


def _batch_path(path):
    return str(path).replace('%', '%%')


def windows_update_script(source, target, exe_name, pid, staging):
    """Batch-Skript: auf Prozessende warten, Dateien kopieren, App starten, aufräumen."""
    src, dst, stage = _batch_path(source), _batch_path(target), _batch_path(staging)
    exe = _batch_path(exe_name)
    lines = [
        '@echo off',
        'chcp 65001 >NUL',
        'setlocal',
        'set /a WAITED=0',
        ':wait',
        f'tasklist /FI "PID eq {int(pid)}" /NH 2>NUL | findstr /C:" {int(pid)} " >NUL',
        'if errorlevel 1 goto copy',
        'set /a WAITED+=1',
        f'if %WAITED% GEQ 60 taskkill /PID {int(pid)} /F >NUL 2>&1',
        'ping -n 2 127.0.0.1 >NUL',
        'goto wait',
        ':copy',
        f'robocopy "{src}" "{dst}" /E /R:10 /W:1 /NFL /NDL /NJH /NJS /NP >NUL',
        'set RC=%ERRORLEVEL%',
        f'start "" /D "{dst}" "{dst}\\{exe}"',
        f'if %RC% LSS 8 rmdir /s /q "{stage}"',
        'exit /b 0',
    ]
    return '\r\n'.join(lines) + '\r\n'


def prepare_windows_update(zip_path, root=None, exe_name=None, pid=None):
    """Entpackt das Update und schreibt das Austausch-Skript. Liefert dessen Pfad."""
    root = Path(root or app_root())
    exe_name = exe_name or Path(sys.executable).name
    _check_writable(root)
    staging = Path(tempfile.mkdtemp(prefix='dndlocal-update-'))
    extracted = staging / 'neu'
    extracted.mkdir()
    _extract_zip(zip_path, extracted)
    package = _find_package_dir(extracted, exe_name)
    if package is None:
        shutil.rmtree(staging, ignore_errors=True)
        raise UpdateError(f'Das Update-Paket enthält keine {exe_name}.')
    script = staging / 'update.cmd'
    # Bytes statt write_text: Windows würde aus \r\n sonst \r\r\n machen
    script.write_bytes(windows_update_script(package, root, exe_name, pid or os.getpid(), staging)
                       .encode('utf-8'))
    return script


def launch_windows_update(script):
    """Startet das Austausch-Skript unabhängig von der App (ohne Konsolenfenster)."""
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    subprocess.Popen(['cmd.exe', '/c', str(script)], cwd=str(Path(script).parent),
                     creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
