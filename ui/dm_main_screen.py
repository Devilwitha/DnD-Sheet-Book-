from kivy.metrics import dp
import json
import random
import os
import sqlite3
from kivy.app import App
from kivy.uix.screenmanager import Screen
from kivy.uix.popup import Popup
from kivy.uix.label import Label
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.clock import Clock
from queue import Empty

from core import conditions
from core.character import Character
import copy
from core.enemy import Enemy, enemy_from_data
from utils.formats import decode_map, encode_map, decode_session, encode_session
from utils.storage import read_json, atomic_write_json, safe_save_path
from core.game_manager import GameManager
from utils.helpers import apply_background, apply_styles_to_widget, create_styled_popup, get_user_saves_dir
from utils.non_ui_helpers import roll_dice
from utils.map_actions import reachable_tiles, action_reason, attack_result_text, furniture_label
from utils.map_templates import item_hidden, item_key, tile_blocks
from functools import partial
from utils.data_manager import ENEMY_DATA
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from ui.archive_controller import ArchiveController
from ui.stack_choice import pick_stack_target, single_target_spell, stack_names
from ui.character_authority import CharacterAuthority
from ui.dm_map_setup import MapSetupMixin, SETUP_ACTIONS, SETUP_WAIT
from ui.character_approval import ask_dm, character_summary

