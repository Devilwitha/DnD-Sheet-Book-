"""Fallen im Spiel (SRD 5.1): auslösen, entdecken, entschärfen; Giftnadel, Geheimtüren, Fallnetz, Steinfratze.
Regeldaten in core/traps.py; Mixin für den GameManager."""
import random

from core import combat, conditions, traps
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev
from utils.map_templates import item_blocks, item_key
from utils.visibility import line_of_sight


def _hits(entry):
    return entry.get('damage', 0)


class TrapRules:
    # -- Hilfen -------------------------------------------------------------------------------
    def _tiles(self):
        return (self.map_data or {}).get('tiles') or {}

    def trap_at(self, pos):
        """Scharfe Falle (Möbel 'trap') auf dem Feld oder None."""
        tile = self._tiles().get(tuple(pos)) if pos is not None else None
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        return furniture if isinstance(furniture, dict) and item_key(furniture.get('type')) == 'trap' else None

    def known_traps(self):
        """Felder mit entdeckten, noch scharfen Fallen (Wege führen darum herum)."""
        out = []
        for spot, tile in self._tiles().items():
            furniture = tile.get('furniture') if isinstance(tile, dict) else None
            if isinstance(furniture, dict) and furniture.get('found') and item_key(furniture.get('type')) == 'trap':
                out.append(spot)
        return out

    def _trap_record(self, event):
        self.trap_events = list(getattr(self, 'trap_events', None) or [])[-11:] + [event]

    def _trap_damage(self, figure, pos, ability, rng, label):
        """Schaden einer Falle auf eine Figur (Rettungswurf, Resistenz, Entrinnen über combat.resolve). Liefert
        (Eintrag aus combat.resolve, Ereignis)."""
        entry = combat.resolve(None, dict({'magical': False}, **ability), [(figure, pos)], rng)[0]
        event = {'name': figure.name, 'pos': pos, 'damage': _hits(entry), 'defeated': False, 'label': label}
        if entry.get('damage'):
            self.after_damage(figure, entry['damage'], rng)
        self._after_hurt(figure, event)  # besiegt oder Zugende bei 0 TP (core/game_terrain.py)
        event['hp'] = combat.hp_of(figure)
        return entry, event

    @staticmethod
    def _roll_text(entry):
        return f" ({entry['roll']})" if entry.get('roll') else ''

    def _finish(self, event, text):
        tail = ' – besiegt!' if event.get('defeated') else ' – K.O.!' if event.get('hp', 1) <= 0 and \
            event.get('damage') else ''
        event['text'] = text + tail
        self.logger(f'FALLE! {text}')
        self._trap_record(event)
        return event

    # -- Auslösen -----------------------------------------------------------------------------
    def _spring_trap(self, name, pos, tile, rng=random, direction=None):
        """Verborgene Falle auf dem Feld löst aus (beim Betreten oder misslungenen Entschärfen). Liefert das
        Ereignis der auslösenden Figur ({'damage', …}) oder None."""
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        if not isinstance(furniture, dict) or item_key(furniture.get('type')) != 'trap':
            return None
        figure = self.get_character_or_enemy_by_name(name)
        if figure is not None and self.aloft(figure):
            return None  # in der Luft: die Falle bleibt verborgen
        kind = traps.kind_of(furniture)
        furniture['type'] = 'trap_sprung'
        furniture['is_mimic'] = False
        furniture.pop('found', None)
        pos = tuple(pos)
        handler = {traps.SIMPLE: self._trap_simple, traps.DARTS: self._trap_darts, traps.NET: self._trap_net,
                   traps.ROOF: self._trap_roof, traps.FIRE: self._trap_fire, traps.SPHERE: self._trap_sphere,
                   traps.PIT: self._trap_pit, traps.SPIKES: self._trap_pit}[kind]
        events = handler(name, pos, tile, rng, direction, kind)
        mine = next((e for e in events if e.get('name') == name), None)
        if mine is None:
            mine = {'name': name, 'pos': pos, 'damage': 0, 'defeated': False}
        return mine

    def _trap_simple(self, name, pos, tile, rng, direction, kind):
        figure = self.get_character_or_enemy_by_name(name)
        if figure is None:
            return []
        entry, event = self._trap_damage(figure, pos, {'kind': 'auto', 'damage': '2d6'}, rng, 'Falle!')
        return [self._finish(event, f"{name} löst bei {pos} eine Falle aus und erleidet {entry['damage']} Schaden.")]

    def _trap_darts(self, name, pos, tile, rng, direction, kind):
        """Vier Giftpfeile (+8) auf zufällige Ziele bis 3 m um die Platte, je 1W4 Stich und Gift (Konstitution)."""
        area = [(r, c) for r in range(pos[0] - traps.DART_REACH, pos[0] + traps.DART_REACH + 1)
                for c in range(pos[1] - traps.DART_REACH, pos[1] + traps.DART_REACH + 1)]
        targets = self.figures_at(area)
        if not targets:
            self.logger(f'FALLE! Giftpfeile schießen bei {pos} aus der Wand und treffen niemanden.')
            return []
        hits = {}
        for _ in range(traps.DART_COUNT):
            figure, spot = targets[rng.randrange(len(targets))]
            if combat.hp_of(figure) <= 0 and not isinstance(figure, Character):
                continue
            entry = combat.resolve(None, {'kind': 'attack', 'to_hit': traps.DART_BONUS, 'damage': '1d4',
                                          'type': 'Stich', 'magical': False}, [(figure, spot)], rng)[0]
            record = hits.setdefault(figure.name, {'figure': figure, 'pos': spot, 'hits': 0, 'damage': 0,
                                                   'saved': 0})
            if not entry.get('hit'):
                continue
            record['hits'] += 1
            record['damage'] += _hits(entry)
            poison = combat.resolve(None, {'kind': 'save', 'save': 'Konstitution', 'dc': 15, 'half': True,
                                           'damage': '2d10', 'type': 'Gift', 'magical': False},
                                    [(figure, spot)], rng)[0]
            record['damage'] += _hits(poison)
            record['saved'] += 1 if poison.get('saved') else 0
        events = []
        for record in hits.values():
            figure = record['figure']
            event = {'name': figure.name, 'pos': record['pos'], 'damage': record['damage'], 'defeated': False,
                     'label': 'Giftpfeile!'}
            if record['damage']:
                self.after_damage(figure, record['damage'], rng)
            self._after_hurt(figure, event)
            event['hp'] = combat.hp_of(figure)
            if record['hits']:
                failed = record['hits'] - record['saved']
                parts = ([f"{record['saved']}× geschafft (halbes Gift)"] if record['saved'] else []) + (
                    [f'{failed}× misslungen'] if failed else [])
                text = (f"Giftpfeile treffen {figure.name} {record['hits']}× für {record['damage']} Schaden "
                        f"(Konstitution SG 15: {', '.join(parts)}).")
            else:
                text = f'Giftpfeile verfehlen {figure.name}.'
            events.append(self._finish(event, text))
        return events

    def _trap_net(self, name, pos, tile, rng, direction, kind):
        """Ein Netz fällt auf 3 × 3 m: festgesetzt, bei misslungener Stärke SG 10 auch liegend."""
        tiles = self._tiles()
        cells = [(pos[0] + dr, pos[1] + dc) for dr in range(traps.NET_SIZE) for dc in range(traps.NET_SIZE)]
        cells = [c for c in cells if isinstance(tiles.get(c), dict) and tiles[c].get('type') != 'Wall']
        events = []
        for figure, spot in self.figures_at(cells):
            if combat.hp_of(figure) <= 0 and not isinstance(figure, Character):
                continue
            save = combat.roll_save(figure, 'Stärke', traps.NET_DC, rng)
            # Helden befreien sich mit einer Aktion (Benutzen), Gegner mit einem Stärkewurf am Ende ihres Zugs.
            extra = ('Stärke', traps.NET_DC) if isinstance(figure, Enemy) else (None, None)
            conditions.add_from_spell(figure, 'restrained', 0, traps.NET_SPELL, *extra)
            if not save['success']:
                conditions.add(figure, 'prone')
            if self.get_current_turn_info().get('name') == figure.name:
                self.turn_action_state['movement_left'] = 0
            state = 'festgesetzt' + ('' if save['success'] else ' und liegt am Boden')
            event = {'name': figure.name, 'pos': spot, 'damage': 0, 'defeated': False, 'label': 'Fallnetz!',
                     'hp': combat.hp_of(figure)}
            events.append(self._finish(event, f"Ein Netz fällt auf {figure.name}: {state} (Stärke {save['total']} "
                                              f'gegen SG {traps.NET_DC}).'))
        if not events:
            self.logger(f'FALLE! Bei {pos} fällt ein Netz herab und fängt niemanden.')
        return events

    def _trap_roof(self, name, pos, tile, rng, direction, kind):
        """Die Decke stürzt auf 4,5 × 4,5 m ein: Geschicklichkeit SG 15 gegen 4W10 Wucht, danach Geröll."""
        tiles = self._tiles()
        r0 = traps.ROOF_RADIUS
        cells = [(pos[0] + dr, pos[1] + dc) for dr in range(-r0, r0 + 1) for dc in range(-r0, r0 + 1)]
        cells = [c for c in cells if isinstance(tiles.get(c), dict) and tiles[c].get('type') not in ('Wall', 'Door')]
        events = []
        for figure, spot in self.figures_at(cells):
            entry, event = self._trap_damage(figure, spot, {'kind': 'save', 'save': 'Geschicklichkeit',
                                                            'dc': traps.ROOF_DC, 'half': True, 'damage': '4d10',
                                                            'type': 'Wucht'}, rng, 'Decke stürzt!')
            events.append(self._finish(event, f"Die Decke stürzt auf {figure.name}: {entry['damage']} Wucht"
                                              f'{self._roll_text(entry)}.'))
        for cell in cells:  # Geröll: schwieriges Gelände (core/terrain.py)
            tiles[cell]['style'] = 'geroell'
        if not events:
            self.logger(f'FALLE! Bei {pos} stürzt die Decke ein und trifft niemanden.')
        self.refresh_terrain()
        return events

    def fire_statue(self, pos):
        """Die Statue, die bei dieser Druckplatte Feuer speit: die nächste in 9 m mit freier Sicht, sonst None."""
        md = self.map_data or {}
        best = None
        for spot, tile in self._tiles().items():
            furniture = tile.get('furniture') if isinstance(tile, dict) else None
            if not isinstance(furniture, dict) or item_key(furniture.get('type')) != traps.STATUE:
                continue
            far = chebyshev(spot, pos)
            if far <= traps.FIRE_REACH and line_of_sight(md, spot, pos) and (best is None or far < best[0]):
                best = (far, spot)
        return best[1] if best else None

    def _trap_fire(self, name, pos, tile, rng, direction, kind):
        """Feuerspeiende Statue: 9-m-Kegel von der Statue über die Platte, Geschicklichkeit SG 13 gegen 4W10 Feuer."""
        md = self.map_data or {}
        statue = self.fire_statue(pos)
        if statue is not None:
            area = {'shape': 'kegel', 'size': traps.FIRE_REACH}
            cells = {c for c in combat.area_tiles(statue, pos, area, md.get('rows', 0), md.get('cols', 0))
                     if line_of_sight(md, statue, c)}
            source = f'Die Statue bei {statue} speit Feuer'
        else:  # keine Statue in der Nähe: die Flammen schlagen aus dem Boden
            cells = {(pos[0] + dr, pos[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
            source = f'Flammen schlagen bei {pos} aus dem Boden'
        events = []
        for figure, spot in self.figures_at(cells):
            entry, event = self._trap_damage(figure, spot, {'kind': 'save', 'save': 'Geschicklichkeit',
                                                            'dc': traps.FIRE_DC, 'half': True, 'damage': '4d10',
                                                            'type': 'Feuer', 'magical': True}, rng, 'Feuer!')
            events.append(self._finish(event, f"{source}: {figure.name} {entry['damage']} Feuer"
                                              f'{self._roll_text(entry)}.'))
        if not events:
            self.logger(f'FALLE! {source} und trifft niemanden.')
        self.last_trap_area = sorted(cells)
        return events

    def _sphere_blocked(self, cell):
        tile = self._tiles().get(cell)
        if not isinstance(tile, dict) or tile.get('type') == 'Wall' or tile.get('barrier'):
            return True
        if tile.get('type') == 'Door' and not tile.get('open'):
            return True
        furniture = tile.get('furniture')
        return isinstance(furniture, dict) and item_blocks(furniture.get('type'))

    def _sphere_path(self, pos, direction):
        if direction is None or direction == (0, 0):  # ohne Laufrichtung: die längste freie Bahn
            options = [(0, 1), (1, 0), (0, -1), (-1, 0)]
            direction = max(options, key=lambda d: (len(self._sphere_path(pos, d)), -options.index(d)))
        dr, dc = (max(-1, min(1, direction[0])), max(-1, min(1, direction[1])))
        path = [pos]
        cell = pos
        for _ in range(traps.SPHERE_STEPS):
            nxt = (cell[0] + dr, cell[1] + dc)
            if self._sphere_blocked(nxt):
                break
            path.append(nxt)
            cell = nxt
        return path

    def _trap_sphere(self, name, pos, tile, rng, direction, kind):
        """Rollende Kugel: bis zu 18 m geradeaus in Laufrichtung, bis zur nächsten Wand; wen sie überrollt,
        Geschicklichkeit SG 15, sonst 10W10 Wucht und liegend. Am Ende bleibt sie als Felsen liegen."""
        path = self._sphere_path(pos, direction)
        events = []
        for figure, spot in sorted(self.figures_at(path), key=lambda pair: path.index(pair[1])):
            entry, event = self._trap_damage(figure, spot, {'kind': 'save', 'save': 'Geschicklichkeit',
                                                            'dc': traps.SPHERE_DC, 'damage': '10d10', 'type': 'Wucht'},
                                             rng, 'Kugel!')
            if entry.get('saved'):
                text = f'{figure.name} springt der rollenden Kugel aus dem Weg{self._roll_text(entry)}.'
                event['label'] = 'Ausgewichen'
            else:
                conditions.add(figure, 'prone')
                text = (f"Die rollende Kugel überrollt {figure.name}: {entry['damage']} Wucht, liegt am Boden"
                        f'{self._roll_text(entry)}.')
            events.append(self._finish(event, text))
        end = path[-1]
        tile_end = self._tiles().get(end)
        if isinstance(tile_end, dict) and not tile_end.get('object') and not tile_end.get('furniture') \
                and tile_end.get('type') == 'Floor' and end != pos:
            tile_end['furniture'] = {'type': 'rock', 'is_mimic': False}  # die Kugel bleibt liegen
        self.logger(f'FALLE! Eine Steinkugel rollt von {pos} bis {end}.')
        self.last_trap_area = list(path)
        return events

    def _trap_pit(self, name, pos, tile, rng, direction, kind):
        """Verborgene Grube oder Stachelgrube: Die Abdeckung klappt auf, wer darauf steht, stürzt 3 m tief."""
        tile['furniture'] = None
        tile['style'] = 'grube'
        self.refresh_terrain()
        falls = [e for e in self.check_falls(rng) if e.get('pos') == pos]
        events = []
        for fall in falls:
            figure = self.get_character_or_enemy_by_name(fall['name'])
            text = f"Die Abdeckung klappt auf: {fall['name']} stürzt in die {traps.KINDS[kind]['label']}."
            event = {'name': fall['name'], 'pos': pos, 'damage': fall.get('damage', 0),
                     'defeated': fall.get('defeated', False), 'label': 'Grube!', 'hp': fall.get('hp', 0)}
            if kind == traps.SPIKES and figure is not None and not fall.get('defeated'):
                entry, hurt = self._trap_damage(figure, pos, {'kind': 'auto', 'damage': traps.SPIKE_DAMAGE,
                                                              'type': 'Stich'}, rng, 'Stacheln!')
                event['damage'] += hurt['damage']
                event['defeated'] = hurt['defeated']
                event['hp'] = hurt['hp']
                text += f" Die Stacheln: {entry['damage']} Stich."
            events.append(self._finish(event, text))
        return events

    # -- Giftnadel ----------------------------------------------------------------------------
    @staticmethod
    def _poison_immune(figure):
        from core import afflictions, class_features as cf
        return bool(afflictions._immune(figure, '')) or 'poisoned' in cf.condition_immunities(figure)

    def spring_needle(self, name, pos, tile, rng=random):
        """Giftnadel im Schloss: 1 Stich und 2W10 Gift, Konstitution SG 15 oder eine Stunde vergiftet."""
        furniture = tile.get('furniture') if isinstance(tile, dict) else None
        figure = self.get_character_or_enemy_by_name(name)
        if not traps.has_needle(furniture) or figure is None:
            return None
        furniture.pop('needle', None)
        furniture.pop('needle_found', None)
        pos = tuple(pos)
        stab, event = self._trap_damage(figure, pos, {'kind': 'auto', 'damage': '1', 'type': 'Stich'}, rng, 'Giftnadel!')
        poison = combat.resolve(None, {'kind': 'auto', 'damage': '2d10', 'type': 'Gift', 'magical': False},
                                [(figure, pos)], rng)[0]
        hurt = _hits(stab) + _hits(poison)
        if _hits(poison):
            self.after_damage(figure, _hits(poison), rng)
        save = combat.roll_save(figure, 'Konstitution', traps.NEEDLE_DC, rng, against=('poisoned',))
        state = ''
        if not save['success'] and not self._poison_immune(figure):
            conditions.add(figure, 'poisoned', conditions.ROUNDS_PER_HOUR)
            state = ', eine Stunde vergiftet'
        event.update(damage=hurt, hp=combat.hp_of(figure))
        self._after_hurt(figure, event)
        return self._finish(event, f"Eine Giftnadel sticht {name}: {hurt} Schaden{state} (Konstitution "
                                   f"{save['total']} gegen SG {traps.NEEDLE_DC}).")

    def disarm_needle(self, name, pos, rng=random, dm_override=False):
        """Giftnadel mit Diebeswerkzeug entschärfen (Geschicklichkeit SG 15, Aktion); um 5 verfehlt: Sie sticht."""
        from core.game_actions import TOOLS, carries, disarm_bonus
        from core import race_traits
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return False, problem
        furniture = tile.get('furniture')
        if not traps.has_needle(furniture) or not (furniture.get('needle_found') or dm_override):
            return False, 'Hier ist keine entdeckte Giftnadel.'
        if not isinstance(actor, Character):
            return False, 'Nur Helden entschärfen Fallen.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        if not carries(actor, TOOLS) and not dm_override:
            return False, f'{name} braucht {TOOLS}, um die Giftnadel zu entschärfen.'
        bonus = disarm_bonus(actor)
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total = die + bonus
        if ruled:
            self.spend_action()
        roll = f'Geschicklichkeit mit {TOOLS} {die} {bonus:+d} = {total} gegen SG {traps.NEEDLE_DISARM}'
        if total >= traps.NEEDLE_DISARM:
            furniture.pop('needle', None)
            furniture.pop('needle_found', None)
            text = f'{name} entfernt die Giftnadel aus dem Schloss ({roll}).'
        elif total <= traps.NEEDLE_DISARM - 5:
            text = f'{name} löst die Giftnadel beim Entschärfen aus ({roll}).'
            self.logger(text)
            self.spring_needle(name, pos, tile, rng)
            return True, text
        else:
            text = f'{name} bekommt die Giftnadel nicht heraus ({roll}). Ein neuer Versuch ist möglich.'
        self.logger(text)
        return True, text

    # -- Entdecken ----------------------------------------------------------------------------
    def find_secret_doors(self, origin, total, reach):
        """Geheimtüren in ``reach`` Feldern mit dem Wahrnehmungswurf ``total`` finden. Liefert die Felder."""
        from core import objects
        md = self.map_data or {}
        out = []
        for spot, tile in sorted(self._tiles().items()):
            if not objects.hidden_door(tile) or chebyshev(origin, spot) > reach:
                continue
            if chebyshev(origin, spot) > 1 and not line_of_sight(md, origin, spot):
                continue
            if total >= objects.secret_dc(tile):
                tile['found'] = True
                out.append(spot)
        return out

    def search_needles(self, actor, rng=random):
        """Suchen neben einem Behälter mit verborgener Giftnadel: Nachforschungen gegen SG 20. Liefert Texte."""
        origin = self.find_object_pos(actor.name)
        if origin is None or not isinstance(actor, Character):
            return []
        spots = [spot for spot, tile in sorted(self._tiles().items())
                 if chebyshev(origin, spot) <= 1 and isinstance(tile, dict)
                 and traps.has_needle(tile.get('furniture')) and not tile['furniture'].get('needle_found')]
        if not spots:
            return []
        from core import race_traits
        from core.rules import skill_bonus
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total = die + skill_bonus(actor, 'Nachforschungen')
        if total < traps.NEEDLE_FIND:
            self.logger(f'{actor.name} untersucht die Schlösser in der Nähe (Nachforschungen {total}) und findet nichts.')
            return []
        for spot in spots:
            self._tiles()[spot]['furniture']['needle_found'] = True
        self.logger(f'{actor.name} entdeckt eine Giftnadel im Schloss (Nachforschungen {total} gegen SG '
                    f'{traps.NEEDLE_FIND}).')
        return ['eine Giftnadel im Schloss'] * len(spots)

    # -- Fallnetz ------------------------------------------------------------------------------
    @staticmethod
    def netted(figure):
        return figure is not None and any(e.get('spell') == traps.NET_SPELL for e in conditions.entries(figure))

    def free_from_net(self, name, pos, rng=random, dm_override=False):
        """Aus dem Fallnetz (Stärke (Athletik) gegen SG 10) oder aus Spinnweben (SG 12, core/game_hazards.py)
        befreien, sich selbst oder jemanden daneben: Aktion."""
        from core import hazards, race_traits
        actor = self.get_character_or_enemy_by_name(name)
        here = self.find_object_pos(name)
        target = next((f for f, _p in self.figures_at([tuple(pos)]) if self.netted(f) or self.webbed(f)), None) \
            if pos is not None else None
        if actor is None or target is None:
            return False, 'Hier hängt niemand im Fallnetz oder in Spinnweben.'
        web = not self.netted(target)
        dc, spell = (hazards.WEB_DC, hazards.WEB_SPELL) if web else (traps.NET_DC, traps.NET_SPELL)
        if not dm_override and (here is None or chebyshev(here, tuple(pos)) > 1):
            return False, 'Das Netz ist zu weit entfernt.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        bonus = self._check_bonus(actor, ('Athletik',))
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total = die + bonus
        if ruled:
            self.spend_action()
        roll = f'Stärke (Athletik) {die} {bonus:+d} = {total} gegen SG {dc}'
        who = 'sich' if target is actor else target.name
        if total >= dc:
            target.conditions = conditions.normalize([e for e in conditions.entries(target)
                                                      if e.get('spell') != spell])
            text = f"{name} befreit {who} aus {'den Spinnweben' if web else 'dem Fallnetz'} ({roll})."
        else:
            text = f"{name} zerrt vergeblich {'an den Spinnweben' if web else 'am Fallnetz'} ({roll})."
        self.logger(text)
        return True, text

    # -- Steinfratze mit der Kugel der Vernichtung ----------------------------------------------
    def study_face(self, name, pos, rng=random, dm_override=False):
        """Steinfratze untersuchen: Arkane Kunde gegen SG 20 erkennt die Kugel der Vernichtung (Aktion)."""
        from core import race_traits
        from core.rules import skill_bonus
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return False, problem
        furniture = tile.get('furniture')
        if not isinstance(furniture, dict) or item_key(furniture.get('type')) != traps.FACE:
            return False, 'Hier ist keine Steinfratze.'
        ruled = self._ruled(dm_override)
        if ruled and not self.action_ready():
            return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
        bonus = skill_bonus(actor, 'Arkane Kunde') if isinstance(actor, Character) else 0
        die, _again = race_traits.d20(actor, rng, self._check_mode(actor))
        total = die + bonus
        if ruled:
            self.spend_action()
        roll = f'Arkane Kunde {die} {bonus:+d} = {total} gegen SG {traps.FACE_DC}'
        if total >= traps.FACE_DC:
            furniture['known'] = True
            text = (f'{name} erkennt im schwarzen Mund eine Kugel der Vernichtung: Was hineingerät, wird '
                    f'ausgelöscht ({roll}).')
        else:
            text = f'{name} wird aus dem schwarzen Mund nicht schlau ({roll}).'
        self.logger(text)
        return True, text

    def reach_into_face(self, name, pos, rng=random, dm_override=False):
        """In den Mund der Steinfratze greifen: Die Kugel der Vernichtung verschlingt, was sie berührt (4W10
        Energie)."""
        actor, tile, problem = self._object_spot(name, pos, dm_override)
        if problem:
            return False, problem
        furniture = tile.get('furniture')
        if not isinstance(furniture, dict) or item_key(furniture.get('type')) != traps.FACE:
            return False, 'Hier ist keine Steinfratze.'
        furniture['known'] = True
        here = self.find_object_pos(name) or tuple(pos)
        entry, event = self._trap_damage(actor, here, {'kind': 'auto', 'damage': traps.FACE_DAMAGE,
                                                       'type': 'Energie', 'magical': True}, rng, 'Vernichtung!')
        event = self._finish(event, f"{name} greift in den schwarzen Mund: Die Kugel der Vernichtung reißt ein Stück "
                                    f"Fleisch fort, {entry['damage']} Energieschaden.")
        return True, event['text']

    # -- Magie bannen ---------------------------------------------------------------------------
    def dispel_fire_trap(self, target_pos, mod, rng=random):
        """Magie bannen auf eine feuerspeiende Statue oder ihre Platte: Wurf auf das Zauberattribut gegen SG 13
        zerstört die Falle. Liefert einen Text oder ''."""
        target_pos = tuple(target_pos)
        plates = []
        for spot, tile in self._tiles().items():
            furniture = tile.get('furniture') if isinstance(tile, dict) else None
            if (isinstance(furniture, dict) and item_key(furniture.get('type')) == 'trap'
                    and traps.kind_of(furniture) == traps.FIRE
                    and (spot == target_pos or self.fire_statue(spot) == target_pos)):
                plates.append((spot, furniture))
        if not plates:
            return ''
        die = rng.randint(1, 20)
        if die + mod < traps.FIRE_DISPEL:
            return f'die Magie der Statue hält (Wurf {die + mod} gegen SG {traps.FIRE_DISPEL})'
        for _spot, furniture in plates:
            furniture.update(type='trap_sprung', disarmed=True)
            furniture.pop('found', None)
        return f'die feuerspeiende Statue ist entzaubert (Wurf {die + mod} gegen SG {traps.FIRE_DISPEL})'
