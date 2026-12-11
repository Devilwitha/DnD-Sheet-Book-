"""Belagerungsgerät im Spiel (core/siege.py): laden, zielen, feuern, Öl auskippen, rammen."""
import random

from core import combat, objects, race_traits, siege
from utils.map_actions import chebyshev
from utils.visibility import line_of_sight


class SiegeRules:
    """Mixin für GameManager."""

    def _siege_spot(self, name, pos, dm_override, kinds=siege.KINDS):
        """(Figur, Feld, Möbel, Fehlertext); prüft Nähe, Handlungsfähigkeit und die Aktion."""
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return actor, None, None, problem
        furniture = tile.get('furniture')
        if siege.kind_of(furniture) not in kinds:
            return actor, None, None, 'Hier steht kein passendes Belagerungsgerät.'
        if self._ruled(dm_override) and not self.action_ready():
            return actor, None, None, 'Die Aktion ist in diesem Zug schon verbraucht.'
        return actor, tile, furniture, ''

    def _siege_spend(self, dm_override):
        if self._ruled(dm_override):
            self.spend_action()

    def siege_targets(self, pos, name=None):
        """Mögliche Ziele des Geschützes auf ``pos``: [(Name, Abstand)] ohne die eigene Figur."""
        return siege.targets(self.map_data, tuple(pos), exclude=(name,) if name else ())

    def siege_load(self, name, pos, dm_override=False):
        """Geschütz laden oder den Kessel füllen und erhitzen (je eine Aktion). Liefert (Erfolg, Text)."""
        _actor, tile, furniture, problem = self._siege_spot(name, pos, dm_override,
                                                            tuple(siege.GUNS) + (siege.CAULDRON,))
        if problem:
            return False, problem
        data = siege.STATS[siege.kind_of(furniture)]
        done = int(furniture.get('loaded', 0) or 0)
        if done >= data['load']:
            return False, f"{data['label']}: schon bereit."
        furniture['loaded'] = done + 1
        self._siege_spend(dm_override)
        if siege.kind_of(furniture) == siege.CAULDRON:
            text = f'{name} füllt den Kessel mit Öl und bringt es zum Sieden.'
        elif done + 1 >= data['load']:
            text = f"{name} lädt {data['acc']}: geladen ({data['shot']})."
        else:
            text = f"{name} lädt {data['acc']} ({done + 1}/{data['load']})."
        self.logger(text)
        return True, text

    def siege_aim(self, name, pos, target, dm_override=False):
        """Mit dem Geschütz auf eine Figur zielen (Aktion; Mangonel und Tribok brauchen zwei)."""
        _actor, tile, furniture, problem = self._siege_spot(name, pos, dm_override, tuple(siege.GUNS))
        if problem:
            return False, problem
        kind = siege.kind_of(furniture)
        data = siege.GUNS[kind]
        spot = self.find_object_pos(target) if target else None
        if spot is None:
            return False, 'Kein Ziel gewählt.'
        reason = siege.in_reach(kind, pos, spot)
        if reason:
            return False, f"{target} ist {reason}."
        if not line_of_sight(self.map_data, tuple(pos), spot):
            return False, f'Keine Sichtlinie zu {target}.'
        same = furniture.get('target') == target
        furniture['target'] = target
        furniture['aimed'] = min(data['aim'], (int(furniture.get('aimed', 0) or 0) if same else 0) + 1)
        self._siege_spend(dm_override)
        if furniture['aimed'] >= data['aim']:
            text = f"{name} richtet {data['acc']} auf {target} aus."
        else:
            text = f"{name} schwenkt {data['acc']} auf {target} ({furniture['aimed']}/{data['aim']})."
        self.logger(text)
        return True, text

    def siege_fire(self, name, pos, rng=random, dm_override=False):
        """Geschütz abfeuern (Angriff mit dem Bonus der Waffe) oder den Kessel auskippen. Liefert ein dict wie
        smash_object: {'success', 'text' oder 'reason', 'hit', 'damage', 'pos'}."""
        actor, tile, furniture, problem = self._siege_spot(name, pos, dm_override,
                                                           tuple(siege.GUNS) + (siege.CAULDRON,))
        if problem:
            return {'success': False, 'reason': problem}
        if siege.kind_of(furniture) == siege.CAULDRON:
            return self._tip_cauldron(actor, tuple(pos), furniture, rng, dm_override)
        kind = siege.kind_of(furniture)
        data = siege.GUNS[kind]
        loaded, aimed = siege.ready(furniture)
        if not loaded:
            return {'success': False, 'reason': f"{data['label']}: erst laden."}
        if not aimed:
            return {'success': False, 'reason': f"{data['label']}: erst zielen."}
        target_name = furniture['target']
        target = self.get_character_or_enemy_by_name(target_name)
        spot = self.find_object_pos(target_name)
        if target is None or spot is None:
            furniture.pop('target', None)
            furniture.pop('aimed', None)
            return {'success': False, 'reason': f'{target_name} ist nicht mehr da. Neu zielen.'}
        reason = siege.in_reach(kind, pos, spot) or (
            '' if line_of_sight(self.map_data, tuple(pos), spot) else 'außer Sicht')
        if reason:
            return {'success': False, 'reason': f'{target_name} ist {reason}. Neu zielen.'}
        attack = {'kind': 'attack', 'to_hit': data['to_hit'], 'damage': data['damage'], 'type': data['type'],
                  'magical': False}
        far = siege.long_range(kind, pos, spot)
        modes = (lambda _f: ((), ('große Entfernung',))) if far else None
        entry = combat.resolve(None, attack, [(target, spot)], rng, modes=modes)[0]
        damage = entry.get('damage', 0) if entry.get('hit') else 0
        for key in ('loaded', 'aimed'):
            furniture.pop(key, None)
        self._siege_spend(dm_override)
        self.reveal(actor)
        out = {'success': True, 'hit': bool(entry.get('hit')), 'damage': damage, 'pos': spot, 'target': target_name}
        roll = entry.get('roll') or ''
        tail = ' (große Entfernung: Nachteil)' if far else ''
        if entry.get('hit'):
            self.after_damage(target, damage, rng)
            event = {'name': target_name, 'pos': spot, 'damage': damage, 'defeated': False}
            self._after_hurt(target, event)  # besiegt, Sieg (core/game_terrain.py)
            out['defeated'] = event.get('defeated', False)
            if event.get('combat_result'):
                out['combat_result'] = event['combat_result']
            text = (f"{name} feuert {data['acc']} ab: {data['shot']} trifft {target_name}, {damage} {data['type']}"
                    f"{f' ({roll})' if roll else ''}{tail}.")
        else:
            text = f"{name} feuert {data['acc']} ab: daneben{f' ({roll})' if roll else ''}{tail}."
        self.logger(text)
        out['text'] = text
        return out

    def _tip_cauldron(self, actor, pos, furniture, rng, dm_override):
        data = siege.OTHER[siege.CAULDRON]
        if int(furniture.get('loaded', 0) or 0) < data['load']:
            return {'success': False, 'reason': 'Der Kessel ist leer. Erst füllen und erhitzen.'}
        furniture.pop('loaded', None)
        self._siege_spend(dm_override)
        tiles = (self.map_data or {}).get('tiles') or {}
        cells = [c for c in siege.cauldron_cells(pos) if isinstance(tiles.get(c), dict)
                 and tiles[c].get('type') != 'Wall']
        hits = []
        for figure, spot in self.figures_at(cells):
            if figure.name == actor.name or not self.alive(figure):
                continue
            entry, event = self._trap_damage(figure, spot, {'kind': 'save', 'save': 'Geschicklichkeit',
                                                            'dc': data['dc'], 'half': True, 'damage': data['damage'],
                                                            'type': data['type']}, rng, 'Siedendes Öl!')
            hits.append(f"{figure.name} {entry.get('damage', 0)} Feuer"
                        + (f" ({entry['roll']})" if entry.get('roll') else ''))
        text = (f"{actor.name} kippt den Kessel: Siedendes Öl ergießt sich – " + '; '.join(hits) + '.' if hits
                else f'{actor.name} kippt den Kessel: Das siedende Öl trifft niemanden.')
        self.logger(text)
        return {'success': True, 'hit': bool(hits), 'damage': 0, 'pos': pos, 'text': text, 'area': cells}

    def siege_ram(self, name, pos, rng=random, dm_override=False):
        """Mit dem Rammbock auf ``pos`` eine Tür oder ein Hindernis daneben rammen (Aktion, +8, 3W10 Wucht).
        Mindestens vier handlungsfähige Figuren derselben Seite stehen am Rammbock (die angreifende eingeschlossen)."""
        actor, tile, furniture, problem = self._siege_spot(name, pos, dm_override, (siege.RAM,))
        if problem:
            return {'success': False, 'reason': problem}
        data = siege.OTHER[siege.RAM]
        pos = tuple(pos)
        crew = [f for f, p in self.figures_at([(pos[0] + dr, pos[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                                               if (dr, dc) != (0, 0)])
                if self.alive(f) and self.side_of(f) == self.side_of(actor) and combat.hp_of(f) > 0]
        if len(crew) < data['crew'] and not dm_override:
            return {'success': False, 'reason': f"Den Rammbock tragen mindestens {data['crew']} Figuren; am Rammbock "
                                                f"stehen {len(crew)}."}
        tiles = (self.map_data or {}).get('tiles') or {}
        goals = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                cell = (pos[0] + dr, pos[1] + dc)
                other = tiles.get(cell)
                if (dr, dc) == (0, 0) or not isinstance(other, dict) or not objects.breakable(other):
                    continue
                if objects.is_door(other) and other.get('open'):
                    continue
                goals.append((0 if objects.is_door(other) else 1, abs(dr) + abs(dc), cell))
        if not goals:
            return {'success': False, 'reason': 'Neben dem Rammbock ist keine Tür und kein Hindernis.'}
        cell = min(goals)[2]
        goal = tiles[cell]
        stats = objects.stats(goal)
        die, _again = race_traits.d20(actor, rng)
        critical = die == 20
        hit = die != 1 and (critical or die + data['to_hit'] >= stats['ac'])
        label = objects.label_of(goal)
        roll = f"Rammbock: {die} +{data['to_hit']} = {die + data['to_hit']} gegen RK {stats['ac']}"
        self._siege_spend(dm_override)
        out = {'success': True, 'hit': hit, 'damage': 0, 'destroyed': False, 'pos': cell}
        if hit:
            amount = self._weapon_dice({'damage': data['damage']}, critical, rng)
            if amount < stats.get('threshold', 0):
                amount = 0
            spot = objects.holder(goal)
            spot['damage'] = min(stats['hp'], int(spot.get('damage', 0) or 0) + amount)
            out['damage'] = amount
            if objects.hp_left(goal) <= 0:
                out['destroyed'] = True
                self._destroy_object(cell, goal, rng)
                text = f'{name} und die Träger rammen: {label} bricht ({roll}, {amount} Wucht).'
            else:
                text = f'{name} und die Träger rammen: {label} ({roll}, {amount} Wucht, noch {objects.hp_left(goal)} TP).'
        else:
            text = f'{name} und die Träger rammen daneben: {label} hält ({roll}).'
        self.logger(text)
        out['text'] = text
        return out
