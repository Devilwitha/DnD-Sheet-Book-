"""Spielzüge mit Fähigkeiten: Gegenstandsaktionen, Spezialangriffe der Gegner, Beute und Fraktionen.

Mixin für core.game_manager.GameManager (reine Logik, ohne Kivy).
"""
import random

from core import combat, items, loot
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
        attack_bonus = 0
        if ability.get('improvised') and actor is not None:
            attack_bonus = (actor.abilities.get('Geschicklichkeit', 10) - 10) // 2 if isinstance(actor, Character) else 0
        if isinstance(actor, Character) and kind == 'heal' and 'mod' not in ability:
            from core.rules import spellcasting_ability
            ability = dict(ability, mod=(actor.abilities.get(spellcasting_ability(actor) or 'Weisheit', 10) - 10) // 2)
        results = combat.resolve(actor, ability, targets, rng, attack_bonus=attack_bonus,
                                 spell=bool(ability.get('spell')), origin=origin, save_mods=self.save_modifiers)
        defeated, victory = [], False
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if isinstance(figure, Character) and entry.get('damage'):
                self.after_damage(figure, entry['damage'], rng)
            if isinstance(figure, Enemy) and figure.hp <= 0:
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
        if not dm_override and self.initiative_order:
            self.spend_action()
        return outcome

    # -- Zauber der Helden ---------------------------------------------------------------
    def cast_spell_action(self, actor_name, spell_name, slot_level, target_pos, *, dm_override=False, rng=random):
        """Kampfzauber im eigenen Zug wirken: verbraucht Aktion (oder Bonusaktion) und den Zauberplatz."""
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
        bonus = bool(effect.get('bonus'))
        ruled = not dm_override and bool(self.initiative_order)
        if ruled:
            if actor_name != self.get_current_turn_info()['name']:
                return {'success': False, 'reason': 'Diese Figur ist nicht am Zug.'}
            if bonus and self.turn_action_state.get('bonus_used'):
                return {'success': False, 'reason': 'Die Bonusaktion ist in diesem Zug schon verbraucht.'}
            if not bonus and not self.action_ready():
                return {'success': False, 'reason': 'Keine Aktion mehr übrig.'}
        try:
            action = spells.build(actor, spell_name, slot_level)
        except ValueError as exc:
            return {'success': False, 'reason': str(exc)}
        if not spells.needs_target(spell_name) or target_pos is None:
            target_pos = target_pos if target_pos is not None else self.find_object_pos(actor_name)
        title = spell_name + (f' (Grad {slot_level})' if level and slot_level > level else '')
        outcome, results, defeated, victory = None, [], [], False
        for beam in range(max(1, action.pop('beams', 1))):
            step = self._resolve_ability(actor_name, action, target_pos, title, rng, log=False)
            if not step.get('success'):
                if beam == 0:
                    return step
                break  # Ziel schon besiegt: übrige Strahlen verfallen
            outcome = outcome or step
            results += step['results']
            defeated += step['defeated']
            victory = victory or step.get('combat_result') == 'VICTORY'
        if spell_name in spells.CONCENTRATION:  # vor den Zuständen: ein alter Konzentrationszauber endet zuerst
            self.start_concentration(actor, spell_name, int(effect.get('rounds', 0) or spells.MINUTE))
        applied = []
        for entry in results:
            figure = self.get_character_or_enemy_by_name(entry['name'])
            if (figure is None or not effect.get('conditions') or entry.get('saved') is not False
                    or entry.get('note') == 'keine Wirkung' or not self.alive(figure)):
                continue
            for key in effect['conditions']:
                repeat = effect.get('repeat') and key != 'prone'
                conditions.add_from_spell(figure, key, int(effect.get('rounds', 0)), spell_name,
                                          action['save'] if repeat else None, action['dc'] if repeat else None,
                                          by=actor_name if spell_name in spells.CONCENTRATION else None)
            entry['conditions'] = [conditions.name(k) for k in effect['conditions']]
            applied.append(entry['name'])
        drained = 0
        if effect.get('drain'):
            drained = combat.heal(actor, sum(r.get('damage', 0) for r in results) // 2)
        if level:
            key = str(slot_level)
            actor.current_spell_slots[key] = actor.current_spell_slots.get(key, 0) - 1
        if ruled:
            if bonus:
                self.turn_action_state['bonus_used'] = True
            else:
                self.spend_action()
        text = self._spell_text(actor_name, title, results, effect, drained)
        self.logger(text)
        return dict(outcome, results=results, defeated=defeated, text=text, name=title,
                    combat_result='VICTORY' if victory else None, conditions=applied)

    @staticmethod
    def _spell_text(actor_name, title, results, effect, drained):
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
            save = combat.roll_save(actor, ability, dc, magical=True, bonus=self.save_modifiers(actor, ability))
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
        """Neue Runde: Tränke, Kampfrausch und andere Wirkungen auf Zeit laufen ab, ebenso Konzentration."""
        for character in self.all_characters():
            ended = items.tick(character, 1)
            if ended:
                character.refresh_item_effects()
                self.logger(f"{character.name}: {', '.join(ended)} endet.")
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
