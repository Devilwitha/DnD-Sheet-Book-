"""Standardaktionen im Kampf (SRD 5.1): Helfen, Verstecken, Suchen und Bereithalten.

Helfen       Ein Gegner neben dem Helfer wird abgelenkt: Der nächste Angriff eines Verbündeten gegen ihn bis zum
             nächsten Zug des Helfers hat Vorteil.
Verstecken   Wurf auf Heimlichkeit gegen die passive Wahrnehmung aller aufmerksamen Gegner. Nur möglich, wenn kein
             Gegner die Figur deutlich sieht: Er hat keine Sichtlinie, sieht sie im Dunkeln nicht, oder sie steht in
             mindestens halber Deckung (auch hinter einer Figur). Versteckt hat sie Vorteil beim Angriff, Angriffe
             gegen sie Nachteil. Es endet beim Angreifen, beim Zaubern, wenn ein aufmerksamer Gegner sie ohne
             Deckung deutlich sieht, oder wenn ein Gegner sie mit der Aktion Suchen findet. Sind alle Helden versteckt
             und schlägt ihr schwächster Wurf die passive Wahrnehmung eines Gegners, der sie noch nicht bemerkt hat,
             bemerkt er sie auch nicht (Schleichen, Überraschung).
Suchen       Wurf auf Wahrnehmung: verborgene Fallen bis 6 Felder (9 m) in Sicht werden sichtbar (SG der Falle,
             sonst 15), versteckte Gegner in Sicht werden gefunden (gegen ihren Wurf auf Heimlichkeit). Mit
             passiver Wahrnehmung bemerkt ein Held eine Falle neben sich auch ohne Suchen.
Bereithalten Bis zum nächsten eigenen Zug: Betritt ein Gegner die Reichweite der Waffe, greift der Held ihn einmal
             mit seiner Reaktion an.

Mixin für core.game_manager.GameManager (ohne Kivy).
"""
import random

from core import conditions
from core import class_features as cf
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev
from utils.map_templates import item_key

SEARCH_RANGE = 6  # Felder (9 m): so weit findet Suchen verborgene Fallen
NOTICE_RANGE = 1  # passive Wahrnehmung: Fallen auf Nachbarfeldern
TRAP_DC = 15


def perception_bonus(figure):
    """Bonus auf Wahrnehmung: Helden nach Fertigkeit, Gegner nach passiver Wahrnehmung (sonst Weisheit)."""
    if isinstance(figure, Character):
        from core.rules import skill_bonus
        return skill_bonus(figure, 'Wahrnehmung')
    passive = getattr(figure, 'passive_perception', None)
    if type(passive) is int:
        return passive - 10
    return int((getattr(figure, 'saves', None) or {}).get('Weisheit', 0) or 0)


def passive_perception(figure):
    return 10 + perception_bonus(figure)


def stealth_bonus(figure):
    """(Bonus auf Heimlichkeit, Nachteil durch Rüstung)."""
    if isinstance(figure, Character):
        from core import items
        from core.rules import skill_bonus
        return skill_bonus(figure, 'Heimlichkeit'), items.stealth_disadvantage(figure)
    stealth = getattr(figure, 'stealth', None)
    if type(stealth) is int:
        return stealth, False
    return int((getattr(figure, 'saves', None) or {}).get('Geschicklichkeit', 0) or 0), False


TOOLS = 'Diebeswerkzeug'


def carries(character, name):
    return any(isinstance(e, dict) and name in (e.get('name'), e.get('item')) and e.get('quantity', 1) != 0
               for e in (getattr(character, 'inventory', None) or []))


def disarm_bonus(character):
    """Geschicklichkeit, mit Übung im Diebeswerkzeug der Übungsbonus (Expertise doppelt)."""
    from core.rules import ability_modifier, proficiency_bonus
    from core.items import _proficiency_entries
    bonus = ability_modifier(character, 'Geschicklichkeit')
    if TOOLS in _proficiency_entries(character):
        bonus += proficiency_bonus(character.level) * (2 if TOOLS in cf.expertise(character) else 1)
    return bonus


def trap_dc(furniture):
    """SG zum Finden der Falle (Fallenart, core/traps.py) oder des Grünschleims (core/hazards.py)."""
    from core import hazards, traps
    if hazards.kind_of(furniture) == hazards.SLIME:
        return hazards.SLIME_FIND
    return traps.find_dc(furniture)


