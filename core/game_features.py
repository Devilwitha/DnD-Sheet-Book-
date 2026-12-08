"""Klassenmerkmale im Spielzug: Klassenaktionen, Angriffsoptionen, Reaktionen und Konzentration.

Mixin für core.game_manager.GameManager (reine Logik, ohne Kivy). Die Regeln selbst stehen in
core/class_features.py; hier werden sie mit Karte, Zugstatus und Protokoll verbunden.
"""
import random

from core import class_features as cf
from core import combat, conditions
from core.character import Character
from utils.map_actions import chebyshev
from utils.visibility import line_of_sight

TURN_RANGE = 6     # Untote vertreiben: 9 m
BARDIC_RANGE = 12  # Bardeninspiration: 18 m


class FeatureRules:
    # -- Aktionen im Zug --------------------------------------------------------------------
    def action_ready(self):
        """Die Aktion dieses Zugs ist noch frei (kein Angriff, Zauber oder Gegenstand)."""
        state = self.turn_action_state or {}
        return not state.get('action_used') and state.get('attacks_left', 0) > 0

    def can_attack_now(self):
        state = self.turn_action_state or {}
        return state.get('attacks_left', 0) > 0 or state.get('bonus_attacks', 0) > 0

    def spend_action(self):
        """Aktion verbraucht; ein offener Aktionsschub gibt sofort eine neue."""
        state = self.turn_action_state
        state['attacks_left'] = 0
        state['action_used'] = True
        if state.get('extra_actions', 0) > 0:
            state['extra_actions'] -= 1
            state['action_used'] = False
            state['attacks_left'] = max(1, int(state.get('attacks_per_action', 1) or 1))

    def _ruled(self, dm_override):
        return not dm_override and bool(self.initiative_order)

    def _turn_problem(self, actor, timing, dm_override):
        """Fehlertext, wenn die Figur das gerade nicht darf, sonst ''."""
        if not dm_override and actor.hit_points <= 0:
            return 'Bei 0 TP kann die Figur nicht handeln.'
        if not dm_override and not conditions.can_act(actor):
            return f"{actor.name} kann nicht handeln ({', '.join(conditions.labels(actor, False))})."
        if not self._ruled(dm_override):
            return ''
        if actor.name != self.get_current_turn_info()['name']:
            return 'Diese Figur ist nicht am Zug.'
        if timing == cf.ACTION and not self.action_ready():
            return 'Die Aktion ist in diesem Zug schon verbraucht.'
        if timing == cf.BONUS and self.turn_action_state.get('bonus_used'):
            return 'Die Bonusaktion ist in diesem Zug schon verbraucht.'
        return ''

    # -- Reaktionen ---------------------------------------------------------------------------
    def reaction_used(self, figure):
        return figure.name in getattr(self, 'reactions', {})

    def use_reaction(self, figure):
        if not hasattr(self, 'reactions'):
            self.reactions = {}
        self.reactions[figure.name] = getattr(self, 'round_number', 0)

    def start_of_turn_features(self, actor):
        """Reaktion wieder frei, Ausweichen und Rücksichtslos enden, Konzentration endet bei Kampfunfähigkeit."""
        getattr(self, 'reactions', {}).pop(getattr(actor, 'name', None), None)
        if isinstance(actor, Character):
            cf.start_of_turn(actor)
            if (actor.concentration or {}).get('spell') and (actor.hit_points <= 0 or not conditions.can_act(actor)):
                self.end_concentration(actor, 'kampfunfähig')

    # -- Rettungswürfe ------------------------------------------------------------------------
    def save_modifiers(self, figure, ability=None):
        """Bonus auf Rettungswürfe von außen: Aura des Schutzes eines Paladins der eigenen Seite (der höchste)."""
        pos = self.find_object_pos(figure.name)
        if pos is None:
            return 0
        best = 0
        for other in self.all_characters():
            reach, bonus = cf.aura_of_protection(other)
            if not bonus or other.hit_points <= 0 or not conditions.can_act(other):
                continue
            if self.side_of(other) != self.side_of(figure):
                continue
            here = self.find_object_pos(other.name)
            if here is not None and chebyshev(here, pos) <= reach:
                best = max(best, bonus)
        return best

    # -- Konzentration ------------------------------------------------------------------------
    def start_concentration(self, caster, spell, rounds):
        if (caster.concentration or {}).get('spell'):
            self.end_concentration(caster, f'neuer Konzentrationszauber {spell}')
        caster.concentration = {'spell': spell, 'rounds': max(1, int(rounds or 10))}

    def end_concentration(self, caster, reason):
        conc = getattr(caster, 'concentration', None) or {}
        if not conc.get('spell'):
            return []
        caster.concentration = {}
        ended = []
        for figure in self.all_figures():
            names = conditions.end_concentration(figure, conc['spell'], caster.name)
            if names:
                ended.append(f"{figure.name}: {', '.join(names)}")
        text = f"{caster.name} verliert die Konzentration auf {conc['spell']} ({reason})."
        if ended:
            text += ' Endet bei ' + '; '.join(ended) + '.'
        self.logger(text)
        return ended

    def concentration_check(self, figure, damage, rng=random):
        """Schaden während der Konzentration: Konstitutionsrettungswurf gegen SG 10 oder halben Schaden."""
        conc = getattr(figure, 'concentration', None) or {}
        if not isinstance(figure, Character) or not conc.get('spell') or damage <= 0:
            return None
        if figure.hit_points <= 0:
            self.end_concentration(figure, '0 TP')
            return False
        dc = max(10, damage // 2)
        save = combat.roll_save(figure, 'Konstitution', dc, rng, bonus=self.save_modifiers(figure, 'Konstitution'))
        if save['success']:
            self.logger(f"{figure.name} hält die Konzentration auf {conc['spell']} "
                        f"(Rettungswurf {save['total']} gegen SG {dc}).")
            return True
        self.end_concentration(figure, f"Rettungswurf {save['total']} gegen SG {dc}")
        return False

    def after_damage(self, figure, damage, rng=random):
        """Nach Schaden an einem Helden: Kampfrausch endet bei 0 TP, Konzentration wird geprüft."""
        if not isinstance(figure, Character) or damage <= 0:
            return
        if figure.hit_points <= 0 and cf.drop_to_zero(figure):
            figure.refresh_item_effects()
            self.logger(f'{figure.name}: Kampfrausch endet (bewusstlos).')
        self.concentration_check(figure, damage, rng)

    def tick_concentration(self):
        for hero in self.all_characters():
            conc = getattr(hero, 'concentration', None) or {}
            if not conc.get('spell'):
                continue
            left = int(conc.get('rounds', 0) or 0) - 1
            if left <= 0:
                self.end_concentration(hero, 'Dauer abgelaufen')
            else:
                hero.concentration = dict(conc, rounds=left)

    # -- Angriffe -------------------------------------------------------------------------------
    def bonus_attack_profile(self, attacker):
        """Waffenloser Schlag für Kampfkunst-Schlag und Schlaghagel."""
        from core.rules import weapon_profile
        return weapon_profile(attacker, 'Unbewaffneter Schlag')

    def feature_modes(self, attacker, target, info, opts, adv, dis):
        """Vorteil/Nachteil durch Klassenmerkmale (ergänzt die Listen)."""
        state = self.turn_action_state or {}
        own_turn = self.get_current_turn_info()['name'] == attacker.name
        if isinstance(attacker, Character):
            strength_melee = info.get('melee', True) and info.get('ability') == 'Stärke'
            if opts.get('reckless') or (own_turn and state.get('reckless') and strength_melee):
                adv.append('Rücksichtsloser Angriff')
            if opts.get('inspiration'):
                adv.append('Inspiration')
        if isinstance(target, Character):
            if cf.effect(target, cf.RECKLESS):
                adv.append(f'{target.name} greift rücksichtslos an')
            if cf.dodging(target):
                dis.append(f'{target.name} weicht aus')

    def sneak_ready(self, attacker, target, info, mode):
        """Hinterhältiger Angriff: Finesse- oder Fernkampfwaffe, einmal pro Zug, mit Vorteil oder Verbündetem am Ziel."""
        if not isinstance(attacker, Character) or not cf.sneak_dice(attacker):
            return False
        if not (info.get('finesse') or info.get('ranged')) or mode == conditions.DISADVANTAGE:
            return False
        if self.get_current_turn_info()['name'] == attacker.name and self.turn_action_state.get('sneak_used'):
            return False
        if mode == conditions.ADVANTAGE:
            return True
        target_pos = self.find_object_pos(target.name)
        if target_pos is None:
            return False
        for other in self.all_figures():
            if other is attacker or other is target or not self.alive(other) or not conditions.can_act(other):
                continue
            if self.side_of(other) != self.side_of(attacker):
                continue
            pos = self.find_object_pos(other.name)
            if pos is not None and chebyshev(pos, target_pos) <= 1:
                return True
        return False

    def feature_damage(self, attacker, target, info, opts, mode, critical, notes, rng=random):
        """Zusatzschaden nach einem Treffer: Hinterhältiger Angriff und Göttlicher Schlag."""
        if not isinstance(attacker, Character):
            return 0
        total = 0

        def extra(count, sides, dtype, label, magical):
            amount = sum(rng.randint(1, sides) for _ in range(count * (2 if critical else 1)))
            amount, note = combat.adjust_damage(target, amount, dtype, magical)
            notes.append(f'{label} +{amount}' + (f' ({note})' if note else ''))
            return amount

        if self.sneak_ready(attacker, target, info, mode):
            dice = cf.sneak_dice(attacker)
            total += extra(dice, 6, info.get('type', ''), f'Hinterhältiger Angriff {dice}W6', bool(info.get('magical')))
            if self.get_current_turn_info()['name'] == attacker.name:
                self.turn_action_state['sneak_used'] = True
        level = opts.get('smite')
        if level:
            key = str(level)
            attacker.current_spell_slots[key] = max(0, attacker.current_spell_slots.get(key, 0) - 1)
            dice = cf.smite_dice(level, combat.creature_type(target) in ('undead', 'fiend'))
            total += extra(dice, 8, 'Gleißend', f'Göttlicher Schlag (Grad {level}) {dice}W8', True)
        return total

    def defensive_reactions(self, attacker, target, info, damage, notes, rng=random):
        """Reaktionen des getroffenen Helden: Geschosse ablenken (Mönch 3) oder Unheimliches Ausweichen (Schurke 5)."""
        if (not isinstance(target, Character) or damage <= 0 or target.hit_points <= 0
                or not conditions.can_act(target) or self.reaction_used(target)):
            return damage
        ranged = bool(info.get('ranged')) or self._range_of(info) > 2
        if ranged and cf.deflect_missiles(target):
            cut = rng.randint(1, 10) + (target.abilities.get('Geschicklichkeit', 10) - 10) // 2 + cf.level_of(target)
            self.use_reaction(target)
            notes.append(f'Geschosse ablenken −{min(cut, damage)}')
            return max(0, damage - cut)
        if cf.uncanny_dodge(target):
            self.use_reaction(target)
            notes.append(f'Unheimliches Ausweichen: −{damage - damage // 2}')
            return damage // 2
        return damage

    def stunning_strike(self, attacker, target, notes, rng=random):
        if not self.alive(target) or not cf.spend(attacker, 'ki'):
            return
        dc = cf.ki_dc(attacker)
        save = combat.roll_save(target, 'Konstitution', dc, rng, bonus=self.save_modifiers(target, 'Konstitution'))
        if save['success']:
            notes.append(f"Lähmschlag: {target.name} widersteht (Rettungswurf {save['total']} gegen SG {dc})")
        else:
            conditions.add_from_spell(target, 'stunned', 1, 'Lähmschlag', by=attacker.name)
            notes.append(f"Lähmschlag: {target.name} ist betäubt (Rettungswurf {save['total']} gegen SG {dc})")

    # -- Klassenaktionen ---------------------------------------------------------------------------
    def use_feature(self, actor_name, key, option=None, target_pos=None, *, dm_override=False, rng=random):
        """Klassenaktion ausführen (Zweite Luft, Kampfrausch, Schlaghagel, Handauflegen …)."""
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return {'success': False, 'reason': 'Nur Helden haben Klassenmerkmale.'}
        if not isinstance(key, str) or (option is not None and type(option) is not int):
            return {'success': False, 'reason': 'Ungültiges Merkmal.'}
        entry = cf.find_action(actor, key, option)
        handler = getattr(self, f'_feature_{key}', None)
        if entry is None or handler is None:
            return {'success': False, 'reason': 'Dieses Merkmal hat die Figur nicht.'}
        problem = self._turn_problem(actor, entry['timing'], dm_override)
        if problem:
            return {'success': False, 'reason': problem}
        if target_pos is not None:
            if not isinstance(target_pos, (tuple, list)) or len(target_pos) != 2:
                return {'success': False, 'reason': 'Ungültiges Zielfeld.'}
            target_pos = tuple(target_pos)
        result = handler(actor, entry, option, target_pos, dm_override, rng)
        if not result.get('success'):
            return result
        if self._ruled(dm_override):
            if entry['timing'] == cf.ACTION:
                self.spend_action()
            elif entry['timing'] == cf.BONUS:
                self.turn_action_state['bonus_used'] = True
        pos = self.find_object_pos(actor_name)
        outcome = {'success': True, 'name': entry['name'], 'actor': actor_name, 'results': [], 'tiles': [],
                   'origin': pos, 'target': pos, 'defeated': [], 'combat_result': None, 'damage_type': ''}
        outcome.update(result)
        self.logger(outcome['text'])
        return outcome

    def _fail(self, reason):
        return {'success': False, 'reason': reason}

    def _need(self, actor, key, amount=1):
        return cf.spend(actor, key, amount)

    def _feature_second_wind(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'second_wind'):
            return self._fail('Zweite Luft ist bis zur nächsten Rast verbraucht.')
        healed = combat.heal(actor, rng.randint(1, 10) + cf.level_of(actor))
        return {'success': True, 'text': f'{actor.name} nutzt Zweite Luft und heilt {healed} TP.',
                'results': [{'name': actor.name, 'pos': self.find_object_pos(actor.name), 'healed': healed,
                             'damage': 0, 'note': '', 'hp': actor.hit_points}]}

    def _feature_action_surge(self, actor, entry, option, pos, dm_override, rng):
        if not self._ruled(dm_override):
            return self._fail('Aktionsschub geht nur im Kampf im eigenen Zug.')
        if not self._need(actor, 'action_surge'):
            return self._fail('Aktionsschub ist bis zur nächsten Rast verbraucht.')
        state = self.turn_action_state
        per = max(1, int(state.get('attacks_per_action', 1) or 1))
        if state.get('action_used') and state.get('attacks_left', 0) <= 0:
            state.update(action_used=False, attacks_left=per)
        else:
            state['extra_actions'] = state.get('extra_actions', 0) + 1
        return {'success': True, 'text': f'{actor.name} nutzt Aktionsschub: eine zusätzliche Aktion.'}

    def _feature_rage(self, actor, entry, option, pos, dm_override, rng):
        if cf.resource_max(actor, 'rage') < 99 and not self._need(actor, 'rage'):
            return self._fail('Kampfrausch ist bis zur nächsten langen Rast verbraucht.')
        cf.add_effect(actor, 'Kampfrausch', cf.RAGE, 10, resist=list(cf.PHYSICAL))
        actor.refresh_item_effects()
        return {'success': True, 'text': f'{actor.name} gerät in Kampfrausch (+{cf.rage_bonus(cf.level_of(actor))} '
                                         'Schaden, Resistenz gegen Wucht, Stich und Hieb).'}

    def _feature_end_rage(self, actor, entry, option, pos, dm_override, rng):
        cf.remove_effect(actor, cf.RAGE)
        actor.refresh_item_effects()
        return {'success': True, 'text': f'{actor.name} beendet den Kampfrausch.'}

    def _monk_bonus(self, actor, strikes, ki, dm_override):
        if self._ruled(dm_override) and not self.turn_action_state.get('attacked'):
            return self._fail('Erst mit der Angriffsaktion angreifen, dann folgt der Bonusschlag.')
        if not cf.monk_ready(actor):
            return self._fail('Kampfkünste gehen nur ohne Rüstung und ohne Schild.')
        if ki and not self._need(actor, 'ki', ki):
            return self._fail('Keine Ki-Punkte mehr übrig.')
        if self._ruled(dm_override):
            self.turn_action_state['bonus_attacks'] = self.turn_action_state.get('bonus_attacks', 0) + strikes
        word = 'ein waffenloser Schlag' if strikes == 1 else f'{strikes} waffenlose Schläge'
        return {'success': True, 'text': f'{actor.name}: {word} als Bonusaktion bereit – Ziel angreifen.'}

    def _feature_martial_arts(self, actor, entry, option, pos, dm_override, rng):
        return self._monk_bonus(actor, 1, 0, dm_override)

    def _feature_flurry(self, actor, entry, option, pos, dm_override, rng):
        return self._monk_bonus(actor, 2, 1, dm_override)

    def _dodge(self, actor, label):
        cf.add_effect(actor, label, cf.DODGE, 2)
        return {'success': True, 'text': f'{actor.name} weicht aus: Angriffe gegen {actor.name} haben Nachteil.'}

    def _feature_patient_defense(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'ki'):
            return self._fail('Keine Ki-Punkte mehr übrig.')
        return self._dodge(actor, 'Geduldige Verteidigung')

    def _feature_dodge(self, actor, entry, option, pos, dm_override, rng):
        return self._dodge(actor, 'Ausweichen')

    def _dash(self, actor, label, dm_override):
        gained = self.movement_tiles(actor)
        if conditions.speed_factor(actor) == 0:
            return self._fail(f'{actor.name} kann sich nicht bewegen.')
        gained = int(gained * conditions.speed_factor(actor))
        if self._ruled(dm_override):
            self.turn_action_state['movement_left'] = self.turn_action_state.get('movement_left', 0) + gained
        return {'success': True, 'text': f'{actor.name}: {label} (+{gained} Felder Bewegung).'}

    def _feature_dash(self, actor, entry, option, pos, dm_override, rng):
        return self._dash(actor, 'Spurt', dm_override)

    def _feature_cunning_dash(self, actor, entry, option, pos, dm_override, rng):
        return self._dash(actor, 'Spurt als Bonusaktion', dm_override)

    def _feature_step_of_wind(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'ki'):
            return self._fail('Keine Ki-Punkte mehr übrig.')
        return self._dash(actor, 'Schritt des Windes', dm_override)

    def _ally_at(self, actor, pos, reach, dm_override, allow_self=True):
        if pos is None:
            return None, 'Ziel antippen.'
        target = (((self.map_data or {}).get('tiles') or {}).get(pos) or {}).get('object')
        figure = self.get_character_or_enemy_by_name(target) if target else None
        if figure is None:
            return None, 'Auf dem Zielfeld steht keine Figur.'
        if figure is actor and not allow_self:
            return None, 'Das geht nur bei Verbündeten, nicht bei dir selbst.'
        if self.side_of(figure) != self.side_of(actor):
            return None, 'Das geht nur bei Verbündeten.'
        here = self.find_object_pos(actor.name)
        if not dm_override and (here is None or chebyshev(here, pos) > reach):
            return None, 'Ziel außer Reichweite.'
        return figure, ''

    def _feature_lay_on_hands(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._ally_at(actor, pos or self.find_object_pos(actor.name), 1, dm_override)
        if problem:
            return self._fail(problem)
        if combat.creature_type(target) in ('undead', 'construct'):
            return self._fail('Handauflegen wirkt nicht bei Untoten und Konstrukten.')
        top = target.max_hit_points if isinstance(target, Character) else getattr(target, 'max_hp', 0)
        missing = top - max(0, combat.hp_of(target))
        pool = cf.resource_left(actor, 'lay_on_hands')
        if missing <= 0:
            return self._fail(f'{target.name} hat volle TP.')
        if pool <= 0:
            return self._fail('Der Vorrat für Handauflegen ist leer.')
        healed = combat.heal(target, min(pool, missing))
        cf.spend(actor, 'lay_on_hands', healed)
        return {'success': True, 'target': self.find_object_pos(target.name),
                'text': f'{actor.name} legt {target.name} die Hände auf: +{healed} TP '
                        f"(Vorrat {cf.resource_left(actor, 'lay_on_hands')}).",
                'results': [{'name': target.name, 'pos': self.find_object_pos(target.name), 'healed': healed,
                             'damage': 0, 'note': '', 'hp': combat.hp_of(target)}]}

    def _feature_turn_undead(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'channel'):
            return self._fail('Göttliche Macht kanalisieren ist bis zur nächsten Rast verbraucht.')
        here = self.find_object_pos(actor.name)
        dc, limit = cf.channel_dc(actor), cf.destroy_undead_cr(actor)
        results, defeated, victory, parts = [], [], False, []
        for enemy in list(self.enemies):
            spot = self.find_object_pos(enemy.name)
            if (spot is None or here is None or combat.creature_type(enemy) != 'undead' or enemy.hp <= 0
                    or not self.is_opponent(actor, enemy) or chebyshev(here, spot) > TURN_RANGE
                    or not line_of_sight(self.map_data or {}, here, spot)):
                continue
            save = combat.roll_save(enemy, 'Weisheit', dc, rng)
            row = {'name': enemy.name, 'pos': spot, 'damage': 0, 'healed': 0, 'saved': save['success'],
                   'roll': f"Rettungswurf {save['total']} gegen SG {dc}", 'note': ''}
            if save['success']:
                parts.append(f'{enemy.name} widersteht')
            elif limit is not None and float(getattr(enemy, 'cr_value', 99) or 0) <= limit:
                row['damage'] = enemy.hp
                enemy.hp = 0
                row['hp'] = 0
                row['defeated'] = True
                defeated.append(enemy.name)
                victory = self.handle_character_death(enemy.name) == 'VICTORY' or victory
                parts.append(f'{enemy.name} vergeht')
            else:
                for key in ('frightened', 'incapacitated'):
                    conditions.add_from_spell(enemy, key, 10, 'Untote vertreiben', by=actor.name)
                row['conditions'] = ['Verängstigt', 'Kampfunfähig']
                parts.append(f'{enemy.name} flieht')
            results.append(row)
        text = f'{actor.name} – Untote vertreiben: ' + ('; '.join(parts) if parts else 'keine Untoten in 9 m') + '.'
        return {'success': True, 'text': text, 'results': results, 'defeated': defeated,
                'combat_result': 'VICTORY' if victory else None, 'damage_type': 'Gleißend'}

    def _feature_bardic(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._ally_at(actor, pos, BARDIC_RANGE, dm_override, allow_self=False)
        if problem:
            return self._fail(problem)
        if not isinstance(target, Character):
            return self._fail('Bardeninspiration geht nur an Helden.')
        if not self._need(actor, 'bardic'):
            return self._fail('Keine Bardeninspiration mehr übrig.')
        die = cf.bardic_die(cf.level_of(actor))
        cf.add_effect(target, 'Bardeninspiration', cf.BARDIC, 100, die=die)
        return {'success': True, 'target': self.find_object_pos(target.name),
                'text': f'{actor.name} inspiriert {target.name}: W{die} für den nächsten knappen Angriff '
                        'oder Rettungswurf.'}

    def _feature_slot_to_points(self, actor, entry, option, pos, dm_override, rng):
        key = str(option)
        if actor.current_spell_slots.get(key, 0) <= 0:
            return self._fail('Kein freier Zauberplatz auf diesem Grad.')
        if cf.resource_left(actor, 'sorcery') + option > cf.resource_max(actor, 'sorcery'):
            return self._fail('So viele Zauberpunkte passen nicht in deinen Vorrat.')
        actor.current_spell_slots[key] -= 1
        cf.regain(actor, 'sorcery', option)
        return {'success': True, 'text': f'{actor.name} wandelt einen Zauberplatz (Grad {option}) in {option} '
                                         f"Zauberpunkte um ({cf.resource_left(actor, 'sorcery')} übrig)."}

    def _feature_points_to_slot(self, actor, entry, option, pos, dm_override, rng):
        key, price = str(option), cf.FONT_COST.get(option, 99)
        if actor.current_spell_slots.get(key, 0) >= int(actor.max_spell_slots.get(key, 0) or 0):
            return self._fail('Auf diesem Grad sind alle Zauberplätze frei.')
        if not self._need(actor, 'sorcery', price):
            return self._fail(f'Dafür brauchst du {price} Zauberpunkte.')
        actor.current_spell_slots[key] = actor.current_spell_slots.get(key, 0) + 1
        return {'success': True, 'text': f'{actor.name} erschafft einen Zauberplatz (Grad {option}) aus {price} '
                                         'Zauberpunkten.'}
