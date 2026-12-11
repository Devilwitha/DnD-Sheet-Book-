"""Kartengröße einer Kampfkarte ändern (Zeilen × Spalten).

Die Karte wächst oder schrumpft unten und rechts; oben links bleibt alles, wo es ist. Neue Felder sind leerer
Boden. Beim Verkleinern fallen Felder außerhalb weg, mit allem, was darauf steht (Wände, Gegenstände,
Startfelder, Figuren). Lichter und Zonen außerhalb verschwinden ebenfalls. Ein Feld behält seine Kantenlänge
(normalerweise 1,5 m); der Maßstab wächst mit.
"""
from utils.map_scale import KEY, FIELD_M, MIN_FIELDS, MAX_FIELDS, field_size_m, validate_scale

PRESETS = (('Klein', 12, 16), ('Mittel', 20, 28), ('Groß', 30, 40), ('Riesig', 40, 60))
_EMPTY = {'type': 'Floor', 'object': None, 'furniture': None, 'trigger_message': None}


def check_size(rows, cols):
    """Zeilen und Spalten als ganze Zahlen von 4 bis 100, sonst ValueError mit deutscher Meldung."""
    try:
        rows, cols = int(str(rows).strip()), int(str(cols).strip())
    except (TypeError, ValueError):
        raise ValueError('Bitte ganze Zahlen für Zeilen und Spalten eingeben.') from None
    for value in (rows, cols):
        if not MIN_FIELDS <= value <= MAX_FIELDS:
            raise ValueError(f'Zeilen und Spalten müssen zwischen {MIN_FIELDS} und {MAX_FIELDS} liegen.')
    return rows, cols


def _used(tile):
    """Liegt auf dem Feld etwas, das beim Verkleinern verloren ginge?"""
    if not isinstance(tile, dict):
        return False
    return any(tile.get(key) != value for key, value in _EMPTY.items()) or any(
        key not in _EMPTY and value not in (None, '', False, [], {}) for key, value in tile.items())


def lost_fields(map_data, rows, cols):
    """Anzahl belegter Felder, die bei dieser Größe wegfallen würden."""
    return sum(1 for (r, c), tile in (map_data.get('tiles') or {}).items()
               if (r >= rows or c >= cols) and _used(tile))


def _inside(pos, rows, cols):
    try:
        r, c = pos
        return 0 <= int(r) < rows and 0 <= int(c) < cols
    except (TypeError, ValueError):
        return False


def resize_map(map_data, rows, cols):
    """Ändert die Kampfkarte an Ort und Stelle. Liefert die Anzahl weggefallener belegter Felder."""
    rows, cols = check_size(rows, cols)
    lost = lost_fields(map_data, rows, cols)
    size = field_size_m(map_data) or FIELD_M
    old = map_data.get('tiles') or {}
    map_data['tiles'] = {(r, c): old[(r, c)] if (r, c) in old else dict(_EMPTY)
                         for r in range(rows) for c in range(cols)}
    map_data['rows'], map_data['cols'] = rows, cols
    map_data[KEY] = validate_scale({'width_m': round(cols * size, 3), 'height_m': round(rows * size, 3)})
    if map_data.get('lights'):
        map_data['lights'] = [e for e in map_data['lights']
                              if isinstance(e, dict) and _inside(e.get('pos'), rows, cols)]
    if map_data.get('zones'):
        kept = []
        for zone in map_data['zones']:
            cells = zone.get('tiles') if isinstance(zone, dict) else None
            if isinstance(cells, (list, tuple)):
                zone = dict(zone, tiles=[p for p in cells if _inside(p, rows, cols)])
                if not zone['tiles']:
                    continue
            elif isinstance(zone, dict) and 'center' in zone and not _inside(zone['center'], rows, cols):
                continue
            kept.append(zone)
        map_data['zones'] = kept
    return lost


def size_text(map_data):
    """„20 × 28 Felder (30 × 42 m)“."""
    rows, cols = map_data.get('rows', 0), map_data.get('cols', 0)
    size = field_size_m(map_data) or FIELD_M
    def metres(n):
        value = round(n * size, 1)
        return (f'{value:.1f}'.rstrip('0').rstrip('.')).replace('.', ',')
    return f'{rows} × {cols} Felder ({metres(rows)} × {metres(cols)} m)'
