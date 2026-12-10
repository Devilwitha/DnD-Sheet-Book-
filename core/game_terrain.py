"""Gelände im Spiel (SRD 5.1): Wegkosten je Figur, Stürze in Gruben und Abgründe mit Federfall und Langsamem Fall,
Luft anhalten und Ersticken unter Wasser, Unterwasserkampf. Die Regeldaten stehen in core/terrain.py.

Zustand im GameManager (im Spielstand):
  fallen   Namen der Figuren, die schon unten in ihrer Grube liegen (stürzen dort nicht noch einmal)
  breath   {Name: Runden unter Wasser} für alle, die gerade die Luft anhalten
Ereignisse für die Karte (Sturz, Ersticken) sammelt terrain_events; ui/dm_main_screen.py zeigt sie an.
"""
import random

from core import class_features as cf, combat, conditions, terrain
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev

FEATHER_FALL = 'Federfall'
FEATHER_RANGE = 12  # 18 m
SLOW_FALL_LEVEL = 4  # Mönch: Langsamer Fall


class TerrainRules:
    # -- Wege -----------------------------------------------------------------------------------------------------
    def move_profile(self, figure):
        """Bewegungsprofil der Figur (core/terrain.profile_for) mit den Geisterwächtern ihrer Gegner."""
        if figure is None:
            return {}
        steed = self.get_character_or_enemy_by_name(self.mount_of(figure.name)) if self.ride_of(figure.name) else None
        if steed is not None:  # beritten: Wege des Reittiers (Fliegen, Schwimmen …), core/game_mounts.py
            figure = steed
        from core import zones
        hindered = set()
        for zone in zones.map_zones(self.map_data):
            if zone.get('spell') in terrain.HINDER_ZONES:
                caster = self.get_character_or_enemy_by_name(zone.get('by'))
                if caster is not None and caster is not figure and self.is_opponent(caster, figure):
                    hindered.add(caster.name)
        return terrain.profile_for(figure, hindered)

    def profile_of(self, name):
        return self.move_profile(self.get_character_or_enemy_by_name(name))

    def _tile_of(self, figure):
        pos = self.find_object_pos(figure.name) if figure is not None else None
        return ((self.map_data or {}).get('tiles') or {}).get(pos) if pos is not None else None

    def underwater(self, figure):
        """Im tiefen Wasser untergetaucht? (nicht, wer darüber fliegt oder mit Wasserwandeln darauf geht)"""
        return (figure is not None and terrain.deep_water(self._tile_of(figure)) and not self.aloft(figure)
                and not terrain.water_walking(figure))

    def refresh_terrain(self):
        """Nach Bewegungen: wer untergetaucht ist (Resistenz gegen Feuer, core/combat.defenses), wer wieder Luft hat."""
        breath = dict(getattr(self, 'breath', None) or {})
        for figure in self.all_figures():
            wet = self.underwater(figure)
            figure.submerged = wet
            if not wet and breath.pop(figure.name, None) is not None and self._tile_of(figure) is not None:
                self.logger(f'{figure.name} taucht auf und atmet wieder.')
        self.breath = breath

    # -- Unterwasserkampf -----------------------------------------------------------------------------------------
    def terrain_modes(self, attacker, target, info, distance, adv, dis):
        """Unterwasserkampf: Nahkampf mit Nachteil ohne Schwimmbewegung (außer Dolch, Wurfspeer, Kurzschwert, Speer,
        Dreizack), Fernkampf mit Nachteil (außer Armbrüsten, Netz und Wurfwaffen wie Wurfspeer oder Wurfpfeil)."""
        if not self.underwater(attacker):
            return
        ranged = bool(info.get('ranged')) or (distance or 1) > 1
        if ranged:
            if not terrain.underwater_weapon(info, True):
                dis.append('unter Wasser')
        elif not (terrain.swims(attacker) or terrain.free_spell(attacker) or terrain.underwater_weapon(info, False)):
            dis.append('unter Wasser')

    # -- Stürze ---------------------------------------------------------------------------------------------------
    def fall(self, figure, meters, rng=random, cause=''):
        """Sturz um ``meters``: 1W6 Wucht je 3 m (höchstens 20W6), danach liegend. Ring des Federfalls, Federfall
        (Reaktion eines Helden in 18 m, der den Fallenden sieht) und Langsamer Fall (Mönch ab Stufe 4, Reaktion)
        fangen ihn ab oder mildern ihn. Liefert ein Ereignis {'type': 'fall', …}."""
        from core import items
        meters = max(0, int(meters))
        dice = terrain.fall_dice(meters)
        where = f' {cause}' if cause else ''
        event = {'type': 'fall', 'name': figure.name, 'pos': self.find_object_pos(figure.name), 'meters': meters,
                 'damage': 0, 'defeated': False}
        caster = None
        if dice <= 0:
            text = f'{figure.name} springt {meters} m{where} hinunter und landet sicher.'
        elif isinstance(figure, Character) and items.has_flag(figure, 'feather_fall'):
            text = f'{figure.name} sinkt mit dem Ring des Federfalls sanft {meters} m{where} hinab.'
        else:
            caster = self._feather_caster(figure, dice)
            text = (f'{caster.name} wirkt Federfall (Reaktion): {figure.name} sinkt sanft {meters} m{where} hinab.'
                    if caster else '')
        if not text:
            amount = max(0, combat.roll(f'{dice}d6', rng))
            notes = []
            cut = self._slow_fall(figure)
            if cut:
                notes.append(f'Langsamer Fall −{min(cut, amount)}')
                amount = max(0, amount - cut)
            amount, note = combat.adjust_damage(figure, amount, 'Wucht', False)
            if note:
                notes.append(note)
            dealt = combat.apply_damage(figure, amount)
            hurt = dealt['damage'] + dealt['absorbed']
            if dealt['absorbed']:
                notes.append(f"{dealt['absorbed']} von temporären TP")
            event['damage'] = hurt
            detail = f" ({', '.join(notes)})" if notes else ''
            if amount > 0:
                conditions.add(figure, 'prone')
                text = f'{figure.name} stürzt {meters} m{where}: {hurt} Wuchtschaden{detail}, liegt am Boden.'
            else:
                text = f'{figure.name} stürzt {meters} m{where}, bleibt aber unverletzt{detail}.'
            if hurt:
                self.after_damage(figure, hurt, rng)
            self._after_hurt(figure, event)
        if caster is not None:
            event['caster'] = caster.name
        event['text'] = text
        event['hp'] = combat.hp_of(figure)
        self.logger(text)
        self.terrain_events = list(getattr(self, 'terrain_events', None) or [])[-7:] + [event]
        return event

    def _after_hurt(self, figure, event):
        """Gegner auf 0 TP sind besiegt; ein Held auf 0 TP verliert den Rest seines Zugs."""
        if isinstance(figure, Enemy) and figure.hp <= 0:
            self.on_kill(None, figure)
            event['defeated'] = True
            event['combat_result'] = self.handle_character_death(figure.name)
            if event['combat_result']:
                self.end_turn_outcome = event['combat_result']
        elif isinstance(figure, Character) and figure.hit_points <= 0:
            if self.get_current_turn_info()['name'] == figure.name:
                self.turn_action_state.update(movement_left=0, attacks_left=0, bonus_attacks=0)

    def _feather_caster(self, figure, dice):
        """Wer wirkt Federfall für den Fallenden? Nur bei Stürzen ab 6 m oder wenn der Sturz gefährlich wird."""
        from core import spells
        if dice < 2 and dice * 3.5 < combat.hp_of(figure):
            return None
        origin = self.find_object_pos(figure.name)
        if origin is None:
            return None
        for other in sorted(self.all_characters(), key=lambda f: (f is not figure, f.name)):
            if other.hit_points <= 0 or cf.wild_shape(other) or FEATHER_FALL not in spells.known(other):
                continue
            if other is not figure and self.is_opponent(other, figure):
                continue
            here = self.find_object_pos(other.name)
            if here is None or chebyshev(here, origin) > FEATHER_RANGE:
                continue
            if self.reaction_used(other) or not conditions.can_act(other) or self.silenced(other):
                continue
            if other is not figure and not self.figure_sees(other, figure):
                continue
            levels = spells.free_slot_levels(other, FEATHER_FALL)
            if not levels:
                continue
            spells.pay(other, FEATHER_FALL, min(levels))
            self.use_reaction(other)
            return other
        return None

    def _slow_fall(self, figure):
        """Langsamer Fall: Ein Mönch ab Stufe 4 verringert den Sturzschaden per Reaktion um 5 × Mönchsstufe."""
        if not isinstance(figure, Character) or figure.hit_points <= 0:
            return 0
        level = cf.level_in(figure, cf.MONK)
        if level < SLOW_FALL_LEVEL or self.reaction_used(figure) or not conditions.can_act(figure):
            return 0
        self.use_reaction(figure)
        return 5 * level

    def check_falls(self, rng=random):
        """Wer ohne zu fliegen über einer Grube oder einem Abgrund ist, stürzt hinein (einmal, bis er sie verlässt).
        Liefert die Sturzereignisse."""
        tiles = (self.map_data or {}).get('tiles') or {}
        before = set(getattr(self, 'fallen', None) or ())
        fallen, new = set(), []
        for pos, tile in list(tiles.items()):
            depth = terrain.pit_depth(tile)
            if not depth:
                continue
            for name in (tile.get('mount'), tile.get('object')):  # Reittier zuerst, dann sein Reiter
                figure = self.get_character_or_enemy_by_name(name) if name else None
                if figure is None or self.aloft(figure):
                    continue
                fallen.add(name)
                if name not in before:
                    new.append((figure, depth))
        self.fallen = sorted(fallen)  # vor dem Sturz merken: ein Sieg oder Zugwechsel prüft erneut
        events = []
        for figure, depth in new:
            if self.get_character_or_enemy_by_name(figure.name) is None:
                continue
            cause = 'in den Abgrund' if depth > terrain.PITS['grube'] else 'in die Grube'
            events.append(self.fall(figure, depth, rng, cause))
        return events

    def settle_in_pit(self, name):
        """Die Spielleitung stellt eine Figur in eine Grube: Sie liegt schon unten und stürzt nicht."""
        tile = self._tile_of(self.get_character_or_enemy_by_name(name))
        fallen = set(getattr(self, 'fallen', None) or ())
        if terrain.is_pit(tile):
            fallen.add(name)
        else:
            fallen.discard(name)
        self.fallen = sorted(fallen)

    def after_terrain_move(self, rng=random):
        """Nach jeder Bewegung (auch Wegstoßen): Stürze und Untertauchen neu prüfen."""
        events = self.check_falls(rng)
        self.refresh_terrain()
        return events

    # -- Luft anhalten --------------------------------------------------------------------------------------------
    def breath_turn(self, actor):
        """Zu Beginn des Zugs unter Wasser: Luft anhalten (1 + KON Minuten, mindestens 30 Sekunden), danach noch
        KON Runden (mindestens eine), dann fällt die Figur auf 0 TP. Liefert Protokollzeilen."""
        breath = dict(getattr(self, 'breath', None) or {})
        lines = []
        if actor is None or not self.alive(actor) or not self.underwater(actor) or terrain.breathes_water(actor):
            breath.pop(getattr(actor, 'name', None), None)
            self.breath = breath
            return lines
        used = breath.get(actor.name, 0) + 1
        breath[actor.name] = used
        self.breath = breath
        con = self._con_mod(actor)
        hold, choke = terrain.breath_rounds(con), terrain.choke_rounds(con)
        if used <= hold:
            left = hold - used + 1
            if used == 1 or left <= 3:
                lines.append(f'{actor.name} hält unter Wasser die Luft an (noch {left} Runde{"n" if left != 1 else ""}).')
        elif used <= hold + choke:
            left = hold + choke - used + 1
            lines.append(f'{actor.name} geht unter Wasser die Luft aus! Noch {left} Runde{"n" if left != 1 else ""}, '
                         'dann verliert die Figur das Bewusstsein.')
        elif combat.hp_of(actor) > 0:
            event = {'type': 'drown', 'name': actor.name, 'pos': self.find_object_pos(actor.name), 'damage': 0,
                     'defeated': False}
            if isinstance(actor, Character):
                event['damage'] = actor.hit_points
                actor.hit_points = 0
            else:
                event['damage'] = actor.hp
                actor.hp = 0
            text = f'{actor.name} erstickt unter Wasser und fällt auf 0 TP.'
            event['text'], event['hp'] = text, 0
            self._after_hurt(actor, event)
            self.terrain_events = list(getattr(self, 'terrain_events', None) or [])[-7:] + [event]
            lines.append(text)
        if lines and 'erstickt' not in lines[-1]:  # Warnung auch im Verlauf der Spielleitung
            self.terrain_events = list(getattr(self, 'terrain_events', None) or [])[-7:] + [
                {'type': 'breath', 'name': actor.name, 'pos': self.find_object_pos(actor.name), 'damage': 0,
                 'text': lines[-1]}]
        for line in lines:
            self.logger(line)
        return lines

    @staticmethod
    def _con_mod(figure):
        if isinstance(figure, Character):
            return (int((getattr(figure, 'abilities', None) or {}).get('Konstitution', 10)) - 10) // 2
        try:
            return int((getattr(figure, 'saves', None) or {}).get('Konstitution', 0))
        except (TypeError, ValueError):
            return 0
