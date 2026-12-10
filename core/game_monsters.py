"""Gegner kämpfen nach ihrem Werteblock (SRD 5.1).

Zusatzwirkungen   Angriffe mit 'on_hit' packen (Rettungswurf auf Stärke gegen den Befreiungs-SG am Ende jedes Zugs,
                  oft zusätzlich festgesetzt), lähmen, vergiften, verängstigen oder stoßen um, meist nach einem
                  misslungenen Rettungswurf. 'extra' ist Zusatzschaden (Feuer beim Biss eines roten Drachen).
Präsenz           Furchterregende Präsenz (Drachen): Zu Beginn des eigenen Zugs würfelt jeder Gegner in Reichweite,
                  der den Drachen sieht, einen Weisheitsrettungswurf oder ist 1 Minute verängstigt. Jeder würfelt nur
                  einmal im Kampf.
Legendäre Aktionen Am Ende des Zugs einer anderen Figur nutzt die Kreatur eine legendäre Aktion (meist 3 Punkte je
                  Runde): Schwanzangriff, Flügelschlag, Zaubertrick … Die Punkte kommen zu Beginn ihres Zugs zurück.
Zauberwirken      Zauberkundige Gegner (Magier, Lich, Priester …) wirken ihre Schadens- und Heilzauber mit den
                  Zauberplätzen aus dem Werteblock, wenn das mehr bringt als ihre Waffen.
Gegenzauber       Wird ein Zauber ab Grad 3 gewirkt, kontert ihn ein Gegner der anderen Seite mit Gegenzauber, wenn er
                  ihn kennt, einen Platz ab Grad 3 frei hat, die Reaktion noch hat und den Zaubernden in 18 m sieht.
                  Ist der Zauber höher als der Platz, entscheidet ein Wurf mit dem Zauberattribut gegen SG 10 + Grad.

Mixin für core.game_manager.GameManager (ohne Kivy).
"""
import random
import re

from core import combat, conditions
from core import class_features as cf
from core.character import Character
from core.enemy import NEUTRAL, Enemy
from utils.map_actions import chebyshev
from utils.visibility import line_of_sight

COUNTER_RANGE = 12  # Felder (18 m)
COUNTER_MIN = 3  # Gegenzauber erst gegen Zauber ab Grad 3, damit die Plätze nicht verpuffen
COUNTER_SPELL = 'Gegenzauber'
LEGENDARY_POINTS = 3
HIT_CHANCE = 0.65


def average(dice):
    """Durchschnitt eines Würfelausdrucks wie '2d6+3' (0 bei Unsinn)."""
    total = 0.0
    for sign, count, sides, flat in re.findall(r'([+-]?)\s*(?:(\d+)d(\d+)|(\d+))', str(dice or '')):
        value = int(count) * (int(sides) + 1) / 2 if sides else int(flat or 0)
        total += -value if sign == '-' else value
    return max(0.0, total)


def spared(figure, kinds):
    """Ausnahmen wie „außer Elfen und Untoten“ (Ghul)."""
    if not kinds:
        return False
    if isinstance(figure, Character):
        race = str(getattr(figure, 'race', '') or '').casefold()
        return 'elf' in kinds and race.startswith('elf')
    return combat.creature_type(figure) in kinds


def caster_level_proficiency(level):
    return 2 + max(0, int(level or 1) - 1) // 4


