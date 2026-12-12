"""Angaben für „Gerät und System“: App, Gerät, Bildschirm, Speicher und Netzwerk.

Jede Angabe wird einzeln gelesen. Fehlt auf einem Gerät etwas (ältere
Android-Version, kein psutil, kein Akku), steht dort „unbekannt“ oder die
Zeile entfällt; die übrigen Angaben erscheinen trotzdem.

Langsame Werte (Ordnergrößen, CPU-Auslastung, Netzwerkadressen, Git-Stand)
sind ``Lazy`` und werden im Hintergrund berechnet. Sie dürfen kein pyjnius
benutzen: Java-Aufrufe aus fremden Threads können die App auf Android beenden.
Die Android-Angaben liest ``android_details`` deshalb im Hauptthread.
"""
import os
import platform as _platform
import shutil
import sys
from datetime import datetime

UNKNOWN = 'unbekannt'
TITLE = 'Gerät und System'
SKIP_DIRS = frozenset({'.git', '.venv', 'venv', '.buildozer', '__pycache__', '.pytest_cache',
                       'node_modules', 'dist', 'build', 'bin'})

# Paketnamen, die Android als Installationsquelle meldet
INSTALLERS = {
    'com.android.vending': 'Google Play',
    'com.sec.android.app.samsungapps': 'Galaxy Store',
    'com.google.android.packageinstaller': 'APK-Datei',
    'com.android.packageinstaller': 'APK-Datei',
    'com.samsung.android.packageinstaller': 'APK-Datei',
    'com.android.shell': 'USB (adb)',
}


class Lazy:
    """Wert, der erst im Hintergrund berechnet wird."""
    __slots__ = ('func',)

    def __init__(self, func):
        self.func = func

    def resolve(self):
        return safe(self.func)


def safe(func, default=UNKNOWN):
    """``func()`` als Text; bei Fehler oder leerem Ergebnis ``default``."""
    try:
        value = func()
    except Exception:
        return default
    if value is None or value == '':
        return default
    return str(value)


def _try(func):
    try:
        return func()
    except Exception:
        return None


# ---------- Formatierung ----------

def number(value, digits=1):
    """Zahl mit deutschem Dezimalkomma."""
    return f'{value:.{digits}f}'.replace('.', ',')


def human_size(num_bytes):
    value = float(num_bytes)
    if value < 1024:
        return f'{int(value)} B'
    for unit in ('KB', 'MB', 'GB', 'TB'):
        value /= 1024
        if value < 1024 or unit == 'TB':
            return f'{number(value)} {unit}'


def free_text(free, total):
    return f'{human_size(free)} frei von {human_size(total)}'


def date_text(millis):
    return datetime.fromtimestamp(millis / 1000).strftime('%d.%m.%Y %H:%M')


def patch_text(value):
    """Sicherheitspatch '2026-11-01' → '01.11.2026'."""
    try:
        return datetime.strptime(value, '%Y-%m-%d').strftime('%d.%m.%Y')
    except (TypeError, ValueError):
        return value


def join_name(maker, model):
    """'samsung', 'SM-F971B' → 'Samsung SM-F971B'; doppelte Herstellernamen entfallen."""
    maker = (maker or '').strip()
    model = (model or '').strip()
    if maker.islower():
        maker = maker.capitalize()
    if not maker or model.lower().startswith(maker.lower()):
        return model or maker
    return f'{maker} {model}'.strip()


def one_ui_version(value):
    """Samsungs SEM_PLATFORM_INT (z. B. 170000) → One UI '8.0'."""
    value = int(value)
    if value < 100000:
        return None
    major, rest = divmod(value - 90000, 10000)
    return f'{major}.{rest // 100}'


def installer_text(installer, own_package):
    if not installer:
        return UNKNOWN
    if installer == own_package:
        return 'Update aus der App'
    return INSTALLERS.get(installer, installer)


def size_class(width_dp):
    """Fensterklassen nach Android-Vorgabe."""
    if width_dp < 600:
        return 'schmal (unter 600 dp)'
    if width_dp < 840:
        return 'mittel (600 bis 839 dp)'
    return 'breit (ab 840 dp)'


