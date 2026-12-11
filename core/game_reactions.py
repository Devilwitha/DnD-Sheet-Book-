"""Gelegenheitsangriffe (SRD 5.1): Reaktion, wenn eine Figur die Reichweite eines Gegners verlässt.

Verlässt eine Figur aus eigener Kraft die Nahkampfreichweite eines Gegners, der sie sieht, greift dieser einmal mit
seiner Reaktion an. Wer Rückzug genommen hat (Aktion, Schurken und Mönche auch als Bonusaktion), löst in diesem Zug
keinen Gelegenheitsangriff aus. Gestoßene, teleportierte oder von der Spielleitung frei versetzte Figuren auch nicht.

Die Figur geht ihren Weg Feld für Feld. Ein Angriff trifft sie auf dem Feld, das sie gerade verlässt; fällt sie dabei
auf 0 TP oder wird besiegt, endet die Bewegung dort. Die Spielleitung würfelt beide Seiten, wie bei den anderen
Reaktionen (Unheimliches Ausweichen, Schneidende Worte). Mixin für core.game_manager.GameManager (ohne Kivy).
"""
import random

from core import class_features as cf
from core import conditions
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev
from utils.visibility import line_of_sight

MELEE_REACH = 2  # Gegnerangriffe bis 3 m Reichweite gelten als Nahkampf (wie bei den Abwehrreaktionen)


