"""Optionale Kampfregeln im Spiel (Regeltexte in core/optional_rules.py).

Die Spielleitung schaltet sie einzeln ein (``GameManager.optional_rules``, gespeichert in den Einstellungen des
DM-Geräts und mit dem Spielstand an die Spieler gesendet). Ausgeschaltet ändert dieses Modul nichts."""
import random

from core import combat, conditions, optional_rules, race_traits
from core.character import Character
from core.game_mounts import size_of
from utils.map_actions import chebyshev


class OptionalRules:
    # -- Schalter ------------------------------------------------------------------------------------------------
    def set_optional_rules(self, rules):
        self.optional_rules = optional_rules.parse(rules)
        return list(self.optional_rules)

    def rule_on(self, key):
        return key in (getattr(self, 'optional_rules', None) or ())

    # -- Flankieren ----------------------------------------------------------------------------------------------
    def flanking_mode(self, attacker, target, attack_info, distance):
        """Grund für Vorteil durch Flankieren oder ''. Nur Nahkampf, Angreifer direkt neben dem Ziel und ein
        kampffähiger Verbündeter genau gegenüber."""
        if not self.rule_on('flanking') or distance != 1 or attack_info.get('ranged'):
            return ''
        if attack_info.get('melee') is False:
            return ''
        side = self.side_of(attacker)
        here, there = self.find_object_pos(attacker.name), self.find_object_pos(target.name)
        if side is None or here is None or there is None:
            return ''
        spot = optional_rules.opposite(here, there)
        tile = ((self.map_data or {}).get('tiles') or {}).get(spot)
        name = tile.get('object') if isinstance(tile, dict) else None
        ally = self.get_character_or_enemy_by_name(name) if name else None
        if (ally is None or ally is attacker or ally is target or self.side_of(ally) != side
                or not self.alive(ally) or not conditions.can_act(ally)):
            return ''
        return f'Flankiert mit {ally.name}'

    # -- Massiver Schaden ------------------------------------------------------------------------------------------
    def massive_damage(self, figure, damage, rng=random):
        """Systemschock nach Schaden von mindestens der Hälfte der maximalen TP (nur wer danach noch steht)."""
        if not self.rule_on('massive_damage') or combat.hp_of(figure) <= 0:
            return None
        top = conditions.max_hp(figure)
        if not optional_rules.massive(damage, top):
            return None
        dc = optional_rules.SHOCK_DC
        save = combat.roll_save(figure, 'Konstitution', dc, rng, bonus=self.save_modifiers(figure, 'Konstitution'))
        head = (f'{figure.name}: Massiver Schaden ({damage} von {top} TP) – Konstitutionsrettungswurf '
                f"{save['total']} gegen SG {dc}")
        if save['success']:
            self.logger(f'{head}: geschafft.')
            return 'saved'
        die = rng.randint(1, 10)
        key, text = optional_rules.shock_result(die)
        rounds = 2 if self.get_current_turn_info()['name'] == figure.name else 1  # bis zum Ende des nächsten Zugs
        if key in ('down', 'stable'):
            if isinstance(figure, Character):
                figure.hit_points = 0
                figure.death_saves = {'successes': 3 if key == 'stable' else 0, 'failures': 0}
            else:
                figure.hp = 0
        else:
            conditions.add(figure, key, rounds)
        self.logger(f'{head}: misslungen. Systemschock (W10: {die}): {figure.name} {text}.')
        return key

    # -- Entwaffnen ----------------------------------------------------------------------------------------------
    @staticmethod
    def held_weapon(figure):
        """Erste Waffe des Gegners, die er noch in der Hand hat (kein Biss, keine Klaue), sonst None."""
        lost = conditions.disarmed_weapons(figure)
        for attack in getattr(figure, 'attacks', None) or []:
            if isinstance(attack, dict) and optional_rules.is_weapon(attack) and attack.get('name') not in lost:
                return attack
        return None

    def usable_attacks(self, figure, attacks):
        """Angriffe ohne die Waffen, die der Figur aus der Hand geschlagen wurden; sonst ein waffenloser Schlag."""
        lost = conditions.disarmed_weapons(figure)
        if not lost:
            return attacks
        kept = [a for a in attacks if a.get('name') not in lost]
        if kept:
            return kept
        source = attacks[0] if attacks else {}
        strength = combat.save_bonus(figure, 'Stärke') if not isinstance(figure, Character) else 0
        return [{'name': 'Waffenloser Schlag', 'to_hit': source.get('to_hit', 0), 'damage': str(max(1, 1 + strength)),
                 'range': 1, 'type': 'Wucht'}]

    def _feature_disarm(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._foe_at(actor, pos, 1, dm_override)
        if problem:
            return self._fail(problem)
        weapon = self.held_weapon(target)
        if weapon is None:
            return self._fail(f'{target.name} hat keine Waffe, die man ihm aus der Hand schlagen kann.')
        profile = self._select_attack(actor)
        try:
            bonus = int(profile.get('to_hit', 0) or 0)
        except (TypeError, ValueError):
            bonus = 0
        here = self.find_object_pos(actor.name)
        distance = chebyshev(here, pos) if here is not None else None
        adv, dis = conditions.attack_mode(actor, target, distance)
        flank = self.flanking_mode(actor, target, profile, distance)
        if flank:
            adv.append(flank)
        mine = race_traits.d20(actor, rng, conditions.combine(adv, dis))[0] + bonus
        their_adv, their_dis = [], []
        if optional_rules.two_handed(weapon):
            their_adv.append('zweihändig')
        bigger = optional_rules.size_rank(size_of(target)) - optional_rules.size_rank(size_of(actor))
        if bigger > 0:
            their_adv.append('größer')
        elif bigger < 0:
            their_dis.append('kleiner')
        theirs = self.check_die(target, rng, their_adv, their_dis) + self._check_bonus(target, ('Athletik', 'Akrobatik'))
        roll = f'Angriff {mine} gegen {theirs}'
        won = mine > theirs
        row = {'name': target.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': '', 'roll': roll, 'saved': not won}
        self.reveal(actor)
        if not won:
            return {'success': True, 'target': pos, 'results': [row],
                    'text': f"{actor.name} versucht {target.name} die Waffe ({weapon['name']}) aus der Hand zu "
                            f'schlagen – misslungen ({roll}).'}
        rounds = 2 if self.get_current_turn_info()['name'] == target.name else 1
        conditions.put(target, {'key': 'disarmed', 'rounds': rounds, 'weapon': weapon['name']})
        row['conditions'] = ['Entwaffnet']
        return {'success': True, 'target': pos, 'results': [row],
                'text': f"{actor.name} schlägt {target.name} die Waffe ({weapon['name']}) aus der Hand ({roll}). "
                        f'Bis zum Ende seines nächsten Zugs kämpft {target.name} ohne sie.'}

    # -- Überrennen und Durchschlüpfen -------------------------------------------------------------------------------
    def _pass_contest(self, actor, target, skill, sized, rng):
        adv, dis = [], []
        if sized:
            bigger = optional_rules.size_rank(size_of(actor)) - optional_rules.size_rank(size_of(target))
            (adv if bigger > 0 else dis if bigger < 0 else []).append('Größe')
        mine = self.check_die(actor, rng, adv, dis) + self._check_bonus(actor, (skill,))
        theirs = self.check_die(target, rng) + self._check_bonus(target, (skill,))
        return mine > theirs, f'{skill} {mine} gegen {theirs}'

    def _pass_through(self, actor, pos, dm_override, rng, skill, sized, done, tried):
        """done/tried: Satzvorlagen mit {a} (Held) und {t} (Gegner)."""
        target, problem = self._foe_at(actor, pos, 1, dm_override)
        if problem:
            return self._fail(problem)
        won, roll = self._pass_contest(actor, target, skill, sized, rng)
        row = {'name': target.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': '', 'roll': roll, 'saved': not won}
        if not won:
            return {'success': True, 'target': pos, 'results': [row],
                    'text': tried.format(a=actor.name, t=target.name) + f' – misslungen ({roll}).'}
        state = self.turn_action_state
        names = [n for n in state.get('pass_through', ()) if n != target.name]
        state['pass_through'] = names + [target.name]
        return {'success': True, 'target': pos, 'results': [row],
                'text': done.format(a=actor.name, t=target.name) + f' ({roll}) und darf in diesem Zug einmal '
                        'durch dessen Feld laufen.'}

    def _feature_overrun(self, actor, entry, option, pos, dm_override, rng):
        return self._pass_through(actor, pos, dm_override, rng, 'Athletik', True, '{a} überrennt {t}',
                                  '{a} versucht {t} zu überrennen')

    def _feature_tumble(self, actor, entry, option, pos, dm_override, rng):
        return self._pass_through(actor, pos, dm_override, rng, 'Akrobatik', False, '{a} schlüpft an {t} vorbei',
                                  '{a} versucht an {t} vorbeizuschlüpfen')

    def pass_tiles(self, figure):
        """Felder, durch die ``figure`` in diesem Zug laufen darf (Überrennen, Durchschlüpfen)."""
        if figure is None or self.get_current_turn_info()['name'] != figure.name:
            return []
        return optional_rules.through_tiles(self.map_data, (self.turn_action_state or {}).get('pass_through'))

    def hop_path(self, path, name):
        """Weg ohne die Zwischenfelder, auf denen eine andere Figur steht (Überrennen, Durchschlüpfen): Die Figur
        springt darüber hinweg, statt auf dem besetzten Feld zu stehen."""
        tiles = (self.map_data or {}).get('tiles') or {}
        inner = [p for p in path[1:-1] if (tiles.get(p) or {}).get('object') in (None, name)]
        return path[:1] + inner + path[-1:] if len(path) > 1 else path

    def used_pass(self, path, end):
        """Nach einer Bewegung: Wer durchquert wurde, gibt den Durchgang nicht noch einmal frei."""
        state = self.turn_action_state or {}
        names = state.get('pass_through')
        if not names:
            return
        reached = path.index(end) if end in path else 0
        crossed = set(path[1:reached])
        left = [n for n in names if self.find_object_pos(n) not in crossed]
        if left != names:
            state['pass_through'] = left