def layout_text(width, height, unit=1.0):
    """So ordnen Spieler- und DM-Karte ihre Leiste bei dieser Fenstergröße an."""
    from utils import screen_fit
    text = ('Karte und Leiste nebeneinander' if screen_fit.side_by_side(width, height, unit)
            else 'Karte und Leiste untereinander')
    if screen_fit.compact(width, height, unit):
        text += ', kompakte Leiste'
    return text


def window_text(width, height, unit=1.0):
    return f'{int(width)} × {int(height)} px ({round(width / unit)} × {round(height / unit)} dp)'


def orientation_text(width, height):
    return 'Querformat' if width > height else 'Hochformat'


# ---------- Dateien und Ordner ----------

def read_text(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read()


def read_build_info(path):
    """build_info.txt (von der CI geschrieben, siehe scripts/write_build_info.py) als dict."""
    info = {}
    try:
        text = read_text(path)
    except OSError:
        return info
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep and key.strip() and value.strip():
            info[key.strip()] = value.strip()
    return info


def build_text(info):
    parts = []
    if info.get('run'):
        parts.append('#' + info['run'])
    if info.get('branch'):
        parts.append(info['branch'])
    if info.get('commit'):
        parts.append(info['commit'][:7])
    if info.get('date'):
        parts.append(info['date'])
    return ' · '.join(parts)


def folder_size(path):
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
        for name in files:
            full = os.path.join(root, name)
            try:
                if not os.path.islink(full):
                    total += os.path.getsize(full)
            except OSError:
                pass
    return total


def cpuinfo_value(key, path='/proc/cpuinfo'):
    for line in read_text(path).splitlines():
        name, sep, value = line.partition(':')
        if sep and name.strip() == key and value.strip():
            return value.strip()
    return None


def meminfo(path='/proc/meminfo'):
    """Verfügbarer und gesamter Arbeitsspeicher in Byte aus /proc/meminfo."""
    values = {}
    for line in read_text(path).splitlines():
        name, sep, rest = line.partition(':')
        if sep and rest.split():
            values[name.strip()] = int(rest.split()[0]) * 1024
    return values.get('MemAvailable', values.get('MemFree')), values['MemTotal']


def runtime_kind(platform_name, frozen):
    if platform_name == 'android':
        return 'Android-App (APK)'
    if frozen:
        return 'Windows-Programm' if platform_name == 'win' else 'Programmpaket'
    return 'Python-Quellcode'


def app_root():
    from utils.paths import resource_path
    return resource_path('.')


def program_dir(frozen):
    """Ordner der Programmdateien: neben der EXE (mit _internal) oder das Quellverzeichnis."""
    if frozen:
        return os.path.dirname(sys.executable)
    return app_root()


def git_text(cwd):
    import subprocess
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=cwd, stderr=subprocess.DEVNULL,
                                       timeout=5, creationflags=flags).decode('utf-8').strip()
    return f"{git('rev-parse', '--abbrev-ref', 'HEAD')} · {git('rev-parse', '--short', 'HEAD')}"


def addresses_text(rows, limit=3):
    if not rows:
        return 'keine (kein WLAN oder LAN)'
    return '\n'.join(f"{row['address']} ({row['adapter']})" for row in rows[:limit])


def _local_addresses():
    from utils.network_setup import local_interfaces
    return addresses_text(local_interfaces())


def _protocol():
    from core.network_manager import PROTOCOL
    return PROTOCOL


def _kivy_version():
    import kivy
    version = kivy.__version__
    if not isinstance(version, str):
        raise TypeError('kein Kivy')
    return version


def _has_psutil():
    import importlib.util
    try:
        return importlib.util.find_spec('psutil') is not None
    except (ImportError, ValueError):
        return False


def memory_bytes():
    try:
        import psutil
        mem = psutil.virtual_memory()
        return mem.available, mem.total
    except ImportError:
        return meminfo()


def cpu_load():
    import psutil
    return f'{number(psutil.cpu_percent(interval=0.5), 0)} %'


