"""Klassenmerkmale im Spielzug: Klassenaktionen, Angriffsoptionen, Reaktionen und Konzentration.

Mixin für core.game_manager.GameManager (reine Logik, ohne Kivy). Die Regeln selbst stehen in
core/class_features.py; hier werden sie mit Karte, Zugstatus und Protokoll verbunden.
"""
import random

from core import class_features as cf
from core import combat, conditions, race_traits
from core.character import Character
from core.game_mounts import settles
from utils.map_actions import chebyshev
from utils.visibility import line_of_sight

TURN_RANGE = 6     # Untote vertreiben: 9 m
BARDIC_RANGE = 12  # Bardeninspiration: 18 m
CUTTING_RANGE = 12  # Schneidende Worte: 18 m
PRESENCE_RANGE = 6  # Einschüchternde Präsenz: 9 m
PRESERVE_RANGE = 6  # Leben bewahren: 9 m
VOLLEY_RADIUS = 2   # Salve: 3 m um den Punkt


class FeatureRules:
    # -- Aktionen im Zug --------------------------------------------------------------------
    def action_ready(self):
        """Die Aktion dieses Zugs ist noch frei (kein Angriff, Zauber oder Gegenstand)."""
        state = self.turn_action_state or {}
        return not state.get('action_used') and state.get('attacks_left', 0) > 0

    def can_attack_now(self):
        state = self.turn_action_state or {}
        return (state.get('attacks_left', 0) > 0 or state.get('bonus_attacks', 0) > 0
                or state.get('horde_attacks', 0) > 0 or state.get('haste_attacks', 0) > 0)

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
        if timing == cf.ATTACK and (self.turn_action_state or {}).get('attacks_left', 0) <= 0:
            return 'Kein Angriff mehr übrig (Packen und Stoßen ersetzen einen Angriff).'
        if timing == cf.BONUS and self.turn_action_state.get('bonus_used'):
            return 'Die Bonusaktion ist in diesem Zug schon verbraucht.'
        return self.slowed_problem(actor, timing)

    def slowed_problem(self, actor, timing):
        """Verlangsamt: Aktion oder Bonusaktion, nicht beides."""
        state = self.turn_action_state or {}
        if not conditions.has(actor, 'slowed'):
            return ''
        if timing in (cf.ACTION, cf.ATTACK) and state.get('bonus_used'):
            return 'Verlangsamt: Du hast schon eine Bonusaktion genutzt (Aktion oder Bonusaktion, nicht beides).'
        if timing == cf.BONUS and (state.get('action_used') or state.get('attacked')):
            return 'Verlangsamt: Du hast schon deine Aktion genutzt (Aktion oder Bonusaktion, nicht beides).'
        return ''

    # -- Reaktionen ---------------------------------------------------------------------------
    def reaction_used(self, figure):
        """Reaktion verbraucht, (überrascht) noch nicht verfügbar oder durch Verlangsamen gesperrt."""
        return (figure.name in getattr(self, 'reactions', {}) or figure.name in getattr(self, 'surprised', ())
                or any(conditions.has(figure, key) for key in conditions.NO_REACTION) or self.time_frozen(figure))

    def time_stopper(self):
        """Figur, die gerade im Zeitstopp ihre Züge nacheinander nimmt, oder None."""
        name = self.get_current_turn_info().get('name') if self.initiative_order else None
        actor = self.get_character_or_enemy_by_name(name) if name else None
        return actor if actor is not None and cf.effect(actor, cf.TIME_STOP) is not None else None

    def time_frozen(self, figure):
        """Zeitstopp: Für alle anderen steht die Zeit still, sie reagieren nicht."""
        stopper = self.time_stopper()
        return stopper is not None and figure is not stopper

    def end_time_stop(self, actor, reason):
        """Zeitstopp endet vorzeitig (der Zaubernde wirkt auf eine andere Kreatur). True, wenn er lief."""
        if cf.effect(actor, cf.TIME_STOP) is None:
            return False
        cf.remove_effect(actor, cf.TIME_STOP)
        self.logger(f'Zeitstopp endet: {actor.name} {reason}.')
        return True

    def time_stop_touch(self, actor, names):
        """Nach einer Aktion im Zeitstopp: Hat sie eine andere Kreatur getroffen, endet der Zeitstopp."""
        others = [n for n in names if n and n != getattr(actor, 'name', None)]
        if others and actor is not None:
            self.end_time_stop(actor, f'wirkt auf {others[0]}')

    def reveal(self, figure):
        """Unsichtbarkeit (Zauber) endet, wenn die Figur angreift oder zaubert, ebenso das Versteck.
        True, wenn sie unsichtbar war."""
        if conditions.remove(figure, conditions.HIDDEN):
            self.logger(f'{figure.name} ist nicht mehr versteckt.')
        before = conditions.entries(figure)
        kept = [e for e in before if not (e['key'] == 'invisible' and e.get('spell') == 'Unsichtbarkeit')]
        if len(kept) == len(before):
            return False
        figure.conditions = kept
        self.logger(f'{figure.name} wird sichtbar (Unsichtbarkeit endet).')
        return True

    def use_reaction(self, figure):
        if not hasattr(self, 'reactions'):
            self.reactions = {}
        self.reactions[figure.name] = getattr(self, 'round_number', 0)

    def start_of_turn_features(self, actor):
        """Reaktion wieder frei, Ausweichen und Rücksichtslos enden, Konzentration endet bei Kampfunfähigkeit,
        Überlebender (Champion 18) heilt."""
        getattr(self, 'reactions', {}).pop(getattr(actor, 'name', None), None)
        self.standard_start_of_turn(actor)  # Helfen und Bereithalten enden
        self.tidy_grapples(actor)  # Packen endet, wenn der Packende weg ist
        if isinstance(actor, Character):
            cf.start_of_turn(actor)
            hero = cf.effect(actor, cf.HEROISM)
            temp = int((hero or {}).get('temp', 0) or 0)
            if temp > int(getattr(actor, 'temp_hp', 0) or 0) and actor.hit_points > 0:
                actor.temp_hp = temp
                self.logger(f'{actor.name}: Heldenmut, {temp} temporäre TP.')
            if (actor.concentration or {}).get('spell') and (actor.hit_points <= 0 or not conditions.can_act(actor)):
                self.end_concentration(actor, 'kampfunfähig')
            if cf.has_sub(actor, cf.FIGHTER, 'champion', 18) and 0 < actor.hit_points <= actor.max_hit_points // 2:
                healed = combat.heal(actor, 5 + (actor.abilities.get('Konstitution', 10) - 10) // 2)
                if healed:
                    self.logger(f'{actor.name}: Überlebender heilt {healed} TP.')

    def condition_blocked(self, figure, key):
        """Grund, warum ein Zustand bei dieser Figur nicht wirkt, sonst ''."""
        if key in cf.FREEDOM_BLOCKS and cf.effect(figure, cf.FREEDOM) is not None:
            return 'Bewegungsfreiheit'
        if key in ('poisoned', 'frightened') and cf.effect(figure, cf.HEROES_FEAST) is not None:
            return 'Heldenmahl'
        if key == 'charmed' and cf.effect(figure, cf.MIND_BLANK) is not None:
            return 'Gedankenleere'
        if not isinstance(figure, Character):
            return 'Immunität' if key in (getattr(figure, 'condition_immune', None) or ()) else ''
        if key == 'frightened' and cf.effect(figure, cf.HEROISM) is not None:
            return 'Heldenmut'
        if key in cf.condition_immunities(figure):
            return 'Kopfloser Kampfrausch' if key in ('charmed', 'frightened') else 'Schutz der Natur'
        if key == 'charmed':
            pos = self.find_object_pos(figure.name)
            for other in self.all_characters():
                reach = cf.aura_of_devotion(other)
                if not reach or other.hit_points <= 0 or self.side_of(other) != self.side_of(figure):
                    continue
                here = self.find_object_pos(other.name)
                if other is figure or (here is not None and pos is not None and chebyshev(here, pos) <= reach):
                    return 'Aura der Hingabe'
        return ''

    def on_kill(self, attacker, victim):
        """Segen des Dunklen (Unhold): temporäre TP, wenn ein Held einen Gegner auf 0 TP bringt."""
        if not isinstance(attacker, Character) or not cf.has_sub(attacker, cf.WARLOCK, 'fiend') \
                or not self.is_opponent(attacker, victim):
            return 0
        amount = max(1, (attacker.abilities.get('Charisma', 10) - 10) // 2 + cf.level_in(attacker, cf.WARLOCK))
        if amount > int(getattr(attacker, 'temp_hp', 0) or 0):
            attacker.temp_hp = amount
            self.logger(f'{attacker.name}: Segen des Dunklen, {amount} temporäre TP.')
            return amount
        return 0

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
        casting = (getattr(self, 'castings', None) or {}).get(caster.name)
        if casting and casting.get('spell') == conc['spell']:  # Wirken über mehrere Runden bricht ab
            self.abort_casting(caster, reason)
        ended = []
        from core import light, zones
        if light.remove_map_lights(self.map_data, conc['spell'], caster.name):  # Dunkelheit, Tanzende Lichter
            ended.append(f"Karte: {conc['spell']}")
        elif zones.remove_zones(self.map_data, conc['spell'], caster.name):  # Wolken, Geisterwächter, Mondstrahl
            ended.append(f"Karte: {conc['spell']}")
        for figure in self.all_figures():
            names = conditions.end_concentration(figure, conc['spell'], caster.name)
            buffs = cf.end_spell_buffs(figure, conc['spell'], caster.name)
            names += buffs
            if cf.SPELL_BUFFS[cf.HASTE][0] in buffs and self.alive(figure):  # Lethargie nach Hast
                own_turn = self.get_current_turn_info()['name'] == figure.name
                conditions.add_from_spell(figure, 'incapacitated', 2 if own_turn else 1, 'Hast')
                names.append('Lethargie: setzt den nächsten Zug aus')
            if names:
                ended.append(f"{figure.name}: {', '.join(names)}")
        gone = self.dismiss_summons(caster.name, conc['spell'])  # Tiere herbeizaubern & Co.: verschwinden
        if gone:
            ended.append(f"{', '.join(gone)} verschwinden")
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
        """Nach Schaden: Schlafende wachen auf, Todesschutz, Schutzbund (alle Figuren); bei Helden außerdem
        Unermüdlicher Kampfrausch, Kampfrausch endet bei 0 TP, Konzentration."""
        if damage <= 0:
            return
        if conditions.wake(figure) and combat.hp_of(figure) > 0:
            self.logger(f'{figure.name} wacht durch den Schaden auf.')
        if conditions.remove(figure, 'calmed'):
            self.logger(f'{figure.name} ist nicht mehr besänftigt (Schaden).')
        self.end_polymorph(figure)
        self.domination_save(figure, rng)
        self.affliction_after_damage(figure, rng)  # Gackerfieber, Verwirrung im Wahnsinn
        self.death_ward(figure)
        self.share_bond(figure, damage, rng)
        self.massive_damage(figure, damage, rng)  # optionale Regel: Systemschock (core/game_options.py)
        if not isinstance(figure, Character):
            return
        if figure.hit_points <= 0 and cf.relentless_ready(figure):
            dc = cf.relentless_dc(figure)
            cf.spend(figure, 'relentless')
            save = combat.roll_save(figure, 'Konstitution', dc, rng, bonus=self.save_modifiers(figure, 'Konstitution'))
            if save['success']:
                figure.hit_points = 1
                figure.death_saves = {'successes': 0, 'failures': 0}
                self.logger(f"{figure.name}: Unermüdlicher Kampfrausch – bleibt mit 1 TP stehen "
                            f"(Rettungswurf {save['total']} gegen SG {dc}).")
        if race_traits.endure(figure):
            self.logger(f'{figure.name}: Unerbittliche Ausdauer – bleibt mit 1 TP stehen.')
        if figure.hit_points <= 0:
            note = cf.end_rage(figure)
            if note:
                figure.refresh_item_effects()
                self.logger(f'{figure.name}: {note} (bewusstlos).')
        self.concentration_check(figure, damage, rng)

    def _end_spell_on(self, figure, key, reason):
        """Zauberzustand endet bei einer Figur; war es ein Konzentrationszauber, endet die Konzentration darauf."""
        entry = next((e for e in conditions.entries(figure) if e['key'] == key), None)
        if entry is None:
            return None
        caster = self.get_character_or_enemy_by_name(entry.get('by')) if entry.get('by') else None
        if caster is not None and (getattr(caster, 'concentration', None) or {}).get('spell') == entry.get('spell'):
            self.end_concentration(caster, reason)
        conditions.remove(figure, key)
        return entry

    def end_polymorph(self, figure):
        """Verwandlung: Die Tiergestalt hat 1 TP. Schaden beendet sie, der Rest trifft die eigentliche Gestalt."""
        if not conditions.has(figure, 'polymorphed'):
            return False
        if isinstance(figure, Character):
            figure.hit_points = min(figure.max_hit_points, figure.hit_points + 1)
        else:
            figure.hp = min(figure.max_hp, figure.hp + 1)
        self._end_spell_on(figure, 'polymorphed', f'{figure.name} ist nicht mehr verwandelt')
        self.logger(f'{figure.name}: Die Verwandlung endet durch den Schaden.')
        return True

    def domination_save(self, figure, rng=random):
        """Beherrschen: Bei jedem Schaden ein neuer Weisheitsrettungswurf; gelingt er, endet der Zauber."""
        entry = next((e for e in conditions.entries(figure) if e['key'] == 'dominated'), None)
        if entry is None or not self.alive(figure):
            return None
        dc = int(entry.get('dc', 13) or 13)
        save = combat.roll_save(figure, 'Weisheit', dc, rng, magical=True, bonus=self.save_modifiers(figure, 'Weisheit'),
                                against=('charmed',))
        roll = f"Rettungswurf {save['total']} gegen SG {dc}"
        if save['success']:
            self._end_spell_on(figure, 'dominated', f'{figure.name} befreit sich')
            self.logger(f"{figure.name} befreit sich aus der Beherrschung ({roll}).")
        else:
            self.logger(f"{figure.name} bleibt beherrscht ({roll}).")
        return save['success']

    def death_ward(self, figure):
        """Todesschutz: Wer gerade auf 0 TP fällt, bleibt einmal mit 1 TP stehen (wer schon bei 0 TP lag, nicht)."""
        if cf.effect(figure, cf.DEATH_WARD) is None or combat.hp_of(figure) > 0:
            return False
        if isinstance(figure, Character):
            from core.rules import death_save_state
            state = death_save_state(figure)
            if state['successes'] or state['failures']:
                return False
            figure.hit_points = 1
            figure.death_saves = {'successes': 0, 'failures': 0}
        else:
            figure.hp = 1
        cf.remove_effect(figure, cf.DEATH_WARD)
        self.logger(f'{figure.name}: Todesschutz – bleibt mit 1 TP stehen.')
        return True

    def share_bond(self, figure, damage, rng=random):
        """Schutzbund: Der Zaubernde erleidet denselben Schaden wie das Ziel. Fällt er auf 0 TP, endet der Bund."""
        bond = cf.effect(figure, cf.WARDING_BOND)
        caster = self.get_character_or_enemy_by_name(bond.get('by')) if bond and bond.get('by') else None
        if caster is None or caster is figure or not self.alive(caster) or damage <= 0:
            return 0
        dealt = combat.apply_damage(caster, damage)
        hurt = dealt['damage'] + dealt['absorbed']
        self.logger(f'{caster.name} erleidet durch den Schutzbund mit {figure.name} {hurt} Schaden.')
        self.after_damage(caster, hurt, rng)
        if not self.alive(caster) and cf.remove_effect(figure, cf.WARDING_BOND):
            self.logger(f'{figure.name}: Schutzbund endet ({caster.name} hat 0 TP).')
        return hurt

    def break_sanctuary(self, figure):
        """Heiligtum endet, wenn die geschützte Figur angreift oder einen Zauber gegen Gegner wirkt."""
        if cf.remove_effect(figure, cf.SANCTUARY):
            self.logger(f'{figure.name}: Heiligtum endet.')
            return True
        return False

    def sanctuary_check(self, attacker, target, rng=random):
        """Heiligtum: Wer eine geschützte Figur angreifen will, braucht erst einen Weisheitsrettungswurf. Misslingt
        er, muss sich der Angreifer in diesem Zug ein anderes Ziel suchen. Liefert den Fehlertext oder ''."""
        ward = cf.effect(target, cf.SANCTUARY)
        if ward is None or not self.is_opponent(attacker, target):
            return ''
        own = self.get_current_turn_info()['name'] == attacker.name
        state = self.turn_action_state if own else {}
        if target.name in state.get('sanctuary_failed', ()):
            return f'Heiligtum: {attacker.name} kann {target.name} in diesem Zug nicht angreifen.'
        dc = int(ward.get('dc', 13) or 13)
        save = combat.roll_save(attacker, 'Weisheit', dc, rng, magical=True,
                                bonus=self.save_modifiers(attacker, 'Weisheit'))
        roll = f"Rettungswurf {save['total']} gegen SG {dc}"
        if save['success']:
            self.logger(f'{attacker.name} überwindet das Heiligtum von {target.name} ({roll}).')
            return ''
        if own:
            state['sanctuary_failed'] = list(state.get('sanctuary_failed', ())) + [target.name]
        text = f'Heiligtum: {attacker.name} kann {target.name} nicht angreifen ({roll}) und sucht sich ein anderes Ziel.'
        self.logger(text)
        return text

    def retaliate(self, attacker, target, info, distance, outcome, rng=random):
        """Nach einem Treffer: Feuerschild (2W8 Feuer oder Kälte für Angreifer aus 1,5 m) und Heilige Aura
        (Unholde und Untote: Konstitutionsrettungswurf oder blind) im Nahkampf, Höllischer Tadel bei Schaden (Reaktion
        des Helden). Fällt der Angreifer, steht das in outcome."""
        melee = not info.get('ranged') and self._range_of(info) <= 2
        if not self.alive(attacker) or not self.is_opponent(attacker, target):
            return
        shield = cf.effect(target, cf.FIRE_SHIELD) if melee else None
        if shield and distance is not None and distance <= 1:
            dtype = shield.get('type') or 'Feuer'
            amount, note = combat.adjust_damage(attacker, max(0, combat.roll('2d8', rng)), dtype, True)
            dealt = combat.apply_damage(attacker, amount)
            hurt = dealt['damage'] + dealt['absorbed']
            text = f'Feuerschild: {attacker.name} erleidet {hurt} {dtype}schaden' + (f' ({note})' if note else '')
            outcome.setdefault('notes', []).append(text)
            self.logger(text + '.')
            self.after_damage(attacker, hurt, rng)
        aura = cf.effect(target, cf.HOLY_AURA) if melee else None
        if (aura and self.alive(attacker) and combat.creature_type(attacker) in ('fiend', 'undead')
                and not conditions.has(attacker, 'blinded')):
            dc = int(aura.get('dc', 13) or 13)
            save = combat.roll_save(attacker, 'Konstitution', dc, rng, magical=True,
                                    bonus=self.save_modifiers(attacker, 'Konstitution'), against=('blinded',))
            roll = f"Rettungswurf {save['total']} gegen SG {dc}"
            if save['success']:
                text = f'Heilige Aura: {attacker.name} widersteht ({roll})'
            else:
                conditions.add_from_spell(attacker, 'blinded', int(aura.get('rounds', 10) or 10), 'Heilige Aura',
                                          by=aura.get('by'))
                text = f'Heilige Aura: {attacker.name} ist geblendet ({roll})'
            outcome.setdefault('notes', []).append(text)
            self.logger(text + '.')
        if self.alive(attacker) and outcome.get('damage', 0) > 0:
            self.hellish_rebuke(target, attacker, outcome, rng)
        if self.alive(attacker):
            return
        outcome['attacker_down'] = True
        if isinstance(attacker, Character):
            self.logger(f'{attacker.name} hat 0 TP.')
            if self.get_current_turn_info()['name'] == attacker.name:
                self.turn_action_state.update(movement_left=0, attacks_left=0, bonus_attacks=0)
            return
        self.on_kill(target, attacker)
        result = self.handle_character_death(attacker.name)
        if result == 'VICTORY':
            outcome['combat_result'] = 'VICTORY'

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
    def offhand_profile(self, attacker):
        """Angriff mit der Zweitwaffe: Ohne den Kampfstil zählt ein positiver Attributsmodifikator nicht zum Schaden."""
        from core import items
        from core.rules import weapon_profile
        _i, offhand = items.offhand_entry(attacker)
        if offhand is None:
            return self._select_attack(attacker)
        profile = dict(weapon_profile(attacker, offhand['name']))
        if cf.TWO_WEAPON in cf.styles(attacker):
            profile['style'] = ', '.join(s for s in (profile.get('style'), cf.STYLE_NAMES[cf.TWO_WEAPON]) if s)
        else:
            mod = (attacker.abilities.get(profile.get('ability', 'Stärke'), 10) - 10) // 2
            if mod > 0:
                profile['damage_modifier'] = int(profile.get('damage_modifier', 0) or 0) - mod
        profile['offhand'] = True
        return profile

    def _feature_offhand_attack(self, actor, entry, option, pos, dm_override, rng):
        from core import items
        if self._ruled(dm_override) and not self.turn_action_state.get('attacked'):
            return self._fail('Erst mit der Angriffsaktion und der Hauptwaffe angreifen, dann folgt die Zweitwaffe.')
        _i, offhand = items.offhand_entry(actor)
        if offhand is None:
            return self._fail('Keine Zweitwaffe bereit.')
        if self._ruled(dm_override):
            state = self.turn_action_state
            state['bonus_attacks'] = state.get('bonus_attacks', 0) + 1
            state['bonus_kind'] = 'offhand'
        return {'success': True,
                'text': f"{actor.name}: Angriff mit der Zweitwaffe ({offhand['name']}) bereit – Ziel angreifen."}

    def bonus_attack_profile(self, attacker):
        """Waffenloser Schlag für Kampfkunst-Schlag und Schlaghagel."""
        from core.rules import weapon_profile
        return weapon_profile(attacker, 'Unbewaffneter Schlag')

    def grappled_by(self, target, attacker):
        return any(e.get('key') == 'grappled' and e.get('by') == attacker.name for e in conditions.entries(target))

    def cutting_words(self, attacker, target, total, ac, notes, rng=random):
        """Schneidende Worte (Kollegium des Wissens): ein Barde der Zielseite zieht einen Inspirationswürfel ab,
        wenn das einen Treffer abwenden kann. Liefert den neuen Gesamtwurf."""
        if isinstance(attacker, Character) or total < ac:
            return total
        start = self.find_object_pos(attacker.name)
        for bard in self.all_characters():
            if not cf.has_sub(bard, cf.BARD, 'lore', 3) or bard.hit_points <= 0 or not conditions.can_act(bard):
                continue
            if self.side_of(bard) != self.side_of(target) or self.reaction_used(bard):
                continue
            die = cf.bardic_die(cf.level_in(bard, cf.BARD))
            here = self.find_object_pos(bard.name)
            if total - ac >= die or here is None or start is None or chebyshev(here, start) > CUTTING_RANGE:
                continue
            if not line_of_sight(self.map_data or {}, here, start) or not cf.spend(bard, 'bardic'):
                continue
            self.use_reaction(bard)
            cut = rng.randint(1, die)
            notes.append(f'Schneidende Worte von {bard.name} −{cut}')
            return total - cut
        return total

    def feature_modes(self, attacker, target, info, opts, adv, dis):
        """Vorteil/Nachteil durch Klassenmerkmale und Wahren Schlag (ergänzt die Listen)."""
        state = self.turn_action_state or {}
        own_turn = self.get_current_turn_info()['name'] == attacker.name
        strike = cf.effect(attacker, cf.TRUE_STRIKE)
        if strike is not None and strike.get('target') == target.name:
            cast = strike.get('round')  # erst ab dem nächsten Zug (im Kampf)
            if cast is None or not self.initiative_order or cast != int(getattr(self, 'round_number', 0) or 0):
                adv.append('Wahrer Schlag')
                cf.remove_effect(attacker, cf.TRUE_STRIKE)
                if (getattr(attacker, 'concentration', None) or {}).get('spell') == 'Wahrer Schlag':
                    attacker.concentration = {}
        if isinstance(attacker, Character):
            strength_melee = info.get('melee', True) and info.get('ability') == 'Stärke'
            if opts.get('reckless') or (own_turn and state.get('reckless') and strength_melee):
                adv.append('Rücksichtsloser Angriff')
            if opts.get('inspiration'):
                adv.append('Inspiration')
            if cf.has_feat(attacker, 'grappler') and self.grappled_by(target, attacker):
                adv.append('Ringer')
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
        if cf.effect(attacker, cf.DIVINE_FAVOR) is not None:
            total += extra(1, 4, 'Gleißend', 'Göttliche Gunst 1W4', True)
        if cf.marked_target(attacker) and cf.marked_target(attacker) == target.name:
            total += extra(1, 6, info.get('type', ''), 'Zeichen des Jägers 1W6', bool(info.get('magical')))
        brand = cf.effect(attacker, cf.BRANDING)
        if brand is not None:  # Zeichen des Richtens: beim nächsten Treffer, das Ziel wird sichtbar
            dice = int(brand.get('dice', 2) or 2)
            total += extra(dice, 6, 'Gleißend', f'Zeichen des Richtens {dice}W6', True)
            cf.remove_effect(attacker, cf.BRANDING)
            if conditions.has(target, 'invisible'):
                conditions.remove(target, 'invisible')
                notes.append(f'{target.name} wird sichtbar')
        curse = conditions.curse_of(target)
        if curse and curse[0] == 'Schaden' and curse[1] == attacker.name:
            total += extra(1, 8, 'Nekrotisch', 'Fluch 1W8', True)
        own_turn = self.get_current_turn_info()['name'] == attacker.name
        state = self.turn_action_state if own_turn else {}
        if (cf.has_sub(attacker, cf.RANGER, 'hunter', 3) and cf.choice(attacker, 'hunter_prey') == 'colossus'
                and not state.get('colossus_used') and 0 < combat.hp_of(target) < self._max_hp(target)):
            total += extra(1, 8, info.get('type', ''), 'Kolossjäger 1W8', bool(info.get('magical')))
            if own_turn:
                state['colossus_used'] = True
        if (cf.has_sub(attacker, cf.CLERIC, 'life', 8) and not state.get('divine_strike_used')
                and info.get('name') != 'Unbewaffneter Schlag'):
            dice = 2 if cf.level_in(attacker, cf.CLERIC) >= 14 else 1
            total += extra(dice, 8, 'Gleißend', f'Göttlicher Treffer {dice}W8', True)
            if own_turn:
                state['divine_strike_used'] = True
        if opts.get('hurl') and combat.creature_type(target) != 'fiend' and cf.spend(attacker, 'hurl'):
            amount = sum(rng.randint(1, 10) for _ in range(10))
            amount, note = combat.adjust_damage(target, amount, 'Psychisch', True)
            notes.append(f'Durch die Hölle geschleudert +{amount}' + (f' ({note})' if note else ''))
            total += amount
        return total

    @staticmethod
    def size_damage(attacker, damage, notes, rng=random):
        """Vergrößert: +1W4 Schaden mit Waffen; Verkleinert: −1W4 (mindestens 1)."""
        if conditions.has(attacker, 'enlarged'):
            more = rng.randint(1, 4)
            notes.append(f'Vergrößert +{more}')
            return damage + more
        if conditions.has(attacker, 'reduced'):
            less = rng.randint(1, 4)
            notes.append(f'Verkleinert −{less}')
            return max(1, damage - less)
        return damage

    @staticmethod
    def _max_hp(figure):
        return conditions.max_hp(figure)

    def open_hand_technique(self, attacker, target, kind, notes, rng=random):
        """Technik der offenen Hand nach einem Treffer des Schlaghagels."""
        if not self.alive(target):
            return
        dc = cf.ki_dc(attacker)
        if kind == 'no_reaction':
            self.use_reaction(target)
            notes.append(f'Offene Hand: {target.name} hat bis zu deinem nächsten Zug keine Reaktion')
            return
        ability = 'Geschicklichkeit' if kind == 'prone' else 'Stärke'
        save = combat.roll_save(target, ability, dc, rng, bonus=self.save_modifiers(target, ability))
        roll = f"Rettungswurf {save['total']} gegen SG {dc}"
        if save['success']:
            notes.append(f'Offene Hand: {target.name} widersteht ({roll})')
        elif kind == 'prone':
            conditions.add(target, 'prone')
            notes.append(f'Offene Hand: {target.name} liegt am Boden ({roll})')
        else:
            moved = self.push_away(attacker, target, 3)
            notes.append(f'Offene Hand: {target.name} wird {moved * 1.5:g} m weggestoßen ({roll})')

    def push_away(self, attacker, target, tiles):
        """Schiebt ``target`` bis zu ``tiles`` Felder gerade von ``attacker`` weg (nur freie, begehbare Felder)."""
        from utils.map_templates import tile_blocks
        md = self.map_data or {}
        board = md.get('tiles') or {}
        start, here = self.find_object_pos(attacker.name), self.find_object_pos(target.name)
        if start is None or here is None:
            return 0
        dr = (here[0] > start[0]) - (here[0] < start[0])
        dc = (here[1] > start[1]) - (here[1] < start[1])
        moved, pos = 0, here
        steed = board[here].get('mount') == target.name  # Reittier: der Reiter wird mitgestoßen
        for _ in range(tiles):
            nxt = (pos[0] + dr, pos[1] + dc)
            tile = board.get(nxt)
            if (not isinstance(tile, dict) or tile.get('type') == 'Wall' or tile.get('object')
                    or tile_blocks(tile)):
                break
            if steed:
                self.carry(pos, nxt)
            else:
                board[pos]['object'] = None
                if board[pos].get('mount'):  # vom Reittier gestoßen: es bleibt allein stehen
                    board[pos]['object'] = board[pos].pop('mount')
                tile['object'] = target.name
            pos, moved = nxt, moved + 1
        if moved and steed:
            self.jostled(target.name)  # Rettungswurf SG 10, sonst fällt der Reiter (core/game_mounts.py)
        if moved:
            self.after_terrain_move()  # in eine Grube gestoßen? (core/game_terrain.py)
        return moved

    def defensive_reactions(self, attacker, target, info, damage, notes, rng=random):
        """Reaktionen des getroffenen Helden: Geschosse ablenken (Mönch 3) oder Unheimliches Ausweichen (Schurke 5)."""
        if (not isinstance(target, Character) or damage <= 0 or target.hit_points <= 0
                or not conditions.can_act(target) or self.reaction_used(target)):
            return damage
        ranged = bool(info.get('ranged')) or self._range_of(info) > 2
        if ranged and cf.deflect_missiles(target):
            cut = rng.randint(1, 10) + (target.abilities.get('Geschicklichkeit', 10) - 10) // 2 + cf.level_in(target, cf.MONK)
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
    @settles
    def use_feature(self, actor_name, key, option=None, target_pos=None, *, dm_override=False, rng=random):
        """Klassenaktion ausführen (Zweite Luft, Kampfrausch, Schlaghagel, Handauflegen …)."""
        actor = self.get_character_or_enemy_by_name(actor_name)
        if not isinstance(actor, Character):
            return {'success': False, 'reason': 'Nur Helden haben Klassenmerkmale.'}
        if not isinstance(key, str) or (option is not None and type(option) is not int):
            return {'success': False, 'reason': 'Ungültiges Merkmal.'}
        entry = cf.find_action(actor, key, option, getattr(self, 'optional_rules', ()))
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
            elif entry['timing'] == cf.ATTACK:
                state = self.turn_action_state
                state['attacks_left'] = max(0, state.get('attacks_left', 0) - 1)
                state['action_used'] = True
                state['attacked'] = True
                if state['attacks_left'] <= 0:
                    self.spend_action()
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
        healed = combat.heal(actor, rng.randint(1, 10) + cf.level_in(actor, cf.FIGHTER))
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
        frenzy = option == 1
        extra = {'frenzy': True} if frenzy else {}
        cf.add_effect(actor, 'Kampfrausch (Raserei)' if frenzy else 'Kampfrausch', cf.RAGE, 10,
                      resist=list(cf.PHYSICAL), **extra)
        freed = []
        for key in sorted(cf.condition_immunities(actor) & {'charmed', 'frightened'}):
            if conditions.has(actor, key):
                conditions.remove(actor, key)
                freed.append(conditions.name(key))
        actor.refresh_item_effects()
        text = (f'{actor.name} gerät in Kampfrausch (+{cf.rage_bonus(cf.level_in(actor, cf.BARBARIAN))} '
                'Schaden, Resistenz gegen Wucht, Stich und Hieb)')
        if frenzy:
            text += ' und verfällt in Raserei'
        if freed:
            text += f" – nicht mehr {', '.join(freed)}"
        return {'success': True, 'text': text + '.'}

    def _feature_ethereal_end(self, actor, entry, option, pos, dm_override, rng):
        cf.remove_effect(actor, cf.ETHEREAL)
        return {'success': True, 'text': f'{actor.name} kehrt von der Ätherebene zurück.'}

    def _feature_end_rage(self, actor, entry, option, pos, dm_override, rng):
        note = cf.end_rage(actor)
        actor.refresh_item_effects()
        extra = f' ({note})' if note and note != 'Kampfrausch endet' else ''
        return {'success': True, 'text': f'{actor.name} beendet den Kampfrausch{extra}.'}

    def _feature_frenzy_attack(self, actor, entry, option, pos, dm_override, rng):
        if self._ruled(dm_override):
            state = self.turn_action_state
            state['bonus_attacks'] = state.get('bonus_attacks', 0) + 1
            state['bonus_kind'] = 'weapon'
        return {'success': True, 'text': f'{actor.name}: Raserei – ein Bonusangriff mit der Waffe bereit.'}

    def _monk_bonus(self, actor, strikes, ki, dm_override):
        if self._ruled(dm_override) and not self.turn_action_state.get('attacked'):
            return self._fail('Erst mit der Angriffsaktion angreifen, dann folgt der Bonusschlag.')
        if not cf.monk_ready(actor):
            return self._fail('Kampfkünste gehen nur ohne Rüstung und ohne Schild.')
        if ki and not self._need(actor, 'ki', ki):
            return self._fail('Keine Ki-Punkte mehr übrig.')
        if self._ruled(dm_override):
            self.turn_action_state['bonus_attacks'] = self.turn_action_state.get('bonus_attacks', 0) + strikes
            self.turn_action_state['bonus_kind'] = 'unarmed'
            if strikes == 2:
                self.turn_action_state['flurry_left'] = 2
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
            state = self.turn_action_state  # beritten: die eigene Bewegung (zum Absitzen) wächst
            key = 'own_movement' if 'own_movement' in state and self.ride_of(actor.name) else 'movement_left'
            state[key] = state.get(key, 0) + gained
        return {'success': True, 'text': f'{actor.name}: {label} (+{gained} Felder Bewegung).'}

    def _feature_dash(self, actor, entry, option, pos, dm_override, rng):
        return self._dash(actor, 'Spurt', dm_override)

    def _feature_retreat_dash(self, actor, entry, option, pos, dm_override, rng):
        return self._dash(actor, 'Beschleunigter Rückzug – Spurt', dm_override)

    def _feature_haste_action(self, actor, entry, option, pos, dm_override, rng):
        """Hast: eine zusätzliche, eingeschränkte Aktion pro Zug (Angriff mit einer Waffe, Spurt, Rückzug)."""
        state = self.turn_action_state if self._ruled(dm_override) else {}
        if state.get('haste_used'):
            return self._fail('Die zusätzliche Aktion durch Hast ist in diesem Zug schon verbraucht.')
        if option == 0:
            result = {'success': True, 'text': f'{actor.name}: Hast – ein zusätzlicher Waffenangriff.'}
            if state is self.turn_action_state:
                state['haste_attacks'] = 1
        elif option == 1:
            result = self._dash(actor, 'Hast – Spurt', dm_override)
        else:
            result = self._disengage(actor, 'Hast', dm_override)
        if result.get('success') and state is self.turn_action_state:
            state['haste_used'] = True
        return result

    def _feature_light_on(self, actor, entry, option, pos, dm_override, rng):
        """Fackel, Laterne, Lampe oder Kerze anzünden (Aktion): Licht um die Figur (core/light.py)."""
        from core import light
        sources = light.carried_lights(actor)
        if type(option) is not int or not 0 <= option < len(sources):
            return self._fail('Diese Lichtquelle hast du nicht dabei.')
        name, bright, dim, rounds, fuel, _pack = sources[option]
        from core import environment
        if environment.open_flame(name) and environment.douses(self.map_data):
            return self._fail(f'Bei {environment.weather_text(self.map_data)} brennt keine {name}. '
                              'Eine Laterne hält die Flamme geschützt.')
        if fuel:
            light.consume(actor, fuel)
        cf.add_effect(actor, name, cf.LIGHT_ITEM, rounds, bright=bright, dim=dim)
        return {'success': True, 'text': f'{actor.name} zündet eine {name} an ({light.light_text(bright, dim)}, '
                                         f'{light.duration_text(rounds)}).'}

    def _feature_light_off(self, actor, entry, option, pos, dm_override, rng):
        lit = cf.effect(actor, cf.LIGHT_ITEM)
        if lit is None:
            return self._fail('Du trägst kein brennendes Licht.')
        cf.remove_effect(actor, cf.LIGHT_ITEM)
        return {'success': True, 'text': f"{actor.name} löscht die {lit['name']}."}

    def _feature_move_mark(self, actor, entry, option, pos, dm_override, rng):
        """Zeichen des Jägers auf eine neue Kreatur, wenn das alte Ziel gefallen ist."""
        mark = cf.effect(actor, cf.HUNTERS_MARK)
        old = self.get_character_or_enemy_by_name(cf.marked_target(actor))
        if mark is None:
            return self._fail('Kein Zeichen des Jägers aktiv.')
        if old is not None and self.alive(old) and self.find_object_pos(old.name) is not None:
            return self._fail(f'{old.name} ist noch markiert. Erst wenn das Ziel fällt, wandert das Zeichen.')
        outcome = self._mark_target(actor, {'range': 18}, pos)
        if not outcome.get('success'):
            return outcome
        mark['target'] = outcome['results'][0]['name']
        return dict(outcome, text=f"{actor.name}: Zeichen des Jägers – {outcome['results'][0]['note']}.")

    def _feature_cunning_dash(self, actor, entry, option, pos, dm_override, rng):
        return self._dash(actor, 'Spurt als Bonusaktion', dm_override)

    def _feature_step_of_wind(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'ki'):
            return self._fail('Keine Ki-Punkte mehr übrig.')
        if option == 1:
            return self._disengage(actor, 'Schritt des Windes', dm_override)
        return self._dash(actor, 'Schritt des Windes', dm_override)

    def _disengage(self, actor, label, dm_override):
        """Rückzug: Die Bewegung in diesem Zug löst keine Gelegenheitsangriffe aus (core/game_reactions.py)."""
        if self._ruled(dm_override):
            self.turn_action_state['disengaged'] = True
        return {'success': True, 'text': f'{actor.name}: {label} – Rückzug, keine Gelegenheitsangriffe in diesem Zug.'}

    def _feature_disengage(self, actor, entry, option, pos, dm_override, rng):
        return self._disengage(actor, 'Rückzug', dm_override)

    def _feature_cunning_disengage(self, actor, entry, option, pos, dm_override, rng):
        return self._disengage(actor, 'Gewandtes Handeln', dm_override)

    def _ally_at(self, actor, pos, reach, dm_override, allow_self=True):
        if pos is None:
            return None, 'Ziel antippen.'
        figure = self.figure_on(pos, lambda f: self.side_of(f) == self.side_of(actor) and (allow_self or f is not actor))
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
        pool = cf.resource_left(actor, 'lay_on_hands')
        if option == 1:  # 5 TP: ein Gift neutralisieren oder eine Krankheit heilen
            if pool < 5:
                return self._fail('Dafür braucht es 5 TP im Vorrat.')
            note = combat.cure(target, ('poisoned', 'diseased'), one=True)
            if not note:
                return self._fail(f'{target.name} ist weder vergiftet noch krank.')
            cf.spend(actor, 'lay_on_hands', 5)
            return {'success': True, 'target': self.find_object_pos(target.name),
                    'text': f"{actor.name} legt {target.name} die Hände auf: {note} "
                            f"(Vorrat {cf.resource_left(actor, 'lay_on_hands')}).",
                    'results': [{'name': target.name, 'pos': self.find_object_pos(target.name), 'healed': 0,
                                 'damage': 0, 'note': note, 'hp': combat.hp_of(target)}]}
        missing = conditions.max_hp(target) - max(0, combat.hp_of(target))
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
        return self._turn(actor, ('undead',), cf.channel_dc(actor), cf.destroy_undead_cr(actor), 'Untote vertreiben')

    def _feature_turn_unholy(self, actor, entry, option, pos, dm_override, rng):
        return self._turn(actor, ('undead', 'fiend'), cf.channel_dc(actor, cf.PALADIN), None, 'Unheilige vertreiben')

    def _turn(self, actor, kinds, dc, limit, label):
        rng = random
        if not self._need(actor, 'channel'):
            return self._fail('Göttliche Macht kanalisieren ist bis zur nächsten Rast verbraucht.')
        here = self.find_object_pos(actor.name)
        results, defeated, victory, parts = [], [], False, []
        for enemy in list(self.enemies):
            spot = self.find_object_pos(enemy.name)
            if (spot is None or here is None or combat.creature_type(enemy) not in kinds or enemy.hp <= 0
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
                    conditions.add_from_spell(enemy, key, 10, label, by=actor.name)
                row['conditions'] = ['Verängstigt', 'Kampfunfähig']
                parts.append(f'{enemy.name} flieht')
            results.append(row)
        nobody = 'keine Untoten in 9 m' if kinds == ('undead',) else 'keine Unholde oder Untoten in 9 m'
        text = f'{actor.name} – {label}: ' + ('; '.join(parts) if parts else nobody) + '.'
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
        die = cf.bardic_die(cf.level_in(actor, cf.BARD))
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

    # -- Unterklassen ---------------------------------------------------------------------------
    def _foe_at(self, actor, pos, reach, dm_override):
        if pos is None:
            return None, 'Ziel antippen.'
        figure = self.figure_on(pos, lambda f: f is not actor and self.is_opponent(actor, f))
        if figure is None or figure is actor:
            return None, 'Auf dem Zielfeld steht kein Gegner.'
        if not self.is_opponent(actor, figure) or not self.alive(figure):
            return None, 'Das geht nur gegen Gegner.'
        here = self.find_object_pos(actor.name)
        if not dm_override and (here is None or chebyshev(here, pos) > reach):
            return None, 'Ziel außer Reichweite.'
        if not dm_override and reach > 1 and not line_of_sight(self.map_data or {}, here, pos):
            return None, 'No line of sight.'
        return figure, ''

    def _heal_row(self, figure, healed):
        return {'name': figure.name, 'pos': self.find_object_pos(figure.name), 'healed': healed, 'damage': 0,
                'note': '', 'hp': combat.hp_of(figure)}

    def _feature_intimidate(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._foe_at(actor, pos, PRESENCE_RANGE, dm_override)
        if problem:
            return self._fail(problem)
        dc = cf.presence_dc(actor)
        save = combat.roll_save(target, 'Weisheit', dc, rng)
        roll = f"Rettungswurf {save['total']} gegen SG {dc}"
        row = {'name': target.name, 'pos': pos, 'damage': 0, 'healed': 0, 'saved': save['success'], 'roll': roll,
               'note': ''}
        if save['success']:
            text = f'{actor.name} – Einschüchternde Präsenz: {target.name} widersteht ({roll}).'
        else:
            conditions.add_from_spell(target, 'frightened', 2, 'Einschüchternde Präsenz', by=actor.name)
            row['conditions'] = ['Verängstigt']
            text = f'{actor.name} – Einschüchternde Präsenz: {target.name} ist verängstigt ({roll}).'
        return {'success': True, 'text': text, 'target': pos, 'results': [row]}

    def _feature_wholeness(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'wholeness'):
            return self._fail('Ganzheit des Körpers ist bis zur langen Rast verbraucht.')
        healed = combat.heal(actor, 3 * cf.level_in(actor, cf.MONK))
        return {'success': True, 'text': f'{actor.name} – Ganzheit des Körpers: +{healed} TP.',
                'results': [self._heal_row(actor, healed)]}

    def _feature_sacred_weapon(self, actor, entry, option, pos, dm_override, rng):
        if not self._need(actor, 'channel'):
            return self._fail('Göttliche Macht kanalisieren ist bis zur nächsten Rast verbraucht.')
        bonus = max(1, (actor.abilities.get('Charisma', 10) - 10) // 2)
        cf.add_effect(actor, 'Heilige Waffe', cf.SACRED, 10, bonus=bonus)
        return {'success': True, 'text': f'{actor.name} weiht die Waffe: +{bonus} auf Angriffe, magisch (1 Minute).'}

    def _feature_preserve_life(self, actor, entry, option, pos, dm_override, rng):
        here = self.find_object_pos(actor.name)
        wounded = []
        for figure in self.all_figures():
            spot = self.find_object_pos(figure.name)
            if (spot is None or here is None or self.side_of(figure) != self.side_of(actor)
                    or chebyshev(here, spot) > PRESERVE_RANGE
                    or combat.creature_type(figure) in ('undead', 'construct')):
                continue
            cap = self._max_hp(figure) // 2 - max(0, combat.hp_of(figure))
            if cap > 0:
                wounded.append((combat.hp_of(figure) / max(1, self._max_hp(figure)), figure.name, figure, cap))
        if not wounded:
            return self._fail('Niemand in 9 m hat weniger als die Hälfte seiner TP.')
        if not self._need(actor, 'channel'):
            return self._fail('Göttliche Macht kanalisieren ist bis zur nächsten Rast verbraucht.')
        pool = 5 * cf.level_in(actor, cf.CLERIC)
        rows, parts = [], []
        for _ratio, _name, figure, cap in sorted(wounded, key=lambda w: (w[0], w[1])):
            if pool <= 0:
                break
            healed = combat.heal(figure, min(pool, cap))
            pool -= healed
            rows.append(self._heal_row(figure, healed))
            parts.append(f'{figure.name} +{healed}')
        return {'success': True, 'results': rows,
                'text': f"{actor.name} – Leben bewahren: {', '.join(parts)} TP."}

    def _feature_affinity_resist(self, actor, entry, option, pos, dm_override, rng):
        kind = cf.dragon_type(actor)
        if not kind or not self._need(actor, 'sorcery'):
            return self._fail('Dafür brauchst du 1 Zauberpunkt.')
        cf.add_effect(actor, f'Resistenz gegen {kind}', cf.AFFINITY, 600, resist=[kind])
        return {'success': True, 'text': f'{actor.name}: Elementare Affinität, 1 Stunde Resistenz gegen {kind}.'}

    def _multi_attack(self, actor, targets, label, rng):
        rows, parts, defeated, victory = [], [], [], False
        for enemy in targets:
            outcome = self.handle_attack(actor.name, enemy.name, dm_override=True, rng=rng)
            if not outcome.get('success'):
                continue
            hit = outcome.get('hit')
            rows.append({'name': enemy.name, 'pos': self.find_object_pos(enemy.name),
                         'damage': outcome.get('damage', 0), 'healed': 0, 'note': '' if hit else 'verfehlt',
                         'hp': outcome.get('target_hp'), 'roll': outcome.get('roll_detail', ''),
                         'defeated': bool(outcome.get('defeated'))})
            parts.append(f"{enemy.name} {'−' + str(outcome.get('damage', 0)) if hit else 'verfehlt'}")
            if outcome.get('defeated'):
                defeated.append(enemy.name)
            victory = victory or outcome.get('combat_result') == 'VICTORY'
        if not rows:
            return self._fail('Kein Gegner in Reichweite.')
        return {'success': True, 'results': rows, 'defeated': defeated,
                'combat_result': 'VICTORY' if victory else None,
                'text': f"{actor.name} – {label}: {', '.join(parts)}."}

    def _feature_whirlwind(self, actor, entry, option, pos, dm_override, rng):
        profile = self._select_attack(actor)
        if not profile.get('melee', True):
            return self._fail('Wirbelangriff geht nur mit einer Nahkampfwaffe.')
        here = self.find_object_pos(actor.name)
        reach = max(1, self._range_of(profile))
        targets = []
        for enemy in self.all_figures():
            spot = self.find_object_pos(enemy.name)
            if (spot is not None and here is not None and self.is_opponent(actor, enemy) and self.alive(enemy)
                    and chebyshev(spot, here) <= reach):
                targets.append(enemy)
        return self._multi_attack(actor, targets, 'Wirbelangriff', rng)

    def _feature_volley(self, actor, entry, option, pos, dm_override, rng):
        profile = self._select_attack(actor)
        if profile.get('melee', True):
            return self._fail('Salve geht nur mit einer Fernkampfwaffe.')
        if pos is None:
            return self._fail('Zielfeld antippen.')
        here = self.find_object_pos(actor.name)
        if here is None or (not dm_override and chebyshev(here, pos) > self._range_of(profile)):
            return self._fail('Ziel außer Reichweite.')
        targets = []
        for enemy in self.all_figures():
            spot = self.find_object_pos(enemy.name)
            if (spot is not None and self.is_opponent(actor, enemy) and self.alive(enemy)
                    and chebyshev(spot, pos) <= VOLLEY_RADIUS and line_of_sight(self.map_data or {}, here, spot)):
                targets.append(enemy)
        return self._multi_attack(actor, targets, 'Salve', rng)

    def _feature_breath(self, actor, entry, option, pos, dm_override, rng):
        """Odemwaffe der Drachenblütigen: Linie oder Kegel vom eigenen Feld, Rettungswurf für halben Schaden."""
        info = race_traits.breath(actor)
        if info is None:
            return self._fail('Erst die Drachenabstammung wählen (Klassenwahlen im Charakterbogen).')
        if pos is None:
            return self._fail('Richtung antippen: ein Feld neben oder vor der Figur.')
        if cf.resource_left(actor, 'breath') <= 0:
            return self._fail('Die Odemwaffe ist bis zur nächsten Rast verbraucht.')
        ability = {'kind': 'save', 'save': info['save'], 'dc': info['dc'], 'damage': info['damage'],
                   'type': info['type'], 'half': True, 'area': info['area']}
        outcome = self._resolve_ability(actor.name, ability, pos, info['name'], rng, log=False)
        if outcome.get('success'):
            cf.spend(actor, 'breath')
        return outcome

    def _feature_wild_shape(self, actor, entry, option, pos, dm_override, rng):
        choices = {index: name for index, name, _data in cf.wild_shape_beasts(actor)}
        if option not in choices:
            return self._fail('Bitte ein Tier aus der Liste wählen.')
        if not self._need(actor, 'wild_shape'):
            return self._fail('Tiergestalt ist bis zur nächsten Rast verbraucht.')
        name = choices[option]
        hp = cf.start_wild_shape(actor, name)
        if self._ruled(dm_override):  # Aktionsschub danach: Angriffe des Tiers
            self.turn_action_state['attacks_per_action'] = cf.attacks_per_action(actor)
        return {'success': True, 'text': f'{actor.name} nimmt die Gestalt an: {name} ({hp} TP, RK {actor.armor_class}).'}

    def _feature_wild_shape_end(self, actor, entry, option, pos, dm_override, rng):
        cf.end_wild_shape(actor)
        return {'success': True, 'text': f'{actor.name} kehrt in die eigene Gestalt zurück.'}

    @staticmethod
    def _check_bonus(figure, skills):
        """Bester Fertigkeitsbonus aus ``skills`` (Gegner: Rettungswurf auf das Attribut als Näherung)."""
        if isinstance(figure, Character):
            from core.rules import skill_bonus
            return max(skill_bonus(figure, s) for s in skills)
        abilities = {'Athletik': 'Stärke', 'Akrobatik': 'Geschicklichkeit'}
        return max(combat.save_bonus(figure, abilities[s]) for s in skills)

    def _contest(self, actor, target, rng):
        mine = self.check_die(actor, rng) + self._check_bonus(actor, ('Athletik',))
        theirs = self.check_die(target, rng) + self._check_bonus(target, ('Athletik', 'Akrobatik'))
        return mine >= theirs, f'Athletik {mine} gegen {theirs}'

    @staticmethod
    def check_die(figure, rng, adv=(), dis=()):
        """W20 eines Attributswurfs mit Vorteil/Nachteil (Gründe) und Nachteil durch Zustände (Vergiftet …)."""
        mode = conditions.combine(list(adv), list(dis) + conditions.check_disadvantage(figure))
        if mode == conditions.NORMAL:
            return race_traits.luck(figure, rng.randint(1, 20), rng)[0]
        return race_traits.d20(figure, rng, mode)[0]

    def _feature_grapple(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._foe_at(actor, pos, 1, dm_override)
        if problem:
            return self._fail(problem)
        blocked = self.condition_blocked(target, 'grappled')
        if blocked:
            return self._fail(f'{target.name} kann nicht gepackt werden ({blocked}).')
        won, roll = self._contest(actor, target, rng)
        row = {'name': target.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': '', 'roll': roll, 'saved': not won}
        if not won:
            return {'success': True, 'target': pos, 'results': [row],
                    'text': f'{actor.name} versucht {target.name} zu packen – misslungen ({roll}).'}
        escape = 8 + cf.proficiency(actor) + max(0, (actor.abilities.get('Stärke', 10) - 10) // 2)
        conditions.add_from_spell(target, 'grappled', 0, 'Packen', 'Stärke', escape, by=actor.name)
        row['conditions'] = ['Gepackt']
        return {'success': True, 'target': pos, 'results': [row],
                'text': f'{actor.name} packt {target.name} ({roll}). Am Ende jedes Zugs darf sich {target.name} '
                        f'mit einem Stärkerettungswurf gegen SG {escape} befreien.'}

    def _feature_shove(self, actor, entry, option, pos, dm_override, rng):
        target, problem = self._foe_at(actor, pos, 1, dm_override)
        if problem:
            return self._fail(problem)
        won, roll = self._contest(actor, target, rng)
        row = {'name': target.name, 'pos': pos, 'damage': 0, 'healed': 0, 'note': '', 'roll': roll, 'saved': not won}
        if not won:
            return {'success': True, 'target': pos, 'results': [row],
                    'text': f'{actor.name} versucht {target.name} zu stoßen – misslungen ({roll}).'}
        if option == 1:
            moved = self.push_away(actor, target, 1)
            text = f'{actor.name} stößt {target.name} ' + ('1,5 m weg' if moved else 'an, aber dahinter ist kein Platz')
        else:
            conditions.add(target, 'prone')
            row['conditions'] = ['Liegend']
            text = f'{actor.name} stößt {target.name} um'
        return {'success': True, 'target': self.find_object_pos(target.name), 'results': [row],
                'text': f'{text} ({roll}).'}
