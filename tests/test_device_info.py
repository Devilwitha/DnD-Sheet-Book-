"""„Gerät und System“: Formatierung, Android-Angaben über pyjnius und Build-Kennung der CI."""
import importlib.util
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

from utils import device_info
from utils.device_info import Lazy

FOLD_COVER = {'width': 454, 'height': 663, 'unit': 1, 'density': 2.75, 'dpi': 440, 'fontscale': 1.0}

ANDROID = {
    'sdk': 36, 'manufacturer': 'samsung', 'model': 'SM-F971B', 'device': 'q8q', 'firmware': 'BP2A.F971BXXU1AZFW',
    'abis': 'arm64-v8a', 'release': '16', 'patch': '2026-11-01', 'soc': 'Qualcomm SM8850', 'one_ui': '8.0',
    'package': 'ch.bollisoft.dndlocal', 'version_code': 1021064000, 'installed': 1765000000000,
    'updated': 1765500000000, 'target_sdk': 33, 'debuggable': False, 'installer': 'ch.bollisoft.dndlocal',
    'font_scale': 1.1, 'screen_px': (1248, 1972), 'density_dpi': 440, 'refresh': 120.0, 'battery': 55,
    'charging': True,
}
BUILD = {'run': '812', 'branch': 'beta', 'commit': 'ac19b334b00a119093fa', 'date': '12.12.2026 07:41 UTC'}


def rows(sections):
    return {(title, label): value for title, items in sections for label, value in items}


@pytest.mark.parametrize('size, text', [(0, '0 B'), (1023, '1023 B'), (1536, '1,5 KB'),
                                        (98.8 * 1024 ** 2, '98,8 MB'), (476.6 * 1024 ** 3, '476,6 GB')])
def test_human_size(size, text):
    assert device_info.human_size(size) == text


@pytest.mark.parametrize('maker, model, name', [('samsung', 'SM-F971B', 'Samsung SM-F971B'),
                                                ('Google', 'Google Pixel 9', 'Google Pixel 9'),
                                                ('', 'Raspberry Pi 5', 'Raspberry Pi 5'),
                                                ('Hetzner', '', 'Hetzner')])
def test_join_name(maker, model, name):
    assert device_info.join_name(maker, model) == name


@pytest.mark.parametrize('value, version', [(130100, '4.1'), (150100, '6.1'), (170000, '8.0'), (170500, '8.5'),
                                            (80000, None)])
def test_one_ui_version(value, version):
    assert device_info.one_ui_version(value) == version


def test_installer_and_patch_text():
    own = 'ch.bollisoft.dndlocal'
    assert device_info.installer_text(own, own) == 'Update aus der App'
    assert device_info.installer_text('com.google.android.packageinstaller', own) == 'APK-Datei'
    assert device_info.installer_text('com.example.files', own) == 'com.example.files'
    assert device_info.installer_text(None, own) == device_info.UNKNOWN
    assert device_info.patch_text('2026-11-01') == '01.11.2026'
    assert device_info.patch_text('kaputt') == 'kaputt'


@pytest.mark.parametrize('width, text', [(454, 'schmal'), (700, 'mittel'), (900, 'breit')])
def test_size_class_follows_android_window_classes(width, text):
    assert device_info.size_class(width).startswith(text)


def test_layout_text_matches_fold_screens():
    assert device_info.layout_text(454, 663) == 'Karte und Leiste untereinander, kompakte Leiste'
    assert device_info.layout_text(900, 640) == 'Karte und Leiste nebeneinander'
    assert device_info.window_text(1248, 1823, 2.75) == '1248 × 1823 px (454 × 663 dp)'


def test_proc_files_and_folder_size(tmp_path):
    (tmp_path / 'meminfo').write_text('MemTotal:  8000000 kB\nMemFree:  1000 kB\nMemAvailable:  4000000 kB\n')
    assert device_info.meminfo(str(tmp_path / 'meminfo')) == (4000000 * 1024, 8000000 * 1024)
    (tmp_path / 'cpuinfo').write_text('processor\t: 0\nHardware\t: Qualcomm\nModel\t: Raspberry Pi 5\n')
    assert device_info.cpuinfo_value('Model', str(tmp_path / 'cpuinfo')) == 'Raspberry Pi 5'
    app = tmp_path / 'app'
    (app / 'ui').mkdir(parents=True)
    (app / 'ui' / 'a.kv').write_bytes(b'x' * 300)
    (app / '.git').mkdir()
    (app / '.git' / 'pack').write_bytes(b'x' * 5000)
    assert device_info.folder_size(str(app)) == 300


