"""Dungeon-Gefahren im Spiel (core/hazards.py): Braunschimmel, Gelbschimmel, Grünschleim und Spinnweben auslösen,
zu Beginn des Zugs weiterwirken lassen, mit Feuer, Kälte oder gleißendem Licht vernichten, befreien und abkratzen.
Mixin für den GameManager."""
import random

from core import combat, conditions, hazards
from core.character import Character
from core.enemy import Enemy
from utils.map_actions import chebyshev


class HazardRules:
    # -- Hilfen -------------------------------------------------------------------------------
    def hazard_cells(self, kind=None):
        """[(Feld, Art)] aller Gefahren auf der Karte."""
        out = []
        for spot, tile in self._tiles().items():
            found = hazards.at(tile)
            if found and (kind is None or found == kind):
                out.append((spot, found))
        return sorted(out)

    def hazard_avoid(self, figure=None):
        """Felder, um die Wege herumführen, wenn die Bewegung reicht: sichtbare Gefahren und das Umfeld des
        Braunschimmels (der verborgene Grünschleim erst, wenn ihn jemand entdeckt hat)."""
        out = set()
        tiles = self._tiles()
        for spot, kind in self.hazard_cells():
            if kind == hazards.SLIME and not tiles[spot]['furniture'].get('found'):
                continue
            if kind == hazards.WEBS and figure is not None and hazards.web_walker(figure):
                continue
            out.add(spot)
            if kind == hazards.BROWN:
                out |= {(spot[0] + dr, spot[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
        return out

    def _hazard_once(self, figure, key):
        """Braunschimmel und Spinnweben wirken auf jede Figur nur einmal pro Zug. True: schon geschehen."""
        state = self.turn_action_state if isinstance(self.turn_action_state, dict) else {}
        done = [mark for mark in state.get('hazards') or [] if isinstance(mark, str)]
        mark = f'{figure.name}|{key}'
        if mark in done:
            return True
        state['hazards'] = done + [mark]
        return False

    def _hazard_finish(self, event, text):
        tail = ' – besiegt!' if event.get('defeated') else ' – K.O.!' if event.get('hp', 1) <= 0 and \
            event.get('damage') else ''
        event.update(text=text + tail, prefix='Gefahr!')
        self.logger(f'GEFAHR! {text}')
        self._trap_record(event)
        return event

    def _hazard_hurt(self, figure, pos, ability, rng, label):
        """Schaden einer Gefahr (über combat.resolve: Resistenz, Immunität, Rettungswurf). Liefert (Eintrag, Ereignis)."""
        return self._trap_damage(figure, pos, ability, rng, label)

    @staticmethod
    def webbed(figure):
        return figure is not None and any(e.get('spell') == hazards.WEB_SPELL for e in conditions.entries(figure))

    @staticmethod
    def slimed(figure):
        return figure is not None and conditions.has(figure, hazards.SLIMED)

    @staticmethod
    def spored(figure):
        return figure is not None and any(e.get('spell') == hazards.YELLOW_SPELL for e in conditions.entries(figure))

    def _stop_moving(self, figure):
        if self.get_current_turn_info().get('name') == figure.name:
            self.turn_action_state['movement_left'] = 0

    # -- Auslösen -----------------------------------------------------------------------------
    def hazard_step(self, mover, pos, rng=random):
        """Die Figur betritt ``pos``: Braunschimmel daneben, Gelbschimmel, Grünschleim oder Spinnweben darauf.
        Liefert True, wenn die Bewegung dort endet (festgesetzt oder kampfunfähig)."""
        if mover is None or combat.hp_of(mover) <= 0 or not self.hazard_cells():
            return False
        pos = tuple(pos)
        self._brown_near(mover, pos, rng)
        if self.aloft(mover):  # in der Luft: weder Berührung noch Spinnweben
            return combat.hp_of(mover) <= 0
        tile = self._tiles().get(pos)
        kind = hazards.at(tile)
        if kind == hazards.YELLOW:
            self._yellow_burst(pos, rng)
        elif kind == hazards.SLIME:
            self._slime_drop(mover, pos, tile, rng)
        elif kind == hazards.WEBS and not self._hazard_once(mover, f'web{pos}'):
            self._web_catch(mover, pos, rng)
        return (combat.hp_of(mover) <= 0 or self.find_object_pos(mover.name) != pos
                or conditions.speed_factor(mover) == 0)

    def _brown_near(self, figure, pos, rng):
        """Braunschimmel daneben: einmal je Zug, auch wenn mehrere Felder davon angrenzen (ein Schimmelrasen)."""
        near = any(chebyshev(spot, pos) <= hazards.REACH for spot, _kind in self.hazard_cells(hazards.BROWN))
        if not near or combat.hp_of(figure) <= 0 or self._hazard_once(figure, 'brown'):
            return
        entry, event = self._hazard_hurt(
            figure, pos, {'kind': 'save', 'save': 'Konstitution', 'dc': hazards.BROWN_DC, 'half': True,
                          'damage': hazards.BROWN_DAMAGE, 'type': hazards.BROWN_TYPE}, rng, 'Braunschimmel!')
        self._hazard_finish(event, f"Braunschimmel entzieht {figure.name} die Wärme: {entry['damage']} Kälte"
                                   f'{self._roll_text(entry)}.')

    def _yellow_burst(self, pos, rng):
        """Gelbschimmel stößt Sporen aus: alle auf den Feldern um ihn."""
        cells = [(pos[0] + dr, pos[1] + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)]
        for figure, spot in self.figures_at(cells):
            if combat.hp_of(figure) <= 0 and not isinstance(figure, Character):
                continue
            entry, event = self._hazard_hurt(
                figure, spot, {'kind': 'save', 'save': 'Konstitution', 'dc': hazards.YELLOW_DC,
                               'damage': hazards.YELLOW_DAMAGE, 'type': 'Gift'}, rng, 'Sporen!')
            text = f"Gelbschimmel-Sporen treffen {figure.name}"
            if entry.get('saved'):
                text += f': kein Schaden{self._roll_text(entry)}.'
            else:
                text += f": {entry['damage']} Gift{self._roll_text(entry)}"
                if self._poison_immune(figure) or self.condition_blocked(figure, 'poisoned'):
                    text += '.'
                else:
                    conditions.add_from_spell(figure, 'poisoned', hazards.YELLOW_ROUNDS, hazards.YELLOW_SPELL,
                                              'Konstitution', hazards.YELLOW_DC)
                    text += ', eine Minute vergiftet.'
            self._hazard_finish(event, text)

    def _slime_drop(self, figure, pos, tile, rng):
        """Grünschleim fällt herab. Wer von ihm weiß, darf ausweichen; danach ist er von der Decke verschwunden."""
        furniture = tile.get('furniture') or {}
        tile['furniture'] = None
        event = {'name': figure.name, 'pos': pos, 'damage': 0, 'defeated': False, 'label': 'Grünschleim!',
                 'hp': combat.hp_of(figure)}
        if furniture.get('found'):
            save = combat.roll_save(figure, 'Geschicklichkeit', hazards.SLIME_DC, rng)
            if save['success']:
                event['label'] = 'Ausgewichen'
                self._hazard_finish(event, f"Grünschleim fällt von der Decke, {figure.name} weicht aus "
                                           f"(Geschicklichkeit {save['total']} gegen SG {hazards.SLIME_DC}).")
                return
        entry, event = self._hazard_hurt(figure, pos, {'kind': 'auto', 'damage': hazards.SLIME_DAMAGE,
                                                       'type': 'Säure'}, rng, 'Grünschleim!')
        if combat.hp_of(figure) > 0 or isinstance(figure, Character):
            conditions.add(figure, hazards.SLIMED)
        self._hazard_finish(event, f"Grünschleim fällt auf {figure.name}: {entry['damage']} Säure. Er ätzt weiter, "
                                   'bis ihn jemand abkratzt.')

    def _web_catch(self, figure, pos, rng):
        if hazards.web_walker(figure) or self.webbed(figure) or self.condition_blocked(figure, 'restrained'):
            return
        save = combat.roll_save(figure, 'Geschicklichkeit', hazards.WEB_DC, rng)
        roll = f"Geschicklichkeit {save['total']} gegen SG {hazards.WEB_DC}"
        if save['success']:
            self.logger(f'{figure.name} windet sich durch die Spinnweben ({roll}).')
            return
        # Helden befreien sich mit Benutzen (Aktion), Gegner mit einem Stärkewurf am Ende ihres Zugs.
        extra = ('Stärke', hazards.WEB_DC) if isinstance(figure, Enemy) else (None, None)
        conditions.add_from_spell(figure, 'restrained', 0, hazards.WEB_SPELL, *extra)
        self._stop_moving(figure)
        event = {'name': figure.name, 'pos': pos, 'damage': 0, 'defeated': False, 'label': 'Spinnweben!',
                 'hp': combat.hp_of(figure)}
        self._hazard_finish(event, f'{figure.name} verfängt sich in den Spinnweben und ist festgesetzt ({roll}).')

    # -- Zu Beginn des Zugs -------------------------------------------------------------------
    def hazard_turn(self, actor, rng=random):
        """Grünschleim und Sporen ätzen weiter, Braunschimmel daneben und Spinnweben darunter wirken. Liefert True,
        wenn die Figur dabei Schaden nahm oder festgesetzt wurde."""
        if actor is None or not self.alive(actor):
            return False
        before = (combat.hp_of(actor), self.webbed(actor))
        if self.slimed(actor):
            entry, event = self._hazard_hurt(actor, self.find_object_pos(actor.name),
                                             {'kind': 'auto', 'damage': hazards.SLIME_DAMAGE, 'type': 'Säure'}, rng,
                                             'Grünschleim!')
            self._hazard_finish(event, f"Der Grünschleim ätzt {actor.name}: {entry['damage']} Säure.")
        if self.spored(actor) and combat.hp_of(actor) > 0:
            entry, event = self._hazard_hurt(actor, self.find_object_pos(actor.name),
                                             {'kind': 'auto', 'damage': hazards.YELLOW_TICK, 'type': 'Gift'}, rng,
                                             'Sporen!')
            self._hazard_finish(event, f"Die Sporen des Gelbschimmels wirken in {actor.name}: {entry['damage']} Gift.")
        pos = self.find_object_pos(actor.name)
        if pos is not None and combat.hp_of(actor) > 0:
            self._brown_near(actor, pos, rng)
            if hazards.at(self._tiles().get(pos)) == hazards.WEBS and not self.aloft(actor) \
                    and not self._hazard_once(actor, f'web{pos}'):
                self._web_catch(actor, pos, rng)
        return (combat.hp_of(actor), self.webbed(actor)) != before

    # -- Feuer, Kälte, gleißendes Licht -------------------------------------------------------
    def hazards_hit_by(self, cells, damage_type):
        """Eine Fläche mit dieser Schadensart trifft die Felder: Feuer verbrennt Spinnweben und Gelbschimmel und lässt
        Braunschimmel wuchern, Kälte vernichtet Braunschimmel, Feuer, Kälte und gleißendes Licht vernichten
        Grünschleim (auch auf einer Figur). Liefert Protokollzeilen."""
        if not damage_type or not cells:
            return []
        tiles = self._tiles()
        cells = {tuple(c) for c in cells}
        lines = []
        feeding = []  # Braunschimmel, den das Feuer nähren würde
        for spot, kind in self.hazard_cells():
            near = spot in cells or any(chebyshev(spot, c) <= hazards.REACH for c in cells)
            if spot in cells and hazards.destroyed_by(kind, damage_type):
                tiles[spot]['furniture'] = None
                if kind == hazards.WEBS:
                    for figure, _p in self.figures_at([spot]):
                        self._drop_webs(figure)
                    lines.append(f'Die Spinnweben bei {spot} verbrennen.')
                else:
                    lines.append(f'{hazards.label(kind)} bei {spot} wird vernichtet ({damage_type}).')
            elif near and hazards.spreads_on(kind, damage_type):
                feeding.append(spot)
        if feeding:  # nur der Fleck, der dem Feuer am nächsten ist, wuchert (einmal je Feuer)
            spot = min(feeding, key=lambda s: (min(chebyshev(s, c) for c in cells), s))
            grown = self._brown_grow(spot, cells)
            if grown:
                lines.append(f"Der Braunschimmel bei {spot} wuchert durch das Feuer um {grown} "
                             f"{'Feld' if grown == 1 else 'Felder'}.")
        if hazards.destroyed_by(hazards.SLIME, damage_type):
            for figure, _p in self.figures_at(sorted(cells)):
                if self.slimed(figure):
                    figure.conditions = conditions.normalize([e for e in conditions.entries(figure)
                                                              if e['key'] != hazards.SLIMED])
                    lines.append(f'Der Grünschleim auf {figure.name} wird vernichtet ({damage_type}).')
        for line in lines:
            self.logger(line)
        return lines

    def _brown_grow(self, spot, fire):
        """Braunschimmel wuchert in Richtung des Feuers auf bis zu drei freie Bodenfelder daneben (zusammen etwa
        3 × 3 m). Liefert die Anzahl."""
        from core import terrain
        tiles = self._tiles()
        free = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                cell = (spot[0] + dr, spot[1] + dc)
                tile = tiles.get(cell)
                if (cell == spot or not isinstance(tile, dict) or tile.get('type') not in ('Floor', None)
                        or tile.get('furniture') or terrain.special(tile)):
                    continue
                free.append(cell)
        free.sort(key=lambda c: (min(chebyshev(c, f) for f in fire), c))
        for cell in free[:hazards.BROWN_GROWTH]:
            tiles[cell]['furniture'] = {'type': hazards.BROWN, 'is_mimic': False}
        return len(free[:hazards.BROWN_GROWTH])

    def _drop_webs(self, figure):
        figure.conditions = conditions.normalize([e for e in conditions.entries(figure)
                                                  if e.get('spell') != hazards.WEB_SPELL])

    # -- Befreien und abkratzen ---------------------------------------------------------------
    def scrape_slime(self, name, pos, rng=random, dm_override=False):
        """Grünschleim von sich oder jemandem daneben abkratzen (Aktion)."""
        actor = self.get_character_or_enemy_by_name(name)
        here = self.find_object_pos(name)
        target = next((f for f, _p in self.figures_at([tuple(pos)]) if self.slimed(f)), None) \
            if pos is not None else None
        if actor is None or target is None:
            return False, 'Hier klebt kein Grünschleim.'
        if not dm_override and (here is None or chebyshev(here, tuple(pos)) > 1):
            return False, 'Zu weit entfernt.'
        if self._ruled(dm_override):
            if not self.action_ready():
                return False, 'Die Aktion ist in diesem Zug schon verbraucht.'
            self.spend_action()
        target.conditions = conditions.normalize([e for e in conditions.entries(target)
                                                  if e['key'] != hazards.SLIMED])
        who = 'sich' if target is actor else target.name
        text = f'{name} kratzt {who} den Grünschleim ab.'
        self.logger(text)
        return True, text
