"""Gemeinsame Darstellung der Spielfelder für Spielkarte (custom_widgets.MapGridWidget) und Karteneditor.

Beide zeichnen dieselben Böden, Wände, Türen, Auslöser, Gegenstände und Figurenscheiben, damit eine Karte
im Editor genau so aussieht wie später in der Sitzung. Alle Funktionen zeichnen in den aktuellen Kivy-Canvas
(Aufruf innerhalb von ``with canvas:``); x, y ist die linke untere Ecke des Feldes, bs die Feldgröße.

Darstellung (utils.map_document.map_look):
* ``spiel``: dunkle Fugen als Hintergrund, Steinplatten auf jedem Bodenfeld (wie das Probe-Abenteuer),
  gemalte Elemente liegen über dem Boden.
* ``zeichnung``: die gemalte Karte (Pergament, Gelände) ist der Boden; nur Materialien werden gezeichnet.
"""
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle

from ui import theme

FLOOR = (0.25, 0.25, 0.30)
GROUT = (0.11, 0.11, 0.15)
WALL = (0.17, 0.16, 0.22)
WALL_TOP = (0.36, 0.34, 0.43)
WALL_FRONT = (0.09, 0.09, 0.12)
WOOD = (0.55, 0.36, 0.20)
WOOD_DARK = (0.36, 0.22, 0.12)


def _clamp(value, low, high):
    return max(low, min(high, value))


def shade(rgb, amount):
    return tuple(_clamp(v + amount, 0, 1) for v in rgb[:3])


def draw_background(x, y, width, height):
    """Fugenfarbe unter allen Feldern (Spieldarstellung)."""
    Color(*GROUT)
    Rectangle(pos=(x, y), size=(width, height))


def draw_floor(tile, r, c, x, y, bs, stone):
    """Boden eines begehbaren Feldes: Material, sonst Steinplatte (nur Spieldarstellung)."""
    if tile.get('type') == 'Wall':
        return
    if tile.get('style'):
        from ui.tile_textures import draw_tile_style
        if draw_tile_style(tile, r, c, x, y, bs):
            return
    if stone:
        gap = max(1.0, bs * 0.045)
        variation = ((r * 73856093) ^ (c * 19349663)) % 7
        Color(*shade(FLOOR, (variation - 3) * 0.012))
        Rectangle(pos=(x + gap / 2, y + gap / 2), size=(bs - gap, bs - gap))


def _is_wall(tiles, pos):
    tile = tiles.get(pos)
    return isinstance(tile, dict) and tile.get('type') == 'Wall'


def draw_wall(tiles, tile, r, c, x, y, bs, over_art=False):
    """Wand mit heller Oberkante und dunkler Vorderkante, wo sie an Boden grenzt."""
    styled = False
    if tile.get('style'):
        from ui.tile_textures import draw_tile_style
        styled = draw_tile_style(tile, r, c, x, y, bs)
    if not styled:
        Color(*WALL, 0.82 if over_art else 1)
        Rectangle(pos=(x, y), size=(bs, bs))
    if not _is_wall(tiles, (r - 1, c)):
        Color(*WALL_TOP, 0.55 if styled else 1)
        Rectangle(pos=(x, y + bs * 0.86), size=(bs, bs * 0.14))
    if not _is_wall(tiles, (r + 1, c)):
        Color(*WALL_FRONT, 0.6 if styled else 1)
        Rectangle(pos=(x, y), size=(bs, bs * 0.22))