class ReactionRules:
    def opportunity_profile(self, figure, distance):
        """(Reichweite in Feldern, Angriffswerte) für einen Gelegenheitsangriff aus ``distance`` Feldern, sonst (0, None).

        Helden nehmen ihre Nahkampfwaffe (Reichweitenwaffen 3 m), mit einer Fernkampfwaffe den waffenlosen Schlag.
        Gegner nehmen den stärksten Nahkampfangriff, der so weit reicht."""
        if isinstance(figure, Character):
            if cf.wild_shape(figure):
                profile = cf.beast_profile(figure, 0, None)
                return (self._range_of(profile), profile) if profile else (0, None)
            if figure in self.offline_players and getattr(figure, 'attacks', None):
                melee = [a for a in figure.attacks if isinstance(a, dict) and self._range_of(a) <= MELEE_REACH]
                if not melee:
                    return 1, self.bonus_attack_profile(figure)
                info = dict(max(melee, key=self._average_damage))
                info['to_hit'] = getattr(figure, 'attack_bonus', 0) + getattr(figure, 'proficiency', 0)
                return self._range_of(info), info
            profile = self._select_attack(figure)
            if not profile or profile.get('ranged'):
                return 1, self.bonus_attack_profile(figure)
            return (2 if 'Reichweite' in (profile.get('properties') or ()) else 1), profile
        attacks = [a for a in (getattr(figure, 'attacks', None) or []) if isinstance(a, dict)]
        if not attacks:
            return 1, {'name': 'Angriff', 'damage': '1d4', 'range': 1}
        melee = [a for a in attacks if distance <= self._range_of(a) <= MELEE_REACH]
        if not melee:
            reach = max([self._range_of(a) for a in attacks if self._range_of(a) <= MELEE_REACH] or [0])
            return reach, None
        best = max(melee, key=self._average_damage)
        return max(self._range_of(a) for a in attacks if self._range_of(a) <= MELEE_REACH), best

    def sees_mover(self, viewer, mover, viewer_pos, mover_pos):
        """Kann ``viewer`` die Figur auf ihrem Feld sehen? Blind sieht niemand, Unsichtbare sieht man nicht
        (außer mit Feenfeuer), Wände und geschlossene Türen verdecken."""
        if 'blinded' in conditions.active_keys(viewer):
            return False
        keys = conditions.active_keys(mover)
        if 'invisible' in keys and 'outlined' not in keys:
            return False
        return line_of_sight(self.map_data, viewer_pos, mover_pos)

    def opportunity_attackers(self, mover, leaving, entering):
        """[(Figur, Angriffswerte)] für den Schritt von ``leaving`` nach ``entering``, nach Namen sortiert."""
        out = []
        for other in self.all_figures():
            if other is mover or not self.alive(other) or not self.is_opponent(other, mover):
                continue
            pos = self.find_object_pos(other.name)
            if pos is None or self.reaction_used(other) or not conditions.can_act(other) or cf.unreachable(other):
                continue
            if isinstance(other, Enemy) and not self.is_aware(other):
                continue  # hat die Helden noch nicht bemerkt
            before, after = chebyshev(pos, leaving), chebyshev(pos, entering)
            reach, profile = self.opportunity_profile(other, before)
            if profile is None or before > reach or after <= reach:
                continue
            if not self.sees_mover(other, mover, pos, leaving):
                continue
            out.append((other, profile))
        return sorted(out, key=lambda pair: pair[0].name)

    def walk_path(self, name, path, rng=None, exploring=False):
        """Geht ``path`` Feld für Feld und löst Gelegenheitsangriffe aus (beim Erkunden außerhalb des Kampfs nicht).

        Die Figur steht danach auf dem letzten erreichten Feld (oder ist besiegt). Liefert (Index des Endfelds,
        Ereignisse wie bei auto_turn: {'type': 'attack', ..., 'opportunity': True})."""
        tiles = self.map_data['tiles']
        mover = self.get_character_or_enemy_by_name(name)
        events = []
        free = exploring or ((self.turn_action_state or {}).get('disengaged')
                             and self.get_current_turn_info()['name'] == name)
        partner = self.partner_of(name)  # Gespann: Reiter und Reittier bewegen sich zusammen (core/game_mounts.py)
        for i in range(len(path) - 1):
            ahead = self.trap_at(path[i + 1])
            if ahead is not None and ahead.get('found') and i + 1 < len(path) - 1:
                self.logger(f'{name} bleibt vor der entdeckten Falle stehen.')  # nur absichtlich hinein (Ziel)
                return i, events
            if not free and mover is not None:
                for other, profile in self.opportunity_attackers(mover, path[i], path[i + 1]):
                    self.use_reaction(other)
                    victim = self.stack_target(other, name) if partner else name
                    result = self.handle_attack(other.name, victim, dm_override=True, profile=profile,
                                                opportunity=True, rng=rng or random)
                    if not result.get('success'):
                        continue
                    result['attack_name'] = profile.get('name')
                    events.append({'type': 'attack', 'attacker': other.name, 'target': victim, 'pos': path[i],
                                   'result': result, 'opportunity': True})
                    if not self.alive(mover) or self.find_object_pos(name) != path[i]:
                        return i, events
                    if conditions.speed_factor(mover) == 0:
                        return i, events  # z. B. gepackt oder festgesetzt
                    if partner and self.partner_of(name) != partner:
                        return i, events  # das Reittier ist gefallen oder der Reiter herunter
            self.carry(path[i], path[i + 1])
            if not exploring and mover is not None and getattr(self, 'readied', None):  # Bereithalten
                for other, profile in self.readied_attackers(mover, path[i], path[i + 1]):
                    self.use_reaction(other)
                    self.end_ready(other)
                    result = self.handle_attack(other.name, name, dm_override=True, profile=profile, readied=True,
                                                rng=rng or random)
                    if not result.get('success'):
                        continue
                    result['attack_name'] = profile.get('name')
                    events.append({'type': 'attack', 'attacker': other.name, 'target': name, 'pos': path[i + 1],
                                   'result': result, 'readied': True})
                    if not self.alive(mover) or self.find_object_pos(name) is None:
                        return i + 1, events
                    if conditions.speed_factor(mover) == 0:
                        return i + 1, events
            if mover is not None and (self.map_data or {}).get('zones'):  # Wolke betreten (core/zones.py)
                hit = self.zone_triggers(mover, 'enter', rng or random, pos=path[i + 1])
                events += hit
                if hit and (not self.alive(mover) or self.find_object_pos(name) is None
                            or conditions.speed_factor(mover) == 0):
                    return i + 1, events
            if mover is not None and self.ice_step(mover, path[i + 1], rng or random):
                return i + 1, events  # auf glattem Eis ausgerutscht (core/game_terrain.py)
            if mover is not None and self.check_thin_ice(rng or random) and self.underwater(mover):
                return i + 1, events  # durchs dünne Eis gebrochen
            if mover is not None and self.hazard_step(mover, path[i + 1], rng or random):
                return i + 1, events  # Schimmel, Schleim oder Spinnweben (core/game_hazards.py)
            if mover is not None and self.trap_at(path[i + 1]) is not None:  # Falle betreten (core/game_traps.py)
                step = (path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1])
                if self._spring_trap(name, path[i + 1], tiles[path[i + 1]], rng or random, direction=step):
                    if (not self.alive(mover) or self.find_object_pos(name) != tuple(path[i + 1])
                            or conditions.speed_factor(mover) == 0 or name in (getattr(self, 'fallen', None) or ())):
                        return i + 1, events  # festgesetzt, in die Grube gestürzt oder besiegt
            noticed = self.notice_traps(mover, path[i + 1]) if isinstance(mover, Character) else []
            if any(spot in noticed for spot in path[i + 2:]):  # die eben bemerkte Falle liegt auf dem Weg
                self.logger(f'{name} bleibt vor der Falle stehen.')
                return i + 1, events
        return len(path) - 1, events

    def protection_guard(self, attacker, target):
        """Kampfstil Schutz: ein Held mit Schild neben dem Ziel, der den Angreifer sieht, legt mit seiner Reaktion
        Nachteil auf den Angriff. Liefert den Beschützer (noch ohne die Reaktion zu verbrauchen) oder None."""
        from core import items
        spot, origin = self.find_object_pos(target.name), self.find_object_pos(attacker.name)
        if spot is None or origin is None:
            return None
        for guard in sorted(self.all_characters(), key=lambda c: c.name):
            if guard is target or guard is attacker or cf.PROTECTION not in cf.styles(guard):
                continue
            if not self.alive(guard) or not conditions.can_act(guard) or self.reaction_used(guard):
                continue
            if self.side_of(guard) != self.side_of(target) or items.equipped(guard, 'schild')[1] is None:
                continue
            here = self.find_object_pos(guard.name)
            if here is not None and chebyshev(here, spot) <= 1 and self.sees_mover(guard, attacker, here, origin):
                return guard
        return None

    @staticmethod
    def opportunity_note(target, attacker_name=None):
        """Hinweis „Der Horde entkommen“ (Jäger 7): Gelegenheitsangriffe gegen den Helden haben Nachteil."""
        if (isinstance(target, Character) and cf.has_sub(target, cf.RANGER, 'hunter', 7)
                and cf.choice(target, 'hunter_defense') == 'escape'):
            return 'Der Horde entkommen'
        return ''

    # -- Zauber, die bei Angriffen wirken (Schild, Spiegelbild, Magische Waffe) -------------------
    def shield_reaction(self, target, total, armor):
        """Schild (Reaktion): Trifft ein Angriff den Helden nur knapp (Gesamtwurf unter RK + 5), wirkt er Schild mit
        dem niedrigsten freien Zauberplatz. Liefert den RK-Bonus (5) oder 0."""
        from core import spells
        if isinstance(target, Enemy):
            return self.monster_shield(target, total, armor)  # Magier, Lich (core/game_monsters.py)
        if (not isinstance(target, Character) or target.hit_points <= 0 or not conditions.can_act(target)
                or self.reaction_used(target) or cf.wild_shape(target)):
            return 0
        if not armor <= total < armor + 5:
            return 0
        level = spells.shield_slot(target)
        if level is None:
            return 0
        try:
            source = spells.pay(target, spells.SHIELD_SPELL, level)
        except ValueError:
            return 0
        self.use_reaction(target)
        cf.add_effect(target, spells.SHIELD_SPELL, cf.SHIELD_SPELL, 2, ac=5)
        target.refresh_item_effects()
        self.logger(f"{target.name} wirkt Schild als Reaktion ({source or f'Grad {level}'}): "
                    '+5 RK bis zum Beginn des nächsten eigenen Zugs.')
        return 5

    def hellish_rebuke(self, target, attacker, outcome, rng=random):
        """Höllischer Tadel (Reaktion): Wer einen Helden verletzt, der den Zauber kennt und den Angreifer in bis zu
        18 m sieht, erleidet 2W10 Feuer (+1W10 je Grad über 1), mit gelungenem Geschicklichkeitsrettungswurf die
        Hälfte. Gewirkt mit dem niedrigsten freien Grad (oder aus dem Volk). Liefert den Schaden oder None."""
        from core import combat, spells
        if (not isinstance(target, Character) or target.hit_points <= 0 or not conditions.can_act(target)
                or self.reaction_used(target) or cf.wild_shape(target) or conditions.has(target, 'feebleminded')):
            return None
        level = spells.shield_slot(target, spells.REBUKE_SPELL)
        here, there = self.find_object_pos(target.name), self.find_object_pos(attacker.name)
        if level is None or here is None or there is None or chebyshev(here, there) > spells.REBUKE_RANGE:
            return None
        if not line_of_sight(self.map_data or {}, here, there):
            return None
        try:
            source = spells.pay(target, spells.REBUKE_SPELL, level)
        except ValueError:
            return None
        self.use_reaction(target)
        dc = spells.casting_numbers(target, spells.REBUKE_SPELL)[1]
        save = combat.roll_save(attacker, 'Geschicklichkeit', dc, rng, magical=True,
                                bonus=self.save_modifiers(attacker, 'Geschicklichkeit'))
        amount = max(0, combat.roll(spells.rebuke_damage(level), rng))
        if save['success']:
            amount //= 2
        amount, note = combat.adjust_damage(attacker, amount, 'Feuer', True)
        dealt = combat.apply_damage(attacker, amount)
        hurt = dealt['damage'] + dealt['absorbed']
        roll = f"Rettungswurf {save['total']} gegen SG {dc}" + (', halbiert' if save['success'] else '')
        text = (f"{target.name} wirkt Höllischer Tadel ({source or f'Grad {level}'}): {attacker.name} erleidet "
                f"{hurt} Feuerschaden ({roll}" + (f', {note}' if note else '') + ')')
        outcome.setdefault('notes', []).append(text)
        self.logger(text + '.')
        self.after_damage(attacker, hurt, rng)
        return hurt

    @staticmethod
    def mirror_decoy(target, rng=random):
        """Spiegelbild: W20 gegen die Zahl der Trugbilder. Trifft der Angriff ein Trugbild, liefert das seine RK
        (10 + GE-Modifikator), sonst None."""
        entry = cf.effect(target, cf.MIRROR)
        images = int((entry or {}).get('images', 0) or 0)
        if not images:
            return None
        if rng.randint(1, 20) < cf.MIRROR_NEEDS.get(images, 21):
            return None
        dex = (getattr(target, 'abilities', None) or {}).get('Geschicklichkeit', 10)
        return 10 + (int(dex) - 10) // 2

    @staticmethod
    def mirror_hit(target):
        """Ein Trugbild wird getroffen und verschwindet. Liefert die Notiz."""
        entry = cf.effect(target, cf.MIRROR)
        left = max(0, int((entry or {}).get('images', 1) or 1) - 1)
        if left:
            entry['images'] = left
            return f'trifft ein Trugbild, es verschwindet (noch {left})'
        cf.remove_effect(target, cf.MIRROR)
        return 'trifft das letzte Trugbild, Spiegelbild endet'

    @staticmethod
    def spell_weapon(attacker, info, skip=False):
        """Magische Waffe: +Bonus auf Angriff und Schaden mit der Hauptwaffe, der Angriff zählt als magisch.
        Shillelagh: Keule oder Kampfstab mit W8, Zauberattribut statt Stärke (wenn besser), magisch."""
        if not isinstance(attacker, Character) or skip or cf.wild_shape(attacker) \
                or info.get('name') == 'Unbewaffneter Schlag':
            return info
        if cf.effect(attacker, cf.SHILLELAGH) is not None and cf.shillelagh_weapon(info.get('name')):
            from core import spells
            from core.rules import ability_modifier
            ability = spells.casting_ability(attacker, 'Shillelagh')
            old = info.get('ability') if info.get('ability') in attacker.abilities else 'Stärke'
            gain = ability_modifier(attacker, ability) - ability_modifier(attacker, old)
            info = dict(info, damage='1d8', magical=True, shillelagh=True)
            if gain > 0:
                try:
                    info['to_hit'] = int(info.get('to_hit', 0) or 0) + gain
                    info['damage_modifier'] = int(info.get('damage_modifier', 0) or 0) + gain
                    info['ability'] = ability
                except (TypeError, ValueError):
                    pass
        entry = cf.effect(attacker, cf.MAGIC_WEAPON)
        if entry is None or info.get('offhand'):
            return info
        bonus = int(entry.get('bonus', 1) or 1)
        info = dict(info)
        try:
            info['to_hit'] = int(info.get('to_hit', 0) or 0) + bonus
            info['damage_modifier'] = int(info.get('damage_modifier', 0) or 0) + bonus
        except (TypeError, ValueError):
            return info
        info.update(magical=True, magic_weapon=bonus)
        return info
