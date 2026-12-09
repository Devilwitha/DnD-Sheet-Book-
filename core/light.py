"""Licht und Sicht (SRD 5.1): helles Licht, schwaches Licht, Dunkelheit, Dunkelsicht und Blindsicht.

Grundlicht der Karte: ``map_data['light']`` aus AMBIENT. Fehlt es, ist die Karte hell (wie bei älteren Karten).
Lichtquellen, alle Werte in Feldern zu 1,5 m:
  - Gegenstände auf der Karte (FURNITURE_LIGHT: Wandfackel, Feuerschale, Lagerfeuer, Kerzenständer, Schmiedeesse)
  - Figuren mit Licht (Fackel, Laterne, Kerze, Zauber Licht): Einträge in active_effects mit 'bright' und 'dim'
  - Zauber an einem Punkt: ``map_data['lights']``, Einträge {'pos': [Zeile, Spalte], 'bright', 'dim', 'dark',
    'spell', 'by', 'level', 'rounds'} (Tageslicht, Tanzende Lichter, Dunkelheit; rounds 0 = ohne Ende). Bei magischer
    Dunkelheit ('dark': True) steht der Radius in 'bright'.
Helles Licht reicht 'bright' Felder weit, schwaches Licht 'dim' Felder darüber hinaus. Wände und geschlossene Türen
halten Licht auf (Sichtlinie von der Quelle). Magische Dunkelheit füllt eine Kugel, breitet sich um Ecken aus,
aber nicht durch Wände. Kein Licht erhellt sie, und Dunkelsicht sieht nicht hindurch.

Stufen je Feld: BRIGHT, DIM, DARK, MAGIC_DARK. Wer ein Feld sieht (perceive):
  - Blindsicht und wahre Sicht: alles in Reichweite, auch in magischer Dunkelheit
  - Teufelssicht: auch magische Dunkelheit in Reichweite
  - helles oder schwaches Licht: sichtbar (schwaches Licht wird abgedunkelt gezeigt)
  - Dunkelheit: nur mit Dunkelsicht in Reichweite (wie schwaches Licht)
Reine Funktionen ohne Kivy.
"""
from utils.visibility import _steps, blocks_sight, line_of_sight, visible_from

SUN, BRIGHT_AMBIENT, DIM_AMBIENT, DARK_AMBIENT = 'sonne', 'hell', 'daemmrig', 'dunkel'
AMBIENT = (SUN, BRIGHT_AMBIENT, DIM_AMBIENT, DARK_AMBIENT)
AMBIENT_LABELS = {SUN: 'Sonnenlicht', BRIGHT_AMBIENT: 'Hell', DIM_AMBIENT: 'Dämmrig', DARK_AMBIENT: 'Dunkel'}
AMBIENT_HINTS = {SUN: 'Tag im Freien: helles Licht, Empfindlichkeit gegen Sonnenlicht wirkt',
                 BRIGHT_AMBIENT: 'helles Licht überall (wie bisher)',
                 DIM_AMBIENT: 'Dämmerung, Mondlicht: man sieht alles, aber nur schwach',
                 DARK_AMBIENT: 'Höhle, Gewölbe, Nacht ohne Mond: nur Licht und Dunkelsicht helfen'}
BRIGHT, DIM, DARK, MAGIC_DARK = 2, 1, 0, -1
OBSCURED = -2  # Nebelwolke: stark verdunkelt, nur Blindsicht nimmt etwas wahr
LEVEL_NAMES = {BRIGHT: 'helles Licht', DIM: 'schwaches Licht', DARK: 'Dunkelheit', MAGIC_DARK: 'magische Dunkelheit',
               OBSCURED: 'Nebel'}
SEEN, SEEN_DIM = 2, 1  # Ergebnis von perceive (0: nicht zu sehen)
MAX_RADIUS = 24        # 36 m: größte Reichweite für Licht und Sinne in den Daten

# Gegenstände auf der Karte (Schlüssel aus utils.map_templates): (helles Licht, zusätzlich schwaches Licht)
FURNITURE_LIGHT = {'wall_torch': (4, 4), 'brazier': (4, 4), 'campfire': (4, 4), 'candelabra': (1, 2),
                   'forge': (2, 2)}
# Mitgeführte Lichtquellen: Name im Inventar -> (hell, schwach, Runden, verbraucht beim Anzünden)
ITEM_LIGHT = {'Fackel': (4, 4, 600, 'Fackel'), 'Kapuzenlaterne': (6, 6, 3600, 'Öl (Flasche)'),
              'Blendlaterne': (6, 6, 3600, 'Öl (Flasche)'), 'Lampe': (3, 6, 3600, 'Öl (Flasche)'),
              'Kerze': (1, 1, 600, 'Kerze')}
