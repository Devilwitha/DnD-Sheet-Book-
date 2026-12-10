"""Gifte, Krankheiten und Wahnsinn im Spiel (Regeln in core/afflictions.py).

Gift auftragen  Helden bestreichen als Aktion ihre geführte Waffe mit einem Verletzungs- oder Kontaktgift. Es wirkt
                1 Minute lang beim nächsten Treffer (Fernkampfwaffen: bei den nächsten drei Geschossen) und steht als
                Wirkung 'poison' mit 'hits' in active_effects.
Giftdampf       Ein Atemgift wird als Aktion auf einem Feld daneben freigesetzt und wirkt auf jede Figur dort.
Spielleitung    verabreicht Gifte (auch Speisegifte), steckt mit Krankheiten an und löst Wahnsinn aus.
Nach Schaden    Gackerfieber kann einen Lachanfall auslösen; wer im Wahnsinn bei Schaden verwirrt wird, würfelt Weisheit.
"""
import random

from core import afflictions, combat, conditions, items
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev

COAT_NAME = 'Gift auf der Waffe'


class AfflictionRules:
    # -- Schaden durch Gift und Krankheit ------------------------------------------------------------------------
    def affliction_damage(self, figure, amount, source, rng=random):
        """Schaden aus einem Gift oder Lachanfall abziehen (temporäre TP zuerst); fällt ein Gegner, ist er besiegt."""
        if amount <= 0 or not self.alive(figure):
            return 0
        dealt = combat.apply_damage(figure, amount)
        hurt = dealt['damage'] + dealt['absorbed']
        if hurt:
            self.after_damage(figure, hurt, rng)
        if isinstance(figure, Enemy) and figure.hp <= 0 and self.find_object_pos(figure.name) is not None:
            self.logger(f'{figure.name} erliegt {source}.')
            self.end_turn_outcome = self.handle_character_death(figure.name)
        return hurt

    def poison_figure(self, figure, name, rng=random):
        """Ein Gift wirkt auf eine Figur (Rettungswurf, Schaden, Zustände). Liefert den Text."""
        text, damage = afflictions.poison(figure, name, rng, self.condition_blocked(figure, 'poisoned'))
        self.logger(text)
        self.affliction_damage(figure, damage, name, rng)
        return text

    # -- Spielleitung ------------------------------------------------------------------------------------------
    def afflict(self, name, kind, key, rng=random):
        """Spielleitung: Gift verabreichen ('poison'), anstecken ('disease') oder Wahnsinn auslösen ('madness').
        Liefert {'success', 'text'} oder {'success': False, 'reason'}."""
        figure = self.get_character_or_enemy_by_name(name)
        self.end_turn_outcome = None
        if figure is None:
            return {'success': False, 'reason': f'{name} ist nicht in der Sitzung.'}
        if not self.alive(figure):
            return {'success': False, 'reason': f'{name} ist schon besiegt.'}
        if kind == 'poison':
            if key not in afflictions.POISONS:
                return {'success': False, 'reason': 'Unbekanntes Gift.'}
            text = self.poison_figure(figure, key, rng)
        elif kind == 'disease':
            problem = afflictions.disease_problem(figure, key)
            if problem:
                return {'success': False, 'reason': problem}
            text = afflictions.infect(figure, key, rng)
            self.logger(text)
        elif kind == 'madness':
            if key not in afflictions.MADNESS:
                return {'success': False, 'reason': 'Unbekannte Art von Wahnsinn.'}
            text = afflictions.madden(figure, key, rng)
            self.logger(text)
            if conditions.has(figure, 'unconscious') or conditions.has(figure, 'incapacitated'):
                self.end_concentration(figure, 'Wahnsinn')
        else:
            return {'success': False, 'reason': 'Unbekannte Art.'}
        if isinstance(figure, Character):
            figure.refresh_item_effects()
        return {'success': True, 'text': text}

    # -- Gegenstände: Gift auftragen und freisetzen --------------------------------------------------------------
    @staticmethod
    def weapon_coat(figure):
        return next((e for e in getattr(figure, 'active_effects', None) or []
                     if isinstance(e, dict) and e.get('poison')), None)

    def coat_weapon(self, actor, index, entry, action, dm_override):
        """Gift auf die geführte Waffe auftragen (Aktion)."""
        name = action.get('poison')
        profile = items.weapon_profile(actor)
        if not profile or profile.get('name') == items.UNARMED:
            return {'success': False, 'reason': 'Zuerst eine Waffe in die Hand nehmen.'}
        if afflictions.POISONS[name]['kind'] == afflictions.INJURY and profile.get('type') not in ('Stich', 'Hieb'):
            return {'success': False, 'reason': f'{name} wirkt nur mit Stich- oder Hiebwaffen.'}
        hits = afflictions.AMMO_HITS if profile.get('ranged') else 1
        actor.active_effects = [e for e in (getattr(actor, 'active_effects', None) or [])
                                if not (isinstance(e, dict) and e.get('poison'))] + \
            [{'name': f'{COAT_NAME}: {name}', 'rounds': afflictions.COAT_ROUNDS, 'poison': name, 'hits': hits}]
        items.spend(actor, index, dict(action, consume=True))
        if not dm_override and self.initiative_order:
            self.spend_action()
        what = 'die nächsten drei Geschosse' if hits > 1 else profile['name']
        text = f'{actor.name} trägt {name} auf {what} auf (1 Minute, wirkt beim nächsten Treffer).'
        self.logger(text)
        pos = self.find_object_pos(actor.name)
        return {'success': True, 'name': entry['name'], 'actor': actor.name, 'results': [], 'tiles': [],
                'origin': pos, 'target': pos, 'text': text, 'defeated': [], 'combat_result': None, 'damage_type': ''}

    def poison_cloud(self, actor, index, entry, action, target_pos, dm_override, rng=random):
        """Atemgift auf einem Feld daneben freisetzen (Aktion): wirkt auf jede Figur dort."""
        name = action.get('poison')
        here = self.find_object_pos(actor.name)
        if not isinstance(target_pos, tuple) or here is None or (not dm_override and chebyshev(here, target_pos) > 1):
            return {'success': False, 'reason': 'Ein Feld neben dir antippen.'}
        victims = [f for f, _pos in self.figures_at([target_pos]) if self.alive(f)]
        self.end_turn_outcome = None
        items.spend(actor, index, dict(action, consume=True))
        if not dm_override and self.initiative_order:
            self.spend_action()
        lines = [f'{actor.name} setzt {name} frei.']
        defeated = []
        results = []
        for figure in victims:
            lines.append(self.poison_figure(figure, name, rng))
            if self.find_object_pos(figure.name) is None:
                defeated.append(figure.name)
            results.append({'name': figure.name, 'pos': target_pos, 'damage': 0, 'healed': 0, 'note': '',
                            'hp': combat.hp_of(figure)})
        if not victims:
            lines.append('Niemand atmet den Dampf ein.')
        self.reveal(actor)
        text = ' '.join(lines)
        outcome = getattr(self, 'end_turn_outcome', None) if defeated else None
        return {'success': True, 'name': entry['name'], 'actor': actor.name, 'results': results, 'tiles': [target_pos],
                'origin': here, 'target': target_pos, 'text': text, 'defeated': defeated, 'combat_result': outcome,
                'damage_type': 'Gift'}

    def weapon_poison_hit(self, attacker, target, attack_info, rng=random):
        """Treffer mit einer bestrichenen Waffe: das Gift wirkt. Liefert (Hinweis, Schaden) – den Schaden zieht
        handle_attack zusammen mit dem Waffenschaden ab."""
        coat = self.weapon_coat(attacker)
        if coat is None or attack_info.get('name') == items.UNARMED or coat['poison'] not in afflictions.POISONS:
            return '', 0
        hits = int(coat.get('hits', 1) or 1) - 1
        attacker.active_effects = [e for e in attacker.active_effects if e is not coat] + \
            ([dict(coat, hits=hits)] if hits > 0 else [])
        text, damage = afflictions.poison(target, coat['poison'], rng, self.condition_blocked(target, 'poisoned'))
        self.logger(text)
        return text.split(' – ', 1)[-1].rstrip('.') if ' – ' in text else text, damage

    # -- Nach Schaden ------------------------------------------------------------------------------------------
    def affliction_after_damage(self, figure, rng=random):
        """Gackerfieber: Lachanfall; Wahnsinn mit Verwirrung bei Schaden."""
        if not self.alive(figure):
            return
        text, damage = afflictions.laughter(figure, rng)
        if text:
            self.logger(text)
            if damage:
                dealt = combat.apply_damage(figure, damage)  # kein neuer Anfall durch diesen Schaden
                self.concentration_check(figure, dealt['damage'] + dealt['absorbed'], rng)
        if afflictions.madness_flag(figure) == 'confuse' and not conditions.has(figure, 'confused'):
            save = combat.roll_save(figure, 'Weisheit', afflictions.CONFUSE_DC, rng)
            roll = f"Rettungswurf {save['total']} gegen SG {afflictions.CONFUSE_DC}"
            if save['success']:
                self.logger(f'{figure.name} behält im Wahnsinn die Fassung ({roll}).')
            else:
                conditions.add(figure, 'confused', 10)
                self.logger(f'{figure.name} ist im Wahnsinn 1 Minute verwirrt ({roll}).')
