"""Bildschirmklassen für Klapp-Handys (Galaxy Z Fold 8 / Fold 8 Ultra), Handys und PC."""
import configparser
import importlib.util
from pathlib import Path

import pytest

from utils.screen_fit import compact, popup_size, side_by_side, side_pad

ROOT = Path(__file__).resolve().parent.parent

FOLD8_COVER = (420, 620)
FOLD8_COVER_LANDSCAPE = (660, 400)
FOLD8_INNER = (900, 640)
FOLD8_INNER_PORTRAIT = (700, 860)
ULTRA_COVER = (400, 860)
ULTRA_INNER = (940, 800)
ULTRA_INNER_PORTRAIT = (860, 940)
PC = (1280, 720)
TABLET_PORTRAIT = (800, 1280)


@pytest.mark.parametrize('size, expected', [
    (FOLD8_COVER, False), (FOLD8_COVER_LANDSCAPE, True), (FOLD8_INNER, True), (FOLD8_INNER_PORTRAIT, False),
    (ULTRA_COVER, False), (ULTRA_INNER, True), (ULTRA_INNER_PORTRAIT, True), (PC, True), (TABLET_PORTRAIT, False),
])
def test_map_and_panel_side_by_side(size, expected):
    assert side_by_side(*size) is expected


@pytest.mark.parametrize('size, expected', [
    (FOLD8_COVER, True), (FOLD8_COVER_LANDSCAPE, True), (FOLD8_INNER, False), (FOLD8_INNER_PORTRAIT, False),
    (ULTRA_COVER, False), (ULTRA_INNER, False), (PC, False),
])
def test_compact_panel_only_where_height_is_short(size, expected):
    assert compact(*size) is expected


def test_limits_follow_density():
    # Gleiche dp-Größe, doppelte Pixeldichte: gleiche Entscheidung
    assert side_by_side(1800, 1280, unit=2) is side_by_side(900, 640)
    assert compact(840, 1240, unit=2) is compact(420, 620)


def test_side_pad_centers_wide_content():
    assert side_pad(900, 760) == 70
    assert side_pad(420, 760, margin=10) == 10
    assert side_pad(1800, 760, unit=2) == 140


def test_popups_use_almost_full_width_on_the_cover_screen():
    width, height = popup_size(FOLD8_COVER, (0.6, 0.4))
    assert width >= 0.94 * 420
    assert height == 300  # Mindesthöhe statt 248 dp


def test_popups_keep_their_share_on_wide_screens():
    assert popup_size(PC, (0.85, 0.75)) == pytest.approx((1088, 540))
    assert popup_size(FOLD8_INNER, (0.6, 0.4)) == pytest.approx((540, 300))
    assert popup_size(FOLD8_INNER, (1, 1)) == (900, 640)


def test_fixed_popups_never_leave_the_screen():
    width, height = popup_size(FOLD8_COVER_LANDSCAPE, (None, None), fixed=(520, 440))
    assert width == 520
    assert height == pytest.approx(400 * 0.97)
    width, _ = popup_size(FOLD8_COVER, (None, 0.5), fixed=(520, None))
    assert width == pytest.approx(420 * 0.98)
    # Ohne Angabe wie bisher 85 % × 75 %
    assert popup_size(PC, (None, None)) == pytest.approx((1088, 540))


def _hook():
    spec = importlib.util.spec_from_file_location('p4a_hook', ROOT / 'scripts' / 'p4a_hook.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MANIFEST = ('<activity android:name="org.kivy.android.PythonActivity"\n'
            '  android:configChanges="mcc|mnc|locale|touchscreen|keyboard|keyboardHidden|navigation|orientation|'
            'screenLayout|fontScale|uiMode|uiMode|screenSize|smallestScreenSize|layoutDirection"\n'
            '  android:screenOrientation="sensor">\n'
            '<activity android:name="ch.bollisoft.dndlocal.scan.QrScanActivity"></activity>\n')


def test_p4a_hook_lets_the_activity_survive_folding():
    hook = _hook()
    patched = hook.with_fold_config(MANIFEST)
    values = patched.split('android:configChanges="')[1].split('"')[0].split('|')
    for needed in ('density', 'screenSize', 'smallestScreenSize', 'screenLayout', 'orientation'):
        assert values.count(needed) == 1
    assert hook.with_fold_config(patched) == patched
    assert 'android:screenOrientation="sensor"' in patched
    assert patched.count('configChanges') == 1


def test_p4a_hook_patches_the_rendered_manifest(tmp_path, monkeypatch):
    hook = _hook()
    (tmp_path / 'src' / 'main').mkdir(parents=True)
    target = tmp_path / 'src' / 'main' / 'AndroidManifest.xml'
    target.write_text(MANIFEST, encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    hook.after_apk_build(None)
    assert '|density' in target.read_text(encoding='utf-8')


def test_buildozer_uses_the_hook():
    config = configparser.ConfigParser(interpolation=None)
    config.read(ROOT / 'buildozer.spec', encoding='utf-8')
    hook = config.get('app', 'p4a.hook')
    assert (ROOT / hook).resolve() == (ROOT / 'scripts' / 'p4a_hook.py').resolve()


def test_kv_layouts_use_the_shared_fold_rules():
    """Karte/Leiste nebeneinander nur über utils/screen_fit, nicht mit eigenen Seitenverhältnissen."""
    for kv in (ROOT / 'ui').glob('*.kv'):
        text = kv.read_text(encoding='utf-8')
        assert 'root.height * 1.15' not in text, kv.name


def test_button_lists_gain_columns_on_wide_dialogs():
    from utils.screen_fit import columns
    assert columns(380, 240) == 1      # Außendisplay
    assert columns(760, 240) == 3      # Innendisplay quer
    assert columns(560, 240) == 2
    assert columns(2000, 240, max_cols=3) == 3
    assert columns(100, 0) == 1


def test_inventory_buttons_move_below_in_narrow_columns():
    from ui.adaptive import stack_buttons
    buttons = 98 + 3 * 40 + 3 * 4 + 8   # Ablegen, −, +, ? und Abstand
    icon = 40 + 8
    assert stack_buttons(340, icon + buttons, 170)       # halbe Spalte, Innendisplay hochkant
    assert stack_buttons(400, icon + buttons, 170)       # Außendisplay
    assert not stack_buttons(620, icon + buttons, 170)   # PC


def test_balance_keeps_order_and_evens_out_columns():
    from utils.screen_fit import balance
    # Gerät und System: App, Gerät, Bildschirm, Speicher, Netzwerk (Zeilen + Überschrift)
    assert balance([13, 12, 9, 6, 4], 2) == [0, 1, 1, 0, 0]
    assert balance([13, 12, 9], 1) == [0, 0, 0]
    assert balance([], 2) == []
    assert balance([5, 5], 0) == [0, 0]