def draw_door(x, y, bs, opened=False, vertical_wall=True, locked=False, broken=False):
    """Holztür. Offen: Durchgang frei, das Türblatt liegt an der Seite (vertical_wall = Wand verläuft senkrecht).
    Verschlossen: Schloss statt Knauf; zerbrochen: nur Pfosten und Splitter."""
    gap = max(1.0, bs * 0.045)
    if broken:
        Color(*WOOD_DARK)
        if vertical_wall:
            Rectangle(pos=(x + bs * 0.1, y), size=(bs * 0.8, bs * 0.1))
            Rectangle(pos=(x + bs * 0.1, y + bs * 0.9), size=(bs * 0.8, bs * 0.1))
        else:
            Rectangle(pos=(x, y + bs * 0.1), size=(bs * 0.1, bs * 0.8))
            Rectangle(pos=(x + bs * 0.9, y + bs * 0.1), size=(bs * 0.1, bs * 0.8))
        Color(*WOOD)
        for fx, fy in ((0.3, 0.35), (0.55, 0.6), (0.62, 0.3)):
            Rectangle(pos=(x + bs * fx, y + bs * fy), size=(bs * 0.12, bs * 0.05))
        return
    if opened:
        Color(*WOOD_DARK)
        if vertical_wall:
            # Pfosten oben und unten, das aufgeschwenkte Türblatt liegt quer am oberen Pfosten.
            Rectangle(pos=(x + bs * 0.1, y), size=(bs * 0.8, bs * 0.1))
            Rectangle(pos=(x + bs * 0.1, y + bs * 0.9), size=(bs * 0.8, bs * 0.1))
            Color(*WOOD)
            RoundedRectangle(pos=(x + bs * 0.12, y + bs * 0.74), size=(bs * 0.76, bs * 0.14), radius=[bs * 0.04])
        else:
            # Pfosten links und rechts, das Türblatt liegt längs am linken Pfosten.
            Rectangle(pos=(x, y + bs * 0.1), size=(bs * 0.1, bs * 0.8))
            Rectangle(pos=(x + bs * 0.9, y + bs * 0.1), size=(bs * 0.1, bs * 0.8))
            Color(*WOOD)
            RoundedRectangle(pos=(x + bs * 0.12, y + bs * 0.12), size=(bs * 0.14, bs * 0.76), radius=[bs * 0.04])
        return
    Color(*WOOD)
    RoundedRectangle(pos=(x + bs * 0.12, y + bs * 0.06), size=(bs * 0.76, bs * 0.88), radius=[bs * 0.1])
    Color(*WOOD_DARK)
    for f in (0.37, 0.63):
        Rectangle(pos=(x + bs * f - gap / 2, y + bs * 0.1), size=(gap, bs * 0.8))
    Color(*theme.GOLD)
    if locked:  # Schloss mit Bügel
        Rectangle(pos=(x + bs * 0.62, y + bs * 0.38), size=(bs * 0.16, bs * 0.13))
        Line(circle=(x + bs * 0.7, y + bs * 0.53, bs * 0.05, -90, 90), width=max(1, bs * 0.025))
    else:
        Ellipse(pos=(x + bs * 0.68, y + bs * 0.45), size=(bs * 0.1, bs * 0.1))


def draw_secret_hint(x, y, bs):
    """Violetter Rahmen: Geheimtür, die die Helden noch nicht gefunden haben (nur bei der Spielleitung)."""
    Color(0.72, 0.42, 0.95, 0.95)
    Line(rounded_rectangle=(x + bs * 0.05, y + bs * 0.05, bs * 0.9, bs * 0.9, bs * 0.12), width=max(1.0, bs * 0.04))
    Color(0.72, 0.42, 0.95, 0.35)
    Rectangle(pos=(x + bs * 0.05, y + bs * 0.05), size=(bs * 0.9, bs * 0.9))


def draw_lock_badge(x, y, bs):
    """Kleines Vorhängeschloss unten rechts: verschlossene Truhe, Kiste, Schrank … (core/objects.py)."""
    bx, by, w = x + bs * 0.66, y + bs * 0.06, bs * 0.24
    Color(0.08, 0.09, 0.12, 0.85)
    RoundedRectangle(pos=(bx - bs * 0.03, by - bs * 0.02), size=(w + bs * 0.06, w * 1.25), radius=[bs * 0.05])
    Color(*theme.GOLD)
    Rectangle(pos=(bx, by), size=(w, w * 0.62))
    Line(circle=(bx + w / 2, by + w * 0.62, w * 0.3, -90, 90), width=max(1, bs * 0.025))


def draw_trigger(x, y, bs):
    Color(*theme.with_alpha(theme.GOLD, 0.65))
    cx, cy, s = x + bs / 2, y + bs / 2, bs * 0.22
    Line(points=[cx, cy + s, cx + s, cy, cx, cy - s, cx - s, cy], close=True, width=max(1, bs * 0.03))