# Ausrüstungspakete (ein Eintrag im Inventar) enthalten Lichtquellen; der Vorrat darin wird nicht gezählt.
PACK_LIGHT = {'Entdeckerausrüstung': 'Fackel', 'Gewölbeforscherausrüstung': 'Fackel', 'Priesterausrüstung': 'Kerze',
              'Unterhaltungskünstlerausrüstung': 'Kerze', 'Einbrecherausrüstung': 'Kapuzenlaterne',
              'Diplomatenausrüstung': 'Lampe'}
OUTLINED_DIM = 2       # Feenfeuer: umrandete Kreaturen werfen schwaches Licht (3 m)
SENSES = ('darkvision', 'blindsight', 'truesight', 'tremorsense', 'devils_sight')
SENSE_LABELS = {'darkvision': 'Dunkelsicht', 'blindsight': 'Blindsicht', 'truesight': 'Wahre Sicht',
                'tremorsense': 'Erschütterungssinn', 'devils_sight': 'Teufelssicht'}


def _cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _int(value, lo, hi):
    return value if type(value) is int and lo <= value <= hi else None


def meters(tiles):
    return f'{tiles * 1.5:g} m'.replace('.', ',')


# -- Kartendaten -------------------------------------------------------------------------
def ambient(map_data):
    value = (map_data or {}).get('light') if isinstance(map_data, dict) else None
    return value if value in AMBIENT else BRIGHT_AMBIENT


def ambient_level(map_data):
    return {SUN: BRIGHT, BRIGHT_AMBIENT: BRIGHT, DIM_AMBIENT: DIM, DARK_AMBIENT: DARK}[ambient(map_data)]


def normalize_light(raw, rows, cols):
    """Lichtquelle eines Zaubers aus Spielständen prüfen; None bei ungültigen Werten."""
    if not isinstance(raw, dict):
        return None
    pos = raw.get('pos')
    if not isinstance(pos, (list, tuple)) or len(pos) != 2:
        return None
    r, c = _int(pos[0], 0, rows - 1), _int(pos[1], 0, cols - 1)
    if r is None or c is None:
        return None
    out = {'pos': [r, c], 'bright': _int(raw.get('bright'), 0, MAX_RADIUS) or 0,
           'dim': _int(raw.get('dim'), 0, MAX_RADIUS) or 0, 'dark': raw.get('dark') is True,
           'level': _int(raw.get('level'), 0, 9) or 0, 'rounds': _int(raw.get('rounds'), 0, 100000) or 0}
    for key, size in (('spell', 60), ('by', 120)):
        if isinstance(raw.get(key), str) and 0 < len(raw[key]) <= size:
            out[key] = raw[key]
    if out['dark'] and raw.get('fog') is True:
        out['fog'] = True
    if not out['dark'] and not out['bright'] and not out['dim']:
        return None
    return out


def normalize_lights(value, rows, cols):
    if not isinstance(value, list):
        return []
    return [entry for entry in (normalize_light(v, rows, cols) for v in value[:64]) if entry]


def map_lights(map_data):
    md = map_data if isinstance(map_data, dict) else {}
    return [e for e in md.get('lights') or [] if isinstance(e, dict) and isinstance(e.get('pos'), (list, tuple))]


def add_map_light(map_data, pos, bright=0, dim=0, *, dark=False, spell='', by='', level=0, rounds=0, fog=False):
    """Lichtquelle, magische Dunkelheit oder Nebel (fog, mit dark) an einem Punkt (Zauber). Liefert den Eintrag."""
    entry = {'pos': [int(pos[0]), int(pos[1])], 'bright': int(bright), 'dim': int(dim), 'dark': bool(dark),
             'level': int(level), 'rounds': int(rounds)}
    if fog and dark:
        entry['fog'] = True
    if spell:
        entry['spell'] = spell
    if by:
        entry['by'] = by
    map_data['lights'] = map_lights(map_data) + [entry]
    return entry


def remove_map_lights(map_data, spell, by=None):
    """Lichter eines Zaubers entfernen (Konzentration verloren, neu gewirkt). Liefert die Anzahl."""
    if not isinstance(map_data, dict):
        return 0
    before = map_lights(map_data)
    kept = [e for e in before if not (e.get('spell') == spell and (by is None or e.get('by') == by))]
    if len(kept) != len(before):
        map_data['lights'] = kept
    return len(before) - len(kept)


