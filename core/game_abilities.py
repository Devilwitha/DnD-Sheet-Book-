"""Spielzüge mit Fähigkeiten: Gegenstandsaktionen, Spezialangriffe der Gegner, Beute und Fraktionen.

Mixin für core.game_manager.GameManager (reine Logik, ohne Kivy).
"""
import random

from core import class_features as cf
from core import combat, items, loot, race_traits
from core.character import Character
from core.enemy import ALLY, FOE, NEUTRAL, Enemy
from core.game_mounts import settles
from utils.map_actions import chebyshev
from utils.map_templates import item_key
from utils.visibility import line_of_sight

PARTY, FOES = 'party', 'foes'
# Möbel, die beim ersten Öffnen ohne festgelegten Inhalt passende Zufallsbeute enthalten
AUTO_FILL = ('chest', 'crate', 'barrel', 'sarcophagus', 'sack', 'bookcase', 'shelf', 'wardrobe', 'desk',
             'weapon_rack', 'cauldron')


class AbilityRules:
    # -- Fraktionen ------------------------------------------------------------------
    @staticmethod
    def side_of(figure):
        """Seite einer Figur: Helden und Verbündete = party, Feinde = foes, neutrale NPCs = None."""
        if isinstance(figure, Character):
            return PARTY
        from core import conditions
        if 'dominated' in conditions.active_keys(figure):  # Beherrschen: kämpft für die Helden
            return PARTY
        faction = getattr(figure, 'faction', FOE)
        return PARTY if faction == ALLY else None if faction == NEUTRAL else FOES

    def is_opponent(self, actor, other):
        a, b = self.side_of(actor), self.side_of(other)
        return a is not None and b is not None and a != b

    @staticmethod
    def alive(figure):
        return (figure.hit_points > 0) if isinstance(figure, Character) else getattr(figure, 'hp', 0) > 0

    def all_figures(self):
        return self.all_characters() + list(self.enemies)

    def foes_left(self):
        return any(getattr(e, 'faction', FOE) == FOE for e in self.enemies)

    def figures_at(self, tiles):
        out = []
        for figure in self.all_figures():
            pos = self.find_object_pos(figure.name)
            if pos is not None and pos in tiles and not cf.unreachable(figure):  # Blinzeln, Verbannung
                out.append((figure, pos))
        if getattr(self, 'mounts', None):  # Gespann: Einzelziele treffen den Reiter (core/game_mounts.py)
            out.sort(key=lambda pair: bool(self.rider_of(pair[0].name)))
        return out

    def spell_targets(self, actor_name, spell_name):
        """Felder der Figuren, die ein Zauber mit Einzelziel von hier aus erreicht (in Reichweite und Sicht):
        Markierung auf der Karte, damit man sieht, wen man antippen kann. Flächenzauber: keine Markierung."""
        from core import spells
        side = spells.target_side(spell_name)
        actor = self.get_character_or_enemy_by_name(actor_name)
        origin = self.find_object_pos(actor_name)
        md = self.map_data or {}
        if side is None or actor is None or origin is None or not md.get('tiles'):
            return []
        reach = {'range': spells.EFFECTS[spell_name].get('range', 1)}
        out = []
        for figure, pos in self.figures_at(set(md['tiles'])):
            if side == 'foes' and (not self.is_opponent(actor, figure) or not self.alive(figure)):
                continue
            if side == 'allies' and self.side_of(figure) != self.side_of(actor):
                continue
            if combat.in_range(origin, pos, reach) and line_of_sight(md, origin, pos):
                out.append(pos)
        return sorted(out)

    def _area_in_sight(self, origin, target_pos, area):
        """Felder einer Fläche, die die Wirkung erreicht: Wände und geschlossene Türen schirmen ab."""
        md = self.map_data or {}
        tiles = combat.area_tiles(origin, target_pos, area, md.get('rows', 0), md.get('cols', 0))
        shape = (area or {}).get('shape', 'ziel')
        center = tuple(target_pos) if shape in ('kugel', 'wuerfel', 'ziel', 'wand') else tuple(origin)
        return {pos for pos in tiles if line_of_sight(md, center, pos)}

    @staticmethod
    def _needs_sight(area):
        """Kegel, Linie und Aura gehen vom eigenen Körper aus; alles andere braucht Sicht aufs Zielfeld."""
        return (area or {}).get('shape', 'ziel') not in ('kegel', 'linie', 'aura')

    # -- Gemeinsame Auflösung -----------------------------------------------------------
    def _resolve_ability(self, actor_name, ability, target_pos, source_name, rng=random, log=True):
        """Fläche bestimmen, Ziele ermitteln, Würfe auswerten, Besiegte entfernen."""
        md = self.map_data or {}
        origin = self.find_object_pos(actor_name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in md.get('tiles', {}):
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if not combat.in_range(origin, target_pos, ability):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        area = ability.get('area') or {'shape': 'ziel', 'size': 1}
        if self._needs_sight(area) and not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        tiles = self._area_in_sight(origin, target_pos, area)
        kind = ability.get('kind')
        own_heal = kind == 'heal' and ability.get('side') == 'allies'  # Heilflächen schließen den Zaubernden ein
        targets = [(f, p) for f, p in self.figures_at(tiles)
                   if f.name != actor_name or area.get('shape') == 'ziel' or own_heal]
        if area.get('shape', 'ziel') == 'ziel':
            targets = [(f, p) for f, p in targets if p == target_pos]
            if not targets:
                return {'success': False, 'reason': 'Auf dem Zielfeld steht keine Figur.'}
            if len(targets) > 1:  # Gespann (core/game_mounts.py): nur eines der beiden ist das Ziel
                me, want = self.get_character_or_enemy_by_name(actor_name), ability.get('side')
                if kind in ('heal', 'stabilize', 'cure', 'revive'):
                    want = 'allies'
                fits = None if me is None or want not in ('foes', 'allies') else (
                    (lambda f: self.is_opponent(me, f)) if want == 'foes' else (lambda f: self.side_of(f) == self.side_of(me)))
                chosen = self.pick_in_stack([f for f, _p in targets], fits)
                targets = [(f, p) for f, p in targets if f is chosen]
            if kind in ('heal', 'stabilize', 'cure', 'revive') and self.side_of(targets[0][0]) != self.side_of(
                    self.get_character_or_enemy_by_name(actor_name)):
                return {'success': False, 'reason': 'Heilung nur für die eigene Seite.'}
            if ability.get('chain'):  # Kettenblitz: weitere Gegner nahe dem ersten Ziel
                more = self._chain_targets(actor_name, targets[0], ability)
                targets += more
                tiles = sorted(set(tiles) | {p for _f, p in more})
        actor = self.get_character_or_enemy_by_name(actor_name)
        side = ability.get('side')
        if ability.get('shielded'):  # Kugel der Unverwundbarkeit: Zauber von außen erreichen niemanden darin
            single = area.get('shape', 'ziel') == 'ziel' and bool(targets)
            targets = [(f, p) for f, p in targets if f.name not in ability['shielded']]
            if single and not targets:
                return {'success': False, 'reason': 'Die Kugel der Unverwundbarkeit hält den Zauber ab.'}
        if side in ('foes', 'allies') and actor is not None:
            single = area.get('shape', 'ziel') == 'ziel' and bool(targets)
            targets = [(f, p) for f, p in targets
                       if (self.is_opponent(actor, f) if side == 'foes' else self.side_of(f) == self.side_of(actor))]
            if single and not targets:
                return {'success': False, 'reason': 'Der Zauber wirkt nur auf Gegner.' if side == 'foes'
                        else 'Der Zauber wirkt nur auf die eigene Seite.'}
        if ability.get('max_targets'):  # Verlangsamen: die Kreaturen, die der Mitte am nächsten stehen
            targets = sorted(targets, key=lambda t: (chebyshev(t[1], target_pos), t[0].name))
            targets = targets[:int(ability['max_targets'])]
        if ability.get('protect') and actor is not None:
            allies = [f.name for f, _p in targets if f is not actor and self.side_of(f) == self.side_of(actor)]
            ability = dict(ability, protected=allies[:int(ability['protect'])])
        attack_bonus = 0
        if ability.get('improvised') and actor is not None:
            attack_bonus = (actor.abilities.get('Geschicklichkeit', 10) - 10) // 2 if isinstance(actor, Character) else 0
        if isinstance(actor, Character) and kind == 'heal' and 'mod' not in ability:
            from core.rules import spellcasting_ability
            ability = dict(ability, mod=(actor.abilities.get(spellcasting_ability(actor) or 'Weisheit', 10) - 10) // 2)
        sees = (lambda source: self.sees_figure(actor_name, source)) if origin is not None else None
        from utils.cover import cover_bonus
        source = target_pos if area.get('shape') in ('kugel', 'wuerfel', 'wand') else origin  # Ursprung der Fläche
        shelter = (lambda pos: cover_bonus(md, source, pos)) if md.get('tiles') else None
        modes = (lambda figure: self.ability_modes(actor, figure)) if md.get('tiles') else None
        results = combat.resolve(actor, ability, targets, rng, attack_bonus=attack_bonus,
                                 spell=bool(ability.get('spell')), origin=origin, save_mods=self.save_modifiers,
                                 sees=sees, cover=shelter, modes=modes)
        defeated, victory = self._settle(actor, ability, results, rng)
        text = combat.describe_results(f'{actor_name} – {source_name}', results)
        if log:
            self.logger(text)
        if kind in ('save', 'auto', 'attack') and ability.get('damage'):  # Feuer, Kälte … auf Gefahren
            self.hazards_hit_by(tiles, ability.get('type', ''))
        return {'success': True, 'name': source_name, 'actor': actor_name, 'results': results,
                'tiles': sorted(tiles), 'origin': origin, 'target': target_pos, 'text': text,
                'defeated': defeated, 'combat_result': 'VICTORY' if victory else None,
                'damage_type': ability.get('type', '')}

    def _settle(self, actor, ability, results, rng=random):
        """Nach den Würfen: Folgen des Schadens, Auflösen, Besiegte vom Feld. Liefert (Besiegte, Sieg)."""
        defeated, victory = [], False
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if figure is not None and entry.get('damage'):
                self.after_damage(figure, entry['damage'], rng)  # Helden: Konzentration u. a.; alle: aufwachen
            if (figure is not None and ability.get('disintegrate') and entry.get('damage')
                    and combat.hp_of(figure) <= 0):  # Auflösen: wer auf 0 TP fällt, zerfällt zu Staub
                combat.kill(figure)
                entry.update(killed=True, hp=0, note=', '.join(n for n in (entry.get('note'), 'zu Staub zerfallen')
                                                               if n))
                if isinstance(figure, Character):
                    entry['death_status'] = 'dead'
            if isinstance(figure, Character) and entry.get('killed'):
                self.end_concentration(figure, 'tot')
            if isinstance(figure, Enemy) and figure.hp <= 0:
                self.on_kill(actor, figure)
                outcome = self.handle_character_death(figure.name)
                entry['defeated'] = True
                defeated.append(figure.name)
                victory = victory or outcome == 'VICTORY'
            elif isinstance(figure, Character) and figure.hit_points <= 0 and (entry.get('damage') or entry.get('killed')):
                entry['incapacitated'] = True
        return defeated, victory

    def _chain_targets(self, actor_name, first, ability):
        """Kettenblitz: bis zu ability['chain'] weitere Gegner im Umkreis von chain_range Feldern um das erste Ziel,
        mit Sichtlinie von dort; die nächsten zuerst."""
        md = self.map_data or {}
        actor = self.get_character_or_enemy_by_name(actor_name)
        figure, pos = first
        reach = int(ability.get('chain_range', 6))
        found = []
        for other in self.all_figures():
            here = self.find_object_pos(other.name)
            if (actor is None or other is figure or other is actor or here is None or not self.alive(other)
                    or not self.is_opponent(actor, other) or chebyshev(pos, here) > reach
                    or not line_of_sight(md, pos, here)):
                continue
            found.append((chebyshev(pos, here), other.name, other, here))
        found.sort(key=lambda f: (f[0], f[1]))
        return [(f, p) for _d, _n, f, p in found[:max(0, int(ability['chain']))]]

    def _slay(self, actor, figure):
        """Sofortiger Tod (Göttliches Wort). Liefert das Ergebnis von handle_character_death."""
        combat.kill(figure)
        if isinstance(figure, Character):
            self.end_concentration(figure, 'tot')
            return self.handle_character_death(figure.name)
        self.on_kill(actor, figure)
        return self.handle_character_death(figure.name)

    # -- Gegenstandsaktionen der Helden ------------------------------------------------
    @settles
    def use_item_action(self, actor_name, index, target_pos, *, dm_override=False, rng=random):
        """Zauberstab, Wurfgegenstand, Heilerset … im eigenen Zug benutzen (verbraucht die Aktion)."""
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return {'success': False, 'reason': 'Nur Helden benutzen Gegenstände.'}
        if not dm_override and actor_name != self.get_current_turn_info()['name'] and self.initiative_order:
            return {'success': False, 'reason': 'Diese Figur ist nicht am Zug.'}
        if not dm_override and self.initiative_order and not self.action_ready():
            return {'success': False, 'reason': 'Keine Aktion mehr übrig.'}
        if actor.hit_points <= 0 and not dm_override:
            return {'success': False, 'reason': 'Bei 0 TP kann die Figur nicht handeln.'}
        from core import conditions
        if not dm_override and not conditions.can_act(actor):
            return {'success': False, 'reason': f"{actor_name} kann nicht handeln ({', '.join(conditions.labels(actor, False))})."}
        available = {a['index']: a for a in items.item_actions(actor)}
        if type(index) is not int or index not in available:
            return {'success': False, 'reason': 'Dieser Gegenstand hat keine nutzbare Ladung.'}
        entry = available[index]
        action = dict(entry['action'])
        if action.get('kind') == 'self':
            return self._self_item_action(actor, index, entry, action, dm_override)
        if action.get('kind') == 'coat':  # Gift auf die Waffe (core/game_afflictions.py)
            return self.coat_weapon(actor, index, entry, action, dm_override)
        if action.get('kind') == 'poison_cloud':
            return self.poison_cloud(actor, index, entry, action, target_pos, dm_override, rng)
        action.setdefault('magical', items.resolve(actor.inventory[index])['magic'])
        outcome = self._resolve_ability(actor_name, action, target_pos, entry['name'], rng)
        if not outcome.get('success'):
            return outcome
        if index < len(actor.inventory) and actor.inventory[index].get('name') == entry['name']:
            items.spend(actor, index, action)
        if action.get('kind') in ('attack', 'save', 'auto'):
            self.reveal(actor)  # ein Angriff beendet Unsichtbarkeit
        if not dm_override and self.initiative_order:
            self.spend_action()
        return outcome

    # -- Zauber der Helden ---------------------------------------------------------------
    @settles
    def cast_spell_action(self, actor_name, spell_name, slot_level, target_pos, *, dm_override=False, rng=random,
                          metamagic=None, twin_pos=None, option=None, ritual=False, finish=False):
        """Zauber im eigenen Zug wirken: verbraucht Aktion (oder Bonusaktion, Reaktion) und den Zauberplatz.

        ``metamagic``: Schlüssel aus core.subclasses.METAMAGIC (Zauberer); ``twin_pos``: zweites Ziel (Doppelt);
        ``option``: gewählte Variante (Schutz vor Energie: Schadensart, Feuerschild: warm oder kalt);
        ``ritual``: als Ritual ohne Zauberplatz (10 Minuten länger, nur außerhalb des Kampfs); ``finish``: ein über
        10 Runden gewirkter Zauber (Wirkzeit 1 Minute) wird fertig, die Aktionen sind schon bezahlt.
        Erzählzauber (spells.narrative) kosten nur Platz und Aktion und beginnen die Konzentration."""
        from core import conditions, spells
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return {'success': False, 'reason': 'Nur Helden wirken Zauber über die Karte.'}
        if not isinstance(spell_name, str) or spell_name not in spells.known(actor):
            return {'success': False, 'reason': 'Dieser Zauber ist dem Charakter nicht bekannt.'}
        effect = spells.effect_of(spell_name)
        level = spells.spell_level(spell_name)
        if effect is None or level is None:
            return {'success': False, 'reason': f'{spell_name} wirkt die App von selbst als Reaktion.'}
        ritual = bool(ritual)
        if ritual and not spells.can_ritual(actor, spell_name):
            return {'success': False, 'reason': f'{spell_name} kann {actor_name} nicht als Ritual wirken.'}
        if level == 0:
            slot_level = 0
        elif ritual:
            slot_level = level  # Ritual: kein Zauberplatz, immer auf dem Grad des Zaubers
        elif slot_level not in spells.free_slot_levels(actor, spell_name):
            return {'success': False, 'reason': 'Kein freier Zauberplatz auf diesem Grad.'}
        if actor.hit_points <= 0 and not dm_override:
            return {'success': False, 'reason': 'Bei 0 TP kann die Figur nicht handeln.'}
        if not dm_override and not conditions.can_act(actor):
            return {'success': False, 'reason': f"{actor_name} kann nicht handeln ({', '.join(conditions.labels(actor, False))})."}
        if cf.wild_shape(actor) and cf.level_in(actor, cf.DRUID) < 18:
            return {'success': False, 'reason': 'In Tiergestalt kannst du nicht zaubern (erst ab Druidenstufe 18).'}
        if not dm_override and conditions.has(actor, 'feebleminded'):
            return {'success': False, 'reason': f'{actor_name} ist schwachsinnig und kann keine Zauber wirken.'}
        from core import afflictions
        if not dm_override and afflictions.madness_flag(actor) == 'mute':
            return {'success': False, 'reason': f'{actor_name} kann im Wahnsinn nicht sprechen und nicht zaubern.'}
        silent = '' if dm_override else self.silenced(actor)
        if silent:
            where = 'in der Stille' if silent == 'Stille' else 'in einem antimagischen Feld'
            return {'success': False, 'reason': f'{actor_name} steht {where} und kann nicht zaubern.'}
        if not dm_override and conditions.has(actor, 'enclosed') and not effect.get('self'):
            return {'success': False, 'reason': f'{actor_name} ist in einer Kugel eingeschlossen: kein Zauber kommt '
                                                'hinaus.'}
        if not dm_override and cf.effect(actor, cf.GASEOUS) is not None:
            return {'success': False, 'reason': f'{actor_name} ist gasförmig und kann nicht zaubern.'}
        if not dm_override and cf.effect(actor, cf.ETHEREAL) is not None and not effect.get('self'):
            return {'success': False, 'reason': f'{actor_name} ist auf der Ätherebene: nur Zauber auf sich selbst.'}
        choices = spells.option_keys(spell_name)
        if not choices:
            option = None
        elif option is None:
            option = choices[0]
        elif option not in choices:
            return {'success': False, 'reason': 'Diese Auswahl gibt es bei dem Zauber nicht.'}
        fight = bool(self.initiative_order) and not dm_override and not finish
        long = spells.long_cast(spell_name)
        if fight and ritual:
            return {'success': False, 'reason': f'Ein Ritual dauert 10 Minuten länger: {spell_name} als Ritual nur '
                                                'außerhalb des Kampfs.'}
        if fight and long and long != spells.LONG_COMBAT:
            return {'success': False, 'reason': f'{spell_name} dauert {long}: nur außerhalb des Kampfs.'}
        meta, cost, problem = self._metamagic_check(actor, spell_name, effect, level, slot_level, metamagic,
                                                    target_pos, twin_pos)
        if problem:
            return {'success': False, 'reason': problem}
        if meta and finish:
            meta, cost = None, 0  # schon beim Beginn bezahlt
        bonus = bool(effect.get('bonus')) or meta == 'quickened'
        reaction = bool(effect.get('reaction'))
        ruled = fight
        if ruled and reaction:  # Gegenzauber, Federfall: auch im Zug eines anderen
            if self.reaction_used(actor):
                return {'success': False, 'reason': f'{actor_name} hat die Reaktion schon verbraucht.'}
        elif ruled:
            if actor_name != self.get_current_turn_info()['name']:
                return {'success': False, 'reason': 'Diese Figur ist nicht am Zug.'}
            if bonus and self.turn_action_state.get('bonus_used'):
                return {'success': False, 'reason': 'Die Bonusaktion ist in diesem Zug schon verbraucht.'}
            if not bonus and not self.action_ready():
                return {'success': False, 'reason': 'Keine Aktion mehr übrig.'}
            slowed = self.slowed_problem(actor, cf.BONUS if bonus else cf.ACTION)
            if slowed:
                return {'success': False, 'reason': slowed}
        if ruled and level:  # Gegenzauber eines Gegners (core/game_monsters.py)
            countered = self.counterspell_against(actor, spell_name, max(level, slot_level or 0), rng)
            if countered and countered['success']:
                return self._countered_spell(actor, spell_name, level, slot_level, bonus, reaction, ritual, cost,
                                             countered['text'])
        if ruled and long:  # Wirkzeit 1 Minute im Kampf: 10 Runden lang die Aktion, mit Konzentration
            return self._begin_long_cast(actor, spell_name, level, slot_level, target_pos, option, meta, cost)
        if effect.get('kind') == 'narrative':
            return self._narrative_spell(actor, spell_name, level, slot_level, ruled, bonus, reaction, ritual,
                                         meta, cost)
        try:
            action = spells.build(actor, spell_name, slot_level)
        except ValueError as exc:
            return {'success': False, 'reason': str(exc)}
        if option and effect.get('option_conditions'):  # Vergrößern oder Verkleinern
            action['conditions'] = (effect['option_conditions'][option],)
        if option and effect.get('option_field'):  # Fluch: gewählte Wirkung
            action[effect['option_field']] = option
        once = self._spell_features(actor, spell_name, level, slot_level, action)
        guarded = self.globe_shielded(actor, max(level, slot_level or 0))
        if guarded:
            action['shielded'] = sorted(guarded)
        rounds = int(effect.get('rounds', 0) or 0)
        if meta:
            rounds = self._metamagic_apply(actor, meta, action, target_pos, rounds)
            if meta == 'twinned':
                origin = self.find_object_pos(actor_name)
                if not combat.in_range(origin, tuple(twin_pos), action):
                    return {'success': False, 'reason': 'Doppelter Zauber: zweites Ziel außer Reichweite.'}
        if effect.get('self') or effect.get('all'):
            target_pos = self.find_object_pos(actor_name)
        elif not spells.needs_target(spell_name) or target_pos is None:
            target_pos = target_pos if target_pos is not None else self.find_object_pos(actor_name)
        title = spell_name + (f' (Grad {slot_level})' if level and slot_level > level else '')
        if meta:
            from core.subclasses import METAMAGIC
            title += f' · {METAMAGIC[meta][0]}'
        aims = [target_pos] + ([tuple(twin_pos)] if meta == 'twinned' else [])
        outcome, results, defeated, victory, missed = None, [], [], False, ''
        beams = max(1, action.pop('beams', 1))
        willing = self._willing_ally(actor, effect, action, target_pos)
        special = (effect.get('kind') in ('sleep', 'buff', 'temp', 'teleport', 'mark', 'light', 'darkness', 'dispel',
                                          'summon', 'lock')
                   or effect.get('instant') is False or willing is not None)
        if special:  # Schlaf, Verstärkungen, Teleport, Flächen ohne Sofortwirkung: eigene Zielwahl, kein Wurf
            if willing is not None:
                outcome = willing
            elif effect.get('instant') is False and not effect.get('zone'):  # Flammenklinge: erst herbeirufen
                outcome = self._spell_result(actor, [{'name': actor_name, 'pos': self.find_object_pos(actor_name),
                                                      'damage': 0, 'healed': 0,
                                                      'note': 'bereit, angreifen über die Fähigkeiten (Aktion)'}],
                                             [target_pos], target_pos)
            elif effect.get('instant') is False:
                outcome = self._zone_target(actor, effect, action, target_pos)
            elif effect['kind'] in ('light', 'darkness'):
                outcome = self._light_target(actor, effect, action, target_pos)
            elif effect['kind'] == 'teleport':
                outcome = self._teleport_spell(actor, action, target_pos)
            elif effect['kind'] == 'lock':
                outcome = self._lock_spell(actor, effect, action, target_pos)
            elif effect['kind'] == 'dispel':
                outcome = self._dispel_target(actor, action, target_pos, max(level, slot_level or 0), rng)
            elif effect['kind'] == 'summon':
                outcome = self._summon_target(actor, spell_name, action, option, max(level, slot_level or 0),
                                              target_pos)
            elif effect['kind'] == 'temp':
                outcome = self._temp_spell(actor, action, rng)
            elif effect['kind'] == 'mark':
                outcome = self._mark_target(actor, action, target_pos)
            else:
                outcome = self._special_spell_targets(actor, spell_name, effect, action, target_pos, rounds, rng,
                                                      twin_pos if meta == 'twinned' else None)
            if not outcome.get('success'):
                return outcome
            results = outcome['results']
        for aim, beam in ([] if special else [(aim, beam) for aim in aims for beam in range(beams)]):
            step_action = action
            if beam == 0 and aim == target_pos and once and action.get('damage') not in (None, '0'):
                step_action = dict(action, damage=f"{action['damage']}+{once}")  # nur ein Schadenswurf
            if aim != target_pos:
                step_action = {k: v for k, v in step_action.items() if k not in ('heightened', 'empowered')}
            step = self._resolve_ability(actor_name, step_action, aim, title, rng, log=False)
            if not step.get('success'):
                if beam == 0 and aim == target_pos:
                    return step
                if aim != target_pos:
                    missed = f" Zweites Ziel: {step.get('reason', 'keine Wirkung')}"
                continue  # Ziel schon besiegt: übrige Strahlen verfallen
            outcome = outcome or step
            results += step['results']
            defeated += step['defeated']
            victory = victory or step.get('combat_result') == 'VICTORY'
        self.reveal(actor)  # wer zaubert, wird sichtbar (Unsichtbarkeit), noch vor einer neuen Unsichtbarkeit
        if spell_name in spells.CONCENTRATION:  # vor den Zuständen: ein alter Konzentrationszauber endet zuerst
            span = int(effect.get('duration', 0) or 0) * (2 if meta == 'extended' else 1)  # Stinkende Wolke
            self.start_concentration(actor, spell_name,
                                     span or rounds or spells.MINUTE * (2 if meta == 'extended' else 1))
        if effect.get('kind') == 'buff':  # nach dem Konzentrationsbeginn, sonst endet die neue Wirkung gleich wieder
            extra = {'heroism': {'temp': max(0, int(action.get('mod', 0) or 0))},
                     'magic_weapon': {'bonus': int(action.get('weapon_bonus', 1))},
                     cf.AID: {'max_hp': int(action.get('max_hp', 5))},
                     cf.SANCTUARY: {'dc': int(action['dc'])},
                     cf.HOLY_AURA: {'dc': int(action['dc'])},
                     cf.BRANDING: {'dice': int(action.get('dice', 2))}}.get(effect['buff'], {})
            if effect['buff'] == cf.HEROES_FEAST:  # Heldenmahl: ein Wurf für alle
                extra = {'max_hp': rng.randint(1, 10) + rng.randint(1, 10)}
                action['max_hp'] = extra['max_hp']
            elif effect['buff'] == cf.TIME_STOP:  # Zeitstopp: 1W4+1 weitere Züge
                extra = {'turns': rng.randint(1, 4) + 1}
                action['turns'] = extra['turns']
            extra.update(cf.option_extra(effect['buff'], option))
            # eine Runde länger als die Konzentration: deren Ende räumt auf (Lethargie nach Hast)
            lasting = (rounds or spells.MINUTE) + (1 if spell_name in spells.CONCENTRATION else 0)
            for entry in results:
                figure = self.get_character_or_enemy_by_name(entry['name'])
                if figure is not None and not str(entry.get('note', '')).startswith('keine Wirkung'):
                    moving = ruled and figure.name == self.get_current_turn_info()['name']
                    before = self.movement_tiles(figure) if moving else 0
                    cf.add_spell_buff(figure, effect['buff'], spell_name, actor_name, lasting,
                                      name=cf.buff_name(effect['buff'], option), **extra)
                    if effect['buff'] in (cf.AID, cf.HEROES_FEAST):  # Beistand, Heldenmahl: auch die aktuellen TP
                        combat.heal(figure, extra['max_hp'])
                    if effect['buff'] == cf.ENHANCE and option == 'Bär' and isinstance(figure, Character):
                        bear = rng.randint(1, 6) + rng.randint(1, 6)  # Bärenausdauer: 2W6 temporäre TP
                        figure.temp_hp = max(int(getattr(figure, 'temp_hp', 0) or 0), bear)
                        entry['note'] = f'{bear} temporäre TP'
                    gained = self.movement_tiles(figure) - before if moving else 0
                    if gained > 0:  # Langschritt, Fliegen: gilt schon in diesem Zug
                        gained = int(gained * (2 if cf.hasted(figure) else 1) * conditions.speed_factor(figure))
                        self.turn_action_state['movement_left'] = self.turn_action_state.get('movement_left', 0) + gained
        retreat = ''
        if effect.get('buff') == cf.RETREAT and ruled:  # Beschleunigter Rückzug: sofort ein Spurt
            dash = self._dash(actor, 'Spurt', dm_override)
            retreat = ' ' + dash['text'] if dash.get('success') else ''
        if effect.get('regen'):  # Regenerieren: danach 1 TP zu Beginn jedes Zugs
            for entry in results:
                figure = self.get_character_or_enemy_by_name(entry['name'])
                if figure is not None and not str(entry.get('note', '')).startswith('keine Wirkung'):
                    cf.add_spell_buff(figure, cf.REGENERATE, spell_name, actor_name, rounds or 600)
        if effect.get('kind') == 'mark':  # Wahrer Schlag: erst ab dem nächsten Zug (Runde merken)
            later = {'round': int(getattr(self, 'round_number', 0) or 0)} if ruled and effect['buff'] == cf.TRUE_STRIKE \
                else {}
            cf.add_spell_buff(actor, effect['buff'], spell_name, actor_name, (rounds or spells.MINUTE) + 1,
                              target=results[0]['name'], **later)
        if effect.get('kind') in ('light', 'darkness'):  # nach dem Konzentrationsbeginn (wie Verstärkungen)
            self._place_light(actor, spell_name, effect, outcome, results, max(level, slot_level or 0), rounds)
        if effect.get('kind') == 'summon':  # nach dem Konzentrationsbeginn: ein alter Zauber räumt seine Kreaturen ab
            self._place_summons(actor, spell_name, outcome)
        if effect.get('zone') and outcome is not None:  # Wolken, Geisterwächter, Mondstrahl: Fläche bleibt
            self._place_zone(actor, spell_name, effect, action, outcome, max(level, slot_level or 0), rounds)
        if effect.get('sustain'):  # in späteren Zügen weiterführen (Fähigkeiten-Fenster)
            target = results[0]['name'] if effect.get('same_target') and results else None
            cf.add_sustain(actor, spell_name, (rounds or spells.MINUTE) + 1, max(level, slot_level or 0),
                           by=actor_name if spell_name in spells.CONCENTRATION else None, target=target,
                           round=int(getattr(self, 'round_number', 0) or 0) if ruled else None)
        applied, slain, won = self._apply_spell_conditions(actor, spell_name, effect, action, results, rounds)
        defeated += slain
        victory = victory or won
        if effect.get('calm_allies') and outcome is not None:
            self._calm_allies(actor, outcome.get('tiles') or [], results)
        self._push_targets(actor, effect, results)
        hostile = [r for r in results if self.is_opponent(actor, self.get_character_or_enemy_by_name(r['name'])
                                                          or actor)]
        if hostile:  # Heiligtum endet mit einem Zauber gegen Gegner
            self.break_sanctuary(actor)
        if spell_name == 'Schauriger Strahl' and cf.invocation(actor, 'repelling'):
            for entry in results:
                figure = self.get_character_or_enemy_by_name(entry['name'])
                if entry.get('damage') and figure is not None and self.alive(figure):
                    moved = self.push_away(actor, figure, 2)
                    if moved:
                        entry['note'] = ', '.join(n for n in (entry.get('note'), f'{moved * 1.5:g} m weggestoßen') if n)
        if (effect.get('kind') == 'heal' and level and cf.has_sub(actor, cf.CLERIC, 'life', 6)
                and any(r.get('healed') and r['name'] != actor_name for r in results)):
            blessed = combat.heal(actor, 2 + slot_level)
            if blessed:
                results.append({'name': actor_name, 'pos': self.find_object_pos(actor_name), 'healed': blessed,
                                'damage': 0, 'note': 'Gesegneter Heiler', 'hp': actor.hit_points})
        drained = 0
        if effect.get('drain'):
            drained = combat.heal(actor, sum(r.get('damage', 0) for r in results) // 2)
        if level and ritual:
            title += ' (Ritual)'
        elif level:
            from_race = spells.pay(actor, spell_name, slot_level)  # Zauber aus dem Volk oder Zauberplatz
            if from_race:
                title += f' ({from_race})'
        if cost:
            cf.spend(actor, 'sorcery', cost)
        if ruled:
            if bonus:
                self.turn_action_state['bonus_used'] = True
            else:
                self.spend_action()
        text = self._spell_text(actor_name, title, results, effect, drained,
                                spells.buff_rule(spell_name, action, option)) + missed + retreat
        if 'pool' in outcome:
            label = 'TP-Würfel' if effect.get('pool_condition') else 'Schlaf-Würfel'
            text = text[:-1] + f" ({label}: {outcome['pool']} TP)."
        if effect.get('instant') is False:
            from core import zones
            zone = zones.find(self.map_data, spell_name, actor_name)
            count = len(zones.zone_tiles(self.map_data, zone)) if zone else 0
            text = f"{actor_name} – {title}: " + (f'die Fläche liegt auf {count} Feldern.' if zone else
                                                  f"{results[0]['note']}." if results else 'gewirkt.')
        if effect.get('kind') == 'summon':
            names = ', '.join(r['name'] for r in results)
            text = f"{actor_name} – {title}: {names} {'erscheint' if len(results) == 1 else 'erscheinen'} als " \
                   f"{'Verbündeter' if len(results) == 1 else 'Verbündete'}."
            if outcome.get('short'):
                text = text[:-1] + f" (für {outcome['short']} weitere ist kein Platz)."

        self.logger(text)
        if effect.get('buff') != cf.TIME_STOP:
            self.time_stop_touch(actor, [r['name'] for r in results])
        return dict(outcome, results=results, defeated=defeated, text=text, name=title,
                    combat_result='VICTORY' if victory else None, conditions=applied)

    def _countered_spell(self, actor, spell_name, level, slot_level, bonus, reaction, ritual, cost, why):
        """Ein Gegner hat den Zauber gekontert: Platz, Aktion und Zauberpunkte sind trotzdem verbraucht."""
        from core import spells
        self.reveal(actor)
        title = spell_name + (f' (Grad {slot_level})' if level and slot_level > level else '')
        if level and not ritual:
            spells.pay(actor, spell_name, slot_level)
        if cost:
            cf.spend(actor, 'sorcery', cost)
        if reaction:
            self.use_reaction(actor)
        elif bonus:
            self.turn_action_state['bonus_used'] = True
        else:
            self.spend_action()
        pos = self.find_object_pos(actor.name)
        text = f'{actor.name} wirkt {title} – {why}'
        return {'success': True, 'name': title, 'actor': actor.name, 'results': [], 'tiles': [], 'origin': pos,
                'target': pos, 'text': text, 'defeated': [], 'combat_result': None, 'damage_type': '',
                'countered': True}

    def _narrative_spell(self, actor, spell_name, level, slot_level, ruled, bonus, reaction, ritual, meta, cost):
        """Erzählzauber: Zauberplatz (oder Ritual), Aktion und Konzentration; die Wirkung beschreibt die Spielleitung."""
        from core import spells
        from core.subclasses import METAMAGIC
        title = spell_name + (f' (Grad {slot_level})' if level and slot_level > level else '')
        if meta:
            title += f' · {METAMAGIC[meta][0]}'
        self.reveal(actor)  # wer zaubert, wird sichtbar
        if spell_name in spells.CONCENTRATION:
            span = (spells.duration_rounds(spell_name) or spells.MINUTE) * (2 if meta == 'extended' else 1)
            self.start_concentration(actor, spell_name, min(1000, span))
        if level and ritual:
            title += ' (Ritual)'
        elif level:
            from_race = spells.pay(actor, spell_name, slot_level)
            if from_race:
                title += f' ({from_race})'
        if cost:
            cf.spend(actor, 'sorcery', cost)
        if ruled and reaction:
            self.use_reaction(actor)
        elif ruled and bonus:
            self.turn_action_state['bonus_used'] = True
        elif ruled:
            self.spend_action()
        pos = self.find_object_pos(actor.name)
        text = f'{actor.name} wirkt {title}: {spells.short_desc(spell_name)} {spells.NARRATIVE_NOTE}'
        self.logger(text)
        self.time_stop_touch(actor, [])
        return {'success': True, 'name': title, 'actor': actor.name, 'results': [], 'tiles': [], 'origin': pos,
                'target': pos, 'text': text, 'defeated': [], 'combat_result': None, 'damage_type': '',
                'narrative': True}

    def _begin_long_cast(self, actor, spell_name, level, slot_level, target_pos, option, meta, cost):
        """Wirkzeit 1 Minute im Kampf: jetzt und in den nächsten 9 eigenen Zügen die Aktion, Konzentration halten.
        Bricht die Konzentration, schlägt der Zauber fehl, ohne den Zauberplatz zu verbrauchen."""
        from core import spells
        effect = spells.effect_of(spell_name) or {}
        if effect.get('kind') != 'narrative':  # Ziel schon jetzt prüfen, nicht erst nach 10 Runden
            try:
                action = spells.build(actor, spell_name, slot_level)
            except ValueError as exc:
                return {'success': False, 'reason': str(exc)}
            if effect.get('kind') == 'summon':
                planned = self._summon_target(actor, spell_name, action, option, max(level, slot_level or 0),
                                              target_pos)
                if not planned.get('success'):
                    return planned
            elif spells.needs_target(spell_name):
                origin = self.find_object_pos(actor.name)
                if target_pos is None or origin is None or not self.figures_at([tuple(target_pos)]):
                    return {'success': False, 'reason': 'Zuerst ein Ziel antippen.'}
                if not combat.in_range(origin, tuple(target_pos), action):
                    return {'success': False, 'reason': 'Ziel außer Reichweite.'}
                if not line_of_sight(self.map_data or {}, origin, tuple(target_pos)):
                    return {'success': False, 'reason': 'No line of sight.'}
        here = self.figures_at([tuple(target_pos)]) if target_pos is not None else []
        self.start_concentration(actor, spell_name, spells.LONG_COMBAT_TURNS + 1)
        if not hasattr(self, 'castings'):
            self.castings = {}
        self.castings[actor.name] = {
            'spell': spell_name, 'slot': slot_level, 'option': option, 'metamagic': meta,
            'target': list(target_pos) if target_pos is not None else None,
            'target_name': self.pick_in_stack([f for f, _p in here]).name if here else None,
            'left': spells.LONG_COMBAT_TURNS - 1}
        if cost:
            cf.spend(actor, 'sorcery', cost)
        self.spend_action()
        self.reveal(actor)
        text = (f'{actor.name} beginnt, {spell_name} zu wirken: {spells.LONG_COMBAT_TURNS} Runden lang jede Runde die '
                'Aktion, Konzentration halten. Bricht sie, schlägt der Zauber fehl (der Zauberplatz bleibt).')
        self.logger(text)
        pos = self.find_object_pos(actor.name)
        return {'success': True, 'name': spell_name, 'actor': actor.name, 'results': [], 'tiles': [], 'origin': pos,
                'target': pos, 'text': text, 'defeated': [], 'combat_result': None, 'damage_type': '',
                'casting': True}

    def casting_of(self, name):
        """Laufendes Wirken über mehrere Runden: {'spell', 'left', …} oder None."""
        return (getattr(self, 'castings', None) or {}).get(name)

    def abort_casting(self, caster, reason):
        """Konzentration verloren: Das Wirken über mehrere Runden schlägt fehl (kein Zauberplatz verbraucht)."""
        casting = (getattr(self, 'castings', None) or {}).pop(getattr(caster, 'name', None), None)
        if casting:
            self.logger(f"{caster.name}: Das Wirken von {casting['spell']} schlägt fehl ({reason}); der Zauberplatz "
                        'bleibt.')
        return casting

    def continue_casting(self, actor, rng=random):
        """Zu Beginn des eigenen Zugs: weiter wirken (kostet die Aktion) oder den Zauber fertig wirken."""
        casting = self.casting_of(getattr(actor, 'name', None))
        if not casting:
            return None
        if (getattr(actor, 'concentration', None) or {}).get('spell') != casting['spell']:
            self.castings.pop(actor.name, None)
            return None
        if self.get_current_turn_info()['name'] == actor.name:
            self.turn_action_state.update(action_used=True, attacks_left=0)
        casting['left'] = int(casting.get('left', 1)) - 1
        if casting['left'] > 0:
            self.logger(f"{actor.name} wirkt weiter an {casting['spell']} (noch {casting['left']} "
                        f"{'Zug' if casting['left'] == 1 else 'Züge'}; kostet die Aktion).")
            return None
        self.castings.pop(actor.name, None)
        actor.concentration = {}  # das Wirken ist vorbei; ein Konzentrationszauber beginnt gleich neu
        target = casting.get('target')
        if casting.get('target_name'):
            target = self.find_object_pos(casting['target_name']) or target
        result = self.cast_spell_action(actor.name, casting['spell'], casting.get('slot'),
                                        tuple(target) if target else None, rng=rng, option=casting.get('option'),
                                        metamagic=casting.get('metamagic'), finish=True)
        if not result.get('success'):
            self.logger(f"{actor.name}: {casting['spell']} schlägt fehl ({result.get('reason', 'keine Wirkung')}).")
        return result

    def globe_shielded(self, caster, level):
        """Namen der Figuren in einer Kugel der Unverwundbarkeit, die ein Zauber dieses Grads von außen nicht
        erreicht (bis Grad 5, je höherem Grad der Kugel einer mehr)."""
        from core import spells, zones
        md = self.map_data or {}
        if not md.get('zones'):
            return set()
        here = self.find_object_pos(caster.name)
        out = set()
        for zone in zones.map_zones(md):
            info = zones.effect(zone['spell']) or {}
            if not info.get('globe'):
                continue
            limit = int(info['globe']) + max(0, int(zone.get('level', 0) or 0) - (spells.spell_level(zone['spell']) or 0))
            cells = set(zones.zone_tiles(md, zone))
            middle = zones.anchor_pos(md, zone.get('by')) if info.get('anchor') else None
            if middle is not None:
                cells.add(tuple(middle))  # der Zaubernde steht mitten in seiner Kugel
            if level > limit or (here is not None and here in cells):
                continue  # stärkere Zauber und Zauber von innen wirken
            out.update(f.name for f, _p in self.figures_at(cells))
        return out

    def silenced(self, figure):
        """Name der Zauberfläche, in der die Figur nicht zaubern kann (Stille, Antimagisches Feld), sonst ''.
        Wer ein antimagisches Feld um sich trägt, steht selbst mitten darin."""
        from core import zones
        md = self.map_data or {}
        pos = self.find_object_pos(figure.name) if md.get('zones') else None
        if pos is None:
            return ''
        for zone in zones.map_zones(md):
            info = zones.effect(zone['spell']) or {}
            if info.get('no_magic') and info.get('anchor') and zone.get('by') == figure.name:
                return zone['spell']
        return next((z['spell'] for z in zones.zones_at(md, pos) if (zones.effect(z['spell']) or {}).get('silence')),
                    '')

    def _calm_allies(self, actor, tiles, results):
        """Gefühle besänftigen: Verbündete in der Fläche verlieren Bezaubert und Verängstigt."""
        from core import conditions
        for figure, pos in self.figures_at(set(map(tuple, tiles))):
            if self.side_of(figure) != self.side_of(actor) or not self.alive(figure):
                continue
            ended = [conditions.name(k) for k in ('charmed', 'frightened') if conditions.remove(figure, k)]
            if ended:
                results.append({'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0, 'saved': True,
                                'note': f"{', '.join(ended)} endet", 'calmed_ally': True})

    def _dispel_target(self, actor, action, target_pos, slot, rng=random):
        """Magie bannen: Zauber auf der Kreatur (Zustände, Verstärkungen) und auf dem Feld (Zauberflächen, Nebel,
        Dunkelheit) enden; bis zum Grad des Zauberplatzes von selbst, höhere mit einem Wurf auf das Zauberattribut
        gegen SG 10 + Grad. Endet ein Konzentrationszauber, endet er überall."""
        from core import conditions, light, spells, zones
        md = self.map_data or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in md.get('tiles', {}):
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if not combat.in_range(origin, target_pos, action):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        here = [f for f, _p in self.figures_at([target_pos])]
        figure = self.pick_in_stack(here)
        found = {}  # (Zauber, Zaubernder) -> Grad
        if figure is not None:
            for entry in conditions.entries(figure):
                if entry.get('spell'):
                    found.setdefault((entry['spell'], entry.get('by')), spells.spell_level(entry['spell']) or 0)
            for entry in getattr(figure, 'active_effects', None) or []:
                if (isinstance(entry, dict) and entry.get('spell')
                        and entry.get('feature') not in (cf.SUSTAIN, cf.LIGHT_ITEM)):
                    found.setdefault((entry['spell'], entry.get('by')), spells.spell_level(entry['spell']) or 0)
        for zone in zones.zones_at(md, target_pos):
            found[(zone['spell'], zone.get('by'))] = int(zone.get('level') or spells.spell_level(zone['spell']) or 0)
        tiles = md.get('tiles') or {}
        for entry in light.map_lights(md):
            covered = tuple(entry['pos']) == target_pos or (entry.get('dark') and target_pos in light.darkness_tiles(
                tiles, tuple(entry['pos']), int(entry.get('bright') or entry.get('dim') or 3)))
            if entry.get('spell') and covered:
                found[(entry['spell'], entry.get('by'))] = int(entry.get('level') or 0)
        mod = spells.casting_numbers(actor, 'Magie bannen')[2]
        ended, held = [], []
        for (spell, by), level in sorted(found.items(), key=lambda kv: (kv[1], kv[0][0])):
            if level > slot:
                die = rng.randint(1, 20)
                if die + mod < 10 + level:
                    held.append(f'{spell} hält (Wurf {die + mod} gegen SG {10 + level})')
                    continue
            ended.append(spell)
            caster = self.get_character_or_enemy_by_name(by) if by else None
            if caster is not None and (getattr(caster, 'concentration', None) or {}).get('spell') == spell:
                self.end_concentration(caster, f'Magie bannen von {actor.name}')
                continue
            if figure is not None:
                figure.conditions = [e for e in conditions.entries(figure)
                                     if not (e.get('spell') == spell and e.get('by') == by)]
                cf.end_spell_buffs(figure, spell, by)
            zones.remove_zones(md, spell, by)
            light.remove_map_lights(md, spell, by)
        trap = self.dispel_fire_trap(target_pos, mod, rng)  # feuerspeiende Statue (core/game_traps.py)
        note = ('beendet ' + ', '.join(dict.fromkeys(ended))) if ended else '' if trap else 'kein Zauber endet'
        if trap:
            note = '; '.join(n for n in (note, trap) if n)
        if held:
            note += '; ' + '; '.join(held)
        name = figure.name if figure is not None else 'Feld'
        return self._spell_result(actor, [{'name': name, 'pos': target_pos, 'damage': 0, 'healed': 0,
                                           'note': note}], [target_pos], target_pos)

    # -- Beschwörungen ------------------------------------------------------------------
    def _summon_target(self, actor, spell_name, action, option, slot, target_pos):
        """Beschwörung: Zielfeld prüfen und freie Felder für die Kreaturen suchen. Erscheinen lässt sie erst
        _place_summons (nach dem Konzentrationsbeginn)."""
        from core import spells, summons
        from utils.enemy_catalog import numbered_name
        from utils.map_templates import tile_blocks
        md = self.map_data or {}
        tiles = md.get('tiles') or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in tiles:
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if not combat.in_range(origin, target_pos, action):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        try:
            planned = summons.creatures(spell_name, option, slot, spells.spell_level(spell_name),
                                        int(action.get('to_hit', 0) or 0))
        except (ValueError, KeyError) as exc:
            return {'success': False, 'reason': str(exc)}
        free = sorted((p for p, t in tiles.items() if not tile_blocks(t) and chebyshev(p, target_pos) <= 3
                       and line_of_sight(md, target_pos, p)), key=lambda p: (chebyshev(p, target_pos), p))
        if not free:
            return {'success': False, 'reason': 'Kein freies Feld für die Beschwörung.'}
        taken = [f.name for f in self.all_figures()]
        plan, results = [], []
        for (base, data), pos in zip(planned, free):
            name = numbered_name(base, taken)
            taken.append(name)
            plan.append((name, data, pos))
            results.append({'name': name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': 'erscheint'})
        outcome = self._spell_result(actor, results, [p for _n, _d, p in plan], target_pos)
        outcome.update(summons=plan, short=len(planned) - len(plan))
        return outcome

    def _place_summons(self, actor, spell_name, outcome):
        """Beschworene Kreaturen auf die Karte stellen: Verbündete ohne Beute und Erfahrungspunkte, die in der
        Initiative direkt nach dem Zaubernden handeln."""
        from core import summons
        from core.enemy import enemy_from_data
        if spell_name in summons.SINGLE:  # Vertrauter, Ross, Hund: ein neuer ersetzt den alten
            gone = self.dismiss_summons(actor.name, spell_name)
            if gone:
                self.logger(f"{', '.join(gone)} verschwindet (neu beschworen).")
        tiles = (self.map_data or {}).get('tiles') or {}
        made = []
        for name, data, pos in (outcome or {}).get('summons') or []:
            tile = tiles.get(pos)
            if not isinstance(tile, dict) or tile.get('object'):
                continue
            figure = enemy_from_data(name, dict(data, faction=ALLY, loot=[], xp=0, summon={
                'spell': spell_name, 'by': actor.name, 'passive': spell_name in summons.PASSIVE,
                'untouchable': spell_name == 'Treuer Hund'}))
            if spell_name in summons.PASSIVE:  # Vertraute und Phantomross greifen nicht an
                figure.attacks, figure.specials, figure.routine = [], [], []
            self.enemies.append(figure)
            tile['object'] = name
            made.append(figure)
        self._join_after(actor, made)
        return made

    def _join_after(self, actor, figures):
        """Neue Figuren handeln direkt nach dem Zaubernden (gleicher Initiativewert, hinter seinen anderen
        Beschwörungen)."""
        from core import summons
        order = self.initiative_order
        if not figures or not order or self.get_current_turn_info()['name'] is None:
            return
        index = next((i for i, (_r, n) in enumerate(order) if n == actor.name), None)
        if index is None:
            for figure in figures:
                self.add_to_running_initiative(figure)
            return
        roll = order[index][0]
        spot = index + 1
        while spot < len(order) and summons.summon_of(
                self.get_character_or_enemy_by_name(order[spot][1])).get('by') == actor.name:
            spot += 1
        for k, figure in enumerate(figures):
            order.insert(spot + k, (roll, figure.name))
        if spot <= self.current_turn_index:
            self.current_turn_index += len(figures)

    def dismiss_summons(self, caster_name, spell):
        """Beschworene Kreaturen eines Zaubers verschwinden (Konzentration endet). Liefert ihre Namen."""
        from core import summons
        gone = [e for e in list(self.enemies) if summons.summon_of(e).get('spell') == spell
                and summons.summon_of(e).get('by') == caster_name]
        for figure in gone:
            self.remove_figure(figure)
        return [f.name for f in gone]

    def remove_figure(self, figure):
        """Figur ohne Beute, Erfahrung und Siegprüfung aus Kampf und Karte nehmen."""
        self.release_figure(figure.name)  # Reittier bleibt stehen, Reiter stürzt herab (core/game_mounts.py)
        active = self.get_current_turn_info()['name']
        if figure in self.enemies:
            self.enemies.remove(figure)
        index = next((i for i, (_r, n) in enumerate(self.initiative_order) if n == figure.name), -1)
        for tile in ((self.map_data or {}).get('tiles') or {}).values():
            if isinstance(tile, dict) and tile.get('object') == figure.name:
                tile['object'] = None
                break
        if index == -1:
            return
        self.initiative_order.pop(index)
        if index < self.current_turn_index:
            self.current_turn_index -= 1
        elif active == figure.name:
            if self.initiative_order:
                self.current_turn_index = index % len(self.initiative_order)
                if self.current_turn_index < index:
                    self.round_number = max(1, getattr(self, 'round_number', 0)) + 1
                self.start_next_turn()
            else:
                self.current_turn_index = -1
                self.turn_action_state = {}

    def _willing_ally(self, actor, effect, action, target_pos):
        """Vergrößern/Verkleinern: Steht ein Verbündeter (oder der Zaubernde) auf dem Zielfeld, wirkt der Zauber ohne
        Rettungswurf. Liefert ein Ergebnis wie _resolve_ability, einen Fehler oder None (dann normaler Wurf)."""
        if not effect.get('willing') or not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2:
            return None
        target_pos = tuple(target_pos)
        here = [f for f, _p in self.figures_at([target_pos])
                if self.alive(f) and self.side_of(f) == self.side_of(actor)]
        if not here:
            return None
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not combat.in_range(origin, target_pos, action):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(self.map_data or {}, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        return self._spell_result(actor, [{'name': self.pick_in_stack(here).name, 'pos': target_pos, 'damage': 0,
                                           'healed': 0, 'saved': False}], [target_pos], target_pos)

    def _push_targets(self, actor, effect, results):
        """Windstoß, Donnerwelle: wer den Rettungswurf verfehlt, wird vom Zaubernden weggestoßen."""
        if not effect.get('push'):
            return
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if entry.get('saved') is not False or figure is None or figure is actor or not self.alive(figure):
                continue
            moved = self.push_away(actor, figure, int(effect['push']))
            text = f'{moved * 1.5:g} m weggestoßen'.replace('.', ',') if moved else 'bleibt stehen (kein Platz)'
            entry['note'] = ', '.join(n for n in (entry.get('note'), text) if n)

    # -- Zauberflächen (core/zones.py) ----------------------------------------------------
    def _zone_target(self, actor, effect, action, target_pos):
        """Fläche ohne Wirkung beim Wirken (Tödliche Wolke, Mondstrahl, Geisterwächter): Zielfeld und Felder prüfen."""
        md = self.map_data or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if effect.get('anchor'):
            return self._spell_result(actor, [], [], origin)
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in md.get('tiles', {}):
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if not combat.in_range(origin, target_pos, action):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        area = action.get('area') or {'shape': 'kugel', 'size': 1}
        if self._needs_sight(area) and not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        return self._spell_result(actor, [], self._area_in_sight(origin, target_pos, area), target_pos)

    def _place_zone(self, actor, spell_name, effect, action, outcome, level, rounds):
        from core import spells, zones
        center = outcome.get('target') or self.find_object_pos(actor.name)
        tiles = [] if effect.get('anchor') else outcome.get('tiles') or []
        span = int(effect.get('duration', 0) or 0) or rounds or spells.MINUTE
        zone = zones.add_zone(self.map_data, spell_name, actor.name, center, tiles, rounds=span,
                              dc=int(action.get('dc', 10) or 10),
                              damage=str(effect.get('zone_damage') or action.get('damage') or ''), level=level)
        if effect.get('barrier'):  # Kraftwand, Steinwand, Eiswand: die Felder werden gesperrt
            zones.raise_wall(self.map_data, zone, effect['barrier'] == 'opaque')
        hits = getattr(self, 'zone_hits', None) or set()
        hits.update((zone['id'], r['name']) for r in outcome.get('results') or [])  # beim Wirken schon getroffen
        self.zone_hits = hits
        return zone

    def zone_triggers(self, figure, trigger, rng=random, pos=None):
        """Zauberflächen am Feld der Figur auslösen ('start', 'enter' oder 'end'). 'start' und 'enter' wirken je
        Fläche nur einmal pro Zug (self.zone_hits). Liefert Ereignisse {'type': 'zone', ...}."""
        from core import zones
        md = self.map_data or {}
        if figure is None or not md.get('zones') or not self.alive(figure):
            return []
        pos = tuple(pos) if pos is not None else self.find_object_pos(figure.name)
        if pos is None:
            return []
        hits = getattr(self, 'zone_hits', None)
        if hits is None:
            hits = self.zone_hits = set()
        events = []
        for zone in zones.zones_at(md, pos):
            info = zones.effect(zone['spell']) or {}
            key = (zone.get('id'), figure.name)
            again = trigger == 'enter' and info.get('per_step')  # Stachelwuchs: jedes Feld zählt
            if trigger not in info.get('zone', ()) or (trigger != 'end' and key in hits and not again):
                continue
            caster = self.get_character_or_enemy_by_name(zone.get('by')) if zone.get('by') else None
            if caster is None or (info.get('side') == 'foes' and not self.is_opponent(caster, figure)):
                continue
            if trigger != 'end':
                hits.add(key)
            event = self._zone_strike(caster, zone, info, figure, pos, rng)
            if event:
                events.append(event)
            if not self.alive(figure) or self.find_object_pos(figure.name) is None:
                break
        return events

    def _zone_strike(self, caster, zone, info, figure, pos, rng=random):
        """Eine Kreatur in einer Zauberfläche: Rettungswurf, Schaden, Zustände und ihre Folgen. Liefert ein Ereignis."""
        from core import conditions
        spell = zone['spell']
        held = any(e.get('spell') == spell for e in conditions.entries(figure))
        if held and not info.get('held_damage'):
            return None  # Netz: wer schon festhängt, muss nicht noch einmal würfeln
        keys = ('save', 'half', 'type', 'damage2', 'type2', 'not_vs', 'only_vs', 'always', 'repeat_save', 'need',
                'worse', 'harm', 'harm_type')
        ability = {k: info[k] for k in keys if k in info}
        ability.update(kind='auto' if held or not info.get('save') or info.get('zone_auto') else 'save',
                       dc=zone.get('dc', 10), damage=zone.get('damage') or '0', magical=True, spell=True)
        if info.get('zone_type'):  # Sturm der Vergeltung: Säureregen statt Donner
            ability['type'] = info['zone_type']
        results = combat.resolve(caster, ability, [(figure, pos)], rng, spell=True, save_mods=self.save_modifiers)
        defeated, victory = self._settle(caster, ability, results, rng)
        if not held and info.get('conditions') and not info.get('zone_auto'):
            self._apply_spell_conditions(caster, spell, info, ability, results, int(info.get('rounds', 0) or 0))
        text = self._spell_text(caster.name, spell, results, dict(info, kind='save'), 0)
        if info.get('zone_pool'):  # Glaubenswächter: verschwindet, nachdem er genug Schaden verteilt hat
            from core import zones
            zone['dealt'] = int(zone.get('dealt', 0) or 0) + int(results[0].get('damage', 0) or 0)
            if zone['dealt'] >= int(info['zone_pool']):
                zones.remove_zone_id(self.map_data, zone.get('id'))
                text += f" {spell} verschwindet ({zone['dealt']} Schaden verteilt)."
        self.logger(text)
        outcome = 'VICTORY' if victory else ('DEFEATED' if defeated else None)
        if outcome:
            self.end_turn_outcome = outcome
        return {'type': 'zone', 'spell': spell, 'target': figure.name, 'pos': pos, 'reason': text,
                'result': {'combat_result': outcome, 'damage': results[0].get('damage', 0), 'text': text,
                           'results': results, 'defeated': defeated}}

    def _feature_sustain(self, actor, entry, option, pos, dm_override, rng):
        """Zauber weiterführen: Mondstrahl oder Flammende Kugel verschieben, neuer Blitz, Geisterwaffe schlägt zu …"""
        from core import spells, zones
        found = cf.sustains(actor)
        if type(option) is not int or not 0 <= option < len(found):
            return self._fail('Dieser Zauber wirkt nicht mehr.')
        held = found[option]
        spell = held['spell']
        effect = spells.EFFECTS.get(spell) or {}
        info = effect.get('sustain') or {}
        if not info:
            return self._fail('Diesen Zauber kann man nicht weiterführen.')
        if (self._ruled(dm_override) and not info.get('now')
                and held.get('round') == int(getattr(self, 'round_number', 0) or 0)):
            return self._fail(f'{spell} lässt sich erst in einem späteren Zug weiterführen.')
        if pos is None:
            return self._fail('Zielfeld antippen.')
        try:
            action = spells.build(actor, spell, max(spells.spell_level(spell) or 0, held.get('level', 0)))
        except ValueError as exc:
            return self._fail(str(exc))
        action.pop('beams', None)
        title = f'{spell} (weitergeführt)'
        if info.get('mode') == 'move':
            return self._move_zone_spell(actor, spell, effect, info, action, pos, title, dm_override, rng)
        if effect.get('same_target'):
            target = self.get_character_or_enemy_by_name(held.get('target') or '')
            if target is None or self.find_object_pos(target.name) != tuple(pos):
                return self._fail(f"{spell} wirkt nur weiter auf {held.get('target') or 'dasselbe Ziel'}.")
        outcome = self._resolve_ability(actor.name, action, pos, title, rng, log=False)
        if not outcome.get('success'):
            return outcome
        results = outcome['results']
        _applied, slain, won = self._apply_spell_conditions(actor, spell, effect, action, results,
                                                            int(effect.get('rounds', 0) or 0))
        self._push_targets(actor, effect, results)
        if effect.get('kind') in ('attack', 'save', 'auto'):
            self.reveal(actor)
        drained = combat.heal(actor, sum(r.get('damage', 0) for r in results) // 2) if effect.get('drain') else 0
        text = self._spell_text(actor.name, title, results, effect, drained)  # Vampirische Berührung heilt
        return dict(outcome, text=text, defeated=outcome['defeated'] + slain,
                    combat_result='VICTORY' if won or outcome.get('combat_result') == 'VICTORY' else None)

    def _move_zone_spell(self, actor, spell, effect, info, action, pos, title, dm_override, rng):
        """Mondstrahl, Flammende Kugel: Fläche verschieben; wer danach darin steht, wird einmal getroffen."""
        from core import zones
        md = self.map_data or {}
        zone = zones.find(md, spell, actor.name)
        if zone is None:
            return self._fail(f'{spell} liegt nicht mehr auf der Karte.')
        pos = tuple(pos)
        tile = (md.get('tiles') or {}).get(pos)
        if not isinstance(tile, dict) or tile.get('type') == 'Wall':
            return self._fail('Ungültiges Zielfeld.')
        reach = int(info.get('range', 6))
        if not dm_override and chebyshev(tuple(zone['center']), pos) > reach:
            from core.spells import meters
            return self._fail(f'{spell} lässt sich höchstens {meters(reach)} weit verschieben.')
        tiles = self._area_in_sight(pos, pos, action.get('area') or {'shape': 'kugel', 'size': 1})
        zone = zones.move_zone(md, zone['id'], pos, tiles)
        hits = getattr(self, 'zone_hits', None)
        if hits is None:
            hits = self.zone_hits = set()
        results, defeated, victory, lines = [], [], False, []
        for figure, here in sorted(self.figures_at(tiles), key=lambda f: f[0].name):
            key = (zone['id'], figure.name)
            if key in hits or not self.alive(figure):
                continue
            hits.add(key)
            event = self._zone_strike(actor, zone, effect, figure, here, rng)
            if event:
                results += event['result']['results']
                defeated += event['result']['defeated']
                victory = victory or event['result']['combat_result'] == 'VICTORY'
        self.reveal(actor)
        names = [r['name'] for r in results]
        text = f"{actor.name} – {title}: verschoben" + (f", trifft {', '.join(names)}" if names else '') + '.'
        return {'success': True, 'text': text, 'results': results, 'tiles': sorted(tiles),
                'target': pos, 'defeated': defeated, 'combat_result': 'VICTORY' if victory else None,
                'damage_type': effect.get('type', '')}

    def _apply_spell_conditions(self, actor, spell_name, effect, action, results, rounds):
        """Zustände bei misslungenem Rettungswurf (bei Angriffen: bei einem Treffer; Machtwort: ohne Wurf).
        Liefert (Namen der Betroffenen, Besiegte, Sieg)."""
        from core import conditions, spells
        applied, defeated, victory = [], [], False
        held = spell_name in spells.CONCENTRATION
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            failed = entry.get('saved') is False or (effect.get('kind') == 'attack' and entry.get('hit'))
            if figure is None or not failed or entry.get('note') == 'keine Wirkung' or not self.alive(figure):
                continue
            immune = effect.get('immune') and self.condition_blocked(figure, effect['immune'])
            if immune:  # Unwiderstehlicher Tanz: wer nicht bezaubert werden kann, tanzt nicht
                entry['note'] = f'keine Wirkung ({immune})'
                continue
            plan = self._condition_plan(effect, action, entry, figure, rounds)
            if plan == 'banish':  # Ebenenwechsel, Einkerkerung: verlässt den Kampf
                entry.update(note='verlässt den Kampf (andere Ebene)', banished=True)
                if isinstance(figure, Enemy):
                    entry['defeated'] = True
                    defeated.append(figure.name)
                    victory = victory or self.handle_character_death(figure.name) == 'VICTORY'
                continue
            if plan == 'kill' and cf.remove_effect(figure, cf.DEATH_WARD):  # Todesschutz fängt den Tod ab
                entry['note'] = 'keine Wirkung (Todesschutz)'
                continue
            if plan == 'kill':  # Göttliches Wort bei höchstens 20 TP
                outcome = self._slay(actor, figure)
                entry.update(killed=True, hp=0, note='stirbt')
                if isinstance(figure, Enemy):
                    entry['defeated'] = True
                    defeated.append(figure.name)
                else:
                    entry['death_status'] = 'dead'
                victory = victory or outcome == 'VICTORY'
                continue
            if not plan:
                if effect.get('tiers'):
                    entry['note'] = f"keine Wirkung (mehr als {max(t[0] for t in effect['tiers'])} TP)"
                continue
            chosen = [p for p in plan if not self.condition_blocked(figure, p[0])]
            if not chosen:
                entry['note'] = 'keine Wirkung (' + self.condition_blocked(figure, plan[0][0]) + ')'
                continue
            dc = int(effect.get('repeat_dc') or action['dc'])  # Labyrinth: fester SG 20
            for key, lasting, save, extra in chosen:
                conditions.add_from_spell(figure, key, lasting, spell_name, save, dc if save else None,
                                          by=actor.name if held and key != 'prone' else None, **extra)
                if key == 'unconscious':  # Augenbiss: schläft ein und liegt
                    conditions.add(figure, 'prone')
            entry['conditions'] = [conditions.name(k) for k, *_rest in chosen]
            applied.append(entry['name'])
        return applied, defeated, victory

    @staticmethod
    def _condition_plan(effect, action, entry, figure, rounds):
        """[(Zustand, Runden, Attribut für den neuen Rettungswurf oder None, Zusatzfelder)] oder 'kill'."""
        if entry.get('ray_conditions'):  # Prismatischer Strahl: Zustand der gewürfelten Farbe
            plan = []
            for key in entry['ray_conditions']:
                ray = next(r for r in effect['rays'] if r.get('condition') == key)
                plan.append((key, 0, ray['save'], {k: ray[k] for k in ('need', 'worse') if k in ray}))
            return plan
        if effect.get('banish'):
            return 'banish'
        if effect.get('tiers'):  # Göttliches Wort: Wirkung nach den aktuellen TP
            hp = combat.hp_of(figure)
            for limit, keys, lasting in effect['tiers']:
                if hp <= limit:
                    return 'kill' if keys == 'kill' else [(k, lasting, None, {}) for k in keys]
            return []
        extra = {k: effect[k] for k in ('need', 'worse', 'harm_type') if k in effect}
        if action.get('harm'):
            extra['harm'] = action['harm']
        fixed = {'curse': action['curse']} if action.get('curse') else {}  # Fluch: gewählte Wirkung
        if effect.get('dominate'):  # Beherrschen: SG für den neuen Wurf bei Schaden
            fixed['hold_dc'] = int(action.get('dc', 10))
        save = effect.get('repeat_save') or action.get('save')
        return [(k, rounds, save if effect.get('repeat') and k != 'prone' else None,
                 dict(extra if effect.get('repeat') and k != 'prone' else {}, **fixed))
                for k in action.get('conditions') or effect.get('conditions') or ()]

    def _metamagic_check(self, actor, spell_name, effect, level, slot_level, key, target_pos, twin_pos):
        """(Schlüssel oder None, Kosten in Zauberpunkten, Fehlertext)."""
        from core import spells
        from core.subclasses import METAMAGIC
        if key in (None, ''):
            return None, 0, ''
        if not isinstance(key, str) or key not in METAMAGIC:
            return None, 0, 'Unbekannte Metamagie.'
        name, cost, _text = METAMAGIC[key]
        if key not in (cf.choice(actor, 'metamagic', []) or []):
            return None, 0, f'{name}: Diese Metamagie kennst du nicht.'
        area = (effect.get('area') or {}).get('shape', 'ziel')
        kind = effect.get('kind')
        if key == 'twinned':
            cost = max(1, slot_level or 0)
            if area != 'ziel' or int(effect.get('beams', 1)) > 1 or effect.get('cantrip_beams') \
                    or spell_name == 'Magisches Geschoss' or int(effect.get('targets', 1)) > 1 \
                    or effect.get('self') or effect.get('chain') \
                    or kind in ('temp', 'teleport', 'mark', 'light', 'darkness'):
                return None, 0, f'{name} geht nur mit Zaubern, die genau eine Kreatur treffen.'
            if not isinstance(twin_pos, (tuple, list)) or len(twin_pos) != 2 or target_pos is None \
                    or tuple(twin_pos) == tuple(target_pos):
                return None, 0, f'{name}: Bitte ein zweites, anderes Ziel antippen.'
            if not self.figures_at([tuple(twin_pos)]):
                return None, 0, f'{name}: Auf dem zweiten Zielfeld steht keine Figur.'
        problem = {
            'quickened': 'Der Zauber ist schon eine Bonusaktion.' if effect.get('bonus') else '',
            'careful': '' if kind == 'save' and area != 'ziel' else 'nur bei Flächenzaubern mit Rettungswurf',
            'heightened': '' if kind == 'save' else 'nur bei Zaubern mit Rettungswurf',
            'empowered': '' if effect.get('damage') else 'nur bei Zaubern mit Schaden',
            'distant': '' if area not in ('kegel', 'linie', 'aura') and not effect.get('self') and kind != 'temp'
                       else 'nur bei Zaubern mit Reichweite',
            'extended': '' if effect.get('rounds') or spell_name in spells.CONCENTRATION
                        else 'nur bei Zaubern mit Wirkungsdauer',
        }.get(key, '')
        if problem:
            return None, 0, f'{name}: {problem}'
        if cf.resource_left(actor, 'sorcery') < cost:
            return None, 0, f'{name}: Nicht genug Zauberpunkte ({cost} nötig).'
        return key, cost, ''

    def _metamagic_apply(self, actor, key, action, target_pos, rounds):
        """Ändert die Fähigkeit für combat.resolve. Liefert die (ggf. verdoppelte) Dauer in Runden."""
        cha = max(1, (actor.abilities.get('Charisma', 10) - 10) // 2)
        if key == 'careful':
            action.update(protect=cha, protect_mode='careful')
        elif key == 'distant':
            action['range'] = 6 if int(action.get('range', 1) or 1) <= 1 else 2 * int(action['range'])
        elif key == 'empowered':
            action['empowered'] = cha
        elif key == 'heightened':
            here = self.figures_at([tuple(target_pos)]) if target_pos is not None else []
            action['heightened'] = self.pick_in_stack([f for f, _p in here]).name if here else ''
        elif key == 'extended':
            rounds *= 2
        return rounds

    def _spell_features(self, actor, spell_name, level, slot_level, action):
        """Klassenmerkmale auf einen Zauber anwenden. Liefert einen Bonus, der nur einmal zählt (oder 0)."""
        from core import spells
        from utils.data_manager import SPELL_DATA
        school = (SPELL_DATA.get(spell_name) or {}).get('school', '')
        kind = action.get('kind')
        once = 0
        if kind == 'heal' and level and cf.has_sub(actor, cf.CLERIC, 'life'):
            heal = action.get('heal', '0')
            if cf.level_in(actor, cf.CLERIC) >= 17:  # Überragende Heilung
                heal = spells.maximize(heal)
            action['heal'] = f'{heal}+{2 + slot_level}'  # Jünger des Lebens
        if spell_name == 'Schauriger Strahl':
            cha = max(0, (actor.abilities.get('Charisma', 10) - 10) // 2)
            if cf.invocation(actor, 'agonizing') and cha:
                action['damage'] = f"{action.get('damage', '1d10')}+{cha}"
            if cf.invocation(actor, 'eldritch_spear'):
                action['range'] = max(int(action.get('range', 1) or 1), 60)
        damage_type = action.get('type', '')
        if action.get('damage') not in (None, '0') and damage_type and damage_type == cf.dragon_type(actor) \
                and cf.level_in(actor, cf.SORCERER) >= 6:
            once += max(0, (actor.abilities.get('Charisma', 10) - 10) // 2)  # Elementare Affinität
        if school == 'Hervorrufung' and cf.has_sub(actor, cf.WIZARD, 'evocation'):
            if (action.get('area') or {}).get('shape', 'ziel') != 'ziel':
                action['protect'] = 1 + (slot_level or 0)  # Zauber formen
            if level == 0 and kind == 'save' and cf.level_in(actor, cf.WIZARD) >= 6:
                action['half'] = True  # Mächtiger Zaubertrick
            if cf.level_in(actor, cf.WIZARD) >= 10 and action.get('damage') not in (None, '0'):
                once += max(0, (actor.abilities.get('Intelligenz', 10) - 10) // 2)  # Verstärkte Hervorrufung
        if action.get('conditions'):
            action['against'] = tuple(action['conditions'])
        return once

    @staticmethod
    def _spell_text(actor_name, title, results, effect, drained, rule=''):
        if effect.get('kind') == 'buff':
            names = ', '.join(r['name'] + (f" ({r['note']})" if str(r.get('note', '')).startswith('keine Wirkung')
                                           else '') for r in results)
            return f"{actor_name} – {title}: {names} ({rule or cf.SPELL_BUFFS[effect['buff']][1]})."
        if effect.get('kind') in ('temp', 'teleport', 'mark', 'light', 'darkness', 'dispel'):
            return f"{actor_name} – {title}: {results[0]['note']}."
        if effect.get('kind') == 'sleep':
            parts = [f"{r['name']}: {r['note']}" for r in results]
            return f'{actor_name} – {title}: ' + ('; '.join(parts) if parts else 'niemand betroffen') + '.'
        if effect.get('rays'):  # Prismatischer Strahl: Farbe, Schaden und Zustand je Ziel
            parts = []
            for r in results:
                text = f"{r['name']}: {r.get('ray') or r.get('note') or 'keine Wirkung'}"
                if r.get('damage'):
                    text += f" {r['damage']} Schaden"
                if r.get('conditions'):
                    text += ', ' + ', '.join(r['conditions'])
                if r.get('saved'):
                    text += ' (gerettet)'
                parts.append(text)
            return f'{actor_name} – {title}: ' + ('; '.join(parts) if parts else 'niemand betroffen') + '.'
        if effect.get('push') and not effect.get('damage') and not effect.get('conditions'):  # Windstoß
            parts = [f"{r['name']}: {r['note']}" if r.get('note') else f"{r['name']} widersteht" for r in results]
            return f'{actor_name} – {title}: ' + ('; '.join(parts) if parts else 'niemand betroffen') + '.'
        if not effect.get('conditions') and not effect.get('tiers') and not effect.get('banish'):
            text = combat.describe_results(f'{actor_name} – {title}', results)
        else:
            parts = []
            for r in results:
                hurt = f" ({r['damage']} Schaden)" if r.get('damage') else ''
                if r.get('conditions'):
                    parts.append(f"{r['name']}: {', '.join(r['conditions'])}{hurt}")
                elif (r.get('killed') or r.get('banished') or r.get('calmed_ally')
                      or str(r.get('note', '')).startswith('keine Wirkung')):
                    parts.append(f"{r['name']}: {r['note']}")
                elif r.get('note') == 'verfehlt':
                    parts.append(f"{r['name']}: verfehlt")
                else:
                    parts.append(f"{r['name']} widersteht{hurt}")
            text = f'{actor_name} – {title}: ' + ('; '.join(parts) if parts else 'niemand betroffen') + '.'
        if drained:
            text += f' {actor_name} heilt {drained} TP.'
        return text

    def _special_spell_targets(self, actor, spell_name, effect, action, target_pos, rounds, rng, twin_pos=None):
        """Ziele von Schlaf und Verstärkungen (Segen, Schild des Glaubens); Schlaf wirkt hier sofort.

        Verstärkungen: die Figuren der eigenen Seite in Reichweite und Sicht des Zaubernden, die dem Zielfeld am
        nächsten stehen (bis zu action['targets']). Schlaf: TP-Würfel; Kreaturen in der Kugel schlafen nach
        steigenden TP ein, solange die Summe reicht. Elfen, Untote, Konstrukte und wer nicht bezaubert werden kann,
        bleiben wach. Liefert ein Ergebnis wie _resolve_ability oder einen Fehler."""
        from core import conditions
        md = self.map_data or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in md.get('tiles', {}):
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if not combat.in_range(origin, target_pos, action):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        results, tiles = [], [target_pos]
        if effect['kind'] == 'buff' and effect.get('self'):
            name = cf.SPELL_BUFFS[effect['buff']][0]
            results.append({'name': actor.name, 'pos': origin, 'damage': 0, 'healed': 0, 'note': name})
        elif effect['kind'] == 'buff':
            reach = int(action.get('range', 1) or 1)
            allies = []
            for figure in self.all_figures():
                pos = self.find_object_pos(figure.name)
                if (pos is None or not self.alive(figure) or self.side_of(figure) != self.side_of(actor)
                        or chebyshev(origin, pos) > reach or not line_of_sight(md, origin, pos)
                        or (effect.get('others') and figure is actor)):  # Schutzbund: nur auf andere
                    continue
                allies.append((chebyshev(pos, target_pos), figure.name, figure, pos))
            if not allies:
                return {'success': False, 'reason': 'Kein Verbündeter in Reichweite.'
                                                    + (' Der Zauber wirkt nicht auf dich selbst.'
                                                       if effect.get('others') else '')}
            name = cf.SPELL_BUFFS[effect['buff']][0]
            focus = getattr(self, 'focus_name', None)  # Gespann: das angetippte Ziel zuerst (core/game_mounts.py)
            chosen = sorted(allies, key=lambda a: (a[0], a[1] != focus, a[1]))[:max(1, int(action.get('targets', 1)))]
            if twin_pos is not None:  # Doppelter Zauber: zweiter Verbündeter genau auf dem zweiten Feld
                twin = [a for a in allies if a[3] == tuple(twin_pos) and a not in chosen]
                if not twin:
                    return {'success': False, 'reason': 'Doppelter Zauber: Auf dem zweiten Feld steht kein '
                                                        'Verbündeter in Reichweite.'}
                chosen += twin
            for _d, _n, figure, pos in chosen:
                note = cf.buff_problem(figure, effect['buff']) or name
                results.append({'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': note})
                tiles.append(pos)
        else:
            tiles = self._area_in_sight(origin, target_pos, action.get('area') or {'shape': 'kugel', 'size': 4})
            pool = combat.roll(action.get('pool', '5d8'), rng)
            key = action.get('pool_condition') or 'unconscious'  # Farbenstrahl: Blind statt Schlaf
            sleepers = []
            for figure, pos in self.figures_at(tiles):
                if figure is actor and key != 'unconscious':
                    continue
                if not self.alive(figure) or conditions.has(figure, 'unconscious') or conditions.has(figure, key):
                    continue
                if key == 'unconscious':
                    immune = race_traits.ignores_magic_sleep(figure) or self.condition_blocked(figure, 'charmed')
                else:
                    immune = self.condition_blocked(figure, key)
                if combat.creature_type(figure) in (action.get('not_vs') or ()) or immune:
                    results.append({'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0,
                                    'note': 'keine Wirkung'})
                    continue
                sleepers.append((combat.hp_of(figure), figure.name, figure, pos))
            left = pool
            for hp, _n, figure, pos in sorted(sleepers, key=lambda s: (s[0], s[1])):
                entry = {'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0}
                if hp <= left:
                    left -= hp
                    if key == 'unconscious':
                        conditions.add_from_spell(figure, 'unconscious', rounds or 10, spell_name)
                        conditions.add(figure, 'prone')
                        entry['note'] = 'schläft ein'
                    else:
                        conditions.add_from_spell(figure, key, rounds or 1, spell_name)
                        entry['note'] = conditions.name(key).lower()
                    entry['conditions'] = [conditions.name(key)]
                else:
                    left = -1  # wer mehr TP hat, bleibt verschont; alle danach auch
                    entry['note'] = 'bleibt wach' if key == 'unconscious' else 'nicht betroffen'
                results.append(entry)
        out = {'success': True, 'name': spell_name, 'actor': actor.name, 'results': results,
               'tiles': sorted(set(tiles)), 'origin': origin, 'target': target_pos, 'defeated': [],
               'combat_result': None, 'damage_type': ''}
        if effect['kind'] == 'sleep':
            out['pool'] = pool
        return out

    def _spell_result(self, actor, results, tiles, target_pos):
        return {'success': True, 'name': '', 'actor': actor.name, 'results': results,
                'tiles': sorted(set(tiles)), 'origin': self.find_object_pos(actor.name), 'target': target_pos,
                'defeated': [], 'combat_result': None, 'damage_type': ''}

    def _lock_spell(self, actor, effect, action, target_pos):
        """Klopfen öffnet ein Schloss (auch ein Arkanes Schloss), Arkanes Schloss verschließt eine Tür oder einen Behälter
        magisch: SG +10 zum Knacken und Aufbrechen, der Zaubernde öffnet weiter (core/objects.py)."""
        from core import objects
        md = self.map_data or {}
        tiles = md.get('tiles') or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in tiles:
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        pos = tuple(target_pos)
        tile = tiles[pos]
        if chebyshev(origin, pos) > int(action.get('range', 1) or 1):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if chebyshev(origin, pos) > 1 and not line_of_sight(md, origin, pos):
            return {'success': False, 'reason': 'Das Ziel ist nicht zu sehen.'}
        label = objects.label_of(tile)
        spot = objects.holder(tile)
        if effect.get('mode') == 'open':
            if not objects.locked(tile):
                return {'success': False, 'reason': 'Hier ist nichts verschlossen.'}
            for key in ('locked', 'arcane'):
                spot.pop(key, None)
            if objects.is_door(tile):
                tile['open'] = True
            note = 'springt auf, ein lautes Klopfen ist 90 m weit zu hören'
        else:
            if not objects.lockable(tile):
                return {'success': False, 'reason': 'Nur eine Tür oder ein Behälter lässt sich magisch verschließen.'}
            if objects.is_door(tile) and tile.get('open'):
                if tile.get('object'):
                    return {'success': False, 'reason': 'In der Tür steht jemand. Sie lässt sich nicht schließen.'}
                tile['open'] = False
            spot['locked'] = True
            spot['arcane'] = actor.name
            note = f'magisch verschlossen, Knacken und Aufbrechen SG +{objects.ARCANE_BONUS}, nur {actor.name} öffnet frei'
        return self._spell_result(actor, [{'name': label, 'pos': pos, 'damage': 0, 'healed': 0, 'note': note,
                                           'plain': True}], [pos], pos)

    def _teleport_spell(self, actor, action, target_pos):
        """Nebelschritt: auf ein freies, sichtbares Feld in Reichweite (keine Gelegenheitsangriffe)."""
        from utils.map_templates import tile_blocks
        md = self.map_data or {}
        tiles = md.get('tiles') or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in tiles:
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        tile = tiles[target_pos]
        if target_pos == origin:
            return {'success': False, 'reason': 'Bitte ein anderes Feld antippen.'}
        if tile.get('type') == 'Wall' or tile.get('object') or tile_blocks(tile):
            return {'success': False, 'reason': 'Das Zielfeld ist nicht frei.'}
        if chebyshev(origin, target_pos) > int(action.get('range', 6) or 6):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not action.get('no_sight') and not line_of_sight(md, origin, target_pos):  # Dimensionstor: auch ohne
            return {'success': False, 'reason': 'Das Zielfeld ist nicht zu sehen.'}
        tiles[origin]['object'] = None
        tile['object'] = actor.name
        note = f'teleportiert sich {chebyshev(origin, target_pos) * 1.5:g} m weit'
        self.logger(f'{actor.name} moved from {origin} to {target_pos}.')
        trap = self._spring_trap(actor.name, target_pos, tile)
        if trap:
            note += f", Falle: {trap['damage']} Schaden"
        out = self._spell_result(actor, [{'name': actor.name, 'pos': target_pos, 'damage': 0, 'healed': 0,
                                          'note': note}], [origin, target_pos], target_pos)
        out['origin'] = origin
        return out

    def _light_target(self, actor, effect, action, target_pos):
        """Ziel eines Licht- oder Dunkelheitszaubers prüfen: ein Feld in Reichweite und Sicht; Licht auch auf einer
        Figur der eigenen Seite (nicht auf Gegnern). Gesetzt wird es erst in _place_light."""
        md = self.map_data or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2 or tuple(target_pos) not in md.get('tiles', {}):
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        if chebyshev(origin, target_pos) > int(action.get('range', 1) or 1):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        holder = None
        if effect['kind'] == 'light' and not effect.get('point'):
            one = self.pick_in_stack([f for f, _p in self.figures_at([target_pos])])
            if one is not None and self.is_opponent(actor, one):
                return {'success': False, 'reason': 'Licht nur auf eine Figur der eigenen Seite oder ein freies Feld.'}
            holder = one.name if one is not None else None
        out = self._spell_result(actor, [{'name': holder or actor.name, 'pos': target_pos, 'damage': 0, 'healed': 0,
                                          'note': ''}], [target_pos], target_pos)
        out['holder'] = holder
        return out

    def _place_light(self, actor, spell_name, effect, outcome, results, level, rounds):
        """Licht auf eine Figur oder ein Feld setzen bzw. magische Dunkelheit ausbreiten (core/light.py)."""
        from core import light, spells
        md = self.map_data
        pos, holder = outcome['target'], outcome.get('holder')
        if effect.get('one'):  # Licht: ein neues Wirken beendet das alte
            light.remove_map_lights(md, spell_name, actor.name)
            for figure in self.all_figures():
                cf.end_spell_buffs(figure, spell_name, actor.name)
        lasting = rounds + (1 if spell_name in spells.CONCENTRATION else 0)
        if effect['kind'] == 'darkness':
            radius = int(effect.get('radius', 3)) + int(effect.get('upcast_radius', 0)) * max(
                0, level - (spells.spell_level(spell_name) or level))  # Nebelwolke: größer auf höherem Grad
            entry = light.add_map_light(md, pos, radius, 0, dark=True, spell=spell_name, by=actor.name, level=level,
                                        rounds=lasting, fog=bool(effect.get('fog')))
            note = f"{'Nebel' if effect.get('fog') else 'magische Dunkelheit'} im Umkreis von {light.meters(radius)}"
            if effect.get('fog'):
                results[0]['note'] = note
                return
        else:
            bright, dim = effect['light']
            note = light.light_text(bright, dim)
            if holder:
                figure = self.get_character_or_enemy_by_name(holder)
                cf.add_effect(figure, spell_name, cf.LIGHT_SPELL, lasting or 100000, bright=bright, dim=dim,
                              spell=spell_name, by=actor.name)
                note = f'{holder} leuchtet ({note})'
                entry = None
            else:
                entry = light.add_map_light(md, pos, bright, dim, spell=spell_name, by=actor.name, level=level,
                                            rounds=lasting)
                note = f'{note} um das Feld'
        gone = [(e.get('spell') or 'Licht', e.get('by')) for e in light.dispel_overlaps(md, entry)] if entry else []
        if effect['kind'] == 'darkness':  # auch Licht auf Figuren (Licht, Ewige Flamme: höchstens Grad 2)
            area = light.darkness_tiles(md.get('tiles') or {}, tuple(pos), int(effect.get('radius', 3)))
            for figure in self.all_figures():
                lit, spot = cf.effect(figure, cf.LIGHT_SPELL), self.find_object_pos(figure.name)
                reach = int((lit or {}).get('bright', 0)) + int((lit or {}).get('dim', 0))
                if lit and spot is not None and any(light.in_radius(spot, p, reach) for p in area):
                    cf.remove_effect(figure, cf.LIGHT_SPELL)
                    gone.append((lit.get('spell') or 'Licht', lit.get('by')))
        if gone:
            note += f"; bannt {', '.join(dict.fromkeys(name for name, _by in gone))}"
            for name, by in gone:  # mit dem Zauber endet auch die Konzentration darauf
                caster = self.get_character_or_enemy_by_name(by) if by else None
                if caster is not None and (getattr(caster, 'concentration', None) or {}).get('spell') == name:
                    caster.concentration = {}
        results[0]['note'] = note

    def _temp_spell(self, actor, action, rng):
        """Falsches Leben: temporäre TP (zählen nicht zusammen, der höhere Wert gilt)."""
        pos = self.find_object_pos(actor.name)
        amount = max(0, combat.roll(action.get('temp', '1d4+4'), rng))
        before = int(getattr(actor, 'temp_hp', 0) or 0)
        if amount > before:
            actor.temp_hp = amount
            note = f'{amount} temporäre TP'
        else:
            note = f'{amount} temporäre TP – keine Wirkung, du hast schon {before}'
        return self._spell_result(actor, [{'name': actor.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': note}],
                                  [pos] if pos else [], pos)

    def _mark_target(self, actor, action, target_pos):
        """Zeichen des Jägers: eine gegnerische Kreatur in Reichweite und Sicht markieren."""
        md = self.map_data or {}
        origin = self.find_object_pos(actor.name)
        if origin is None:
            return {'success': False, 'reason': 'Die Figur steht nicht auf der Karte.'}
        if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2:
            return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
        target_pos = tuple(target_pos)
        here = [f for f, _p in self.figures_at([target_pos]) if self.alive(f)]
        if not here:
            return {'success': False, 'reason': 'Auf dem Zielfeld steht keine Figur.'}
        target = self.pick_in_stack(here, lambda f: self.is_opponent(actor, f))
        if not self.is_opponent(actor, target):
            return {'success': False, 'reason': 'Bitte eine gegnerische Kreatur markieren.'}
        if chebyshev(origin, target_pos) > int(action.get('range', 18) or 18):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        rule = {cf.HUNTERS_MARK: '+1W6 Schaden mit Waffen', cf.TRUE_STRIKE: 'Vorteil beim ersten Angriff ab deinem '
                                                                          'nächsten Zug'}
        return self._spell_result(actor, [{'name': target.name, 'pos': target_pos, 'damage': 0, 'healed': 0,
                                           'note': f"{target.name} ist markiert "
                                                   f"({rule.get(action.get('buff'), rule[cf.HUNTERS_MARK])})"}],
                                  [target_pos], target_pos)

    def _self_item_action(self, actor, index, entry, action, dm_override):
        """Wirkung auf die eigene Figur (z. B. Stiefel der Schnelligkeit, Bonusaktion): keine Aktion verbraucht."""
        timed = dict(action.get('timed') or {}, name=entry['name'])
        timed['rounds'] = int(timed.get('rounds', 10))
        before = self.movement_tiles(actor)
        actor.active_effects = [e for e in (getattr(actor, 'active_effects', None) or [])
                                if e.get('name') != entry['name']] + [timed]
        items.spend(actor, index, action)
        actor.refresh_item_effects()
        gained = self.movement_tiles(actor) - before
        if gained and not dm_override and self.initiative_order and self.get_current_turn_info()['name'] == actor.name:
            self.turn_action_state['movement_left'] = max(0, self.turn_action_state.get('movement_left', 0) + gained)
        text = f"{actor.name} aktiviert {entry['name']}" + (f' (+{gained} Felder Bewegung)' if gained > 0 else '') + '.'
        self.logger(text)
        pos = self.find_object_pos(actor.name)
        return {'success': True, 'name': entry['name'], 'actor': actor.name, 'results': [], 'tiles': [],
                'origin': pos, 'target': pos, 'text': text, 'defeated': [], 'combat_result': None,
                'damage_type': ''}

    # -- Spezialangriffe der Gegner (Odemwaffen) ------------------------------------------
    @staticmethod
    def special_ready(enemy, special):
        used = getattr(enemy, 'special_used', None) or {}
        if special.get('per_day'):
            return used.get(special['name'], 0) < special['per_day']
        return used.get(special['name'], 0) == 0

    def recharge_specials(self, enemy, rng=random):
        """Zu Beginn des Zugs: Aufladung (z. B. 5–6 auf W6) für verbrauchte Spezialangriffe würfeln."""
        used = dict(getattr(enemy, 'special_used', None) or {})
        recharged = []
        for special in getattr(enemy, 'specials', None) or []:
            if special.get('recharge') and used.get(special['name']):
                if rng.randint(1, 6) >= special['recharge']:
                    used[special['name']] = 0
                    recharged.append(special['name'])
        enemy.special_used = used
        return recharged

    def best_special(self, enemy, origin):
        """Lohnt sich ein Spezialangriff? Liefert (Spezialangriff, Zielfeld) mit den meisten Gegnern im Bereich."""
        md = self.map_data or {}
        best = None
        opponents = [(f, self.find_object_pos(f.name)) for f in self.all_figures()
                     if self.is_opponent(enemy, f) and self.alive(f)]
        opponents = [(f, p) for f, p in opponents if p is not None]
        for special in getattr(enemy, 'specials', None) or []:
            if not self.special_ready(enemy, special):
                continue
            area = special.get('area') or {'shape': 'ziel', 'size': 1}
            reach = area.get('size', 1) if area.get('shape') in ('kegel', 'linie', 'aura') else max(
                1, int(special.get('range', 12)))
            for _f, pos in opponents:
                if chebyshev(origin, pos) > reach:
                    continue
                if self._needs_sight(area) and not line_of_sight(md, origin, pos):
                    continue
                tiles = self._area_in_sight(origin, pos, area)
                hit = [f for f, p in self.figures_at(tiles) if f.name != enemy.name]
                foes = sum(1 for f in hit if self.is_opponent(enemy, f))
                friends = len(hit) - foes
                score = foes * 2 - friends * 3
                if foes and (best is None or score > best[0]):
                    best = (score, special, pos)
        return (best[1], best[2]) if best and best[0] > 0 else (None, None)

    @settles
    def use_special(self, enemy_name, special, target_pos, rng=random):
        enemy = self.get_character_or_enemy_by_name(enemy_name)
        ability = {'kind': 'save', 'save': special['save'], 'dc': special['dc'], 'damage': special['damage'],
                   'type': special.get('type', ''), 'half': special.get('half', False),
                   'area': special.get('area'), 'range': special.get('range', 12), 'magical': True}
        outcome = self._resolve_ability(enemy_name, ability, target_pos, special['name'], rng)
        if outcome.get('success') and enemy is not None:
            used = dict(getattr(enemy, 'special_used', None) or {})
            used[special['name']] = used.get(special['name'], 0) + 1
            enemy.special_used = used
            self.turn_action_state['attacks_left'] = 0
        return outcome

    # -- Rundenbeginn -------------------------------------------------------------------
    def start_of_turn_effects(self, actor, rng=random):
        """Regeneration und Aufladung zu Beginn des Zugs eines Gegners. Liefert Protokollzeilen."""
        lines = []
        if isinstance(actor, Enemy) and actor.hp > 0:
            regen = int((getattr(actor, 'traits', None) or {}).get('regeneration', 0) or 0)
            if regen and actor.hp < actor.max_hp:
                healed = combat.heal(actor, regen)
                if healed:
                    lines.append(f'{actor.name} regeneriert {healed} TP.')
            for name in self.recharge_specials(actor, rng):
                lines.append(f'{actor.name}: {name} ist wieder bereit!')
            self.reset_legendary(actor)  # legendäre Aktionen kommen zurück
        from core import conditions as cond
        if actor is not None and cf.effect(actor, cf.REGENERATE) is not None and \
                combat.hp_of(actor) < cond.max_hp(actor):  # Regenerieren: 1 TP zu Beginn jedes Zugs
            healed = combat.heal(actor, 1)
            if healed:
                lines.append(f'{actor.name} regeneriert {healed} TP (Regenerieren).')
        blink = cf.effect(actor, cf.BLINK) if actor is not None else None
        if blink is not None and blink.pop('away', None):
            lines.append(f'{actor.name} kehrt von der Ätherebene zurück (Blinzeln).')
        if actor is not None and self.alive(actor) and cond.has(actor, 'confused') and cond.can_act(actor):
            for line in lines:
                self.logger(line)
            lines = []
            self._confusion(actor, rng)
        curse = cond.curse_of(actor) if actor is not None else None
        if curse and curse[0] == 'Zögern' and self.alive(actor) and cond.can_act(actor):
            from core import spells
            caster = self.get_character_or_enemy_by_name(curse[1])
            dc = spells.casting_numbers(caster, 'Fluch')[1] if isinstance(caster, Character) else 13
            save = combat.roll_save(actor, 'Weisheit', dc, rng, magical=True, bonus=self.save_modifiers(actor, 'Weisheit'))
            roll = f"Rettungswurf {save['total']} gegen SG {dc}"
            if save['success']:
                lines.append(f'{actor.name} überwindet das Zögern (Fluch, {roll}).')
            else:
                lines.append(f'{actor.name} zögert (Fluch, {roll}) und verliert die Aktion in diesem Zug.')
                if self.get_current_turn_info()['name'] == actor.name:
                    self.turn_action_state.update(action_used=True, attacks_left=0)
        for line in lines:
            self.logger(line)
        hit = actor is not None and self.zone_triggers(actor, 'start', rng)  # Wolken, Geisterwächter …
        hit = (actor is not None and self.hazard_turn(actor, rng)) or hit  # Schimmel, Schleim (core/game_hazards.py)
        if actor is not None and self.alive(actor):
            lines += self.breath_turn(actor)  # unter Wasser: Luft anhalten, ersticken (core/game_terrain.py)
            lines += self.chill_turn(actor, rng)  # eiskaltes Wasser: Erschöpfung nach KON-Wert Minuten
            hit = hit or combat.hp_of(actor) <= 0
        if hit:
            from core import conditions
            own = self.get_current_turn_info()['name'] == actor.name
            down = not self.alive(actor) or not conditions.can_act(actor) or (
                isinstance(actor, Character) and actor.hit_points <= 0)
            if own and down:
                self.turn_action_state.update(movement_left=0, attacks_left=0, action_used=True, bonus_used=True)
        if actor is not None and self.alive(actor):
            self.continue_casting(actor, rng)  # Wirkzeit 1 Minute: weiter wirken oder fertig
        return lines

    def end_of_turn_effects(self, actor, rng=random):
        """Zustände mit Dauer laufen am Ende des eigenen Zugs eine Runde ab; Zauberzustände erlauben einen neuen
        Rettungswurf (bei manchen kostet ein Fehlschlag TP). Liefert die beendeten Namen. Fällt dabei ein Gegner,
        steht das Ergebnis in self.end_turn_outcome ('DEFEATED' oder 'VICTORY')."""
        if actor is None:
            return []
        from core import conditions
        self.zone_triggers(actor, 'end', rng)  # Brandwolke, Flammende Kugel
        if not self.alive(actor) or self.find_object_pos(actor.name) is None:
            return []
        released = []
        for spell, (ability, dc) in conditions.repeat_saves(actor).items():
            against = tuple(e.get('key') for e in getattr(actor, 'conditions', None) or []
                            if isinstance(e, dict) and e.get('spell') == spell)
            magical = not any(e.get('poison') or e.get('spell') == 'Gackerfieber'
                              for e in conditions.entries(actor) if e.get('spell') == spell)  # Gift ist nicht magisch
            save = combat.roll_save(actor, ability, dc, rng, magical=magical,
                                    bonus=self.save_modifiers(actor, ability), against=against)
            state, names, harm = conditions.record_save(actor, spell, save['success'])
            roll = f"Rettungswurf {save['total']} gegen SG {dc}"
            if state == 'ended':
                released += names
                self.logger(f"{actor.name} widersteht {spell} ({roll}): {', '.join(names)} endet.")
            elif state == 'worse':
                released += names[:-1]
                self.logger(f"{actor.name} verfehlt den Rettungswurf gegen {spell} erneut ({roll}): {names[-1]}.")
            else:
                self.logger(f"{actor.name} bleibt unter {spell} ({roll}).")
            if harm and self.alive(actor):
                self._turn_harm(actor, spell, harm, rng)
        ended = conditions.end_of_turn(actor)
        if ended:
            self.logger(f"{actor.name}: {', '.join(ended)} endet.")
        blink = cf.effect(actor, cf.BLINK)
        if blink is not None and self.alive(actor) and conditions.can_act(actor):  # Blinzeln: W20 am Zugende
            die = rng.randint(1, 20)
            if die >= cf.BLINK_AWAY:
                blink['away'] = True
                self.logger(f'{actor.name} blinzelt auf die Ätherebene (W20: {die}) und ist bis zum nächsten Zug '
                            'unangreifbar.')
            else:
                self.logger(f'{actor.name} bleibt hier (Blinzeln, W20: {die}).')
        return released + ended

    def _confusion(self, actor, rng=random):
        """Verwirrung zu Beginn des Zugs: W10. 1–6: keine Aktion und keine Bewegung, 7–8: Nahkampfangriff auf eine
        zufällige Kreatur daneben, 9–10: normal."""
        die = rng.randint(1, 10)
        own = self.get_current_turn_info()['name'] == actor.name
        if die >= 9:
            self.logger(f'{actor.name} ist verwirrt, handelt aber normal (W10: {die}).')
            return
        if own:
            self.turn_action_state.update(action_used=True, attacks_left=0, bonus_used=True, movement_left=0)
        if die <= 6:
            self.logger(f'{actor.name} ist verwirrt und tut nichts (W10: {die}).')
            return
        here = self.find_object_pos(actor.name)
        near = [f for f in self.all_figures() if f is not actor and self.alive(f) and not cf.unreachable(f)
                and here is not None and self.find_object_pos(f.name) is not None
                and chebyshev(here, self.find_object_pos(f.name)) <= 1]
        if not near:
            self.logger(f'{actor.name} ist verwirrt und schlägt ins Leere (W10: {die}).')
            return
        victim = sorted(near, key=lambda f: f.name)[rng.randint(1, len(near)) - 1]
        self.logger(f'{actor.name} ist verwirrt und greift {victim.name} an (W10: {die}).')
        self.handle_attack(actor.name, victim.name, dm_override=True, rng=rng)

    def _turn_harm(self, figure, spell, harm, rng=random):
        """Schaden durch einen misslungenen neuen Rettungswurf (Phantastischer Mörder, Seltsam, Schwarze Tentakel)."""
        dice, kind = harm
        amount = max(0, combat.roll(dice, rng))
        amount, note = combat.adjust_damage(figure, amount, kind, True)
        dealt = combat.apply_damage(figure, amount)
        hurt = dealt['damage'] + dealt['absorbed']
        notes = ', '.join(n for n in (note, f"{dealt['absorbed']} von temporären TP" if dealt['absorbed'] else '') if n)
        detail = ', '.join(n for n in (kind, notes) if n)
        self.logger(f"{figure.name} erleidet durch {spell} {hurt} Schaden" + (f' ({detail})' if detail else '') + '.')
        if hurt:
            self.after_damage(figure, hurt, rng)
        if isinstance(figure, Enemy) and figure.hp <= 0:
            caster = next((e.get('by') for e in getattr(figure, 'conditions', None) or []
                           if isinstance(e, dict) and e.get('spell') == spell and e.get('by')), None)
            self.on_kill(self.get_character_or_enemy_by_name(caster) if caster else None, figure)
            self.end_turn_outcome = self.handle_character_death(figure.name)
        return hurt

    def tick_round(self):
        """Neue Runde: Tränke, Kampfrausch und andere Wirkungen auf Zeit laufen ab, ebenso Konzentration und
        Zauberlicht auf der Karte."""
        from core import light
        from core import conditions
        for character in self.all_characters():
            ended = items.tick(character, 1)
            if ended:
                character.refresh_item_effects()
                conditions.cap_hit_points(character)  # Beistand endet
                self.logger(f"{character.name}: {', '.join(ended)} endet.")
        for enemy in self.enemies:  # Fackeln und Zauber auf Gegnern und NPCs
            if getattr(enemy, 'active_effects', None):
                ended = items.tick(enemy, 1)
                if ended:
                    conditions.cap_hit_points(enemy)
                    self.logger(f"{enemy.name}: {', '.join(ended)} endet.")
        ended = light.tick_map_lights(self.map_data)
        from core import zones
        ended += zones.tick_zones(self.map_data)
        if ended:
            self.logger(f"Karte: {', '.join(ended)} endet.")
        self.tick_concentration()
        self.weather_round()  # Wind und Regen: Fackeln erlöschen, Wolken verwehen (core/game_terrain.py)

    # -- Beute ---------------------------------------------------------------------------
    def drop_loot(self, enemy, pos, rng=random):
        """Beute eines besiegten Gegners als Beutehaufen auf sein Feld (oder ein freies Nachbarfeld)."""
        contents = loot.enemy_loot(enemy, rng)
        if loot.is_empty(contents) or pos is None:
            return None
        tiles = (self.map_data or {}).get('tiles') or {}
        candidates = [pos] + [(pos[0] + dr, pos[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dr or dc]
        for spot in candidates:
            tile = tiles.get(spot)
            if not isinstance(tile, dict) or tile.get('type') == 'Wall':
                continue
            furniture = tile.get('furniture')
            if furniture is None:
                tile['furniture'] = {'type': loot.LOOT_PILE, 'is_mimic': False, 'contents': contents}
                return spot
            if isinstance(furniture, dict) and furniture.get('type') == loot.LOOT_PILE:
                furniture['contents'] = loot.merge(furniture.get('contents'), contents)
                return spot
        return None

    def party_level(self):
        levels = [int(getattr(c, 'level', 1) or 1) for c in self.all_characters()]
        return max(1, round(sum(levels) / len(levels))) if levels else 1

    def open_container(self, pos, rng=random):
        """Füllt ein Möbelstück ohne festgelegten Inhalt beim ersten Öffnen mit passender Zufallsbeute."""
        tile = ((self.map_data or {}).get('tiles') or {}).get(pos)
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        if not isinstance(furniture, dict) or 'contents' in furniture or furniture.get('is_mimic'):
            return None
        kind = item_key(furniture.get('type'))
        if kind not in AUTO_FILL:
            return None
        furniture['contents'] = loot.container_loot(kind, self.party_level(), rng)
        return furniture['contents']

    def take_loot(self, actor_name, pos, *, dm_override=False):
        """Inhalt eines Behälters oder Beutehaufens an einen Helden geben. Liefert (ok, Meldung)."""
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return False, 'Nur Helden können Beute aufnehmen.'
        tile = ((self.map_data or {}).get('tiles') or {}).get(pos)
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        if not isinstance(furniture, dict):
            return False, 'Hier ist nichts.'
        here = self.find_object_pos(actor_name)
        if not dm_override and (here is None or chebyshev(here, pos) > 1):
            return False, 'Zu weit entfernt.'
        from core import objects
        if objects.locked(tile, actor_name):
            return False, f'{objects.label_of(tile)}: verschlossen.'
        contents = loot.normalize_contents(furniture.get('contents'))
        if loot.is_empty(contents):
            if furniture.get('type') == loot.LOOT_PILE:
                tile['furniture'] = None
            return False, 'Leer.'
        text = loot.take_all(actor, contents)
        actor.refresh_item_effects()
        if furniture.get('type') == loot.LOOT_PILE:
            tile['furniture'] = None
        else:
            furniture['contents'] = loot.empty()
        self.logger(f'{actor_name} nimmt: {text}.')
        return True, f'{actor_name} nimmt: {text}.'
