"""Optionen auf einer Seite, ein Empfangen für alles und Zurück in der Datenübertragung."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ui.options_screen import DEVICE_TILES, OptionsScreen
from ui.transfer_screen import TransferScreen
from ui.version_screen import VersionScreen


class Ids(dict):
    """Wie Kivys ids: Zugriff als Schlüssel und als Attribut."""
    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            raise AttributeError(key) from None


class Column:
    def __init__(self):
        self.children = []

    def add(self, widget):
        widget.parent = self
        self.children.append(widget)
        return widget

    def remove_widget(self, widget):
        self.children.remove(widget)
        widget.parent = None


def options_screen():
    screen = object.__new__(OptionsScreen)
    column = Column()
    screen.ids = Ids({tile_id: column.add(SimpleNamespace(parent=None)) for tile_id in DEVICE_TILES})
    return screen, column


def test_options_hide_tiles_the_device_cannot_use():
    screen, column = options_screen()
    features = {'keyboard': False, 'update': True, 'restart_app': True,
                'wifi': False, 'restart': False, 'shutdown': False}
    screen.hide_unavailable(features)
    left = sorted(tile_id for tile_id, tile in screen.ids.items() if tile.parent is column)
    assert left == ['restart_app_tile', 'update_tile']
    screen.hide_unavailable(features)  # zweites Betreten: nichts doppelt entfernen
    assert len(column.children) == 2


class Tile:
    """Kachel wie ein Kivy-Widget: __self__ liefert das echte Objekt hinter einem Verweis."""
    parent = None

    @property
    def __self__(self):
        return self


def test_hidden_tiles_survive_garbage_collection_on_next_visit():
    """Kivys ids hält nur schwache Verweise: Früher war eine entfernte Kachel beim zweiten Öffnen weg
    (ReferenceError: weakly-referenced object no longer exists)."""
    import gc
    import weakref
    screen = object.__new__(OptionsScreen)
    column = Column()
    tiles = {tile_id: column.add(Tile()) for tile_id in DEVICE_TILES}
    screen.ids = Ids({tile_id: weakref.proxy(tile) for tile_id, tile in tiles.items()})
    del tiles  # nur noch die Spalte hält die Kacheln, wie in der App
    features = {'keyboard': True, 'update': True, 'restart_app': True,
                'wifi': False, 'restart': False, 'shutdown': False}
    hidden = screen.hide_unavailable(features)
    gc.collect()
    assert screen.hide_unavailable(features) is hidden  # zweites Öffnen: kein ReferenceError
    assert sorted(hidden) == ['restart_tile', 'shutdown_tile', 'wifi_tile']
    assert screen.ids.wifi_tile.parent is None
    assert len(column.children) == 3


def test_loading_the_keyboard_switch_does_not_save_or_show_a_hint():
    screen, _ = options_screen()
    screen.show_popup = MagicMock()

    class Switch:
        def __setattr__(self, key, value):
            object.__setattr__(self, key, value)
            if key == 'active':
                screen.toggle_keyboard(value)  # wie on_active in kv

    with patch('ui.system_screen.load_settings', return_value={'keyboard_enabled': True}), \
            patch('ui.system_screen.save_settings') as save:
        switch = Switch()
        screen.load_keyboard_switch(switch)
        assert switch.active is True
        save.assert_not_called()
        screen.show_popup.assert_not_called()
        screen.toggle_keyboard(False)  # echtes Umschalten speichert und meldet
        save.assert_called_once()
        screen.show_popup.assert_called_once()


def test_device_info_uses_system_page_only_where_it_exists():
    screen, _ = options_screen()
    screen.go_to_screen = MagicMock()
    screen.manager = SimpleNamespace(has_screen=lambda name: name == 'system_info')
    screen.open_device_info()
    screen.go_to_screen.assert_called_with('system_info')
    screen.manager = SimpleNamespace(has_screen=lambda name: False)  # Android: keine psutil-Seite
    screen.open_device_info()
    screen.go_to_screen.assert_called_with('model')


def test_options_link_directly_to_design_and_without_old_submenus():
    kv = Path('ui/optionsscreen.kv').read_text(encoding='utf-8')
    for target in ('customization_settings', 'transfer', 'changelog', 'version'):
        assert f"go_to_screen('{target}')" in kv
    for old_menu in ("'settings'", "'system'", "'info_menu'"):
        assert old_menu not in kv


def test_design_page_holds_the_background_settings():
    kv = Path('ui/customizationsettingsscreen.kv').read_text(encoding='utf-8')
    assert 'id: background_switch' in kv
    for key in ('background_path', 'cs_creator_background_path', 'cs_sheet_background_path'):
        assert f"show_background_chooser('{key}')" in kv


def test_transfer_has_one_receive_button_for_everything():
    kv = Path('ui/transferscreen.kv').read_text(encoding='utf-8')
    assert kv.count('root.go_to_receive_view(') == 1
    assert 'bundle=True' not in kv


def transfer_screen(view):
    screen = object.__new__(TransferScreen)
    screen.ids = Ids(transfer_sm=SimpleNamespace(current=view))
    screen.back_to_main_transfer = MagicMock()
    return screen


def test_transfer_back_returns_to_choice_before_leaving():
    screen = transfer_screen('receive')
    assert screen.go_back() is True
    screen.back_to_main_transfer.assert_called_once()

    screen = transfer_screen('main')
    app = SimpleNamespace(go_back_screen=MagicMock(return_value=True))
    # Dieselbe App-Klasse wie in go_back holen: patch('kivy.app.App…') löst den Pfad unter Python 3.10
    # über das Attribut des (gemockten) Pakets kivy auf und träfe ein anderes Objekt.
    from kivy.app import App
    with patch.object(App, 'get_running_app', return_value=app):
        assert screen.go_back() is True
    app.go_back_screen.assert_called_once()
    screen.back_to_main_transfer.assert_not_called()


def test_about_page_shows_version_and_credits_apart(tmp_path):
    version = tmp_path / 'version.txt'
    version.write_text('2.0.0-local.1', encoding='utf-8')
    (tmp_path / 'CREDITS.txt').write_text('Code by Example\n\nThanks', encoding='utf-8')
    screen = object.__new__(VersionScreen)
    screen.ids = Ids(version_label=SimpleNamespace(text=''), credits_label=SimpleNamespace(text=''))
    with patch('ui.version_screen.resource_path', return_value=str(version)), \
            patch('ui.version_screen.apply_background'), patch('ui.version_screen.apply_styles_to_widget'):
        screen.on_pre_enter()
    assert screen.ids.version_label.text == '2.0.0-local.1'
    assert screen.ids.credits_label.text == 'Code by Example\n\nThanks'