def tick_map_lights(map_data, rounds=1):
    """Zauberlicht mit Dauer läuft ab. Liefert die Namen der beendeten Zauber."""
    keep, ended = [], []
    for entry in map_lights(map_data):
        left = int(entry.get('rounds', 0) or 0)
        if left <= 0:
            keep.append(entry)
        elif left - rounds > 0:
            keep.append(dict(entry, rounds=left - rounds))
        else:
            ended.append(entry.get('spell') or 'Licht')
    if ended:
        map_data['lights'] = keep
    return ended


def in_radius(center, pos, radius):
    return _cheb(center, pos) <= radius


def darkness_tiles(tiles, center, radius):
    """Kugel aus magischer Dunkelheit: breitet sich um Ecken aus (Schritte über durchsichtige Felder), Wände am
    Rand gehören dazu."""
    center = tuple(center)
    if center not in tiles:
        return set()
    region, frontier = {center}, [center]
    for _step in range(radius):
        nxt = []
        for r, c in frontier:
            if blocks_sight(tiles.get((r, c))) and (r, c) != center:
                continue
            for pos in ((r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)):
                if pos in tiles and pos not in region and _cheb(center, pos) <= radius:
                    region.add(pos)
                    nxt.append(pos)
        frontier = nxt
    return region


def dispel_overlaps(map_data, entry):
    """Dunkelheit bannt Lichtzauber bis Grad 2, deren Licht sie berührt; Tageslicht bannt Dunkelheit bis Grad 3.
    Liefert die gebannten Einträge."""
    tiles = (map_data or {}).get('tiles') or {}
    pos = tuple(entry['pos'])
    gone = []
    if entry.get('fog'):  # Nebel bannt nichts und wird nicht gebannt
        return gone
    if entry.get('dark'):
        area = darkness_tiles(tiles, pos, entry['bright'] or entry['dim'] or 3)
        for other in map_lights(map_data):
            if other is entry or other.get('dark') or not other.get('spell') or int(other.get('level', 0)) > 2:
                continue  # (Nebel ist auch 'dark')
            reach = int(other.get('bright', 0)) + int(other.get('dim', 0))
            if any(in_radius(tuple(other['pos']), p, reach) for p in area):
                gone.append(other)
    else:
        reach = int(entry.get('bright', 0)) + int(entry.get('dim', 0))
        level = int(entry.get('level', 0))
        for other in map_lights(map_data):
            if (other is entry or not other.get('dark') or other.get('fog') or int(other.get('level', 0)) > level
                    or level < 3):
                continue
            area = darkness_tiles(tiles, tuple(other['pos']), other['bright'] or other['dim'] or 3)
            if any(in_radius(pos, p, reach) for p in area):
                gone.append(other)
    if gone:
        map_data['lights'] = [e for e in map_lights(map_data) if e not in gone]
    return gone


# -- Licht je Feld ------------------------------------------------------------------------
def furniture_emitters(map_data):
    from utils.map_templates import item_key
    out = []
    for pos, tile in ((map_data or {}).get('tiles') or {}).items():
        furn = tile.get('furniture') if isinstance(tile, dict) else None
        if isinstance(furn, dict):
            radius = FURNITURE_LIGHT.get(item_key(furn.get('type')))
            if radius:
                out.append((tuple(pos), radius[0], radius[1]))
    return out


