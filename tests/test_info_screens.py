import pytest
from unittest.mock import patch, MagicMock

# Since these are Kivy screens, we need to be careful with the app instance.
# For now, let's assume we can test the logic without a running app.
# If not, we may need to create a test App class.

from ui.version_screen import VersionScreen
from ui.model_screen import ModelScreen
from ui.system_info_screen import SystemInfoScreen

# We need a basic Kivy App to be able to instantiate screens with ids
from kivy.app import App
from kivy.uix.screenmanager import ScreenManager

class HelperApp(App):
    def build(self):
        return ScreenManager()

@pytest.fixture
def test_app(monkeypatch):
    # Monkeypatch the App.get_running_app method to return our test app instance
    app_instance = HelperApp()
    monkeypatch.setattr(App, 'get_running_app', lambda: app_instance)
    return app_instance

import os
from kivy.uix.label import Label

@pytest.fixture
def dummy_version_file(tmp_path):
    # Create a dummy version.txt file in a temporary directory
    p = tmp_path / "version.txt"
    p.write_text("Test Version 1.2.3")
    with patch('ui.version_screen.resource_path', return_value=str(p)) as mock_path:
        yield mock_path

def test_version_screen(test_app, dummy_version_file):
    from kivy.lang import Builder

    # Load the kv file associated with the screen
    Builder.load_file('ui/versionscreen.kv')

    screen = VersionScreen()
    # The on_pre_enter method is called when the screen is displayed.
    # We call it manually here to trigger the logic.
    screen.on_pre_enter()

    # Check if the label's text is updated correctly
    assert screen.ids.version_label.text == "Test Version 1.2.3"


def test_version_includes_bundled_credits(test_app, tmp_path):
    version = tmp_path / 'version.txt'
    version.write_text('1.2.3', encoding='utf-8')
    (tmp_path / 'CREDITS.txt').write_text('Code by Example', encoding='utf-8')
    with patch('ui.version_screen.resource_path', return_value=str(version)):
        assert VersionScreen().get_version_info() == '1.2.3\n\nCode by Example'

class _Card:
    def __init__(self):
        self.title = ''
        self.children = []

    def add_widget(self, widget):
        self.children.append(widget)


class _Pair:
    label = value = ''


SECTIONS = [('App', [('Version', '1.2.3'), ('Läuft als', 'Android-App (APK)')]),
            ('Speicher', [('Programmdateien', None)])]


def _device_screen(monkeypatch, cls):
    import sys
    import types
    from utils import device_info
    sections = [(title, [(label, device_info.Lazy(lambda: '80,2 MB') if value is None else value)
                         for label, value in rows]) for title, rows in SECTIONS]
    monkeypatch.setattr(device_info, 'collect', lambda view: sections)
    monkeypatch.setitem(sys.modules, 'kivy.factory',
                        types.SimpleNamespace(Factory=types.SimpleNamespace(InfoSection=_Card, InfoPair=_Pair)))
    started = []
    monkeypatch.setattr('threading.Thread', lambda target, args, **kw: types.SimpleNamespace(
        start=lambda: started.append((target, args))))
    screen = cls()
    screen.ids.sections = MagicMock()
    screen.ids.copy_button = types.SimpleNamespace(text='Infos kopieren')
    screen.view = lambda: {}
    return screen, started


@pytest.mark.parametrize('module, name', [('ui.model_screen', 'ModelScreen'),
                                          ('ui.system_info_screen', 'SystemInfoScreen')])
def test_device_screen_renders_sections_and_fills_slow_values(monkeypatch, test_app, module, name):
    import importlib
    cls = getattr(importlib.import_module(module), name)
    screen, started = _device_screen(monkeypatch, cls)
    screen.load_info()

    cards = screen.ids.sections.set_cards.call_args[0][0]
    assert [card.title for card, _weight in cards] == ['App', 'Speicher']
    pairs = cards[0][0].children
    assert [(p.label, p.value) for p in pairs] == [('Version', '1.2.3'), ('Läuft als', 'Android-App (APK)')]
    slow = cards[1][0].children[0]
    assert (slow.label, slow.value) == ('Programmdateien', '…')

    # Hintergrund: der Thread berechnet die langsamen Werte; angezeigt wird nur der aktuelle Stand.
    target, (generation, pending) = started[0]
    assert [key for key, _lazy in pending] == [('Speicher', 'Programmdateien')]
    screen.apply_values(generation - 1, {('Speicher', 'Programmdateien'): 'alt'})
    assert slow.value == '…'
    screen.apply_values(generation, {('Speicher', 'Programmdateien'): '80,2 MB'})
    assert slow.value == '80,2 MB'


def test_device_screen_copies_everything(monkeypatch, test_app):
    import sys
    import types
    from ui.model_screen import ModelScreen
    screen, _started = _device_screen(monkeypatch, ModelScreen)
    copied = []
    monkeypatch.setitem(sys.modules, 'kivy.core.clipboard',
                        types.SimpleNamespace(Clipboard=types.SimpleNamespace(copy=copied.append)))
    screen.load_info()
    screen.copy_info()
    assert copied[0].splitlines() == ['Gerät und System', '', 'App', 'Version: 1.2.3',
                                      'Läuft als: Android-App (APK)', '', 'Speicher', 'Programmdateien: …']
    assert screen.ids.copy_button.text == 'Kopiert'


def test_device_page_kv_uses_shared_rule():
    from pathlib import Path
    model = Path('ui/modelscreen.kv').read_text(encoding='utf-8')
    system = Path('ui/systeminfoscreen.kv').read_text(encoding='utf-8')
    assert '<DeviceInfoScreen>:' in model and 'AdaptiveColumns:' in model
    assert '<SystemInfoScreen>' not in system