class MonsterRules:
    # -- Zusatzwirkungen beim Treffer ----------------------------------------------------------
    def apply_on_hit(self, attacker, target, info, rng=random):
        """Zustände aus 'on_hit' nach einem Treffer. Liefert Notizen für die Würfelzeile."""
        notes = []
        effects = [e for e in (info.get('on_hit') or []) if isinstance(e, dict)]
        if not effects or not self.alive(target) or (isinstance(target, Character) and target.hit_points <= 0):
            return notes
        from utils.enemy_catalog import attack_label
        label = f"{attack_label(info.get('name'))} ({attacker.name})"[:60]
        for effect in effects:
            key = effect.get('condition')
            if key not in conditions.CONDITIONS or spared(target, effect.get('spare')):
                continue
            blocked = self.condition_blocked(target, key)
            name = conditions.name(key)
            if blocked:
                notes.append(f'{name} wirkt nicht ({blocked})')
                continue
            if key == 'grappled':
                escape = int(effect.get('escape', 10) or 10)
                conditions.add_from_spell(target, 'grappled', 0, label, 'Stärke', escape, by=attacker.name)
                text = f'gepackt (Befreien: Stärke SG {escape} am Zugende)'
                if effect.get('restrain') and not self.condition_blocked(target, 'restrained'):
                    conditions.add_from_spell(target, 'restrained', 0, label, 'Stärke', escape, by=attacker.name)
                    text = f'gepackt und festgesetzt (Befreien: Stärke SG {escape} am Zugende)'
                notes.append(text)
                continue
            ability, dc = effect.get('save'), int(effect.get('dc', 10) or 10)
            if ability:
                save = combat.roll_save(target, ability, dc, rng, bonus=self.save_modifiers(target, ability),
                                        against=(key,))
                roll = f"{ability}-Rettungswurf {save['total']} gegen SG {dc}"
                if save['success']:
                    notes.append(f'{roll}: nicht {name.lower()}')
                    continue
            else:
                roll = ''
            rounds = int(effect.get('rounds', 0) or 0)
            if key == 'prone':
                conditions.add(target, 'prone')
            elif effect.get('repeat') and ability:
                conditions.add_from_spell(target, key, rounds or 10, label, ability, dc, by=attacker.name)
            else:
                conditions.add_from_spell(target, key, rounds or 10, label, by=attacker.name)
            notes.append(f'{roll}: {name.lower()}' if roll else name.lower())
        return notes

    def tidy_grapples(self, figure):
        """Packen endet, wenn der Packende nicht mehr daneben steht, fällt oder nicht handeln kann."""
        if figure is None:
            return []
        here = self.find_object_pos(figure.name)
        loose = set()  # (Quelle, Packender) der Griffe, die enden
        for entry in conditions.entries(figure):
            if entry.get('key') != 'grappled' or not entry.get('by'):
                continue
            holder = self.get_character_or_enemy_by_name(entry['by'])
            there = self.find_object_pos(entry['by']) if holder is not None else None
            if (holder is None or there is None or here is None or not self.alive(holder)
                    or not conditions.can_act(holder) or chebyshev(here, there) > 2):
                loose.add((entry.get('spell'), entry['by']))
        kept, ended = [], []
        for entry in conditions.entries(figure):  # festgesetzt durch denselben Griff endet mit (Würgeschlange)
            if entry.get('key') in ('grappled', 'restrained') and (entry.get('spell'), entry.get('by')) in loose:
                ended.append(entry)
            else:
                kept.append(entry)
        if ended:
            figure.conditions = conditions.normalize(kept)
            self.logger(f'{figure.name} ist wieder frei.')
        return ended

    # -- Furchterregende Präsenz ----------------------------------------------------------------
    def frightful_presence(self, enemy, rng=random):
        info = getattr(enemy, 'presence', None)
        origin = self.find_object_pos(getattr(enemy, 'name', ''))
        if not isinstance(info, dict) or origin is None or not self.alive(enemy) or not conditions.can_act(enemy):
            return []
        used = dict(getattr(enemy, 'special_used', None) or {})
        dc, reach = int(info.get('dc', 10)), int(info.get('range', 24))
        label = f'Furchterregende Präsenz ({enemy.name})'[:60]
        rows = []
        for other in sorted(self.all_figures(), key=lambda f: f.name):
            pos = self.find_object_pos(other.name)
            key = f'presence:{other.name}'[:60]
            if (pos is None or not self.alive(other) or not self.is_opponent(enemy, other) or used.get(key)
                    or chebyshev(origin, pos) > reach or not self.figure_sees(other, enemy)):
                continue
            used[key] = 1
            blocked = self.condition_blocked(other, 'frightened')
            if blocked:
                rows.append(f'{other.name} lässt sich nicht einschüchtern ({blocked})')
                continue
            save = combat.roll_save(other, 'Weisheit', dc, rng, bonus=self.save_modifiers(other, 'Weisheit'),
                                    against=('frightened',))
            if save['success']:
                rows.append(f"{other.name} widersteht (Weisheit {save['total']} gegen SG {dc})")
            else:
                conditions.add_from_spell(other, 'frightened', 10, label, 'Weisheit', dc, by=enemy.name)
                rows.append(f"{other.name} ist verängstigt (Weisheit {save['total']} gegen SG {dc})")
        enemy.special_used = used
        if not rows:
            return []
        text = f"{enemy.name}: Furchterregende Präsenz! " + '; '.join(rows) + '.'
        self.logger(text)
        return [{'type': 'note', 'name': enemy.name, 'reason': text}]

    # -- Zauberplätze der Gegner -----------------------------------------------------------------
    @staticmethod
    def _used(enemy):
        return dict(getattr(enemy, 'special_used', None) or {})

    def monster_slots(self, enemy):
        """{Grad: freie Plätze}."""
        sc = getattr(enemy, 'spellcasting', None) or {}
        used = self._used(enemy)
        out = {}
        for key, count in (sc.get('slots') or {}).items():
            level = int(key)
            out[level] = max(0, int(count) - int(used.get(f'slot:{level}', 0)))
        return out

    def monster_slot_for(self, enemy, level):
        """Niedrigster freier Platz ab ``level`` (Zaubertricks und angeborene Zauber: 0), sonst None."""
        if level <= 0:
            return 0
        free = [lv for lv, left in self.monster_slots(enemy).items() if lv >= level and left > 0]
        return min(free) if free else None

    def monster_spell_ready(self, enemy, entry):
        if entry.get('innate'):
            per_day = entry.get('per_day')
            return not per_day or self._used(enemy).get(f"day:{entry['name']}"[:60], 0) < per_day
        return self.monster_slot_for(enemy, int(entry.get('level', 0))) is not None

    def monster_pay(self, enemy, entry):
        """Platz oder Tagesnutzung verbrauchen. Liefert den Grad."""
        used = self._used(enemy)
        level = int(entry.get('level', 0))
        if entry.get('innate'):
            if entry.get('per_day'):
                key = f"day:{entry['name']}"[:60]
                used[key] = min(9, used.get(key, 0) + 1)
            enemy.special_used = used
            return level
        slot = self.monster_slot_for(enemy, level)
        if slot:
            used[f'slot:{slot}'] = min(9, used.get(f'slot:{slot}', 0) + 1)
            enemy.special_used = used
        return slot or level

    def monster_spells(self, enemy, cantrips_only=False):
        sc = getattr(enemy, 'spellcasting', None) or {}
        out = [e for e in sc.get('spells') or [] if isinstance(e, dict)]
        return [e for e in out if not cantrips_only or int(e.get('level', 0)) == 0]

    def monster_spell_action(self, enemy, entry):
        """Fähigkeit für _resolve_ability mit den Werten aus dem Werteblock, oder None."""
        from core import spells
        sc = getattr(enemy, 'spellcasting', None) or {}
        level = int(sc.get('level', 1) or 1)
        dc = int(entry.get('dc', 10))
        bonus = int(entry.get('to_hit', dc - 8))
        mod = max(0, dc - 8 - caster_level_proficiency(level))
        spell_level = spells.spell_level(entry['name']) or 0
        try:
            return spells.build(None, entry['name'], spell_level, numbers=(bonus, dc, mod), caster_level=level)
        except (ValueError, TypeError):
            return None

    # -- Auswahl -----------------------------------------------------------------------------------
    def _opponents_seen(self, enemy):
        out = []
        for other, pos in self._opponents_on_map(enemy):
            if self.figure_sees(enemy, other):
                out.append((other, pos))
        return out

    def _aim_score(self, enemy, origin, action, value):
        """(Wert, Zielfeld) der besten Zielwahl für eine Fähigkeit mit Fläche oder Einzelziel."""
        md = self.map_data or {}
        area = action.get('area') or {'shape': 'ziel', 'size': 1}
        best = None
        for other, pos in self._opponents_seen(enemy):
            if not combat.in_range(origin, pos, action):
                continue
            if self._needs_sight(area) and not line_of_sight(md, origin, pos):
                continue
            if area.get('shape', 'ziel') == 'ziel':
                foes, friends = 1, 0
            else:
                hit = [f for f, _p in self.figures_at(self._area_in_sight(origin, pos, area))
                       if f.name != enemy.name]
                foes = sum(1 for f in hit if self.is_opponent(enemy, f))
                kind = action.get('type')  # Verbündete, denen der Schaden nichts tut, stören nicht (Feuerball, Drache)
                friends = sum(1 for f in hit if not self.is_opponent(enemy, f)
                              and not (kind and kind in combat.defenses(f, True)[1]))
            score = value * (foes - 2 * friends)
            if foes and (best is None or score > best[0]):
                best = (score, pos)
        return best

    def best_monster_spell(self, enemy, origin, cantrips_only=False):
        """(Wert, Eintrag, Zielfeld) des lohnendsten Zaubers, oder None."""
        from core import spells
        best = None
        for entry in self.monster_spells(enemy, cantrips_only):
            name = entry['name']
            effect = spells.EFFECTS.get(name) or {}
            kind = effect.get('kind')
            if kind not in ('attack', 'save', 'auto', 'heal') or name in spells.CONCENTRATION:
                continue
            if effect.get('instant') is False or effect.get('self') or not self.monster_spell_ready(enemy, entry):
                continue
            action = self.monster_spell_action(enemy, entry)
            if action is None:
                continue
            if kind == 'heal':
                choice = self._heal_aim(enemy, origin, action)
            else:
                dice = action.get('damage')
                if dice in (None, '0'):
                    continue
                factor = {'attack': HIT_CHANCE, 'auto': 1.0}.get(kind, 0.8 if action.get('half') else 0.6)
                value = average(dice) * factor * max(1, int(action.get('beams', 1) or 1))
                choice = self._aim_score(enemy, origin, action, value)
            if choice is None:
                continue
            score = choice[0] - 0.01 * int(entry.get('level', 0))  # bei Gleichstand den kleineren Platz
            if best is None or score > best[0]:
                best = (score, entry, choice[1])
        return best

    def _heal_aim(self, enemy, origin, action):
        best = None
        for other in self.all_figures():
            pos = self.find_object_pos(other.name)
            if pos is None or not self.alive(other) or self.side_of(other) != self.side_of(enemy):
                continue
            hp, top = combat.hp_of(other), conditions.max_hp(other)
            if hp * 2 > top or not combat.in_range(origin, pos, action):
                continue
            value = min(average(action.get('heal') or action.get('damage') or '0'), top - hp)
            if best is None or value > best[0]:
                best = (value, pos)
        return best

    def weapon_value(self, enemy):
        """Erwarteter Schaden der eigenen Angriffe in diesem Zug (ohne Zusatzwirkungen)."""
        attacks = [a for a in getattr(enemy, 'attacks', None) or [] if isinstance(a, dict)]
        if not attacks:
            return 0.0
        routine = [a for name in getattr(enemy, 'routine', None) or [] for a in attacks if a.get('name') == name]
        if routine:
            return sum(average(a.get('damage')) for a in routine) * HIT_CHANCE
        best = max(average(a.get('damage')) for a in attacks)
        return best * max(1, int(getattr(enemy, 'actions_per_turn', 1) or 1)) * HIT_CHANCE

    def cast_monster_spell(self, enemy, entry, target_pos, rng=random, legendary=False):
        """Gegner wirkt einen Zauber aus dem Werteblock. Liefert ein Ereignis wie bei auto_turn oder None."""
        action = self.monster_spell_action(enemy, entry)
        if action is None:
            return None
        level = int(entry.get('level', 0))
        slot = self.monster_pay(enemy, entry)
        if not legendary and self.get_current_turn_info()['name'] == enemy.name:
            self.turn_action_state.update(attacks_left=0, action_used=True)
        title = entry['name'] + (f' (Grad {slot})' if level and slot > level else '')
        countered = self.counterspell_against(enemy, entry['name'], max(level, slot or 0), rng)
        if countered and countered['success']:
            return {'type': 'note', 'name': enemy.name, 'reason': f"{enemy.name} wirkt {title} – {countered['text']}"}
        outcome = self._resolve_ability(enemy.name, action, target_pos, title, rng)
        if not outcome.get('success'):
            return None
        event = {'type': 'special', 'name': enemy.name, 'ability': title, 'pos': target_pos, 'result': outcome}
        if countered:
            event['note'] = countered['text']
        return event

    def monster_shield(self, enemy, total, armor):
        """Schild (Reaktion) für Gegner mit dem Zauber im Werteblock: +5 RK, wenn der Angriff nur knapp trifft."""
        entry = next((e for e in self.monster_spells(enemy) if e['name'] == 'Schild'), None)
        if (entry is None or not armor <= total < armor + 5 or not self.alive(enemy) or not conditions.can_act(enemy)
                or self.reaction_used(enemy) or not self.monster_spell_ready(enemy, entry)):
            return 0
        slot = self.monster_pay(enemy, entry)
        self.use_reaction(enemy)
        cf.add_effect(enemy, 'Schild', cf.SHIELD_SPELL, 2, ac=5)
        self.logger(f'{enemy.name} wirkt Schild als Reaktion (Grad {slot}): +5 RK bis zum nächsten eigenen Zug.')
        return 5

    # -- Gegenzauber -------------------------------------------------------------------------------
    def _counter_option(self, figure):
        """(Platz, Attributsmodifikator) für Gegenzauber, oder None."""
        from core import spells
        if isinstance(figure, Character):
            if figure.hit_points <= 0 or COUNTER_SPELL not in spells.known(figure) or cf.wild_shape(figure):
                return None
            levels = [lv for lv in spells.free_slot_levels(figure, COUNTER_SPELL) if lv >= 3]
            if not levels:
                return None
            return min(levels), spells.casting_numbers(figure, COUNTER_SPELL)[2]
        entry = next((e for e in self.monster_spells(figure) if e['name'] == COUNTER_SPELL), None)
        if entry is None:
            return None
        slot = self.monster_slot_for(figure, 3)
        if slot is None:
            return None
        sc = getattr(figure, 'spellcasting', None) or {}
        return slot, max(0, int(entry.get('dc', 10)) - 8 - caster_level_proficiency(sc.get('level', 1)))

    def counterspell_against(self, caster, spell_name, level, rng=random):
        """Kontert ein Gegner den Zauber? Liefert {'by', 'success', 'text'} oder None (niemand reagiert)."""
        from core import spells
        if level < COUNTER_MIN or not self.initiative_order or spell_name == COUNTER_SPELL:
            return None
        origin = self.find_object_pos(caster.name)
        if origin is None:
            return None
        for other in sorted(self.all_figures(), key=lambda f: f.name):
            here = self.find_object_pos(other.name)
            if (other is caster or here is None or not self.alive(other) or not self.is_opponent(other, caster)
                    or self.side_of(other) is None or getattr(other, 'faction', None) == NEUTRAL):
                continue
            if (self.reaction_used(other) or not conditions.can_act(other) or conditions.has(other, 'feebleminded')
                    or self.silenced(other) or chebyshev(origin, here) > COUNTER_RANGE
                    or not self.figure_sees(other, caster)):
                continue
            if isinstance(other, Enemy) and not self.is_aware(other):
                continue
            option = self._counter_option(other)
            if option is None:
                continue
            slot, mod = option
            if isinstance(other, Character):
                spells.pay(other, COUNTER_SPELL, slot)
            else:
                used = self._used(other)
                used[f'slot:{slot}'] = min(9, used.get(f'slot:{slot}', 0) + 1)
                other.special_used = used
            self.use_reaction(other)
            if level <= slot:
                success, roll = True, ''
            else:
                die = rng.randint(1, 20)
                success = die + mod >= 10 + level
                roll = f' (Wurf {die} {mod:+d} gegen SG {10 + level})'
            text = (f'{other.name} kontert mit Gegenzauber (Grad {slot}){roll}: {spell_name} verpufft.' if success
                    else f'{other.name} versucht einen Gegenzauber (Grad {slot}){roll}, aber {spell_name} wirkt.')
            self.logger(text)
            return {'by': other.name, 'success': success, 'text': text}
        return None

    # -- Legendäre Aktionen ------------------------------------------------------------------------
    def legendary_left(self, enemy):
        data = getattr(enemy, 'legendary', None) or {}
        total = int(data.get('per_round', LEGENDARY_POINTS) or LEGENDARY_POINTS)
        return max(0, total - int(self._used(enemy).get('legendary', 0)))

    def reset_legendary(self, enemy):
        used = self._used(enemy)
        if used.pop('legendary', None) is not None:
            enemy.special_used = used

    def legendary_after_turn(self, ending, rng=random):
        """Am Ende des Zugs von ``ending``: Jede legendäre Kreatur nutzt höchstens eine legendäre Aktion.
        Liefert Ereignisse wie auto_turn (mit 'legendary': True)."""
        events = []
        for enemy in list(self.enemies):
            data = getattr(enemy, 'legendary', None)
            if (not data or enemy.name == ending or not self.alive(enemy) or self.side_of(enemy) is None
                    or self.find_object_pos(enemy.name) is None or not conditions.can_act(enemy)
                    or not self.is_aware(enemy) or enemy.name in getattr(self, 'surprised', ())):
                continue
            left = self.legendary_left(enemy)
            event = self._legendary_action(enemy, left, rng) if left > 0 else None
            if event is not None:
                events.append(event)
        return events

    def _legendary_action(self, enemy, left, rng):
        origin = self.find_object_pos(enemy.name)
        options = []
        for action in (getattr(enemy, 'legendary', None) or {}).get('actions') or []:
            cost = int(action.get('cost', 1) or 1)
            if cost > left:
                continue
            if action.get('attack'):
                attack = next((a for a in enemy.attacks if a.get('name') == action['attack']), None)
                target = self._legendary_target(enemy, origin, self._range_of(attack)) if attack else None
                if target is not None:
                    options.append((average(attack.get('damage')) * HIT_CHANCE / cost, cost, action, target))
            elif action.get('special'):
                special = action['special']
                ability = self._legendary_ability(special)
                aim = self._aim_score(enemy, origin, ability, max(1.0, average(special.get('damage'))))
                if aim is not None:
                    options.append((aim[0] / cost, cost, action, aim[1]))
            elif action.get('spell'):
                best = self.best_monster_spell(enemy, origin, cantrips_only=action['spell'] == 'cantrip')
                if best is not None:
                    options.append((best[0] / cost, cost, action, (best[1], best[2])))
        if not options:
            return None
        _value, cost, action, target = max(options, key=lambda o: (o[0], -o[1]))
        used = self._used(enemy)
        used['legendary'] = min(9, used.get('legendary', 0) + cost)
        enemy.special_used = used
        label = f"Legendäre Aktion: {action.get('name', 'Aktion')}"
        if action.get('attack'):
            hero = target
            result = self.handle_attack(enemy.name, hero.name, attack_name=action['attack'], dm_override=True,
                                        rng=rng)
            if not result.get('success'):
                return None
            result['legendary'] = action.get('name')
            return {'type': 'attack', 'attacker': enemy.name, 'target': hero.name,
                    'pos': self.find_object_pos(hero.name) or origin, 'result': result, 'legendary': True}
        if action.get('special'):
            outcome = self._resolve_ability(enemy.name, self._legendary_ability(action['special']), target, label,
                                            rng)
            if not outcome.get('success'):
                return None
            return {'type': 'special', 'name': enemy.name, 'ability': label, 'pos': target, 'result': outcome,
                    'legendary': True}
        entry, pos = target
        event = self.cast_monster_spell(enemy, entry, pos, rng, legendary=True)
        if event is not None:
            event['legendary'] = True
            if event['type'] == 'special':
                event['ability'] = f"{label} – {event['ability']}"
        return event

    @staticmethod
    def _legendary_ability(special):
        ability = {'kind': 'save', 'save': special.get('save', 'Geschicklichkeit'), 'dc': int(special.get('dc', 10)),
                   'damage': special.get('damage', '0'), 'type': special.get('type', ''),
                   'half': bool(special.get('half')), 'area': special.get('area') or {'shape': 'ziel', 'size': 1},
                   'range': int(special.get('range', 1) or 1), 'magical': True, 'side': 'foes'}
        if special.get('conditions'):
            ability['conditions'] = tuple(special['conditions'])
            ability['rounds'] = int(special.get('rounds', 0) or 0)
            ability['repeat'] = bool(special.get('repeat'))
        return ability

    def _legendary_target(self, enemy, origin, reach):
        md = self.map_data or {}
        options = [(chebyshev(origin, p), self._hp(f), f.name, f) for f, p in self._opponents_seen(enemy)
                   if chebyshev(origin, p) <= max(1, reach) and line_of_sight(md, origin, p)]
        return min(options)[3] if options else None