class LightField:
    """Lichtstufen aller Felder einer Karte. emitters: [(Feld, hell, schwach)] der Figuren mit Licht; furniture:
    Lichter der Gegenstände, wenn schon bekannt (sonst aus der Karte gelesen)."""

    def __init__(self, map_data, emitters=(), furniture=None):
        md = map_data if isinstance(map_data, dict) else {}
        self.tiles = md.get('tiles') if isinstance(md.get('tiles'), dict) else {}
        self.base = ambient_level(md)
        self.sunlit = ambient(md) == SUN
        self.levels = {}
        self.magic_dark = set()
        self.fog = set()  # Nebelwolke
        sources = list(emitters) + list(furniture_emitters(md) if furniture is None else furniture)
        for entry in map_lights(md):
            if entry.get('fog'):
                self.fog |= darkness_tiles(self.tiles, tuple(entry['pos']), int(entry.get('bright') or 4))
            elif entry.get('dark'):
                self.magic_dark |= darkness_tiles(self.tiles, tuple(entry['pos']),
                                                  int(entry.get('bright') or entry.get('dim') or 3))
            else:
                sources.append((tuple(entry['pos']), int(entry.get('bright', 0)), int(entry.get('dim', 0))))
        if self.base < BRIGHT:
            for pos, bright, dim in sources:
                self._shine(tuple(pos), int(bright), int(dim))

    def _shine(self, src, bright, dim):
        if src not in self.tiles:
            return
        reach = bright + dim
        if reach <= 0:
            return
        r0, c0 = src
        for r in range(r0 - reach, r0 + reach + 1):
            for c in range(c0 - reach, c0 + reach + 1):
                pos = (r, c)
                if pos not in self.tiles:
                    continue
                level = BRIGHT if bright and _cheb(src, pos) <= bright else DIM
                if self.levels.get(pos, self.base) >= level:
                    continue
                if line_of_sight(self.tiles, src, pos):
                    self.levels[pos] = level

    def level(self, pos):
        pos = tuple(pos)
        if pos in self.fog:
            return OBSCURED
        if pos in self.magic_dark:
            return MAGIC_DARK
        return self.levels.get(pos, self.base)

    def in_sunlight(self, pos):
        return self.sunlit and tuple(pos) not in self.magic_dark and tuple(pos) not in self.fog

    @staticmethod
    def _crosses(area, a, b):
        return a in area or b in area or any(
            (step[1] in area and step[2] in area) if step[0] == 'corner' else step in area for step in _steps(a, b))

    def seen_level(self, viewer_pos, pos):
        """Lichtstufe, wie sie bei viewer_pos ankommt: Durch magische Dunkelheit sieht man nicht hindurch, auch nicht
        aus ihr heraus (dann zählt das Feld wie magische Dunkelheit)."""
        a, b = tuple(viewer_pos), tuple(pos)
        if self.fog and self._crosses(self.fog, a, b):  # Nebel: niemand sieht hinein, hinaus oder hindurch
            return OBSCURED
        if self.magic_dark and self._crosses(self.magic_dark, a, b):
            return MAGIC_DARK
        return self.level(b)


# -- Wahrnehmung ---------------------------------------------------------------------------
def perceive(sense, distance, level, blinded=False):
    """SEEN, SEEN_DIM oder 0: Was sieht eine Figur mit diesen Sinnen auf einem Feld in Sichtlinie?"""
    sense = sense or {}
    if sense.get('blindsight') and distance <= sense['blindsight']:
        return SEEN  # Blindsicht braucht keine Augen
    if blinded or level == OBSCURED:
        return 0
    if sense.get('truesight') and distance <= sense['truesight']:
        return SEEN
    devils = distance <= sense.get('devils_sight', 0)
    if level == MAGIC_DARK:
        return SEEN if devils else 0
    if level >= BRIGHT:
        return SEEN
    if level == DIM:
        return SEEN_DIM
    if devils:
        return SEEN  # Teufelssicht: in Dunkelheit wie bei Licht
    return SEEN_DIM if distance <= sense.get('darkvision', 0) else 0


def view(tiles, observers, field):
    """Gemeinsame Sicht: observers [(Feld, Sinne, geblendet)]. Liefert (sichtbare Felder, davon nur schwach)."""
    seen, bright = set(), set()
    for origin, sense, blinded in observers:
        if origin is None:
            continue
        origin = tuple(origin)
        seen.add(origin)
        for pos in visible_from(tiles, origin):
            mode = perceive(sense, _cheb(origin, pos), field.seen_level(origin, pos), blinded)
            if mode:
                seen.add(pos)
                if mode == SEEN:
                    bright.add(pos)
        if field.seen_level(origin, origin) >= BRIGHT:
            bright.add(origin)
    return seen, seen - bright


def sees(map_data, field, viewer_pos, viewer_sense, target_pos, blinded=False):
    """Sieht eine Figur auf viewer_pos das Feld target_pos (Sichtlinie, Licht, Sinne)?"""
    if viewer_pos is None or target_pos is None:
        return True
    viewer_pos, target_pos = tuple(viewer_pos), tuple(target_pos)
    if viewer_pos == target_pos:
        return True
    if not line_of_sight(map_data, viewer_pos, target_pos):
        return False
    return bool(perceive(viewer_sense, _cheb(viewer_pos, target_pos), field.seen_level(viewer_pos, target_pos),
                         blinded))


DARKVISION_SPELL = 12  # Zauber Dunkelsicht: 18 m
SIGHT_SPELL = 24       # Wahre Sicht, Teufelssicht: 36 m