def test_build_info_round_trip(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('write_build_info', 'scripts/write_build_info.py')
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    env = {'GITHUB_RUN_NUMBER': '812', 'GITHUB_REF_NAME': 'beta', 'GITHUB_SHA': BUILD['commit']}
    lines = script.build_lines(env, 'release', datetime(2026, 12, 12, 7, 41, tzinfo=timezone.utc))
    assert lines == ['run=812', 'branch=beta', 'commit=' + BUILD['commit'], 'kind=release',
                     'date=12.12.2026 07:41 UTC']
    # Pull Requests: Branch des PR statt "123/merge"
    pr = script.build_lines(dict(env, GITHUB_REF_NAME='7/merge', GITHUB_HEAD_REF='alpha'), 'debug',
                            datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert 'branch=alpha' in pr

    monkeypatch.setattr(script, 'ROOT', str(tmp_path))
    monkeypatch.setattr(script.os, 'environ', env)
    script.main(['write_build_info.py', 'windows'])
    info = device_info.read_build_info(str(tmp_path / 'build_info.txt'))
    assert info['kind'] == 'windows'
    assert device_info.build_text(info).startswith('#812 · beta · ac19b33 · ')
    assert device_info.read_build_info(str(tmp_path / 'fehlt.txt')) == {}


def test_build_info_is_bundled_by_ci_and_ignored_by_git():
    android = Path('.github/workflows/build-android.yml').read_text(encoding='utf-8')
    windows = Path('.github/workflows/build-windows.yml').read_text(encoding='utf-8')
    assert 'scripts/write_build_info.py' in android
    assert android.index('write_build_info.py') < android.index('buildozer -v android')
    assert 'write_build_info.py windows' in windows and '--add-data "build_info.txt;."' in windows
    assert windows.index('write_build_info.py') < windows.index('pyinstaller --noconfirm')
    assert 'build_info.txt' in Path('.gitignore').read_text(encoding='utf-8').splitlines()


def test_collect_apk_shows_package_device_and_screen():
    sections = device_info.collect(FOLD_COVER, 'android', False, ANDROID, BUILD)
    assert [title for title, _rows in sections] == ['App', 'Gerät', 'Bildschirm', 'Speicher', 'Netzwerk']
    values = rows(sections)
    assert values[('App', 'Läuft als')] == 'Android-App (APK)'
    assert values[('App', 'Build')].startswith('#812 · beta · ac19b33')
    assert values[('App', 'Signatur')] == 'Release'
    assert values[('App', 'Paket')] == 'ch.bollisoft.dndlocal'
    assert values[('App', 'Installiert über')] == 'Update aus der App'
    assert values[('Gerät', 'Modell')] == 'Samsung SM-F971B (q8q)'
    assert values[('Gerät', 'System')] == 'Android 16 (API 36) · One UI 8.0'
    assert values[('Gerät', 'Sicherheitspatch')] == '01.11.2026'
    assert values[('Gerät', 'Akku')] == '55 % · lädt'
    assert values[('Bildschirm', 'App-Fenster')] == '454 × 663 px (454 × 663 dp)'
    assert values[('Bildschirm', 'Display')] == '1248 × 1972 px'
    assert values[('Bildschirm', 'Pixeldichte')] == '2,75× · 440 dpi'
    assert values[('Bildschirm', 'Schriftgröße')] == '110 %'
    assert values[('Bildschirm', 'Format')] == 'Hochformat · schmal (unter 600 dp)'
    assert ('Gerät', 'CPU-Auslastung') not in values  # kein psutil in der APK
    assert ('App', 'Quellstand') not in values
    assert all(isinstance(value, (str, Lazy)) for value in values.values())
    slow = [key for key, _lazy in device_info.lazy_rows(sections)]
    assert ('Speicher', 'Programmdateien') in slow and ('Netzwerk', 'Lokale Adresse') in slow


def test_collect_debug_apk_warns_about_updates():
    values = rows(device_info.collect(FOLD_COVER, 'android', False, dict(ANDROID, debuggable=True), BUILD))
    assert values[('App', 'Signatur')].startswith('Debug')


def test_collect_survives_missing_android_values():
    """Ältere Geräte liefern manche Felder nicht: die Seite erscheint trotzdem."""
    values = rows(device_info.collect({}, 'android', False, {}, {}))
    assert values[('App', 'Läuft als')] == 'Android-App (APK)'
    assert values[('Bildschirm', 'App-Fenster')] == device_info.UNKNOWN
    assert ('App', 'Paket') not in values and ('Gerät', 'Akku') not in values


def test_collect_source_checkout_shows_git_state(monkeypatch):
    sections = device_info.collect({'width': 1280, 'height': 800, 'unit': 1, 'density': 1, 'dpi': 96},
                                   'linux', False, None, {})
    values = rows(sections)
    assert values[('App', 'Läuft als')] == 'Python-Quellcode'
    assert isinstance(values[('App', 'Quellstand')], Lazy)
    assert values[('Bildschirm', 'Format')] == 'Querformat · breit (ab 840 dp)'
    assert values[('Speicher', 'Datenordner')]
    frozen = rows(device_info.collect({}, 'win', True, None, BUILD))
    assert frozen[('App', 'Läuft als')] == 'Windows-Programm'
    assert ('App', 'Quellstand') not in frozen


def test_lazy_and_text_export():
    sections = [('Speicher', [('Frei', '1 GB'), ('Programm', Lazy(lambda: 1 / 0))]),
                ('Netzwerk', [('Lokale Adresse', '192.168.1.5 (wlan0)\n10.0.0.2 (eth0)')])]
    key, lazy = device_info.lazy_rows(sections)[0]
    assert key == ('Speicher', 'Programm') and lazy.resolve() == device_info.UNKNOWN
    text = device_info.as_text(sections)
    assert 'Programm: …' in text
    assert 'Lokale Adresse: 192.168.1.5 (wlan0), 10.0.0.2 (eth0)' in text
    assert 'Programm: 80 MB' in device_info.as_text(sections, {key: '80 MB'})


def test_addresses_text():
    rows_ = [{'address': '192.168.1.%d' % i, 'adapter': 'wlan0'} for i in range(5)]
    assert device_info.addresses_text(rows_).count('\n') == 2
    assert device_info.addresses_text([]).startswith('keine')


class _Metrics:
    def __init__(self):
        self.widthPixels = self.heightPixels = self.densityDpi = 0


def _fake_jnius():
    app_info = types.SimpleNamespace(targetSdkVersion=33, flags=2, sourceDir='/data/app/base.apk')
    info = types.SimpleNamespace(versionName='0.64.0', versionCode=1021064000, getLongVersionCode=lambda: 1021064000,
                                 firstInstallTime=1765000000000, lastUpdateTime=1765500000000,
                                 applicationInfo=app_info)
    manager = types.SimpleNamespace(getPackageInfo=lambda name, flags: info,
                                    getInstallerPackageName=lambda name: 'com.android.vending')

    def real_metrics(metrics):
        metrics.widthPixels, metrics.heightPixels, metrics.densityDpi = 1248, 1972, 440

    display = types.SimpleNamespace(getRealMetrics=real_metrics, getRefreshRate=lambda: 120.0)
    battery = types.SimpleNamespace(getIntProperty=lambda prop: 55 if prop == 4 else -1, isCharging=lambda: False)
    activity = types.SimpleNamespace(
        getPackageName=lambda: 'ch.bollisoft.dndlocal', getPackageManager=lambda: manager,
        getResources=lambda: types.SimpleNamespace(getConfiguration=lambda: types.SimpleNamespace(fontScale=1.15)),
        getWindowManager=lambda: types.SimpleNamespace(getDefaultDisplay=lambda: display),
        getSystemService=lambda name: battery if name == 'batterymanager' else None)
    classes = {
        'org.kivy.android.PythonActivity': types.SimpleNamespace(mActivity=activity),
        'android.os.Build': types.SimpleNamespace(MANUFACTURER='samsung', MODEL='SM-F971B', DEVICE='q8q',
                                                  HARDWARE='qcom', DISPLAY='BP2A.F971BXXU1AZFW',
                                                  SUPPORTED_ABIS=['arm64-v8a', 'armeabi-v7a'],
                                                  SOC_MANUFACTURER='Qualcomm', SOC_MODEL='SM8850'),
        # SEM_PLATFORM_INT fehlt absichtlich (kein Samsung-Feld): One UI entfällt
        'android.os.Build$VERSION': types.SimpleNamespace(SDK_INT=36, RELEASE='16', SECURITY_PATCH='2026-11-01'),
        'android.util.DisplayMetrics': _Metrics,
    }
    return types.SimpleNamespace(autoclass=classes.__getitem__, cast=lambda name, obj: obj)


def test_android_details_reads_build_package_display_and_battery(monkeypatch):
    monkeypatch.setitem(sys.modules, 'jnius', _fake_jnius())
    details = device_info.android_details()
    assert details['model'] == 'SM-F971B' and details['soc'] == 'Qualcomm SM8850'
    assert details['abis'] == 'arm64-v8a, armeabi-v7a'
    assert 'one_ui' not in details
    assert details['version_code'] == 1021064000 and details['target_sdk'] == 33
    assert details['debuggable'] is True and details['installer'] == 'com.android.vending'
    assert details['screen_px'] == (1248, 1972) and details['density_dpi'] == 440
    assert details['refresh'] == 120.0 and details['font_scale'] == 1.15
    assert details['battery'] == 55 and details['charging'] is False
    values = rows(device_info.collect(FOLD_COVER, 'android', False, details, {}))
    assert values[('App', 'Installiert über')] == 'Google Play'
    assert values[('Gerät', 'Akku')] == '55 %'


def test_android_details_old_android_without_newer_fields(monkeypatch):
    fake = _fake_jnius()
    version = types.SimpleNamespace(SDK_INT=21, RELEASE='5.0')
    classes = {'android.os.Build$VERSION': version}
    original = fake.autoclass
    fake.autoclass = lambda name: classes.get(name) or original(name)
    monkeypatch.setitem(sys.modules, 'jnius', fake)
    details = device_info.android_details()
    assert 'soc' not in details and 'patch' not in details and 'charging' not in details
    assert details['version_code'] is not None and details['release'] == '5.0'