def draw_structure(tiles, tile, r, c, x, y, bs, over_art=False, mimic_hint=False):
    """Wand, Tür, Auslöser und Gegenstand eines Feldes (über Boden und gemalten Elementen)."""
    kind = tile.get('type')
    if kind == 'Wall':
        draw_wall(tiles, tile, r, c, x, y, bs, over_art)
        return
    if kind == 'Door':
        above, below = tiles.get((r - 1, c)), tiles.get((r + 1, c))
        vertical = any(isinstance(n, dict) and n.get('type') == 'Wall' for n in (above, below))
        draw_door(x, y, bs, bool(tile.get('open')), vertical, locked=bool(tile.get('locked')),
                  broken=bool(tile.get('broken')))
        if tile.get('secret') and not tile.get('found'):  # unentdeckte Geheimtür: Spieler bekommen eine Wand
            draw_secret_hint(x, y, bs)
    elif kind == 'Trigger':
        draw_trigger(x, y, bs)
    furniture = tile.get('furniture')
    if isinstance(furniture, dict) and furniture.get('type'):
        from ui.map_props import draw_prop
        draw_prop(str(furniture.get('type') or ''), x, y, bs)
        if furniture.get('locked'):
            draw_lock_badge(x, y, bs)
        if mimic_hint and furniture.get('is_mimic'):
            from ui.map_props import draw_mimic_hint
            draw_mimic_hint(x, y, bs)


def draw_tiles(tiles, rows, cols, origin, bs, stone, over_art, rng=None, mimic_hint=False, between=None):
    """Alle Felder in zwei Durchgängen: Böden, optional ``between()`` (gemalte Elemente), dann Aufbauten.

    origin(r, c) liefert die linke untere Ecke eines Feldes; rng = (r0, r1, c0, c1) begrenzt auf den
    sichtbaren Ausschnitt.
    """
    r0, r1, c0, c1 = rng or (0, rows, 0, cols)
    cells = []
    for r in range(r0, r1):
        for c in range(c0, c1):
            tile = tiles.get((r, c))
            if isinstance(tile, dict):
                cells.append((r, c, tile, origin(r, c)))
    for r, c, tile, (x, y) in cells:
        draw_floor(tile, r, c, x, y, bs, stone)
    if between is not None:
        between()
    for r, c, tile, (x, y) in cells:
        draw_structure(tiles, tile, r, c, x, y, bs, over_art, mimic_hint)


# ----------------------------------------------------------------------------- Figuren
def side_color(side):
    return (theme.PLAYER if side == 'player' else theme.ENEMY if side == 'enemy'
            else theme.ALLY if side == 'ally' else theme.NEUTRAL)


def token_shadow(cx, cy, ts):
    d = ts * 0.8
    Color(0, 0, 0, 0.35)
    Ellipse(pos=(cx - d * 0.46, cy - ts * 0.47), size=(d * 0.92, d * 0.3))


def token_disc(cx, cy, ts, side):
    """Farbiger Ring (Seite) mit heller Scheibe; liefert (Mittelpunkt-y, Durchmesser)."""
    d = ts * 0.8
    base_y = cy - ts * 0.06
    ring = side_color(side)
    Color(*ring[:3], 0.95)
    Ellipse(pos=(cx - d / 2, base_y - d / 2), size=(d, d))
    inner = d - max(2.0, ts * 0.09)
    Color(*theme.color('SURFACE_HIGH'))
    Ellipse(pos=(cx - inner / 2, base_y - inner / 2), size=(inner, inner))
    return base_y, d


def token_sprite(texture, cx, base_y, d, ts):
    if texture is None:
        return
    s = ts * 0.9
    Color(1, 1, 1, 1)
    Rectangle(texture=texture, pos=(cx - s / 2, base_y - d / 2 + ts * 0.02), size=(s, s))


def draw_token(texture, side, cx, cy, ts):
    """Figur wie in der Sitzung: Schatten, Ring in Seitenfarbe, Pixel-Sprite."""
    token_shadow(cx, cy, ts)
    base_y, d = token_disc(cx, cy, ts, side)
    token_sprite(texture, cx, base_y, d, ts)
