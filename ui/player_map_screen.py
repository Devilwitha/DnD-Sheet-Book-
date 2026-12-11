from kivy.metrics import dp
from kivy.app import App
from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from utils.helpers import apply_background, apply_styles_to_widget, create_styled_popup
from utils.formats import decode_map
from utils.map_actions import reachable_tiles, action_reason, find_path, chebyshev
from utils.visibility import line_of_sight
from ui.stack_choice import pick_stack_target, single_target_spell, stack_names

MAX_FIGURES = 400



def spell_payload(choice, pos):
    """CAST_SPELL-Nachricht: Zauber, Grad, Ziel; Metamagie und beim Doppelten Zauber das zweite Ziel."""
    payload = {'spell': choice['name'], 'level': choice['level'], 'pos': list(choice.get('first') or pos)}
    if choice.get('metamagic'):
        payload['metamagic'] = choice['metamagic']
    if choice.get('option'):
        payload['option'] = choice['option']  # Variante (Schutz vor Energie, Feuerschild)
    if choice.get('first'):
        payload['twin'] = list(pos)
    if choice.get('ritual'):
        payload['ritual'] = True  # ohne Zauberplatz, nur außerhalb des Kampfs
    return payload

class PlayerMapScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.app = App.get_running_app()
        self.map_data = None
        self.selected_object = None
        self.highlighted_tiles = []
        self.current_turn_name = None
        self.current_turn_pos = None
        self.turn_action_state = {}
        self.is_my_turn = False
        self.action_mode = 'inspect'
        self.interactable_pos = None
        self._map_widget_bound = False
        self._pending = False
        self._feedback = ''
        self.figures = {}
        self.initiative = []
        self.round_number = 0
        self.map_setup = False  # Spielleitung stellt die Helden auf; Karte noch verborgen

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)
        if not self._map_widget_bound:
            self.ids.player_map_grid.bind(on_tile_click=self.handle_tile_click)
            self._map_widget_bound = True
        self.update_ui()

    def reset_session(self):
        self.map_data = None
        self._fog = None
        self.current_turn_name = None
        self.current_turn_pos = None
        self.turn_action_state = {}
        self.is_my_turn = False
        self.action_mode = 'inspect'
        self._pending = False
        self._feedback = ''
        self.figures = {}
        self.initiative = []
        self.round_number = 0
        self.map_setup = False
        self.update_ui()

    def my_position(self):
        name = getattr(self.app.character, 'name', None)
        return next((pos for pos, tile in (self.map_data or {}).get('tiles', {}).items()
                     if name and tile.get('object') == name), None)

    @staticmethod
    def _positions(map_data):
        out = {}
        for pos, tile in ((map_data or {}).get('tiles') or {}).items():
            if isinstance(tile, dict) and tile.get('object'):
                out[tile['object']] = pos
                if tile.get('mount'):  # Reittier unter dem Reiter (core/game_mounts.py)
                    out[tile['mount']] = pos
        return out

    def _map_widget(self):
        ids = getattr(self, 'ids', None)
        try:
            return ids['player_map_grid'] if ids is not None and 'player_map_grid' in ids else None
        except Exception:
            return None

    def fog_view(self):
        """Sicht der Helden laut Spielleitung: sichtbare und erkundete Felder (None = Karte ohne Nebel)."""
        fog = (self.map_data or {}).get('fog')
        if not isinstance(fog, dict) or 'visible' not in fog:
            return None
        return {'mode': 'player', 'visible': {tuple(p) for p in fog['visible']},
                'explored': {tuple(p) for p in fog.get('explored', [])},
                'dim': {tuple(p) for p in fog.get('dim', [])}}

    def set_map_data(self, map_data):
        old_map = self.map_data
        self.map_data = decode_map(map_data)
        self._fog = self.fog_view()
        widget = self._map_widget()
        if widget is not None and old_map:
            before, after = self._positions(old_map), self._positions(self.map_data)
            for name, pos in after.items():
                start = before.get(name)
                if start is not None and start != pos:
                    path = find_path(old_map, start, pos)
                    widget.animate_move(name, path if len(path) >= 2 else [start, pos])
        self.update_ui()

    @staticmethod
    def _clean_figures(raw):
        """Figurendaten vom DM: nur bekannte Felder mit passenden Typen übernehmen."""
        out = {}
        if not isinstance(raw, dict):
            return out
        for name, info in list(raw.items())[:MAX_FIGURES]:
            if not isinstance(name, str) or not isinstance(info, dict) or len(name) > 120:
                continue
            item = {'side': info.get('side') if info.get('side') in ('player', 'enemy', 'ally', 'neutral')
                    else 'neutral'}
            for key in ('hp', 'max_hp', 'ac', 'speed', 'hits'):
                value = info.get(key)
                if isinstance(value, int) and not isinstance(value, bool) and -100000 < value < 100000:
                    item[key] = value
            ratio = info.get('ratio')
            if isinstance(ratio, (int, float)) and not isinstance(ratio, bool):
                item['ratio'] = max(0.0, min(1.0, float(ratio)))
            for key in ('race', 'kind', 'enemy'):
                if isinstance(info.get(key), str):
                    item[key] = info[key][:120]
            if isinstance(info.get('look'), dict):
                item['look'] = {k: v for k, v in list(info['look'].items())[:16]
                                if isinstance(k, str) and isinstance(v, (str, int)) and not isinstance(v, bool)}
            item['down'] = bool(info.get('down'))
            if info.get('away') in ('verbannt', 'Äther'):  # Verbannung, Blinzeln: Figur verblasst
                item['away'] = info['away']
            if isinstance(info.get('conditions'), list):
                item['conditions'] = [c[:60] for c in info['conditions'][:12] if isinstance(c, str)]
            out[name] = item
        return out

    def _show_changes(self, old, new):
        widget = self._map_widget()
        if widget is None or not old:
            return
        from ui import theme
        positions = self._positions(self.map_data)
        for name, info in new.items():
            before, pos = old.get(name), positions.get(name)
            if not before or pos is None:
                continue
            if 'hp' in info and 'hp' in before and info['hp'] != before['hp']:
                change = info['hp'] - before['hp']
                widget.float_text(pos, f'{change:+d}', theme.SUCCESS if change > 0 else theme.DANGER)
                if change < 0:
                    widget.burst(pos, theme.DANGER)
            elif 'ratio' in info and 'ratio' in before and info['ratio'] < before['ratio']:
                widget.float_text(pos, 'Treffer!', theme.DANGER)
                widget.burst(pos, theme.DANGER)
            elif info.get('hits', 0) > before.get('hits', 0):
                # Lebenspunkte anderer Figuren sieht nur die Spielleitung; Spieler sehen nur den Treffer.
                widget.float_text(pos, 'Treffer!', theme.DANGER)
                widget.burst(pos, theme.DANGER)

    def _merge_me(self, figures):
        """Eigene Lebenspunkte und Rüstungsklasse aus dem eigenen Charakter (die Spielleitung sendet sie nicht)."""
        char = getattr(self.app, 'character', None)
        name = getattr(char, 'name', None)
        if name and isinstance(figures.get(name), dict):
            info = dict(figures[name])
            for key, attr in (('hp', 'hit_points'), ('max_hp', 'max_hit_points'), ('ac', 'armor_class')):
                value = getattr(char, attr, None)
                if isinstance(value, int) and not isinstance(value, bool):
                    info[key] = value
            if isinstance(info.get('max_hp'), int):
                from core import conditions
                info['max_hp'] = conditions.max_hp(char)  # Erschöpfung ab Stufe 4: halbiert
            figures[name] = info
        return figures

    def on_character_sync(self):
        """Neuer Charakterstand vom DM: eigene Lebenspunkte auf Karte und Figurenkarte aktualisieren."""
        old = self.figures
        new = self._merge_me(dict(old))
        self._show_changes(old, new)
        self.figures = new
        if getattr(self, 'ids', None) is not None and 'turn_status_label' in self.ids:
            self.update_ui()

    def update_game_state(self, game_state):
        if 'figures' in game_state:
            figures = self._merge_me(self._clean_figures(game_state.get('figures')))
            self._show_changes(self.figures, figures)
            self.figures = figures
        initiative = game_state.get('initiative')
        if isinstance(initiative, list):
            self.initiative = [(e[0], e[1]) for e in initiative[:MAX_FIGURES]
                               if isinstance(e, (list, tuple)) and len(e) == 2 and isinstance(e[1], str)]
        rnd = game_state.get('round')
        if isinstance(rnd, int) and not isinstance(rnd, bool):
            self.round_number = rnd
        self.current_turn_name = game_state.get('current_turn')
        self.turn_action_state = game_state.get('turn_action_state') or {}
        from core import optional_rules
        self.optional_rules = optional_rules.parse(game_state.get('optional_rules'))
        pos = game_state.get('current_turn_pos')
        self.current_turn_pos = tuple(pos) if pos is not None else None
        was_my_turn = getattr(self, 'is_my_turn', False)
        was_setup = getattr(self, 'map_setup', False)
        self.map_setup = game_state.get('map_setup') is True
        if was_setup and not self.map_setup and not self._pending:
            self._feedback = ''  # Hinweis „stellt gerade auf“ gilt nicht mehr
        self.is_my_turn = bool(self.current_turn_name and self.app.character and not self.map_setup and
                               self.current_turn_name == self.app.character.name)
        if self.exploring:
            if not getattr(self, '_roaming', False):  # Erkunden beginnt: Antippen läuft dorthin
                self._roaming = True
                if not self.is_down():
                    self.action_mode = 'move'
        elif not self.is_my_turn:
            self._roaming = False
            self.action_mode = 'inspect'
        elif not was_my_turn:
            self._roaming = False
            # Neuer eigener Zug: die alte Meldung („Zug beendet …“) gehört zum letzten Zug.
            if not self._pending:
                self._feedback = ''
            if self.action_mode == 'inspect' and not self.is_down():
                # Zu Beginn des eigenen Zugs gleich „Bewegen“: Antippen eines Feldes läuft dorthin.
                self.action_mode = 'move'
        self.update_ui()

    @property
    def exploring(self):
        """Erkunden: Karte da, kein Kampf, keine Aufstellung – die eigene Figur geht frei (Host prüft den Weg)."""
        return bool(getattr(self, 'map_data', None) and not getattr(self, 'current_turn_name', None)
                    and not getattr(self, 'map_setup', False)
                    and getattr(getattr(self, 'app', None), 'character', None) is not None)

    def show_turn_popup(self):
        # The persistent status bar announces the turn without blocking map touches.
        self.update_ui()

    def update_ui(self):
        self.update_turn_status_ui()
        self.update_map_widget()
        self.refresh_hud()

    def refresh_hud(self):
        ids = getattr(self, 'ids', None)
        if ids is None or 'my_figure_card' not in ids:
            return
        name = getattr(self.app.character, 'name', None)
        ids['my_figure_card'].show(name, self.figures.get(name) or ({'side': 'player'} if name else None),
                                   self.turn_action_state, active=self.is_my_turn)
        if 'round_label' in ids:
            ids['round_label'].text = ('Auf-\nstellung' if getattr(self, 'map_setup', False) else
                                       f'Runde\n[size=24sp]{self.round_number or 1}[/size]' if self.current_turn_name
                                       else 'Vor dem\nKampf')
        if 'initiative_bar' in ids:
            from ui.game_hud import InitiativeChip
            bar = ids['initiative_bar']
            bar.clear_widgets()
            for roll, figure in self.initiative:
                bar.add_widget(InitiativeChip(figure, roll, self.figures.get(figure),
                                              active=figure == self.current_turn_name, selected=figure == name))

    def zoom_map(self, factor):
        widget = self._map_widget()
        if widget is None:
            return
        if factor is None:
            widget.reset_view()
        else:
            widget.zoom_by(factor)

    def update_turn_status_ui(self):
        if 'turn_status_label' not in self.ids:
            return
        pos = self.my_position()
        if getattr(self, 'map_setup', False):
            status = 'Die Spielleitung stellt gerade die Helden auf. Die Karte erscheint, sobald sie freigegeben wird.'
        elif not self.map_data:
            status = 'Die Spielleitung muss zuerst eine Karte laden.'
        elif pos is None:
            status = 'Deine Figur fehlt auf der Karte. Die Spielleitung kann sie platzieren.'
        elif not self.current_turn_name:
            status = ('Erkunden: Tippe ein Feld an, dann geht deine Figur dorthin. Der Kampf beginnt, wenn die '
                      'Spielleitung Initiative würfelt.')
        elif self.is_my_turn and self.is_down():
            status = ('Du bist K.O. (0 TP) | Todesrettungswurf gewürfelt: Zug beenden'
                      if self.turn_action_state.get('death_save_done')
                      else 'Du bist K.O. (0 TP) | Todesrettungswurf würfeln, dann Zug beenden')
        elif self.is_my_turn and self.turn_action_state.get('surprised'):
            status = 'Dein Zug | Überrascht: Du setzt diesen Zug aus. Bitte Zug beenden.'
        elif self.is_my_turn:
            state = self.turn_action_state
            attacks = state.get('attacks_left', 0)
            status = (f"Dein Zug | Bewegung: {state.get('movement_left', 0)} Felder | Angriffe: {attacks}"
                      + (f" + {state['bonus_attacks']} Bonus" if state.get('bonus_attacks') else '')
                      + (' + 1 Hast' if state.get('haste_attacks') else '')
                      + (' | Bonusaktion verbraucht' if state.get('bonus_used') else ''))
        else:
            status = f'Am Zug: {self.current_turn_name}'
        from core import environment
        if self.map_data and environment.weather(self.map_data) and not getattr(self, 'map_setup', False):
            status += f' | Wetter: {environment.weather_short(self.map_data)}'
        self.ids.turn_status_label.text = status
        down = self.is_down()
        active = self.is_my_turn and pos is not None and not self._pending
        roam = self.exploring and pos is not None and not self._pending
        self.ids.move_button.disabled = (not roam and (not active or self.turn_action_state.get('movement_left', 0) <= 0)
                                         ) or down
        self.ids.attack_button.disabled = not active or down or not self.can_attack()
        self.ids.interact_button.disabled = not active or down
        self._update_spell_button(active, down)
        if 'feature_button' in self.ids:
            self.ids.feature_button.disabled = not active or down
        if 'item_button' in self.ids:
            # K.O.: Aus „Gegenstand“ wird der Todesrettungswurf (würfelt der DM-Host).
            self.ids.item_button.text = 'Todesrettungswurf' if down else 'Gegenstand'
            self.ids.item_button.disabled = not active or (down and bool(self.turn_action_state.get('death_save_done')))
        self.ids.end_turn_button.disabled = not self.is_my_turn or self._pending
        try:
            from ui import theme
            active_color = tuple(theme.ACCENT_FILL)
        except Exception:
            active_color = (0.25, 0.65, 1, 1)
        for ident, mode in (('move_button', 'move'), ('attack_button', 'attack'), ('interact_button', 'interact'),
                            ('item_button', 'item'), ('spell_button', 'spell'), ('feature_button', 'feature')):
            if ident in self.ids:
                self.ids[ident].background_color = active_color if mode == self.action_mode else (1, 1, 1, 1)
        choice = getattr(self, '_item_choice', None) or {}
        instructions = {'inspect': 'Aktion wählen oder eine Figur antippen.',
                        'move': 'Bewegen: Ein markiertes Feld antippen.',
                        'attack': 'Angreifen: Eine rot markierte Zielfigur antippen.',
                        'interact': 'Benutzen: grün markierte Tür oder Gegenstand daneben antippen (Truhe, Regal, '
                                    'Beute …).',
                        'item': f"{choice.get('name', 'Gegenstand')}: Zielfeld antippen.",
                        'spell': f"{(getattr(self, '_spell_choice', None) or {}).get('name', 'Zauber')}: Ziel antippen "
                                 '(Kegel und Linie: Richtung).',
                        'feature': f"{(getattr(self, '_feature_choice', None) or {}).get('name', 'Fähigkeit')}: "
                                   'Verbündeten antippen.'}
        hint = instructions.get(self.action_mode, '')
        spell = (getattr(self, '_spell_choice', None) or {}).get('name')
        if self.action_mode == 'spell' and spell and not self._feedback:
            from core import spells
            if spells.target_side(spell) and not self.spell_targets(pos):  # z. B. Tür zu: nicht stumm bleiben
                hint = spells.no_target_text(spell)
        if self.action_mode == 'interact' and self.is_my_turn and not self._feedback and not self.use_targets(pos):
            hint = 'Benutzen: Daneben ist nichts. Grün markiert wäre eine Tür, eine Truhe oder ein Hebel.'
        self.ids.action_hint.text = self._feedback or hint

    def can_attack(self):
        """Angriff möglich: Angriffe der Aktion, Bonusschläge (Kampfkünste, Schlaghagel) oder der Angriff durch Hast."""
        state = self.turn_action_state or {}
        return (state.get('attacks_left', 0) > 0 or state.get('bonus_attacks', 0) > 0
                or state.get('horde_attacks', 0) > 0 or state.get('haste_attacks', 0) > 0)

    def attack_targets(self, pos):
        """Gegnerfiguren in Reichweite (Reichweite prüft der DM verbindlich; hier nur Anzeige)."""
        if pos is None or not self.is_my_turn or not self.can_attack():
            return []
        reach = 1
        try:
            from core.rules import weapon_profile
            unarmed = self.turn_action_state.get('attacks_left', 0) <= 0  # nur noch Bonusschläge
            reach = weapon_profile(self.app.character, 'Unbewaffneter Schlag' if unarmed else None)['range']
        except Exception:
            pass
        out = []
        for name, other in self._positions(self.map_data).items():
            info = self.figures.get(name) or {}
            if (info.get('side', 'enemy' if '#' in name else 'neutral') == 'enemy' and chebyshev(pos, other) <= reach
                    and line_of_sight(self.map_data, pos, other)):
                out.append(other)
        return out

    def spell_targets(self, pos):
        """Figuren, die der gewählte Zauber mit Einzelziel erreicht (in Reichweite und Sicht; nur Anzeige, der DM
        prüft verbindlich). Flächenzauber: keine Markierung."""
        from core import combat, spells
        name =(getattr(self, '_spell_choice', None) or {}).get('name')
        side = spells.target_side(name)
        if pos is None or side is None or not self.is_my_turn:
            return []
        reach = {'range': spells.EFFECTS[name].get('range', 1)}
        sides = {'foes': ('enemy',), 'allies': ('player', 'ally')}.get(side)
        out = []
        for figure, other in self._positions(self.map_data).items():
            info = self.figures.get(figure) or {}
            if sides and info.get('side', 'enemy' if '#' in figure else 'neutral') not in sides:
                continue
            if combat.in_range(pos, other, reach) and line_of_sight(self.map_data, pos, other):
                out.append(other)
        return out

    def use_targets(self, pos):
        """Felder neben der eigenen Figur, die „Benutzen“ anspricht (Tür, Truhe, Hebel …): grüne Kreise."""
        if pos is None or not self.is_my_turn or self.action_mode != 'interact':
            return []
        from core import map_look
        fog = getattr(self, '_fog', None) or {}
        seen = set(fog.get('visible') or ()) | set(fog.get('explored') or ()) if fog else None
        return map_look.use_tiles(self.map_data, pos, seen=seen)

    def move_profile(self):
        """Bewegungsprofil der eigenen Figur (Fliegen, Schwimmen …) für dieselben Wegkosten wie beim DM."""
        character = getattr(self.app, 'character', None)
        if character is None:
            return None
        from core import optional_rules
        through = optional_rules.through_tiles(self.map_data, (self.turn_action_state or {}).get('pass_through'))
        ride = (self.turn_action_state or {}).get('ride_profile')
        if (self.turn_action_state or {}).get('riding') and isinstance(ride, str):
            out = {key: True for key in ride.split()}  # beritten: Wege des Reittiers (core/game_mounts.py)
        else:
            from core import terrain
            try:
                from core import environment
                out = terrain.profile_for(character, weather=environment.weather(self.map_data))
            except (AttributeError, TypeError, ValueError):
                return None
        if through and getattr(self, 'is_my_turn', False):
            out['through'] = through  # Überrennen, Durchschlüpfen: einmal durch das Feld des Gegners
        return out

    def update_map_widget(self):
        pos = self.my_position()
        self.highlighted_tiles = list(reachable_tiles(self.map_data, pos,
            self.turn_action_state.get('movement_left', 0), self.move_profile()))             if self.action_mode == 'move' and self.is_my_turn else []
        targets = self.attack_targets(pos) if self.action_mode in ('move', 'attack') else []
        if self.action_mode == 'spell':  # Feuerpfeil: Gegner in Sicht und Reichweite rot markieren
            targets = self.spell_targets(pos)
        self.ids.player_map_grid.set_data(self.map_data, self.highlighted_tiles, self.current_turn_pos, selected_pos=pos,
                                          figures=self.figures, target_tiles=targets,
                                          fog=getattr(self, '_fog', None), look_tiles=self.use_targets(pos))

    def select_action(self, mode):
        if self._pending:
            return
        roam = self.exploring and mode in ('move', 'inspect')
        if not (self.is_my_turn or roam) or self.my_position() is None:
            self.update_ui()
            return
        self.action_mode = mode
        self._feedback = ''
        self.update_ui()

    def handle_tile_click(self, instance, touch, row, col):
        if getattr(touch, 'button', 'left') in ('left', None):
            self.on_tile_click(row, col)

    def on_tile_click(self, row, col):
        tile = (self.map_data or {}).get('tiles', {}).get((row, col))
        if not tile or self._pending:
            return
        roam = self.exploring and self.action_mode == 'move' and not tile.get('object') and not self.is_down()
        if not roam and (self.action_mode == 'inspect' or not self.is_my_turn):
            from core import map_look
            self._feedback = (f"{tile['object']} auf {tile['mount']}" if tile.get('object') and tile.get('mount')
                              else tile.get('object') or map_look.describe(tile, dm=False))
            self.update_ui()
            return
        pos = self.my_position()
        if pos is None:
            self.update_ui()
            return
        me = self.app.character.name
        if self.action_mode == 'move' and tile.get('object') and (row, col) in self.attack_targets(pos):
            pick_stack_target(tile, me, lambda target: self.open_attack_popup(target, pos, (row, col)))
        elif self.action_mode == 'move':
            self._send('MOVE_OBJECT', {'name': self.app.character.name, 'to_pos': [row, col]})
        elif self.action_mode == 'attack':
            target = tile.get('object')
            if not target or target == me:
                self.show_action_result('Wähle eine andere Figur als Angriffsziel.')
            else:
                pick_stack_target(tile, me, lambda chosen: self.open_attack_popup(chosen, pos, (row, col)))
        elif self.action_mode == 'interact':
            from core import map_look, objects
            options = objects.choices(tile, can_use=map_look.plain_usable(tile, dm=False), who=me)
            options += self._figure_options(tile, me)
            if objects.needs_choice(options):  # Schloss knacken, aufbrechen, zerschlagen
                from ui.object_menu import open_object_menu
                open_object_menu(options, lambda key: self._pick_object_option((row, col), key))
            else:
                self._send('INTERACT_WITH_OBJECT', {'pos': [row, col]})
        elif self.action_mode == 'item' and getattr(self, '_item_choice', None):
            choice = self._item_choice
            self._aim(tile, True, lambda extra: self._send('USE_ITEM_ACTION', {
                'index': choice['index'], 'name': choice['name'], 'pos': [row, col], **extra}))
        elif self.action_mode == 'spell' and getattr(self, '_spell_choice', None):
            choice = self._spell_choice
            if choice.get('metamagic') == 'twinned' and 'first' not in choice:
                choice['first'] = [row, col]
                self._feedback = 'Doppelter Zauber: jetzt das zweite Ziel antippen.'
                self.update_ui()
                return
            ask = 'first' not in choice and single_target_spell(choice.get('name'))
            self._aim(tile, ask, lambda extra: self._send('CAST_SPELL', {**spell_payload(choice, [row, col]), **extra}))
        elif self.action_mode == 'feature' and getattr(self, '_feature_choice', None):
            choice = self._feature_choice
            self._aim(tile, choice.get('target') in ('foe', 'ally'), lambda extra: self._send('USE_FEATURE', {
                'feature': choice['key'], 'option': choice['option'], 'pos': [row, col], **extra}))

    def _aim(self, tile, ask, send):
        """Gespann auf dem Zielfeld (core/game_mounts.py): erst fragen, ob Reiter oder Reittier gemeint ist, dann
        senden (mit 'focus')."""
        def go(extra):
            send(extra)
            self.action_mode = 'inspect'
            self.update_ui()
        self.action_mode = 'inspect'
        if ask and stack_names(tile):
            pick_stack_target(tile, None, lambda name: go({'focus': name}), verb='meinen')
        else:
            go({})

    def _figure_options(self, tile, me):
        """Befreien und Grünschleim abkratzen bei der Figur auf dem Feld (der DM prüft, ob es geht)."""
        from core import conditions, hazards, objects
        name = tile.get('object') if isinstance(tile, dict) else None
        labels = ((getattr(self, 'figures', None) or {}).get(name) or {}).get('conditions') or [] if name else []
        out = []
        if any(text.startswith(conditions.CONDITIONS['restrained'][0]) for text in labels):
            out.append((objects.FREE, 'Befreien' if name == me else f'{name} befreien'))
        if any(text.startswith(conditions.CONDITIONS[hazards.SLIMED][0]) for text in labels):
            out.append((objects.SCRAPE, 'Grünschleim abkratzen' if name == me else f'Grünschleim von {name} abkratzen'))
        return out

    def _pick_object_option(self, pos, key):
        """Benutzen-Menü: Beim Zielen mit einem Geschütz fragt ein zweites Fenster nach dem Ziel (core/siege.py)."""
        from core import objects, siege
        row, col = pos
        if key != objects.AIM:
            self._send('INTERACT_WITH_OBJECT', {'pos': [row, col], 'option': key})
            return
        me = self.app.character.name if getattr(self.app, 'character', None) else None
        found = siege.targets(self.map_data, (row, col), exclude=(me,) if me else ())
        if not found:
            self.show_action_result('Kein Ziel in Reichweite und Sicht.')
            return
        from ui.object_menu import open_object_menu
        open_object_menu([(t, f'{t} ({d * 1.5:g} m)') for t, d in found[:12]],
                         lambda target: self._send('INTERACT_WITH_OBJECT', {'pos': [row, col], 'option': key,
                                                                            'target': target}),
                         title='Ziel wählen')

    def _send(self, kind, payload):
        if self._pending:
            return
        from uuid import uuid4
        from kivy.clock import Clock
        request_id = uuid4().hex
        sent = self.app.network_manager.send_to_dm(kind, {**payload, 'request_id': request_id})
        if sent is False:
            self.show_action_result('Nicht verbunden. Bitte erneut der Sitzung beitreten.')
            return
        self._pending = request_id
        if kind in ('PLAYER_ATTACK', 'CAST_SPELL'):
            self._face_react('attack')
        def expire(_):
            if self._pending == request_id:
                self.show_action_result('Keine Bestätigung vom DM. Bitte den aktuellen Spielstand prüfen, bevor du die Aktion erneut ausführst.', request_id)
        Clock.schedule_once(expire, 15)
        self._feedback = 'Warte auf die Spielleitung …'
        self.update_ui()

    def _face_react(self, kind):
        """Mimik im eigenen Bild der Figurenkarte (z. B. 'attack' beim Angreifen und Zaubern)."""
        ids = getattr(self, 'ids', None)
        card = ids.get('my_figure_card') if hasattr(ids, 'get') else None
        if card is not None and hasattr(card, 'react'):
            card.react(getattr(getattr(self.app, 'character', None), 'name', None), kind)

    def show_action_result(self, message, request_id=None):
        if request_id and self._pending and request_id != self._pending:
            return
        self._pending = False
        self._feedback = action_reason(str(message))
        self.update_ui()

    def open_attack_popup(self, enemy_name, player_pos=None, enemy_pos=None):
        from kivy.uix.scrollview import ScrollView
        outer = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(8))
        scroll = ScrollView(do_scroll_x=False)
        content = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(8))
        content.bind(minimum_height=content.setter('height'))
        scroll.add_widget(content)
        outer.add_widget(scroll)
        label = Label(text=f'{self.app.character.name} greift {enemy_name} an.\nDer DM-Host rechnet deinen Angriffsbonus hinzu.', size_hint_y=None, height=dp(64))
        label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        content.add_widget(label)
        chosen = self._attack_option_widgets(content)
        auto = Button(text='Angriff automatisch würfeln', size_hint_y=None, height=dp(52))
        content.add_widget(auto)
        roll = TextInput(hint_text='Eigener W20: 1–20, ohne Bonus', multiline=False, size_hint_y=None, height=dp(48))
        damage = TextInput(hint_text='Waffenschaden (leer = automatisch)', multiline=False, size_hint_y=None, height=dp(48))
        content.add_widget(roll)
        content.add_widget(damage)
        manual = Button(text='Manuelle Würfe senden', size_hint_y=None, height=dp(48))
        content.add_widget(manual)
        error = Label(text='', size_hint_y=None, height=dp(44))
        error.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        content.add_widget(error)
        close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
        outer.add_widget(close)
        popup = create_styled_popup(title=f'Angriff auf {enemy_name}', content=outer, size_hint=(0.95, 0.85))
        def send_auto(*args):
            popup.dismiss()
            self._send('PLAYER_ATTACK', {'type': 'auto', 'enemy_name': enemy_name, 'options': chosen()})
        def send_manual(*args):
            try:
                a = int(roll.text)
                d = int(damage.text) if damage.text.strip() else None
                if not 1 <= a <= 20 or (d is not None and not 0 <= d <= 1000):
                    raise ValueError
            except ValueError:
                error.text = 'W20: 1–20. Schaden: leer oder 0–1000.'
                return
            popup.dismiss()
            self._send('PLAYER_ATTACK', {'type': 'dice', 'enemy_name': enemy_name, 'd20': a, 'damage': d,
                                         'options': chosen()})
        auto.bind(on_release=send_auto)
        manual.bind(on_release=send_manual)
        close.bind(on_release=popup.dismiss)
        popup.open()

    def _attack_option_widgets(self, content):
        """Umschalter für Göttlichen Schlag, Lähmschlag, Rücksichtslos und Inspiration. Liefert eine Funktion,
        die die gewählten Optionen als Dict zurückgibt."""
        from kivy.uix.togglebutton import ToggleButton
        from core import class_features
        offered = class_features.attack_options(self.app.character)
        widgets = {}
        self._attack_toggles = widgets
        if offered.get('smite'):
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
            row.add_widget(Label(text='Göttlicher Schlag', size_hint_x=0.4))
            for level in offered['smite'][:4]:
                button = ToggleButton(text=f'Grad {level}', group=f'smite-{id(content)}')
                button.smite = level
                row.add_widget(button)
                widgets.setdefault('smite', []).append(button)
            content.add_widget(row)
        state = self.turn_action_state or {}
        if offered.get('open_hand') and state.get('attacks_left', 0) <= 0 and state.get('flurry_left', 0) > 0:
            from core.subclasses import OPEN_HAND
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
            row.add_widget(Label(text='Offene Hand', size_hint_x=0.3))
            for kind, label in OPEN_HAND.items():
                button = ToggleButton(text=label, group=f'hand-{id(content)}')
                button.hand = kind
                row.add_widget(button)
                widgets.setdefault('open_hand', []).append(button)
            content.add_widget(row)
        for key, text in (('stun', 'Lähmschlag (1 Ki)'), ('reckless', 'Rücksichtsloser Angriff'),
                          ('hurl', 'Durch die Hölle schleudern (10W10)'),
                          ('inspiration', 'Inspiration einsetzen (Vorteil)')):
            if offered.get(key):
                button = ToggleButton(text=text, size_hint_y=None, height=dp(48))
                widgets[key] = button
                content.add_widget(button)
        if widgets:
            note = Label(text='Zusatzschaden (Hinterhältiger Angriff, Göttlicher Schlag) würfelt der DM-Host.',
                         size_hint_y=None, height=dp(40), font_size='13sp')
            note.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
            content.add_widget(note)

        def chosen():
            out = {}
            for button in widgets.get('smite', []):
                if button.state == 'down':
                    out['smite'] = button.smite
            for button in widgets.get('open_hand', []):
                if button.state == 'down':
                    out['open_hand'] = button.hand
            for key in ('stun', 'reckless', 'hurl', 'inspiration'):
                if key in widgets and widgets[key].state == 'down':
                    out[key] = True
            return out
        return chosen

    def choose_feature_action(self):
        """Klassenaktion wählen; Handauflegen und Bardeninspiration brauchen danach ein Ziel."""
        if self._pending or not self.is_my_turn or self.my_position() is None or self.is_down():
            self.update_ui()
            return None
        from ui.feature_picker import open_feature_picker

        def picked(entry):
            self._feature_choice = entry
            if entry['target']:
                self.select_action('feature')
            else:
                self._send('USE_FEATURE', {'feature': entry['key'], 'option': entry['option']})
        return open_feature_picker(self.app.character, self.turn_action_state, picked,
                                   rules=getattr(self, 'optional_rules', ()))

    def end_turn(self):
        if self.is_my_turn:
            self._send('END_TURN', {})

    def interact(self):
        self.select_action('interact')

    def is_down(self):
        """Eigene Figur bei 0 TP (laut Spielstand des DM, sonst laut eigenem Charakter)."""
        name = getattr(self.app.character, 'name', None)
        info = self.figures.get(name) if name else None
        if isinstance(info, dict) and 'down' in info:
            return bool(info['down'])
        try:
            return int(getattr(self.app.character, 'hit_points', 1)) <= 0
        except (TypeError, ValueError):
            return False

    def choose_item_action(self):
        """Zauberstab, Wurfgegenstand, Heilerset …: Gegenstand wählen, dann das Zielfeld antippen."""
        if self._pending or not self.is_my_turn or self.my_position() is None:
            self.update_ui()
            return
        if self.is_down():
            self.app.request_character_action('death_save')
            return
        from ui.item_action_picker import needs_target, open_item_action_picker

        def picked(entry):
            self._item_choice = {'index': entry['index'], 'name': entry['name']}
            if needs_target(entry['action']):
                self.select_action('item')
            else:
                self._send('USE_ITEM_ACTION', {'index': entry['index'], 'name': entry['name']})
        return open_item_action_picker(self.app.character, picked)

    def choose_spell_action(self):
        """Zauber wählen, dann das Ziel antippen (Zauber um die eigene Figur gehen sofort los). Außerhalb des
        eigenen Zugs nur Reaktionszauber (Gegenzauber, Federfall)."""
        if self._pending or self.my_position() is None or self.is_down():
            self.update_ui()
            return None
        from core import spells
        from ui.spell_picker import open_spell_picker
        reactions_only = not self.is_my_turn

        def picked(choice):
            self._spell_choice = choice
            if spells.needs_target(choice['name']):
                self.select_action('spell')
            else:
                pos = self.my_position()
                self._send('CAST_SPELL', spell_payload(choice, list(pos)))
        return open_spell_picker(self.app.character, picked, reactions_only=reactions_only)

    def _update_spell_button(self, active, down):
        """„Zauber“ nur für Figuren mit Kampfzaubern; sonst bleibt die Leiste wie bisher."""
        button = getattr(self, '_spell_button', None)
        if button is None:
            proxy = self.ids.get('spell_button')
            if proxy is None:
                return
            # ids halten nur schwache Verweise: ohne eigenen Verweis räumt Kivy den abgenommenen Knopf weg
            button = self._spell_button = getattr(proxy, '__self__', proxy)
        from core import spells
        try:
            entries = spells.castable(self.app.character) if self.app.character is not None else []
        except Exception:
            entries = []
        grid = self.ids.action_grid
        if entries and button.parent is None:
            grid.add_widget(button, index=len(grid.children) - 2)
        elif not entries and button.parent is not None:
            grid.remove_widget(button)
        state = self.turn_action_state
        bonus_ready = not state.get('bonus_used') and any(e['effect'].get('bonus') and e['slots'] for e in entries)
        action_ready = not state.get('action_used') and state.get('attacks_left', 0) > 0
        reaction_ready = any(e['effect'].get('reaction') and e['slots'] for e in entries)
        if not active and not self.is_my_turn and not self._pending and self.my_position() is not None:
            button.disabled = down or not reaction_ready  # Gegenzauber, Federfall im Zug eines anderen
            return
        button.disabled = not active or down or (not action_ready and not bonus_ready and not reaction_ready)

    def go_back(self):
        self.manager.current = 'player_sheet'
