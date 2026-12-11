import copy
import random
from collections import deque
from core.character import Character
from core.enemy import ALLY, FOE, Enemy
from utils.non_ui_helpers import roll_dice
from utils.data_manager import ENEMY_DATA
from utils.map_actions import reachable_tiles, find_path, distance_field, chebyshev, path_cost
from utils.map_templates import item_key, tile_blocks
from core import combat, conditions, items
from core import class_features, terrain
from core.game_abilities import AbilityRules
from core.game_actions import StandardActions
from core.game_afflictions import AfflictionRules
from core.game_monsters import MonsterRules
from core.game_mounts import MountRules, settles
from core.game_objects import ObjectRules
from core.game_traps import TrapRules
from core.game_lairs import LairRules
from core.game_siege import SiegeRules
from core.game_hazards import HazardRules
from core.game_features import FeatureRules
from core.game_options import OptionalRules
from core.game_reactions import ReactionRules
from core.game_terrain import TerrainRules
from core.game_vision import VisionRules
from utils.visibility import line_of_sight

class GameManager(AbilityRules, VisionRules, FeatureRules, ReactionRules, StandardActions, MonsterRules,
                  TerrainRules, MountRules, AfflictionRules, ObjectRules, TrapRules, LairRules,
                  SiegeRules, HazardRules, OptionalRules):
    """
    Manages the core game logic, state, and rules, decoupled from the UI.
    """
    def __init__(self, logger_func=print):
        self.logger = logger_func
        self.offline_players = []
        self.online_players = {} # addr -> Character
        self.disconnected_players = {}  # Session characters remain controllable by the DM.
        self.enemies = []
        self.initiative_order = []
        self.map_data = None

        self.current_turn_index = -1
        self.turn_action_state = {}
        self.round_number = 0
        self.xp_pool = 0  # EP besiegter Gegner, die noch nicht verteilt sind
        self.reactions = {}  # Name -> Runde: Reaktion bis zum nächsten eigenen Zug verbraucht
        self.surprised = set()  # überrascht: setzt den ersten Zug aus, bis dahin keine Reaktion
        self.castings = {}  # Name -> Zauber mit Wirkzeit 1 Minute, der im Kampf über 10 Runden gewirkt wird
        self.helps = {}  # Gegner -> Helfer: der nächste Angriff eines Verbündeten hat Vorteil (core/game_actions.py)
        self.readied = {}  # Name -> Runde: hält einen Angriff bereit, bis zum nächsten eigenen Zug
        self.fallen = []  # liegen schon unten in ihrer Grube (core/game_terrain.py)
        self.breath = {}  # Name -> Runden unter Wasser
        self.terrain_events = []  # Stürze und Ersticken für die Karte
        self.mounts = {}  # Reiter -> {'mount': Reittier, 'mode': 'gelenkt'|'eigenständig'} (core/game_mounts.py)
        self.optional_rules = []  # von der Spielleitung eingeschaltete optionale Regeln (core/optional_rules.py)

    def get_character_or_enemy_by_name(self, name):
        """Retrieves a character or enemy instance by its unique name."""
        for char in list(self.online_players.values()) + list(self.disconnected_players.values()):
            if char.name == name:
                return char
        # Suche auch in offline_players
        for char in getattr(self, 'offline_players', []):
            if char.name == name:
                return char
        for enemy in self.enemies:
            if enemy.name == name:
                return enemy
        return None

    def roll_initiative_for_all(self, players=None, heroes_surprised=False):
        """Rolls initiative for all players (online+offline) and enemies.

        Überraschung (SRD 5.1): Feinde, die die Helden beim Kampfbeginn noch nicht bemerkt haben, sind überrascht;
        mit ``heroes_surprised`` (Hinterhalt) die Helden. Überraschte setzen ihren ersten Zug aus und haben bis zu
        dessen Ende keine Reaktion."""
        self.initiative_order = []
        if players is None:
            players = list(self.online_players.values()) + list(self.disconnected_players.values())
            players += getattr(self, 'offline_players', [])
        from core import race_traits
        for char in players:
            roll = race_traits.luck(char, random.randint(1, 20))[0] + int(getattr(char, 'initiative', 0) or 0)
            self.initiative_order.append((roll, char.name))
        for enemy in self.enemies:
            roll = random.randint(1, 20) + int(getattr(enemy, 'initiative', 0) or 0)
            self.initiative_order.append((roll, enemy.name))

        self.initiative_order.sort(key=lambda x: x[0], reverse=True)
        self.controlled_mounts_leave_order()  # gelenkte Reittiere handeln im Zug ihres Reiters
        self.logger('Initiative has been rolled.')
        self.reactions = {}
        self.castings = {}
        self.helps = {}
        self.readied = {}
        self.breath = {}
        self.surprised = {e.name for e in self.enemies if getattr(e, 'faction', FOE) == FOE and not self.is_aware(e)}
        if heroes_surprised:
            self.surprised |= {c.name for c in players}
        if self.surprised:
            self.logger(f"Überrascht: {', '.join(sorted(self.surprised))}.")

        if self.initiative_order:
            self.current_turn_index = 0
            self.round_number = 1
            self.lair_turn(None, self._init_at(0), True)  # Hortaktion vor dem ersten Zug (core/game_lairs.py)
            self.start_next_turn()
        else:
            self.current_turn_index = -1
            self.turn_action_state = {}
            self.round_number = 0

        return self.initiative_order

    def in_combat(self):
        """Läuft ein Kampf? Nach dem Sieg bleiben die Helden in der Initiative stehen, der Zug-Index ist dann -1."""
        return bool(self.initiative_order) and self.current_turn_index != -1

    @settles
    def end_turn(self):
        """Ends the current turn and proceeds to the next in the initiative order."""
        if not self.initiative_order:
            return None
        previous = self.current_turn_index
        ending = self.get_current_turn_info()['name']
        self.end_turn_outcome = None
        self.end_of_turn_effects(self.get_character_or_enemy_by_name(ending))
        self.end_ride_turn(self.get_character_or_enemy_by_name(ending))  # Zustände des gelenkten Reittiers
        self.tidy_grapples(self.get_character_or_enemy_by_name(ending))
        self.after_terrain_move()  # wer liegt oder gepackt ist, stürzt aus der Luft in die Grube
        self.legendary_events = self.legendary_after_turn(ending)  # legendäre Aktionen (core/game_monsters.py)
        self.surprised = set(getattr(self, 'surprised', ())) - {ending}  # Überraschung endet mit dem ersten Zug
        if self.end_turn_outcome and not any(item[1] == ending for item in self.initiative_order):
            # am Zugende gefallen: handle_character_death hat den nächsten Zug schon begonnen (oder der Kampf ist aus)
            if self.current_turn_index == -1 or not self.initiative_order:
                return None
            if self.current_turn_index < previous:
                self.surprised = set()
                self.tick_round()
            return self.get_current_turn_info()
        stop = class_features.effect(self.get_character_or_enemy_by_name(ending), class_features.TIME_STOP)
        if stop is not None:  # Zeitstopp: noch ein Zug für denselben, ohne dass eine Runde vergeht
            left = int(stop.get('turns', 0) or 0)
            if left > 0:
                stop['turns'] = left - 1
                self.logger(f"Zeitstopp: {ending} ist gleich noch einmal am Zug"
                            + (f" (danach noch {left - 1})." if left > 1 else ' (der letzte Zug).'))
                return self.start_next_turn()
            class_features.remove_effect(self.get_character_or_enemy_by_name(ending), class_features.TIME_STOP)
            self.logger('Zeitstopp endet: Die Zeit läuft für alle weiter.')
        self.current_turn_index = (self.current_turn_index + 1) % len(self.initiative_order)
        wrapped = self.current_turn_index <= previous
        if wrapped:
            self.round_number = max(1, getattr(self, 'round_number', 0)) + 1
            self.surprised = set()
            self.tick_round()
        self.lair_turn(self._init_at(previous), self._init_at(self.current_turn_index), wrapped)  # Initiative 20
        return self.start_next_turn()

    def _init_at(self, index):
        """Initiativewert des Eintrags ``index`` oder None."""
        order = self.initiative_order or []
        return order[index][0] if isinstance(index, int) and 0 <= index < len(order) else None

    def start_next_turn(self):
        """Initializes state for the current turn; skips missing actors, terminates if none exist."""
        if not self.initiative_order or self.current_turn_index == -1:
            return None
        n = len(self.initiative_order)
        for _ in range(n):
            if not (0 <= self.current_turn_index < n):
                self.current_turn_index = 0
            name = self.initiative_order[self.current_turn_index][1]
            actor = self.get_character_or_enemy_by_name(name)
            if actor:
                incapacitated = (isinstance(actor, Character) and actor.hit_points <= 0) or not conditions.can_act(actor)
                surprised = name in getattr(self, 'surprised', ())
                movement = self.movement_tiles(actor) * (2 if class_features.hasted(actor) else 1)
                if not incapacitated and conditions.stand_up(actor):
                    movement //= 2
                    self.logger(f'{name} steht auf (kostet die halbe Bewegung).')
                movement = int(movement * conditions.speed_factor(actor))
                per = actor.actions_per_turn
                if isinstance(actor, Character):
                    per = max(int(per or 1), class_features.attacks_per_action(actor))
                if conditions.has(actor, 'slowed'):
                    per = 1  # Verlangsamen: nur ein Angriff pro Zug
                blocked = incapacitated or surprised
                self.turn_action_state = {
                    'movement_left': 0 if blocked else movement,
                    'attacks_left': 0 if blocked else per,
                    'attacks_per_action': per,
                    'action_used': blocked,
                    'bonus_used': blocked,
                }
                if surprised:
                    self.turn_action_state['surprised'] = True
                self.logger(f'Next turn: {name}')
                if surprised:
                    self.logger(f'{name} ist überrascht und setzt diesen Zug aus.')
                active = conditions.labels(actor, with_rounds=False)
                if active:
                    self.logger(f"{name}: {', '.join(active)}" + (' – kann nicht handeln.' if incapacitated else '.'))
                self.zone_hits = set()  # Zauberflächen wirken je Zug einmal beim Betreten (core/zones.py)
                self.start_of_turn_features(actor)
                self.start_of_turn_effects(actor)
                self.start_ride_turn(actor)  # Reiter: Bewegung des gelenkten Reittiers (core/game_mounts.py)
                return self.get_current_turn_info()
            self.logger(f'Character {name} not found, advancing turn.')
            self.current_turn_index = (self.current_turn_index + 1) % n
            if self.current_turn_index == 0:
                self.round_number = max(1, getattr(self, 'round_number', 0)) + 1
        self.current_turn_index = -1
        self.turn_action_state = {}
        return None

    @staticmethod
    def movement_tiles(actor):
        """Bewegung in Feldern. Gegnerwerte aus enemies.json stehen in Fuß (5 Fuß je Feld)."""
        try:
            speed = int(getattr(actor, 'speed', 6) or 0)
        except (TypeError, ValueError):
            speed = 6
        beast = class_features.beast_data(actor) if isinstance(actor, Character) else None
        if beast is not None:  # Tiergestalt: Bewegung des Tiers (Fuß)
            speed = max(1, int(beast.get('speed', 30) or 30) // 5)
        if isinstance(actor, Enemy) and speed >= 15:
            speed = min(14, speed // 5)  # ältere Spielstände speichern Fuß
        return max(0, class_features.spell_speed(actor, speed))  # Langschritt, Fliegen

    def get_current_turn_info(self):
        """Returns a dictionary with the current turn's state."""
        order = self.initiative_order
        idx = self.current_turn_index
        if not order or not isinstance(idx, int) or idx < 0 or idx >= len(order):
            return {'name': None, 'pos': None, 'state': self.turn_action_state}
        name = order[idx][1]
        return {'name': name, 'pos': self.find_object_pos(name), 'state': self.turn_action_state}

    def sees_figure(self, viewer_name, other_name):
        """Sichtlinie zwischen zwei Figuren auf der Karte; False, wenn eine davon nicht auf der Karte steht."""
        a, b = self.find_object_pos(viewer_name), self.find_object_pos(other_name)
        return a is not None and b is not None and line_of_sight(self.map_data, a, b)

    def fear_allows(self, figure, from_pos, to_pos):
        """Verängstigte Figuren gehen nicht freiwillig näher an die Quelle ihrer Angst heran."""
        source = conditions.fear_source(figure) if 'frightened' in conditions.active_keys(figure) else None
        spot = self.find_object_pos(source) if source else None
        return spot is None or chebyshev(to_pos, spot) >= chebyshev(from_pos, spot)

    @settles
    def exploring(self, actor):
        """Erkunden: Außerhalb des Kampfs (kein Zug läuft) gehen Helden frei, ohne Bewegungsgrenze."""
        return isinstance(actor, Character) and self.get_current_turn_info()['name'] is None

    def move_object(self, obj_name, to_pos, *, dm_override=False, rng=random):
        """Validates fully, then moves. Returns (success, reason); failures change nothing.
        Außerhalb des Kampfs gehen Helden beliebig weit (exploring); Fallen und Gefahren wirken weiter,
        Gelegenheitsangriffe gibt es ohne Kampf nicht."""
        actor = self.get_character_or_enemy_by_name(obj_name)
        exploring = not dm_override and self.exploring(actor)
        if not dm_override and isinstance(actor, Character) and actor.hit_points <= 0:
            return False, 'Bei 0 TP kann die Figur nicht selbst handeln. Der DM kann eingreifen.'
        if not dm_override and actor is not None and conditions.speed_factor(actor) == 0:
            return False, f"{obj_name} kann sich nicht bewegen ({', '.join(conditions.labels(actor, False))})."
        if not dm_override and not exploring and obj_name != self.get_current_turn_info()['name']:
            self.logger(f'Error: {obj_name} tried to move out of turn.')
            return False, 'Cannot move out of turn.'
        md = self.map_data
        if not md or not isinstance(md.get('tiles'), dict):
            return False, 'No map loaded.'
        try:
            if isinstance(to_pos, (str, bytes, dict)) or len(to_pos) != 2:
                raise ValueError
            r, c = to_pos
            if any(isinstance(v, bool) or not isinstance(v, int) for v in (r, c)):
                raise ValueError
        except (TypeError, ValueError):
            return False, 'Invalid target position.'
        to_pos = (r, c)
        tiles = md['tiles']
        rows, cols = md.get('rows'), md.get('cols')
        if r < 0 or c < 0 or (isinstance(rows, int) and r >= rows) or (isinstance(cols, int) and c >= cols):
            return False, 'Target out of bounds.'
        target = tiles.get(to_pos)
        if not isinstance(target, dict):
            return False, 'Target tile does not exist.'
        if target.get('type') == 'Wall':
            return False, 'Target is a wall.'
        if target.get('object'):
            return False, 'Target is occupied.'
        if target.get('barrier'):
            return False, 'Target is blocked by a wall spell.'
        if tile_blocks(target):
            return False, 'Target is blocked by furniture.'
        from_pos = self.find_object_pos(obj_name)
        if not from_pos:
            return False, f'{obj_name} not found on map.'
        if not dm_override and actor is not None and not self.fear_allows(actor, from_pos, to_pos):
            return False, f'{obj_name} ist verängstigt und geht nicht näher an {conditions.fear_source(actor)} heran.'
        budget = self.turn_action_state.get('movement_left', 0)
        profile = self.move_profile(actor)  # Gelände: schwieriges Gelände, Schwimmen, Gruben (core/terrain.py)
        if exploring:
            route = find_path(md, from_pos, to_pos, profile)
            cost = path_cost(md, route, profile) if route else None
            if cost is None:
                return False, 'Kein Weg dorthin.'
            self.turn_action_state.pop('hazards', None)  # jeder Gang zählt neu (Braunschimmel u. Ä.)
        elif not dm_override:
            cost = self._path_cost(from_pos, to_pos, budget, profile)
            if cost is None:
                return False, 'Target not reachable with remaining movement.'
        path = []
        avoid = tuple(sorted(p for p in set(self.known_traps()) | self.hazard_avoid(actor)
                             if p not in (tuple(to_pos), from_pos)))
        if avoid:  # um entdeckte Fallen und Gefahren herum, wenn die Bewegung reicht (game_traps.py, game_hazards.py)
            around = find_path(md, from_pos, to_pos, dict(profile or {}, avoid=avoid))
            longer = path_cost(md, around, profile) if around else None
            if around and (dm_override or (longer is not None and (exploring or longer <= budget))):
                path = around
                cost = longer if not dm_override else None
        path = path or find_path(md, from_pos, to_pos, profile) or find_path(md, from_pos, to_pos) or [from_pos, to_pos]
        if path[0] != from_pos:
            path = [from_pos] + path
        full = path
        if not dm_override:
            path = self.hop_path(path, obj_name)  # über durchquerte Figuren hinweg (core/game_options.py)
        events = []
        if dm_override:
            self.carry(from_pos, to_pos)  # mit Reiter oder Reittier (core/game_mounts.py)
            stop = len(path) - 1
        else:
            stop, events = self.walk_path(obj_name, path, rng, exploring=exploring)  # Gelegenheitsangriffe
        walked = path[:stop + 1]
        if not dm_override:
            self.used_pass(full, walked[-1])  # Überrennen, Durchschlüpfen: nur einmal (core/game_options.py)
        self.last_move = {'name': obj_name, 'path': walked, 'events': events, 'stopped': stop < len(path) - 1}
        self.open_doors(walked[1:] if len(walked) > 1 else walked)
        if not dm_override:
            self.check_all_hidden()  # Versteckte, die jetzt ein Gegner deutlich sieht, sind entdeckt
        still_turn = self.get_current_turn_info()['name'] == obj_name
        alive = actor is None or self.alive(actor)
        if not dm_override and still_turn:
            spent = cost if stop == len(path) - 1 else (path_cost(md, walked, profile) or stop)
            stuck = actor is not None and conditions.speed_factor(actor) == 0  # Fallnetz, gepackt …
            self.turn_action_state['movement_left'] = max(0, budget - spent) if alive and not stuck else 0
        end = walked[-1]
        if self.find_object_pos(obj_name) is not None:
            self.logger(f'{"DM: " if dm_override else ""}{obj_name} moved from {from_pos} to {end}.')
        if not dm_override and alive and self.find_object_pos(obj_name) == end:
            self._spring_trap(obj_name, end, tiles[end], rng)  # sonst schon unterwegs (walk_path)
        if dm_override:
            self.settle_in_pit(obj_name)  # von der Spielleitung hineingestellt: liegt schon unten
        self.after_terrain_move(rng)
        if stop < len(path) - 1:
            return True, f'{obj_name} wird unterwegs aufgehalten.'
        return True, 'Move successful.'

    @settles
    def handle_attack(self, attacker_name, target_name, attack_roll=None, damage_roll=None, attack_name=None, *,
                      dm_override=False, natural_roll=None, options=None, rng=random, profile=None,
                      opportunity=False, readied=False):
        """Handles an attack. Explicit rolls (manual dice) must be bounded ints; otherwise server rolls.

        options (nur Helden): {'smite': Grad, 'stun': True, 'reckless': True, 'inspiration': True}.
        Sind alle Angriffe der Aktion verbraucht, aber Bonusschläge (Kampfkünste, Schlaghagel) offen,
        wird waffenlos zugeschlagen. ``profile`` gibt die Angriffswerte vor (Gelegenheitsangriff, Zweitwaffe);
        ``opportunity`` markiert einen Gelegenheitsangriff (core/game_reactions.py), ``readied`` einen
        bereitgehaltenen Angriff (core/game_actions.py)."""
        state = self.turn_action_state
        bonus_strike = horde_strike = haste_strike = False
        if not dm_override and attacker_name != self.get_current_turn_info()['name']:
            return {'success': False, 'reason': 'Cannot attack out of turn.'}
        if not dm_override and state.get('attacks_left', 0) <= 0:
            if state.get('haste_attacks', 0) > 0:
                haste_strike = True  # Hast: ein zusätzlicher Waffenangriff
            elif state.get('bonus_attacks', 0) > 0:
                bonus_strike = True
            elif state.get('horde_attacks', 0) > 0:
                horde_strike = True
            else:
                return {'success': False, 'reason': 'No attacks left.'}
        attacker = self.get_character_or_enemy_by_name(attacker_name)
        target = self.get_character_or_enemy_by_name(target_name)
        if not attacker or not target:
            return {'success': False, 'reason': 'Attacker or target not found.'}
        if not dm_override and isinstance(attacker, Character) and attacker.hit_points <= 0:
            return {'success': False, 'reason': 'Bei 0 TP kann die Figur nicht selbst angreifen.'}
        if attacker is target:
            return {'success': False, 'reason': 'Cannot attack self.'}
        if class_features.unreachable(target):
            where = ('verbannt' if conditions.has(target, 'banished') else 'nicht zu verletzen (Treuer Hund)'
                     if (getattr(target, 'summon', None) or {}).get('untouchable')
                     else 'in einer Kugel eingeschlossen' if conditions.has(target, 'enclosed')
                     else 'auf der Ätherebene (Ätherischsein)'
                     if class_features.effect(target, class_features.ETHEREAL) is not None
                     else 'gerade auf der Ätherebene (Blinzeln)')
            return {'success': False, 'reason': f'{target.name} ist {where}.'}
        if conditions.has(attacker, 'polymorphed'):
            return {'success': False, 'reason': f'{attacker.name} ist verwandelt und kann nicht angreifen.'}
        if conditions.has(attacker, 'enclosed'):
            return {'success': False, 'reason': f'{attacker.name} ist in einer Kugel eingeschlossen.'}
        if class_features.effect(attacker, class_features.GASEOUS) is not None:
            return {'success': False, 'reason': f'{attacker.name} ist gasförmig und kann nicht angreifen.'}
        if class_features.effect(attacker, class_features.ETHEREAL) is not None:
            return {'success': False, 'reason': f'{attacker.name} ist auf der Ätherebene und erreicht niemanden.'}
        if not dm_override and not conditions.can_act(attacker):
            return {'success': False, 'reason': f"{attacker.name} kann nicht handeln ({', '.join(conditions.labels(attacker, False))})."}
        if not dm_override and not bonus_strike and not opportunity:
            slowed = self.slowed_problem(attacker, class_features.ATTACK)
            if slowed:
                return {'success': False, 'reason': slowed}

        def ok(v, lo, hi):
            return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi

        if attack_roll is not None and not ok(attack_roll, -20, 100):
            return {'success': False, 'reason': 'Invalid attack roll.'}
        if damage_roll is not None and not ok(damage_roll, 0, 1000):
            return {'success': False, 'reason': 'Invalid damage roll.'}

        if natural_roll is not None and (not ok(natural_roll, 1, 20) or attack_roll is not None):
            return {'success': False, 'reason': 'Invalid attack roll.'}

        if horde_strike:
            origin = self.find_object_pos(state.get('horde_from', ''))
            spot = self.find_object_pos(target_name)
            if (target_name == state.get('horde_from') or origin is None or spot is None
                    or max(abs(origin[0] - spot[0]), abs(origin[1] - spot[1])) > 1):
                return {'success': False, 'reason': 'Hordenbrecher: nur gegen eine andere Kreatur neben dem ersten Ziel.'}
        unarmed_bonus = bonus_strike and state.get('bonus_kind', 'unarmed') == 'unarmed'
        if profile is not None:
            attack_info = dict(profile)
        elif unarmed_bonus:
            attack_info = self.bonus_attack_profile(attacker)
        elif bonus_strike and state.get('bonus_kind') == 'offhand' and isinstance(attacker, Character):
            attack_info = self.offhand_profile(attacker)
        else:
            attack_info = self._select_attack(attacker, attack_name)
        attack_info = self.spell_weapon(attacker, attack_info, unarmed_bonus)
        if bonus_strike and not unarmed_bonus and not attack_info.get('melee', True):
            return {'success': False, 'reason': 'Raserei: Der Bonusangriff geht nur mit einer Nahkampfwaffe.'}
        opts = {}
        if isinstance(attacker, Character):
            opts, problem = class_features.check_options(attacker, attack_info, options)
            if problem:
                return {'success': False, 'reason': problem}
            if opts.get('open_hand') and not (dm_override or (unarmed_bonus and state.get('flurry_left', 0) > 0)):
                return {'success': False, 'reason': 'Technik der offenen Hand gilt nur für die Schläge des Schlaghagels.'}
        distance = None  # ohne Karte unbekannt
        if self.map_data and self.map_data.get('tiles'):
            pa, pb = self.find_object_pos(attacker_name), self.find_object_pos(target_name)
            if pa is None or pb is None:
                return {'success': False, 'reason': 'Attacker or target not on map.'}
            try:
                reach = int(attack_info.get('range', 1))
            except (TypeError, ValueError):
                reach = 1
            distance = max(abs(pa[0] - pb[0]), abs(pa[1] - pb[1]))
            if not dm_override and distance > max(reach, 1):
                return {'success': False, 'reason': 'Target out of range.'}
            if not dm_override and not line_of_sight(self.map_data, pa, pb):
                return {'success': False, 'reason': 'No line of sight.'}
            if (attack_info.get('ranged') or reach > 2) and distance > 1 and self.wind_blocks(pa, pb):
                return {'success': False, 'reason': 'Die Windwall lenkt das Geschoss ab.'}
        if not dm_override or opportunity or readied:  # Heiligtum: erst ein Weisheitsrettungswurf
            refused = self.sanctuary_check(attacker, target, rng)
            if refused:
                return {'success': False, 'reason': refused, 'sanctuary': True}
        if isinstance(target, Enemy):
            self.alert(target)  # wer angegriffen wird, hat die Helden bemerkt
        if conditions.remove(target, 'calmed'):  # Gefühle besänftigen endet, wenn das Ziel angegriffen wird
            self.logger(f'{target.name} ist nicht mehr besänftigt.')

        die = None
        sees = (lambda source: self.sees_figure(attacker_name, source)) if distance is not None else None
        adv, dis = conditions.attack_mode(attacker, target, distance, sees)
        if distance is not None:  # Licht: Ziel im Dunkeln, Angriff aus dem Dunkeln, Sonnenlicht
            lit_adv, lit_dis = self.light_modes(attacker, target)
            adv, dis = adv + lit_adv, dis + lit_dis
        if self._pack_tactics(attacker, target):
            adv.append('Rudeltaktik')
        helped = self.help_mode(attacker, target)  # Helfen: der nächste Angriff eines Verbündeten
        if helped:
            adv.append(helped)
        flank = self.flanking_mode(attacker, target, attack_info, distance)  # optionale Regel (core/game_options.py)
        if flank:
            adv.append(flank)
        self.feature_modes(attacker, target, attack_info, opts, adv, dis)
        if distance is not None:
            self.terrain_modes(attacker, target, attack_info, distance, adv, dis)  # Unterwasserkampf
        if opportunity and self.opportunity_note(target):
            dis.append(self.opportunity_note(target))
        if distance is not None and conditions.combine(adv, dis) != conditions.DISADVANTAGE:
            guard = self.protection_guard(attacker, target)
            if guard is not None:
                self.use_reaction(guard)
                dis.append(f'Schutz ({guard.name})')
        mode = conditions.combine(adv, dis)
        if opts.get('inspiration'):
            attacker.inspiration = False
        if opts.get('reckless'):
            state['reckless'] = True
            class_features.add_effect(attacker, 'Rücksichtsloser Angriff', class_features.RECKLESS, 2)
        if attack_roll is not None:
            final_roll = attack_roll
            detail = f'Manueller Gesamtwurf: {final_roll}'
        else:
            try:
                bonus = int(attack_info.get('to_hit', 0) or 0)
            except (TypeError, ValueError):
                bonus = 0
            again = False
            if natural_roll is None:
                from core import race_traits
                die, again = race_traits.d20(attacker, rng, mode)  # Glückspilz: eine 1 neu würfeln
            else:
                die = natural_roll
            final_roll = die + bonus
            detail = f'W20: {die} | Angriffsbonus: {bonus:+d} | Gesamt: {final_roll}'
            if again:
                detail += ' | Glückspilz: 1 neu gewürfelt'
            blessed = class_features.bless_die(attacker, rng)
            if blessed:
                final_roll += blessed
                detail += f' | Segen +{blessed} = {final_roll}'
            baned = combat.bane_die(attacker, rng)
            if baned:
                final_roll -= baned
                detail += f' | Verderben −{baned} = {final_roll}'
            blurred = combat.sight_penalty(attacker)
            if blurred:
                final_roll -= blurred
                detail += f' | Augenfäule −{blurred} = {final_roll}'
        if adv or dis:
            label = {conditions.ADVANTAGE: 'Vorteil', conditions.DISADVANTAGE: 'Nachteil'}.get(mode, 'Vorteil und Nachteil heben sich auf')
            detail += f" | {label} ({', '.join(adv + dis)})"
            if mode != conditions.NORMAL and (natural_roll is not None or attack_roll is not None):
                detail += ' – bitte beim eigenen Wurf berücksichtigen'
        target_ac = combat.armor_class(target)  # mit Schild des Glaubens bei Gegnern
        decoy = self.mirror_decoy(target, rng)  # Spiegelbild: der Angriff zielt auf ein Trugbild
        if decoy is not None:
            target_ac = decoy
            detail += f' | zielt auf ein Trugbild (RK {decoy})'
        if distance is not None:
            from utils.cover import cover_bonus, describe as cover_text
            shelter = cover_bonus(self.map_data, pa, pb)
            if shelter:
                target_ac += shelter
                detail += f' | {cover_text(shelter)} RK'
        own_turn = self.get_current_turn_info()['name'] == attacker_name
        if (decoy is None and isinstance(target, Character) and own_turn and target_name in state.get('hit_list', ())
                and class_features.has_sub(target, class_features.RANGER, 'hunter', 7)
                and class_features.choice(target, 'hunter_defense') == 'multiattack'):
            target_ac += 4
            detail += ' | Mehrfachangriffs-Verteidigung +4 RK'
        if (isinstance(attacker, Character) and attack_roll is None and die not in (1, 20)
                and final_roll < target_ac):
            inspired = class_features.use_bardic(attacker, target_ac - final_roll, rng)
            if inspired:
                final_roll += inspired
                detail += f' | Bardeninspiration +{inspired} = {final_roll}'
        crit_at = int(attack_info.get('crit', 20) or 20) if die is not None else 20
        notes = []
        if die is not None and die < crit_at and die != 1:
            before = final_roll
            final_roll = self.cutting_words(attacker, target, final_roll, target_ac, notes, rng)
            if final_roll != before:
                detail += f' | {notes[-1]} = {final_roll}'
        if decoy is None and not (die is not None and die >= crit_at):
            shield = self.shield_reaction(target, final_roll, target_ac)  # Schild: +5 RK als Reaktion
            if shield:
                target_ac += shield
                detail += f' | {target.name} wirkt Schild: RK {target_ac}'
        prefix = 'Gelegenheitsangriff: ' if opportunity else 'Bereitgehaltener Angriff: ' if readied else ''
        self.logger(f'{prefix}{attacker.name} greift {target.name} an: {detail}')
        outcome = {'success': True, 'hit': False, 'damage': 0, 'target_hp': 0,
                   'attack_total': final_roll, 'roll_detail': detail, 'attack_name': attack_info.get('name')}
        if opportunity:
            outcome['opportunity'] = True
        if readied:
            outcome['readied'] = True
        auto_hit = die is not None and die >= crit_at
        hit_roll = auto_hit or (die != 1 and final_roll >= target_ac)
        if decoy is not None:  # Trugbild: getroffen verschwindet es, Schaden gibt es nie
            outcome['decoy'] = True
            outcome['notes'] = [self.mirror_hit(target) if hit_roll else 'verfehlt das Trugbild']
            hit_roll = auto_hit = False
        critical = (auto_hit or (hit_roll and conditions.auto_critical(target, distance))) and \
            not (isinstance(target, Character) and items.has_flag(target, 'crit_immune'))
        outcome['critical'] = critical
        if critical and auto_hit and die < 20:
            notes.append(f'kritisch ab {crit_at}')
        if critical and not auto_hit:
            notes.append('kritisch, weil das Ziel wehrlos ist')
        if hit_roll:
            if damage_roll is not None:
                damage = damage_roll
            else:
                try:
                    modifier = attack_info.get('damage_modifier', 0)
                    if type(modifier) is not int or not -100 <= modifier <= 100:
                        raise ValueError('Invalid modifier')
                    damage = max(0, self._weapon_dice(attack_info, critical, rng) + modifier)
                    damage = self.size_damage(attacker, damage, notes, rng)  # Vergrößert, Verkleinert
                    damage = self._typed_damage(attacker, target, attack_info, damage, critical, notes, rng)
                except (ValueError, TypeError):
                    return {'success': False, 'reason': 'Ungültiger Schadensausdruck. Bitte Angriff beim DM prüfen.'}
            if attack_info.get('style'):
                notes.append(f"Kampfstil {attack_info['style']}")
            if attack_info.get('magic_weapon'):
                notes.append(f"Magische Waffe +{attack_info['magic_weapon']}")
            if attack_info.get('shillelagh'):
                notes.append('Shillelagh')
            if attack_info.get('rage'):
                notes.append(f"Kampfrausch +{attack_info['rage']}")
            damage += self.feature_damage(attacker, target, attack_info, opts, mode, critical, notes, rng)
            if (conditions.has(attacker, 'enfeebled') and not attack_info.get('ranged')
                    and self._range_of(attack_info) <= 2):  # Strahl der Entkräftung: Nahkampf halbiert
                damage //= 2
                notes.append('entkräftet: halber Schaden')
            damage = self.defensive_reactions(attacker, target, attack_info, damage, notes, rng)
            if isinstance(target, Character):
                rest, ended = class_features.absorb_wild_shape(target, damage)
                if rest != damage:
                    notes.append(ended or f'{damage - rest} trifft die Tiergestalt')
                beast_part, damage = damage - rest, rest
                temp = int(getattr(target, 'temp_hp', 0) or 0)
                if temp and damage > 0:
                    used = min(temp, damage)
                    target.temp_hp = temp - used
                    damage -= used
                    notes.append(f'{used} von temporären TP abgefangen')
                if target.hit_points <= 0:
                    from core.rules import damage_at_zero
                    status = damage_at_zero(target, critical)
                    outcome['death_saves'] = dict(target.death_saves)
                    self.logger(f'{target.name} erleidet bei 0 TP Schaden: '
                                f"{'zwei Fehlschläge' if critical else 'ein Fehlschlag'} beim Todesrettungswurf"
                                f"{' – tot.' if status == 'dead' else '.'}")
                target.hit_points = max(0, target.hit_points - damage)
                outcome['target_hp'] = target.hit_points
                damage += beast_part  # zählt als erlittener Schaden (Konzentration, Anzeige)
            else:
                target.hp -= damage
                outcome['target_hp'] = target.hp
            if opts.get('stun') and outcome['target_hp'] > 0:
                self.stunning_strike(attacker, target, notes, rng)
            if opts.get('open_hand') and outcome['target_hp'] > 0:
                self.open_hand_technique(attacker, target, opts['open_hand'], notes, rng)
            if attack_info.get('on_hit') and outcome['target_hp'] > 0:  # Gift, Lähmung, Packen …
                notes += self.apply_on_hit(attacker, target, attack_info, rng)
            if isinstance(attacker, Character) and outcome['target_hp'] > 0:  # Gift auf der Waffe
                note, extra = self.weapon_poison_hit(attacker, target, attack_info, rng)
                if note:
                    notes.append(note)
                if extra:
                    combat.apply_damage(target, extra)
                    damage += extra
                    outcome['target_hp'] = self._hp(target)
            if own_turn and not dm_override:
                state['hit_list'] = list(state.get('hit_list', ())) + [target_name]
            outcome['hit'] = True
            outcome['damage'] = damage
            outcome['damage_type'] = attack_info.get('type', '')
            if notes:
                outcome['notes'] = notes
            self.logger(f"HIT! {target.name} takes {damage} damage. HP is now {outcome['target_hp']}."
                        + (f" ({'; '.join(notes)})" if notes else ''))
            self.after_damage(target, damage, rng)
            outcome['target_hp'] = self._hp(target)  # Todesschutz, Unermüdlicher Kampfrausch: 1 TP
            if outcome['target_hp'] <= 0:
                if not isinstance(target, Character):
                    self.on_kill(attacker, target)
                if isinstance(target, Character):
                    outcome['incapacitated'] = True
                    self.logger(f'{target.name} hat 0 TP und bleibt auf der Karte. Todesrettungswürfe über den Charakterbogen.')
                    if self.get_current_turn_info()['name'] == target.name:
                        self.turn_action_state.update(movement_left=0, attacks_left=0, bonus_attacks=0)
                else:
                    outcome['combat_result'] = self.handle_character_death(target.name)
                    outcome['defeated'] = True
        else:
            self.logger(f"MISS! {attacker.name}'s attack on {target.name} failed."
                        + (f" ({outcome['notes'][0]})" if decoy is not None else ''))
        self.reveal(attacker)  # Unsichtbarkeit endet nach dem Angriff
        if self.is_opponent(attacker, target):
            self.break_sanctuary(attacker)
        if not dm_override:
            if haste_strike:
                state['haste_attacks'] = 0
                state['attacked'] = True
            elif bonus_strike:
                state['bonus_attacks'] = max(0, state.get('bonus_attacks', 0) - 1)
                if unarmed_bonus and state.get('flurry_left', 0) > 0:
                    state['flurry_left'] -= 1
            elif horde_strike:
                state['horde_attacks'] = 0
            else:
                state['attacks_left'] = max(0, state.get('attacks_left', 0) - 1)
                state['action_used'] = True
                state['attacked'] = True
                if (isinstance(attacker, Character) and not state.get('horde_used')
                        and class_features.has_sub(attacker, class_features.RANGER, 'hunter', 3)
                        and class_features.choice(attacker, 'hunter_prey') == 'horde'):
                    state.update(horde_used=True, horde_attacks=1, horde_from=target_name)
                    outcome['horde'] = True
                if state['attacks_left'] <= 0 and isinstance(attacker, Character):
                    self.spend_action()
        if outcome.get('hit'):  # Feuerschild, Heilige Aura (erst jetzt: fällt der Angreifer, endet sein Zug)
            self.retaliate(attacker, target, attack_info, distance, outcome, rng)
        self.time_stop_touch(attacker, [target.name])  # ein Angriff im Zeitstopp beendet ihn
        return outcome

    @staticmethod
    def _weapon_dice(attack_info, critical, rng=random):
        """Waffenwürfel: Kritisch verdoppelt sie, Brutaler Kritischer Treffer legt Würfel dazu,
        Kampf mit großen Waffen würfelt 1 und 2 einmal neu."""
        from utils.non_ui_helpers import parse_dice
        count, sides, fixed = parse_dice(attack_info.get('damage', '1d4'))
        dice = count * (2 if critical else 1)
        if critical and sides:
            dice += int(attack_info.get('brutal', 0) or 0)
        total = fixed
        for _ in range(dice if sides else 0):
            value = rng.randint(1, sides)
            if attack_info.get('reroll_low') and value <= 2:
                value = rng.randint(1, sides)
            total += value
        return total

    def handle_character_death(self, character_name):
        """Removes a defeated character/enemy from combat; safe without a map."""
        obj = self.get_character_or_enemy_by_name(character_name)
        if isinstance(obj, Character):
            obj.hit_points = max(0, obj.hit_points)
            if self.get_current_turn_info()['name'] == obj.name:
                self.turn_action_state.update(movement_left=0, attacks_left=0)
            return 'INCAPACITATED'
        self.logger(f'{character_name} has been defeated!')
        spot = self.find_object_pos(character_name)
        self.release_figure(character_name)  # Reittier bleibt stehen, Reiter stürzt herab (core/game_mounts.py)
        active_name = self.get_current_turn_info()['name']
        defeated_index = -1
        for i, item in enumerate(self.initiative_order):
            if item[1] == character_name:
                defeated_index = i
                break
        obj = self.get_character_or_enemy_by_name(character_name)
        if isinstance(obj, Enemy) and obj in self.enemies:
            self.drop_loot(obj, spot)
            self.enemies.remove(obj)
            if getattr(obj, 'faction', None) != ALLY:
                self.xp_pool = min(10 ** 7, int(getattr(self, 'xp_pool', 0) or 0) + int(getattr(obj, 'xp', 0) or 0))
        if defeated_index != -1:
            self.initiative_order.pop(defeated_index)
        if defeated_index != -1 and defeated_index < self.current_turn_index:
            self.current_turn_index -= 1
        tiles = (self.map_data or {}).get('tiles') or {}
        for pos, tile in tiles.items():
            if isinstance(tile, dict) and tile.get('object') == character_name:
                tile['object'] = None
                break
        if not self.foes_left():
            self.logger('VICTORY! All enemies have been defeated.')
            self.current_turn_index = -1
            self.turn_action_state = {}
            return 'VICTORY'
        if active_name == character_name:
            if self.initiative_order:
                self.current_turn_index = defeated_index % len(self.initiative_order)
                if self.current_turn_index < defeated_index:
                    self.round_number = max(1, getattr(self, 'round_number', 0)) + 1
                self.start_next_turn()
            else:
                self.current_turn_index = -1
                self.turn_action_state = {}
        return 'DEFEATED'

    def handle_dm_attack(self, attacker_name, target_name, attack_info):
        """
        Handles an attack initiated by the DM for one of their enemies.
        `attack_info` is a dictionary for a specific attack, e.g. from enemy.attacks.
        """
        # This reuses the same logic as a player attack, but the attack_info is provided directly.
        # It also rolls dice for attack and damage, as the DM doesn't provide them.

        attack_roll = random.randint(1, 20)
        # Add to_hit bonus if available
        total_attack_roll = attack_roll + attack_info.get('to_hit', 0)

        damage_roll = roll_dice(attack_info.get('damage', '1d4'))

        self.logger(f"{attacker_name} greift {target_name} mit {attack_info.get('name', 'einem Angriff')} an! Wurf: {total_attack_roll}")

        return self.handle_attack(
            attacker_name=attacker_name,
            target_name=target_name,
            attack_roll=total_attack_roll,
            damage_roll=damage_roll
        )
    @staticmethod
    def normalize_map(md):
        """Returns map data with tuple tile keys (decodes stored format if needed)."""
        if not isinstance(md, dict):
            return None
        tiles = md.get('tiles')
        needs = isinstance(tiles, list) or (isinstance(tiles, dict) and any(isinstance(k, str) for k in tiles))
        if needs:
            from utils.formats import decode_map
            return decode_map(md)
        return md
    def apply_session(self, session):
        """Restores a decoded session without rerolling or rebuilding enemies. Atomic commit."""
        offline = []
        for p in session.get('offline_players') or []:
            offline.append(p if isinstance(p, Character) else Character.from_dict(p))
        enemies = []
        for e in session.get('enemies') or []:
            enemies.append(e if isinstance(e, Enemy) else Enemy.from_dict(e))
        md = self.normalize_map(session.get('map_data'))
        raw_order = session.get('initiative_order')
        if raw_order is None:
            raw_order = session.get('initiative')
        order = [(x[0], x[1]) for x in (raw_order or []) if isinstance(x, (list, tuple)) and len(x) >= 2]
        idx = session.get('current_turn_index', -1)
        if isinstance(idx, bool) or not isinstance(idx, int) or not order or not (0 <= idx < len(order)):
            idx = -1
        state = session.get('turn_action_state')
        if not isinstance(state, dict):
            state = {}
        disconnected = {p.name: p for raw in session.get('online_players', [])
                        for p in [raw if isinstance(raw, Character) else Character.from_dict(raw)]}
        self.offline_players = offline
        self.online_players = {}
        self.disconnected_players = disconnected
        self.enemies = enemies
        self.map_data = md
        self.initiative_order = order
        self.current_turn_index = idx
        self.turn_action_state = dict(state)
        self.rebuild_mounts()  # Reiter und Reittiere stehen auf der Karte (core/game_mounts.py)
        rnd = session.get('round_number')
        if isinstance(rnd, bool) or not isinstance(rnd, int) or rnd < 0:
            rnd = 1 if idx >= 0 else 0
        self.round_number = rnd
        pool = session.get('xp_pool', 0)
        self.xp_pool = pool if type(pool) is int and 0 <= pool <= 10 ** 7 else 0
    def capture_snapshot(self):
        return copy.deepcopy({
            'offline_players': self.offline_players,
            'online_players': self.online_players,
            'disconnected_players': self.disconnected_players,
            'enemies': self.enemies,
            'initiative_order': self.initiative_order,
            'map_data': self.map_data,
            'current_turn_index': self.current_turn_index,
            'turn_action_state': self.turn_action_state,
            'round_number': getattr(self, 'round_number', 0),
            'xp_pool': getattr(self, 'xp_pool', 0),
            'surprised': sorted(getattr(self, 'surprised', ())),
            'castings': getattr(self, 'castings', {}),
            'helps': getattr(self, 'helps', {}),
            'readied': getattr(self, 'readied', {}),
            'fallen': list(getattr(self, 'fallen', ())),
            'breath': getattr(self, 'breath', {}),
            'chill': getattr(self, 'chill', {}),
            'ice_limits': getattr(self, 'ice_limits', {}),
            'mounts': getattr(self, 'mounts', {}),
        })
    def restore_snapshot(self, snap):
        snap = copy.deepcopy(snap)
        self.offline_players = snap['offline_players']
        self.online_players = snap['online_players']
        self.disconnected_players = snap.get('disconnected_players', {})
        self.enemies = snap['enemies']
        self.initiative_order = snap['initiative_order']
        self.map_data = snap['map_data']
        self.current_turn_index = snap['current_turn_index']
        self.turn_action_state = snap['turn_action_state']
        self.round_number = snap.get('round_number', 1 if self.current_turn_index >= 0 else 0)
        self.xp_pool = snap.get('xp_pool', 0)
        self.surprised = set(snap.get('surprised', ()))
        self.castings = snap.get('castings', {})
        self.helps = snap.get('helps', {})
        self.readied = snap.get('readied', {})
        self.fallen = list(snap.get('fallen', []))
        self.breath = snap.get('breath', {})
        self.chill = snap.get('chill', {})
        self.ice_limits = snap.get('ice_limits', {})
        self.mounts = snap.get('mounts', {})

    def find_object_pos(self, name):
        md = self.map_data
        if not md or not isinstance(md.get('tiles'), dict):
            return None
        for pos, tile in md['tiles'].items():
            if isinstance(tile, dict) and (tile.get('object') == name or tile.get('mount') == name):
                return pos  # 'mount': Reittier unter seinem Reiter (core/game_mounts.py)
        return None
    def _path_cost(self, start, goal, budget, profile=None):
        return reachable_tiles(self.map_data, start, budget, profile).get(goal)

    @settles
    def place_object(self, name, position):
        """Explicit DM placement, separate from turn-based movement; never exposed as a client action.
        Auf ein williges Reittier gestellt, sitzt die Figur auf (gelenkt); wer allein versetzt wird, sitzt ab."""
        figure = self.get_character_or_enemy_by_name(name)
        if figure is None and self.find_object_pos(name) is None:
            return False, 'Figur nicht in dieser Sitzung vorhanden.'
        tiles = (self.map_data or {}).get('tiles', {})
        tile = tiles.get(position)
        other = self.get_character_or_enemy_by_name(tile.get('object')) if isinstance(tile, dict) else None
        if other is not None and other is not figure and figure is not None and not tile.get('mount')                 and not self.partner_of(name):
            if not self.mount_problem(figure, other, dm_override=True):
                self.mount_up(figure, other, pos=position)
                self.logger(f'DM: {name} sitzt auf {other.name} auf.')
                return True, f'{name} sitzt auf {other.name} auf.'
            if not self.mount_problem(other, figure, dm_override=True):
                self.mount_up(other, figure, pos=position)
                self.logger(f'DM: {other.name} sitzt auf {name} auf.')
                return True, f'{other.name} sitzt auf {name} auf.'
        if not tile or tile_blocks(tile):
            return False, 'Bitte ein freies, begehbares Feld wählen.'
        previous = self.find_object_pos(name)
        if previous is not None:
            if tiles[previous].get('mount') == name:  # das Reittier allein wegstellen: der Reiter bleibt zurück
                tiles[previous].pop('mount', None)
            else:
                tiles[previous]['object'] = None
        tile['object'] = name
        self.settle_in_pit(name)  # in eine Grube gestellt: liegt schon unten
        self.refresh_terrain()
        return True, f'{name} wurde auf der Karte platziert.'

    def place_party_on_starts(self):
        """Helden ohne Platz auf freie Startfelder der Karte setzen. Liefert [(Name, Feld)]."""
        from utils.map_playability import place_party_on_starts
        names = [c.name for c in self.all_characters()]
        return place_party_on_starts(self.map_data, names, lambda n: self.find_object_pos(n) is not None)

    def remove_enemy(self, name):
        """Gegner ohne Kampfergebnis entfernen (z. B. im Editor gelöscht): Liste, Initiative und Karte."""
        enemy = next((e for e in self.enemies if e.name == name), None)
        if enemy is None:
            return False
        self.release_figure(name)
        active = self.get_current_turn_info()['name']
        index = next((i for i, (_roll, n) in enumerate(self.initiative_order) if n == name), -1)
        self.enemies.remove(enemy)
        if index != -1:
            self.initiative_order.pop(index)
            if index < self.current_turn_index:
                self.current_turn_index -= 1
            elif active == name:
                if self.initiative_order:
                    self.current_turn_index = index % len(self.initiative_order)
                    if self.current_turn_index < index:  # Reihenfolge läuft über: neue Runde
                        self.round_number = max(1, getattr(self, 'round_number', 0)) + 1
                    self.start_next_turn()
                else:
                    self.current_turn_index = -1
                    self.turn_action_state = {}
        pos = self.find_object_pos(name)
        if pos is not None:
            self.map_data['tiles'][pos]['object'] = None
        return True

    def add_to_running_initiative(self, character):
        """Late entrants go at the end without rerolling the current actor or restoring spent actions."""
        if self.get_current_turn_info()['name'] is not None and not any(
                name == character.name for _, name in self.initiative_order):
            from core import race_traits
            roll = race_traits.luck(character, random.randint(1, 20))[0] + int(getattr(character, 'initiative', 0) or 0)
            self.initiative_order.append((roll, character.name))
    def wind_blocks(self, a, b):
        """Kreuzt die Bahn von a nach b eine Windwall? (Fernkampfangriffe mit Waffen verfehlen.)"""
        from core import zones
        from core.light import LightField
        md = self.map_data or {}
        for zone in zones.map_zones(md):
            if (zones.effect(zone['spell']) or {}).get('wind') and LightField._crosses(zones.zone_tiles(md, zone), a, b):
                return True
        return False

    def _pack_tactics(self, attacker, target):
        """Rudeltaktik: Vorteil, wenn ein kampffähiger Verbündeter neben dem Ziel steht."""
        if not (getattr(attacker, 'traits', None) or {}).get('pack_tactics'):
            return False
        target_pos = self.find_object_pos(target.name)
        if target_pos is None:
            return False
        for other in self.all_figures():
            if other is attacker or other is target or not self.alive(other):
                continue
            if self.side_of(other) == self.side_of(attacker):
                pos = self.find_object_pos(other.name)
                if pos is not None and chebyshev(pos, target_pos) <= 1:
                    return True
        return False

    def _typed_damage(self, attacker, target, attack_info, base, critical, notes, rng=random):
        """Schadensart, Resistenzen, Zusatzschaden (Flammenzunge, Drachentöter …) und Zusatzwirkung (Gift)."""
        magical = bool(attack_info.get('magical')) or bool(
            (getattr(attacker, 'traits', None) or {}).get('magic_weapons'))
        dtype = attack_info.get('type', '')
        total, note = combat.adjust_damage(target, base, dtype, magical)
        if note:
            notes.append(note)
        ttype = combat.creature_type(target)
        extras = [e for e in (attack_info.get('extra') or []) if isinstance(e, dict)]
        if critical and isinstance(attack_info.get('crit_extra'), dict):
            extras.append(dict(attack_info['crit_extra'], vs=None, crit=True))
        for extra in extras:
            if extra.get('vs') and ttype not in extra['vs']:
                continue
            dice = str(extra.get('dice', '0'))
            amount = items.roll(dice, rng)
            if critical and 'd' in dice and not extra.get('crit'):
                amount += items.roll(dice, rng)
            amount, note = combat.adjust_damage(target, amount, extra.get('type') or dtype, magical)
            total += amount
            notes.append(f"+{amount} {extra.get('type') or dtype or 'Schaden'}" + (f' ({note})' if note else ''))
        rider = attack_info.get('rider')
        if isinstance(rider, dict):
            save = combat.roll_save(target, rider.get('save', 'Konstitution'), int(rider.get('dc', 10)), rng,
                                    against=('poisoned',) if rider.get('type') == 'Gift' else ())
            amount = items.roll(rider.get('damage', '0'), rng)
            if save['success']:
                amount = amount // 2 if rider.get('half') else 0
            amount, note = combat.adjust_damage(target, amount, rider.get('type', ''), magical)
            total += amount
            notes.append(f"{rider.get('save')}-Rettungswurf {save['total']} gegen SG {rider.get('dc')}: "
                         f"+{amount} {rider.get('type', '')}".strip())
        return max(0, total)

    def _select_attack(self, attacker, attack_name=None):
        if isinstance(attacker, Character) and class_features.wild_shape(attacker):
            state = self.turn_action_state or {}
            used = max(0, int(state.get('attacks_per_action', 1) or 1) - int(state.get('attacks_left', 1) or 0))
            profile = class_features.beast_profile(attacker, used, attack_name)
            if profile:
                return profile
        if isinstance(attacker, Character) and attacker in self.offline_players and getattr(attacker, 'attacks', []):
            selected = next((a for a in attacker.attacks if a.get('name') == attack_name), attacker.attacks[0])
            info = dict(selected)
            info['to_hit'] = getattr(attacker, 'attack_bonus', 0) + getattr(attacker, 'proficiency', 0)
            return info
        if isinstance(attacker, Character):
            # Finesse (bessere von ST/GE) und Reichweite von Fernkampf-/Wurfwaffen
            from core.rules import weapon_profile
            return weapon_profile(attacker)
        cands = self.usable_attacks(attacker, [a for a in (getattr(attacker, 'attacks', None) or [])
                                               if isinstance(a, dict)])  # Entwaffnen: Waffe liegt am Boden
        if attack_name:
            for a in cands:
                if a.get('name') == attack_name:
                    return a
        return cands[0] if cands else {'name': 'Angriff', 'damage': '1d4'}

    # -- Spielzüge für die 2D-Sitzung ------------------------------------------
    def all_characters(self):
        return (list(self.online_players.values()) + list(self.disconnected_players.values())
                + list(getattr(self, 'offline_players', [])))

    @staticmethod
    def _range_of(attack):
        try:
            return max(1, int((attack or {}).get('range', 1) or 1))
        except (TypeError, ValueError):
            return 1

    @staticmethod
    def _average_damage(attack):
        from utils.non_ui_helpers import parse_dice
        try:
            count, sides, fixed = parse_dice((attack or {}).get('damage', '1d4'))
        except (ValueError, TypeError):
            return 0
        return count * (sides + 1) / 2.0 + fixed

    def attack_range(self, actor, attack_name=None):
        """Reichweite in Feldern; bei Gegnern ohne Angabe die größte aller Angriffe."""
        if isinstance(actor, Enemy) and attack_name is None:
            attacks = [a for a in (actor.attacks or []) if isinstance(a, dict)]
            if attacks:
                return max(self._range_of(a) for a in attacks)
        state = self.turn_action_state or {}
        if (isinstance(actor, Character) and self.get_current_turn_info()['name'] == actor.name
                and state.get('attacks_left', 0) <= 0 and state.get('bonus_attacks', 0) > 0):
            if state.get('bonus_kind', 'unarmed') == 'unarmed':
                return self._range_of(self.bonus_attack_profile(actor))
            if state.get('bonus_kind') == 'offhand':
                return self._range_of(self.offhand_profile(actor))
        return self._range_of(self._select_attack(actor, attack_name))

    def _choose_enemy_attack(self, actor, slot, distance):
        """Angriff für den n-ten Schlag: Mehrfachangriff in Reihenfolge, sonst stärkster in Reichweite."""
        attacks = [a for a in (actor.attacks or []) if isinstance(a, dict) and a.get('name')]
        usable = [a for a in attacks if self._range_of(a) >= distance]
        routine = getattr(actor, 'routine', None) or []
        if routine:
            wanted = routine[slot % len(routine)]
            for attack in usable:
                if attack['name'] == wanted:
                    return attack
        if usable:
            return max(usable, key=self._average_damage)
        return None if attacks else {'name': 'Angriff', 'damage': '1d4', 'range': 1}

    def attack_targets(self, name):
        """Felder gegnerischer Figuren, die die Figur von ihrem Platz aus angreifen kann."""
        actor = self.get_character_or_enemy_by_name(name)
        pos = self.find_object_pos(name)
        if actor is None or pos is None:
            return []
        rng = self.attack_range(actor)
        out = []
        for other in self.all_characters() + list(self.enemies):
            if other is actor or not self.is_opponent(actor, other):
                continue
            if isinstance(other, Character) and other.hit_points <= 0:
                continue
            other_pos = self.find_object_pos(other.name)
            if other_pos is not None and chebyshev(pos, other_pos) <= rng and line_of_sight(self.map_data, pos, other_pos):
                out.append(other_pos)
        return out

    def path_for_move(self, name, to_pos):
        """Weg (Liste von Feldern) für die Bewegungsanimation; leer, wenn unbekannt."""
        start = self.find_object_pos(name)
        if start is None:
            return []
        return find_path(self.map_data, start, to_pos, self.profile_of(name))

    def _opponents_on_map(self, actor):
        out = [(f, self.find_object_pos(f.name)) for f in self.all_figures()
               if f is not actor and self.is_opponent(actor, f) and self.alive(f)
               and not class_features.unreachable(f)  # Blinzeln, Verbannung
               and conditions.stealth_of(f) is None]  # Versteckte kennt die KI nicht
        return [(f, p) for f, p in out if p is not None]

    def _special_event(self, actor, special, target_pos):
        result = self.use_special(actor.name, special, target_pos)
        if not result.get('success'):
            return None
        return {'type': 'special', 'name': actor.name, 'ability': special['name'], 'pos': target_pos,
                'result': result}

    def _hunt_hidden(self, actor, start):
        """Gegner-KI: Sieht sie keinen Gegner, geht sie auf den nächsten Versteckten zu (bleibt ein Feld davor)."""
        budget = self.turn_action_state.get('movement_left', 0)
        targets = [self.find_object_pos(f.name) for f in self.hidden_opponents(actor)]
        if budget <= 0 or not targets:
            return []
        reach = dict(reachable_tiles(self.map_data, start, budget, self.move_profile(actor)))
        reach[start] = 0
        reach = {pos: cost for pos, cost in reach.items() if self.fear_allows(actor, start, pos)}
        best_key, destination = None, start
        for goal in targets:
            field = distance_field(self.map_data, goal, profile=self.move_profile(actor))
            for pos, cost in reach.items():
                if pos in field and pos != goal:
                    key = (field[pos], cost)
                    if best_key is None or key < best_key:
                        best_key, destination = key, pos
        if destination == start:
            return []
        ok, _ = self.move_object(actor.name, destination)
        if not ok:
            return []
        move = getattr(self, 'last_move', None) or {}
        return [{'type': 'move', 'name': actor.name, 'path': move.get('path') or [start, destination]}] + move.get('events', [])

    @settles
    def auto_turn(self):
        """Zug des aktiven Gegners: Furchterregende Präsenz, lohnender Zauber aus dem Werteblock, sonst wie bisher
        Spezialangriff, Bewegung und Angriffe (_auto_turn_core)."""
        info = self.get_current_turn_info()
        actor = self.get_character_or_enemy_by_name(info['name'])
        before = []
        if (isinstance(actor, Enemy) and info['pos'] is not None and self.side_of(actor) is not None
                and self.is_aware(actor) and not self.turn_action_state.get('surprised')
                and self.alive(actor) and conditions.can_act(actor)):
            before = self.frightful_presence(actor)
            spell = self._spell_turn(actor, info['pos'])
            if spell is not None:
                return before + [spell]
        return before + self._auto_turn_core()

    def _spell_turn(self, actor, origin):
        """Zauberkundige Gegner wirken einen Zauber, wenn er mehr bringt als die eigenen Angriffe."""
        if not getattr(actor, 'spellcasting', None) or self.turn_action_state.get('attacks_left', 0) <= 0:
            return None
        if self.silenced(actor) or conditions.has(actor, 'feebleminded'):
            return None
        best = self.best_monster_spell(actor, origin)
        if best is None:
            return None
        reach = self.turn_action_state.get('movement_left', 0) + max(1, self.attack_range(actor))
        near = any(chebyshev(origin, p) <= reach for _f, p in self._opponents_on_map(actor))
        if best[0] <= (self.weapon_value(actor) if near else 0.0):
            return None
        return self.cast_monster_spell(actor, best[1], best[2])

    def _auto_turn_core(self):
        """Spielt den Zug des aktiven Gegners oder NPCs: Spezialangriff, zum nächsten Gegner laufen, angreifen.

        Feinde kämpfen gegen Helden und Verbündete, Verbündete gegen Feinde; neutrale NPCs warten.
        Gibt Ereignisse für die Anzeige zurück: move (name, path), attack (attacker, target, pos, result),
        special (name, ability, pos, result) oder wait (name, reason). Den Zug beendet der Aufrufer.
        """
        info = self.get_current_turn_info()
        name, start = info['name'], info['pos']
        actor = self.get_character_or_enemy_by_name(name)
        if not isinstance(actor, Enemy):
            return []
        if start is None:
            return [{'type': 'wait', 'name': name, 'reason': f'{name} steht nicht auf der Karte.'}]
        if self.side_of(actor) is None:
            return [{'type': 'wait', 'name': name, 'reason': f'{name} ist neutral und hält sich heraus.'}]
        if not self.is_aware(actor):
            return [{'type': 'wait', 'name': name, 'unaware': True,
                     'reason': f'{name} hat die Helden noch nicht bemerkt.'}]
        if self.turn_action_state.get('surprised'):
            return [{'type': 'wait', 'name': name, 'reason': f'{name} ist überrascht und setzt diesen Zug aus.'}]
        if (getattr(actor, 'summon', None) or {}).get('passive'):  # Vertrauter, Phantomross
            return [{'type': 'wait', 'name': name, 'reason': f'{name} hält sich bereit (greift nicht an).'}]
        for key, why in (('banished', 'ist verbannt'), ('enclosed', 'ist in einer Kugel eingeschlossen'),
                         ('polymorphed', 'ist verwandelt und greift nicht an'),
                         ('calmed', 'ist besänftigt und greift nicht an')):
            if conditions.has(actor, key):
                return [{'type': 'wait', 'name': name, 'reason': f'{name} {why}.'}]
        heroes = self._opponents_on_map(actor)
        if getattr(actor, 'faction', None) == ALLY:
            # Verbündete kennen nur die Gegner, die die Gruppe sieht.
            seen = self.party_visible()
            heroes = [(f, p) for f, p in heroes if p in seen]
        events = []
        if not heroes and self.hidden_opponents(actor) and self.turn_action_state.get('attacks_left', 0) > 0:
            events = self._hunt_hidden(actor, start)  # Versteckte: dorthin gehen, wo man sie vermutet
            start = self.find_object_pos(name)
            if start is None or not self.alive(actor) or self.get_current_turn_info()['name'] != name:
                return events
            heroes = self._opponents_on_map(actor)  # unterwegs entdeckt?
            if not heroes:
                found = self.seek_hidden(actor)  # Suchen: die Aktion geht dafür drauf
                text = (f"{name} sucht und findet {', '.join(found)}." if found
                        else f'{name} sucht nach versteckten Gegnern und findet niemanden.')
                return events + [{'type': 'wait', 'name': name, 'reason': text, 'search': True}]
        if not heroes:
            return [{'type': 'wait', 'name': name, 'reason': 'Kein Gegner auf der Karte.'}]
        if self.turn_action_state.get('attacks_left', 0) > 0:
            special, target_pos = self.best_special(actor, start)
            if special is not None:
                event = self._special_event(actor, special, target_pos)
                if event:
                    return [event]
        rng = self.attack_range(actor)
        budget = self.turn_action_state.get('movement_left', 0)
        reach = dict(reachable_tiles(self.map_data, start, budget, self.move_profile(actor)))
        reach[start] = 0
        reach = {pos: cost for pos, cost in reach.items() if self.fear_allows(actor, start, pos)}

        best = None  # (Kosten, TP, Name) eines Gegners, der in diesem Zug erreichbar ist
        for hero, hero_pos in heroes:
            spots = [(cost, pos) for pos, cost in reach.items()
                     if chebyshev(pos, hero_pos) <= rng and line_of_sight(self.map_data, pos, hero_pos)]
            if spots:
                cost, spot = min(spots)
                key = (not self.figure_sees(actor, hero), cost, self._hp(hero), hero.name)  # Sichtbare zuerst
                if best is None or key < best[0]:
                    best = (key, spot)
        if best is not None:
            destination = best[1]
        else:
            # Niemand erreichbar: so nah wie möglich an den nächsten Gegner heran.
            destination, best_key = start, None
            for hero, hero_pos in heroes:
                field = distance_field(self.map_data, hero_pos, profile=self.move_profile(actor))
                for pos, cost in reach.items():
                    if pos in field:
                        key = (field[pos], cost)
                        if best_key is None or key < best_key:
                            best_key, destination = key, pos
        if destination != start:
            ok, _ = self.move_object(name, destination)
            if ok:
                move = getattr(self, 'last_move', None) or {}
                events.append({'type': 'move', 'name': name, 'path': move.get('path') or [start, destination]})
                events += move.get('events', [])
                if any(e['result'].get('combat_result') == 'VICTORY' for e in move.get('events', [])):
                    return events
        here = self.find_object_pos(name)
        if here is None or not self.alive(actor) or self.get_current_turn_info()['name'] != name:
            return events  # unterwegs gefallen (Gelegenheitsangriff oder Falle)
        if here != start and self.turn_action_state.get('attacks_left', 0) > 0:
            special, target_pos = self.best_special(actor, here)
            if special is not None:
                event = self._special_event(actor, special, target_pos)
                if event:
                    return events + [event]
        slot = 0
        while self.turn_action_state.get('attacks_left', 0) > 0 and actor in self.enemies:
            barred = self.turn_action_state.get('sanctuary_failed', ())  # Heiligtum: anderes Ziel suchen
            targets = [(h, p) for h, p in self._opponents_on_map(actor)
                       if h.name not in barred and chebyshev(here, p) <= rng and line_of_sight(self.map_data, here, p)]
            if not targets:
                break
            hero, hero_pos = min(targets, key=lambda t: (chebyshev(here, t[1]), self._hp(t[0]), t[0].name))
            attack = self._choose_enemy_attack(actor, slot, chebyshev(here, hero_pos))
            slot += 1
            if attack is None:
                break
            result = self.handle_attack(name, hero.name, attack_name=attack.get('name') if actor.attacks else None)
            if not result.get('success'):
                if result.get('sanctuary'):
                    events.append({'type': 'wait', 'name': name, 'reason': result['reason']})
                    continue
                break
            result['attack_name'] = attack.get('name')
            events.append({'type': 'attack', 'attacker': name, 'target': hero.name, 'pos': hero_pos,
                           'result': result})
            if result.get('combat_result') == 'VICTORY':
                break
        if not events:
            events.append({'type': 'wait', 'name': name, 'reason': f'{name} findet keinen Weg zu den Gegnern.'})
        return events

    @staticmethod
    def _hp(figure):
        return figure.hit_points if isinstance(figure, Character) else getattr(figure, 'hp', 0)