def _findable(furniture):
    """Verborgen und mit Wahrnehmung zu finden: Fallen und Grünschleim."""
    from core import hazards
    return isinstance(furniture, dict) and not furniture.get('found') and (
        item_key(furniture.get('type')) == 'trap' or hazards.kind_of(furniture) == hazards.SLIME)


def _found_label(furniture, steps):
    from core import hazards, traps
    away = f"{steps} {'Feld' if steps == 1 else 'Felder'} entfernt"
    if hazards.kind_of(furniture) == hazards.SLIME:
        return f'Grünschleim an der Decke {away}'
    return f'eine Falle {away} ({traps.label(furniture)})'


class StandardActions:
    # -- Helfen ---------------------------------------------------------------------------------
    def _feature_help(self, actor, entry, option, pos, dm_override, rng):
        target = self._figure_at(pos)
        origin = self.find_object_pos(actor.name)
        if target is None or not self.is_opponent(actor, target) or not self.alive(target):
            return self._fail('Einen Gegner antippen, den du ablenkst.')
        if origin is None or chebyshev(origin, pos) > 1:
            return self._fail('Helfen geht nur gegen einen Gegner direkt neben dir.')
        if not hasattr(self, 'helps'):
            self.helps = {}
        self.helps[target.name] = actor.name
        return {'success': True, 'text': f'{actor.name} lenkt {target.name} ab: Der nächste Angriff eines '
                                         f'Verbündeten gegen {target.name} hat Vorteil.'}

    def help_mode(self, attacker, target, consume=True):
        """Vorteilsgrund durch Helfen (und verbraucht ihn), sonst None."""
        helper_name = (getattr(self, 'helps', None) or {}).get(getattr(target, 'name', None))
        helper = self.get_character_or_enemy_by_name(helper_name) if helper_name else None
        if helper is None or attacker is helper or self.side_of(attacker) != self.side_of(helper):
            return None
        if consume:
            self.helps.pop(target.name, None)
        return f'Hilfe ({helper.name})'

    def end_helps(self, helper):
        """Zu Beginn des eigenen Zugs endet die Ablenkung."""
        helps = getattr(self, 'helps', None) or {}
        for target in [t for t, by in helps.items() if by == getattr(helper, 'name', None)]:
            helps.pop(target, None)

    # -- Verstecken -----------------------------------------------------------------------------
    def watchers(self, figure):
        """Aufmerksame Gegner, die ``figure`` bemerken könnten (bei Bewusstsein, auf der Karte)."""
        out = []
        for other in self.all_figures():
            if other is figure or not self.alive(other) or not self.is_opponent(other, figure):
                continue
            if self.find_object_pos(other.name) is None or 'unconscious' in conditions.active_keys(other):
                continue
            if isinstance(other, Enemy) and not self.is_aware(other):
                continue
            out.append(other)
        return out

    def sees_clearly(self, viewer, figure):
        """Sieht ``viewer`` die Figur deutlich: Sichtlinie, genug Licht, nicht unsichtbar und ohne Deckung?"""
        a, b = self.find_object_pos(viewer.name), self.find_object_pos(figure.name)
        if a is None or b is None or not self.can_see(a, b) or not self.figure_sees(viewer, figure):
            return False
        keys = conditions.active_keys(figure)
        if 'invisible' in keys and 'outlined' not in keys:
            from core.light import sees_invisible
            if not sees_invisible(viewer, chebyshev(a, b)):
                return False
        from utils.cover import cover_bonus
        return not cover_bonus(self.map_data, a, b)

    def _feature_hide(self, actor, entry, option, pos, dm_override, rng):
        return self.hide_action(actor, rng, dm_override)

    def _feature_cunning_hide(self, actor, entry, option, pos, dm_override, rng):
        return self.hide_action(actor, rng, dm_override)

    def hide_action(self, actor, rng=random, dm_override=False):
        watchers = self.watchers(actor)
        seen_by = [w.name for w in watchers if self.sees_clearly(w, actor)]
        if seen_by and not dm_override:
            return self._fail(f"{actor.name} kann sich nicht verstecken: {', '.join(sorted(seen_by))} "
                              'sieht die Figur deutlich. Deckung, Dunkelheit oder eine Wand dazwischen helfen.')
        bonus, clumsy = stealth_bonus(actor)
        from core import race_traits
        die, _again = race_traits.d20(actor, rng, conditions.DISADVANTAGE if clumsy else conditions.NORMAL)
        total = die + bonus
        roll = f"Heimlichkeit {die} {bonus:+d} = {total}" + (' (Nachteil durch Rüstung)' if clumsy else '')
        spotter = max(watchers, key=passive_perception, default=None)
        if spotter is not None and self.passive_of(spotter) >= total:
            conditions.remove(actor, conditions.HIDDEN)
            return {'success': True, 'text': f'{actor.name} versucht sich zu verstecken ({roll}), aber '
                                             f'{spotter.name} bemerkt die Figur (passive Wahrnehmung '
                                             f'{self.passive_of(spotter)}).'}
        conditions.hide(actor, total)
        return {'success': True, 'text': f'{actor.name} versteckt sich ({roll}).'}

    def passive_of(self, figure):
        """Passive Wahrnehmung auf dieser Karte: Starker Regen oder Schneefall gibt Nachteil (−5)."""
        from core import environment
        return passive_perception(figure) - (environment.RAIN_PASSIVE if environment.rainy(self.map_data) else 0)

    def perception_die(self, rng=random):
        """W20 für einen Wurf auf Wahrnehmung: bei starkem Regen oder Schneefall mit Nachteil. Liefert (Wurf, Text)."""
        from core import environment
        if not environment.rainy(self.map_data):
            return rng.randint(1, 20), ''
        first, second = rng.randint(1, 20), rng.randint(1, 20)
        return min(first, second), f' (Nachteil durch Regen: {first}/{second})'

    def unhide(self, figure, reason):
        if conditions.remove(figure, conditions.HIDDEN):
            self.logger(f'{figure.name} ist nicht mehr versteckt ({reason}).')
            return True
        return False

    def check_hidden(self, figure):
        """Nach einer Bewegung: Sieht ein aufmerksamer Gegner die versteckte Figur deutlich (Sichtlinie, Licht, ohne
        Deckung), ist sie entdeckt. Liefert seinen Namen oder None."""
        if conditions.stealth_of(figure) is None:
            return None
        for watcher in sorted(self.watchers(figure), key=lambda w: w.name):
            if self.sees_clearly(watcher, figure):
                self.unhide(figure, f'{watcher.name} sieht sie')
                return watcher.name
        return None

    # -- Suchen ---------------------------------------------------------------------------------
    def _feature_search(self, actor, entry, option, pos, dm_override, rng):
        bonus = perception_bonus(actor)
        die, note = self.perception_die(rng)
        total = die + bonus
        found = self.search_around(actor, total)
        found += self.search_needles(actor, rng)  # Giftnadel im Schloss: Nachforschungen (core/game_traps.py)
        roll = f'Wahrnehmung {die} {bonus:+d} = {total}{note}'
        if not found:
            return {'success': True, 'text': f'{actor.name} sucht ({roll}) und findet nichts.'}
        return {'success': True, 'text': f"{actor.name} sucht ({roll}) und findet: {', '.join(found)}."}

    def search_around(self, actor, total, reach=SEARCH_RANGE):
        """Verborgene Fallen in Sicht und versteckte Gegner mit dem Wurf ``total`` finden. Liefert Texte."""
        found = []
        origin = self.find_object_pos(actor.name)
        tiles = (self.map_data or {}).get('tiles') or {}
        if origin is not None:
            for spot, tile in sorted(tiles.items()):
                furniture = tile.get('furniture') if isinstance(tile, dict) else None
                if not _findable(furniture) or chebyshev(origin, spot) > reach or not self.can_see(origin, spot):
                    continue
                if total >= trap_dc(furniture):
                    furniture['found'] = True
                    steps = chebyshev(origin, spot)
                    found.append(_found_label(furniture, steps))
            for spot in self.find_secret_doors(origin, total, reach):  # core/game_traps.py
                steps = chebyshev(origin, spot)
                found.append(f"eine Geheimtür {steps} {'Feld' if steps == 1 else 'Felder'} entfernt")
        for other in self.all_figures():
            stealth = conditions.stealth_of(other)
            if stealth is None or not self.is_opponent(actor, other):
                continue
            a, b = origin, self.find_object_pos(other.name)
            if a is None or b is None or not self.can_see(a, b):
                continue
            if total >= stealth:
                self.unhide(other, f'{actor.name} findet sie')
                found.append(other.name)
        return found

    def notice_traps(self, figure, pos):
        """Passive Wahrnehmung: Fallen auf Nachbarfeldern bemerken. Liefert die gefundenen Felder."""
        if not isinstance(figure, Character):
            return []
        tiles = (self.map_data or {}).get('tiles') or {}
        passive = self.passive_of(figure)
        out = []
        for spot, tile in tiles.items():
            furniture = tile.get('furniture') if isinstance(tile, dict) else None
            if (_findable(furniture) and chebyshev(pos, spot) <= NOTICE_RANGE and spot != pos
                    and passive >= trap_dc(furniture)):
                furniture['found'] = True
                out.append(spot)
        if out:
            from core import hazards
            slime = sum(1 for spot in out if hazards.at(tiles[spot]) == hazards.SLIME)
            count = len(out) - slime
            what = (['eine verborgene Falle' if count == 1 else f'{count} verborgene Fallen'] if count else []) + (
                ['Grünschleim an der Decke'] if slime else [])
            self.logger(f"{figure.name} bemerkt {' und '.join(what)} direkt daneben (passive Wahrnehmung {passive}).")
        doors = self.find_secret_doors(pos, passive, NOTICE_RANGE)
        if doors:
            self.logger(f"{figure.name} bemerkt {'eine Geheimtür' if len(doors) == 1 else f'{len(doors)} Geheimtüren'} "
                        f'direkt daneben (passive Wahrnehmung {passive}).')
            found = [{'name': figure.name, 'pos': spot} for spot in doors]
            self.secret_found = list(getattr(self, 'secret_found', None) or [])[-7:] + found
        return sorted(out)

    def seek_hidden(self, actor, rng=random):
        """Gegner-KI: Sieht sie keinen Helden, sucht sie die Versteckten (Aktion). Liefert gefundene Namen."""
        bonus = perception_bonus(actor)
        die, _note = self.perception_die(rng)
        found = self.search_around(actor, die + bonus, reach=0)
        self.turn_action_state.update(action_used=True, attacks_left=0)
        self.logger(f'{actor.name} sucht (Wahrnehmung {die} {bonus:+d} = {die + bonus})'
                    + (f": findet {', '.join(found)}." if found else ' und findet niemanden.'))
        return found

    def disarm_trap(self, name, pos, rng=random, dm_override=False):
        """Entdeckte Falle entschärfen (Aktion im Kampf, core/traps.py). Druckplatten und Gruben: ein Eisendorn unter
        Platte oder Abdeckung, ohne Wurf. Stolperdrähte und die einfache Falle: Geschicklichkeit mit Diebeswerkzeug
        (Stolperdraht ohne Werkzeug mit einer Klinge, mit Nachteil). Misslingt es um 5 oder mehr, beim Stolperdraht
        überhaupt, schnappt die Falle zu. Liefert (Erfolg, Text)."""
        from core import race_traits, traps
        actor = self.get_character_or_enemy_by_name(name)
        tile = ((self.map_data or {}).get('tiles') or {}).get(tuple(pos)) if pos is not None else None
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        if (not isinstance(furniture, dict) or item_key(furniture.get('type')) != 'trap'
                or not (furniture.get('found') or dm_override)):
            return False, 'Hier ist keine entdeckte Falle.'
        if not isinstance(actor, Character):
            return False, 'Nur Helden entschärfen Fallen.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        kind, label = traps.kind_of(furniture), traps.label(furniture)
        dc = traps.disarm_dc(furniture)

        def done(text):
            furniture['type'] = 'trap_sprung'
            furniture['disarmed'] = True
            furniture.pop('found', None)
            return True, text
        if dc is None:  # Druckplatte oder Grube: Eisendorn (SRD), kein Wurf
            if ruled:
                self.spend_action()
            what = 'die Abdeckung der Grube' if kind in (traps.PIT, traps.SPIKES) else 'die Druckplatte'
            return done(f'{name} verkeilt {what} mit einem Eisendorn: {label} ist entschärft.')
        mode = conditions.NORMAL
        tool = TOOLS
        if not carries(actor, TOOLS) and not dm_override:
            if not traps.strict(furniture):
                return False, f'{name} braucht {TOOLS}, um die Falle zu entschärfen.'
            mode, tool = conditions.DISADVANTAGE, 'einer Klinge (Nachteil)'  # Stolperdraht durchtrennen
        bonus = disarm_bonus(actor)
        die, _again = race_traits.d20(actor, rng, mode)
        total = die + bonus
        if ruled:
            self.spend_action()
        roll = f'Geschicklichkeit mit {tool} {die} {bonus:+d} = {total} gegen SG {dc}'
        if total >= dc:
            return done(f'{name} entschärft die Falle ({label}; {roll}).')
        if traps.strict(furniture) or total <= dc - 5:
            text = f'{name} löst die Falle beim Entschärfen aus ({label}; {roll}).'
            self.logger(text)
            self._spring_trap(name, tuple(pos), tile, rng)
            return True, text
        return True, f'{name} schafft es nicht, die Falle zu entschärfen ({roll}). Ein neuer Versuch ist möglich.'

    def sneaks_past(self, enemy):
        """Schleichen: Alle Helden und Verbündeten auf der Karte sind versteckt und ihr schwächster Wurf auf
        Heimlichkeit schlägt die passive Wahrnehmung des Gegners. Dann bemerkt er sie nicht."""
        from core.game_abilities import PARTY
        party = [f for f in self.all_figures()
                 if self.side_of(f) == PARTY and self.alive(f) and self.find_object_pos(f.name) is not None]
        if not party:
            return False
        rolls = [conditions.stealth_of(f) for f in party]
        if any(r is None for r in rolls):
            return False
        return self.passive_of(enemy) < min(rolls)

    # -- Bereithalten ---------------------------------------------------------------------------
    def _feature_ready(self, actor, entry, option, pos, dm_override, rng):
        if not hasattr(self, 'readied'):
            self.readied = {}
        self.readied[actor.name] = int(getattr(self, 'round_number', 0) or 0)
        return {'success': True, 'text': f'{actor.name} hält einen Angriff bereit: Kommt ein Gegner in die '
                                         'Reichweite der Waffe, greift die Figur mit ihrer Reaktion an.'}

    def ready_profile(self, figure):
        """(Reichweite in Feldern, Angriffswerte) des bereitgehaltenen Angriffs: Fernkampfwaffe mit ihrer Reichweite,
        sonst der Nahkampfangriff wie beim Gelegenheitsangriff."""
        if isinstance(figure, Character) and not cf.wild_shape(figure):
            profile = self._select_attack(figure)
            if profile and profile.get('ranged'):
                return max(1, self._range_of(profile)), profile
        return self.opportunity_profile(figure, 1)

    def readied_attackers(self, mover, leaving, entering):
        """[(Figur, Angriffswerte)] der Figuren, deren bereitgehaltenen Angriff dieser Schritt auslöst: Nahkampf, wenn
        der Gegner die Reichweite betritt, Fernkampf beim ersten Schritt in Reichweite. Beides nur, wenn sie ihn sehen."""
        out = []
        for name in sorted(getattr(self, 'readied', None) or {}):
            other = self.get_character_or_enemy_by_name(name)
            if other is None or other is mover or not self.alive(other) or not self.is_opponent(other, mover):
                continue
            pos = self.find_object_pos(name)
            if pos is None or self.reaction_used(other) or not conditions.can_act(other):
                continue
            reach, profile = self.ready_profile(other)
            if profile is None or chebyshev(pos, entering) > reach:
                continue
            ranged = bool(profile.get('ranged'))
            if not ranged and chebyshev(pos, leaving) <= reach and self.sees_mover(other, mover, pos, leaving):
                continue  # stand schon in Reichweite
            if not self.sees_mover(other, mover, pos, entering):
                continue
            out.append((other, profile))
        return out

    def end_ready(self, figure):
        (getattr(self, 'readied', None) or {}).pop(getattr(figure, 'name', None), None)

    # -- Hilfen für Kampf und KI ----------------------------------------------------------------
    def ability_modes(self, actor, target):
        """Zusätzliche (Vorteilsgründe, Nachteilsgründe) für Zauber- und Fähigkeitsangriffe: Licht und Helfen."""
        adv, dis = self.light_modes(actor, target)
        helped = self.help_mode(actor, target)
        return (adv + [helped], dis) if helped else (adv, dis)

    def hidden_opponents(self, actor):
        return [f for f in self.all_figures()
                if f is not actor and self.alive(f) and self.is_opponent(actor, f)
                and conditions.stealth_of(f) is not None and self.find_object_pos(f.name) is not None]

    def check_all_hidden(self):
        """Nach einer Bewegung: alle Versteckten prüfen (der Versteckte selbst oder ein Gegner hat sich bewegt)."""
        for figure in list(self.all_figures()):
            if conditions.stealth_of(figure) is not None:
                self.check_hidden(figure)

    def _figure_at(self, pos):
        if pos is None:
            return None
        found = self.figures_at([tuple(pos)])
        return self.pick_in_stack([f for f, _p in found]) if found else None  # Gespann: core/game_mounts.py

    def standard_start_of_turn(self, actor):
        """Zu Beginn des eigenen Zugs: Ablenkung (Helfen) und bereitgehaltener Angriff enden."""
        self.end_helps(actor)
        self.end_ready(actor)
