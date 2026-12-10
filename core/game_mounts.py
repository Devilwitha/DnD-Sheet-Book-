"""Berittener Kampf (SRD 5.1).

Aufsitzen, Absitzen   Im eigenen Zug, kostet je die halbe eigene Bewegung. Das Reittier muss willig sein, neben dem
                      Reiter stehen und mindestens eine Größenkategorie größer sein.
Gelenkt               Das Reittier verliert seinen Platz in der Initiative und handelt im Zug des Reiters: Es bewegt
                      sich mit seiner eigenen Bewegung (auch in dem Zug, in dem man aufsitzt) und hat als Aktion nur
                      Spurt, Rückzug oder Ausweichen.
Eigenständig          Das Reittier behält seinen Platz in der Initiative, handelt frei und trägt den Reiter in seinem
                      eigenen Zug. Der Reiter bewegt sich in seinem Zug nicht selbst.
Stürze                Wird der Reiter umgeworfen oder das Reittier gegen seinen Willen bewegt: Rettungswurf auf
                      Geschicklichkeit gegen SG 10, sonst fällt der Reiter liegend auf ein Feld daneben. Stürzt das
                      Reittier oder ist es kampfunfähig, springt der Reiter mit seiner Reaktion ab und landet auf den
                      Füßen, sonst fällt er liegend. Bewusstlose Reiter fallen herunter.
Gelegenheitsangriffe  Löst das Gespann einen Gelegenheitsangriff aus, trifft der Angreifer Reiter oder Reittier
                      (das leichter zu treffende Ziel).

Auf der Karte steht der Reiter als 'object' auf dem Feld und das Reittier darunter als 'mount'. Ein Reittier ohne Reiter
ist ein gewöhnliches 'object'. Zustand im GameManager (im Spielstand):
  mounts   {Reiter: {'mount': Name des Reittiers, 'mode': 'gelenkt' oder 'eigenständig'}}
Meldungen für die Karte landen wie Stürze in terrain_events (Typ 'mount').

Mixin für core.game_manager.GameManager (ohne Kivy).
"""
import functools
import random

from core import class_features as cf, combat, conditions, environment, race_traits, terrain
from core.character import Character
from utils.map_actions import chebyshev

SIZES = ('Tiny', 'Small', 'Medium', 'Large', 'Huge', 'Gargantuan')
SIZE_NAMES = {'Tiny': 'winzig', 'Small': 'klein', 'Medium': 'mittelgroß', 'Large': 'groß', 'Huge': 'riesig',
              'Gargantuan': 'gigantisch'}
