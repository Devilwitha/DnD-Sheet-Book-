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
            if pos is None or self.reaction_used(other) or not conditions.can_act(other):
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

    def walk_path(self, name, path, rng=None):
        """Geht ``path`` Feld für Feld und löst Gelegenheitsangriffe aus.

        Die Figur steht danach auf dem letzten erreichten Feld (oder ist besiegt). Liefert (Index des Endfelds,
        Ereignisse wie bei auto_turn: {'type': 'attack', ..., 'opportunity': True})."""
        tiles = self.map_data['tiles']
        mover = self.get_character_or_enemy_by_name(name)
        events = []
        free = (self.turn_action_state or {}).get('disengaged') and self.get_current_turn_info()['name'] == name
        for i in range(len(path) - 1):
            if not free and mover is not None:
                for other, profile in self.opportunity_attackers(mover, path[i], path[i + 1]):
                    self.use_reaction(other)
                    result = self.handle_attack(other.name, name, dm_override=True, profile=profile, opportunity=True,
                                                rng=rng or random)
                    if not result.get('success'):
                        continue
                    result['attack_name'] = profile.get('name')
                    events.append({'type': 'attack', 'attacker': other.name, 'target': name, 'pos': path[i],
                                   'result': result, 'opportunity': True})
                    if not self.alive(mover) or self.find_object_pos(name) is None:
                        return i, events
                    if conditions.speed_factor(mover) == 0:
                        return i, events  # z. B. gepackt oder festgesetzt
            tiles[path[i]]['object'] = None
            tiles[path[i + 1]]['object'] = name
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
