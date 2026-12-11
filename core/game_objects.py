"""Gegenstände im Spiel (SRD 5.1): Schlösser knacken und aufbrechen, Türen und Möbel zerschlagen, abschließen.
Regeldaten in core/objects.py; das Benutzen der Spielleitung und der Spieler läuft über ui/dm_main_screen.py."""
import random

from core import combat, conditions, objects, race_traits
from core.character import Character
from utils.map_actions import chebyshev


class ObjectRules:
    def _object_spot(self, name, pos, dm_override):
        """(Figur, Feld, Fehlertext) für eine Handlung an einem Gegenstand daneben."""
        actor = self.get_character_or_enemy_by_name(name)
        tile = ((self.map_data or {}).get('tiles') or {}).get(tuple(pos)) if pos is not None else None
        if actor is None or not isinstance(tile, dict):
            return actor, None, 'Auf diesem Feld ist nichts.'
        here = self.find_object_pos(name)
        if not dm_override and (here is None or chebyshev(here, tuple(pos)) > 1):
            return actor, None, 'Der Gegenstand ist zu weit entfernt.'
        if not dm_override and (combat.hp_of(actor) <= 0 or not conditions.can_act(actor)):
            return actor, None, f'{name} kann gerade nicht handeln.'
        return actor, tile, ''

    @staticmethod
    def _check_mode(figure):
        keys = conditions.active_keys(figure)
        worse = conditions.exhaustion(figure) > 0 or 'poisoned' in keys
        return conditions.DISADVANTAGE if worse else conditions.NORMAL

    @staticmethod
    def _open_lock(tile):
        spot = objects.holder(tile)
        if spot is not None:
            for key in ('locked', 'arcane'):
                spot.pop(key, None)

    def pick_lock(self, name, pos, rng=random, dm_override=False):
        """Schloss mit Diebeswerkzeug knacken: Geschicklichkeit (Übung im Werkzeug zählt) gegen den SG des Schlosses,
        im Kampf als Aktion. Liefert (Erfolg, Text)."""
        from core.game_actions import TOOLS, carries, disarm_bonus
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return False, problem
        if not objects.locked(tile):
            return False, 'Hier ist nichts verschlossen.'
        if not isinstance(actor, Character):
            return False, 'Nur Helden knacken Schlösser.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        if not carries(actor, TOOLS) and not dm_override:
            return False, f'{name} braucht {TOOLS}, um das Schloss zu knacken.'
        bonus = disarm_bonus(actor)
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total, dc = die + bonus, objects.lock_dc(tile)
        if ruled:
            self.spend_action()
        label = objects.label_of(tile)
        roll = f'Geschicklichkeit mit {TOOLS} {die} {bonus:+d} = {total} gegen SG {dc}'
        if total >= dc:
            self._open_lock(tile)
            text = f'{name} knackt das Schloss ({label}; {roll}).'
        else:
            text = f'{name} bekommt das Schloss nicht auf ({label}; {roll}).'
        self.logger(text)
        if total < dc:  # misslungenes Knacken löst eine Giftnadel aus (core/game_traps.py)
            self.spring_needle(name, pos, tile, rng)
        return True, text

    def force_lock(self, name, pos, rng=random, dm_override=False):
        """Verschlossene Tür oder Truhe aufbrechen: Stärke (Athletik) gegen den SG des Schlosses, im Kampf als Aktion.
        Eine aufgebrochene Tür steht offen. Liefert (Erfolg, Text)."""
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return False, problem
        if not objects.locked(tile):
            return False, 'Hier ist nichts verschlossen.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        bonus = self._check_bonus(actor, ('Athletik',))
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total, dc = die + bonus, objects.lock_dc(tile)
        if ruled:
            self.spend_action()
        label = objects.label_of(tile)
        roll = f'Stärke (Athletik) {die} {bonus:+d} = {total} gegen SG {dc}'
        if total >= dc:
            self._open_lock(tile)
            if objects.is_door(tile):
                tile['open'] = True
            text = f'{name} bricht auf: {label} ({roll}).'
        else:
            text = f'{name} rüttelt vergeblich: {label} hält ({roll}).'
        self.logger(text)
        self.spring_needle(name, pos, tile, rng)  # ohne Schlüssel geöffnet: Eine Giftnadel sticht
        return True, text

    def set_lock(self, pos, shut, *, dc=None):
        """Spielleitung: Tür oder Behälter ab- oder aufschließen. Eine offene Tür wird dabei geschlossen."""
        tile = ((self.map_data or {}).get('tiles') or {}).get(tuple(pos)) if pos is not None else None
        if not objects.lockable(tile):
            return False, 'Das lässt sich nicht abschließen.'
        spot = objects.holder(tile)
        label = objects.label_of(tile)
        if not shut:
            self._open_lock(tile)
            return True, f'Aufgeschlossen: {label}.'
        if objects.is_door(tile) and tile.get('open'):
            if tile.get('object'):
                return False, 'In der Tür steht jemand. Sie lässt sich nicht schließen.'
            tile['open'] = False
        spot['locked'] = True
        if type(dc) is int and 5 <= dc <= 30:
            spot['lock_dc'] = dc
        return True, f'Abgeschlossen: {label} (SG {objects.lock_dc(tile)}).'

    def smash_object(self, name, pos, rng=random, dm_override=False):
        """Tür oder Möbelstück zerschlagen: ein Angriff mit der Waffe gegen die RK des Gegenstands (verbraucht einen
        Angriff). Bei 0 TP ist die Tür zerbrochen und offen, ein Möbelstück zerstört; sein Inhalt bleibt liegen.
        Liefert {'success', 'text' oder 'reason', 'hit', 'damage', 'destroyed', 'mimic'}."""
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return {'success': False, 'reason': problem}
        furniture = tile.get('furniture') if isinstance(tile.get('furniture'), dict) else None
        if furniture is not None and furniture.get('is_mimic'):
            return {'success': True, 'mimic': True, 'text': f'{name} schlägt zu – und der Gegenstand lebt!'}
        if not objects.breakable(tile):
            return {'success': False, 'reason': 'Das lässt sich nicht zerschlagen.'}
        state = self.turn_action_state if isinstance(self.turn_action_state, dict) else {}
        ruled = self._ruled(dm_override)
        if ruled and (actor.name != self.get_current_turn_info()['name'] or state.get('attacks_left', 0) <= 0):
            return {'success': False, 'reason': 'Kein Angriff mehr übrig in diesem Zug.'}
        info = self._select_attack(actor, None)
        try:
            bonus = int(info.get('to_hit', 0) or 0)
        except (TypeError, ValueError):
            bonus = 0
        die, _again = race_traits.d20(actor, rng)
        stats = objects.stats(tile)
        label = objects.label_of(tile)
        critical = die == 20
        hit = die != 1 and (critical or die + bonus >= stats['ac'])
        weapon = info.get('name') or 'Angriff'
        roll = f"{weapon}: {die} {bonus:+d} = {die + bonus} gegen RK {stats['ac']}"
        out = {'success': True, 'hit': hit, 'damage': 0, 'destroyed': False}
        if hit:
            amount = max(1, self._weapon_dice(info, critical, rng))
            kind = str(info.get('type') or info.get('damage_type') or '')
            note = ''
            if kind in objects.IMMUNE:
                amount, note = 0, f' (immun gegen {kind})'
            elif amount < stats.get('threshold', 0):  # Rammbock: kleiner Schaden prallt ab
                amount, note = 0, f" (unter der Schadensschwelle {stats['threshold']})"
            spot = objects.holder(tile)
            spot['damage'] = min(stats['hp'], int(spot.get('damage', 0) or 0) + amount)
            out['damage'] = amount
            if objects.hp_left(tile) <= 0:
                out['destroyed'] = True
                self._destroy_object(pos, tile, rng)
                text = f'{name} zerschlägt: {label} ({roll}, {amount} Schaden{note}).'
            else:
                text = (f"{name} trifft: {label} ({roll}, {amount} Schaden{note}, noch {objects.hp_left(tile)} TP)"
                        + ('.' if not critical else ' – kritisch!'))
        else:
            text = f'{name} verfehlt: {label} ({roll}).'
        if ruled:
            state['attacks_left'] = max(0, state.get('attacks_left', 0) - 1)
            state['action_used'] = True
            state['attacked'] = True
            if state['attacks_left'] <= 0 and isinstance(actor, Character):
                self.spend_action()
        self.reveal(actor)  # wer zuschlägt, ist nicht mehr unsichtbar oder versteckt
        self.logger(text)
        out['text'] = text
        return out

    def _destroy_object(self, pos, tile, rng=random):
        """Zerbrochene Tür bleibt offen liegen; ein zerstörtes Möbelstück hinterlässt seinen Inhalt als Beutehaufen."""
        from core import loot
        if objects.is_door(tile):
            for key in ('locked', 'arcane', 'damage', 'lock_dc'):
                tile.pop(key, None)
            tile['open'] = True
            tile['broken'] = True
            return
        furniture = tile.get('furniture') or {}
        from core import hazards
        if hazards.kind_of(furniture) == hazards.WEBS:  # zerrissene Spinnweben geben die Gefangenen frei
            tile['furniture'] = None
            for figure, _p in self.figures_at([tuple(pos)]):
                self._drop_webs(figure)
            return
        if 'contents' not in furniture:
            self.open_container(tuple(pos), rng)  # Truhe ohne festen Inhalt: erst jetzt würfeln
        contents = (tile.get('furniture') or {}).get('contents')
        if contents and not loot.is_empty(contents):
            tile['furniture'] = {'type': loot.LOOT_PILE, 'is_mimic': False, 'contents': contents}
        else:
            tile['furniture'] = None
