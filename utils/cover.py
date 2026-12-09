"""Deckung auf dem Raster (Spielleiterhandbuch, Variante „Spielen auf einem Raster“).

Von der günstigsten Ecke des Angreiferfelds (bei Flächen: des Ursprungsfelds) gehen gedachte Linien zu den vier Ecken
des Zielfelds. Sind eine oder zwei davon blockiert, hat das Ziel halbe Deckung (+2 auf RK und Geschicklichkeits-
rettungswürfe), bei drei oder vier Dreivierteldeckung (+5). Ganz verdeckte Ziele kann man nicht anvisieren; das prüft
schon die Sichtlinie (utils/visibility.py).

Wände und geschlossene Türen blockieren. Figuren und blockierende Gegenstände (Tisch, Truhe, Fass …) dazwischen geben
höchstens halbe Deckung, wie in den Regeln für Kreaturen. Linien, die nur an einer Kante oder Ecke entlanglaufen,
gelten als frei. Reine Funktionen ohne Kivy.
"""
import math

from utils.map_templates import tile_blocks
from utils.visibility import blocks_sight

NONE, HALF, THREE_QUARTERS = 0, 2, 5
NAMES = {HALF: 'halbe Deckung', THREE_QUARTERS: 'Dreivierteldeckung'}
_EPS = 1e-9


def _tiles(map_or_tiles):
    if isinstance(map_or_tiles, dict) and isinstance(map_or_tiles.get('tiles'), dict):
        return map_or_tiles['tiles']
    return map_or_tiles if isinstance(map_or_tiles, dict) else {}


def _corners(pos):
    """Ecken eines Feldes (Zeile, Spalte) als Punkte (x = Spalte, y = Zeile)."""
    r, c = pos
    return ((c, r), (c + 1, r), (c, r + 1), (c + 1, r + 1))


def crosses(p, q, cell):
    """Schneidet die Strecke p→q das Innere des Feldes ``cell`` auf einer Länge größer null?"""
    r, c = cell
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    t0, t1 = 0.0, 1.0
    for edge, gap in ((-dx, x0 - c), (dx, c + 1 - x0), (-dy, y0 - r), (dy, r + 1 - y0)):
        if edge == 0:
            if gap <= _EPS:
                return False  # parallel auf oder außerhalb der Kante
            continue
        t = gap / edge
        if edge < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t1 - t0 <= _EPS:
            return False
    return t1 - t0 > _EPS


def obstacles(map_or_tiles, origin, target):
    """(feste, weiche) Hindernisfelder im Rechteck zwischen beiden Feldern, ohne die beiden selbst."""
    tiles = _tiles(map_or_tiles)
    hard, soft = [], []
    for r in range(min(origin[0], target[0]), max(origin[0], target[0]) + 1):
        for c in range(min(origin[1], target[1]), max(origin[1], target[1]) + 1):
            if (r, c) in (tuple(origin), tuple(target)):
                continue
            tile = tiles.get((r, c))
            if blocks_sight(tile):
                hard.append((r, c))
            elif tile_blocks(tile):
                soft.append((r, c))
    return hard, soft


def cover_bonus(map_or_tiles, origin, target):
    """Deckungsbonus des Feldes ``target`` gegen einen Angriff oder eine Fläche aus ``origin``: 0, 2 oder 5."""
    if origin is None or target is None:
        return NONE
    origin, target = tuple(origin), tuple(target)
    if origin == target:
        return NONE
    hard, soft = obstacles(map_or_tiles, origin, target)
    if not hard and not soft:
        return NONE
    best = math.inf
    for a in _corners(origin):
        walls = creatures = 0
        for b in _corners(target):
            if any(crosses(a, b, cell) for cell in hard):
                walls += 1
            elif any(crosses(a, b, cell) for cell in soft):
                creatures += 1
        if walls >= 3:
            level = THREE_QUARTERS
        elif walls or creatures:
            level = HALF
        else:
            level = NONE
        best = min(best, level)
        if best == NONE:
            break
    return int(best)


def describe(bonus):
    """„halbe Deckung +2“ oder ''."""
    return f'{NAMES[bonus]} +{bonus}' if bonus in NAMES else ''