def cpu_temperature(path='/sys/class/thermal/thermal_zone0/temp'):
    return f'{number(int(read_text(path).strip()) / 1000)} °C'


def battery_text(percent, charging=None):
    text = f'{int(round(percent))} %'
    if charging is True:
        text += ' · lädt'
    return text


def _desktop_battery():
    import psutil
    battery = psutil.sensors_battery()
    if battery is None:
        return None
    return battery_text(battery.percent, battery.power_plugged)


def _winreg_value(path, name):
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
        return str(winreg.QueryValueEx(key, name)[0]).strip()


def desktop_model(platform_name):
    if platform_name == 'win':
        bios = r'HARDWARE\DESCRIPTION\System\BIOS'
        return join_name(_winreg_value(bios, 'SystemManufacturer'), _winreg_value(bios, 'SystemProductName'))
    for path in ('/proc/device-tree/model', '/sys/devices/virtual/dmi/id/product_name'):
        text = _try(lambda: read_text(path).strip('\x00 \n'))
        if text:
            return text
    return cpuinfo_value('Model')


def processor_name(platform_name):
    if platform_name == 'win':
        name = _try(lambda: _winreg_value(r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'ProcessorNameString'))
        if name:
            return name
    else:
        name = _try(lambda: cpuinfo_value('model name') or cpuinfo_value('Hardware'))
        if name:
            return name
    return _platform.processor()


def os_text(platform_name):
    system, release, version = _platform.system(), _platform.release(), _platform.version()
    if platform_name == 'win':
        return f'{system} {release} (Build {version})'
    return f'{system} {release}'


# ---------- Android (nur im Hauptthread aufrufen) ----------

def android_details():
    """Rohwerte über pyjnius; fehlende Felder bleiben weg."""
    from jnius import autoclass, cast
    details = {}
    activity = autoclass('org.kivy.android.PythonActivity').mActivity
    build = autoclass('android.os.Build')
    version = autoclass('android.os.Build$VERSION')
    sdk = int(version.SDK_INT)
    details['sdk'] = sdk
    for key, func in (
        ('manufacturer', lambda: build.MANUFACTURER),
        ('model', lambda: build.MODEL),
        ('device', lambda: build.DEVICE),
        ('hardware', lambda: build.HARDWARE),
        ('firmware', lambda: build.DISPLAY),
        ('abis', lambda: ', '.join(build.SUPPORTED_ABIS)),
        ('release', lambda: version.RELEASE),
        ('patch', lambda: version.SECURITY_PATCH if sdk >= 23 else None),
        ('soc', lambda: join_name(build.SOC_MANUFACTURER, build.SOC_MODEL) if sdk >= 31 else None),
        ('one_ui', lambda: one_ui_version(version.SEM_PLATFORM_INT)),
    ):
        value = _try(func)
        if value not in (None, '', 'unknown'):
            details[key] = value

    package = _try(activity.getPackageName)
    if package:
        details['package'] = package
        manager = activity.getPackageManager()
        info = _try(lambda: manager.getPackageInfo(package, 0))
        if info is not None:
            details['version_name'] = _try(lambda: info.versionName)
            details['version_code'] = _try(lambda: info.getLongVersionCode() if sdk >= 28 else info.versionCode)
            details['installed'] = _try(lambda: info.firstInstallTime)
            details['updated'] = _try(lambda: info.lastUpdateTime)
            app_info = _try(lambda: info.applicationInfo)
            if app_info is not None:
                details['target_sdk'] = _try(lambda: app_info.targetSdkVersion)
                details['debuggable'] = _try(lambda: bool(app_info.flags & 2))  # FLAG_DEBUGGABLE
                details['apk_path'] = _try(lambda: app_info.sourceDir)
        details['installer'] = _try(lambda: manager.getInstallerPackageName(package))

    config = _try(lambda: activity.getResources().getConfiguration())
    if config is not None:
        details['font_scale'] = _try(lambda: config.fontScale)
    display = _try(lambda: activity.getWindowManager().getDefaultDisplay())
    if display is not None:
        metrics = autoclass('android.util.DisplayMetrics')()
        _try(lambda: display.getRealMetrics(metrics))  # ganzes Display, ohne Abzug der Systemleisten
        if metrics.widthPixels:
            details['screen_px'] = (metrics.widthPixels, metrics.heightPixels)
            details['density_dpi'] = metrics.densityDpi
        details['refresh'] = _try(display.getRefreshRate)
    battery = _try(lambda: cast('android.os.BatteryManager', activity.getSystemService('batterymanager')))
    if battery is not None:
        details['battery'] = _try(lambda: battery.getIntProperty(4))  # BATTERY_PROPERTY_CAPACITY
        details['charging'] = _try(lambda: bool(battery.isCharging()) if sdk >= 23 else None)
    return {key: value for key, value in details.items() if value is not None}


