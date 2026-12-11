"""Hortaktionen im Kampf (core/lairs.py): einmal pro Runde bei Initiative 20, wenn die Karte ein Hort ist."""
import random

from core import combat, conditions, lairs
from core.game_monsters import average


class LairRules:
    """Mixin für GameManager."""

    def set_lair(self, active):
        """Karte als Hort markieren oder die Markierung entfernen. Liefert den Protokolltext."""
        md = self.map_data
        if not isinstance(md, dict):
            return ''
        if active:
            md['lair'] = True
        else:
            md.pop('lair', None)
        owner = self.lair_owner()
        if active:
            text = (f"Die Karte ist ein Hort: {lairs.label(lairs.family(owner))} (Hortaktion bei Initiative 20)."
                    if owner is not None else 'Die Karte ist ein Hort. Hortaktionen gibt es, sobald ein Drache, Lich, '
                                              'Vampir, Mumienfürst, Aboleth, Krake oder eine Sphinx auf der Karte ist.')
        else:
            text = 'Die Karte ist kein Hort mehr.'
        self.logger(text)
        return text

    def lair_owner(self):
        """Die Kreatur, für die der Hort handelt: die erste passende in der Initiative (sonst auf der Karte)."""
        order = [name for _init, name in getattr(self, 'initiative_order', None) or []]
        enemies = sorted(self.enemies, key=lambda e: order.index(e.name) if e.name in order else len(order))
        for enemy in enemies:
            if lairs.family(enemy) and self.find_object_pos(enemy.name) is not None and self.alive(enemy):
                return enemy
        return None

    def lair_turn(self, prev_init, next_init, wrapped, rng=random):
        """Beim Zugwechsel: fällt er auf Initiative 20, handelt der Hort. Ereignisse landen in trap_events."""
        if not lairs.is_lair(self.map_data) or not lairs.due(prev_init, next_init, wrapped):
            return []
        owner = self.lair_owner()
        if (owner is None or not conditions.can_act(owner) or not self.is_aware(owner)
                or self.side_of(owner) is None):
            return []
        return self.lair_action(owner, rng)

    def _lair_cells(self, center, radius):
        md = self.map_data or {}
        area = {'shape': 'kugel', 'size': radius} if radius else {'shape': 'ziel', 'size': 1}
        cells = self._area_in_sight(center, center, area)
        tiles = md.get('tiles') or {}
        return {c for c in cells if isinstance(tiles.get(c), dict) and tiles[c].get('type') != 'Wall'}

    def _lair_victims(self, owner, cells):
        return [(f, p) for f, p in self.figures_at(cells) if self.is_opponent(owner, f) and self.alive(f)]

    def _lair_choice(self, owner):
        """(Wert, Aktion, Zielfeld) der lohnendsten Hortaktion, nie dieselbe wie zuletzt."""
        last = (getattr(self, 'lair_last', None) or {}).get(owner.name)
        best = None
        foes = [(f, p) for f in self.all_figures() if self.is_opponent(owner, f) and self.alive(f)
                for p in [self.find_object_pos(f.name)] if p is not None]
        for action in lairs.actions(lairs.family(owner)):
            if action['name'] == last:
                continue
            for _foe, pos in foes:
                hit = self._lair_victims(owner, self._lair_cells(pos, action.get('radius', 0)))
                if not hit:
                    continue
                if action.get('terrain'):
                    value = 2.0 * len(hit)
                else:
                    value = (average(action['damage']) if action.get('damage') else 0) * 0.7
                    value += 5.0 if action.get('conditions') else 0
                    value *= len(hit)
                if best is None or value > best[0]:
                    best = (value, action, pos)
        return best

    def lair_action(self, owner, rng=random, action_name=None):
        """Eine Hortaktion ausführen (action_name: bestimmte Aktion, sonst die lohnendste)."""
        choice = self._lair_choice(owner)
        if action_name:
            pick = next((a for a in lairs.actions(lairs.family(owner)) if a['name'] == action_name), None)
            if pick is None:
                return []
            target = choice[2] if choice else self.find_object_pos(owner.name)
            choice = (0, pick, target)
        if choice is None:
            self.logger(f'Hortaktion: Der {lairs.label(lairs.family(owner))[5:] or "Hort"} findet kein Ziel.')
            return []
        _value, action, center = choice
        self.lair_last = dict(getattr(self, 'lair_last', None) or {}, **{owner.name: action['name']})
        cells = self._lair_cells(center, action.get('radius', 0))
        label = f"{action['name']}!"
        events = []
        if action.get('terrain'):
            tiles = self.map_data['tiles']
            for cell in cells:
                if tiles[cell].get('type') == 'Floor':
                    tiles[cell]['style'] = action['terrain']  # schwieriges Gelände (core/terrain.py)
            self.refresh_terrain()
            event = {'name': owner.name, 'pos': center, 'damage': 0, 'defeated': False, 'label': label, 'hp': 1}
            events.append(self._lair_finish(event, action['text'], cells))
            return events
        for figure, spot in self._lair_victims(owner, cells):
            text, event = self._lair_hit(owner, figure, spot, action, rng, label)
            events.append(self._lair_finish(event, text, cells))
        if not events:
            self.logger(f"Hortaktion: {action['name']} trifft niemanden.")
        return events

    def _lair_hit(self, owner, figure, spot, action, rng, label):
        save, dc = action['save'], action['dc']
        if action.get('damage'):
            entry, event = self._trap_damage(figure, spot, {'kind': 'save', 'save': save, 'dc': dc,
                                                            'half': bool(action.get('half')),
                                                            'damage': action['damage'], 'type': action['type'],
                                                            'magical': True}, rng, label)
            failed = not entry.get('saved')
            roll = entry.get('roll') or ''
            hurt = f"{entry.get('damage', 0)} {action['type']}"
        else:
            result = combat.roll_save(figure, save, dc, rng, magical=True,
                                      against=tuple(action.get('conditions') or ()))
            failed = not result['success']
            roll = f"{save} {result['total']} gegen SG {dc}"
            hurt = ''
            event = {'name': figure.name, 'pos': spot, 'damage': 0, 'defeated': False, 'label': label,
                     'hp': combat.hp_of(figure)}
        states = []
        if failed and self.alive(figure):
            for key in action.get('conditions') or ():
                blocked = self.condition_blocked(figure, key)
                if blocked:
                    states.append(f'unbeeindruckt ({blocked})')
                elif key in conditions.CONDITIONS:
                    rounds = int(action.get('rounds', 0) or 0)
                    if action.get('repeat'):
                        conditions.add_from_spell(figure, key, rounds, action['name'], save, dc)
                    else:
                        conditions.add(figure, key, rounds)
                    states.append(conditions.CONDITIONS[key][0].lower())
                    if key in ('restrained', 'grappled') and self.get_current_turn_info().get('name') == figure.name:
                        self.turn_action_state['movement_left'] = 0
        parts = [p for p in (hurt, ', '.join(states)) if p]
        outcome = ', '.join(parts) if parts else 'widersteht'
        text = f"{action['name']}: {figure.name} – {outcome}" + (f' ({roll})' if roll else '') + '.'
        return text, event

    def _lair_finish(self, event, text, cells):
        tail = ' – besiegt!' if event.get('defeated') else ' – K.O.!' if event.get('hp', 1) <= 0 and \
            event.get('damage') else ''
        event.update(text=text + tail, prefix='Hortaktion!', area=sorted(cells))
        self.logger(f'Hortaktion: {text}{tail}')
        self._trap_record(event)
        self.last_trap_area = list(getattr(self, 'last_trap_area', None) or []) + sorted(cells)
        return event