SMALL_PEOPLE = ('Halbling', 'Gnom')
CONTROLLED, INDEPENDENT = 'gelenkt', 'eigenständig'
MODES = (CONTROLLED, INDEPENDENT)
FALL_DC = 10
STEPS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def settles(method):
    """Nach einer Spielhandlung: Reiter und Reittiere abgleichen (check_mounts), aber nicht mitten in verschachtelten
    Aufrufen (Gelegenheitsangriff während einer Bewegung, Angriff im Zug der Gegner-KI)."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        depth = getattr(self, '_settle_depth', 0)
        self._settle_depth = depth + 1
        try:
            result = method(self, *args, **kwargs)
        finally:
            self._settle_depth = depth
            if depth == 0:
                self.focus_name = None  # gewähltes Ziel im Gespann gilt nur für diese Handlung
        if depth == 0 and getattr(self, 'mounts', None):
            self.check_mounts()
        return result
    return wrapper


def size_of(figure):
    """Größenkategorie (SIZES): Helden sind mittelgroß, Halblinge und Gnome klein, in Tiergestalt so groß wie das Tier."""
    if isinstance(figure, Character):
        beast = cf.beast_data(figure)
        if beast and beast.get('size') in SIZES:
            return beast['size']
        return 'Small' if race_traits.people(figure) in SMALL_PEOPLE else 'Medium'
    size = getattr(figure, 'size', None)
    return size if size in SIZES else 'Medium'


class MountRules:
    # -- Wer reitet wen -------------------------------------------------------------------------------------------
    def ride_of(self, name):
        """{'mount': …, 'mode': …} des Reiters oder None."""
        return (getattr(self, 'mounts', None) or {}).get(name)

    def mount_of(self, name):
        ride = self.ride_of(name)
        return ride['mount'] if ride else None

    def rider_of(self, mount_name):
        return next((rider for rider, ride in (getattr(self, 'mounts', None) or {}).items()
                     if ride.get('mount') == mount_name), None)

    def partner_of(self, name):
        """Der andere Teil des Gespanns (Reittier des Reiters oder Reiter des Reittiers) oder None."""
        return self.mount_of(name) or self.rider_of(name)

    def controlled_mount(self, name):
        """Gelenktes Reittier des Reiters (handelt in seinem Zug) oder None."""
        ride = self.ride_of(name)
        if not ride or ride.get('mode') != CONTROLLED:
            return None
        return self.get_character_or_enemy_by_name(ride['mount'])

    def aloft(self, figure):
        """In der Luft: fliegt selbst oder sitzt auf einem fliegenden Reittier."""
        if figure is None:
            return False
        weather = environment.weather(self.map_data)  # starker Wind hält Flügel am Boden (core/environment.py)
        if terrain.airborne(figure) and not terrain.wind_grounded(figure, weather):
            return True
        mount = self.get_character_or_enemy_by_name(self.mount_of(figure.name)) if self.ride_of(figure.name) else None
        return mount is not None and terrain.airborne(mount) and not terrain.wind_grounded(mount, weather)

    def pick_in_stack(self, figures, fits=None):
        """Eine Figur aus einem Gespann (mehrere auf einem Feld): die ausdrücklich gewählte (focus_name, vom Gerät
        des Spielers oder der Spielleitung), sonst die erste, die passt (``fits``), sonst den Reiter."""
        if not figures:
            return None
        focus = getattr(self, 'focus_name', None)
        chosen = [f for f in figures if f.name == focus]
        if not chosen and fits is not None:
            chosen = [f for f in figures if fits(f)]
        return (chosen or figures)[0]

    def figure_on(self, pos, fits=None):
        """Figur auf dem Feld (bei einem Gespann nach pick_in_stack) oder None."""
        tile = ((self.map_data or {}).get('tiles') or {}).get(tuple(pos)) if pos is not None else None
        if not isinstance(tile, dict):
            return None
        figures = [self.get_character_or_enemy_by_name(n) for n in (tile.get('object'), tile.get('mount')) if n]
        return self.pick_in_stack([f for f in figures if f is not None], fits)

    def _mount_pos(self, mount_name):
        for pos, tile in ((self.map_data or {}).get('tiles') or {}).items():
            if isinstance(tile, dict) and tile.get('mount') == mount_name:
                return pos
        return None

    def rebuild_mounts(self):
        """Gespanne aus der Karte ableiten (geladener Spielstand): Reittiere ohne eigenen Platz in einer laufenden
        Initiative sind gelenkt, die anderen eigenständig."""
        order = {n for _r, n in self.initiative_order or []}
        self.mounts = {}
        for tile in ((self.map_data or {}).get('tiles') or {}).values():
            if isinstance(tile, dict) and tile.get('object') and tile.get('mount'):
                mode = INDEPENDENT if tile['mount'] in order else CONTROLLED
                self.mounts[tile['object']] = {'mount': tile['mount'], 'mode': mode}

    def controlled_mounts_leave_order(self):
        """Nach dem Initiativewurf: Gelenkte Reittiere handeln im Zug ihres Reiters."""
        for ride in (getattr(self, 'mounts', None) or {}).values():
            if ride.get('mode') == CONTROLLED:
                self._leave_order(ride['mount'])

    # -- Aufsitzen ------------------------------------------------------------------------------------------------
    def mount_problem(self, rider, mount, dm_override=False):
        """Warum ``rider`` nicht auf ``mount`` aufsitzen kann, sonst ''."""
        if rider is None or mount is None or mount is rider:
            return 'Bitte ein Reittier neben der Figur antippen.'
        if isinstance(mount, Character):
            return 'Helden lassen sich nicht reiten.'
        if self.ride_of(rider.name):
            return f'{rider.name} sitzt schon auf {self.mount_of(rider.name)}.'
        if self.rider_of(rider.name):
            return f'Auf {rider.name} sitzt gerade {self.rider_of(rider.name)}.'
        if self.rider_of(mount.name):
            return f'Auf {mount.name} sitzt schon {self.rider_of(mount.name)}.'
        if self.ride_of(mount.name):
            return f'{mount.name} reitet selbst.'
        if not self.alive(mount) or not self.alive(rider):
            return 'Nur lebende Figuren können reiten und geritten werden.'
        if self.is_opponent(rider, mount) or (not dm_override and self.side_of(mount) != self.side_of(rider)):
            return f'{mount.name} lässt sich nicht von {rider.name} reiten (nur ein williges Reittier).'
        from core import summons
        if summons.summon_of(mount).get('untouchable'):
            return f'{mount.name} lässt sich nicht reiten.'
        need, have = SIZES.index(size_of(rider)) + 1, SIZES.index(size_of(mount))
        if have < need:
            return (f'{mount.name} ({SIZE_NAMES[size_of(mount)]}) ist zu klein für {rider.name} '
                    f'({SIZE_NAMES[size_of(rider)]}): Das Reittier muss mindestens eine Größe größer sein.')
        if 'prone' in conditions.active_keys(mount) or not conditions.can_act(mount):
            return f'{mount.name} kann gerade niemanden tragen.'
        if self.movement_tiles(mount) <= 0:
            return f'{mount.name} kann sich nicht bewegen.'
        if not dm_override and 'prone' in conditions.active_keys(rider):
            return f'{rider.name} muss erst aufstehen.'
        if cf.unreachable(mount) or cf.unreachable(rider):
            return 'Die Figur ist gerade nicht erreichbar.'
        here, there = self.find_object_pos(rider.name), self.find_object_pos(mount.name)
        if here is None or there is None:
            return 'Reiter und Reittier müssen auf der Karte stehen.'
        if not dm_override and chebyshev(here, there) > 1:
            return f'{mount.name} steht nicht neben {rider.name}.'
        return ''

    def mount_up(self, rider, mount, mode=CONTROLLED, pos=None):
        """Gespann bilden: Der Reiter steht danach auf dem Feld des Reittiers (oder auf ``pos``). Ein gelenktes
        Reittier verlässt die Initiative und handelt im Zug des Reiters."""
        tiles = self.map_data['tiles']
        here, there = self.find_object_pos(rider.name), self.find_object_pos(mount.name)
        pos = there if pos is None else pos
        for spot, name in ((here, rider.name), (there, mount.name)):
            tile = tiles.get(spot) if spot is not None else None
            if isinstance(tile, dict) and tile.get('object') == name:
                tile['object'] = None
        tiles[pos]['object'] = rider.name
        tiles[pos]['mount'] = mount.name
        if mode not in MODES or (mode == CONTROLLED and self.get_current_turn_info()['name'] == mount.name):
            mode = INDEPENDENT  # mitten im eigenen Zug des Reittiers: es behält seinen Platz
        self.mounts = dict(getattr(self, 'mounts', None) or {})
        self.mounts[rider.name] = {'mount': mount.name, 'mode': mode}
        if mode == CONTROLLED:
            self._leave_order(mount.name)
        self._mark_rider(rider, mount.name, mode)
        self._ride_state(rider)
        return mode

    def _mark_rider(self, rider, mount_name, mode):
        """Merker am Reiter: zeigt die Reitaktionen (core/class_features.actions) auch auf dem Gerät des Spielers."""
        extra = {'target': mount_name}
        if mode == INDEPENDENT:
            extra['independent'] = True
        cf.add_effect(rider, 'Beritten', cf.MOUNTED, 100000, **extra)

    def _leave_order(self, name):
        order = self.initiative_order
        index = next((i for i, (_r, n) in enumerate(order) if n == name), -1)
        if index == -1:
            return
        order.pop(index)
        if index < self.current_turn_index:
            self.current_turn_index -= 1

    def _rejoin_order(self, mount_name, rider_name):
        """Abgesessen: Das Reittier handelt wieder selbst, mit der Initiative des Reiters. Sitzt der Reiter gerade am
        Zug ab, kommt es erst in der nächsten Runde dran (direkt vor ihm), sonst direkt nach ihm."""
        order = self.initiative_order
        if not order or any(n == mount_name for _r, n in order):
            return
        index = next((i for i, (_r, n) in enumerate(order) if n == rider_name), None)
        if index is None:
            order.append((order[self.current_turn_index][0] if 0 <= self.current_turn_index < len(order)
                          else 0, mount_name))
            return
        spot = index if index == self.current_turn_index else index + 1
        order.insert(spot, (order[index][0], mount_name))
        if spot <= self.current_turn_index:
            self.current_turn_index += 1

    def _ride_state(self, rider):
        """Zugwerte des Reiters, der gerade am Zug ist: Bewegung des gelenkten Reittiers, eigene Bewegung für das
        Absitzen und das Bewegungsprofil des Reittiers für die Karte der Spieler."""
        if not self.initiative_order or self.get_current_turn_info()['name'] != rider.name:
            return
        state = self.turn_action_state
        ride = self.ride_of(rider.name)
        if ride is None:
            own = state.pop('own_movement', None)
            if own is not None:
                state['movement_left'] = own
            for key in ('riding', 'ride_profile', 'mount_acted'):
                state.pop(key, None)
            return
        mount = self.get_character_or_enemy_by_name(ride['mount'])
        if 'own_movement' not in state:
            state['own_movement'] = state.get('movement_left', 0)
        blocked = bool(state.get('surprised')) or not conditions.can_act(rider)
        state['movement_left'] = (self.ride_movement(mount) if ride['mode'] == CONTROLLED and not blocked
                                  and mount is not None else 0)
        state['riding'] = ride['mount']
        state['ride_profile'] = ' '.join(k for k, v in self.move_profile(mount).items() if v is True)

    def ride_movement(self, mount):
        """Bewegung des gelenkten Reittiers für einen Zug (Felder)."""
        if mount is None or not conditions.can_act(mount):
            return 0
        move = self.movement_tiles(mount) * (2 if cf.hasted(mount) else 1)
        return int(move * conditions.speed_factor(mount))

    # -- Absitzen -------------------------------------------------------------------------------------------------
    def landing_spot(self, here, wanted=None):
        """Freies Feld neben ``here`` zum Absitzen (``wanted``, wenn es passt). Gruben nur, wenn man schon in einer
        steht."""
        from utils.map_templates import tile_blocks
        tiles = (self.map_data or {}).get('tiles') or {}
        if here is None:
            return None
        in_pit = terrain.is_pit(tiles.get(here))
        if wanted is not None:  # freiwillig nicht in eine Grube (wie beim Gehen), außer man steht schon in einer
            wanted = tuple(wanted)
            ok = (chebyshev(wanted, here) == 1 and isinstance(tiles.get(wanted), dict)
                  and not tile_blocks(tiles[wanted]) and (in_pit or not terrain.is_pit(tiles[wanted])))
            return wanted if ok else None
        spots = [(here[0] + dr, here[1] + dc) for dr, dc in STEPS]
        spots = [p for p in spots if isinstance(tiles.get(p), dict) and not tile_blocks(tiles[p])]
        spots.sort(key=lambda p: (terrain.is_pit(tiles[p]) != in_pit, terrain.deep_water(tiles[p]), p))
        return spots[0] if spots else None

    def dismount(self, rider, landing=None, *, prone=False):
        """Reiter steigt ab oder fällt herunter, auf ``landing`` oder ein freies Feld daneben. Liefert das Feld oder
        None (kein Platz: er bleibt im Sattel)."""
        ride = self.ride_of(rider.name)
        here = self.find_object_pos(rider.name)
        if ride is None or here is None:
            return None
        spot = self.landing_spot(here, landing)
        if spot is None:
            return None
        tiles = self.map_data['tiles']
        tiles[here]['object'] = ride['mount']
        tiles[here].pop('mount', None)
        tiles[spot]['object'] = rider.name
        self._end_ride(rider.name)
        if prone:
            conditions.add(rider, 'prone')
        return spot

    def _end_ride(self, rider_name):
        ride = (getattr(self, 'mounts', None) or {}).pop(rider_name, None)
        if ride is None:
            return
        rider = self.get_character_or_enemy_by_name(rider_name)
        if ride.get('mode') == CONTROLLED and self.get_character_or_enemy_by_name(ride['mount']) is not None:
            self._rejoin_order(ride['mount'], rider_name)
        if rider is not None:
            cf.remove_effect(rider, cf.MOUNTED)
            self._ride_state(rider)

    def release_figure(self, name):
        """Bevor eine Figur aus dem Kampf verschwindet (besiegt, entfernt, Beschwörung endet): Ihr Reittier bleibt
        allein stehen, ihr Reiter stürzt herab."""
        tiles = (self.map_data or {}).get('tiles') or {}
        ride = self.ride_of(name)
        if ride is not None:
            pos = self.find_object_pos(name)
            if pos is not None and tiles[pos].get('mount') == ride['mount']:
                tiles[pos]['object'] = ride['mount']
                tiles[pos].pop('mount', None)
            self._end_ride(name)
        rider_name = self.rider_of(name)
        if rider_name is not None:
            pos = self._mount_pos(name)
            if pos is not None:
                tiles[pos].pop('mount', None)
            self.mounts.pop(rider_name, None)
            rider = self.get_character_or_enemy_by_name(rider_name)
            if rider is not None:
                cf.remove_effect(rider, cf.MOUNTED)
                self._ride_state(rider)
                self._thrown(rider, name, pos)

    def _thrown(self, rider, mount_name, pos, rng=random):
        """Das Reittier stürzt oder fällt aus: mit der Reaktion abspringen, sonst liegend am Boden."""
        if self._can_react(rider):
            self.use_reaction(rider)
            text = f'{rider.name} springt von {mount_name} ab und landet auf den Füßen (Reaktion).'
            prone = False
        else:
            conditions.add(rider, 'prone')
            text = f'{rider.name} stürzt mit {mount_name} zu Boden und liegt.'
            prone = True
        self._mount_event(rider, pos, text, prone)
        return prone

    def _can_react(self, figure):
        return (self.alive(figure) and conditions.can_act(figure) and not self.reaction_used(figure)
                and not (isinstance(figure, Character) and figure.hit_points <= 0))

    def _mount_event(self, rider, pos, text, prone=False):
        self.logger(text)
        self.terrain_events = list(getattr(self, 'terrain_events', None) or [])[-11:] + [
            {'type': 'mount', 'name': rider.name, 'pos': pos, 'text': text, 'prone': prone}]

    # -- Abgleich nach jeder Handlung -----------------------------------------------------------------------------
    def check_mounts(self, rng=random):
        """Reiter und Reittiere abgleichen: Wer getrennt wurde (Teleport, Wegstoßen, von der Spielleitung versetzt),
        ist abgesessen. Bewusstlose Reiter fallen herunter, umgeworfene Reiter würfeln den Rettungswurf, stürzende
        Reittiere werfen ihren Reiter ab."""
        mounts = getattr(self, 'mounts', None) or {}
        tiles = (self.map_data or {}).get('tiles') or {}
        before = dict(mounts)
        for rider_name in list(mounts):
            ride = mounts.get(rider_name)
            if ride is None:
                continue
            rider = self.get_character_or_enemy_by_name(rider_name)
            mount = self.get_character_or_enemy_by_name(ride['mount'])
            here = self.find_object_pos(rider_name) if rider is not None else None
            there = self._mount_pos(ride['mount'])
            if rider is None or mount is None or here is None or here != there:
                if there is not None:
                    tile = tiles[there]
                    tile.pop('mount', None)
                    if mount is not None and not tile.get('object'):
                        tile['object'] = mount.name
                    elif mount is not None:  # das Feld ist besetzt: das Reittier weicht auf ein Feld daneben aus
                        spot = self.landing_spot(there)
                        if spot is not None:
                            tiles[spot]['object'] = mount.name
                if mount is None and rider is not None:
                    mounts.pop(rider_name, None)
                    cf.remove_effect(rider, cf.MOUNTED)
                    self._ride_state(rider)
                else:
                    self._end_ride(rider_name)
                    if rider is not None and here is not None:
                        self.logger(f'{rider_name} sitzt nicht mehr auf {ride["mount"]}.')
                continue
            keys, steed = conditions.active_keys(rider), conditions.active_keys(mount)
            if 'unconscious' in keys:
                if self.dismount(rider, prone=True):
                    self._mount_event(rider, here, f'{rider_name} fällt bewusstlos von {mount.name}.', True)
            elif 'prone' in steed or not conditions.can_act(mount):
                if self._can_react(rider):
                    if self.dismount(rider):
                        self.use_reaction(rider)
                        self._mount_event(rider, here, f'{mount.name} stürzt: {rider_name} springt mit der '
                                                       f'Reaktion ab und landet auf den Füßen.')
                elif self.dismount(rider, prone=True):
                    self._mount_event(rider, here, f'{mount.name} stürzt: {rider_name} fällt herunter und liegt.',
                                      True)
            elif 'prone' in keys:
                self.keep_saddle(rider, mount, 'umgeworfen', rng)
            if self.ride_of(rider_name):
                if cf.effect(rider, cf.MOUNTED) is None or cf.effect(rider, cf.MOUNTED).get('target') != mount.name:
                    self._mark_rider(rider, mount.name, ride.get('mode'))
        for figure in self.all_figures():  # alte Merker ohne Gespann (Spielstand, Rast)
            if cf.effect(figure, cf.MOUNTED) is not None and not self.ride_of(figure.name):
                cf.remove_effect(figure, cf.MOUNTED)
        if mounts != before:
            self.after_terrain_move(rng)  # abgesessen ins tiefe Wasser, Reittier in der Grube

    def keep_saddle(self, rider, mount, why, rng=random):
        """Rettungswurf auf Geschicklichkeit gegen SG 10, sonst fällt der Reiter liegend vom Reittier. Liefert True,
        wenn er oben bleibt."""
        save = combat.roll_save(rider, 'Geschicklichkeit', FALL_DC, rng,
                                bonus=self.save_modifiers(rider, 'Geschicklichkeit'))
        here = self.find_object_pos(rider.name)
        roll = f"Rettungswurf {save['total']} gegen SG {FALL_DC}"
        if save['success'] or self.landing_spot(here) is None:
            conditions.remove(rider, 'prone')
            self._mount_event(rider, here, f'{rider.name} hält sich auf {mount.name} ({why}, {roll}).')
            self.terrain_events[-1]['kept'] = True
            return True
        self.dismount(rider, prone=True)
        self._mount_event(rider, here, f'{rider.name} fällt von {mount.name} ({why}, {roll}) und liegt.', True)
        return False

    def jostled(self, mount_name, rng=random):
        """Das Reittier wurde gegen seinen Willen bewegt (Wegstoßen): Rettungswurf des Reiters."""
        rider = self.get_character_or_enemy_by_name(self.rider_of(mount_name))
        mount = self.get_character_or_enemy_by_name(mount_name)
        if rider is not None and mount is not None:
            self.keep_saddle(rider, mount, f'{mount_name} wird weggestoßen', rng)

    # -- Karte ----------------------------------------------------------------------------------------------------
    def carry(self, src, dst):
        """Figur samt Reiter oder Reittier von ``src`` nach ``dst`` setzen."""
        tiles = self.map_data['tiles']
        tiles[dst]['object'] = tiles[src].get('object')
        tiles[src]['object'] = None
        mount = tiles[src].pop('mount', None)
        if mount:
            tiles[dst]['mount'] = mount

    def stack_target(self, attacker, name):
        """Gelegenheitsangriff auf ein Gespann: das leichter zu treffende Ziel (Reiter oder Reittier)."""
        partner = self.get_character_or_enemy_by_name(self.partner_of(name))
        figure = self.get_character_or_enemy_by_name(name)
        if partner is None or figure is None or not self.is_opponent(attacker, partner):
            return name
        if not self.is_opponent(attacker, figure):
            return partner.name
        return partner.name if combat.armor_class(partner) < combat.armor_class(figure) else name

    # -- Zug -------------------------------------------------------------------------------------------------------
    def start_ride_turn(self, actor):
        """Zu Beginn des Zugs eines Reiters: Bewegung des gelenkten Reittiers, dessen Zugbeginn läuft mit."""
        if actor is None or not self.ride_of(actor.name):
            return
        mount = self.controlled_mount(actor.name)
        self.turn_action_state.pop('own_movement', None)
        self._ride_state(actor)
        if mount is not None:
            self.start_of_turn_features(mount)
            self.start_of_turn_effects(mount)

    def end_ride_turn(self, actor):
        """Am Zugende des Reiters laufen auch die Zustände seines gelenkten Reittiers ab."""
        mount = self.controlled_mount(actor.name) if actor is not None else None
        if mount is not None:
            self.end_of_turn_effects(mount)

    # -- Reitaktionen der Helden (core/class_features.actions) ---------------------------------------------------
    def _half_speed(self, actor):
        return max(1, self.movement_tiles(actor) // 2)

    def _feature_mount(self, actor, entry, option, pos, dm_override, rng):
        tiles = (self.map_data or {}).get('tiles') or {}
        name = (tiles.get(pos) or {}).get('object') if pos is not None else None
        mount = self.get_character_or_enemy_by_name(name) if name else None
        problem = self.mount_problem(actor, mount, dm_override)
        if problem:
            return self._fail(problem)
        ruled, state, half = self._ruled(dm_override), self.turn_action_state, self._half_speed(actor)
        if ruled and conditions.speed_factor(actor) == 0:
            return self._fail(f'{actor.name} kann sich nicht bewegen.')
        if ruled and state.get('movement_left', 0) < half:
            return self._fail(f'Aufsitzen kostet die halbe Bewegung ({half} Felder).')
        own = state.get('movement_left', 0) - half
        mode = self.mount_up(actor, mount, INDEPENDENT if option == 1 else CONTROLLED)
        if ruled:
            state['own_movement'] = own
        how = ('es handelt in deinem Zug' if mode == CONTROLLED else 'es handelt in seinem eigenen Zug')
        return {'success': True, 'text': f'{actor.name} sitzt auf {mount.name} auf ({mode}: {how}).',
                'target': self.find_object_pos(actor.name)}

    def _feature_dismount(self, actor, entry, option, pos, dm_override, rng):
        ride = self.ride_of(actor.name)
        if ride is None:
            return self._fail(f'{actor.name} sitzt auf keinem Reittier.')
        ruled, state, half = self._ruled(dm_override), self.turn_action_state, self._half_speed(actor)
        own = state.get('own_movement', 0)
        if ruled and own < half:
            return self._fail(f'Absitzen kostet die halbe Bewegung ({half} Felder). So viel eigene Bewegung ist in '
                              'diesem Zug nicht mehr übrig.')
        spot = self.dismount(actor, pos)
        if spot is None:
            return self._fail('Bitte ein freies Feld neben dem Reittier antippen.' if pos is not None
                              else 'Neben dem Reittier ist kein Feld frei.')
        if ruled:
            state['movement_left'] = max(0, own - half)
        self.after_terrain_move(rng)
        return {'success': True, 'text': f"{actor.name} sitzt von {ride['mount']} ab.", 'target': spot}

    def _mount_ready(self, actor, dm_override):
        """Gelenktes Reittier, das in diesem Zug noch handeln darf, oder ein Fehlertext."""
        mount = self.controlled_mount(actor.name)
        if mount is None:
            return None, 'Das geht nur mit einem gelenkten Reittier.'
        if self._ruled(dm_override) and self.turn_action_state.get('mount_acted'):
            return None, f'{mount.name} hat in diesem Zug schon gehandelt (Spurt, Rückzug oder Ausweichen).'
        if not conditions.can_act(mount):
            return None, f'{mount.name} kann nicht handeln.'
        if self._ruled(dm_override):
            self.turn_action_state['mount_acted'] = True
        return mount, ''

    def _feature_mount_dash(self, actor, entry, option, pos, dm_override, rng):
        mount, problem = self._mount_ready(actor, dm_override)
        if mount is None:
            return self._fail(problem)
        gained = self.ride_movement(mount)
        if self._ruled(dm_override):
            self.turn_action_state['movement_left'] = self.turn_action_state.get('movement_left', 0) + gained
        return {'success': True, 'text': f'{mount.name}: Spurt (+{gained} Felder Bewegung).'}

    def _feature_mount_disengage(self, actor, entry, option, pos, dm_override, rng):
        mount, problem = self._mount_ready(actor, dm_override)
        if mount is None:
            return self._fail(problem)
        if self._ruled(dm_override):
            self.turn_action_state['disengaged'] = True
        return {'success': True, 'text': f'{mount.name}: Rückzug – das Gespann löst in diesem Zug keine '
                                         'Gelegenheitsangriffe aus.'}

    def _feature_mount_dodge(self, actor, entry, option, pos, dm_override, rng):
        mount, problem = self._mount_ready(actor, dm_override)
        if mount is None:
            return self._fail(problem)
        cf.add_effect(mount, 'Ausweichen', cf.DODGE, 2)
        return {'success': True, 'text': f'{mount.name} weicht aus: Angriffe gegen {mount.name} haben Nachteil.'}