# ---------- Zusammenstellen ----------

class _Section:
    def __init__(self, title):
        self.title = title
        self.rows = []

    def add(self, label, value, optional=False):
        """Zeile anhängen; ``optional``: weglassen, wenn der Wert fehlt."""
        if callable(value) and not isinstance(value, Lazy):
            value = safe(value)
        if optional and (value is None or value == '' or value == UNKNOWN):
            return
        if not isinstance(value, Lazy):
            value = UNKNOWN if value is None or value == '' else str(value)
        self.rows.append((label, value))


def collect(view, platform_name=None, frozen=None, android=None, build_info=None):
    """Abschnitte als ``[(Titel, [(Bezeichnung, Wert oder Lazy), ...]), ...]``.

    ``view``: Fensterwerte aus Kivy (width, height, unit = dp(1), density, dpi, fontscale).
    """
    if platform_name is None:
        from kivy.utils import platform as platform_name
    if frozen is None:
        frozen = bool(getattr(sys, 'frozen', False))
    is_android = platform_name == 'android'
    if is_android and android is None:
        android = _try(android_details) or {}
    android = android or {}
    if build_info is None:
        build_info = _try(lambda: read_build_info(os.path.join(app_root(), 'build_info.txt'))) or {}
    psutil_ok = not is_android and _has_psutil()
    width, height = view.get('width'), view.get('height')
    unit = view.get('unit') or 1

    app = _Section('App')
    app.add('Version', _read_version)
    app.add('Läuft als', runtime_kind(platform_name, frozen))
    if build_info:
        app.add('Build', build_text(build_info))
    elif not frozen and not is_android:
        app.add('Quellstand', Lazy(lambda: git_text(app_root())), optional=True)
    if is_android:
        debuggable = android.get('debuggable')
        if debuggable is not None:
            app.add('Signatur', 'Debug (Updates aus der App nicht möglich)' if debuggable else 'Release')
        app.add('Paket', android.get('package'), optional=True)
        app.add('Versionscode', android.get('version_code'), optional=True)
        if android.get('target_sdk'):
            app.add('Ziel-API', f"API {android['target_sdk']}")
        if android.get('installed'):
            app.add('Installiert', lambda: date_text(android['installed']))
        if android.get('updated') and android.get('updated') != android.get('installed'):
            app.add('Letztes Update', lambda: date_text(android['updated']))
        if android.get('package'):
            app.add('Installiert über', installer_text(android.get('installer'), android['package']))
    app.add('Laufzeit', lambda: f"Python {_platform.python_version()} · Kivy {safe(_kivy_version)}")

    device = _Section('Gerät')
    if is_android:
        model = join_name(android.get('manufacturer'), android.get('model'))
        if android.get('device'):
            model = f"{model} ({android['device']})" if model else android['device']
        device.add('Modell', model)
        if android.get('release'):
            text = f"Android {android['release']} (API {android.get('sdk', '?')})"
            if android.get('one_ui'):
                text += f" · One UI {android['one_ui']}"
            device.add('System', text)
        device.add('Sicherheitspatch', patch_text(android.get('patch')), optional=True)
        device.add('Firmware', android.get('firmware'), optional=True)
        device.add('Kernel', _platform.release, optional=True)
        cpu = android.get('soc') or android.get('hardware')
        cores = os.cpu_count()
        parts = [part for part in (cpu, f'{cores} Kerne' if cores else None, android.get('abis')) if part]
        device.add('Prozessor', ' · '.join(parts), optional=True)
    else:
        device.add('Modell', lambda: desktop_model(platform_name))
        device.add('System', lambda: os_text(platform_name))
        if platform_name not in ('win', 'macosx'):
            device.add('Kernel', _platform.release, optional=True)
        cpu = safe(lambda: processor_name(platform_name), '')
        cores = os.cpu_count()
        parts = [part for part in (cpu, f'{cores} Kerne' if cores else None, _platform.machine()) if part]
        device.add('Prozessor', ' · '.join(parts), optional=True)
    device.add('Arbeitsspeicher', lambda: free_text(*memory_bytes()))
    if psutil_ok:
        device.add('CPU-Auslastung', Lazy(cpu_load))
    if platform_name == 'linux':
        device.add('CPU-Temperatur', cpu_temperature, optional=True)
    if is_android and (android.get('battery') or -1) >= 0:
        device.add('Akku', battery_text(android['battery'], android.get('charging')))
    elif psutil_ok:
        device.add('Akku', _desktop_battery, optional=True)

    screen = _Section('Bildschirm')
    screen.add('App-Fenster', lambda: window_text(width, height, unit))
    if android.get('screen_px'):
        screen.add('Display', '{} × {} px'.format(*android['screen_px']))
    screen.add('Pixeldichte', lambda: _density_text(view, android))
    font_scale = android.get('font_scale') or view.get('fontscale')
    screen.add('Schriftgröße', lambda: f'{number(float(font_scale) * 100, 0)} %', optional=True)
    if android.get('refresh'):
        screen.add('Bildwiederholrate', lambda: f"{number(android['refresh'], 0)} Hz")
    screen.add('Format', lambda: f'{orientation_text(width, height)} · {size_class(width / unit)}')
    screen.add('Spielansicht', lambda: layout_text(width, height, unit))

    storage = _Section('Speicher')
    data_dir = _try(_data_dir)
    if data_dir:
        storage.add('Freier Speicher', lambda: free_text(*disk_bytes(data_dir)))
        storage.add('Gespeicherte Daten', Lazy(lambda: human_size(folder_size(data_dir))))
    storage.add('Programmdateien', Lazy(lambda: human_size(folder_size(program_dir(frozen)))))
    if android.get('apk_path'):
        storage.add('APK-Datei', lambda: human_size(os.path.getsize(android['apk_path'])), optional=True)
    if data_dir and not is_android:
        storage.add('Datenordner', data_dir)

    network = _Section('Netzwerk')
    network.add('Lokale Adresse', Lazy(_local_addresses))
    network.add('Netzwerkprotokoll', lambda: f'Version {_protocol()}')

    return [(section.title, section.rows) for section in (app, device, screen, storage, network)
            if section.rows]


