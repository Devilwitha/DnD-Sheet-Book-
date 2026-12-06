"""Karteneditor: Spieltauglichkeit prüfen, vor der Übergabe an die Sitzung warnen, Kampfwerkzeuge begrenzen.

Die Regeln stehen in utils/map_playability.py; hier liegt nur die Bedienung.
"""
from utils.map_playability import (ERROR, HINT, SEVERITY_LABELS, WARNING, apply_fix, blocking_issues, check_map)
from utils.map_scale import field_size_m
from utils.map_templates import start_tiles

COMBAT_TOOLS = ('items', 'template')
FIX_LABELS = {'scale': 'Maßstab anpassen (1 Feld = 1,5 m)'}
SEVERITY_COLORS = {ERROR: 'ef5b6b', WARNING: 'f5b942', HINT: '9fc2dd'}


class GameCheckTools:
    """Mixin für MapEditorScreen."""

    def map_level(self):
        atlas = getattr(self, 'atlas', None)
        return atlas.current()['level'] if atlas else 'interior'

    def party_names(self):
        """Helden, die auf dieser Karte stehen dürfen: Sitzung oder vorbereitete Gruppe."""
        names = []
        if getattr(self, 'purpose', '') == 'session':
            gm = getattr(getattr(self, 'app', None), 'game_manager', None)
            if gm is not None and hasattr(gm, 'all_characters'):
                names = [c.name for c in gm.all_characters()]
        elif getattr(self, 'purpose', '') == 'preparation':
            party = getattr(self, '_preparation_party', {}) or {}
            names = [p.get('name') for key in ('offline_players', 'online_players') for p in party.get(key, [])
                     if isinstance(p, dict) and isinstance(p.get('name'), str)]
        return names

    def game_issues(self):
        from utils.data_manager import ENEMY_DATA
        return check_map(self.map_data, self.map_level(), lambda name: name in ENEMY_DATA, self.party_names())

    # ------------------------------------------------------------------ Werkzeuge
    def set_tool(self, tool, *args):
        if tool in COMBAT_TOOLS and self.map_level() != 'interior':
            self.status = ('Gegenstände und Raumvorlagen gehören auf Kampfkarten: oben Stufe „4 Innenräume“ öffnen '
                           'oder anlegen – dort misst ein Feld 1,5 m (5 Fuß).')
            if hasattr(self, '_sync_ui'):
                self._sync_ui()
            return None
        return super().set_tool(tool, *args)

    # ------------------------------------------------------------------ Prüfung
    def check_for_game(self):
        """Knopf „Prüfen“: alle Befunde mit Schnellkorrekturen anzeigen."""
        return self.show_game_check(self.game_issues())

    def show_game_check(self, issues, proceed=None):
        """Befunde anzeigen. proceed: Aktion für „Trotzdem ins Spiel übernehmen“ (bei der Übergabe)."""
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.label import Label
        from kivy.uix.scrollview import ScrollView
        from utils.helpers import create_styled_popup

        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(6))
        scroll = ScrollView(do_scroll_x=False)
        lines = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        lines.bind(minimum_height=lines.setter('height'))
        scroll.add_widget(lines)
        box.add_widget(scroll)

        def text_label(text):
            label = Label(text=text, markup=True, size_hint_y=None, halign='left', valign='top', font_size='15sp')
            label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                       texture_size=lambda w, s: setattr(w, 'height', s[1]))
            return label

        lines.add_widget(text_label(self._game_summary()))
        if not issues:
            lines.add_widget(text_label('[b][color=3cc98a]Spieltauglich:[/color][/b] Keine Probleme gefunden.'))
        for issue in issues:
            color = SEVERITY_COLORS[issue['severity']]
            lines.add_widget(text_label(f"[b][color={color}]{SEVERITY_LABELS[issue['severity']]}:[/color][/b] "
                                        f"{_escape(issue['text'])}"))
        popup = create_styled_popup(title='Spieltauglichkeit der Karte', content=box, size_hint=(0.9, 0.8))
        buttons = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(6))
        buttons.bind(minimum_height=buttons.setter('height'))

        def add_button(text, action):
            button = Button(text=text, size_hint_y=None, height=dp(48))
            button.bind(on_release=lambda *_: action())
            buttons.add_widget(button)

        for fix in dict.fromkeys(i['fix'] for i in issues if i.get('fix')):
            def run_fix(fix=fix):
                popup.dismiss()
                self.fix_game_issue(fix)
                remaining = self.game_issues()
                self.show_game_check(blocking_issues(remaining) if proceed else remaining, proceed)
            add_button(FIX_LABELS.get(fix, fix), run_fix)
        if proceed is not None:
            add_button('Trotzdem ins Spiel übernehmen', lambda: (popup.dismiss(), proceed()))
        add_button('Weiter bearbeiten' if proceed is not None else 'Schließen', popup.dismiss)
        box.add_widget(buttons)
        popup.open()
        self._game_check_popup = popup
        return popup

    def fix_game_issue(self, fix):
        if hasattr(self, '_remember'):
            self._remember()
        self.status = apply_fix(self.map_data, fix)
        self.dirty = True
        if hasattr(self, '_activate'):
            self._activate(reset_view=False)

    def _game_summary(self):
        md = self.map_data or {}
        size = field_size_m(md)
        figures = [t['object'] for t in (md.get('tiles') or {}).values() if isinstance(t, dict) and t.get('object')]
        party = set(self.party_names())
        parts = [f"{md.get('rows', 0)} × {md.get('cols', 0)} Felder"]
        if size is not None:
            parts.append(f'1 Feld = {_metres(size)}')
        parts.append(f'{len(start_tiles(md))} Startfelder')
        parts.append(f'{sum(1 for f in figures if f not in party)} Gegner')
        return ' · '.join(parts)


def _metres(value):
    return (f'{value / 1000:.1f} km' if value >= 1000 else f'{value:.1f} m').replace('.', ',')


def _escape(text):
    return str(text).replace('&', '&amp;').replace('[', '&bl;').replace(']', '&br;')
