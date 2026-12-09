"""Spielzüge mit Fähigkeiten: Gegenstandsaktionen, Spezialangriffe der Gegner, Beute und Fraktionen.

Mixin für core.game_manager.GameManager (reine Logik, ohne Kivy).
"""
import random

from core import class_features as cf
from core import combat, items, loot, race_traits
from core.character import Character
from core.enemy import ALLY, FOE, NEUTRAL, Enemy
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
            if pos is not None and pos in tiles:
                out.append((figure, pos))
        return out

    def _area_in_sight(self, origin, target_pos, area):
        """Felder einer Fläche, die die Wirkung erreicht: Wände und geschlossene Türen schirmen ab."""
        md = self.map_data or {}
        tiles = combat.area_tiles(origin, target_pos, area, md.get('rows', 0), md.get('cols', 0))
        shape = (area or {}).get('shape', 'ziel')
        center = tuple(target_pos) if shape in ('kugel', 'wuerfel', 'ziel') else tuple(origin)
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
        targets = [(f, p) for f, p in self.figures_at(tiles) if f.name != actor_name or area.get('shape') == 'ziel']
        kind = ability.get('kind')
        if area.get('shape', 'ziel') == 'ziel':
            targets = [(f, p) for f, p in targets if p == target_pos]
            if not targets:
                return {'success': False, 'reason': 'Auf dem Zielfeld steht keine Figur.'}
            if kind in ('heal', 'stabilize') and self.side_of(targets[0][0]) != self.side_of(
                    self.get_character_or_enemy_by_name(actor_name)):
                return {'success': False, 'reason': 'Heilung nur für die eigene Seite.'}
        actor = self.get_character_or_enemy_by_name(actor_name)
        side = ability.get('side')
        if side in ('foes', 'allies') and actor is not None:
            targets = [(f, p) for f, p in targets
                       if (self.is_opponent(actor, f) if side == 'foes' else self.side_of(f) == self.side_of(actor))]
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
        source = target_pos if area.get('shape') in ('kugel', 'wuerfel') else origin  # Ursprung der Fläche
        shelter = (lambda pos: cover_bonus(md, source, pos)) if md.get('tiles') else None
        modes = (lambda figure: self.light_modes(actor, figure)) if md.get('tiles') else None
        results = combat.resolve(actor, ability, targets, rng, attack_bonus=attack_bonus,
                                 spell=bool(ability.get('spell')), origin=origin, save_mods=self.save_modifiers,
                                 sees=sees, cover=shelter, modes=modes)
        defeated, victory = [], False
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if figure is not None and entry.get('damage'):
                self.after_damage(figure, entry['damage'], rng)  # Helden: Konzentration u. a.; alle: aufwachen
            if isinstance(figure, Enemy) and figure.hp <= 0:
                self.on_kill(actor, figure)
                outcome = self.handle_character_death(figure.name)
                entry['defeated'] = True
                defeated.append(figure.name)
                victory = victory or outcome == 'VICTORY'
            elif isinstance(figure, Character) and figure.hit_points <= 0 and entry.get('damage'):
                entry['incapacitated'] = True
        text = combat.describe_results(f'{actor_name} – {source_name}', results)
        if log:
            self.logger(text)
        return {'success': True, 'name': source_name, 'actor': actor_name, 'results': results,
                'tiles': sorted(tiles), 'origin': origin, 'target': target_pos, 'text': text,
                'defeated': defeated, 'combat_result': 'VICTORY' if victory else None,
                'damage_type': ability.get('type', '')}

    # -- Gegenstandsaktionen der Helden ------------------------------------------------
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
    def cast_spell_action(self, actor_name, spell_name, slot_level, target_pos, *, dm_override=False, rng=random,
                          metamagic=None, twin_pos=None):
        """Kampfzauber im eigenen Zug wirken: verbraucht Aktion (oder Bonusaktion) und den Zauberplatz.

        ``metamagic``: Schlüssel aus core.subclasses.METAMAGIC (Zauberer); ``twin_pos``: zweites Ziel (Doppelt)."""
        from core import conditions, spells
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return {'success': False, 'reason': 'Nur Helden wirken Zauber über die Karte.'}
        if not isinstance(spell_name, str) or spell_name not in spells.known(actor):
            return {'success': False, 'reason': 'Dieser Zauber ist dem Charakter nicht bekannt.'}
        effect = spells.EFFECTS.get(spell_name)
        level = spells.spell_level(spell_name)
        if effect is None or level is None:
            return {'success': False, 'reason': 'Dieser Zauber hat auf der Karte keine Wirkung. Nutze ihn im Charakterbogen.'}
        if level == 0:
            slot_level = 0
        elif slot_level not in spells.free_slot_levels(actor, spell_name):
            return {'success': False, 'reason': 'Kein freier Zauberplatz auf diesem Grad.'}
        if actor.hit_points <= 0 and not dm_override:
            return {'success': False, 'reason': 'Bei 0 TP kann die Figur nicht handeln.'}
        if not dm_override and not conditions.can_act(actor):
            return {'success': False, 'reason': f"{actor_name} kann nicht handeln ({', '.join(conditions.labels(actor, False))})."}
        if cf.wild_shape(actor) and cf.level_in(actor, cf.DRUID) < 18:
            return {'success': False, 'reason': 'In Tiergestalt kannst du nicht zaubern (erst ab Druidenstufe 18).'}
        meta, cost, problem = self._metamagic_check(actor, spell_name, effect, level, slot_level, metamagic,
                                                    target_pos, twin_pos)
        if problem:
            return {'success': False, 'reason': problem}
        bonus = bool(effect.get('bonus')) or meta == 'quickened'
        ruled = not dm_override and bool(self.initiative_order)
        if ruled:
            if actor_name != self.get_current_turn_info()['name']:
                return {'success': False, 'reason': 'Diese Figur ist nicht am Zug.'}
            if bonus and self.turn_action_state.get('bonus_used'):
                return {'success': False, 'reason': 'Die Bonusaktion ist in diesem Zug schon verbraucht.'}
            if not bonus and not self.action_ready():
                return {'success': False, 'reason': 'Keine Aktion mehr übrig.'}
            slowed = self.slowed_problem(actor, cf.BONUS if bonus else cf.ACTION)
            if slowed:
                return {'success': False, 'reason': slowed}
        try:
            action = spells.build(actor, spell_name, slot_level)
        except ValueError as exc:
            return {'success': False, 'reason': str(exc)}
        once = self._spell_features(actor, spell_name, level, slot_level, action)
        rounds = int(effect.get('rounds', 0) or 0)
        if meta:
            rounds = self._metamagic_apply(actor, meta, action, target_pos, rounds)
            if meta == 'twinned':
                origin = self.find_object_pos(actor_name)
                if not combat.in_range(origin, tuple(twin_pos), action):
                    return {'success': False, 'reason': 'Doppelter Zauber: zweites Ziel außer Reichweite.'}
        if effect.get('self'):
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
        special = effect.get('kind') in ('sleep', 'buff', 'temp', 'teleport', 'mark', 'light', 'darkness')
        if special:  # Schlaf, Verstärkungen, Teleport …: eigene Zielwahl, kein Wurf gegen die Ziele
            if effect['kind'] in ('light', 'darkness'):
                outcome = self._light_target(actor, effect, action, target_pos)
            elif effect['kind'] == 'teleport':
                outcome = self._teleport_spell(actor, action, target_pos)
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
            self.start_concentration(actor, spell_name, rounds or spells.MINUTE * (2 if meta == 'extended' else 1))
        if effect.get('kind') == 'buff':  # nach dem Konzentrationsbeginn, sonst endet die neue Wirkung gleich wieder
            extra = {'heroism': {'temp': max(0, int(action.get('mod', 0) or 0))},
                     'magic_weapon': {'bonus': int(action.get('weapon_bonus', 1))}}.get(effect['buff'], {})
            # eine Runde länger als die Konzentration: deren Ende räumt auf (Lethargie nach Hast)
            lasting = (rounds or spells.MINUTE) + (1 if spell_name in spells.CONCENTRATION else 0)
            for entry in results:
                figure = self.get_character_or_enemy_by_name(entry['name'])
                if figure is not None and not str(entry.get('note', '')).startswith('keine Wirkung'):
                    cf.add_spell_buff(figure, effect['buff'], spell_name, actor_name, lasting, **extra)
        if effect.get('kind') == 'mark':
            cf.add_spell_buff(actor, effect['buff'], spell_name, actor_name, (rounds or spells.MINUTE) + 1,
                              target=results[0]['name'])
        if effect.get('kind') in ('light', 'darkness'):  # nach dem Konzentrationsbeginn (wie Verstärkungen)
            self._place_light(actor, spell_name, effect, outcome, results, max(level, slot_level or 0), rounds)
        applied = []
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if (figure is None or not effect.get('conditions') or entry.get('saved') is not False
                    or entry.get('note') == 'keine Wirkung' or not self.alive(figure)):
                continue
            keys = [k for k in effect['conditions'] if not self.condition_blocked(figure, k)]
            if not keys:
                entry['note'] = 'keine Wirkung (' + self.condition_blocked(figure, effect['conditions'][0]) + ')'
                continue
            for key in keys:
                repeat = effect.get('repeat') and key != 'prone'
                conditions.add_from_spell(figure, key, rounds, spell_name,
                                          action['save'] if repeat else None, action['dc'] if repeat else None,
                                          by=actor_name if spell_name in spells.CONCENTRATION else None)
            entry['conditions'] = [conditions.name(k) for k in keys]
            applied.append(entry['name'])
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
        if level:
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
        text = self._spell_text(actor_name, title, results, effect, drained) + missed
        if 'pool' in outcome:
            text = text[:-1] + f" (Schlaf-Würfel: {outcome['pool']} TP)."
        self.logger(text)
        return dict(outcome, results=results, defeated=defeated, text=text, name=title,
                    combat_result='VICTORY' if victory else None, conditions=applied)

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
                    or effect.get('self') or kind in ('temp', 'teleport', 'mark', 'light', 'darkness'):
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
            action['heightened'] = here[0][0].name if here else ''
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
    def _spell_text(actor_name, title, results, effect, drained):
        if effect.get('kind') == 'buff':
            names = ', '.join(r['name'] + (f" ({r['note']})" if str(r.get('note', '')).startswith('keine Wirkung')
                                           else '') for r in results)
            return f"{actor_name} – {title}: {names} ({cf.SPELL_BUFFS[effect['buff']][1]})."
        if effect.get('kind') in ('temp', 'teleport', 'mark', 'light', 'darkness'):
            return f"{actor_name} – {title}: {results[0]['note']}."
        if effect.get('kind') == 'sleep':
            parts = [f"{r['name']}: {r['note']}" for r in results]
            return f'{actor_name} – {title}: ' + ('; '.join(parts) if parts else 'niemand betroffen') + '.'
        if not effect.get('conditions'):
            text = combat.describe_results(f'{actor_name} – {title}', results)
        else:
            parts = []
            for r in results:
                if r.get('conditions'):
                    parts.append(f"{r['name']}: {', '.join(r['conditions'])}")
                elif r.get('note') == 'keine Wirkung':
                    parts.append(f"{r['name']}: keine Wirkung")
                else:
                    parts.append(f"{r['name']} widersteht")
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
                        or chebyshev(origin, pos) > reach or not line_of_sight(md, origin, pos)):
                    continue
                allies.append((chebyshev(pos, target_pos), figure.name, figure, pos))
            if not allies:
                return {'success': False, 'reason': 'Kein Verbündeter in Reichweite.'}
            name = cf.SPELL_BUFFS[effect['buff']][0]
            chosen = sorted(allies, key=lambda a: (a[0], a[1]))[:max(1, int(action.get('targets', 1)))]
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
            sleepers = []
            for figure, pos in self.figures_at(tiles):
                if not self.alive(figure) or conditions.has(figure, 'unconscious'):
                    continue
                if (combat.creature_type(figure) in (action.get('not_vs') or ()) or race_traits.ignores_magic_sleep(figure)
                        or self.condition_blocked(figure, 'charmed')):
                    results.append({'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0,
                                    'note': 'keine Wirkung'})
                    continue
                sleepers.append((combat.hp_of(figure), figure.name, figure, pos))
            left = pool
            for hp, _n, figure, pos in sorted(sleepers, key=lambda s: (s[0], s[1])):
                entry = {'name': figure.name, 'pos': pos, 'damage': 0, 'healed': 0}
                if hp <= left:
                    left -= hp
                    conditions.add_from_spell(figure, 'unconscious', rounds or 10, spell_name)
                    conditions.add(figure, 'prone')
                    entry['note'] = 'schläft ein'
                    entry['conditions'] = [conditions.name('unconscious')]
                else:
                    left = -1  # wer mehr TP hat, bleibt wach; alle danach auch
                    entry['note'] = 'bleibt wach'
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
        if not line_of_sight(md, origin, target_pos):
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
            here = [f for f, _p in self.figures_at([target_pos])]
            if here and self.is_opponent(actor, here[0]):
                return {'success': False, 'reason': 'Licht nur auf eine Figur der eigenen Seite oder ein freies Feld.'}
            holder = here[0].name if here else None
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
            radius = int(effect.get('radius', 3))
            entry = light.add_map_light(md, pos, radius, 0, dark=True, spell=spell_name, by=actor.name, level=level,
                                        rounds=lasting)
            note = f'magische Dunkelheit im Umkreis von {light.meters(radius)}'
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
        target = here[0]
        if not self.is_opponent(actor, target):
            return {'success': False, 'reason': 'Bitte eine gegnerische Kreatur markieren.'}
        if chebyshev(origin, target_pos) > int(action.get('range', 18) or 18):
            return {'success': False, 'reason': 'Ziel außer Reichweite.'}
        if not line_of_sight(md, origin, target_pos):
            return {'success': False, 'reason': 'No line of sight.'}
        return self._spell_result(actor, [{'name': target.name, 'pos': target_pos, 'damage': 0, 'healed': 0,
                                           'note': f'{target.name} ist markiert (+1W6 Schaden mit Waffen)'}],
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
        for line in lines:
            self.logger(line)
        return lines

    def end_of_turn_effects(self, actor):
        """Zustände mit Dauer laufen am Ende des eigenen Zugs eine Runde ab. Liefert die beendeten Namen."""
        if actor is None:
            return []
        from core import conditions
        released = []
        for spell, (ability, dc) in conditions.repeat_saves(actor).items():
            against = tuple(e.get('key') for e in getattr(actor, 'conditions', None) or []
                            if isinstance(e, dict) and e.get('spell') == spell)
            save = combat.roll_save(actor, ability, dc, magical=True, bonus=self.save_modifiers(actor, ability),
                                    against=against)
            if save['success']:
                names = conditions.end_spell(actor, spell)
                released += names
                self.logger(f"{actor.name} widersteht {spell} (Rettungswurf {save['total']} gegen SG {dc}): "
                            f"{', '.join(names)} endet.")
            else:
                self.logger(f"{actor.name} bleibt unter {spell} (Rettungswurf {save['total']} gegen SG {dc}).")
        ended = conditions.end_of_turn(actor)
        if ended:
            self.logger(f"{actor.name}: {', '.join(ended)} endet.")
        return released + ended

    def tick_round(self):
        """Neue Runde: Tränke, Kampfrausch und andere Wirkungen auf Zeit laufen ab, ebenso Konzentration und
        Zauberlicht auf der Karte."""
        from core import light
        for character in self.all_characters():
            ended = items.tick(character, 1)
            if ended:
                character.refresh_item_effects()
                self.logger(f"{character.name}: {', '.join(ended)} endet.")
        for enemy in self.enemies:  # Fackeln und Zauber auf Gegnern und NPCs
            if getattr(enemy, 'active_effects', None):
                ended = items.tick(enemy, 1)
                if ended:
                    self.logger(f"{enemy.name}: {', '.join(ended)} endet.")
        ended = light.tick_map_lights(self.map_data)
        if ended:
            self.logger(f"Karte: {', '.join(ended)} endet.")
        self.tick_concentration()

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
