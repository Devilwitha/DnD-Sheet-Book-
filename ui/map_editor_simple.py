"""Einfach-Modus des Karteneditors (Mixin): auf Kampfkarten nur die nötigen Werkzeuge.

Alle übrigen Werkzeuge (Zeichnen, Atlas-Stufen, Maßstab, Ebenen) liegen in der Profi-Ansicht (Mehr … › Profi-Ansicht).
Auf Welt-, Regions- und Ortskarten zeigt der Editor immer alle Werkzeuge, weil man dort zeichnet.
Die Wahl wird in den Einstellungen gespeichert.
"""
from kivy.properties import BooleanProperty, ListProperty

from ui.map_editor_panel import TOOLS
from ui.map_editor_placement import ERASE
from ui.map_editor_drawing import is_none_choice

SIMPLE_TOOLS = (('rooms', 'Räume'), ('walls', 'Wände & Türen'), ('ground', 'Boden & Gelände'), ('items', 'Gegenstände'),
                ('enemies', 'Gegner'), ('heroes', 'Helden'), ('start', 'Startfelder'), ('erase', 'Entfernen'),
                ('move', 'Ansicht schieben'))
SIMPLE_TITLES = dict(SIMPLE_TOOLS)
MORE = 'Mehr Werkzeuge …'
LESS = 'Einfache Ansicht'
FULL_LABELS = [label for _key, label in TOOLS]
SIMPLE_LABELS = [label for _key, label in SIMPLE_TOOLS]
WALL_TYPES = ['Wand', 'Tür', 'Verschlossene Tür', 'Geheimtür', 'Optionen']
SIMPLE_HINTS = {
    'rooms': 'Raumvorlage wählen, dann auf die Karte tippen. Figuren bleiben stehen.',
    'walls': 'Art wählen, dann Felder antippen oder darüber ziehen. „Form: Raum“ zieht Wände rundherum. '
             'Eine Geheimtür sehen die Spieler als Wand, bis sie sie finden. „Optionen“: Feld antippen für '
             'Schloss, Falle, Inhalt und Mimic. Wände entfernst du mit „Boden & Gelände“.',
    'ground': 'Material wählen, dann Felder antippen oder darüber ziehen: Steinboden, Holz, Gras, Wasser, Geröll, '
              'Schlamm, Grube … Schwieriges Gelände und Wasser wirken im Spiel. Über eine Wand gemalt, wird sie '
              'wieder zu Boden.',
    'items': 'Gegenstand wählen, dann Felder antippen oder darüber ziehen.',
    'enemies': 'Monster suchen, dann Felder antippen – jedes Antippen setzt einen weiteren Gegner.',
    'heroes': 'Held wählen (Mitspieler oder eigene Charaktere), dann ein Feld antippen. Danach ist gleich der '
              'nächste Held dran; steht ein Held schon, zieht er um.',
    'start': 'Felder antippen, auf denen die Helden beginnen. Die Spielleitung stellt die Helden '
             'vor Spielbeginn darauf auf.',
    'erase': 'Felder antippen oder darüber ziehen: entfernt Gegenstände, Startfelder und Gegner. '
             'Wände entfernt „Wände & Türen“ mit „Boden“.',
    'move': 'Karte mit dem Finger oder der Maus ziehen. Unten mit − und + zoomen, „Einpassen“ zeigt alles.',
}
ON, OFF = (.08, .48, .43, 1), (.19, .25, .29, 1)


