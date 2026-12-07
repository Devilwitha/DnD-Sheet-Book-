"""Sicht der Helden: gemeinsame Sicht, erkundete Felder, Gegner, die die Helden bemerkt haben, und Türen.

Der Stand liegt in ``map_data['fog']`` (wird mit der Sitzung gespeichert):
``explored``: Felder, die die Helden schon gesehen haben ([Zeile, Spalte]),
``aware``: Namen der Gegner, die die Helden bemerkt haben (nur bei der Spielleitung).
"""
from core.character import Character
from core.enemy import ALLY, FOE
from utils.map_actions import chebyshev
from utils.visibility import blocks_sight, line_of_sight, party_view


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
        md = self.map_data
        tiles = (md or {}).get('tiles')
        if not isinstance(tiles, dict) or not tiles:
            return set()
        origins = tuple(sorted(self.party_origins()))
        opaque = frozenset(pos for pos, tile in tiles.items() if blocks_sight(tile))
        key = (id(md), origins, opaque)
        cache = getattr(self, '_vision_cache', None)
        if cache is not None and cache[0] == key:
            visible = cache[1]
        else:
            visible = party_view(tiles, origins)
            self._vision_cache = (key, visible)
        self._remember(visible)
        return visible

    def _remember(self, visible):
        fog = self._fog()
        if fog is None:
            return
        explored = {tuple(p) for p in fog['explored'] if isinstance(p, (list, tuple)) and len(p) == 2}
        if not visible <= explored:
            fog['explored'] = [list(p) for p in sorted(explored | visible)]
        aware = set(fog['aware'])
        found = []
        for enemy in self.enemies:
            if enemy.name in aware or getattr(enemy, 'faction', FOE) != FOE:
                continue
            if self.find_object_pos(enemy.name) in visible:
                aware.add(enemy.name)
                found.append(enemy.name)
        if found:
            fog['aware'] = sorted(aware)
            self.sightings = list(getattr(self, 'sightings', [])) + found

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
            if isinstance(tile, dict) and tile.get('type') == 'Door' and not tile.get('open'):
                tile['open'] = True
                opened.append(tuple(pos))
        return opened

    def toggle_door(self, actor_name, pos, *, dm_override=False):
        """Benachbarte Tür öffnen oder schließen ("Benutzen"); kostet keine Aktion."""
        tiles = (self.map_data or {}).get('tiles') or {}
        tile = tiles.get(tuple(pos))
        if not isinstance(tile, dict) or tile.get('type') != 'Door':
            return False, 'Auf diesem Feld ist keine Tür.'
        here = self.find_object_pos(actor_name)
        if not dm_override and (here is None or chebyshev(here, pos) > 1):
            return False, 'Die Tür ist zu weit entfernt.'
        if tile.get('open'):
            if tile.get('object'):
                return False, 'In der Tür steht jemand. Sie lässt sich nicht schließen.'
            tile['open'] = False
            return True, f'{actor_name} schließt die Tür.'
        tile['open'] = True
        return True, f'{actor_name} öffnet die Tür.'
