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
        hidden = self.hide_unavailable(device_features())
        tile = self.ids.get('keyboard_tile')
        if tile is not None and 'keyboard_tile' not in hidden:
            self.load_keyboard_switch(tile.ids.switch)
        tile = self.ids.get('crash_report_tile')
        if tile is not None:
            self.load_crash_report_switch(tile)

    def load_crash_report_switch(self, tile):
        """Schalter „Fehlerberichte senden“; ausgegraut, solange kein Server eingerichtet ist."""
        from utils import crash_report
        from utils.helpers import load_settings
        available = bool(crash_report.report_url())
        tile.disabled = not available
        if not available:
            tile.subtitle = 'Noch nicht verfügbar: Der Server für Fehlerberichte ist nicht eingerichtet.'
        self._loading_crash_reports = True
        try:
            tile.ids.switch.active = available and bool(load_settings().get(crash_report.SETTING, False))
        finally:
            self._loading_crash_reports = False

    def toggle_crash_reports(self, value):
        if getattr(self, '_loading_crash_reports', False) is True:
            return
        from utils import crash_report
        from utils.helpers import load_settings, save_settings
        settings = load_settings()
        settings[crash_report.SETTING] = bool(value)
        save_settings(settings)

    def hide_unavailable(self, features):
        """Kacheln ohne Funktion auf diesem Gerät ganz entfernen (keine leeren Lücken).

        Kivys ids hält nur schwache Verweise. Eine entfernte Kachel hätte sonst niemanden mehr, der sie hält:
        Die Speicherbereinigung räumt sie weg, und beim nächsten Öffnen wirft ids.<kachel> ReferenceError.
        Darum bleiben entfernte Kacheln (das echte Widget, nicht der Verweis) in _hidden_tiles.
        """
        hidden = getattr(self, '_hidden_tiles', None)
        if hidden is None:
            hidden = self._hidden_tiles = {}
        for tile_id, feature in DEVICE_TILES.items():
            if tile_id in hidden or features.get(feature):
                continue
            tile = self.ids.get(tile_id)
            if tile is None or tile.parent is None:
                continue
            tile = getattr(tile, '__self__', tile)  # wie Widget.add_widget: echtes Widget statt Verweis
            hidden[tile_id] = tile
            tile.parent.remove_widget(tile)
        return hidden

    def open_device_info(self):
        """Ausführliche Systeminfo (Desktop), sonst die einfache Geräteseite."""
        manager = self.manager
        name = 'system_info' if manager is not None and manager.has_screen('system_info') else 'model'
        self.go_to_screen(name)

    def export_logs(self):
        from ui.version_screen import export_logs
        export_logs()

    def report_problem(self):
        """Eigene Beschreibung senden, wenn etwas nicht stimmt (ui/problem_report.py)."""
        from ui.problem_report import open_problem_report
        open_problem_report()

    def open_manual(self):
        """Handbuch als PDF erstellen, speichern und öffnen (ui/manual_export.py)."""
        from ui.manual_export import open_manual
        open_manual(read_app_version())