class SimpleEditorMode:
    simple_mode = BooleanProperty(True)     # gespeicherte Wahl
    simple_active = BooleanProperty(False)  # Einfach-Modus gerade sichtbar (nur auf Kampfkarten)
    simple_available = BooleanProperty(True)  # Kampfkarte: Umschalter zeigen
    tool_labels = ListProperty(FULL_LABELS)
    _last_item = 'chest'
    _row_mode = None

    # ---- Einstellung ----------------------------------------------------
    def simple_on(self):
        return self.simple_active is True  # nur echtes True (ohne Kivy ist die Eigenschaft ein Platzhalter)

    def simple_wanted(self):
        return self.simple_mode is True

    def load_simple_preference(self):
        try:
            from utils.helpers import load_settings
            self.simple_mode = bool(load_settings().get('editor_simple', True))
        except Exception:
            self.simple_mode = True
        self.simple_active = False  # beim Öffnen neu anwenden (Startwerkzeug „Räume“)

    def set_simple_mode(self, value):
        self.simple_mode = bool(value)
        try:
            from utils.helpers import load_settings, save_settings
            settings = load_settings()
            settings['editor_simple'] = self.simple_wanted()
            save_settings(settings)
        except Exception:
            pass
        self.sync_simple_mode()
        if not self.simple_wanted():
            self.status = 'Alle Werkzeuge sichtbar. „Einfache Ansicht“ blendet sie wieder aus.'

    def sync_simple_mode(self, *_):
        """Nach jeder Änderung (aus _sync_ui): Ansicht, Werkzeugleiste und Hervorhebung abgleichen."""
        interior = self.map_level() == 'interior'
        active = bool(self.simple_wanted()) and interior
        became_active = active and not self.simple_on()
        self.simple_active, self.simple_available = active, interior
        labels = self.simple_labels() if active else FULL_LABELS + ([LESS] if interior else [])
        if list(self.tool_labels) != labels:
            self.tool_labels = labels
        if not getattr(self, '_controls_built', False):
            return
        if not interior and getattr(self, 'tool', '') in ('items', 'template'):
            status = self.status
            self.set_tool('brush')  # Kampfwerkzeuge gibt es nur auf Kampfkarten
            self.status = status
            return  # set_tool hat über _sync_ui schon abgeglichen
        self._fill_tool_row()
        self._sync_wall_types()
        if became_active and self.simple_key() is None:
            self.simple_action('rooms')
        else:
            self._on_tool_changed()

    def simple_labels(self):
        """Werkzeuge der einfachen Ansicht; „Helden“ nur, wenn es Helden zum Platzieren gibt."""
        return [label for key, label in SIMPLE_TOOLS if key != 'heroes' or self.hero_choices()]

    def _fill_tool_row(self):
        """Werkzeugspalte (breite Ansicht); der Umschalter darunter steht im KV."""
        row = self.ids.get('tool_row') if hasattr(self.ids, 'get') else None
        mode = ('simple', bool(self.hero_choices())) if self.simple_on() else 'full'
        if row is None or mode == self._row_mode:
            return
        self._row_mode = mode
        if not hasattr(self, '_simple_buttons'):
            from kivy.factory import Factory
            self._simple_buttons = {}
            for key, title in SIMPLE_TOOLS:
                b = Factory.AtlasButton(text=title, font_size='12sp' if len(title) <= 10 else '11sp')
                b.bind(on_release=lambda _, key=key: self.simple_action(key))
                self._simple_buttons[key] = b
        row.clear_widgets()
        if mode == 'full':
            widgets = list(self._tool_buttons.values())
        else:
            shown = set(self.simple_labels())
            widgets = [b for key, b in self._simple_buttons.items() if SIMPLE_TITLES[key] in shown]
        for widget in widgets:
            row.add_widget(widget)

    def _sync_wall_types(self):
        spinner = self.ids.get('tile_type_spinner') if hasattr(self.ids, 'get') else None
        if spinner is None:
            return
        if not hasattr(self, '_full_tile_types'):
            self._full_tile_types = list(spinner.values)
        wanted = WALL_TYPES if self.simple_on() else self._full_tile_types
        if list(spinner.values) != wanted:
            spinner.values = wanted

    # ---- Werkzeuge ------------------------------------------------------
    def _enemy_picked(self):
        spinner = self.ids.get('enemy_spinner') if hasattr(self.ids, 'get') else None
        text = str(getattr(spinner, 'text', '')).strip()
        return '' if is_none_choice(text) else text

    def _hero_picked(self):
        spinner = self.ids.get('player_spinner') if hasattr(self.ids, 'get') else None
        text = str(getattr(spinner, 'text', '')).strip()
        return '' if is_none_choice(text) else text

    def hero_choices(self):
        """Helden, die auf diese Karte dürfen (Auswahlliste): Mitspieler und eigene Charaktere."""
        spinner = self.ids.get('player_spinner') if hasattr(self.ids, 'get') else None
        if spinner is None or getattr(self, 'purpose', '') == 'library':  # freie Bibliothek: keine Gruppe
            return []
        return [v for v in getattr(spinner, 'values', []) if not is_none_choice(v)]

    def _unplaced_hero(self):
        placed = {t.get('object') for t in (self.map_data.get('tiles') or {}).values() if isinstance(t, dict)}
        return next((name for name in self.hero_choices() if name not in placed), '')

    def simple_key(self):
        tool = getattr(self, 'tool', '')
        if tool == 'template':
            return 'rooms'
        if tool == 'items':
            return {'start': 'start', ERASE: 'erase'}.get(self.item_kind_key, 'items')
        if tool == 'tile':
            if self._hero_picked():
                return 'heroes'
            if self._enemy_picked():
                return 'enemies'
            spinner = self.ids.get('tile_type_spinner') if hasattr(self.ids, 'get') else None
            return 'ground' if getattr(spinner, 'text', '') == 'Boden' else 'walls'
        if tool == 'hand':
            return 'move'
        return None

    def simple_action(self, key):
        """Knopf im Einfach-Modus. „Gegner“ öffnet die Monstersuche jedes Mal neu."""
        if key == 'rooms':
            self.set_tool('template')
        elif key == 'walls':
            spinner = self.ids.get('tile_type_spinner') if hasattr(self.ids, 'get') else None
            if spinner is not None and spinner.text not in WALL_TYPES:
                spinner.text = 'Wand'  # löst choose_tile_type aus
            self.choose_tile_type()
        elif key == 'ground':
            spinner = self.ids.get('tile_type_spinner') if hasattr(self.ids, 'get') else None
            if spinner is not None and spinner.text != 'Boden':
                spinner.text = 'Boden'  # Boden malen; das Material wählt man darunter
            self.choose_tile_type()
        elif key == 'items':
            self.choose_item(self._last_item)
        elif key == 'enemies':
            self.open_enemy_search()
        elif key == 'heroes':
            choices = self.hero_choices()
            if not choices:
                self.status = ('Hier gibt es keine Helden zum Platzieren. Startfelder setzen: Die Spielleitung stellt '
                               'die Helden beim Spielstart auf.')
                return
            spinner = self.ids.get('player_spinner')
            picked = self._hero_picked()
            target = picked if picked in choices else (self._unplaced_hero() or choices[0])
            if spinner.text != target:
                spinner.text = target  # wählt den Helden (choose_placement)
            else:
                self.choose_placement('player_spinner', target)
        elif key == 'start':
            self.choose_item('start')
        elif key == 'erase':
            self.choose_item(ERASE)
        elif key == 'move':
            self.set_tool('hand')
        else:
            return
        if self.simple_key() == key and key != 'enemies':
            self.status = f'{SIMPLE_TITLES[key]}: {SIMPLE_HINTS[key]}'
        self._on_tool_changed()

    def remember_item(self, kind):
        if kind not in ('start', ERASE):
            self._last_item = kind

    def choose_simple_title(self, title):
        """Auswahl im Handy-Menü. True, wenn der Eintrag zum Einfach-Modus gehört."""
        if title in (MORE, LESS):
            self.set_simple_mode(title == LESS)
            spinner = self.ids.get('mobile_tool') if hasattr(self.ids, 'get') else None
            if spinner is not None and spinner.text != self.tool_title:
                spinner.text = self.tool_title  # Menü zeigt wieder das Werkzeug, nicht den Umschalter
            return True
        if not self.simple_on():
            return False
        key = next((k for k, label in SIMPLE_TOOLS if label == title), None)
        if key is None:
            return False
        if key != self.simple_key():  # programmatische Titeländerung: nichts tun
            self.simple_action(key)
        return True

    # ---- Anzeige --------------------------------------------------------
    def current_tool_title(self):
        key = self.simple_key() if self.simple_on() else None
        return SIMPLE_TITLES[key] if key else super().current_tool_title()

    def _on_tool_changed(self, *_):
        key = self.simple_key() if self.simple_on() else None
        for k, b in getattr(self, '_simple_buttons', {}).items():
            b.fill_color = ON if k == key else OFF
        super()._on_tool_changed()

    def filter_inspector(self, wanted):
        if not self.simple_on():
            return wanted
        hidden = set(map(id, getattr(self, '_layer_block', [])))
        wanted = [w for w in wanted if id(w) not in hidden]
        key = self.simple_key()
        if key in (None, 'rooms', 'items'):
            return wanted
        hint = self._simple_hint_label()
        hint.text = SIMPLE_HINTS[key]
        parts = getattr(self, '_tile_parts', {})
        if key in ('walls', 'ground', 'enemies', 'heroes'):
            return [self._tool_heading, hint, *parts.get(key, [])]
        return [self._tool_heading, hint]

    def _simple_hint_label(self):
        label = getattr(self, '_simple_hint', None)
        if label is None:
            from kivy.metrics import dp
            from kivy.uix.label import Label
            label = Label(size_hint_y=None, height=dp(60), font_size='13sp', color=(.72, .8, .81, 1),
                          halign='left', valign='top')
            label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                       texture_size=lambda w, s: setattr(w, 'height', max(dp(40), s[1] + dp(8))))
            self._simple_hint = label
        return label

    # ---- Karte --------------------------------------------------------------
    def _tile_down(self, x, y):
        """Im Einfach-Modus bleibt der gewählte Gegner aktiv: jedes Antippen setzt einen weiteren.
        Nach einem Helden ist gleich der nächste ohne Platz dran."""
        hero = self._hero_picked() if self.simple_on() else ''
        name = '' if hero else (self._enemy_picked() if self.simple_on() else '')
        result = super()._tile_down(x, y)
        heroes = self.ids.get('player_spinner') if hero and hasattr(self.ids, 'get') else None
        if heroes is not None and not self._hero_picked():
            placed = any(isinstance(t, dict) and t.get('object') == hero
                         for t in (self.map_data.get('tiles') or {}).values())
            following = self._unplaced_hero() if placed else ''
            heroes.text = following or hero
            if placed:
                self.status = (f'{hero} steht. Jetzt {following} platzieren.' if following else
                               f'{hero} steht. Alle Helden sind platziert; Held wählen und Feld antippen zum Umstellen.')
            self._on_tool_changed()
            return result
        spinner = self.ids.get('enemy_spinner') if name and hasattr(self.ids, 'get') else None
        if spinner is not None and not self._enemy_picked():
            spinner.text = name  # wählt den Gegner erneut (choose_placement)
            self.status = f'„{name}“ gesetzt. Weitere Felder antippen; anderes Monster über „Gegner“.'
            self._on_tool_changed()
        return result
