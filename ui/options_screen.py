from kivy.app import App
from kivy.properties import StringProperty
from kivy.uix.screenmanager import Screen

from ui.system_screen import SystemActionsMixin, device_features
from utils.helpers import apply_styles_to_widget, apply_background

# Kacheln, die nur auf manchen Geräten Sinn ergeben (Schlüssel aus device_features).
DEVICE_TILES = {
    'keyboard_tile': 'keyboard',
    'update_tile': 'update',
    'restart_app_tile': 'restart_app',
    'wifi_tile': 'wifi',
    'restart_tile': 'restart',
    'shutdown_tile': 'shutdown',
}


def read_app_version():
    """Erste Zeile von version.txt (ohne Mitwirkende); leer, wenn sie fehlt."""
    try:
        from pathlib import Path
        from utils.helpers import resource_path
        return Path(resource_path('version.txt')).read_text(encoding='utf-8').strip().splitlines()[0]
    except Exception:
        return ''


class OptionsScreen(SystemActionsMixin, Screen):
    """Alle Einstellungen auf einer Seite: Aussehen, Daten, App und Gerät, Info und Hilfe."""
    app_version = StringProperty('')

    def __init__(self, **kwargs):
        super(OptionsScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)
        self.app_version = read_app_version() or '?'
        self.hide_unavailable(device_features())
        tile = self.ids.get('keyboard_tile')
        if tile is not None and tile.parent is not None:
            self.load_keyboard_switch(tile.ids.switch)

    def hide_unavailable(self, features):
        """Kacheln ohne Funktion auf diesem Gerät ganz entfernen (keine leeren Lücken)."""
        for tile_id, feature in DEVICE_TILES.items():
            tile = self.ids.get(tile_id)
            if tile is not None and tile.parent is not None and not features.get(feature):
                tile.parent.remove_widget(tile)

    def open_device_info(self):
        """Ausführliche Systeminfo (Desktop), sonst die einfache Geräteseite."""
        manager = self.manager
        name = 'system_info' if manager is not None and manager.has_screen('system_info') else 'model'
        self.go_to_screen(name)

    def export_logs(self):
        from ui.version_screen import export_logs
        export_logs()