class DMMainScreen(MapSetupMixin, CharacterAuthority, ArchiveController, Screen):
    def add_offline_player_popup(self):
        # Popup für neuen Offline-Spieler mit RK, Angriffsbonus, Übungsbonus, Schaden
        content = BoxLayout(orientation='vertical', spacing=10, padding=10)
        name_input = TextInput(hint_text="Name", multiline=False)
        ac_input = TextInput(hint_text="Rüstungsklasse (RK)", multiline=False, input_filter='int')
        attack_bonus_input = TextInput(hint_text="Angriffsbonus", multiline=False, input_filter='int')
        proficiency_input = TextInput(hint_text="Übungsbonus", multiline=False, input_filter='int')
        damage_input = TextInput(hint_text="Schaden (z.B. 2d4)", multiline=False)
        add_btn = Button(text="Hinzufügen")
        cancel_btn = Button(text="Abbrechen")
        btn_box = BoxLayout(orientation='horizontal', spacing=10)
        btn_box.add_widget(add_btn)
        btn_box.add_widget(cancel_btn)
        content.add_widget(Label(text="Neuen Offline-Spieler anlegen:"))
        content.add_widget(name_input)
        content.add_widget(ac_input)
        content.add_widget(attack_bonus_input)
        content.add_widget(proficiency_input)
        content.add_widget(damage_input)
        content.add_widget(btn_box)
        popup = create_styled_popup(title="Offline-Spieler hinzufügen", content=content, size_hint=(0.5, 0.7))

        def on_add(instance):
            name = name_input.text.strip()
            try:
                ac = int(ac_input.text.strip())
            except Exception:
                ac = 10
            try:
                attack_bonus = int(attack_bonus_input.text.strip())
            except Exception:
                attack_bonus = 0
            try:
                proficiency = int(proficiency_input.text.strip())
            except Exception:
                proficiency = 2
            damage = damage_input.text.strip() or "1d8"
            if not name or self.game_manager.get_character_or_enemy_by_name(name):
                self.log_message("Name darf nicht leer sein!")
                return
            from utils.formats import validate_attacks
            try:
                attacks = validate_attacks([{'name': 'Angriff', 'damage': damage}])
                if not 0 <= ac <= 100 or not -100 <= attack_bonus <= 100 or not 0 <= proficiency <= 20:
                    raise ValueError('Werte außerhalb der erlaubten Grenzen')
            except ValueError:
                self.log_message('Ungültige Kampfwerte oder Würfelangabe.')
                return
            char = Character(name, race='', char_class='')
            char.hit_points = char.max_hit_points = 10
            char.armor_class = ac
            char.attack_bonus = attack_bonus
            char.proficiency = proficiency
            char.attacks = attacks
            if not hasattr(self.game_manager, 'offline_players'):
                self.game_manager.offline_players = []
            self.game_manager.offline_players.append(char)
            self.update_offline_players_list()
            popup.dismiss()

        add_btn.bind(on_press=on_add)
        cancel_btn.bind(on_press=popup.dismiss)
        popup.open()
    def update_offline_players_list(self):
        offline_players_widget = self.ids.offline_players_list
        offline_players_widget.clear_widgets()
        for char in self.game_manager.offline_players:
            box = BoxLayout(orientation='horizontal', size_hint_y=None, height=dp(48))
            label = Label(text=char.name, size_hint_x=0.7)
            remove_btn = Button(text="Entfernen", size_hint_x=0.3, size_hint_y=None, height=dp(48))
            def make_remove_callback(c):
                return lambda instance: self.remove_offline_player(c)
            remove_btn.bind(on_press=make_remove_callback(char))
            box.add_widget(label)
            box.add_widget(remove_btn)
            offline_players_widget.add_widget(box)

    def remove_offline_player(self, char):
        if char in self.game_manager.offline_players:
            self.game_manager.offline_players.remove(char)
            self.update_offline_players_list()
    """The main screen for the Dungeon Master to manage the game."""
    def __init__(self, **kwargs):
        super(DMMainScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()
        self.network_manager = self.app.network_manager
        self.game_manager = self.fresh_game_manager()
        self.update_event = None
        self.selected_object = None
        self.highlighted_tiles = []
        self._map_widget_bound = False
        self.dm_selected_attacker = None  # Stores attacker name (player or enemy)
        self.session_roster = {}
        self.session_metadata = {}
        self._log_times = {}
        self.action_mode = 'inspect'
        self._map_feedback = ''
        self._selector_updating = False
        self.rules_mode = True        # Züge der aktiven Figur nach Regeln (Bewegung, Reichweite, Angriffe)
        self.auto_enemies = True      # Gegner-KI spielt Gegnerzüge selbst
        self.highlight_style = 'move'
        self.target_tiles = []
        self.look_tiles = []          # grüne Kreise: Ansehen (alles Sehenswerte) und Benutzen (in Reichweite)
        self.pending_intro = None
        self._auto_event = None
        self._feed_lines = []
        from collections import deque
        from core import rules
        self.dm_roll_history = deque(maxlen=12)
        self.dm_roll_mode = rules.NORMAL
        self.init_archive()

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)

    def on_enter(self, *args):
        already_active = bool(getattr(self.app, 'dm_session_active', False))
        self.app.dm_session_active = True
        if self.update_event:
            self.update_event.cancel()
            self.update_event = None
        if getattr(self, '_resume_from_sheet', False) or (already_active and not self.app.edited_map_data
                and not self.app.loaded_session_data and not getattr(self.app, 'prepared_session_data', None)):
            # Returning from the shared CharacterSheet: resume only. No GAME_START, no state/map reload.
            self._resume_from_sheet = False
            self.app.source_screen = None
            self.sync_online_players()
            self.update_ui()
            self.broadcast_game_state()
            self.update_event = Clock.schedule_interval(self.check_for_updates, 0.2)
            return

        self.sync_online_players()
        if not self._map_widget_bound:
            self.ids.dm_map_grid.bind(on_tile_click=self.handle_tile_click)
            self._map_widget_bound = True

        if self.app.edited_map_data:
            try:
                self.ensure_journal()
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.archive_failed(exc)
            before = {t.get('object') for t in ((self.game_manager.map_data or {}).get('tiles') or {}).values()
                      if isinstance(t, dict) and t.get('object')}
            try:
                self.game_manager.map_data = GameManager.normalize_map(self.app.edited_map_data)
                self.register_map_figures()
                self.drop_removed_enemies(before)
                self.place_party_on_starts()
                if getattr(self, '_setup_after_edit', False):
                    self.begin_map_setup()  # neue oder andere Karte: erst aufstellen, dann freigeben
            except Exception as e:
                self.log_message(f'Karte konnte nicht geladen werden: {e}')
            self.app.edited_map_data = None
            self._setup_after_edit = False
            self.log_message('Zuletzt bearbeitete Karte geladen.')
            self.update_map_widget()
            self.broadcast_map_data()
        else:
            with self.network_manager.lock:
                ready = [addr for addr, c in self.network_manager.clients.items() if c.get('approved', True)]
            for addr in ready:
                self.network_manager.send_message(addr, 'GAME_START', 'Das Spiel beginnt!')
            self.load_state_from_manager()

        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        self.update_event = Clock.schedule_interval(self.check_for_updates, 0.2)
        self.show_game_tab()
        intro = self.pending_intro if hasattr(self, 'pending_intro') else None
        if intro:
            self.pending_intro = None
            self._feed_lines = []
            self.log_message(f"{intro['title']} gestartet. {intro.get('notes', '')}")
            self.feed(f"[b]{intro['title']}[/b] – die Helden betreten die Höhle.")
            self.roll_initiative_for_all()
        self.checkpoint_archive()

    def on_leave(self, *args):
        if getattr(self.app, 'dm_session_active', False) and self.network_manager.mode == 'dm':
            return
        if self.update_event:
            self.update_event.cancel()
            self.update_event = None

    def load_state_from_manager(self):
        session = None
        if self.app.loaded_session_data:
            session = self.app.loaded_session_data
            self.app.loaded_session_data = None
        elif hasattr(self.app, 'prepared_session_data') and self.app.prepared_session_data:
            session = self.app.prepared_session_data
            self.app.prepared_session_data = None

        if not session:
            try:
                self.ensure_journal()
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.archive_failed(exc)
            return
        try:
            session = decode_session(session)
            if self.archive_id and session.get('archive_id') != self.archive_id:
                self.checkpoint_archive('Vor Sitzungswechsel', strict=True)
                self.detach_journal()
            self.ensure_journal(session)
            self.game_manager.apply_session(session)
            self.session_roster = {p['character_id']: p for p in session.get('online_players', [])}
            self.session_metadata = {k: session[k] for k in ('notes', 'summary') if k in session}
            self.sync_online_players()
        except Exception as e:
            create_styled_popup(title='Ladefehler', content=Label(text=f'Sitzung ungueltig:\n{e}'), size_hint=(0.7, 0.5)).open()
            self.ids.log_output.text = 'Neue Sitzung gestartet.\n'
            return

        md = self.game_manager.map_data
        self.register_map_figures()
        if session.get('type') == 'prepared' and not self.game_manager.enemies and md and isinstance(md.get('enemies'), list):
            for n in md['enemies']:
                st = ENEMY_DATA.get(str(n).split('#')[0].strip())
                if st:
                    self.game_manager.enemies.append(enemy_from_data(str(n), st))

        log = session.get('log')
        if not isinstance(log, str) or not log:
            logs = session.get('logs')
            log = '\n'.join(str(x) for x in logs) if isinstance(logs, list) else ''
        if not log:
            log = 'Neue Sitzung gestartet.\n'
        if not log.endswith('\n'):
            log += '\n'
        if session.get('type') == 'prepared':
            log += f"Notizen: {session.get('notes', '')}\n"
        self.ids.log_output.text = log
        if session.get('type') == 'prepared':
            self.place_party_on_starts()
            self.begin_map_setup()

    def check_for_updates(self, dt):
        for _ in range(64):
            try:
                item = self.network_manager.incoming_messages.get_nowait()
            except Empty:
                break
            try:
                self._handle_network_item(item)
            except Exception as e:
                from utils.diagnostics import record_error
                record_error('dm_message', e)
                self.log_message('Eine ungültige Netzwerknachricht wurde verworfen.')

    def get_character_or_enemy_by_name(self, name):
        return self.game_manager.get_character_or_enemy_by_name(name)

    def handle_character_death(self, character_name):
        # This method is now fully handled by the game manager
        # The UI update and broadcast calls will happen in the calling method
        outcome = self.game_manager.handle_character_death(character_name)
        if outcome == "VICTORY":
             self.network_manager.broadcast_message("VICTORY", "Alle Feinde wurden besiegt!")
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()

    def handle_player_attack(self, player_name, payload):
        # This is now handled in check_for_updates
        pass

    def reveal_mimic(self, player_name, pos):
        """Ein Möbelstück entpuppt sich als Mimic: neuer Gegner auf dem Feld, in der Initiative."""
        tile = self.game_manager.map_data['tiles'][pos]
        furn_type = furniture_label((tile.get('furniture') or {}).get('type'))
        self.log_message(f'MIMIC! Die {furn_type} bei {pos} entpuppt sich als Mimic, als {player_name} interagiert!')
        tile['furniture'] = None
        mimic_data = ENEMY_DATA.get('Mimic', {'hp': 58, 'ac': 12, 'speed': 15,
                                              'attacks': [{'name': 'Biss', 'to_hit': 5, 'damage': '1d8+3'}]})
        count = 1
        for enemy in self.game_manager.enemies:
            if enemy.name.startswith('Mimic'):
                try:
                    num = int(enemy.name.split('#')[-1])
                    if num >= count:
                        count = num + 1
                except (ValueError, IndexError):
                    continue
        new_enemy = enemy_from_data(f'Mimic #{count}', mimic_data)
        self.game_manager.enemies.append(new_enemy)
        self.game_manager.add_to_running_initiative(new_enemy)
        tile['object'] = new_enemy.name
        widget = self._map_widget()
        if widget is not None:
            from ui import theme
            widget.burst(pos, theme.DANGER)
            widget.float_text(pos, 'Mimic!', theme.DANGER, big=True)
        if hasattr(self, '_feed_lines'):
            self.feed(f'[color=ef5b6b][b]{furn_type} ist ein Mimic![/b][/color] {new_enemy.name} greift in den Kampf ein.')
        self.update_ui()
        self.broadcast_map_data()

    def interaction_choices(self, pos, *, dm=False, who=None):
        """Was Benutzen an diesem Feld anbietet (core/objects.py): [(Schlüssel, Text)]; dazu „aus dem Fallnetz
        befreien“ (auch aus Spinnweben), wenn dort jemand festhängt, und „Grünschleim abkratzen“ (core/game_traps.py,
        core/game_hazards.py)."""
        from core import map_look, objects
        gm = self.game_manager
        tile = ((gm.map_data or {}).get('tiles') or {}).get(pos)
        out = objects.choices(tile, dm=dm, can_use=map_look.plain_usable(tile, dm=dm), who=who)
        here = gm.figures_at([pos]) if pos is not None else []
        caught = next((f for f, _p in here if gm.netted(f) or gm.webbed(f)), None)
        if caught is not None:
            what = 'dem Fallnetz' if gm.netted(caught) else 'den Spinnweben'
            out.append((objects.FREE, f'Aus {what} befreien' if caught.name == who
                        else f'{caught.name} aus {what} befreien'))
        slimed = next((f for f, _p in here if gm.slimed(f)), None)
        if slimed is not None:
            out.append((objects.SCRAPE, 'Grünschleim abkratzen' if slimed.name == who
                        else f'Grünschleim von {slimed.name} abkratzen'))
        return out

    def dm_interact(self, name, pos):
        """Benutzen am DM-Gerät: Gibt es mehr als Öffnen oder Durchsuchen (Schloss, Zerschlagen, Abschließen), fragt
        ein kleines Fenster nach."""
        dm = not self._rules_actor(name)
        options = self.interaction_choices(pos, dm=dm, who=name)
        from core import objects
        if not objects.needs_choice(options):
            return self.handle_interaction(name, pos, dm_override=dm)
        self.open_interaction_menu(options, lambda key: self._dm_interact_done(name, pos, dm, key))
        return True, 'Was soll geschehen?'

    def _dm_interact_done(self, name, pos, dm, key):
        from core import objects
        if key == objects.AIM:  # Geschütz: erst das Ziel wählen (core/game_siege.py)
            return self.choose_siege_target(name, pos, dm)
        _ok, message = self.handle_interaction(name, pos, dm_override=dm, option=key)
        self.map_feedback(message)
        self.broadcast_game_state()

    def choose_siege_target(self, name, pos, dm):
        """Ziel für ein Geschütz: Figuren in Reichweite und Sicht, die nächsten zuerst."""
        found = self.game_manager.siege_targets(pos, name)
        if not found:
            self.map_feedback('Kein Ziel in Reichweite und Sicht.')
            return None
        current = ((self.game_manager.map_data['tiles'].get(pos) or {}).get('furniture') or {}).get('target')
        options = [(t, f"{t} ({d * 1.5:g} m)" + (' – weiter zielen' if t == current else '')) for t, d in found]
        options.sort(key=lambda o: o[0] != current)

        def picked(target):
            from core import objects
            _ok, message = self.handle_interaction(name, pos, dm_override=dm, option=objects.AIM, target=target)
            self.map_feedback(message)
            self.broadcast_game_state()
        from ui.object_menu import open_object_menu
        return open_object_menu(options[:12], picked, title='Ziel wählen')

    def open_interaction_menu(self, options, on_pick):
        """Kleines Auswahlfenster für Benutzen (Knacken, Aufbrechen, Zerschlagen …)."""
        from ui.object_menu import open_object_menu
        return open_object_menu(options, on_pick)

    def _object_done(self, message, pos, *, burst=None, label=''):
        """Nach Knacken, Aufbrechen, Zerschlagen: Verlauf, Karte, Spieler."""
        widget = self._map_widget()
        if widget is not None and label:
            from ui import theme
            if burst:
                widget.burst(pos, burst)
            widget.float_text(pos, label, theme.GOLD)
        if hasattr(self, '_feed_lines'):
            self.feed(message)
        self.update_ui()
        self.broadcast_map_data()

    def handle_interaction(self, player_name, pos, *, dm_override=False, option=None, target=None):
        from core import objects
        md = self.game_manager.map_data
        if not dm_override and self.game_manager.get_current_turn_info()['name'] != player_name:
            return False, 'Diese Figur ist gerade nicht am Zug.'
        if not md or pos not in md.get('tiles', {}):
            return False, 'Ungültiges Zielfeld.'
        actor_pos = self.game_manager.find_object_pos(player_name)
        if actor_pos is None:
            return False, 'Die ausgewählte Figur ist nicht auf dieser Karte platziert.'
        if not dm_override and max(abs(actor_pos[0] - pos[0]), abs(actor_pos[1] - pos[1])) > 1:
            return False, 'Der Gegenstand ist zu weit entfernt.'
        tile = md['tiles'][pos]
        furniture = tile.get('furniture')
        options = [key for key, _text in self.interaction_choices(pos, dm=dm_override, who=player_name)]
        if option is None:  # ohne Auswahl: das gewöhnliche Öffnen oder Benutzen
            plain = options and (not objects.needs_choice(options) or options in ([objects.FREE], [objects.SCRAPE]))
            option = options[0] if plain else objects.USE
        elif option not in options:
            return False, 'Das geht hier nicht.'
        gm = self.game_manager
        simple = {objects.DISARM: gm.disarm_needle, objects.STUDY: gm.study_face, objects.REACH: gm.reach_into_face,
                  objects.FREE: gm.free_from_net, objects.SCRAPE: gm.scrape_slime}
        if option in simple:  # Giftnadel, Steinfratze, Fallnetz (core/game_traps.py), Grünschleim (game_hazards.py)
            ok, message = simple[option](player_name, pos, dm_override=dm_override)
            if ok:  # den Verlauf schreibt der GameManager (gm.logger)
                if self.show_trap_events() and option == objects.REACH:
                    self.update_ui()
                    self.broadcast_map_data()
                else:
                    self._object_done(message, pos)
            return ok, message
        if option in (objects.LOAD, objects.AIM):  # Belagerungsgerät (core/game_siege.py)
            if option == objects.AIM:
                if not isinstance(target, str) or not target:
                    return False, 'Wähle ein Ziel.'
                ok, message = gm.siege_aim(player_name, pos, target, dm_override=dm_override)
            else:
                ok, message = gm.siege_load(player_name, pos, dm_override=dm_override)
            if ok:
                self._object_done(message, pos)
            return ok, message
        if option in (objects.FIRE, objects.BATTER):
            act = gm.siege_fire if option == objects.FIRE else gm.siege_ram
            outcome = act(player_name, pos, dm_override=dm_override)
            if not outcome.get('success'):
                return False, outcome.get('reason', 'Das geht nicht.')
            from ui import theme
            spot = tuple(outcome.get('pos') or pos)
            widget = self._map_widget()
            if widget is not None:
                for cell in outcome.get('area') or []:  # siedendes Öl
                    widget.burst(tuple(cell), theme.DANGER)
            label = ('Zerstört!' if outcome.get('destroyed') else f"−{outcome['damage']}" if outcome.get('damage')
                     else 'Daneben!' if not outcome.get('hit') else '')
            self._object_done(outcome['text'], spot, burst=theme.DANGER if outcome.get('hit') else None, label=label)
            self.broadcast_game_state()
            if outcome.get('combat_result') == 'VICTORY':
                self.announce_victory()
            return True, outcome['text']
        if option == objects.REVEAL:
            tile['found'] = True
            message = f'Die Spielleitung deckt die Geheimtür bei {pos} auf.'
            self.log_message(message)
            self._object_done(message, pos, label='Geheimtür!')
            return True, message
        if option in (objects.PICK, objects.FORCE):
            act = gm.pick_lock if option == objects.PICK else gm.force_lock
            ok, message = act(player_name, pos, dm_override=dm_override)
            if ok:
                self._object_done(message, pos, label='' if objects.locked(tile) else 'Offen!')
                self.show_trap_events()  # Giftnadel im Schloss (core/game_traps.py)
            return ok, message
        if option in (objects.LOCK, objects.UNLOCK):
            ok, message = gm.set_lock(pos, option == objects.LOCK)
            if ok:
                self.log_message(message)
                self._object_done(message, pos)
            return ok, message
        if option == objects.SMASH:
            outcome = gm.smash_object(player_name, pos, dm_override=dm_override)
            if not outcome.get('success'):
                return False, outcome.get('reason', 'Das geht nicht.')
            if outcome.get('mimic'):
                self.reveal_mimic(player_name, pos)
                return True, outcome['text']
            from ui import theme
            label = 'Zerstört!' if outcome.get('destroyed') else f"−{outcome['damage']}" if outcome.get('hit') else ''
            self._object_done(outcome['text'], pos, burst=theme.DANGER if outcome.get('hit') else None, label=label)
            return True, outcome['text']
        if objects.locked(tile, player_name):
            return False, f'{objects.label_of(tile)}: verschlossen. Knacken, aufbrechen oder zerschlagen hilft.'
        if tile.get('type') == 'Door' and not furniture:
            success, message = self.game_manager.toggle_door(player_name, pos, dm_override=dm_override)
            if success:
                if hasattr(self, '_feed_lines'):
                    self.feed(message)
                self.log_message(message)
                self.update_ui()
                self.broadcast_map_data()
            return success, message
        if not furniture:
            return False, 'Auf diesem Feld liegt kein Gegenstand.'
        furn_type = furniture_label(furniture['type'])
        if furniture.get('is_mimic'):
            self.reveal_mimic(player_name, pos)
        elif item_key(furniture.get('type')) == 'trap' and furniture.get('found'):  # entdeckte Falle entschärfen
            ok, message = self.game_manager.disarm_trap(player_name, pos, dm_override=dm_override)
            if hasattr(self, '_feed_lines'):
                self.feed(message)
            self.log_message(message)
            if ok:
                self.show_trap_events()
                self.update_ui()
                self.broadcast_map_data()
            return ok, message
        elif isinstance(self.game_manager.get_character_or_enemy_by_name(player_name), Character) and (
                'contents' in furniture or self.game_manager.open_container(pos) is not None):
            ok, message = self.game_manager.take_loot(player_name, pos, dm_override=True)
            if not ok:
                message = f'{player_name} durchsucht {furn_type}: leer.'
            widget = self._map_widget()
            if widget is not None and ok:
                from ui import theme
                widget.burst(pos, theme.GOLD)
                widget.float_text(pos, 'Beute!', theme.GOLD, big=True)
            if hasattr(self, '_feed_lines'):
                self.feed(f'[color=f5b942]{message}[/color]' if ok else message)
            self.log_message(message)
            self.update_ui()
            self.broadcast_map_data()
            return True, message
        else:
            self.log_message(f'{player_name} interagiert mit {furn_type} bei {pos}.')
            if hasattr(self, '_feed_lines'):
                self.feed(f'{player_name} untersucht: {furn_type}.')
        return True, f'{player_name} interagiert mit {furn_type}.'

    def update_ui(self):
        self.update_map_view()
        self.update_online_players_list()
        self.update_offline_players_list()
        self.update_enemies_list_ui()
        self.update_initiative_ui()
        if self.game_manager.map_data:
            self.update_objects_list_ui()

    def update_map_view(self):
        # Selection changes must not rebuild unrelated lists and their pressed buttons.
        self.update_map_controls()
        self.update_map_widget()

    def update_map_widget(self):
        if 'dm_map_grid' in self.ids:
            current_turn_info = self.game_manager.get_current_turn_info()
            map_widget = self.ids.dm_map_grid
            map_widget.set_data(
                map_data=self.game_manager.map_data,
                highlighted_tiles=self.highlighted_tiles,
                current_turn_pos=current_turn_info['pos'],
                selected_pos=self.game_manager.find_object_pos(self.dm_selected_attacker),
                figures=self.figure_infos(),
                target_tiles=getattr(self, 'target_tiles', []),
                highlight_style=getattr(self, 'highlight_style', 'move'),
                fog=self.dm_fog(),
                look_tiles=getattr(self, 'look_tiles', []),
            )

    def dm_fog(self):
        """Nebel der Spielleitung: Heldensicht, davon schwach Sichtbares, magische Dunkelheit."""
        gm = self.game_manager
        visible, dim = gm.party_sight()
        field = gm.light_field() if (gm.map_data or {}).get('tiles') else None
        mist = set(field.fog) if field is not None else set()  # Nebelwolke: grauer Schleier
        dark = (field.magic_dark - mist) if field is not None else set()  # magische Dunkelheit: violett
        return {'mode': 'dm', 'visible': visible, 'dim': dim, 'dark': dark, 'mist': mist}

    # ---------- 2D-Spielansicht ----------
    def _map_widget(self):
        ids = getattr(self, 'ids', None)
        try:
            return ids['dm_map_grid'] if ids is not None and 'dm_map_grid' in ids else None
        except Exception:
            return None

    def show_game_tab(self):
        ids = getattr(self, 'ids', None)
        if ids is not None and 'dm_tabs' in ids and 'game_tab' in ids:
            ids['dm_tabs'].switch_to(ids['game_tab'])

    def figure_infos(self, public=False):
        """Anzeigedaten aller Figuren: Seite, Lebenspunkte, Aussehen. public=True für Spielergeräte."""
        from core import appearance, class_features, combat, conditions
        from core.game_abilities import PARTY
        gm = self.game_manager
        out = {}
        for char in gm.all_characters():
            race = appearance.race_profile(char.race)['label'] if char.race else ''
            out[char.name] = {
                'side': 'player', 'hp': char.hit_points, 'max_hp': conditions.max_hp(char),
                'down': char.hit_points <= 0, 'race': char.race or '',
                'look': appearance.normalize(getattr(char, 'appearance', None) or {}, char.race,
                                             char.character_id or char.name),
                'ac': char.armor_class, 'speed': GameManager.movement_tiles(char),
                'kind': ' · '.join(p for p in (race, char.char_class, f'Stufe {char.level}') if p),
                'conditions': conditions.labels(char) + class_features.status_labels(char),
                'away': self._away_label(char)}
            if public:
                # Lebenspunkte sieht nur die Spielleitung; die eigenen erfährt jeder Spieler über seinen Charakter.
                hits = self._count_hits(char.name, char.hit_points)
                for key in ('hp', 'max_hp', 'ac', 'speed'):
                    out[char.name].pop(key)
                out[char.name]['hits'] = hits
        from core.enemy import ALLY, FACTION_LABELS, NEUTRAL
        for enemy in gm.enemies:
            max_hp = max(1, conditions.max_hp(enemy))
            faction = getattr(enemy, 'faction', None)
            side = 'ally' if faction == ALLY else 'neutral' if faction == NEUTRAL else 'enemy'
            label = FACTION_LABELS.get(faction, 'Gegner') if side != 'enemy' else 'Gegner'
            if side == 'enemy' and gm.side_of(enemy) == PARTY:  # Beherrschen: kämpft für die Helden
                side, label = 'ally', 'Beherrscht'
            if getattr(enemy, 'summon', None):  # Tiere herbeizaubern & Co.
                label = f"Beschworen ({enemy.summon.get('by', '?')})"
            info = {'side': side, 'enemy': enemy.name, 'kind': label, 'conditions': conditions.labels(enemy),
                    'away': self._away_label(enemy)}
            if public:
                info['hits'] = self._count_hits(enemy.name, enemy.hp)
            else:
                attacks = ', '.join(str(a.get('name', 'Angriff')) for a in enemy.attacks[:2] if isinstance(a, dict))
                info.update(hp=enemy.hp, max_hp=max_hp, ac=combat.armor_class(enemy),
                            speed=GameManager.movement_tiles(enemy),
                            kind=label + (f' · {attacks}' if attacks else ''))
            out[enemy.name] = info
        return out

    @staticmethod
    def _away_label(figure):
        """Kurztext für Figuren, die gerade nicht im Kampf sind (Verbannung, Blinzeln), sonst ''."""
        from core import class_features, conditions
        if conditions.has(figure, 'banished'):
            return 'verbannt'
        return 'Äther' if class_features.ethereal(figure) else ''  # Blinzeln, Ätherischsein

    def _count_hits(self, name, hp):
        """Zählt Treffer je Figur (für die Trefferanzeige der Spieler, ohne Lebenspunkte zu verraten)."""
        last = self.__dict__.setdefault('_public_hp', {})
        hits = self.__dict__.setdefault('_public_hits', {})
        if name in last and hp < last[name]:
            hits[name] = hits.get(name, 0) + 1
        last[name] = hp
        return hits.get(name, 0)

    def party_known(self):
        """(sichtbare Felder, Namen der Figuren, die die Spieler gerade sehen): Helden immer, andere nur in Sicht."""
        gm = self.game_manager
        names = {c.name for c in gm.all_characters()}
        if self.in_map_setup():
            return set(), names  # Aufstellung: Die Spieler sehen noch nichts von der Karte
        visible = gm.party_visible()
        for pos, tile in ((gm.map_data or {}).get('tiles') or {}).items():
            if pos in visible and isinstance(tile, dict) and tile.get('object'):
                names.add(tile['object'])
                if tile.get('mount'):  # Reittier unter dem Reiter (core/game_mounts.py)
                    names.add(tile['mount'])
        return visible, names

    def _rules_actor(self, name):
        """True, wenn die Figur am Zug ist und ihr Zug nach Regeln geprüft wird."""
        gm = self.game_manager
        return bool(getattr(self, 'rules_mode', False) and name and name == gm.get_current_turn_info()['name']
                    and gm.get_character_or_enemy_by_name(name) is not None)

    def feed(self, text):
        """Kurze Ereigniszeile in der Spielansicht (das vollständige Journal steht unter Leitung)."""
        lines = getattr(self, '_feed_lines', [])
        lines.append(str(text))
        self._feed_lines = lines[-8:]
        ids = getattr(self, 'ids', None)
        if ids is not None and 'game_feed' in ids:
            ids['game_feed'].text = '\n'.join(reversed(self._feed_lines))

    def _show_empty_map_hint(self, box, show):
        """Hinweis „Noch keine Karte“ nur im Widget-Baum halten, solange er zu sehen ist.

        Unsichtbar und deaktiviert würde er sonst alle Berührungen in der Kartenmitte schlucken
        (Kivy beantwortet Berührungen auf deaktivierten Widgets selbst): Figuren ließen sich dort
        weder antippen noch bewegen, und die Karte ließe sich nicht verschieben.
        """
        if getattr(self, '_empty_hint', None) is None:
            parent = box.parent
            # ids enthält nur einen schwachen Verweis: das echte Widget festhalten, sonst verschwindet es.
            real = next((child for child in getattr(parent, 'children', ()) if child.proxy_ref is box), box)
            self._empty_hint = (real, parent)
        box, parent = self._empty_hint
        box.opacity = 1 if show else 0
        box.disabled = not show
        if show and box.parent is None and parent is not None:
            parent.add_widget(box)
        elif not show and box.parent is not None:
            box.parent.remove_widget(box)

    def zoom_map(self, factor):
        widget = self._map_widget()
        if widget is None:
            return
        if factor is None:
            widget.reset_view()
        else:
            widget.zoom_by(factor)

    def set_rules_mode(self, value):
        self.rules_mode = bool(value)
        self._map_feedback = ''
        self.update_map_view()

    def set_auto_enemies(self, value):
        self.auto_enemies = bool(value)
        if self.auto_enemies:
            self.maybe_auto_turn()
        elif getattr(self, '_auto_event', None):
            self._auto_event.cancel()
            self._auto_event = None

    def _living_heroes(self):
        gm = self.game_manager
        return [c for c in gm.all_characters() if c.hit_points > 0 and gm.find_object_pos(c.name) is not None]

    def _after_turn_change(self):
        """Nach Initiative oder Zugwechsel: Auswahl, Hinweis und ggf. Gegner-KI."""
        gm = self.game_manager
        info = gm.get_current_turn_info()
        name = info['name']
        if not name:
            return
        actor = gm.get_character_or_enemy_by_name(name)
        self.dm_selected_attacker = name
        offline_hero = isinstance(actor, Character) and name not in gm.online_players
        self.action_mode = ('move' if getattr(self, 'rules_mode', False) and offline_hero and actor.hit_points > 0
                            else 'inspect')
        if actor is not None and not gm.is_aware(actor):
            self.feed(f"[b]Runde {gm.round_number}[/b] · {name} hat die Helden noch nicht bemerkt und wartet.")
        elif gm.turn_action_state.get('surprised'):
            self.feed(f"[b]Runde {gm.round_number}[/b] · {name} ist überrascht und setzt diesen Zug aus.")
        else:
            self.feed(f"[b]Runde {gm.round_number}[/b] · {name} ist am Zug.")
        self.show_terrain_events()  # Luft anhalten, Stürze am Zugwechsel (core/game_terrain.py)
        widget = self._map_widget()
        if widget is not None:
            widget.focus_tile(info['pos'])
        self.update_map_view()
        self.maybe_auto_turn()

    def maybe_auto_turn(self):
        if not getattr(self, 'auto_enemies', False):
            return
        gm = self.game_manager
        name = gm.get_current_turn_info()['name']
        if not isinstance(gm.get_character_or_enemy_by_name(name), Enemy):
            return
        if not self._living_heroes():
            self.map_feedback('Alle Helden sind kampfunfähig. Die Gegner-KI pausiert.')
            return
        if getattr(self, '_auto_event', None):
            self._auto_event.cancel()
        if not gm.is_aware(gm.get_character_or_enemy_by_name(name)):
            self._auto_event = Clock.schedule_once(lambda dt: self._pass_unaware(name), 0.2)
            return
        self._auto_event = Clock.schedule_once(lambda dt: self.run_enemy_turn(expected=name), 0.9)

    def _pass_unaware(self, name):
        """Gegner, der die Helden nicht bemerkt hat, beendet seinen Zug sofort."""
        self._auto_event = None
        if self.game_manager.get_current_turn_info()['name'] == name:
            self.end_turn()

    def run_enemy_turn(self, expected=None):
        """Gegner am Zug bewegt sich zum nächsten Helden, greift an und beendet den Zug."""
        self._auto_event = None
        gm = self.game_manager
        name = gm.get_current_turn_info()['name']
        if expected is not None and name != expected:
            return
        if not isinstance(gm.get_character_or_enemy_by_name(name), Enemy):
            self.map_feedback('Gerade ist keine Gegnerfigur am Zug.')
            return
        self.dm_selected_attacker = name
        events = gm.auto_turn()
        delay = self._play_events(events)
        self.show_trap_events(delay)
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if any(e.get('result', {}).get('combat_result') == 'VICTORY' for e in events):
            self.announce_victory()
            return
        if not self._living_heroes():
            Clock.schedule_once(lambda dt: self.announce_defeat(), delay + 0.4)
            return
        Clock.schedule_once(lambda dt: self._finish_enemy_turn(name), delay + 0.8)

    def _finish_enemy_turn(self, name):
        gm = self.game_manager
        if gm.get_current_turn_info()['name'] == name:
            self.end_turn()
        elif gm.get_character_or_enemy_by_name(name) is None and gm.get_current_turn_info()['name']:
            self._after_turn_change()  # im eigenen Zug besiegt (Gelegenheitsangriff, Falle): der Nächste ist dran

    def _after_reactions(self, events, delay=0.0):
        """Nach Gelegenheitsangriffen: Sieg melden oder, wenn die Figur am Zug fiel, den nächsten Zug ankündigen."""
        if not events:
            return
        if any(e.get('result', {}).get('combat_result') == 'VICTORY' for e in events):
            self.announce_victory()
            return
        if any(e.get('result', {}).get('combat_result') == 'DEFEATED' for e in events):
            if self.game_manager.get_current_turn_info()['name']:
                self._after_turn_change()

    def _play_events(self, events):
        widget = self._map_widget()
        t = 0.0
        for event in events:
            kind = event.get('type')
            if kind == 'move':
                steps = max(0, len(event['path']) - 1)
                if widget is not None:
                    t += widget.animate_move(event['name'], event['path'])
                self.feed(f"{event['name']} bewegt sich {steps} Feld{'er' if steps != 1 else ''}.")
            elif kind == 'attack':
                self._face_react(event['attacker'], 'attack')
                self._attack_effect(event['pos'], event['result'], delay=t)
                self.feed(self._attack_line(event['attacker'], event['target'], event['result']))
                t += 0.5
            elif kind == 'special':
                self._ability_effect(event['result'], delay=t)
                self.feed(f"[b]{event['name']}[/b] setzt [b]{event['ability']}[/b] ein! "
                          f"{event['result'].get('text', '').split(': ', 1)[-1]}")
                if event.get('note'):
                    self.feed(event['note'])  # Gegenzauber, der misslang
                t += 0.8
            else:
                self.feed(event.get('reason', ''))
        return t

    def _face_react(self, name, kind):
        """Mimik im Bild der Figurenkarte, wenn sie gerade diese Figur zeigt."""
        ids = getattr(self, 'ids', None)
        card = ids.get('figure_card') if hasattr(ids, 'get') else None
        if card is not None and hasattr(card, 'react'):
            card.react(name, kind)

    @staticmethod
    def _attack_line(attacker, target, result):
        if not result.get('success'):
            return action_reason(result.get('reason'))
        if result.get('opportunity'):
            return '[b]Gelegenheitsangriff:[/b] ' + DMMainScreen._attack_line(attacker, target, dict(result, opportunity=False))
        if result.get('legendary'):
            return (f"[b]Legendäre Aktion ({result['legendary']}):[/b] "
                    + DMMainScreen._attack_line(attacker, target, dict(result, legendary=None)))
        if result.get('readied'):
            return '[b]Bereitgehaltener Angriff:[/b] ' + DMMainScreen._attack_line(attacker, target, dict(result, readied=False))
        from utils.enemy_catalog import attack_label
        weapon = attack_label(result.get('attack_name'))
        with_weapon = f' mit {weapon}' if weapon else ''
        if not result.get('hit'):
            return f"{attacker} verfehlt {target}{with_weapon} (Wurf {result.get('attack_total', '?')})."
        tail = (' – besiegt!' if result.get('defeated') else ' – K.O.!' if result.get('incapacitated') else '')
        crit = '[color=f5b942]Kritisch![/color] ' if result.get('critical') else ''
        dtype = f" {result['damage_type']}" if result.get('damage_type') else ''
        notes = f" ({'; '.join(result['notes'])})" if result.get('notes') else ''
        return (f"{crit}{attacker} trifft {target}{with_weapon}: [b]{result.get('damage', 0)}[/b]{dtype}-Schaden"
                f"{notes}{tail}")

    def _attack_effect(self, pos, result, delay=0.0):
        widget = self._map_widget()
        if widget is None or pos is None or not result.get('success'):
            return
        from ui import theme
        if result.get('hit'):
            widget.burst(pos, theme.GOLD if result.get('critical') else theme.DANGER, delay=delay)
            text = f"KRIT −{result.get('damage', 0)}" if result.get('critical') else f"−{result.get('damage', 0)}"
            widget.float_text(pos, text, theme.GOLD if result.get('critical') else theme.DANGER, delay=delay,
                              big=bool(result.get('critical')))
            if result.get('defeated') or result.get('incapacitated'):
                widget.float_text(pos, 'Besiegt!' if result.get('defeated') else 'K.O.!', theme.TEXT,
                                  delay=delay + 0.45)
        else:
            widget.float_text(pos, 'Verfehlt', theme.color('MUTED'), delay=delay)

    def _ability_effect(self, result, delay=0.0):
        """Flächenwirkung (Feuerball, Odem …): Bereich aufleuchten lassen, Schaden über jedem Ziel."""
        widget = self._map_widget()
        if widget is None or not result.get('success'):
            return
        from ui import theme
        for pos in result.get('tiles', [])[:60]:
            widget.burst(tuple(pos), theme.GOLD, delay=delay)
        positions = {}
        for figure in self.game_manager.all_figures():
            positions[figure.name] = self.game_manager.find_object_pos(figure.name)
        for entry in result.get('results', []):
            pos = positions.get(entry['name']) or entry.get('pos')
            if pos is None:
                continue
            if entry.get('healed'):
                widget.float_text(pos, f"+{entry['healed']}", theme.color('SUCCESS'), delay=delay + 0.2)
            elif entry.get('damage'):
                widget.float_text(pos, f"−{entry['damage']}", theme.DANGER, delay=delay + 0.2)
            elif entry.get('saved') or entry.get('note'):
                label = 'Gerettet' if entry.get('saved') else entry['note'].capitalize()
                widget.float_text(pos, label, theme.color('MUTED'), delay=delay + 0.2)

    def announce_victory(self):
        self.feed('[b][color=3cc98a]Sieg! Alle Gegner sind besiegt.[/color][/b]')
        self.network_manager.broadcast_message('VICTORY', 'Alle Gegner wurden besiegt. Die Sitzung läuft weiter.')
        create_styled_popup(title='Sieg!', content=Label(text='Alle Gegner sind besiegt.\nDie Sitzung läuft weiter.',
                                                          halign='center'), size_hint=(0.6, 0.4)).open()

    def announce_defeat(self):
        self.feed('[b][color=ef5b6b]Alle Helden sind kampfunfähig.[/color][/b]')
        create_styled_popup(title='Niederlage', content=Label(
            text='Alle Helden sind kampfunfähig.\nDer DM entscheidet, wie es weitergeht.', halign='center'),
            size_hint=(0.6, 0.4)).open()

    def pick_figure(self, name):
        self._selector_updating = False
        self.select_map_actor(name)
        widget = self._map_widget()
        if widget is not None:
            widget.focus_tile(self.game_manager.find_object_pos(name))

    def adjust_hp(self, delta, name=None):
        gm = self.game_manager
        name = name or self.dm_selected_attacker
        figure = gm.get_character_or_enemy_by_name(name) if name else None
        if figure is None:
            self.map_feedback('Zuerst eine Figur mit Kampfwerten wählen.')
            return
        pos = gm.find_object_pos(name)
        result = None
        if isinstance(figure, Character):
            before = figure.hit_points
            figure.hit_points = max(0, min(max(before, conditions.max_hp(figure)), before + delta))
            if before <= 0 < figure.hit_points:
                figure.death_saves = {'successes': 0, 'failures': 0}
            change, now = figure.hit_points - before, figure.hit_points
            if change < 0:
                gm.after_damage(figure, -change)  # Konzentration, Kampfrausch bei 0 TP
        else:
            before = figure.hp
            ceiling = max(conditions.max_hp(figure), before)
            figure.hp = min(ceiling, before + delta) if delta > 0 else before + delta
            change, now = figure.hp - before, figure.hp
            if change < 0:
                gm.after_damage(figure, -change)  # weckt Schlafende
            if figure.hp <= 0:
                result = gm.handle_character_death(name)
        if not change and result is None:
            self.map_feedback(f'{name}: Lebenspunkte bereits am Limit.')
            return
        widget = self._map_widget()
        if widget is not None and pos is not None and change:
            from ui import theme
            widget.float_text(pos, f'{change:+d}', theme.SUCCESS if change > 0 else theme.DANGER)
        self.log_message(f'DM: {name} {change:+d} TP (jetzt {max(now, 0)}).')
        self.feed(f'{name}: {change:+d} TP' + (' – besiegt!' if result else ''))
        self._map_feedback = ''
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if result == 'VICTORY':
            self.announce_victory()

    def edit_selected_hp(self):
        """Schaden, Heilung oder temporäre TP der gewählten Figur als Betrag eintippen."""
        gm = self.game_manager
        name = self.dm_selected_attacker
        figure = gm.get_character_or_enemy_by_name(name) if name else None
        if figure is None:
            self.map_feedback('Zuerst eine Figur mit Kampfwerten wählen.')
            return None
        from ui.amount_dialog import ask_amount
        if isinstance(figure, Character):
            temp = int(getattr(figure, 'temp_hp', 0) or 0)
            info = f'{name}: {figure.hit_points} / {conditions.max_hp_label(figure)} TP' +                 (f' (+{temp} temporär)' if temp else '')
            actions = [('Schaden', 'damage'), ('Heilen', 'heal'), ('Temporäre TP', 'temp')]
        else:
            info = f"{name}: {max(figure.hp, 0)} / {conditions.max_hp_label(figure)} TP"
            actions = [('Schaden', 'damage'), ('Heilen', 'heal')]
        actions.append(('Sturz (m)', 'fall'))  # 1W6 je 3 m, Federfall und Langsamer Fall (core/game_terrain.py)
        info += ' · Sturz: Höhe in Metern'
        return ask_amount(f'TP ändern: {name}', info, actions,
                          lambda kind, amount: self.change_hp_by_amount(name, kind, amount))

    def change_hp_by_amount(self, name, kind, amount):
        """Betragsänderung ausführen; liefert einen Fehlertext für das Popup oder None."""
        from core.character_actions import apply_hp_amount
        gm = self.game_manager
        figure = gm.get_character_or_enemy_by_name(name)
        if figure is None:
            return f'{name} ist nicht mehr in der Sitzung.'
        if kind == 'fall':
            return self.dm_fall(name, amount)
        if not isinstance(figure, Character):
            if kind not in ('damage', 'heal'):
                return 'Gegner haben keine temporären TP.'
            if kind == 'heal' and figure.hp >= conditions.max_hp(figure):
                return 'Die Lebenspunkte sind bereits voll.'
            self.adjust_hp(amount if kind == 'heal' else -amount, name=name)
            return None
        changed = copy.deepcopy(figure)
        before = figure.hit_points
        try:
            message = apply_hp_amount(changed, kind, amount)
            if kind == 'damage':
                gm.after_damage(changed, amount)  # Konzentration, Kampfrausch bei 0 TP
            self.commit_character(changed, f'DM: {message}')
        except ValueError as exc:
            return str(exc)
        change = changed.hit_points - before
        pos = gm.find_object_pos(name)
        widget = self._map_widget()
        if widget is not None and pos is not None and change:
            from ui import theme
            widget.float_text(pos, f'{change:+d}', theme.SUCCESS if change > 0 else theme.DANGER)
        self.feed(message)
        self.broadcast_map_data()
        return None

    def dm_fall(self, name, meters):
        """Spielleitung: Die Figur stürzt ``meters`` tief (Klippe, Falltür, Ende von Fliegen über dem Abgrund)."""
        gm = self.game_manager
        figure = gm.get_character_or_enemy_by_name(name)
        if figure is None:
            return f'{name} ist nicht mehr in der Sitzung.'
        if not 1 <= int(meters) <= 300:
            return 'Bitte eine Höhe von 1 bis 300 m eingeben.'
        gm.fall(figure, int(meters))
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        return None

    def show_dm_dice(self):
        """Würfel des DM: verdeckt (nur Journal) oder den Spielern als Meldung gezeigt."""
        from ui.dice_dialog import open_dice_roller
        from core import rules

        def set_mode(mode):
            self.dm_roll_mode = mode if mode in rules.MODE_LABELS else rules.NORMAL

        def report(result, shared):
            text = result['text'].replace('\n', ' ')
            if shared:
                self.log_message(f'DM würfelt offen: {text}')
                self.feed(f"DM würfelt {result['label']}: {result['total']}")
                self.share_with_players('Wurf des DM', f"Der DM würfelt {result['label']}: {result['total']}")
            else:
                self.log_message(f'DM würfelt verdeckt: {text}')

        return open_dice_roller(self.dm_roll_history, lambda: self.dm_roll_mode, set_mode, report,
                                title='Würfeln (DM)', share_label='Den Spielern zeigen',
                                shared_note='(den Spielern gezeigt)')

    def share_with_players(self, title, message):
        """Kurze Meldung als Popup an alle bestätigten Spieler (ältere Apps zeigen sie mit Titel „!“)."""
        nm = self.network_manager
        with nm.lock:
            addrs = [addr for addr, info in nm.clients.items() if info.get('approved', True)]
        for addr in addrs:
            nm.send_message(addr, 'TRIGGER_MESSAGE', {'message': message, 'title': title})

    def open_group_rest(self):
        """Lange oder kurze Rast für alle Helden der Sitzung."""
        from ui.group_rest_dialog import open_group_rest
        heroes = self.game_manager.all_characters()
        if not heroes:
            create_styled_popup(title='Gruppenrast', content=Label(text='Noch keine Helden in der Sitzung.'),
                                size_hint=(0.7, 0.3)).open()
            return None
        return open_group_rest(heroes, self.group_rest)

    def group_rest(self, kind, dice=None):
        """Rast ausführen; liefert einen Fehlertext oder None."""
        from ui.group_rest_dialog import plan_rest
        changes, notes = plan_rest(self.game_manager.all_characters(), kind, dice)
        if not changes:
            return '\n'.join(notes) or 'Niemand rastet: stelle mindestens einen Trefferwürfel ein.'
        for changed, message in changes:
            try:
                self.commit_character(changed, f'Gruppenrast: {message}')
            except ValueError as exc:
                notes.append(f'{changed.name}: {exc}')
        title = 'Lange Rast' if kind == 'long' else 'Kurze Rast'
        self.feed(f'{title} für die Gruppe ({len(changes)} Helden).')
        self.broadcast_map_data()
        kind_text = 'lange' if kind == 'long' else 'kurze'
        self.share_with_players(title, f'Die Gruppe macht eine {kind_text} Rast. Deine Werte sind aktualisiert.')
        if notes:
            create_styled_popup(title=title, content=Label(text='\n'.join(notes), halign='center'),
                                size_hint=(0.8, 0.4)).open()
        return None

    def _between_fights(self, title, combat_ok=False):
        """Reisen und Freizeit gibt es nur außerhalb des Kampfs und mit Helden; sonst ein Hinweis und False.
        combat_ok: auch mitten im Kampf (Verfolgungsjagd, wenn ein Gegner flieht)."""
        text = ''
        if self.game_manager.in_combat() and not combat_ok:
            text = 'Erst den Kampf beenden.'
        elif not self.game_manager.all_characters():
            text = 'Noch keine Helden in der Sitzung.'
        if text:
            note = Label(text=text, halign='center', valign='middle')
            note.bind(size=lambda w, v: setattr(w, 'text_size', v))
            create_styled_popup(title=title, content=note, size_hint=(0.7, 0.3)).open()
        return not text

    def open_travel(self):
        """Reise der ganzen Gruppe (Tempo, Gewaltmarsch, Nahrung und Wasser)."""
        from ui.travel_dialog import open_travel
        if not self._between_fights('Reise'):
            return None
        return open_travel(self.game_manager.all_characters(), self.travel)

    def travel(self, opts):
        """Reise ausführen; liefert einen Fehlertext oder None."""
        from core import travel
        if self.game_manager.in_combat():
            return 'Erst den Kampf beenden.'
        secret = []  # Begegnungen: nur für die Spielleitung
        changes, lines, km = travel.plan_travel(self.game_manager.all_characters(), opts, secret=secret)
        if changes is None:
            return lines[0]
        notes = []
        for changed, message in changes:
            try:
                self.commit_character(changed, f'Reise: {message}')
            except ValueError as exc:
                notes.append(f'{changed.name}: {exc}')
        for line in lines:
            self.log_message(line)
        self.feed(f'Die Gruppe reist {travel.km_text(km)}.')
        self.broadcast_map_data()
        for line in secret:
            self.log_message(f'Nur für dich: {line}')
        report = '\n'.join(lines + notes)
        self.share_with_players('Reise', report)
        if opts.get('danger', 'keine') != 'keine':
            report += '\n\nNur für dich – Zufallsbegegnungen:\n' + ('\n'.join(f'  • {line}' for line in secret)
                                                                 or '  Keine.')
        create_styled_popup(title='Reisebericht', content=self._report_view(report), size_hint=(0.9, 0.8)).open()
        return None

    @staticmethod
    def _report_view(text):
        from kivy.uix.scrollview import ScrollView
        body = Label(text=text, size_hint_y=None, halign='left', valign='top')
        body.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(12), None)),
                  texture_size=lambda w, s: setattr(w, 'height', s[1] + dp(12)))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
        scroll.add_widget(body)
        return scroll

    def open_chase(self):
        """Verfolgungsjagd außerhalb des Kampfs (core/chase.py): Helden und Gegner der Sitzung."""
        from ui.chase_dialog import open_chase_setup
        if not self._between_fights('Verfolgungsjagd', combat_ok=True):
            return None
        gm = self.game_manager
        figures = [(h, True) for h in gm.all_characters()] + [(e, False) for e in gm.enemies if gm.alive(e)]
        return open_chase_setup(figures, self.start_chase)

    def start_chase(self, quarry, pursuers, distance_ft, terrain):
        """Jagd beginnen; liefert einen Fehlertext oder None."""
        from core import chase
        from ui.chase_dialog import open_chase_run
        try:
            run = chase.Chase(quarry, pursuers, distance_ft, terrain)
        except ValueError as exc:
            return str(exc)
        self.active_chase = run
        self.log_message(run.log[0])
        if hasattr(self, '_feed_lines'):
            self.feed(run.log[0])

        def lines(new):
            for line in new:
                self.log_message(line)

        def ended():
            from core.character import Character
            for runner in run.runners:  # Erschöpfung und Schaden zu den Spielern
                if isinstance(runner.figure, Character):
                    try:
                        self.commit_character(runner.figure, 'Verfolgungsjagd')
                    except ValueError:
                        pass
            if hasattr(self, '_feed_lines'):
                self.feed(run.log[-1])
            self.share_with_players('Verfolgungsjagd', '\n'.join(run.log))
            self.active_chase = None
            self.update_ui()
            self.broadcast_game_state()

        open_chase_run(run, lines, ended)
        return None

    def open_downtime(self):
        """Freizeit zwischen den Abenteuern, ein Held nach dem anderen."""
        from ui.downtime_dialog import open_downtime
        if not self._between_fights('Freizeit'):
            return None
        return open_downtime(self.game_manager.all_characters, self.downtime)

    def downtime(self, name, opts):
        """Freizeit eines Helden ausführen; liefert (erfolgreich, Meldung)."""
        from core import downtime
        if self.game_manager.in_combat():
            return False, 'Erst den Kampf beenden.'
        hero = next((h for h in self.game_manager.all_characters() if h.name == name), None)
        if hero is None:
            return False, f'{name} ist nicht mehr in der Sitzung.'
        changed, text = downtime.plan_downtime(hero, opts)
        if changed is None:
            return False, text
        try:
            self.commit_character(changed, f'Freizeit: {text}')
        except ValueError as exc:
            return False, str(exc)
        self.feed(text)
        self.broadcast_map_data()
        self.share_with_players('Freizeit', text)
        return True, text

    def edit_selected_conditions(self):
        """Zustände der gewählten Figur setzen (Vergiftet, Liegend, Erschöpfung …)."""
        name = self.dm_selected_attacker
        figure = self.game_manager.get_character_or_enemy_by_name(name) if name else None
        if figure is None:
            self.map_feedback('Zuerst eine Figur mit Kampfwerten wählen.')
            return None
        from ui.conditions_dialog import open_conditions_editor
        return open_conditions_editor(figure, lambda entries: self.set_conditions(name, entries),
                                      on_afflict=lambda kind, key: self.afflict(name, kind, key))

    def afflict(self, name, kind, key):
        """Gift verabreichen, anstecken oder Wahnsinn auslösen; liefert einen Fehlertext oder None."""
        result = self.game_manager.afflict(name, kind, key)
        if not result.get('success'):
            return result.get('reason')
        self.feed(result['text'])
        self.map_feedback(result['text'])
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if getattr(self.game_manager, 'end_turn_outcome', None) == 'VICTORY':
            self.announce_victory()
        return None

    def set_conditions(self, name, entries):
        """Neue Zustandsliste übernehmen; liefert einen Fehlertext oder None."""
        from core import conditions
        gm = self.game_manager
        figure = gm.get_character_or_enemy_by_name(name)
        if figure is None:
            return f'{name} ist nicht mehr in der Sitzung.'
        entries = conditions.normalize(entries)
        probe = copy.copy(figure)
        probe.conditions = entries
        labels = conditions.labels(probe)
        message = f"DM: {name} – {', '.join(labels) if labels else 'keine Zustände mehr'}."
        if isinstance(figure, Character):
            changed = copy.deepcopy(figure)
            changed.conditions = entries
            try:
                self.commit_character(changed, message)
            except ValueError as exc:
                return str(exc)
            figure = changed
        else:
            figure.conditions = entries
            self.log_message(message)
        if gm.get_current_turn_info()['name'] == name:
            if not conditions.can_act(figure):
                gm.turn_action_state.update(movement_left=0, attacks_left=0)
            elif conditions.speed_factor(figure) == 0:
                gm.turn_action_state['movement_left'] = 0
        self.feed(message[4:])
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        return None

    def encounter_rating(self):
        """Schwierigkeit der laufenden Begegnung: Helden der Sitzung gegen die Gegner, die noch kämpfen.

        Liefert (Bewertung aus core.encounter.difficulty, Anzahl Gegner ohne EP-Angabe)."""
        from core import encounter
        from core.enemy import ALLY, NEUTRAL
        gm = self.game_manager
        foes = [e for e in gm.enemies if e.hp > 0 and getattr(e, 'faction', None) not in (ALLY, NEUTRAL)]
        xps = [int(getattr(e, 'xp', 0) or 0) for e in foes]
        result = encounter.difficulty([h.level for h in gm.all_characters()], xps)
        return result, sum(1 for xp in xps if xp <= 0)

    def open_encounter(self):
        """Fenster mit der Einschätzung der Begegnung (leicht bis tödlich)."""
        from core import encounter
        result, unknown = self.encounter_rating()
        text = encounter.summary(result)
        if result['monsters'] == 0:
            text = 'Keine kämpfenden Gegner auf der Karte. Verbündete und Neutrale zählen nicht mit.'
        elif unknown:
            verb = ('Gegner hat', 'zählt') if unknown == 1 else ('Gegner haben', 'zählen')
            text += f'\n{unknown} {verb[0]} keine EP-Angabe und {verb[1]} mit 0 EP.'
        content = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(10))
        label = Label(text=text, halign='left', valign='top', size_hint_y=None)
        label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
                   texture_size=lambda w, s: setattr(w, 'height', s[1]))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(label)
        content.add_widget(scroll)
        close = Button(text='Schließen', size_hint_y=None, height=dp(48))
        content.add_widget(close)
        title = 'Begegnung' + (f": {result['label']}" if result['monsters'] and result['rating'] else '')
        popup = create_styled_popup(title=title, content=content, size_hint=(0.92, 0.5))
        close.bind(on_press=lambda *_: popup.dismiss())
        popup.open()
        return result

    def open_xp_award(self):
        """EP besiegter Gegner (oder einen eigenen Betrag) auf die Helden verteilen."""
        from ui.xp_dialog import open_xp_award
        heroes = self.game_manager.all_characters()
        if not heroes:
            create_styled_popup(title='EP verteilen', content=Label(text='Noch keine Helden in der Sitzung.'),
                                size_hint=(0.7, 0.3)).open()
            return None
        return open_xp_award(heroes, int(getattr(self.game_manager, 'xp_pool', 0) or 0), self.award_xp)

    def award_xp(self, total, heroes):
        """EP gleichmäßig verteilen; liefert einen Fehlertext oder None."""
        from core import experience
        gm = self.game_manager
        current = [gm.get_character_or_enemy_by_name(h.name) for h in heroes]
        current = [c for c in current if isinstance(c, Character)]
        if not current:
            return 'Keiner der gewählten Helden ist noch in der Sitzung.'
        try:
            share, changes = experience.distribute(current, total)
        except ValueError as exc:
            return str(exc)
        for changed, message in changes:
            try:
                self.commit_character(changed, f'EP: {message}')
            except ValueError as exc:
                return str(exc)
        gm.xp_pool = max(0, int(getattr(gm, 'xp_pool', 0) or 0) - total)
        ready = [c.name for c, _m in changes if experience.can_level_up(c)]
        self.feed(f'{experience.number(share)} EP für {len(changes)} Helden.'
                  + (f" Stufenaufstieg möglich: {', '.join(ready)}." if ready else ''))
        self.share_with_players('Erfahrungspunkte', f'Jeder Held erhält {experience.number(share)} EP.'
                                + (f" Stufenaufstieg möglich: {', '.join(ready)}." if ready else ''))
        self.checkpoint_archive('EP verteilt')
        return None

    def refresh_hud(self):
        ids = getattr(self, 'ids', None)
        if ids is None or 'figure_card' not in ids:
            return
        gm = self.game_manager
        infos = self.figure_infos()
        current = gm.get_current_turn_info()['name']
        name = self.dm_selected_attacker
        ids['figure_card'].show(name, infos.get(name) if name else None, gm.turn_action_state,
                                active=bool(name) and name == current)
        if 'map_empty_box' in ids:
            self._show_empty_map_hint(ids['map_empty_box'], not (gm.map_data or {}).get('tiles'))
        if 'enemy_turn_button' in ids:
            ids['enemy_turn_button'].disabled = not isinstance(gm.get_character_or_enemy_by_name(current), Enemy)
        if 'hp_buttons' in ids:
            ids['hp_buttons'].disabled = gm.get_character_or_enemy_by_name(name) is None if name else True
        if 'conditions_button' in ids:
            from ui.conditions_dialog import summary
            figure = gm.get_character_or_enemy_by_name(name) if name else None
            ids['conditions_button'].disabled = figure is None
            ids['conditions_button'].text = summary(figure) if figure is not None else 'Zustände'
        if 'inspiration_button' in ids:
            figure = gm.get_character_or_enemy_by_name(name) if name else None
            ids['inspiration_button'].disabled = not isinstance(figure, Character)
            ids['inspiration_button'].text = ('Inspiration: ja' if getattr(figure, 'inspiration', False)
                                              else 'Inspiration')
        if 'round_label' in ids:
            ids['round_label'].text = ('Auf-\nstellung' if self.in_map_setup() else
                                       f'Runde\n[size=24sp]{gm.round_number}[/size]' if current else 'Vor dem\nKampf')
        if 'initiative_bar' in ids and self.in_map_setup():
            ids['initiative_bar'].clear_widgets()
            self.setup_initiative_chips(ids['initiative_bar'])
        elif 'initiative_bar' in ids:
            from ui.game_hud import InitiativeChip
            bar = ids['initiative_bar']
            bar.clear_widgets()
            self.unplaced_chips(bar)  # Helden ohne Platz, z. B. später beigetretene Mitspieler
            active_chip = None
            for roll, figure in gm.initiative_order:
                chip = InitiativeChip(figure, roll, infos.get(figure), active=figure == current,
                                      selected=figure == name)
                chip.bind(on_release=lambda c: self.pick_figure(c.figure_name))
                bar.add_widget(chip)
                if figure == current:
                    active_chip = chip
            if not gm.initiative_order:
                from ui import theme
                hint = Label(text='Noch keine Initiative. „Initiative würfeln“ startet den Kampf.',
                             color=theme.color('MUTED'), size_hint_x=None, width=dp(420), font_size='14sp')
                bar.add_widget(hint)
            scroll = bar.parent
            if active_chip is not None and hasattr(scroll, 'scroll_to'):
                Clock.schedule_once(lambda dt: scroll.scroll_to(active_chip, padding=dp(60), animate=False), 0)

    def log_message(self, message, actor=None):
        self.journal_message(message, actor)
        # A check to prevent errors during __init__
        if hasattr(self, 'ids') and self.ids.get('log_output'):
            from datetime import datetime
            self.ids.log_output.text = (self.ids.log_output.text + f"[{datetime.now():%H:%M:%S}] {message}\n")[-64000:]
        else:
            print(f"LOG: {message}")

    def ask_initiative(self):
        """Kampf beginnen: normal (Gegner, die die Helden nicht bemerkt haben, sind überrascht) oder Hinterhalt."""
        content = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(8))
        text = ('Gegner, die die Helden noch nicht bemerkt haben, sind in der ersten Runde überrascht und setzen aus. '
                'Bei einem Hinterhalt sind stattdessen die Helden überrascht.')
        label = Label(text=text, halign='center', valign='middle', size_hint_y=None, height=dp(96))
        label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        content.add_widget(label)
        popup = create_styled_popup(title='Kampf beginnen', content=content, size_hint=(0.9, 0.5))
        for caption, ambush in (('Initiative würfeln', False), ('Hinterhalt: Helden sind überrascht', True)):
            button = Button(text=caption, size_hint_y=None, height=dp(48))
            button.bind(on_release=lambda _b, a=ambush: (popup.dismiss(), self.roll_initiative_for_all(a)))
            content.add_widget(button)
        cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
        cancel.bind(on_release=popup.dismiss)
        content.add_widget(cancel)
        popup.open()
        return popup

    def roll_initiative_for_all(self, heroes_surprised=False):
        if self.in_map_setup():
            return self.release_map(after=lambda: self.roll_initiative_for_all(heroes_surprised))
        self.sync_online_players()
        if self.place_party_on_starts():
            self.broadcast_map_data()
        players = (list(self.game_manager.online_players.values()) + list(self.game_manager.disconnected_players.values())
                   + list(self.game_manager.offline_players))
        order = self.game_manager.roll_initiative_for_all(players=players, heroes_surprised=bool(heroes_surprised))
        self.log_message('Initiativereihenfolge:\n' + '\n'.join(f'{roll}: {name}' for roll, name in order))
        if hasattr(self, '_feed_lines') and order:
            self.feed('Initiative: ' + ', '.join(f'{name} ({roll})' for roll, name in order))
            known = self.party_known()[1]
            shown = sorted(n for n in self.game_manager.surprised if n in known)
            if shown:
                self.feed('[b]Überrascht:[/b] ' + ', '.join(shown) + ' (setzen den ersten Zug aus)')
        self.show_trap_events()  # Hortaktion vor dem ersten Zug (core/game_lairs.py)
        self.update_ui()
        self.broadcast_game_state()
        if hasattr(self, '_feed_lines'):
            self._after_turn_change()

    def end_turn(self):
        if getattr(self, '_auto_event', None):
            self._auto_event.cancel()
            self._auto_event = None
        self.game_manager.end_turn()
        outcome = getattr(self.game_manager, 'end_turn_outcome', None)  # Gegner fiel am Zugende (Phantastischer Mörder)
        legendary = list(getattr(self.game_manager, 'legendary_events', None) or [])
        self.game_manager.legendary_events = []
        if legendary and hasattr(self, '_feed_lines'):  # legendäre Aktionen am Ende des Zugs
            self._play_events(legendary)
            if any(e.get('result', {}).get('combat_result') == 'VICTORY' for e in legendary):
                outcome = 'VICTORY'
            outcome = outcome or 'LEGENDARY'
        if self.show_trap_events():  # Hortaktion bei Initiative 20 (core/game_lairs.py)
            outcome = outcome or 'LAIR'
        self.selected_object = None
        self.dm_selected_attacker = None
        self.action_mode = 'inspect'
        self._map_feedback = ''
        self.update_ui()
        if outcome:
            self.broadcast_map_data()
        self.broadcast_game_state()
        if outcome == 'VICTORY':
            self.show_terrain_events()
            self.announce_victory()
            return
        if hasattr(self, '_feed_lines'):
            self._after_turn_change()

    def start_next_turn(self):
        # This is now handled internally by game_manager on roll_initiative and end_turn
        pass

    def fresh_game_manager(self):
        """Neuer Spielstand mit den optionalen Regeln aus den Einstellungen dieses Geräts."""
        from utils.helpers import load_settings
        manager = GameManager(logger_func=self.log_message)
        manager.set_optional_rules(load_settings().get('optional_rules', ''))
        return manager

    def open_optional_rules(self):
        """Leitung → Optionale Regeln: Flankieren, Entwaffnen, Überrennen, Durchschlüpfen, Massiver Schaden."""
        from ui.optional_rules_dialog import open_optional_rules

        def changed(rules):
            from core import optional_rules
            self.game_manager.set_optional_rules(rules)
            self.log_message(f'Optionale Regeln: {optional_rules.summary(rules)}.')
            self.broadcast_game_state()
        return open_optional_rules(self.game_manager.optional_rules, changed)

    def broadcast_game_state(self):
        current_turn_info = self.game_manager.get_current_turn_info()
        _visible, known = self.party_known()
        current = current_turn_info['name']
        hidden_turn = bool(current) and current not in known
        state = {
            'players': list(self.game_manager.online_players.keys()),
            'initiative': [entry for entry in self.game_manager.initiative_order if entry[1] in known],
            'current_turn': 'Unbekannt' if hidden_turn else current,
            'current_turn_pos': None if hidden_turn else current_turn_info['pos'],
            'turn_action_state': dict(current_turn_info['state']),
            'round': getattr(self.game_manager, 'round_number', 0),
            'figures': {n: i for n, i in self.figure_infos(public=True).items() if n in known},
            'map_setup': bool(self.in_map_setup()),
            'optional_rules': list(getattr(self.game_manager, 'optional_rules', ())),
        }
        self.network_manager.broadcast_message("GAME_STATE_UPDATE", state)
        with self.network_manager.lock:
            clients = list(self.network_manager.clients.items())
        for addr, info in clients:
            if not info.get('approved', True):
                continue
            char = self.game_manager.get_character_or_enemy_by_name(info['character'].name)
            if isinstance(char, Character) and char.character_id == info['character'].character_id:
                self.network_manager.send_message(addr, 'SYNC_CHARACTER', char.to_dict())

    def update_initiative_ui(self):
        initiative_list_widget = self.ids.initiative_list
        initiative_list_widget.clear_widgets()
        current_turn_name = self.game_manager.get_current_turn_info()['name']

        for i, (roll, name) in enumerate(self.game_manager.initiative_order):
            text = f"{roll}: {name}"
            label = Label(text=text, size_hint_y=None, height=dp(48))
            if name == current_turn_name:
                label.color = (0.2, 1, 0.2, 1)
                label.bold = True
            initiative_list_widget.add_widget(label)
        self.ids.current_turn_label.text = f"Am Zug: {current_turn_name or 'Niemand'}"

    def create_enemy_instance(self, name, data, instance):
        from utils.enemy_catalog import numbered_name
        taken = [enemy.name for enemy in self.game_manager.enemies]
        unique_name = numbered_name(name, taken)
        while self.game_manager.get_character_or_enemy_by_name(unique_name):
            taken.append(unique_name)
            unique_name = numbered_name(name, taken)

        new_enemy = enemy_from_data(unique_name, data)
        self.game_manager.enemies.append(new_enemy)
        self.game_manager.add_to_running_initiative(new_enemy)
        self.update_enemies_list_ui()
        self.broadcast_game_state()
        self.log_message(f"Gegner '{unique_name}' hinzugefügt.")
        if hasattr(self, 'enemy_popup'): self.enemy_popup.dismiss()

    def show_enemy_stats(self, enemy, instance):
        content = BoxLayout(orientation='vertical', spacing=5, padding=10)
        content.add_widget(Label(text=f"Name: {enemy.name}"))
        content.add_widget(Label(text=f"TP: {enemy.hp}"))
        content.add_widget(Label(text=f"RK: {enemy.armor_class}"))
        attacks_str = ", ".join([f"{a['name']} ({a['damage']})" for a in enemy.attacks])
        content.add_widget(Label(text=f"Angriffe: {attacks_str}"))
        create_styled_popup(title="Gegner-Statistiken", content=content, size_hint=(0.6, 0.5)).open()

    def do_load_map(self, filename, instance):
        try:
            path = safe_save_path(get_user_saves_dir('maps'), filename)
            loaded = decode_map(read_json(path))
            enemies = None
            names = loaded.get('enemies')
            if isinstance(names, list):
                enemies = []
                for n in names:
                    if isinstance(n, dict):
                        enemies.append(Enemy.from_dict(n))
                        continue
                    st = ENEMY_DATA.get(str(n).split('#')[0].strip())
                    if st:
                        enemies.append(enemy_from_data(str(n), st))
            offline = None
            if 'offline_players' in loaded:
                offline = [Character.from_dict(p) for p in loaded['offline_players'] if isinstance(p, dict)]
        except Exception as e:
            create_styled_popup(title='Ladefehler', content=Label(text=f'Karte konnte nicht geladen werden:\n{e}'), size_hint=(0.7, 0.5)).open()
            return
        self.game_manager.map_data = loaded
        if enemies is not None:
            self.game_manager.enemies = enemies
        self.register_map_figures()
        self.place_party_on_starts()
        self.begin_map_setup()
        self.log_message(f"Map '{filename}' geladen.")
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if hasattr(self, 'load_map_popup_widget'):
            self.load_map_popup_widget.dismiss()

    def broadcast_map_data(self):
        md = self.game_manager.map_data
        if not md:
            return
        if getattr(self.game_manager, 'mounts', None):
            self.game_manager.check_mounts()  # Reiter und Reittiere abgleichen (core/game_mounts.py)
        if getattr(self.game_manager, 'terrain_events', None):
            self.show_terrain_events()  # Stürze und Ersticken (core/game_terrain.py), bevor die Karte rausgeht
        if self.in_map_setup():
            self.network_manager.broadcast_message('MAP_DATA', encode_map(self.setup_player_map()))
            return
        visible, known = self.party_known()
        dim = self.game_manager.party_dim() & visible
        explored = self.game_manager.explored() | visible
        tiles = {}
        for pos, tile in (md.get('tiles') or {}).items():
            if pos not in explored:
                continue  # Unerkundete Felder bleiben auf Spielergeräten unbekannt.
            tile = copy.deepcopy(tile)
            if tile.get('object') and tile['object'] not in known:
                tile['object'] = None
                tile.pop('mount', None)
            tiles[pos] = tile
        player_map = {
            'rows': md.get('rows'),
            'cols': md.get('cols'),
            'enemies': [],
            'tiles': tiles,
            'fog': {'explored': [list(p) for p in sorted(explored)], 'visible': [list(p) for p in sorted(visible)],
                    'dim': [list(p) for p in sorted(dim)]},
        }
        if hasattr(self, '_feed_lines'):
            found = self.game_manager.pop_sightings()
            if found:
                self.feed(f"[color=f5b942]Die Helden entdecken {', '.join(found)}![/color]")
        if md.get('artwork'):
            from utils.map_document import public_artwork
            player_map['artwork'] = public_artwork(md['artwork'])
        if md.get('region_context'):
            from utils.map_region_context import public_context
            player_map['region_context'] = public_context(md['region_context'], md['rows'], md['cols'])
        if md.get('cartography_scale'):
            player_map['cartography_scale'] = copy.deepcopy(md['cartography_scale'])
        if md.get('look'):
            player_map['look'] = md['look']  # Steinboden oder Pergament wie bei der Spielleitung
        from core import zones as zone_data
        shown = []
        for zone in zone_data.map_zones(md):  # Zauberflächen, soweit die Helden die Felder kennen
            cells = [list(c) for c in sorted(zone_data.zone_tiles(md, zone)) if c in explored]
            if cells:
                shown.append(dict(zone, tiles=cells))
        if shown:
            player_map['zones'] = shown
        from core import objects
        for pos, tile in player_map['tiles'].items():
            furn = tile.get('furniture')
            if isinstance(furn, dict):
                furn.pop('is_mimic', None)
                furn.pop('contents', None)
                furn.pop('dc', None)
                furn.pop('lock_dc', None)  # SG des Schlosses kennt nur die Spielleitung
                if not furn.get('needle_found'):
                    furn.pop('needle', None)  # verborgene Giftnadel (core/traps.py)
                if item_hidden(furn.get('type')) and not furn.get('found'):
                    tile['furniture'] = None
            if tile.get('type') == 'Trigger':
                tile['type'] = 'Floor'
                tile.pop('trigger_message', None)
            if objects.hidden_door(tile):  # unentdeckte Geheimtür: für die Spieler eine Wand wie nebenan
                around = [md['tiles'].get((pos[0] + dr, pos[1] + dc)) for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))]
                style = next((t.get('style') for t in around if isinstance(t, dict) and t.get('type') == 'Wall'
                              and t.get('style')), None)
                for key in ('open', 'locked', 'arcane', 'secret', 'found', 'damage', 'broken', 'style'):
                    tile.pop(key, None)
                tile['type'] = 'Wall'
                if style:
                    tile['style'] = style
            tile.pop('lock_dc', None)
            tile.pop('secret_dc', None)
        self.network_manager.broadcast_message('MAP_DATA', encode_map(player_map))

    def register_map_figures(self):
        gm = self.game_manager
        md = gm.map_data or {}
        # Map-editor returns and loaded maps must use the same character data as the session.
        for raw in md.get('offline_players', []):
            char = raw if isinstance(raw, Character) else Character.from_dict(raw)
            if not gm.get_character_or_enemy_by_name(char.name):
                gm.offline_players.append(char)
        for raw in md.get('online_players', []):
            char = raw if isinstance(raw, Character) else Character.from_dict(raw)
            if not gm.get_character_or_enemy_by_name(char.name):
                gm.disconnected_players[char.name] = char
        definitions = {e['name']: e for e in md.get('enemies', []) if isinstance(e, dict)}
        for name in [n for tile in md.get('tiles', {}).values() for n in (tile.get('object'), tile.get('mount'))]:
            if not name or gm.get_character_or_enemy_by_name(name):
                continue
            data = definitions.get(name) or ENEMY_DATA.get(name.split('#')[0].strip())
            if data:
                enemy = Enemy.from_dict(dict(data, name=name)) if name in definitions else enemy_from_data(name, data)
                gm.enemies.append(enemy)
                gm.add_to_running_initiative(enemy)

    def update_map_controls(self):
        if 'actor_selector' not in self.ids:
            return
        gm = self.game_manager
        names = list(dict.fromkeys(
            [p.name for p in gm.online_players.values()] + list(gm.disconnected_players)
            + [p.name for p in gm.offline_players] + [e.name for e in gm.enemies]
            + [t[k] for t in (gm.map_data or {}).get('tiles', {}).values() for k in ('object', 'mount') if t.get(k)]))
        current = gm.get_current_turn_info()['name']
        if self.dm_selected_attacker not in names:
            placed = [n for n in names if gm.find_object_pos(n) is not None]
            self.dm_selected_attacker = current if current in placed else (placed[0] if placed else (names[0] if names else None))
        name = self.dm_selected_attacker
        self._selector_updating = True
        self.ids.actor_selector.values = names
        self.ids.actor_selector.text = name or 'Figur wählen'
        self._selector_updating = False
        position = gm.find_object_pos(name) if name else None
        active = bool(name and position is not None)
        self.ids.dm_move_button.disabled = not active
        self.ids.dm_attack_button.disabled = not active or gm.get_character_or_enemy_by_name(name) is None
        self.ids.dm_interact_button.disabled = not active
        figure = gm.get_character_or_enemy_by_name(name) if name else None
        if 'dm_spell_button' in self.ids:
            from core import spells
            self.ids.dm_spell_button.disabled = not active or not (isinstance(figure, Character)
                                                                   and spells.castable(figure))
        if 'dm_feature_button' in self.ids:
            self.ids.dm_feature_button.disabled = not active or not isinstance(figure, Character)
        self.ids.dm_place_button.disabled = not name or not gm.map_data
        self.ids.dm_end_turn_button.disabled = not current
        rules = self._rules_actor(name)
        state = gm.turn_action_state or {}
        if self.in_map_setup():
            self.ids.dm_map_status.text = ('Aufstellung: Helden auf die Karte setzen. Die Spieler sehen die Karte '
                                           'erst nach „Karte freigeben“.')
        elif current:
            mode_text = 'Regeln aktiv' if getattr(self, 'rules_mode', False) else 'freie DM-Steuerung'
            self.ids.dm_map_status.text = (f"Runde {getattr(gm, 'round_number', 0) or 1} · Am Zug: {current}"
                                           f" · {mode_text}")
        else:
            self.ids.dm_map_status.text = ('Freies Spiel – Initiative würfeln startet den Kampf. '
                                           'Der DM darf jederzeit handeln.')
        from core import light
        if gm.map_data and light.ambient(gm.map_data) != light.BRIGHT_AMBIENT and not self.in_map_setup():
            self.ids.dm_map_status.text += f' · Licht: {light.AMBIENT_LABELS[light.ambient(gm.map_data)]}'
        from core import environment
        if environment.weather(gm.map_data) and not self.in_map_setup():
            self.ids.dm_map_status.text += f' · Wetter: {environment.weather_short(gm.map_data)}'
        from core import lairs
        if lairs.is_lair(gm.map_data) and not self.in_map_setup():
            self.ids.dm_map_status.text += ' · Hort'
        from core import zones
        active = zones.map_zones(gm.map_data) if gm.map_data and not self.in_map_setup() else []
        if active:  # Wolken, Geisterwächter, Mondstrahl …
            self.ids.dm_map_status.text += ' · ' + ', '.join(zones.label(z) for z in active[:3]) + (
                ' …' if len(active) > 3 else '')
        feature_target = (getattr(self, '_feature_choice', None) or {}).get('target')
        item_name = (getattr(self, '_item_choice', None) or {}).get('name', 'Gegenstand')
        spell_name = (getattr(self, '_spell_choice', None) or {}).get('name')
        hint = {'inspect': 'Figur antippen, um sie auszuwählen. Gold: am Zug. Akzentfarbe: Auswahl.',
                'move': 'DM-Bewegung: freies markiertes Feld antippen. Andere Figur = neue Auswahl.',
                'attack': 'DM-Angriff: Zielfigur antippen. Spieleraktionen werden nicht verbraucht.',
                'place': 'Ein freies Feld antippen. Die ausgewählte Figur wird dort platziert.',
                'interact': 'DM-Interaktion: grün markierten Gegenstand antippen; Entfernung spielt keine Rolle.',
                'item': f'{item_name}: Zielfeld antippen (Kegel und Linie: Richtung).',
                'spell': f"{spell_name or 'Zauber'}: Ziel antippen (Kegel und Linie: Richtung).",
                'feature': f"{(getattr(self, '_feature_choice', None) or {}).get('name', 'Fähigkeit')}: "
                           + {'foe': 'Ziel antippen.', 'tile': 'Feld antippen.'}.get(feature_target,
                                                                                    'Verbündeten antippen.')
                }.get(self.action_mode, '')
        if self.action_mode == 'look':
            hint = self.look_hint(name)
        if self.action_mode in ('inspect', 'look') and figure is not None:
            from core import class_features as cf
            sight = light.senses_text(light.figure_senses(figure))
            lit = cf.effect(figure, cf.LIGHT_ITEM) or cf.effect(figure, cf.LIGHT_SPELL)
            inside = [z['spell'] for z in zones.zones_at(gm.map_data, position)] if position is not None else []
            extra = ', '.join(t for t in (sight, f"trägt {lit['name']}" if lit else '',
                                          f"steht in {', '.join(inside)}" if inside else '') if t)
            if extra:
                hint += f' {name}: {extra}.'
        if rules and self.action_mode == 'move':
            hint = (f"{name}: markiertes Feld antippen ({state.get('movement_left', 0)} Felder übrig)."
                    + (' Rot markierte Gegner antippen = Angriff.' if gm.can_attack_now() else ''))
        elif rules and self.action_mode == 'attack':
            hint = (f'{name}: rot markiertes Ziel in Reichweite antippen.' if gm.can_attack_now()
                    else f'{name} hat in diesem Zug keinen Angriff mehr.')
        elif rules and self.action_mode == 'interact':
            hint = f'{name}: grün markierten Gegenstand daneben antippen (Truhe, Tür, Fass …).'
        if name and position is None and self.action_mode != 'place':
            hint = f'{name} fehlt auf der Karte. Mit Platzieren ein freies Feld wählen.'
        elif name and gm.get_character_or_enemy_by_name(name) is None:
            hint = f'{name}: Nur Kartenfigur, keine Kampfwerte. Bewegen und Interagieren sind möglich.'
        self.ids.dm_map_hint.text = self._map_feedback or hint
        try:
            from ui import theme
            active_color = tuple(theme.ACCENT_FILL)
        except Exception:
            active_color = (0.25, 0.65, 1, 1)
        for ident, mode in (('dm_move_button', 'move'), ('dm_attack_button', 'attack'), ('dm_place_button', 'place'),
                            ('dm_interact_button', 'interact'), ('dm_item_button', 'item'),
                            ('dm_spell_button', 'spell'), ('dm_feature_button', 'feature'), ('dm_look_button', 'look')):
            if ident in self.ids:
                self.ids[ident].background_color = active_color if mode == self.action_mode else (1, 1, 1, 1)
        spent = bool(current) and state.get('movement_left', 0) <= 0 and not gm.can_attack_now()
        self.ids.dm_end_turn_button.background_color = active_color if spent else (1, 1, 1, 1)
        free_tiles = [pos for pos, tile in (gm.map_data or {}).get('tiles', {}).items()
                      if not tile_blocks(tile)]
        self.highlight_style = 'move'
        if rules and self.action_mode == 'move' and position is not None:
            self.highlighted_tiles = list(reachable_tiles(gm.map_data, position, state.get('movement_left', 0),
                                                          gm.profile_of(name)))
        elif self.action_mode in ('move', 'place') and name:
            self.highlighted_tiles = free_tiles
            self.highlight_style = 'soft'
        else:
            self.highlighted_tiles = []
        if rules and self.action_mode in ('move', 'attack'):
            self.target_tiles = gm.attack_targets(name) if gm.can_attack_now() else []
        elif self.action_mode == 'attack' and position is not None:
            self.target_tiles = [pos for pos, tile in (gm.map_data or {}).get('tiles', {}).items()
                                 if tile.get('object') and pos != position]
        elif self.action_mode == 'spell' and name and spell_name:  # Feuerpfeil: Gegner in Sicht und Reichweite
            self.target_tiles = gm.spell_targets(name, spell_name)
            from core import spells
            if not self.target_tiles and not self._map_feedback and spells.target_side(spell_name):
                self.ids.dm_map_hint.text = spells.no_target_text(spell_name)
        else:
            self.target_tiles = []
        self.look_tiles = self.marked_look_tiles(name, position, rules)
        if (rules and self.action_mode == 'interact' and position is not None and not self.look_tiles
                and not self._map_feedback):
            self.ids.dm_map_hint.text = (f'{name}: Daneben ist nichts zum Benutzen. Grün markiert wäre eine Tür, '
                                         'eine Truhe oder ein Hebel.')
        self.refresh_hud()

    def look_view(self, name):
        """Aus wessen Sicht „Ansehen“ zeigt: (sichtbare Felder oder None = alle, Spielleitungswissen, Betrachter).
        Mit „Regeln prüfen“ die gewählte Figur: nur, was sie gerade sieht, ohne Geheimnisse (Mimic, verborgene Falle,
        Auslöser, Inhalt). Kartenfiguren ohne Werte: Sicht der Gruppe. Ohne Regeln: die Spielleitung sieht alles."""
        gm = self.game_manager
        if not getattr(self, 'rules_mode', False):
            return None, True, None
        seen = gm.figure_view(name)
        if seen is None:
            return gm.party_sight()[0], False, None
        return seen, False, name

    def look_hint(self, name):
        seen, _dm, viewer = self.look_view(name)
        if seen is None:
            return ('Ansehen (Spielleitung): alles ist grün markiert, auch Verborgenes wie Fallen, Auslöser und Mimics. '
                    'Antippen erklärt es.')
        who = viewer or 'die Gruppe'
        return (f'Ansehen aus Sicht von {who}: grün ist, was {who} gerade sieht. Antippen erklärt es. '
                'Alles sehen: „Regeln prüfen“ ausschalten.')

    def marked_look_tiles(self, name, position, rules):
        """Grüne Kreise: Ansehen markiert, was der Betrachter sieht (siehe look_view), Benutzen nur, was die Figur
        gerade erreicht (Regeln: daneben; freie DM-Steuerung: überall)."""
        from core import map_look
        md = self.game_manager.map_data
        if not (md or {}).get('tiles') or self.in_map_setup():
            return []
        if self.action_mode == 'look':
            seen, dm, _viewer = self.look_view(name)
            return map_look.look_tiles(md, dm=dm, seen=seen)
        if self.action_mode == 'interact' and name and position is not None:
            return map_look.use_tiles(md, position, dm=False) if rules else map_look.use_tiles(md)
        return []

    def look_at(self, pos):
        """Ansehen: sagen, was auf dem Feld ist und wie man es nutzt, aus Sicht der gewählten Figur (look_view).
        Figuren werden beschrieben, nicht ausgewählt, damit die Sicht nicht wechselt."""
        from core import map_look
        tile = ((self.game_manager.map_data or {}).get('tiles') or {}).get(pos)
        if not tile:
            return
        seen, dm, viewer = self.look_view(self.dm_selected_attacker)
        if seen is not None and pos not in seen:
            text = (f"{viewer or 'Die Gruppe'} sieht dieses Feld nicht. Wände, geschlossene Türen und Dunkelheit "
                    'verdecken die Sicht.')
        elif tile.get('object'):
            text = map_look.describe_figure(tile['object'], self.figure_infos().get(tile['object']))
        else:
            text = map_look.describe(tile, dm=dm)
        self._map_feedback = text
        self.update_map_view()
        self.show_map_toast(text, seconds=6.0)

    def select_map_actor(self, name):
        if getattr(self, '_selector_updating', True):
            return
        if not self.game_manager.get_character_or_enemy_by_name(name) and self.game_manager.find_object_pos(name) is None:
            return
        self.dm_selected_attacker = name
        on_map = self.game_manager.find_object_pos(name) is not None
        if self.in_map_setup():
            self.action_mode = 'place'  # Aufstellung: umstellen ohne Weg, Türen oder Fallen
        elif getattr(self, 'rules_mode', False) and on_map:
            # Im Regelmodus bewegt Antippen nur die Figur am Zug; andere werden angesehen.
            self.action_mode = 'move' if self._rules_actor(name) else 'inspect'
        else:
            self.action_mode = 'move' if on_map else 'place'
        self._map_feedback = ''
        self.update_map_view()

    def select_map_action(self, mode):
        self.action_mode = mode
        self._map_feedback = ''
        self.update_map_view()

    def map_feedback(self, message):
        self._map_feedback = action_reason(message)
        self.log_message(self._map_feedback)
        self.update_map_view()
        self.show_map_toast(self._map_feedback)

    def show_map_toast(self, text, seconds=4.0):
        """Meldung unten auf der Karte: sichtbar, auch wenn der Hinweis in der Seitenleiste außer Sicht ist
        (Handy: unter den Knöpfen, PC: am unteren Rand), z. B. „Keine Sichtlinie“ beim Zaubern."""
        ids = getattr(self, 'ids', None)
        toast = ids.get('dm_map_toast') if hasattr(ids, 'get') else None
        if toast is None or not text:
            return
        from kivy.animation import Animation
        Animation.cancel_all(toast)
        toast.text = str(text)
        toast.opacity = 1
        (Animation(opacity=1, duration=seconds) + Animation(opacity=0, duration=0.6)).start(toast)

    def handle_tile_click(self, instance, touch, row, col):
        if getattr(touch, 'is_mouse_scrolling', False):
            return
        if getattr(touch, 'button', 'left') == 'right':
            self.handle_right_click(row, col)
        else:
            self.handle_left_click(row, col)

    def handle_left_click(self, row, col):
        tile = (self.game_manager.map_data or {}).get('tiles', {}).get((row, col))
        if not tile:
            return
        name = self.dm_selected_attacker
        target = tile.get('object')
        gm = self.game_manager
        if (target and target != name and self.action_mode in ('move', 'attack') and self._rules_actor(name)
                and (row, col) in self.game_manager.attack_targets(name)
                and self.game_manager.can_attack_now()):
            pick_stack_target(tile, name, lambda chosen: self.dm_attack(name, chosen))  # Gespann: Reiter oder Tier
        elif (self.action_mode == 'place' and name and target and target != name and not tile.get('mount')
              and not gm.partner_of(name) and gm.get_character_or_enemy_by_name(name) is not None
              and gm.get_character_or_enemy_by_name(target) is not None
              and (not gm.mount_problem(gm.get_character_or_enemy_by_name(name),
                                        gm.get_character_or_enemy_by_name(target), dm_override=True)
                   or not gm.mount_problem(gm.get_character_or_enemy_by_name(target),
                                           gm.get_character_or_enemy_by_name(name), dm_override=True))):
            success, message = gm.place_object(name, (row, col))  # auf ein Reittier gestellt: sitzt auf
            self.map_feedback(message)
            if success:
                self.action_mode = 'inspect'
                self.broadcast_map_data()
                self.broadcast_game_state()
                self.update_ui()
        elif tile.get('mount') and name == target and self.action_mode in ('inspect', 'move', 'place'):
            self.select_map_actor(tile['mount'])  # zweites Antippen des Reiters wählt das Reittier
        elif self.action_mode == 'look':
            self.look_at((row, col))
        elif self.action_mode == 'inspect' and not tile.get('object'):
            from core import map_look
            seen, dm, _viewer = self.look_view(name)
            if map_look.lookable(tile, dm=dm) and (seen is None or (row, col) in seen):
                self.look_at((row, col))  # Truhe, Tür … auch ohne „Ansehen“ erklären
            else:
                self.map_feedback('Zuerst eine Figur und eine Aktion wählen. '
                                  '„Ansehen“ markiert, was es zu sehen gibt.')
        elif tile.get('object') and self.action_mode in ('inspect', 'move', 'place'):
            self.select_map_actor(tile['object'])
        elif self.action_mode == 'place' and name:
            success, message = self.game_manager.place_object(name, (row, col))
            self.map_feedback(message)
            if success:
                self.action_mode = 'inspect'
                if self.in_map_setup():
                    self.setup_placed(name)
                self.broadcast_map_data()
                self.broadcast_game_state()
                self.update_ui()
        elif self.action_mode == 'move' and name:
            self.move_object(name, (row, col))
        elif self.action_mode == 'attack' and name:
            self.handle_right_click(row, col)
        elif self.action_mode == 'interact' and name:
            success, message = self.dm_interact(name, (row, col))
            self.map_feedback(message)
            self.broadcast_game_state()
        elif self.action_mode == 'item' and name and getattr(self, '_item_choice', None):
            self._dm_aim(tile, True, lambda: self.dm_use_item(name, (row, col)))
        elif self.action_mode == 'spell' and name and getattr(self, '_spell_choice', None):
            self._dm_aim(tile, single_target_spell((self._spell_choice or {}).get('name')),
                         lambda: self.dm_cast_spell(name, (row, col)))
        elif self.action_mode == 'feature' and name and getattr(self, '_feature_choice', None):
            self._dm_aim(tile, (self._feature_choice or {}).get('target') in ('foe', 'ally'),
                         lambda: self.dm_use_feature(name, (row, col)))
        elif tile.get('object'):
            self.select_map_actor(tile['object'])
        else:
            self.map_feedback('Zuerst eine Figur und eine Aktion wählen.')

    def choose_item_action(self):
        """Gegenstandsaktion für den gewählten Helden (Zauberstab, Wurfgegenstand, Heilerset …)."""
        name = self.dm_selected_attacker
        hero = self.game_manager.get_character_or_enemy_by_name(name) if name else None
        if not isinstance(hero, Character):
            self.map_feedback('Zuerst einen Helden wählen. Gegner nutzen ihre Spezialangriffe über die Gegner-KI.')
            return None
        from ui.item_action_picker import needs_target, open_item_action_picker

        def picked(entry):
            self._item_choice = {'index': entry['index'], 'name': entry['name']}
            if needs_target(entry['action']):
                self.select_map_action('item')
            else:
                self.dm_use_item(name, self.game_manager.find_object_pos(name))
        return open_item_action_picker(hero, picked, title=f'{name}: Gegenstand einsetzen')

    def choose_spell_action(self):
        """Kampfzauber für den gewählten Helden (Feuerpfeil, Heilendes Wort, Feuerball …)."""
        name = self.dm_selected_attacker
        hero = self.game_manager.get_character_or_enemy_by_name(name) if name else None
        if not isinstance(hero, Character):
            self.map_feedback('Zuerst einen Helden wählen. Gegner nutzen ihre Fähigkeiten über die Gegner-KI.')
            return None
        from core import spells
        from ui.spell_picker import open_spell_picker

        def picked(choice):
            self._spell_choice = choice
            if spells.needs_target(choice['name']):
                self.select_map_action('spell')
                if spells.target_side(choice['name']) and not self.target_tiles:  # z. B. Tür zu: gleich sagen
                    self.show_map_toast(spells.no_target_text(choice['name']), seconds=5.0)
            else:
                self.dm_cast_spell(name, self.game_manager.find_object_pos(name))
        return open_spell_picker(hero, picked, title=f'{name}: Zauber wirken')

    def choose_feature_action(self):
        """Klassenaktion für den gewählten Helden (Zweite Luft, Kampfrausch, Handauflegen …)."""
        name = self.dm_selected_attacker
        hero = self.game_manager.get_character_or_enemy_by_name(name) if name else None
        if not isinstance(hero, Character):
            self.map_feedback('Zuerst einen Helden wählen. Gegner nutzen ihre Fähigkeiten über die Gegner-KI.')
            return None
        from ui.feature_picker import open_feature_picker
        rules = self._rules_actor(name)

        def picked(entry):
            self._feature_choice = entry
            if entry['target']:
                self.select_map_action('feature')
            else:
                self.dm_use_feature(name, None)
        state = self.game_manager.turn_action_state if rules else {'attacks_left': 1}
        return open_feature_picker(hero, state, picked, title=f'{name}: Fähigkeit einsetzen',
                                   rules=self.game_manager.optional_rules)

    def dm_use_feature(self, name, pos):
        choice = getattr(self, '_feature_choice', None) or {}
        result = self.game_manager.use_feature(name, choice.get('key'), choice.get('option'), pos,
                                               dm_override=not self._rules_actor(name))
        if not result.get('success'):
            self.map_feedback(result.get('reason'))
            return result
        self._feature_choice = None
        self.action_mode = 'inspect'
        self._ability_effect(result)
        self.feed(result.get('text', ''))
        self.map_feedback(result.get('text', ''))
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if result.get('combat_result') == 'VICTORY':
            self.announce_victory()
        return result

    def toggle_inspiration(self):
        """Inspiration für den gewählten Helden geben oder zurücknehmen."""
        name = self.dm_selected_attacker
        hero = self.game_manager.get_character_or_enemy_by_name(name) if name else None
        if not isinstance(hero, Character):
            self.map_feedback('Inspiration gibt es nur für Helden.')
            return None
        changed = copy.deepcopy(hero)
        changed.inspiration = not bool(getattr(hero, 'inspiration', False))
        text = f'{name} erhält Inspiration.' if changed.inspiration else f'{name}: Inspiration zurückgenommen.'
        try:
            self.commit_character(changed, f'DM: {text}')
        except ValueError as exc:
            self.map_feedback(str(exc))
            return None
        self.feed(text)
        self.map_feedback(text)
        self.update_ui()
        self.broadcast_game_state()
        return changed.inspiration

    def dm_cast_spell(self, name, pos):
        choice = getattr(self, '_spell_choice', None) or {}
        from core import spells
        if choice.get('metamagic') == 'twinned' and 'first' not in choice and spells.needs_target(choice.get('name')):
            choice['first'] = pos
            self.map_feedback('Doppelter Zauber: jetzt das zweite Ziel antippen.')
            return {'success': False, 'reason': 'Zweites Ziel fehlt.'}
        first = choice.get('first')
        result = self.game_manager.cast_spell_action(name, choice.get('name'), choice.get('level'),
                                                     tuple(first) if first else pos,
                                                     dm_override=not self._rules_actor(name),
                                                     metamagic=choice.get('metamagic'), twin_pos=pos if first else None,
                                                     option=choice.get('option'), ritual=bool(choice.get('ritual')))
        if not result.get('success') and first:
            choice.pop('first', None)  # neu beginnen: erstes Ziel wieder antippen
        if not result.get('success'):
            self.map_feedback(result.get('reason'))
            return result
        self._spell_choice = None
        self.action_mode = 'inspect'
        self._face_react(name, 'attack')
        self._ability_effect(result)
        self.feed(result.get('text', ''))
        self.map_feedback(result.get('text', ''))
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if result.get('combat_result') == 'VICTORY':
            self.announce_victory()
        return result

    def dm_use_item(self, name, pos):
        choice = getattr(self, '_item_choice', None) or {}
        hero = self.game_manager.get_character_or_enemy_by_name(name)
        index = choice.get('index')
        if (not isinstance(hero, Character) or type(index) is not int or not 0 <= index < len(hero.inventory)
                or hero.inventory[index].get('name') != choice.get('name')):
            self.map_feedback('Der Gegenstand ist nicht mehr im Inventar.')
            return None
        result = self.game_manager.use_item_action(name, index, pos, dm_override=not self._rules_actor(name))
        if not result.get('success'):
            self.map_feedback(result.get('reason'))
            return result
        self._item_choice = None
        self.action_mode = 'inspect'
        self._ability_effect(result)
        self.feed(result.get('text', ''))
        self.map_feedback(result.get('text', ''))
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        if result.get('combat_result') == 'VICTORY':
            self.announce_victory()
        return result

    def _dm_aim(self, tile, ask, run):
        """Gespann auf dem Zielfeld (core/game_mounts.py): erst fragen, ob Reiter oder Reittier gemeint ist."""
        gm = self.game_manager

        def go(name=None):
            gm.focus_name = name
            try:
                run()
            finally:
                gm.focus_name = None
        if ask and stack_names(tile):
            pick_stack_target(tile, None, go, verb='meinen')
        else:
            go()

    def _take_focus(self, payload):
        """Ziel, das der Spieler bei einem Gespann gewählt hat (Reiter oder Reittier)."""
        focus = payload.get('focus')
        self.game_manager.focus_name = focus if isinstance(focus, str) and 0 < len(focus) <= 120 else None

    def handle_right_click(self, row, col):
        tile = (self.game_manager.map_data or {}).get('tiles', {}).get((row, col), {})
        if not self.dm_selected_attacker or not tile.get('object'):
            self.map_feedback('Zuerst eine Figur wählen, dann eine Zielfigur antippen.')
            return
        attacker = self.dm_selected_attacker
        pick_stack_target(tile, attacker, lambda target: self.dm_attack(attacker, target))

    def dm_attack(self, attacker_name, target_name):
        attacker = self.game_manager.get_character_or_enemy_by_name(attacker_name)
        if isinstance(attacker, Enemy) and len(attacker.attacks) > 1:
            content = BoxLayout(orientation='vertical', spacing=dp(8))
            popup = create_styled_popup(title='Angriff wählen', content=content, size_hint=(0.85, 0.7))
            scroll = ScrollView()
            grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
            grid.bind(minimum_height=grid.setter('height'))
            for attack in attacker.attacks:
                button = Button(text=f"{attack['name']} ({attack.get('damage', '')})", size_hint_y=None, height=dp(48))
                def choose(instance, attack=attack):
                    popup.dismiss()
                    self._execute_dm_attack(attacker, target_name, attack)
                button.bind(on_release=choose)
                grid.add_widget(button)
            scroll.add_widget(grid)
            content.add_widget(scroll)
            popup.open()
        elif isinstance(attacker, Character) and self._hero_attack_options(attacker):
            self._open_hero_attack_options(attacker, target_name)
        elif attacker:
            self._execute_dm_attack(attacker, target_name, None)
        else:
            self.map_feedback('Angreifer nicht vorhanden.')

    @staticmethod
    def _hero_attack_options(hero):
        from core import class_features
        return class_features.attack_options(hero)

    def _open_hero_attack_options(self, attacker, target_name):
        """Göttlicher Schlag, Lähmschlag, Rücksichtslos oder Inspiration vor dem Angriff eines Helden wählen."""
        from kivy.uix.togglebutton import ToggleButton
        from kivy.uix.widget import Widget
        offered = self._hero_attack_options(attacker)
        content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(6))
        popup = create_styled_popup(title=f'{attacker.name} greift {target_name} an', content=content,
                                    size_hint=(0.85, 0.75))
        toggles = {}
        if offered.get('smite'):
            row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
            row.add_widget(Label(text='Göttlicher Schlag', size_hint_x=0.4))
            for level in offered['smite'][:4]:
                button = ToggleButton(text=f'Grad {level}', group=f'dm-smite-{id(popup)}')
                button.smite = level
                row.add_widget(button)
                toggles.setdefault('smite', []).append(button)
            content.add_widget(row)
        state = self.game_manager.turn_action_state or {}
        if offered.get('open_hand') and state.get('attacks_left', 0) <= 0 and state.get('flurry_left', 0) > 0:
            from core.subclasses import OPEN_HAND
            row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
            row.add_widget(Label(text='Offene Hand', size_hint_x=0.3))
            for kind, label in OPEN_HAND.items():
                button = ToggleButton(text=label, group=f'dm-hand-{id(popup)}')
                button.hand = kind
                row.add_widget(button)
                toggles.setdefault('open_hand', []).append(button)
            content.add_widget(row)
        for key, text in (('stun', 'Lähmschlag (1 Ki)'), ('reckless', 'Rücksichtsloser Angriff'),
                          ('hurl', 'Durch die Hölle schleudern (10W10)'),
                          ('inspiration', 'Inspiration einsetzen (Vorteil)')):
            if offered.get(key):
                toggles[key] = ToggleButton(text=text, size_hint_y=None, height=dp(46))
                content.add_widget(toggles[key])
        content.add_widget(Widget())
        go = Button(text='Angreifen', bold=True, size_hint_y=None, height=dp(50))
        cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(46))
        content.add_widget(go)
        content.add_widget(cancel)
        popup.attack_toggles = toggles

        def attack(*_):
            options = {}
            for button in toggles.get('smite', []):
                if button.state == 'down':
                    options['smite'] = button.smite
            for button in toggles.get('open_hand', []):
                if button.state == 'down':
                    options['open_hand'] = button.hand
            for key in ('stun', 'reckless', 'hurl', 'inspiration'):
                if key in toggles and toggles[key].state == 'down':
                    options[key] = True
            popup.dismiss()
            self._execute_dm_attack(attacker, target_name, None, options)
        go.bind(on_release=attack)
        cancel.bind(on_release=popup.dismiss)
        popup.open()
        return popup

    def _execute_dm_attack(self, attacker, target_name, attack, options=None):
        rules = self._rules_actor(attacker.name)
        target_pos = self.game_manager.find_object_pos(target_name)
        result = self.game_manager.handle_attack(attacker.name, target_name, attack_name=(attack or {}).get('name'),
                                                 dm_override=not rules, options=options)
        self.log_message(f"{'Angriff' if rules else 'DM-Angriff'}: {attacker.name} greift {target_name} an.")
        self.map_feedback(attack_result_text(attacker.name, target_name, result))
        if result.get('success'):
            self._face_react(attacker.name, 'attack')
            self._attack_effect(target_pos, result)
            if hasattr(self, '_feed_lines'):
                self.feed(self._attack_line(attacker.name, target_name, result))
            self.update_ui()
            self.broadcast_map_data()
            self.broadcast_game_state()
            if result.get('combat_result') == 'VICTORY' and hasattr(self, '_feed_lines'):
                self.announce_victory()

    def highlight_movement_range(self, obj_name, r_start, c_start):
        self.highlighted_tiles = list(reachable_tiles(self.game_manager.map_data, (r_start, c_start),
                                                       self.game_manager.turn_action_state.get('movement_left', 0),
                                                       self.game_manager.profile_of(obj_name)))

    def move_object(self, obj_name, to_pos):
        rules = self._rules_actor(obj_name)
        start = self.game_manager.find_object_pos(obj_name)
        success, reason = self.game_manager.move_object(obj_name, to_pos, dm_override=not rules)
        self.map_feedback(f'{obj_name} wurde bewegt.' if success and reason == 'Move successful.' else reason)
        if success:
            move = getattr(self.game_manager, 'last_move', None) or {}
            path = move.get('path') or [start, tuple(to_pos)]
            if len(path) < 2:
                path = [start, tuple(to_pos)]
            delay = self._play_events([{'type': 'move', 'name': obj_name, 'path': path}] + move.get('events', []))
            self.update_ui()
            self.broadcast_map_data()
            end = self.game_manager.find_object_pos(obj_name)
            if end is not None:
                self.check_for_trigger(obj_name, end)
            self.broadcast_game_state()
            self._after_reactions(move.get('events', []), delay)

    def show_join_qr(self):
        from ui.join_dialog import show_join_dialog
        show_join_dialog(self.network_manager)

    def confirm_end_session(self):
        content = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(8))
        label = Label(text='Die Verbindung zu allen Spielern wird getrennt.\nJournal und aktueller Spielstand werden vorher archiviert.', text_size=(dp(330), None), halign='center')
        content.add_widget(label)
        popup = create_styled_popup(title='Ganze Sitzung beenden?', content=content, size_hint=(0.9, 0.55))
        cancel = Button(text='Zurück zur Sitzung', size_hint_y=None, height=dp(48))
        cancel.bind(on_release=popup.dismiss)
        content.add_widget(cancel)
        finish = Button(text='Sitzung beenden und trennen', size_hint_y=None, height=dp(48))
        def end(*args):
            finished_sid = self.archive_id
            try:
                self.close_journal()
            except (OSError, ValueError, sqlite3.Error):
                label.text = 'Archivieren fehlgeschlagen. Die Sitzung bleibt geöffnet.\nBitte Speicherplatz prüfen und erneut versuchen.'
                return  # Keep the session open if archiving fails.
            popup.dismiss()
            self.app.dm_session_active = False
            self.network_manager.stop_server()
            self.game_manager = self.fresh_game_manager()
            self.session_roster = {}
            self.session_metadata = {}
            self.dm_selected_attacker = None
            self.action_mode = 'inspect'
            self.app.change_screen('dm_spiel')
            if finished_sid:
                from ui.session_archive_dialog import ArchiveBrowser
                browser = ArchiveBrowser(self.app)
                browser.detail(finished_sid)
                browser.open()
        finish.bind(on_release=end)
        content.add_widget(finish)
        popup.open()

    def update_online_players_list(self):
        online_players_widget = self.ids.online_players_list
        online_players_widget.clear_widgets()
        def get_name(p):
            return p.name if hasattr(p, 'name') else str(p)
        for char in sorted(list(self.game_manager.online_players.values()) + list(self.game_manager.disconnected_players.values()), key=get_name):
            if hasattr(char, 'name'):
                text = f"{char.name}  {char.hit_points}/{conditions.max_hp(char)} TP"
                if char.name in self.game_manager.disconnected_players:
                    text += ' · getrennt (DM steuerbar)'
                btn = Button(text=text, size_hint_y=None, height=dp(48))
                btn.bind(on_press=partial(self.open_character_sheet, char.name))
                apply_styles_to_widget(btn)
                online_players_widget.add_widget(btn)
            else:
                online_players_widget.add_widget(Label(text=get_name(char), size_hint_y=None, height=dp(48)))

    def update_offline_players_list(self):
        offline_players_widget = self.ids.offline_players_list
        offline_players_widget.clear_widgets()
        def get_name(p):
            return p.name if hasattr(p, 'name') else str(p)
        for player in sorted(self.game_manager.offline_players, key=get_name):
            name = get_name(player)
            player_entry = BoxLayout(size_hint_y=None, height=dp(48), spacing=5)
            label = Label(text=name)
            remove_button = Button(text="Entfernen", size_hint_x=0.4)
            remove_button.bind(on_press=partial(self.remove_offline_player, player))
            player_entry.add_widget(label)
            player_entry.add_widget(remove_button)
            offline_players_widget.add_widget(player_entry)

    def remove_offline_player(self, player, instance=None):
        if player in self.game_manager.offline_players:
            self.game_manager.offline_players.remove(player)
            self.update_offline_players_list()
            name = player.name if hasattr(player, 'name') else str(player)
            self.log_message(f"Offline-Spieler '{name}' entfernt.")

    def add_offline_player(self):
        self.add_offline_player_popup()

    def add_enemy(self):
        """Monsterliste mit Suche, Typfilter und Sprites; mehrere gleiche Gegner auf einmal."""
        from ui.enemy_picker import open_enemy_picker

        def chosen(name, data, count):
            for _ in range(count):
                self.create_enemy_instance(name, data, None)
        self.enemy_popup = open_enemy_picker(chosen, ENEMY_DATA, title='Gegner hinzufügen', with_count=True)

    def save_session(self):
        content = BoxLayout(orientation='vertical', spacing=10, padding=10)
        text_input = TextInput(hint_text='Name dieser Spielstand-Version', multiline=False)
        content.add_widget(text_input)
        save_button = Button(text='Speichern')
        popup = create_styled_popup(title='Sitzung speichern', content=content, size_hint=(0.7, 0.4))

        def show_err(msg):
            create_styled_popup(title='Speicherfehler', content=Label(text=msg), size_hint=(0.7, 0.5)).open()

        def do_save(instance):
            name = text_input.text.strip()
            if name.lower().endswith('.json'):
                name = name[:-5]
            bad = set('/:*?<>|') | {chr(92), chr(34)}
            if not name or len(name) > 80 or name in ('.', '..') or any(ch in bad for ch in name):
                show_err('Ungueltiger Sitzungsname.')
                return
            filename = f'{name}.json'
            try:
                self.save_named_snapshot(name)
            except Exception as e:
                show_err(f'Fehler:\n{e}')
                return
            popup.dismiss()

        save_button.bind(on_press=do_save)
        content.add_widget(save_button)
        popup.open()

    def load_map_popup(self):
        content = BoxLayout(orientation='vertical', spacing=10)
        scroll_content = GridLayout(cols=1, spacing=10, size_hint_y=None)
        scroll_content.bind(minimum_height=scroll_content.setter('height'))
        maps_dir = get_user_saves_dir("maps")
        map_files = [f for f in os.listdir(maps_dir) if f.endswith('.json')]
        if not map_files:
            create_styled_popup(title="Keine Karten", content=Label(text="Keine Karten zum Laden gefunden."), size_hint=(0.6, 0.4)).open()
            return
        for filename in sorted(map_files):
            btn = Button(text=self.map_display_name(filename), size_hint_y=None, height=dp(48))
            btn.bind(on_press=partial(self.do_load_map, filename))
            scroll_content.add_widget(btn)
        scroll_view = ScrollView()
        scroll_view.add_widget(scroll_content)
        content.add_widget(scroll_view)
        self.load_map_popup_widget = create_styled_popup(title="Karte laden", content=content, size_hint=(0.8, 0.8))
        self.load_map_popup_widget.open()

    def update_enemies_list_ui(self):
        enemy_list_widget = self.ids.enemies_list
        enemy_list_widget.clear_widgets()
        from core.enemy import FACTION_LABELS
        for enemy in self.game_manager.enemies:
            enemy_entry = BoxLayout(size_hint_y=None, height=dp(48))
            name_button = Button(text=enemy.name)
            name_button.bind(on_press=partial(self.show_enemy_stats, enemy))
            faction_button = Button(text=FACTION_LABELS.get(getattr(enemy, 'faction', None), 'Feind'),
                                    size_hint_x=0.3, on_press=partial(self.cycle_faction, enemy))
            remove_button = Button(text="Entfernen", size_hint_x=0.3, on_press=partial(self.remove_enemy, enemy))
            enemy_entry.add_widget(name_button)
            enemy_entry.add_widget(faction_button)
            enemy_entry.add_widget(remove_button)
            enemy_list_widget.add_widget(enemy_entry)

    def cycle_faction(self, enemy, instance=None):
        """Feind → Verbündet → Neutral: Verbündete kämpfen mit den Helden, Neutrale halten sich heraus."""
        from core.enemy import FACTIONS, FACTION_LABELS
        current = getattr(enemy, 'faction', FACTIONS[0])
        enemy.faction = FACTIONS[(FACTIONS.index(current) + 1) % len(FACTIONS)] if current in FACTIONS else FACTIONS[0]
        self.log_message(f"{enemy.name} ist jetzt {FACTION_LABELS[enemy.faction]}.")
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()

    def remove_enemy(self, enemy, instance):
        if enemy in self.game_manager.enemies:
            self.game_manager.handle_character_death(enemy.name)
            self.update_ui()
            self.broadcast_map_data()
            self.broadcast_game_state()
            self.log_message(f"Gegner '{enemy.name}' entfernt.")

    def update_objects_list_ui(self):
        objects_list_widget = self.ids.objects_list
        objects_list_widget.clear_widgets()
        if not self.game_manager.map_data or not self.game_manager.map_data.get('tiles'):
            return
        for pos, tile_data in self.game_manager.map_data['tiles'].items():
            if tile_data.get('furniture'):
                furn = tile_data['furniture']
                furn_type = furniture_label(furn['type'])
                is_mimic = furn.get('is_mimic', False)
                text = f"{furn_type} bei Feld {pos[0] + 1}/{pos[1] + 1}"
                if is_mimic:
                    text += " (Mimic!)"
                if furn.get('contents'):
                    from core.loot import describe, is_empty
                    text += ' – leer' if is_empty(furn['contents']) else f" – {describe(furn['contents'])}"
                label = Label(text=text, size_hint_y=None, height=dp(48))
                if is_mimic:
                    label.color = (1, 0.5, 1, 1)
                objects_list_widget.add_widget(label)

    def show_trap_events(self, delay=0.0):
        """Effekte für Fallen, die seit dem letzten Aufruf ausgelöst wurden (core/game_traps.py), dazu von selbst
        bemerkte Geheimtüren."""
        gm = self.game_manager
        events = list(getattr(gm, 'trap_events', []) or [])
        doors = list(getattr(gm, 'secret_found', None) or [])
        area = list(getattr(gm, 'last_trap_area', None) or [])
        if not events and not doors:
            return False
        gm.trap_events, gm.secret_found, gm.last_trap_area = [], [], []
        widget = self._map_widget()
        from ui import theme
        victory = False
        if widget is not None:
            for cell in area[:48]:  # Feuerkegel, Bahn der Kugel
                widget.burst(tuple(cell), theme.DANGER, delay=delay)
        for event in events:
            hurt = int(event.get('damage', 0) or 0)
            if widget is not None:
                widget.burst(event['pos'], theme.DANGER, delay=delay)
                label = event.get('label') or 'Falle!'
                widget.float_text(event['pos'], f'{label} −{hurt}' if hurt else label, theme.DANGER, delay=delay,
                                  big=True)
            if hasattr(self, '_feed_lines'):
                if event.get('text'):
                    self.feed(f"[color=ef5b6b][b]{event.get('prefix', 'Falle!')}[/b][/color] {event['text']}")
                else:
                    tail = ' – besiegt!' if event.get('defeated') else ' – K.O.!' if event.get('hp', 1) <= 0 else ''
                    self.feed(f"[color=ef5b6b][b]Falle![/b][/color] {event['name']} erleidet [b]{hurt}[/b] "
                              f'Schaden{tail}')
            victory = victory or event.get('combat_result') == 'VICTORY'
        for found in doors:
            if widget is not None:
                widget.float_text(tuple(found['pos']), 'Geheimtür!', theme.GOLD, delay=delay, big=True)
            if hasattr(self, '_feed_lines'):
                self.feed(f"[color=f5b942][b]Geheimtür![/b][/color] {found['name']} entdeckt eine Geheimtür.")
        self.update_ui()
        self.broadcast_map_data()
        if victory:
            self.announce_victory()
        return True

    def show_terrain_events(self, delay=0.0):
        """Stürze in Gruben und Abgründe, Federfall und Ersticken unter Wasser auf Karte und im Verlauf zeigen."""
        gm = self.game_manager
        events = list(getattr(gm, 'terrain_events', None) or [])
        if not events:
            return False
        gm.terrain_events = []
        widget = self._map_widget()
        from ui import theme
        victory = False
        for event in events:
            pos = event.get('pos')
            hurt = int(event.get('damage', 0) or 0)
            kind = event.get('type')
            if widget is not None and pos is not None:
                if hurt:
                    widget.burst(pos, theme.DANGER, delay=delay)
                label = {'fall': f'Sturz! −{hurt}' if hurt else 'Sanft gelandet', 'drown': 'Erstickt!',
                         'breath': 'Luft anhalten', 'slip': 'Ausgerutscht!', 'ice': 'Eis bricht!',
                         'chill': 'Unterkühlt!', 'mount': 'Im Sattel' if event.get('kept') else 'Abgeworfen!' if event.get('prone') else 'Abgesprungen'
                         }.get(kind, '')
                if label:
                    widget.float_text(pos, label, theme.DANGER if hurt else theme.GOLD, delay=delay, big=bool(hurt))
            tail = ' – besiegt!' if event.get('defeated') else ' – K.O.!' if hurt and event.get('hp', 1) <= 0 else ''
            if hasattr(self, '_feed_lines'):
                color = ('ef5b6b' if hurt or kind in ('drown', 'chill') else 'f5b942' if kind in ('fall', 'mount', 'slip')
                         else '7fb8e8')
                head = {'fall': 'Sturz', 'mount': 'Reiten', 'slip': 'Glattes Eis', 'ice': 'Dünnes Eis',
                        'chill': 'Eiskaltes Wasser'}.get(kind, 'Unter Wasser')
                self.feed(f"[color={color}][b]{head}:[/b][/color] {event.get('text', '')}{tail}")
            victory = victory or event.get('combat_result') == 'VICTORY'
        if victory:
            Clock.schedule_once(lambda _dt: self.announce_victory(), 0)
        return True

    def check_for_trigger(self, obj_name, pos):
        self.show_trap_events()
        if not self.game_manager.map_data: return
        tile = self.game_manager.map_data['tiles'].get(pos)
        if not tile or tile.get('type') != 'Trigger':
            return
        message = tile.get('trigger_message')
        if not message:
            return

        player_char = self.game_manager.get_character_or_enemy_by_name(obj_name)
        if player_char and isinstance(player_char, Character):
            player_addr = self.network_manager.get_client_addr_by_name(obj_name)
            if player_addr:
                self.log_message(f"Trigger ausgelöst bei {pos} von {obj_name}. Sende Nachricht.")
                self.network_manager.send_message(player_addr, "TRIGGER_MESSAGE", {'message': message})

    def _editor_callback(self, instance, map_data=None):
        # Neue oder andere Karte: nach dem Editor erst aufstellen. „Aktuelle Karte bearbeiten“ nicht.
        self._setup_after_edit = map_data is not None and map_data is not self.game_manager.map_data
        gm = getattr(self.app, 'game_manager', None)
        if gm is not None:
            gm.offline_players = list(getattr(self.game_manager, 'offline_players', []))
            gm.online_players = dict(getattr(self.game_manager, 'online_players', {}))
            gm.disconnected_players = dict(self.game_manager.disconnected_players)
        editor_screen = self.manager.get_screen('map_editor')
        data = map_data if isinstance(map_data, dict) else self.game_manager.map_data
        if editor_screen.begin_edit('session', data, new_for_game=self._setup_after_edit):
            self.app.change_screen('map_editor')

    def create_new_map(self):
        """Neue, leere Kampfkarte (1 Feld = 1,5 m) im Editor – nicht die aktuelle Sitzungskarte."""
        from utils.map_playability import new_battle_map
        self._editor_callback(None, map_data=new_battle_map())

    def place_party_on_starts(self):
        """Helden ohne Platz auf freie Startfelder setzen (Startfelder legt der Karteneditor an)."""
        placed = self.game_manager.place_party_on_starts()
        if placed:
            self.log_message('Auf Startfelder gesetzt: ' + ', '.join(name for name, _pos in placed) + '.')
        return placed

    def place_party_from_menu(self):
        if self.place_party_on_starts():
            self.update_ui()
            self.broadcast_map_data()
            self.broadcast_game_state()
        else:
            self.map_feedback('Keine freien Startfelder, oder alle Helden stehen schon auf der Karte.')

    def drop_removed_enemies(self, before):
        """Gegner, die vor dem Bearbeiten auf der Karte standen und im Editor gelöscht wurden, entfernen."""
        gm = self.game_manager
        removed = [e.name for e in list(gm.enemies) if e.name in before and gm.find_object_pos(e.name) is None]
        for name in removed:
            gm.remove_enemy(name)
        if removed:
            self.log_message('Im Editor entfernt: ' + ', '.join(removed) + '.')
        return removed

    def open_map_menu(self):
        """Karte der Sitzung: neu im Editor, aktuelle bearbeiten, gespeicherte laden oder bearbeiten."""
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        popup = create_styled_popup(title='Karte der Sitzung', content=box, size_hint=(0.9, None), height=dp(570))
        has_map = bool((self.game_manager.map_data or {}).get('tiles'))
        from utils.map_templates import start_tiles
        has_starts = bool(start_tiles(self.game_manager.map_data))
        entries = [('Neue Karte im Editor erstellen', self.create_new_map, True),
                   ('Aktuelle Karte bearbeiten (Vorlagen, Gegenstände)',
                    lambda: self._editor_callback(None, map_data=self.game_manager.map_data), has_map),
                   ('Gespeicherte Karte laden', self.load_map_popup, True),
                   ('Gespeicherte Karte bearbeiten', self.edit_existing_map, True),
                   ('Helden auf Startfelder setzen', self.place_party_from_menu, has_starts),
                   (self.light_menu_title(), self.open_light_menu, has_map),
                   (self.weather_menu_title(), self.open_weather_menu, has_map),
                   (self.lair_menu_title(), self.toggle_lair, has_map)]
        for title, action, enabled in entries:
            button = Button(text=title, size_hint_y=None, height=dp(52), disabled=not enabled)
            button.bind(on_release=lambda _b, fn=action: (popup.dismiss(), fn()))
            box.add_widget(button)
        popup.open()
        return popup

    def light_menu_title(self):
        from core import light
        return f'Licht: {light.AMBIENT_LABELS[light.ambient(self.game_manager.map_data)]} …'

    def open_light_menu(self):
        """Grundlicht der Karte wählen; eine Fackel für die gewählte Figur an- oder ausmachen."""
        from core import light
        from core import class_features as cf
        gm = self.game_manager
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        popup = create_styled_popup(title='Licht auf der Karte', content=box, size_hint=(0.9, None), height=dp(470))
        current = light.ambient(gm.map_data)
        for key in light.AMBIENT:
            mark = '● ' if key == current else ''
            button = Button(text=f'{mark}{light.AMBIENT_LABELS[key]}: {light.AMBIENT_HINTS[key]}', size_hint_y=None,
                            height=dp(56), halign='center', valign='middle')
            button.bind(size=lambda b, *_: setattr(b, 'text_size', (b.width - dp(16), None)))
            button.bind(on_release=lambda _b, k=key: (popup.dismiss(), self.set_ambient_light(k)))
            box.add_widget(button)
        figure = gm.get_character_or_enemy_by_name(self.dm_selected_attacker) if self.dm_selected_attacker else None
        if figure is not None:
            lit = cf.effect(figure, cf.LIGHT_ITEM)
            text = f"{figure.name}: {lit['name']} löschen" if lit else f'{figure.name}: Fackel anzünden'
            button = Button(text=text, size_hint_y=None, height=dp(52))
            button.bind(on_release=lambda _b: (popup.dismiss(), self.toggle_figure_light(figure.name)))
            box.add_widget(button)
        hint = Label(text='Fackeln, Laternen und Lichtzauber erhellen ihre Umgebung. Dunkelsicht hilft im Dunkeln. '
                          'Wer nicht zu sehen ist, greift mit Vorteil an.' if figure is not None else
                          'Tipp: Figur auf der Karte wählen, um ihr eine Fackel zu geben (z. B. Gegnern).',
                     size_hint_y=None, height=dp(64), halign='center', valign='middle')
        hint.bind(size=lambda l, *_: setattr(l, 'text_size', (l.width, None)))
        box.add_widget(hint)
        popup.open()
        return popup

    def lair_menu_title(self):
        from core import lairs
        if lairs.is_lair(self.game_manager.map_data):
            return 'Hort: an (Hortaktion bei Initiative 20) – ausschalten'
        return 'Als Hort markieren (Hortaktionen bei Initiative 20)'

    def toggle_lair(self):
        """Karte als Hort einer legendären Kreatur markieren (core/game_lairs.py)."""
        from core import lairs
        gm = self.game_manager
        text = gm.set_lair(not lairs.is_lair(gm.map_data))
        if text and hasattr(self, '_feed_lines'):
            self.feed(text)
        self.update_ui()
        self.broadcast_map_data()
        return text

    def weather_menu_title(self):
        from core import environment
        return f'Wetter: {environment.weather_text(self.game_manager.map_data)} …'

    def open_weather_menu(self):
        """Wetter der Karte: starker Wind und starker Regen oder Schneefall an- und ausschalten."""
        from core import environment
        from ui.travel_dialog import switch
        gm = self.game_manager
        chosen = set(environment.weather(gm.map_data))
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        popup = create_styled_popup(title='Wetter auf der Karte', content=box, size_hint=(0.92, None), height=dp(420))

        def toggle(key, active):
            if active:
                chosen.add(key)
            else:
                chosen.discard(key)

        for key in environment.WEATHER:
            box.add_widget(switch(environment.WEATHER_LABELS[key], key in chosen,
                                  lambda active, k=key: toggle(k, active)))
            hint = Label(text=environment.WEATHER_HINTS[key] + '.', size_hint_y=None, height=dp(40),
                         halign='center', valign='middle', font_size='13sp', color=(0.8, 0.82, 0.88, 1))
            hint.bind(size=lambda l, *_: setattr(l, 'text_size', (l.width, None)))
            box.add_widget(hint)
        note = Label(text='Eis, dünnes Eis, tiefer Schnee und eiskaltes Wasser malst du im Karteneditor als Boden.',
                     size_hint_y=None, height=dp(44), halign='center', valign='middle', font_size='13sp')
        note.bind(size=lambda l, *_: setattr(l, 'text_size', (l.width, None)))
        box.add_widget(note)
        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
        cancel = Button(text='Abbrechen')
        cancel.bind(on_release=lambda _b: popup.dismiss())
        apply = Button(text='Übernehmen')
        apply.bind(on_release=lambda _b: (popup.dismiss(), self.set_weather(sorted(chosen))))
        row.add_widget(cancel)
        row.add_widget(apply)
        box.add_widget(row)
        popup.open()
        return popup

    def set_weather(self, keys):
        """Wetter übernehmen: Folgen ins Protokoll, Karte und Spielstand an die Spieler."""
        from core import environment
        gm = self.game_manager
        if not isinstance(gm.map_data, dict):
            return []
        lines = gm.set_weather(keys)  # schreibt selbst ins Protokoll
        if not lines:
            self.log_message(f'Wetter auf der Karte: {environment.weather_text(gm.map_data)}.')
        self.show_terrain_events()
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()
        return lines

    def set_ambient_light(self, key):
        from core import light
        md = self.game_manager.map_data
        if not isinstance(md, dict) or key not in light.AMBIENT:
            return
        md['light'] = key
        self.log_message(f'Licht auf der Karte: {light.AMBIENT_LABELS[key]}.')
        self.update_ui()
        self.broadcast_map_data()

    def toggle_figure_light(self, name):
        """Spielleitung: Fackel für eine Figur (auch Gegner) an oder aus; kostet nichts."""
        from core import class_features as cf
        from core import light
        figure = self.game_manager.get_character_or_enemy_by_name(name)
        if figure is None:
            return
        lit = cf.effect(figure, cf.LIGHT_ITEM)
        if lit:
            cf.remove_effect(figure, cf.LIGHT_ITEM)
            self.log_message(f"{name} löscht die {lit['name']}.")
        else:
            bright, dim, rounds, _fuel = light.ITEM_LIGHT['Fackel']
            cf.add_effect(figure, 'Fackel', cf.LIGHT_ITEM, rounds, bright=bright, dim=dim)
            self.log_message(f'{name} trägt eine brennende Fackel.')
        self.update_ui()
        self.broadcast_map_data()
        self.broadcast_game_state()

    def edit_existing_map(self):
        self.select_map_to_edit_popup(self._editor_callback)

    def select_map_to_edit_popup(self, callback):
        content = BoxLayout(orientation='vertical', spacing=10)
        scroll_content = GridLayout(cols=1, spacing=10, size_hint_y=None)
        scroll_content.bind(minimum_height=scroll_content.setter('height'))
        saves_dir = get_user_saves_dir("maps")
        map_files = [f for f in os.listdir(saves_dir) if f.endswith('.json')]
        if not map_files:
            create_styled_popup(title="Keine Karten", content=Label(text="Es gibt noch keine gespeicherte Karte zum Bearbeiten."), size_hint=(0.6, 0.4)).open()
            return
        for filename in map_files:
            btn = Button(text=self.map_display_name(filename), size_hint_y=None, height=dp(48))
            btn.bind(on_press=lambda x, f=filename: self.load_and_pass_map_to_editor(f, callback))
            scroll_content.add_widget(btn)
        scroll_view = ScrollView()
        scroll_view.add_widget(scroll_content)
        content.add_widget(scroll_view)
        self.edit_map_popup = create_styled_popup(title="Karte zum Bearbeiten wählen", content=content, size_hint=(0.8, 0.8))
        self.edit_map_popup.open()

    @staticmethod
    def map_display_name(filename):
        try:
            data = read_json(safe_save_path(get_user_saves_dir('maps'), filename))
            name = data.get('editor_title') if isinstance(data, dict) else None
            return name if isinstance(name, str) and 0 < len(name) <= 80 else filename
        except (ValueError, OSError):
            return filename

    def load_and_pass_map_to_editor(self, filename, callback):
        try:
            path = safe_save_path(get_user_saves_dir('maps'), filename)
            loaded_data = decode_map(read_json(path))
        except Exception as e:
            create_styled_popup(title='Ladefehler', content=Label(text=f'Karte konnte nicht zum Bearbeiten geladen werden:\n{e}'), size_hint=(0.7, 0.5)).open()
            return
        if hasattr(self, 'edit_map_popup'):
            self.edit_map_popup.dismiss()
        callback(None, map_data=loaded_data)
    def sync_online_players(self):
        try:
            with self.network_manager.lock:
                players = {}
                for c in self.network_manager.clients.values():
                    ch = c.get('character')
                    if ch is not None and c.get('approved', True):
                        players[ch.name] = ch
        except Exception:
            return
        gm = self.game_manager
        retained = {**gm.disconnected_players, **gm.online_players}
        connected_ids = {p.character_id for p in players.values()}
        for char in list(gm.offline_players):
            if char.character_id in connected_ids:
                retained[char.name] = char
                gm.offline_players.remove(char)
        for p in retained.values():
            self.session_roster[p.character_id] = p.to_dict()
        blocked = self._reserved_names()
        with self.network_manager.lock:
            clients = list(self.network_manager.clients.items())
        for addr, info in clients:
            if not info.get('approved', True):
                continue
            connected = info['character']
            saved = next((p for p in retained.values() if p.character_id == connected.character_id), None)
            same_name = retained.get(connected.name)
            if connected.name.casefold() in blocked or (same_name and same_name.character_id != connected.character_id):
                self.network_manager.kick_player(addr)
                players.pop(connected.name, None)
            elif saved:
                # Loading a saved session while clients are already connected must retain saved HP/items.
                players.pop(connected.name, None)
                players[saved.name] = saved
                with self.network_manager.lock:
                    if addr in self.network_manager.clients:
                        self.network_manager.clients[addr]['character'] = saved
        self.game_manager.online_players = players
        self.game_manager.disconnected_players = {name: p for name, p in retained.items()
                                                   if name not in players and name.casefold() not in blocked}
    def _reserved_names(self):
        return {p.name.casefold() for p in self.game_manager.offline_players + self.game_manager.enemies}

    def capture_state_snapshot(self):
        return self.game_manager.capture_snapshot()
    @staticmethod
    def _parse_pos(value):
        try:
            if isinstance(value, (str, bytes, dict)) or len(value) != 2:
                return None
            r, c = value
            if any(isinstance(v, bool) or not isinstance(v, int) for v in (r, c)):
                return None
            return (r, c)
        except TypeError:
            return None
    def _handle_network_item(self, item):
        old_actor = getattr(self, '_journal_actor', None)
        try:
            if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], tuple):
                with self.network_manager.lock:
                    client = self.network_manager.clients.get(item[0])
                    char = client.get('character') if client else None
                self._journal_actor = getattr(char, 'name', None)
            return self._process_network_item(item)
        finally:
            self._journal_actor = old_actor

    def _process_network_item(self, item):
        if not isinstance(item, tuple) or len(item) != 2:
            return
        source, message = item
        if source == 'PLAYER_JOINED':
            addr = message['addr']
            with self.network_manager.lock:
                client = self.network_manager.clients.get(addr)
                if client is None:
                    return
                char = client['character']
            if isinstance(char, dict):
                char = Character.from_dict(char)
            existing = self.game_manager.disconnected_players.get(char.name)
            if char.name.casefold() in self._reserved_names() or (existing and existing.character_id != char.character_id):
                self.network_manager.kick_player(message['addr'])
                return
            retained = next((p for p in self.game_manager.disconnected_players.values()
                             if p.character_id == char.character_id), None)
            saved = retained.to_dict() if retained else self.session_roster.get(char.character_id)
            if client.get('resumed') and client.get('approved'):
                active = next((p for p in self.game_manager.online_players.values()
                               if p.character_id == char.character_id), char)
                saved = (retained or active).to_dict()
            if saved:
                char = Character.from_dict(saved)
                with self.network_manager.lock:
                    if addr not in self.network_manager.clients:
                        return
                    self.network_manager.clients[addr]['character'] = char
                    self.network_manager.clients[addr]['approved'] = True
            elif not client.get('approved', True):
                if client.get('approval_shown'):
                    return
                client['approval_shown'] = True
                def accept():
                    with self.network_manager.lock:
                        if self.network_manager.clients.get(addr) is not client:
                            return
                        client['approved'] = True
                    self._process_network_item(('PLAYER_JOINED', {'addr': addr}))
                ask_dm('Neuen Charakter aufnehmen', character_summary(char), accept,
                       lambda: self.network_manager.kick_player(addr), 'Charakter übernehmen')
                return
            self.game_manager.online_players[char.name] = char
            self.session_roster[char.character_id] = copy.deepcopy(char.to_dict())
            self.game_manager.disconnected_players.pop(char.name, None)
            self.game_manager.add_to_running_initiative(char)
            self.network_manager.send_message(addr, 'CHAR_DATA', char.to_dict())
            self.network_manager.send_message(addr, 'GAME_START', 'Du trittst der laufenden Sitzung bei.')
            self.offer_placement(char.name)  # Mitspieler gleich zum Platzieren anbieten
            self.update_ui()
            self.broadcast_map_data()
            self.broadcast_game_state()
            self.log_message(f'{char.name} ist der laufenden Sitzung beigetreten.')
            return
        if source == 'PLAYER_LEFT':
            self.sync_online_players()
            self.update_ui()
            self.broadcast_game_state()
            return
        if not isinstance(message, dict):
            return

        with self.network_manager.lock:
            client = self.network_manager.clients.get(source)
            player_char = client.get('character') if client else None
        if player_char is None or not client.get('approved', True):
            return
        actor = player_char.name  # actor is always bound to the connection
        if actor.casefold() in self._reserved_names():
            self.network_manager.kick_player(source)
            return
        msg_type = message.get('type')
        payload = message.get('payload')
        if msg_type == 'LOG' and isinstance(payload, str):
            import time
            now = time.monotonic()
            if now - self._log_times.get(actor, 0) < 0.2:
                return
            self._log_times[actor] = now
            self.log_message(actor + ': ' + payload[:2000])
            return
        if not isinstance(payload, dict):
            payload = {}
        send = self.network_manager.send_message

        if msg_type in ('MOVE_OBJECT', 'PLAYER_ATTACK', 'END_TURN', 'INTERACT_WITH_OBJECT', 'INTERACT', 'USE_ITEM_ACTION',
                        'CAST_SPELL', 'USE_FEATURE'):
            from collections import OrderedDict
            import re
            request_id = payload.get('request_id')
            if request_id is not None:
                if not isinstance(request_id, str) or re.fullmatch('[0-9a-f]{32}', request_id) is None:
                    send(source, 'ERROR', 'Ungültige Aktionskennung.')
                    return
                cache = client.setdefault('action_results', OrderedDict())
                if request_id in cache:
                    kind, reply = cache[request_id]
                    send(source, kind, reply)
                    return
                raw_send = send
                def send(address, kind, result):
                    if address == source and kind in ('ACTION_RESULT', 'ERROR'):
                        result = dict(result) if isinstance(result, dict) else {'message': str(result)}
                        result['request_id'] = request_id
                        cache[request_id] = (kind, result)
                        while len(cache) > 128:
                            cache.popitem(last=False)
                    return raw_send(address, kind, result)

        if self.in_map_setup() and msg_type in SETUP_ACTIONS:
            send(source, 'ERROR', SETUP_WAIT)
            return
        if msg_type == 'MOVE_OBJECT':
            name = payload.get('name')
            if name is not None and name != actor:
                send(source, 'ERROR', 'Du kannst nur deinen eigenen Charakter bewegen.')
                return
            pos = self._parse_pos(payload.get('to_pos'))
            if pos is None:
                send(source, 'ERROR', 'Ungueltige Zielposition.')
                return
            start = self.game_manager.find_object_pos(actor)
            success, reason = self.game_manager.move_object(actor, pos)
            if success:
                # Die Spielleitung sieht Spielerzüge wie eigene: Animation und Ereigniszeile
                move = getattr(self.game_manager, 'last_move', None) or {}
                path = move.get('path') or [start, pos]
                reactions = move.get('events', [])
                delay = self._play_events([{'type': 'move', 'name': actor,
                                            'path': path if len(path) >= 2 else [start, pos]}] + reactions)
                self.update_ui()
                self.broadcast_map_data()
                end = self.game_manager.find_object_pos(actor)
                if end is not None:
                    self.check_for_trigger(actor, end)
                self.broadcast_game_state()
                lines = [attack_result_text(e['attacker'], e['target'], e['result'], show_hp=False) for e in reactions
                         if e.get('type') == 'attack']
                message = 'Bewegung ausgeführt.' if not move.get('stopped') else 'Bewegung unterbrochen.'
                if lines:
                    message += ' Gelegenheitsangriff: ' + ' '.join(lines)
                zone_lines = [e['reason'] for e in reactions if e.get('type') == 'zone']  # Wolke betreten
                if zone_lines:
                    message += ' ' + ' '.join(zone_lines)
                send(source, 'ACTION_RESULT', {'message': message})
                self._after_reactions(reactions, delay)
            else:
                send(source, 'ERROR', action_reason(reason))

        elif msg_type == 'PLAYER_ATTACK':
            kwargs = {}
            if payload.get('type') == 'dice':
                die = payload.get('d20')
                if type(die) is not int or not 1 <= die <= 20:
                    send(source, 'ERROR', 'Bitte nur den W20-Wert von 1 bis 20 eingeben.')
                    return
                kwargs['natural_roll'] = die
                kwargs['damage_roll'] = payload.get('damage')
            if payload.get('type') == 'manual':
                kwargs['attack_roll'] = payload.get('attack_roll')
                kwargs['damage_roll'] = payload.get('damage')
            target_name = payload.get('enemy_name')
            target_pos = self.game_manager.find_object_pos(target_name) if isinstance(target_name, str) else None
            options = payload.get('options')
            result = self.game_manager.handle_attack(
                attacker_name=actor,
                target_name=target_name,
                attack_name=payload.get('attack_name'),
                options=options if isinstance(options, dict) else None,
                **kwargs
            )
            if result.get('success'):
                self._play_events([{'type': 'attack', 'attacker': actor, 'target': target_name,
                                    'pos': target_pos, 'result': result}])
                self.update_ui()
                self.broadcast_map_data()
                self.broadcast_game_state()
                send(source, 'ACTION_RESULT', {'message': attack_result_text(actor, target_name, result,
                                                                             show_hp=False)})
                if result.get('combat_result') == 'VICTORY':
                    self.announce_victory()
            else:
                send(source, 'ERROR', action_reason(result.get('reason')))

        elif msg_type == 'USE_ITEM_ACTION':
            index, name = payload.get('index'), payload.get('name')
            hero = self.game_manager.get_character_or_enemy_by_name(actor)
            if (not isinstance(hero, Character) or type(index) is not int or not 0 <= index < len(hero.inventory)
                    or (name is not None and hero.inventory[index].get('name') != name)):
                send(source, 'ERROR', 'Der Gegenstand hat sich geändert. Bitte Inventar prüfen.')
                return
            pos = self._parse_pos(payload.get('pos')) or self.game_manager.find_object_pos(actor)
            self._take_focus(payload)
            result = self.game_manager.use_item_action(actor, index, pos)
            if result.get('success'):
                self._ability_effect(result)
                self.feed(result.get('text', ''))
                self.update_ui()
                self.broadcast_map_data()
                self.broadcast_game_state()
                send(source, 'ACTION_RESULT', {'message': result.get('text', 'Gegenstand eingesetzt.')})
                if result.get('combat_result') == 'VICTORY':
                    self.announce_victory()
            else:
                send(source, 'ERROR', action_reason(result.get('reason')))

        elif msg_type == 'CAST_SPELL':
            spell, level = payload.get('spell'), payload.get('level')
            if not isinstance(spell, str) or len(spell) > 80 or type(level) is not int:
                send(source, 'ERROR', 'Ungültige Zauberangabe.')
                return
            pos = self._parse_pos(payload.get('pos'))
            meta = payload.get('metamagic')
            if meta is not None and (not isinstance(meta, str) or len(meta) > 20):
                send(source, 'ERROR', 'Ungültige Metamagie.')
                return
            twin = self._parse_pos(payload.get('twin')) if payload.get('twin') is not None else None
            option = payload.get('option')
            if option is not None and (not isinstance(option, str) or len(option) > 40):
                send(source, 'ERROR', 'Ungültige Auswahl.')
                return
            self._take_focus(payload)
            result = self.game_manager.cast_spell_action(actor, spell, level, pos, metamagic=meta, twin_pos=twin,
                                                         option=option, ritual=payload.get('ritual') is True)
            if result.get('success'):
                self._face_react(actor, 'attack')
                self._ability_effect(result)
                self.feed(result.get('text', ''))
                self.update_ui()
                self.broadcast_map_data()
                self.broadcast_game_state()
                send(source, 'ACTION_RESULT', {'message': result.get('text', 'Zauber gewirkt.')})
                if result.get('combat_result') == 'VICTORY':
                    self.announce_victory()
            else:
                send(source, 'ERROR', action_reason(result.get('reason')))

        elif msg_type == 'USE_FEATURE':
            key, option = payload.get('feature'), payload.get('option')
            if not isinstance(key, str) or len(key) > 40 or (option is not None and type(option) is not int):
                send(source, 'ERROR', 'Ungültige Fähigkeit.')
                return
            pos = self._parse_pos(payload.get('pos')) if payload.get('pos') is not None else None
            self._take_focus(payload)
            result = self.game_manager.use_feature(actor, key, option, pos)
            if result.get('success'):
                self._ability_effect(result)
                self.feed(result.get('text', ''))
                self.update_ui()
                self.broadcast_map_data()
                self.broadcast_game_state()
                send(source, 'ACTION_RESULT', {'message': result.get('text', 'Fähigkeit eingesetzt.')})
                if result.get('combat_result') == 'VICTORY':
                    self.announce_victory()
            else:
                send(source, 'ERROR', action_reason(result.get('reason')))

        elif msg_type == 'END_TURN':
            if self.game_manager.get_current_turn_info()['name'] == actor:
                self.end_turn()
                send(source, 'ACTION_RESULT', {'message': 'Zug beendet. Die nächste Figur ist am Zug.'})
            else:
                send(source, 'ERROR', 'Du bist gerade nicht am Zug.')

        elif msg_type in ('INTERACT_WITH_OBJECT', 'INTERACT'):
            pos = self._parse_pos(payload.get('pos'))
            if pos is None:
                send(source, 'ERROR', 'Ungueltige Position.')
                return
            from core import objects
            option = payload.get('option')
            option = option if option in objects.CHOICES and option not in objects.DM_ONLY else None
            target = payload.get('target') if isinstance(payload.get('target'), str) else None  # Geschütz
            success, reason = self.handle_interaction(actor, pos, option=option, target=target)
            send(source, 'ACTION_RESULT' if success else 'ERROR', {'message': reason} if success else reason)
            self.broadcast_game_state()

        elif msg_type == 'CHARACTER_ACTION':
            self.handle_character_action(source, client, payload)
        elif msg_type == 'SET_CHARACTER_DATA':
            current = self.game_manager.online_players.get(actor)
            if current is not None:
                send(source, 'SYNC_CHARACTER', current.to_dict())
            send(source, 'ERROR', 'Es gilt der DM-Spielstand. Freie Charakteränderungen und Stufenaufstiege nimmt der DM vor. Bitte beide Geräte auf die aktuelle Version aktualisieren.')
    def open_character_sheet(self, name, instance=None):
        """Opens the shared CharacterSheet for an online player, using the authoritative network character."""
        nm = self.network_manager
        char = None
        with nm.lock:
            for c in nm.clients.values():
                ch = c.get('character')
                if ch is not None and ch.name == name:
                    char = ch
                    break
        if char is None:
            char = self.game_manager.get_character_or_enemy_by_name(name)
        if char is None:
            self.log_message('Spieler nicht mehr verbunden.')
            return
        self.app.source_screen = 'dm_main'
        self.manager.get_screen('sheet').load_character(char)
        self._resume_from_sheet = True
        self.manager.current = 'sheet'
