"""Aufstellung vor dem Spiel (Mixin für DMMainScreen).

Nach dem Laden einer neuen Karte stellt die Spielleitung zuerst die mitspielenden Helden auf. Bis sie
„Karte freigeben“ antippt, bekommen die Spieler nur eine leere Karte (Größe, keine Felder) und den Hinweis,
dass aufgestellt wird; ihre Aktionen werden abgelehnt. Was die Helden beim Hin- und Herschieben „gesehen“
hätten, wird beim Freigeben verworfen: Der Nebel beginnt an den endgültigen Plätzen.
"""
import copy

from kivy.properties import BooleanProperty

SETUP_WAIT = 'Die Spielleitung stellt gerade die Helden auf. Die Karte erscheint, sobald sie freigegeben wird.'
SETUP_ACTIONS = ('MOVE_OBJECT', 'PLAYER_ATTACK', 'END_TURN', 'INTERACT_WITH_OBJECT', 'INTERACT', 'USE_ITEM_ACTION',
                 'CAST_SPELL', 'USE_FEATURE')


class MapSetupMixin:
    map_setup = BooleanProperty(False)

    # ---- Zustand --------------------------------------------------------
    def in_map_setup(self):
        return self.map_setup is True  # nur echtes True (ohne Kivy ist die Eigenschaft ein Platzhalter)

    def unplaced_heroes(self):
        gm = self.game_manager
        return [c.name for c in gm.all_characters() if gm.find_object_pos(c.name) is None]

    def begin_map_setup(self):
        """Aufstellung beginnen (die Aufrufer aktualisieren Anzeige und Spieler danach)."""
        gm = self.game_manager
        md = gm.map_data
        if not isinstance(md, dict) or not md.get('tiles'):
            return False
        if not self.in_map_setup():
            self._setup_fog = copy.deepcopy(md.get('fog'))
        self.map_setup = True
        missing = self.unplaced_heroes()
        if missing:
            self.dm_selected_attacker = missing[0]
            self.action_mode = 'place'
            self._map_feedback = f'Aufstellung: Feld antippen, um {missing[0]} aufzustellen.'
        else:
            self.action_mode = 'inspect'
            self._map_feedback = ('Aufstellung: Alle Helden stehen. Zum Umstellen Held antippen, dann Feld; '
                                  'danach „Karte freigeben“.')
        self.log_message('Aufstellung: Die Spieler sehen die Karte erst nach „Karte freigeben“.')
        if hasattr(self, '_feed_lines'):
            self.feed('[b]Aufstellung[/b]: Helden platzieren, dann „Karte freigeben“.')
        return True

    def setup_placed(self, name):
        """Nach dem Aufstellen gleich den nächsten Helden ohne Platz wählen."""
        missing = self.unplaced_heroes()
        if missing:
            self.dm_selected_attacker = missing[0]
            self.action_mode = 'place'
            self._map_feedback = f'{name} steht. Jetzt {missing[0]} aufstellen.'
        else:
            self.action_mode = 'inspect'
            self._map_feedback = f'{name} steht. Alle Helden sind aufgestellt: „Karte freigeben“ antippen.'

    def release_map(self, after=None, confirmed=False):
        """Karte für die Spieler freigeben. Fehlen noch Helden, erst nachfragen."""
        if not self.in_map_setup():
            return after() if after else None
        missing = self.unplaced_heroes()
        if missing and not confirmed:
            return self._confirm_release(missing, after)
        gm = self.game_manager
        md = gm.map_data
        if isinstance(md, dict):
            fog = getattr(self, '_setup_fog', None)
            if fog is None:
                md.pop('fog', None)
            else:
                md['fog'] = fog
        self._setup_fog = None
        if hasattr(gm, 'pop_sightings'):
            gm.pop_sightings()  # Sichtungen beim Umstellen zählen nicht
        self.map_setup = False
        self.action_mode = 'inspect'
        self._map_feedback = ''
        self.log_message('Karte für die Spieler freigegeben.')
        if hasattr(self, '_feed_lines'):
            self.feed('Die Karte ist freigegeben – die Spieler sehen jetzt ihre Umgebung.')
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        return after() if after else None

    def _confirm_release(self, missing, after):
        from kivy.metrics import dp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.label import Label
        from utils.helpers import create_styled_popup
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        text = Label(text=f"{', '.join(missing)} {'steht' if len(missing) == 1 else 'stehen'} noch nicht auf der "
                          'Karte. Trotzdem freigeben?', halign='center', valign='middle')
        text.bind(size=lambda w, s: setattr(w, 'text_size', (s[0], None)))
        box.add_widget(text)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        popup = create_styled_popup(title='Aufstellung', content=box, size_hint=(0.85, None), height=dp(240))

        def release(*_):
            popup.dismiss()
            self.release_map(after, confirmed=True)

        go = Button(text='Freigeben')
        go.bind(on_release=release)
        stay = Button(text='Weiter aufstellen')
        stay.bind(on_release=lambda *_: popup.dismiss())
        row.add_widget(stay)
        row.add_widget(go)
        box.add_widget(row)
        popup.open()
        self._release_popup = popup
        return popup

    # ---- Was die Spieler bekommen ----------------------------------------
    def setup_player_map(self):
        """Leere Karte für die Spieler während der Aufstellung: nur Größe und Bodenbild, keine Felder."""
        md = self.game_manager.map_data or {}
        out = {'rows': md.get('rows'), 'cols': md.get('cols'), 'enemies': [], 'tiles': {},
               'fog': {'explored': [], 'visible': []}}
        if md.get('look'):
            out['look'] = md['look']
        return out

    def setup_initiative_chips(self, bar):
        """Statt der Initiative: je Held ein Knopf (steht / aufstellen), der ihn auswählt."""
        from kivy.metrics import dp
        from kivy.uix.button import Button
        from ui import theme
        gm = self.game_manager
        for hero in gm.all_characters():
            placed = gm.find_object_pos(hero.name) is not None
            selected = hero.name == self.dm_selected_attacker
            chip = Button(text=f"{hero.name}\n{'steht' if placed else 'aufstellen'}", halign='center',
                          font_size='13sp', size_hint_x=None, width=dp(128))
            chip.background_color = (tuple(theme.ACCENT_FILL or (.25, .65, 1, 1)) if selected
                                     else (theme.SUCCESS if placed else theme.GOLD))
            chip.bind(on_release=lambda _, name=hero.name: self.pick_setup_hero(name))
            bar.add_widget(chip)
        if not gm.all_characters():
            from kivy.uix.label import Label
            bar.add_widget(Label(text='Noch keine Helden in der Sitzung.', color=theme.color('MUTED'),
                                 size_hint_x=None, width=dp(300), font_size='14sp'))

    def unplaced_chips(self, bar):
        """Im laufenden Spiel: Helden ohne Platz (z. B. später beigetretene Mitspieler) vorn in der Leiste."""
        from kivy.metrics import dp
        from kivy.uix.button import Button
        from ui import theme
        if not (self.game_manager.map_data or {}).get('tiles'):
            return
        for name in self.unplaced_heroes():
            chip = Button(text=f'{name}\naufstellen', halign='center', font_size='13sp', size_hint_x=None,
                          width=dp(128))
            chip.background_color = (tuple(theme.ACCENT_FILL or (.25, .65, 1, 1)) if name == self.dm_selected_attacker
                                     else theme.GOLD)
            chip.bind(on_release=lambda _, name=name: self.pick_setup_hero(name))
            bar.add_widget(chip)

    def offer_placement(self, name):
        """Mitspieler ist beigetreten: in der Aufstellung auf ein freies Startfeld, sonst gleich zum Platzieren wählen."""
        gm = self.game_manager
        if not (gm.map_data or {}).get('tiles') or gm.find_object_pos(name) is not None:
            return False
        if self.in_map_setup() and gm.place_party_on_starts() and gm.find_object_pos(name) is not None:
            self._map_feedback = f'{name} ist beigetreten und steht auf einem Startfeld.'
            return True
        mode = getattr(self, 'action_mode', 'inspect')
        if self.in_map_setup() and mode == 'place' and getattr(self, 'dm_selected_attacker', None) in self.unplaced_heroes():
            self.log_message(f'{name} ist beigetreten und wartet auf einen Platz.')
            return True  # die Spielleitung stellt gerade jemand anderen auf
        if self.in_map_setup() or mode in ('inspect', 'look'):
            self.dm_selected_attacker = name
            self.action_mode = 'place'
            self._map_feedback = f'{name} ist beigetreten: Feld antippen, um {name} aufzustellen.'
        if hasattr(self, '_feed_lines'):
            self.feed(f'{name} ist beigetreten und steht noch nicht auf der Karte – oben „{name} aufstellen“.')
        return True

    def pick_setup_hero(self, name):
        self.pick_figure(name)  # wählt aus (im Aufstellen: „Platzieren“) und zeigt die Figur
        self._map_feedback = f'Feld antippen, um {name} aufzustellen.'
        self.update_map_view()
