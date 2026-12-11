"""Sicht der Helden: gemeinsame Sicht, erkundete Felder, Gegner, die die Helden bemerkt haben, und Türen.

Der Stand liegt in ``map_data['fog']`` (wird mit der Sitzung gespeichert):
``explored``: Felder, die die Helden schon gesehen haben ([Zeile, Spalte]),
``aware``: Namen der Gegner, die die Helden bemerkt haben (nur bei der Spielleitung).

Licht und Sinne (core/light.py) bestimmen, was eine Figur in Sichtlinie wirklich sieht: Wer im Dunkeln steht, ist
ohne Dunkelsicht nicht zu sehen. Das gilt für die gemeinsame Sicht, für Gegner, die die Helden bemerken, und für
Vorteil und Nachteil bei Angriffen.
"""
from core import conditions, light
from core.character import Character
from core.enemy import ALLY, FOE
from utils.map_actions import chebyshev
from utils.visibility import blocks_sight, line_of_sight


class VisionRules:
    def party_origins(self):
        """Felder der Helden und Verbündeten auf der Karte: Sie teilen, was eine von ihnen sieht."""
        out = []
        for figure in self.all_figures():
            if isinstance(figure, Character) or getattr(figure, 'faction', FOE) == ALLY:
                pos = self.find_object_pos(figure.name)
                if pos is not None:
                    out.append(pos)
        return out

    def _fog(self):
        md = self.map_data
        if not isinstance(md, dict):
            return None
        fog = md.get('fog')
        if not isinstance(fog, dict):
            fog = md['fog'] = {}
        fog.setdefault('explored', [])
        fog.setdefault('aware', [])
        return fog

    def party_visible(self):
        """Felder, die die Gruppe gerade sieht. Merkt sich dabei erkundete Felder und entdeckte Gegner."""
        return self.party_sight()[0]

    def party_dim(self):
        """Sichtbare Felder, die nur schwach zu sehen sind (schwaches Licht oder Dunkelsicht)."""
        return self.party_sight()[1]

    def _scan(self):
        """Ein Durchlauf über die Felder: (undurchsichtige Felder, Lichter der Gegenstände, {Figur: Feld})."""
        from utils.map_templates import item_key
        opaque, furniture, positions = set(), [], {}
        for pos, tile in ((self.map_data or {}).get('tiles') or {}).items():
            if blocks_sight(tile):
                opaque.add(pos)
            if not isinstance(tile, dict):
                continue
            if tile.get('object'):
                positions[tile['object']] = pos
            if tile.get('mount'):  # Reittier unter dem Reiter (core/game_mounts.py)
                positions[tile['mount']] = pos
            furn = tile.get('furniture')
            if isinstance(furn, dict) and furn.get('type'):
                radius = light.FURNITURE_LIGHT.get(item_key(furn['type']))
                if radius:
                    furniture.append((pos, radius[0], radius[1]))
        return frozenset(opaque), tuple(furniture), positions

    def light_field(self, scan=None):
        """Lichtstufen der Karte (core.light.LightField), zwischengespeichert, solange sich nichts ändert."""
        md = self.map_data if isinstance(self.map_data, dict) else {}
        opaque, furniture, positions = scan or self._scan()
        emitters = []
        for figure in self.all_figures():
            pos = positions.get(figure.name)
            if pos is not None:
                emitters += [(pos, bright, dim) for bright, dim in light.figure_lights(figure)]
        spells = tuple((tuple(e['pos']), e.get('bright'), e.get('dim'), e.get('dark'), e.get('fog'))
                       for e in light.map_lights(md))
        key = (id(md), light.ambient(md), opaque, furniture, spells, tuple(emitters))
        cache = getattr(self, '_light_cache', None)
        if cache is not None and cache[0] == key:
            return cache[1]
        field = light.LightField(md, emitters, furniture=furniture)
        self._light_cache = (key, field)
        return field

    def _observers(self, positions):
        out = []
        for figure in self.all_figures():
            if isinstance(figure, Character) or getattr(figure, 'faction', FOE) == ALLY:
                pos = positions.get(figure.name)
                if pos is not None:
                    sense = light.figure_senses(figure)
                    out.append((pos, tuple(sorted(sense.items())), 'blinded' in conditions.active_keys(figure)))
        return tuple(sorted(out))

    def party_sight(self):
        """(sichtbare Felder, davon nur schwach sichtbare) der ganzen Gruppe."""
        md = self.map_data
        tiles = (md or {}).get('tiles')
        if not isinstance(tiles, dict) or not tiles:
            return set(), set()
        scan = self._scan()
        field = self.light_field(scan)
        observers = self._observers(scan[2])
        key = (id(md), observers, scan[0], self._light_cache[0])
        cache = getattr(self, '_vision_cache', None)
        if cache is not None and cache[0] == key:
            visible, dim = cache[1]
        else:
            visible, dim = light.view(tiles, [(pos, dict(sense), blind) for pos, sense, blind in observers], field)
            self._vision_cache = (key, (visible, dim))
        self._remember(visible, field, scan[2], observers)
        return visible, dim

    def figure_view(self, name):
        """Felder, die eine einzelne Figur gerade selbst sieht (Sichtlinie, Licht, Sinne, Blindheit), für „Ansehen“.
        None: keine Karte, keine Kampfwerte oder nicht auf der Karte."""
        tiles = (self.map_data or {}).get('tiles') if isinstance(self.map_data, dict) else None
        figure = self.get_character_or_enemy_by_name(name) if name else None
        pos = self.find_object_pos(name) if figure is not None else None
        if not isinstance(tiles, dict) or not tiles or pos is None:
            return None
        blinded = 'blinded' in conditions.active_keys(figure)
        return light.view(tiles, [(pos, light.figure_senses(figure), blinded)], self.light_field())[0]

    def _remember(self, visible, field=None, positions=None, observers=()):
        fog = self._fog()
        if fog is None:
            return
        explored = {tuple(p) for p in fog['explored'] if isinstance(p, (list, tuple)) and len(p) == 2}
        if not visible <= explored:
            fog['explored'] = [list(p) for p in sorted(explored | visible)]
        aware = set(fog['aware'])
        found = []
        positions = positions if positions is not None else {}
        for enemy in self.enemies:
            if enemy.name in aware or getattr(enemy, 'faction', FOE) != FOE:
                continue
            sneak = getattr(self, 'sneaks_past', None)
            if sneak is not None and sneak(enemy):
                continue  # alle Helden versteckt und leise genug (core/game_actions.py)
            pos = positions.get(enemy.name) if positions else self.find_object_pos(enemy.name)
            if pos in visible:
                aware.add(enemy.name)
                found.append(enemy.name)
            elif pos is not None and field is not None and self._spots_party(enemy, pos, field, observers):
                aware.add(enemy.name)  # sieht die Helden aus dem Dunkeln, ohne selbst gesehen zu werden
        if aware != set(fog['aware']):
            fog['aware'] = sorted(aware)
        if found:
            self.sightings = list(getattr(self, 'sightings', [])) + found

    def _spots_party(self, enemy, pos, field, observers):
        sense = light.figure_senses(enemy)
        blinded = 'blinded' in conditions.active_keys(enemy)
        for origin, _sense, _blind in observers:
            if light.sees(self.map_data, field, pos, sense, origin, blinded):
                return True
        return False

    # -- Licht und Angriffe ---------------------------------------------------------------
    def light_level(self, pos):
        return self.light_field().level(pos)

    def figure_sees(self, viewer, target):
        """Sieht viewer die Figur target (Sichtlinie, Licht, Sinne, Blindheit)? Ohne Karte: ja."""
        md = self.map_data
        if not isinstance((md or {}).get('tiles'), dict) or not md['tiles']:
            return True
        scan = self._scan()
        a, b = scan[2].get(viewer.name), scan[2].get(target.name)
        if a is None or b is None:
            return True
        return light.sees(md, self.light_field(scan), a, light.figure_senses(viewer), b,
                          'blinded' in conditions.active_keys(viewer))

    def light_modes(self, attacker, target):
        """(Vorteilsgründe, Nachteilsgründe) aus Licht und Sinnen: unsichtbares Ziel im Dunkeln, Angreifer aus dem
        Dunkeln, Empfindlichkeit gegen Sonnenlicht. Blindheit und Unsichtbarkeit zählen schon als Zustand."""
        from core import race_traits
        adv, dis = [], []
        md = self.map_data
        if attacker is None or target is None or not isinstance((md or {}).get('tiles'), dict) or not md['tiles']:
            return adv, dis
        mine, theirs = conditions.active_keys(attacker), conditions.active_keys(target)
        if 'blinded' not in mine and 'invisible' not in theirs and not self.figure_sees(attacker, target):
            dis.append(f'im Dunkeln nicht zu sehen ({target.name})')
        if ('blinded' not in theirs and 'invisible' not in mine and 'unconscious' not in theirs
                and not self.figure_sees(target, attacker)):
            adv.append(f'Angriff aus dem Dunkeln ({attacker.name})')
        if race_traits.sunlight_sensitive(attacker):
            scan = self._scan()
            field = self.light_field(scan)
            spots = [scan[2].get(attacker.name), scan[2].get(target.name)]
            if any(p is not None and field.in_sunlight(p) for p in spots):
                dis.append(f'Empfindlichkeit gegen Sonnenlicht ({attacker.name})')
        return adv, dis

    def pop_sightings(self):
        """Gegner, die die Helden seit dem letzten Aufruf entdeckt haben (für die Ereigniszeile)."""
        found, self.sightings = list(getattr(self, 'sightings', [])), []
        return found

    def explored(self):
        fog = (self.map_data or {}).get('fog') or {}
        return {tuple(p) for p in fog.get('explored', []) if isinstance(p, (list, tuple)) and len(p) == 2}

    def is_aware(self, figure):
        """Hat der Gegner die Helden bemerkt? Verbündete und Neutrale gelten immer als aufmerksam."""
        if isinstance(figure, Character) or getattr(figure, 'faction', FOE) != FOE:
            return True
        self.party_visible()
        return figure.name in set(((self.map_data or {}).get('fog') or {}).get('aware', []))

    def alert(self, figure):
        """Gegner bemerkt die Helden (z. B. weil er getroffen wurde)."""
        fog = self._fog()
        if fog is not None and getattr(figure, 'name', None) and figure.name not in fog['aware']:
            fog['aware'] = sorted(set(fog['aware']) | {figure.name})

    def can_see(self, a, b):
        """Sichtlinie zwischen zwei Feldern (Wände und geschlossene Türen verdecken)."""
        return a is not None and b is not None and line_of_sight(self.map_data, a, b)

    # -- Türen ----------------------------------------------------------------------------
    def open_doors(self, path):
        """Türen auf einem Weg öffnen sich, wenn eine Figur hindurchgeht. Liefert die geöffneten Felder."""
        tiles = (self.map_data or {}).get('tiles') or {}
        opened = []
        for pos in path or []:
            tile = tiles.get(tuple(pos))
            if (isinstance(tile, dict) and tile.get('type') == 'Door' and not tile.get('open') and not tile.get('locked')
                    and not (tile.get('secret') and not tile.get('found'))):
                tile['open'] = True
                opened.append(tuple(pos))
        return opened

    def toggle_door(self, actor_name, pos, *, dm_override=False):
        """Benachbarte Tür öffnen oder schließen ("Benutzen"); kostet keine Aktion."""
        tiles = (self.map_data or {}).get('tiles') or {}
        tile = tiles.get(tuple(pos))
        if not isinstance(tile, dict) or tile.get('type') != 'Door':
            return False, 'Auf diesem Feld ist keine Tür.'
        if tile.get('secret') and not tile.get('found'):  # unentdeckte Geheimtür (core/objects.py)
            if not dm_override:
                return False, 'Da ist nur Wand.'
            tile['found'] = True
        here = self.find_object_pos(actor_name)
        if not dm_override and (here is None or chebyshev(here, pos) > 1):
            return False, 'Die Tür ist zu weit entfernt.'
        if tile.get('open'):
            if tile.get('object'):
                return False, 'In der Tür steht jemand. Sie lässt sich nicht schließen.'
            if tile.get('broken'):
                return False, 'Die Tür ist zerbrochen und lässt sich nicht mehr schließen.'
            tile['open'] = False
            return True, f'{actor_name} schließt die Tür.'
        if tile.get('locked') and tile.get('arcane') != actor_name:  # das eigene Arkane Schloss öffnet man
            return False, 'Die Tür ist verschlossen. Knacken, aufbrechen oder zerschlagen hilft.'
        tile['open'] = True
        return True, f'{actor_name} öffnet die Tür.'
