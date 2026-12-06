"""Formen für das Werkzeug „Spielfelder“: Raum aufziehen, Rechteck füllen, gerade Linie.

Ohne Kivy, damit die Logik testbar ist. Felder sind (Zeile, Spalte); a und b sind Anfangs- und Endfeld
der Geste. Figuren werden nie eingemauert: Ihr Feld bleibt begehbar.
"""

SINGLE, ROOM, FILL, LINE = 'einzeln', 'raum', 'rechteck', 'linie'
SHAPES = {
    SINGLE: 'Form: Einzelne Felder',
    ROOM: 'Form: Raum (Wände + Boden)',
    FILL: 'Form: Rechteck füllen',
    LINE: 'Form: Gerade Linie',
}
HINTS = {
    SINGLE: 'Felder antippen oder darüber ziehen.',
    ROOM: 'Raum aufziehen: Der Rand wird Wand, das Innere Boden; Türen im Rand bleiben.',
    FILL: 'Rechteck aufziehen: Alle Felder bekommen den gewählten Typ.',
    LINE: 'Linie ziehen: waagrecht, senkrecht oder schräg.',
}
PAINTABLE = ('Floor', 'Wall', 'Door')


def shape_key(text):
    return next((key for key, label in SHAPES.items() if label == text), SINGLE)


def _box(a, b):
    (r0, c0), (r1, c1) = a, b
    return min(r0, r1), min(c0, c1), max(r0, r1), max(c0, c1)


def rect_cells(a, b):
    top, left, bottom, right = _box(a, b)
    return [(r, c) for r in range(top, bottom + 1) for c in range(left, right + 1)]


def outline_cells(a, b):
    top, left, bottom, right = _box(a, b)
    return [(r, c) for r, c in rect_cells(a, b) if r in (top, bottom) or c in (left, right)]


def line_cells(a, b):
    """Felder einer geraden Linie (Bresenham), lückenlos von a nach b."""
    (r0, c0), (r1, c1) = a, b
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr, sc = (1 if r1 >= r0 else -1), (1 if c1 >= c0 else -1)
    err = dc - dr
    cells = [(r0, c0)]
    r, c = r0, c0
    while (r, c) != (r1, c1):
        e2 = 2 * err
        if e2 > -dr:
            err -= dr
            c += sc
        if e2 < dc:
            err += dc
            r += sr
        cells.append((r, c))
    return cells


def preview_cells(shape, a, b):
    """Felder, die eine Geste verändert (für die Vorschau im Editor)."""
    if shape in (ROOM, FILL):
        return rect_cells(a, b)
    if shape == LINE:
        return line_cells(a, b)
    return [b]


def _style(tile, style):
    from core.tile_sprites import FLOOR_STYLES, WALL_STYLES
    table = WALL_STYLES if tile.get('type') == 'Wall' else FLOOR_STYLES
    if style in table:
        tile['style'] = style
    else:
        tile.pop('style', None)


def _paint(tile, kind, style):
    """Ein Feld auf Boden, Wand oder Tür setzen; liefert True bei Änderung."""
    before = (tile.get('type'), tile.get('style'), tile.get('furniture'))
    if kind == 'Wall' and tile.get('object'):
        return False  # Figur nicht einmauern
    tile['type'] = kind
    tile.pop('trigger_message', None)
    if kind == 'Wall':
        tile['furniture'] = None
    _style(tile, style)
    return before != (tile.get('type'), tile.get('style'), tile.get('furniture'))


def apply_shape(map_data, shape, a, b, kind='Floor', wall_style=None, floor_style=None):
    """Wendet eine Form auf die Karte an. Liefert die Zahl der geänderten Felder.

    Raum: Rand → Wand (Türen und Felder mit Figur bleiben), Inneres → Boden (Möbel bleiben stehen).
    Rechteck/Linie: jedes Feld bekommt kind (Floor, Wall oder Door) mit passendem Material.
    """
    tiles = (map_data or {}).get('tiles')
    if not isinstance(tiles, dict):
        raise ValueError('Die Karte hat keine Spielfelder.')
    if kind not in PAINTABLE:
        raise ValueError('Formen gibt es nur für Boden, Wand und Tür.')
    changed = 0
    if shape == ROOM:
        top, left, bottom, right = _box(a, b)
        for pos in rect_cells(a, b):
            tile = tiles.get(pos)
            if not isinstance(tile, dict):
                continue
            border = pos[0] in (top, bottom) or pos[1] in (left, right)
            if border:
                if tile.get('type') == 'Door':
                    continue
                changed += _paint(tile, 'Wall', wall_style)
            elif tile.get('type') in ('Wall', 'Floor', 'Door'):
                changed += _paint(tile, 'Floor', floor_style)
        return changed
    cells = line_cells(a, b) if shape == LINE else rect_cells(a, b) if shape == FILL else [b]
    style = wall_style if kind == 'Wall' else floor_style
    for pos in cells:
        tile = tiles.get(pos)
        if isinstance(tile, dict):
            changed += _paint(tile, kind, style)
    return changed
