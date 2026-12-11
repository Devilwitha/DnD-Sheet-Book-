"""Gelände im Spiel (SRD 5.1): Wegkosten je Figur, Stürze in Gruben und Abgründe mit Federfall und Langsamem Fall,
Luft anhalten und Ersticken unter Wasser, Unterwasserkampf. Die Regeldaten stehen in core/terrain.py.

Umwelt (core/environment.py): Wetter der Karte (starker Wind, starker Regen), glattes Eis, dünnes Eis, eiskaltes Wasser.

Zustand im GameManager (im Spielstand):
  fallen       Namen der Figuren, die schon unten in ihrer Grube liegen (stürzen dort nicht noch einmal)
  breath       {Name: Runden unter Wasser} für alle, die gerade die Luft anhalten
  chill        {Name: Runden im eiskalten Wasser}
  ice_limits   {'Zeile,Spalte' des 3-m-Abschnitts: Tragkraft in kg} des dünnen Eises, einmal gewürfelt
Ereignisse für die Karte (Sturz, Ersticken) sammelt terrain_events; ui/dm_main_screen.py zeigt sie an.
"""
import random

from core import class_features as cf, combat, conditions, environment, race_traits, terrain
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
        through = self.pass_tiles(figure)  # Überrennen, Durchschlüpfen (core/game_options.py)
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
        out = terrain.profile_for(figure, hindered, environment.weather(self.map_data))
        if through:
            out['through'] = through
        return out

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
        Dreizack), Fernkampf mit Nachteil (außer Armbrüsten, Netz und Wurfwaffen wie Wurfspeer oder Wurfpfeil).
        Starker Wind: Fernkampfangriffe mit Waffen haben Nachteil."""
        if environment.windy(self.map_data) and (distance or 1) > 1:
            try:
                reach = int(info.get('range', 1))
            except (TypeError, ValueError):
                reach = 1
            if info.get('ranged') or reach > 2:
                dis.append('starker Wind')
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
        """Nach jeder Bewegung (auch Wegstoßen): dünnes Eis, Stürze und Untertauchen neu prüfen."""
        events = self.check_thin_ice(rng)
        events += self.check_falls(rng)
        self.refresh_terrain()
        return events

    def _terrain_event(self, event):
        self.terrain_events = list(getattr(self, 'terrain_events', None) or [])[-7:] + [event]

    # -- Eis ------------------------------------------------------------------------------------------------------
    def ice_step(self, mover, pos, rng=random):
        """Glattes Eis betreten, zum ersten Mal in diesem Zug: Geschicklichkeit (Akrobatik) gegen SG 10, sonst liegt
        die Figur am Boden (beritten: das Reittier). Liefert True, wenn sie ausrutscht; das beendet die Bewegung."""
        tile = ((self.map_data or {}).get('tiles') or {}).get(tuple(pos))
        if mover is None or terrain.style(tile) != environment.ICE:
            return False
        steed = self.get_character_or_enemy_by_name(self.mount_of(mover.name)) if self.ride_of(mover.name) else None
        walker = steed or mover
        keys = conditions.active_keys(walker)
        if self.aloft(walker) or terrain.winter_walk(walker) or 'prone' in keys or not self.alive(walker):
            return False
        state = self.turn_action_state if isinstance(self.turn_action_state, dict) else {}
        done = [name for name in state.get('iced') or [] if isinstance(name, str)]
        if walker.name in done:
            return False
        state['iced'] = done + [walker.name]
        bonus = self._check_bonus(walker, ('Akrobatik',))
        worse = conditions.exhaustion(walker) > 0 or 'poisoned' in keys
        die, _again = race_traits.d20(walker, rng, conditions.DISADVANTAGE if worse else conditions.NORMAL)
        total = die + bonus
        roll = f'Akrobatik {die} {bonus:+d} = {total} gegen SG {environment.SLIP_DC}'
        if total >= environment.SLIP_DC:
            self.logger(f'{walker.name} hält auf dem glatten Eis das Gleichgewicht ({roll}).')
            return False
        conditions.add(walker, 'prone')
        text = f'{walker.name} rutscht auf dem glatten Eis aus und liegt am Boden ({roll}).'
        self.logger(text)
        self._terrain_event({'type': 'slip', 'name': walker.name, 'pos': tuple(pos), 'damage': 0, 'defeated': False,
                             'text': text, 'hp': combat.hp_of(walker)})
        return True

    def weight_of(self, figure):
        """Gewicht in kg für das dünne Eis: Helden mit Gepäck, sonst nach Größe."""
        from core import items
        from core.game_mounts import size_of
        hero = isinstance(figure, Character) and not cf.beast_data(figure)
        return environment.body_kg(size_of(figure), hero, items.carried_weight(figure) if hero else 0)

    def check_thin_ice(self, rng=random):
        """Wiegen die Figuren auf einem 3-m-Abschnitt dünnen Eises mehr, als er trägt (3W10 × 5 kg, einmal gewürfelt),
        bricht er: Alle darauf fallen ins eiskalte Wasser. Liefert Ereignisse {'type': 'ice', …}."""
        tiles = (self.map_data or {}).get('tiles') or {}
        spots, load, crowd = {}, {}, {}
        for pos, tile in tiles.items():
            if not terrain.thin_ice(tile):
                continue
            block = environment.ice_block(pos)
            spots.setdefault(block, []).append(pos)
            for name in (tile.get('mount'), tile.get('object')):  # Reittier und Reiter wiegen zusammen
                figure = self.get_character_or_enemy_by_name(name) if name else None
                if figure is None or self.aloft(figure):
                    continue
                load[block] = load.get(block, 0) + self.weight_of(figure)
                crowd.setdefault(block, []).append((figure.name, pos))
        limits = {key: value for key, value in (getattr(self, 'ice_limits', None) or {}).items()
                  if isinstance(key, str) and type(value) is int}
        events = []
        for block in sorted(load):
            key = f'{block[0]},{block[1]}'
            if key not in limits:
                limits[key] = environment.ice_tolerance(rng)
            if load[block] <= limits[key]:
                continue
            for pos in spots[block]:
                tiles[pos]['style'] = environment.FRIGID
            names = [name for name, _pos in crowd[block]]
            who = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' und ' + names[-1]
            text = (f'Das dünne Eis bricht unter {who} ({round(load[block])} kg, es trug {limits.pop(key)} kg): '
                    f"{'fällt' if len(names) == 1 else 'fallen'} ins eiskalte Wasser.")
            self.logger(text)
            event = {'type': 'ice', 'name': names[0], 'pos': crowd[block][0][1], 'damage': 0, 'defeated': False,
                     'text': text, 'names': names}
            self._terrain_event(event)
            events.append(event)
        self.ice_limits = limits
        return events

    def chill_turn(self, actor, rng=random):
        """Zu Beginn des Zugs im eiskalten Wasser: Nach so vielen Minuten, wie der Konstitutionswert beträgt, jede
        weitere Minute Konstitution gegen SG 10, sonst eine Stufe Erschöpfung (Resistenz gegen Kälte schützt).
        Liefert Protokollzeilen."""
        chill = {key: value for key, value in (getattr(self, 'chill', None) or {}).items()
                 if isinstance(key, str) and type(value) is int}
        name = getattr(actor, 'name', None)
        immersed = (actor is not None and self.alive(actor) and self.underwater(actor)
                    and terrain.style(self._tile_of(actor)) == environment.FRIGID)
        if not immersed:
            chill.pop(name, None)
            self.chill = chill
            return []
        used = chill.get(name, 0) + 1
        chill[name] = used
        self.chill = chill
        score = self._con_score(actor)
        lines = []
        if used == 1:
            minutes = environment.chill_rounds(score) // environment.ROUNDS_PER_MINUTE
            lines.append(f'{name} ist im eiskalten Wasser: Nach {minutes} Minuten droht jede weitere Minute '
                         'Erschöpfung.')
        elif environment.chill_due(used, score):
            resist, immune, _vulnerable = combat.defenses(actor)
            if 'Kälte' in resist or 'Kälte' in immune:
                lines.append(f'{name} trotzt dem eiskalten Wasser (Schutz vor Kälte).')
            else:
                save = combat.roll_save(actor, 'Konstitution', environment.CHILL_DC, rng)
                if save['success']:
                    lines.append(f"{name} übersteht eine weitere Minute im eiskalten Wasser (Rettungswurf "
                                 f"{save['total']} gegen SG {environment.CHILL_DC}).")
                else:
                    level = min(6, conditions.exhaustion(actor) + 1)
                    conditions.set_exhaustion(actor, level)
                    text = (f"{name} kühlt im eiskalten Wasser aus: Erschöpfung {level} (Rettungswurf {save['total']} "
                            f'gegen SG {environment.CHILL_DC}).')
                    event = {'type': 'chill', 'name': name, 'pos': self.find_object_pos(name), 'damage': 0,
                             'defeated': False, 'text': text}
                    if level >= 6:
                        combat.kill(actor)
                        text = event['text'] = text[:-1] + ' und stirbt.'
                        self._after_hurt(actor, event)
                    event['hp'] = combat.hp_of(actor)
                    self._terrain_event(event)
                    lines.append(text)
        for line in lines:
            self.logger(line)
        return lines

    # -- Wetter ---------------------------------------------------------------------------------------------------
    def set_weather(self, keys, rng=random):
        """Wetter der Karte setzen (core/environment.py): Flammen erlöschen, Wolken verwehen, Fliegende ohne Magie
        landen oder stürzen. Liefert Protokollzeilen."""
        md = self.map_data
        if not isinstance(md, dict):
            return []
        keys = environment.normalize_weather(keys)
        before = environment.weather(md)
        if keys:
            md['weather'] = keys
        else:
            md.pop('weather', None)
        lines = []
        started = [environment.WEATHER_LABELS[k] for k in keys if k not in before]
        ended = [environment.WEATHER_LABELS[k] for k in before if k not in keys]
        if started:
            lines.append(f"Wetter: {', '.join(started)} setzt ein.")
        if ended:
            lines.append(f"{', '.join(ended)} lässt nach." if keys else 'Das Wetter beruhigt sich.')
        for line in lines:
            self.logger(line)
        lines += self.weather_round()
        gusts = environment.WIND in keys and environment.WIND not in before  # der Wind setzt gerade ein
        grounded = [f.name for f in self.all_figures() if gusts and self.alive(f)
                    and self.find_object_pos(f.name) is not None and terrain.wind_grounded(f, keys)
                    and terrain.airborne(f)]
        if grounded:
            text = f"Der Wind zwingt {', '.join(sorted(grounded))} zu Boden."
            self.logger(text)
            lines.append(text)
        for event in self.after_terrain_move(rng):
            lines.append(event['text'])
        return lines

    def weather_round(self):
        """Wirkung des Wetters (beim Wechsel und jede Runde): Regen und Wind löschen Fackeln, Kerzen und Lampen,
        starker Wind verweht Nebel und Giftwolken. Liefert Protokollzeilen."""
        md = self.map_data
        lines = []
        if environment.douses(md):
            out = []
            for figure in self.all_figures():
                lit = cf.effect(figure, cf.LIGHT_ITEM)
                if lit and environment.open_flame(lit.get('name')):
                    cf.remove_effect(figure, cf.LIGHT_ITEM)
                    out.append(f"{lit['name']} von {figure.name}")
            if out:
                lines.append(f"Das Wetter löscht {', '.join(out)}.")
        if environment.windy(md):
            from core import light, zones
            gone = []
            spread = [(e.get('spell'), e.get('by')) for e in light.map_lights(md) + zones.map_zones(md)]
            for caster in self.all_figures():
                spell = (getattr(caster, 'concentration', None) or {}).get('spell')
                if spell in environment.WIND_CLOUDS and (spell, caster.name) in spread:
                    self.end_concentration(caster, 'starker Wind verweht die Wolke')
                    gone.append(spell)
            for spell in environment.WIND_CLOUDS:
                if light.remove_map_lights(md, spell) or zones.remove_zones(md, spell):
                    gone.append(spell)
            if gone:
                lines.append(f"Der starke Wind verweht {', '.join(sorted(set(gone)))}.")
        for line in lines:
            self.logger(line)
        return lines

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
    def _con_score(figure):
        """Konstitutionswert (Gegner: aus dem Rettungswurfbonus geschätzt)."""
        if isinstance(figure, Character):
            return int((getattr(figure, 'abilities', None) or {}).get('Konstitution', 10))
        abilities = getattr(figure, 'abilities', None)
        if isinstance(abilities, dict) and type(abilities.get('Konstitution')) is int:
            return abilities['Konstitution']
        return 10 + 2 * TerrainRules._con_mod(figure)

    @staticmethod
    def _con_mod(figure):
        if isinstance(figure, Character):
            return (int((getattr(figure, 'abilities', None) or {}).get('Konstitution', 10)) - 10) // 2
        try:
            return int((getattr(figure, 'saves', None) or {}).get('Konstitution', 0))
        except (TypeError, ValueError):
            return 0