def _read_version():
    """Erste Zeile von version.txt (ohne Mitwirkende)."""
    from utils.paths import resource_path
    return read_text(resource_path('version.txt')).strip().splitlines()[0]


def disk_bytes(path):
    usage = shutil.disk_usage(path)
    return usage.free, usage.total


def _data_dir():
    from utils.paths import user_data_dir
    return user_data_dir()


def _density_text(view, android):
    dpi = android.get('density_dpi') or view.get('dpi')
    density = view.get('density')
    if not density and dpi:
        density = float(dpi) / 160
    return f'{number(float(density), 2)}× · {int(round(float(dpi)))} dpi'


def lazy_rows(sections):
    """``[((Titel, Bezeichnung), Lazy), ...]`` für die Berechnung im Hintergrund."""
    return [((title, label), value) for title, rows in sections for label, value in rows
            if isinstance(value, Lazy)]


def as_text(sections, values=None, pending='…'):
    """Alles als Text, etwa für einen Fehlerbericht."""
    values = values or {}
    lines = [TITLE]
    for title, rows in sections:
        lines += ['', title]
        for label, value in rows:
            if isinstance(value, Lazy):
                value = values.get((title, label), pending)
            lines.append(f"{label}: {str(value).replace(chr(10), ', ')}")
    return '\n'.join(lines)