def figure_senses(figure):
    """Sinne einer Figur in Feldern: Volk und Zauber bei Helden, SRD-Werte bei Gegnern."""
    from core import class_features as cf
    out = {}
    if cf.is_hero(figure):
        from core import race_traits
        if race_traits.darkvision(figure):
            out['darkvision'] = race_traits.darkvision(figure)
        if cf.invocation(figure, 'devils_sight'):
            out['devils_sight'] = SIGHT_SPELL
    else:
        raw = getattr(figure, 'senses', None)
        if isinstance(raw, dict):
            out = {k: v for k, v in raw.items() if k in SENSES and type(v) is int and 0 < v <= MAX_RADIUS}
        if (getattr(figure, 'traits', None) or {}).get('devils_sight') and out.get('darkvision'):
            out['devils_sight'] = out['darkvision']
    if cf.effect(figure, cf.DARKVISION) is not None:
        out['darkvision'] = max(out.get('darkvision', 0), DARKVISION_SPELL)
    if cf.effect(figure, cf.TRUESIGHT) is not None:
        out['truesight'] = max(out.get('truesight', 0), SIGHT_SPELL)
    return out


def sees_invisible(viewer, distance=None):
    """Blindsicht oder wahre Sicht in Reichweite (ohne Karte: irgendeine), Zauber Unsichtbarkeit sehen."""
    from core import class_features as cf
    if viewer is None:
        return False
    if cf.effect(viewer, cf.SEE_INVISIBLE) is not None:
        return True
    sense = figure_senses(viewer)
    reach = max(sense.get('blindsight', 0), sense.get('truesight', 0))
    return reach > 0 and (distance is None or distance <= reach)


def figure_lights(figure):
    """[(hell, schwach)] der Lichtquellen einer Figur (Fackel, Zauber Licht, Feenfeuer)."""
    from core import conditions
    out = []
    for entry in getattr(figure, 'active_effects', None) or []:
        if isinstance(entry, dict) and (entry.get('bright') or entry.get('dim')):
            out.append((int(entry.get('bright', 0) or 0), int(entry.get('dim', 0) or 0)))
    if 'outlined' in conditions.active_keys(figure):
        out.append((0, OUTLINED_DIM))
    return out


def _stock(figure):
    out = {}
    for entry in getattr(figure, 'inventory', None) or []:
        if isinstance(entry, dict):
            qty = entry.get('quantity', 1)
            if type(qty) is int and qty > 0:
                name = entry.get('item') or entry.get('name')
                out[name] = out.get(name, 0) + qty
    return out


def carried_lights(figure):
    """Lichtquellen, die der Held anzünden kann: [(Name, hell, schwach, Runden, Verbrauch oder None, Herkunft)].
    Einzelne Gegenstände verbrauchen eine Fackel, Kerze oder Flasche Öl; aus Ausrüstungspaketen wird nichts
    abgezogen."""
    stock = _stock(figure)
    out = []
    for name, (bright, dim, rounds, fuel) in ITEM_LIGHT.items():
        if stock.get(name, 0) > 0 and stock.get(fuel, 0) > 0:
            out.append((name, bright, dim, rounds, fuel, ''))
            continue
        pack = next((p for p, item in PACK_LIGHT.items() if item == name and stock.get(p, 0) > 0), None)
        if pack:
            out.append((name, bright, dim, rounds, None, pack))
    return out


def consume(figure, name):
    """Einen Gegenstand dieses Namens aus dem Inventar verbrauchen. True, wenn es einen gab."""
    inventory = getattr(figure, 'inventory', None) or []
    for index, entry in enumerate(inventory):
        if isinstance(entry, dict) and (entry.get('item') or entry.get('name')) == name:
            qty = entry.get('quantity', 1)
            if type(qty) is int and qty > 0:
                entry['quantity'] = qty - 1
                if entry['quantity'] <= 0:
                    inventory.pop(index)
                return True
    return False


def light_text(bright, dim):
    if not bright:
        return f'schwaches Licht {meters(dim)}'
    return f'helles Licht {meters(bright)}' + (f', schwaches Licht weitere {meters(dim)}' if dim else '')


def duration_text(rounds):
    if not rounds:
        return 'ohne Ende'
    minutes = rounds // 10
    if minutes >= 60:
        hours = minutes // 60
        return f"{hours} Stunde{'n' if hours != 1 else ''}"
    return f"{minutes} Minute{'n' if minutes != 1 else ''}"


def senses_text(sense):
    parts = [f'{SENSE_LABELS[k]} {meters(v)}' for k, v in (sense or {}).items() if k in SENSE_LABELS and v]
    return ', '.join(parts)
