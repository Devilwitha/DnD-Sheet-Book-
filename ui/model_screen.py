"""„Gerät und System“: App, Gerät, Bildschirm, Speicher und Netzwerk.

Die Angaben sammelt utils/device_info.py. Langsame Werte (Ordnergrößen,
CPU-Auslastung, Netzwerkadressen) stehen zuerst als „…“ da und werden im
Hintergrund nachgetragen. „Infos kopieren“ legt alles als Text in die
Zwischenablage, etwa für einen Fehlerbericht. Beim Auf- und Zuklappen eines
Klapp-Handys (oder Ändern der Fenstergröße) liest die Seite die Werte neu.
"""
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.screenmanager import Screen

from ui.adaptive import AdaptiveColumns  # noqa: F401  (kv: Spalten der Abschnitte)
from utils import device_info
from utils.helpers import apply_background, apply_styles_to_widget

PENDING = '…'
COPY_TEXT = 'Infos kopieren'


class DeviceInfoScreen(Screen):
    """Gemeinsame Seite für Handy und PC (kv-Regel in modelscreen.kv)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self.sections = []
        self.values = {}
        self._pending_labels = {}
        self._generation = 0
        self._reload = Clock.create_trigger(self._reload_now, 0.4)

    def on_pre_enter(self, *args):
        apply_background(self)
        self.load_info()
        apply_styles_to_widget(self)

    def on_enter(self, *args):
        Window.bind(size=self._on_window_size)

    def on_leave(self, *args):
        Window.unbind(size=self._on_window_size)

    def _on_window_size(self, *_args):
        self._reload()

    def _reload_now(self, *_args):
        self.load_info()
        apply_styles_to_widget(self)

    def view(self):
        """Fensterwerte aus Kivy für device_info.collect."""
        from kivy.metrics import Metrics, dp
        return {'width': Window.width, 'height': Window.height, 'unit': dp(1),
                'density': Metrics.density, 'dpi': Metrics.dpi, 'fontscale': Metrics.fontscale}

    def load_info(self):
        self._generation += 1
        self.sections = device_info.collect(self.view())
        self.values = {}
        self._render()
        pending = device_info.lazy_rows(self.sections)
        if pending:
            threading.Thread(target=self.resolve, args=(self._generation, pending),
                             name='device-info', daemon=True).start()

    def _render(self):
        from kivy.factory import Factory
        container = self.ids.sections
        self._pending_labels = {}
        cards = []
        # Eigenschaften aus kv-Klassen (title, label, value) gibt es erst nach dem Erzeugen.
        for title, rows in self.sections:
            card = Factory.InfoSection()
            card.title = title
            for label, value in rows:
                lazy = isinstance(value, device_info.Lazy)
                pair = Factory.InfoPair()
                pair.label, pair.value = label, PENDING if lazy else value
                if lazy:
                    self._pending_labels[(title, label)] = pair
                card.add_widget(pair)
            cards.append((card, len(rows) + 2))
        container.set_cards(cards)

    def resolve(self, generation, pending):
        """Hintergrund: langsame Werte einzeln berechnen und sofort anzeigen."""
        for key, lazy in pending:
            value = lazy.resolve()
            Clock.schedule_once(lambda _dt, k=key, v=value: self.apply_values(generation, {k: v}))

    def apply_values(self, generation, values):
        if generation != self._generation:
            return  # inzwischen neu geladen
        self.values.update(values)
        for key, value in values.items():
            pair = self._pending_labels.get(key)
            if pair is not None:
                pair.value = value

    def copy_info(self):
        from kivy.core.clipboard import Clipboard
        Clipboard.copy(device_info.as_text(self.sections, self.values, PENDING))
        button = getattr(self.ids, 'copy_button', None)
        if button is not None:
            button.text = 'Kopiert'
            Clock.schedule_once(lambda _dt: setattr(button, 'text', COPY_TEXT), 2)

    def go_back(self):
        self.app.go_back_screen()


class ModelScreen(DeviceInfoScreen):
    """Geräteseite (Android und alle Systeme ohne eigene Systeminfo)."""
