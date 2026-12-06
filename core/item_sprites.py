"""Pixel-Symbole für Gegenstände (16 × 16 Pixel) – Waffen, Rüstungen, Tränke, Ringe, Werkzeuge …

Reine Python-Daten ohne Kivy; ui/tile_textures.icon_texture macht daraus Texturen. Jedes Symbol ist eine
Liste von Zeilen (oberste zuerst) mit (r, g, b, a)-Tupeln oder None (durchsichtig). Die Formen werden aus
wenigen Grundformen gezeichnet und bekommen eine dunkle Kontur; `color` färbt den Akzent (Trankflüssigkeit,
Edelstein, Umhang …), `magic` fügt Funkeln hinzu.
"""
import math

SIZE = 16
OUTLINE = (28, 24, 32, 255)


def _c(hex_value, alpha=255):
    v = str(hex_value).lstrip('#')
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha


def _shade(color, factor):
    return tuple(max(0, min(255, int(ch * factor))) for ch in color[:3]) + (255,)


STEEL, STEEL_D, STEEL_L = _c('c4ccd6'), _c('7a8291'), _c('eef2f6')
WOOD, WOOD_D, WOOD_L = _c('8b5a32'), _c('5c3a1e'), _c('b07a48')
GOLD, GOLD_D = _c('f0be46'), _c('aa781e')
LEATHER, LEATHER_D = _c('96643c'), _c('644024')
CLOTH, PAPER, PAPER_D = _c('aa966e'), _c('ece2c4'), _c('c8b890')
RED, BLUE, GREEN, PURPLE = _c('be323c'), _c('466ed2'), _c('46a050'), _c('8a5ad0')
GLASS, FIRE, FIRE_IN = _c('c8e6f0'), _c('ff7a1e'), _c('ffe066')
BONE, STONE, DARK, WHITE = _c('e8e0c8'), _c('9a9aa4'), _c('3a3440'), _c('fafafa')


class _Canvas:
    def __init__(self):
        self.px = [[None] * SIZE for _ in range(SIZE)]

    def put(self, x, y, col):
        if 0 <= x < SIZE and 0 <= y < SIZE:
            self.px[y][x] = col

    def line(self, x0, y0, x1, y1, col, width=1):
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.put(x0, y0, col)
            if width > 1:
                self.put(x0 + 1, y0, col)
                if width > 2:
                    self.put(x0, y0 + 1, col)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def path(self, points, col, width=1):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            self.line(x0, y0, x1, y1, col, width)

    def rect(self, x, y, w, h, col):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                self.put(xx, yy, col)

    def circle(self, cx, cy, r, col, inner=None):
        for y in range(SIZE):
            for x in range(SIZE):
                d = math.hypot(x - cx, y - cy)
                if d <= r + 0.3 and (inner is None or d >= inner - 0.3):
                    self.px[y][x] = col

    def poly(self, points, col):
        n = len(points)
        for y in range(SIZE):
            for x in range(SIZE):
                px, py, inside = x + 0.5, y + 0.5, False
                for i in range(n):
                    (x0, y0), (x1, y1) = points[i], points[(i + 1) % n]
                    if (y0 > py) != (y1 > py) and px < (x1 - x0) * (py - y0) / ((y1 - y0) or 1e-9) + x0:
                        inside = not inside
                if inside:
                    self.px[y][x] = col

    def outline(self):
        src = [row[:] for row in self.px]
        for y in range(SIZE):
            for x in range(SIZE):
                if src[y][x] is not None:
                    continue
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < SIZE and 0 <= ny < SIZE and src[ny][nx] is not None and src[ny][nx] != OUTLINE:
                        self.px[y][x] = OUTLINE
                        break

    def sparkle(self, x, y, col=_c('fff6b0')):
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            self.put(x + dx, y + dy, col if (dx, dy) != (0, 0) else WHITE)


# -- Klingen ------------------------------------------------------------------------------
def _blade(c, length, guard=GOLD, width=2, curve=0):
    sx, sy = 5, 10
    tip = (min(14, sx + length), max(1, sy - length))
    pts = []
    steps = max(1, tip[0] - sx)
    for i in range(steps + 1):
        bend = int(round(curve * math.sin(math.pi * i / steps)))
        pts.append((sx + i, sy - i - bend))
    c.path(pts, STEEL)
    if width > 1:
        c.path([(x + 1, y) for x, y in pts[:-1]], STEEL_D)
        c.path([(x, y - 1) for x, y in pts[1:-1]], STEEL_L)
    c.line(3, 8, 7, 12, guard)
    c.line(2, 13, 4, 11, LEATHER_D)
    c.put(1, 14, guard)


def _schwert(c, a):
    _blade(c, 9)


def _kurzschwert(c, a):
    _blade(c, 6)


def _grossschwert(c, a):
    _blade(c, 10, width=2)
    c.line(2, 7, 7, 12, GOLD_D)


def _dolch(c, a):
    _blade(c, 4, guard=STEEL_D)


def _rapier(c, a):
    _blade(c, 10, width=1)
    c.circle(4, 11, 2, GOLD, inner=1.5)


def _krummsaebel(c, a):
    _blade(c, 8, curve=1.4)


def _sichel(c, a):
    c.line(4, 14, 6, 10, WOOD)
    c.circle(9, 6, 5, STEEL, inner=3.4)
    c.rect(4, 6, 6, 6, None)
    c.rect(9, 7, 6, 6, None)
    c.line(4, 14, 6, 10, WOOD)


# -- Äxte und Schlagwaffen -----------------------------------------------------------------
def _axt(c, a):
    c.line(4, 14, 10, 4, WOOD, 2)
    c.poly([(8, 2), (13, 1), (14, 7), (10, 7)], STEEL)
    c.line(13, 2, 14, 6, STEEL_L)


def _grossaxt(c, a):
    c.line(8, 3, 8, 14, WOOD)
    c.poly([(7, 2), (7, 8), (3, 10), (2, 5), (3, 1)], STEEL)
    c.poly([(9, 2), (13, 1), (14, 5), (13, 10), (9, 8)], STEEL)
    c.line(2, 4, 3, 9, STEEL_L)
    c.line(14, 3, 13, 9, STEEL_L)


def _keule(c, a):
    c.line(3, 13, 7, 9, WOOD_D, 2)
    c.circle(10, 6, 3.3, WOOD)
    c.put(9, 5, WOOD_L)
    c.put(12, 7, WOOD_D)


def _streitkolben(c, a):
    c.line(3, 13, 8, 8, STEEL_D, 2)
    c.circle(10, 6, 2.6, STEEL)
    for x, y in ((10, 2), (14, 6), (10, 10), (6, 6), (13, 3), (13, 9), (7, 3)):
        c.put(x, y, STEEL_D)
    c.put(9, 5, STEEL_L)


def _hammer(c, a):
    c.line(8, 6, 8, 14, WOOD)
    c.rect(4, 2, 9, 4, STEEL)
    c.line(4, 2, 12, 2, STEEL_L)
    c.line(4, 5, 12, 5, STEEL_D)


def _flegel(c, a):
    c.line(2, 14, 6, 10, WOOD, 2)
    for x, y in ((8, 9), (9, 8), (10, 8)):
        c.put(x, y, STEEL_D)
    c.circle(12, 5, 2.2, STEEL)
    for x, y in ((12, 2), (15, 5), (12, 8), (9, 5)):
        c.put(x, y, STEEL_D)


def _kampfstab(c, a):
    c.line(3, 14, 12, 3, WOOD, 2)
    c.put(3, 14, GOLD)
    c.put(4, 14, GOLD)
    c.circle(13, 2, 1.4, a or GOLD)


def _stange(c, a):
    c.line(2, 14, 14, 2, WOOD)
    c.line(3, 14, 14, 3, WOOD_D)


def _stangenwaffe(c, a):
    c.line(3, 15, 11, 3, WOOD)
    c.poly([(9, 2), (14, 3), (13, 8), (11, 6)], STEEL)
    c.line(11, 3, 13, 0, STEEL_L)


def _speer(c, a):
    c.line(2, 14, 10, 6, WOOD, 2)
    c.poly([(9, 5), (14, 1), (11, 8)], STEEL)
    c.put(12, 3, STEEL_L)


def _dreizack(c, a):
    c.line(8, 6, 8, 15, WOOD)
    c.line(4, 6, 12, 6, STEEL)
    for x, top in ((4, 2), (8, 1), (12, 2)):
        c.line(x, 6, x, top, STEEL)
        c.put(x, top - 1, STEEL_L)


def _peitsche(c, a):
    c.line(2, 14, 5, 11, LEATHER_D, 2)
    c.path([(6, 10), (8, 8), (10, 6), (12, 6), (13, 7), (13, 9), (12, 11), (10, 12)], LEATHER)


# -- Fernkampf ----------------------------------------------------------------------------
def _bogen(c, a):
    pts = [(int(round(5 + 6 * (1 - ((y - 7.5) / 6.5) ** 2))), y) for y in range(1, 15)]
    c.path(pts, WOOD, 1)
    c.path([(x - 1, y) for x, y in pts[2:-2]], WOOD_L)
    c.line(5, 1, 5, 14, PAPER_D)


def _armbrust(c, a):
    c.line(8, 4, 8, 14, WOOD, 2)
    pts = [(x, int(round(5 - 2 * (1 - ((x - 8) / 6) ** 2)))) for x in range(2, 15)]
    c.path(pts, STEEL_D)
    c.line(2, 5, 14, 5, PAPER_D)
    c.line(8, 1, 8, 4, STEEL)


def _schleuder(c, a):
    c.line(3, 2, 7, 11, LEATHER_D)
    c.line(12, 2, 9, 11, LEATHER_D)
    c.circle(8, 12, 2.2, LEATHER)
    c.circle(8, 12, 0.8, STONE)


def _blasrohr(c, a):
    c.line(2, 13, 13, 2, WOOD_L, 2)
    c.put(2, 13, WOOD_D)
    c.put(13, 2, WOOD_D)


def _arrow(c, x0, y0, x1, y1, fletch=RED):
    c.line(x0, y0, x1, y1, WOOD_L)
    c.poly([(x1 - 1, y1 - 1), (x1 + 3, y1 - 3), (x1 + 1, y1 + 1)], STEEL)
    c.put(x0 - 1, y0, fletch)
    c.put(x0, y0 + 1, fletch)
    c.put(x0 + 1, y0 + 1, fletch)


def _pfeile(c, a):
    _arrow(c, 3, 12, 10, 5)
    _arrow(c, 5, 14, 12, 7)


def _bolzen(c, a):
    _arrow(c, 4, 12, 9, 7, STEEL_D)
    _arrow(c, 6, 14, 11, 9, STEEL_D)


def _wurfpfeil(c, a):
    _arrow(c, 5, 11, 9, 7, a or BLUE)


def _kugeln(c, a):
    for x, y in ((5, 10), (10, 11), (8, 6)):
        c.circle(x, y, 1.8, STEEL_D)
        c.put(x - 1, y - 1, STEEL_L)


def _netz(c, a):
    for y in range(SIZE):
        for x in range(SIZE):
            if math.hypot(x - 7.5, y - 7.5) <= 6.6 and ((x + y) % 4 == 0 or (x - y) % 4 == 0):
                c.put(x, y, CLOTH)


# -- Rüstung und Kleidung ------------------------------------------------------------------
_TORSO = [(4, 3), (6, 2), (10, 2), (12, 3), (13, 7), (12, 14), (4, 14), (3, 7)]


def _ruestung_leicht(c, a):
    c.poly(_TORSO, LEATHER)
    c.line(7, 2, 8, 4, LEATHER_D)
    c.line(9, 2, 8, 4, LEATHER_D)
    c.line(5, 9, 11, 9, LEATHER_D)
    c.line(8, 5, 8, 13, LEATHER_D)


def _ruestung_mittel(c, a):
    c.poly(_TORSO, STEEL_D)
    for y in range(3, 14):
        for x in range(4, 13):
            if c.px[y][x] is not None and (x + y) % 2 == 0:
                c.px[y][x] = STEEL
    c.line(7, 2, 8, 4, DARK)
    c.line(9, 2, 8, 4, DARK)


def _ruestung_schwer(c, a):
    c.poly(_TORSO, STEEL)
    c.circle(4, 4, 2, STEEL_D)
    c.circle(12, 4, 2, STEEL_D)
    c.line(8, 4, 8, 13, STEEL_L)
    c.line(5, 10, 11, 10, STEEL_D)
    c.line(6, 2, 10, 2, GOLD)


def _schild(c, a):
    c.poly([(3, 2), (13, 2), (13, 8), (8, 14), (3, 8)], STEEL_D)
    c.poly([(4, 3), (12, 3), (12, 8), (8, 12), (4, 8)], a or BLUE)
    c.line(8, 4, 8, 10, GOLD)
    c.line(6, 6, 10, 6, GOLD)


def _helm(c, a):
    c.circle(8, 8, 5.6, STEEL)
    c.rect(2, 8, 13, 5, STEEL)
    c.rect(0, 13, 16, 3, None)
    c.line(4, 9, 12, 9, DARK)
    c.line(8, 9, 8, 12, STEEL_D)
    c.line(6, 3, 10, 3, STEEL_L)


def _handschuhe(c, a):
    c.rect(4, 7, 7, 7, LEATHER)
    for x in (4, 6, 8, 10):
        c.line(x, 3, x, 7, LEATHER)
    c.line(11, 9, 13, 7, LEATHER)
    c.line(4, 12, 10, 12, LEATHER_D)


def _stiefel(c, a):
    c.poly([(4, 2), (9, 2), (9, 10), (13, 11), (13, 14), (4, 14)], LEATHER)
    c.line(4, 13, 13, 13, LEATHER_D)
    c.line(4, 3, 9, 3, LEATHER_D)


def _guertel(c, a):
    c.rect(1, 6, 14, 4, LEATHER)
    c.rect(6, 5, 4, 6, GOLD)
    c.rect(7, 6, 2, 4, LEATHER_D)
    c.line(1, 6, 14, 6, LEATHER_D)


def _armschienen(c, a):
    for x in (3, 9):
        c.rect(x, 3, 4, 10, LEATHER)
        c.line(x, 5, x + 3, 5, GOLD)
        c.line(x, 10, x + 3, 10, GOLD)


def _umhang(c, a):
    col = a or RED
    c.poly([(6, 1), (10, 1), (14, 14), (2, 14)], col)
    c.line(8, 3, 6, 13, _shade(col, 0.7))
    c.line(9, 3, 11, 13, _shade(col, 0.7))
    c.rect(7, 1, 2, 2, GOLD)


def _robe(c, a):
    col = a or PURPLE
    c.poly([(6, 1), (10, 1), (13, 14), (3, 14)], col)
    c.poly([(6, 2), (2, 8), (4, 9), (6, 6)], col)
    c.poly([(10, 2), (14, 8), (12, 9), (10, 6)], col)
    c.line(8, 2, 8, 14, GOLD)


def _kleidung(c, a):
    col = a or CLOTH
    c.poly([(5, 2), (11, 2), (14, 6), (12, 7), (11, 5), (11, 14), (5, 14), (5, 5), (4, 7), (2, 6)], col)
    c.line(7, 2, 8, 4, _shade(col, 0.7))
    c.line(9, 2, 8, 4, _shade(col, 0.7))


# -- Schmuck und Magie ---------------------------------------------------------------------
def _ring(c, a):
    c.circle(8, 9, 4.6, GOLD, inner=3)
    c.circle(8, 4, 2, a or RED)
    c.put(7, 3, WHITE)


def _amulett(c, a):
    c.line(3, 1, 8, 8, GOLD_D)
    c.line(13, 1, 8, 8, GOLD_D)
    c.circle(8, 11, 3.2, GOLD)
    c.circle(8, 11, 2, a or BLUE)
    c.put(7, 10, WHITE)


def _kette(c, a):
    for i in range(14):
        ang = math.pi * i / 13
        c.put(int(round(8 - 6 * math.cos(ang))), int(round(3 + 8 * math.sin(ang))), GOLD)
    c.circle(8, 12, 1.5, a or RED)


def _trank(c, a):
    col = a or RED
    c.circle(8, 10, 4.8, GLASS)
    c.rect(7, 2, 3, 4, GLASS)
    for y in range(9, 15):
        for x in range(3, 14):
            if c.px[y][x] == GLASS and math.hypot(x - 8, y - 10) <= 4.0:
                c.px[y][x] = col
    c.rect(7, 1, 3, 2, WOOD)
    c.put(6, 8, WHITE)


def _flasche(c, a):
    col = a or GREEN
    c.rect(5, 6, 7, 9, GLASS)
    c.rect(7, 2, 3, 4, GLASS)
    c.rect(6, 9, 5, 5, col)
    c.rect(7, 1, 3, 2, WOOD)
    c.put(6, 7, WHITE)


def _zauberstab(c, a):
    c.line(3, 13, 11, 5, WOOD_D)
    c.line(4, 13, 11, 6, WOOD)
    c.sparkle(12, 3, _c('fff6b0') if a is None else a)


def _rute(c, a):
    c.line(3, 13, 12, 4, STEEL_D, 2)
    c.circle(13, 3, 1.4, GOLD)
    c.put(3, 13, GOLD)


def _schriftrolle(c, a):
    c.rect(4, 3, 9, 10, PAPER)
    c.rect(3, 2, 11, 2, PAPER_D)
    c.rect(3, 12, 11, 2, PAPER_D)
    for y in (5, 7, 9):
        c.line(5, y, 11, y, DARK if y != 9 else _c('6a6060'))
    c.circle(10, 10, 1.2, a or RED)


def _buch(c, a):
    col = a or RED
    c.rect(3, 2, 10, 12, col)
    c.rect(12, 3, 2, 10, PAPER)
    c.line(3, 2, 3, 13, _shade(col, 0.6))
    c.circle(8, 7, 1.6, GOLD)


def _kristall(c, a):
    col = a or PURPLE
    c.poly([(8, 1), (12, 5), (11, 13), (8, 15), (5, 13), (4, 5)], col)
    c.line(8, 2, 8, 14, _shade(col, 1.35))
    c.line(5, 5, 8, 8, _shade(col, 1.2))


def _edelstein(c, a):
    col = a or RED
    c.poly([(3, 6), (6, 3), (10, 3), (13, 6), (8, 13)], col)
    c.poly([(4, 6), (6, 4), (10, 4), (12, 6)], _shade(col, 1.35))
    c.put(6, 4, WHITE)


def _wunder(c, a):
    col = a or PURPLE
    c.circle(8, 8, 5, col)
    c.circle(7, 7, 2.6, _shade(col, 1.3))
    c.put(6, 6, WHITE)


def _staub(c, a):
    c.circle(8, 11, 3.6, LEATHER)
    c.rect(7, 6, 3, 2, LEATHER_D)
    for x, y in ((4, 3), (8, 2), (12, 4), (11, 1), (5, 6)):
        c.put(x, y, a or _c('fff6b0'))


def _figur(c, a):
    col = a or STONE
    c.rect(4, 12, 9, 3, STONE)
    c.poly([(5, 12), (6, 7), (10, 6), (12, 9), (11, 12)], col)
    c.circle(11, 5, 2, col)
    c.put(12, 4, DARK)


def _heiliges_symbol(c, a):
    for ang in range(0, 360, 45):
        r = math.radians(ang)
        c.line(8, 8, int(round(8 + 6 * math.cos(r))), int(round(8 + 6 * math.sin(r))), GOLD_D)
    c.circle(8, 8, 3.2, GOLD)
    c.put(7, 7, WHITE)


def _mistel(c, a):
    c.line(8, 2, 8, 12, GREEN)
    for y, d in ((5, -1), (8, 1), (10, -1)):
        c.poly([(8, y), (8 + 4 * d, y - 2), (8 + 5 * d, y)], GREEN)
    for x, y in ((7, 12), (9, 13), (8, 14)):
        c.put(x, y, WHITE)


def _horn(c, a):
    for i in range(10):
        t = i / 9
        c.circle(3 + t * 9, 12 - t * 7 - math.sin(t * math.pi) * 2, 0.6 + t * 2.2, BONE)
    c.line(5, 9, 6, 12, GOLD)


def _instrument(c, a):
    c.line(9, 7, 14, 2, WOOD_D, 2)
    c.circle(6, 10, 4.2, WOOD)
    c.circle(6, 10, 1.3, DARK)
    c.line(4, 12, 13, 3, PAPER_D)


def _glocke(c, a):
    c.poly([(6, 3), (10, 3), (12, 10), (13, 12), (3, 12), (4, 10)], GOLD)
    c.circle(8, 13, 1.3, GOLD_D)
    c.circle(8, 2, 1.3, GOLD_D, inner=0.6)
    c.line(6, 5, 5, 10, _c('fff0a0'))


def _spiegel(c, a):
    c.circle(8, 6, 5, GOLD)
    c.circle(8, 6, 3.6, GLASS)
    c.line(8, 11, 8, 15, GOLD_D)
    c.line(6, 4, 7, 3, WHITE)


def _brille(c, a):
    for x in (4, 12):
        c.circle(x, 8, 3, STEEL_D)
        c.circle(x, 8, 1.8, a or _c('7ec8f0'))
    c.line(7, 8, 9, 8, STEEL_D)


def _fernrohr(c, a):
    c.line(2, 13, 7, 8, GOLD_D, 2)
    c.line(7, 8, 13, 2, GOLD, 3)
    c.put(13, 2, GLASS)


def _teppich(c, a):
    col = a or RED
    c.poly([(2, 5), (12, 3), (14, 11), (4, 13)], col)
    c.path([(3, 6), (12, 4), (13, 10), (4, 12), (3, 6)], GOLD)
    for x, y in ((1, 6), (1, 9), (2, 12)):
        c.put(x, y, PAPER_D)


def _besen(c, a):
    c.line(13, 2, 6, 9, WOOD)
    c.poly([(6, 8), (8, 10), (4, 15), (1, 12)], _c('d8b860'))
    c.line(5, 10, 3, 13, _c('a88a40'))


def _karten(c, a):
    c.rect(3, 4, 7, 10, PAPER)
    c.rect(6, 2, 7, 10, WHITE)
    c.put(9, 6, RED)
    c.put(8, 5, RED)
    c.put(10, 5, RED)
    c.put(9, 7, RED)


def _wuerfel(c, a):
    c.rect(3, 3, 10, 10, WHITE)
    for x, y in ((4, 4), (7, 7), (10, 10)):
        c.rect(x, y, 2, 2, DARK)
    c.line(3, 12, 12, 12, PAPER_D)


# -- Ausrüstung ----------------------------------------------------------------------------
def _beutel(c, a):
    c.circle(8, 10, 4.8, LEATHER)
    c.poly([(5, 3), (11, 3), (10, 6), (6, 6)], LEATHER)
    c.line(5, 6, 11, 6, LEATHER_D)
    c.put(6, 9, _shade(LEATHER, 1.25))


def _rucksack(c, a):
    c.rect(3, 4, 10, 10, LEATHER)
    c.rect(3, 3, 10, 5, LEATHER_D)
    c.rect(7, 6, 2, 3, GOLD)
    c.line(5, 9, 5, 13, LEATHER_D)
    c.line(10, 9, 10, 13, LEATHER_D)


def _seil(c, a):
    for r in (6, 4, 2):
        c.circle(8, 8, r, CLOTH, inner=r - 0.9)
    c.line(13, 11, 15, 14, CLOTH)


def _fackel(c, a):
    c.line(4, 14, 9, 8, WOOD, 2)
    c.circle(10, 5, 3, FIRE)
    c.circle(10, 6, 1.5, FIRE_IN)
    c.put(11, 1, FIRE)


def _laterne(c, a):
    c.rect(4, 4, 9, 10, STEEL_D)
    c.rect(5, 5, 7, 8, FIRE_IN)
    c.circle(8, 9, 1.2, FIRE)
    c.circle(8, 2, 1.6, STEEL_D, inner=0.8)


def _kerze(c, a):
    c.rect(6, 6, 4, 9, PAPER)
    c.line(9, 6, 9, 14, PAPER_D)
    c.put(8, 5, DARK)
    c.circle(8, 3, 1.2, FIRE)
    c.put(8, 3, FIRE_IN)


def _schlafsack(c, a):
    col = a or GREEN
    c.rect(2, 5, 12, 7, col)
    c.circle(13, 8, 3.4, _shade(col, 1.2))
    c.circle(13, 8, 1.5, _shade(col, 0.7))
    for x in (5, 9):
        c.line(x, 5, x, 11, LEATHER_D)


def _rationen(c, a):
    c.circle(6, 9, 4, WOOD_L)
    c.line(4, 8, 8, 8, WOOD)
    c.poly([(9, 8), (14, 10), (14, 13), (9, 13)], _c('f0d050'))
    c.put(11, 11, _c('c8a830'))


def _wasserschlauch(c, a):
    c.circle(8, 10, 4.6, LEATHER)
    c.rect(7, 3, 3, 4, LEATHER_D)
    c.rect(7, 1, 3, 2, WOOD)
    c.put(6, 8, _shade(LEATHER, 1.25))


def _truhe(c, a):
    c.rect(2, 7, 13, 7, WOOD)
    c.poly([(2, 7), (3, 4), (13, 4), (14, 7)], WOOD_L)
    c.line(2, 7, 14, 7, WOOD_D)
    c.rect(7, 6, 3, 4, GOLD)
    for x in (4, 12):
        c.line(x, 4, x, 13, STEEL_D)


def _fass(c, a):
    c.poly([(4, 2), (12, 2), (13, 8), (12, 14), (4, 14), (3, 8)], WOOD)
    for y in (4, 8, 12):
        c.line(3, y, 13, y, STEEL_D)
    c.line(8, 2, 8, 14, WOOD_D)


def _schale(c, a):
    c.circle(8, 8, 6, STONE)
    c.rect(0, 0, 16, 8, None)
    c.line(2, 8, 14, 8, _shade(STONE, 1.25))
    c.rect(6, 14, 5, 1, STONE)


def _schaufel(c, a):
    c.line(8, 1, 8, 9, WOOD)
    c.line(6, 1, 10, 1, WOOD_D)
    c.poly([(5, 9), (11, 9), (11, 13), (8, 15), (5, 13)], STEEL)


def _spitzhacke(c, a):
    c.line(8, 4, 8, 15, WOOD)
    c.path([(1, 6), (3, 4), (6, 3), (10, 3), (13, 4), (15, 6)], STEEL, 1)
    c.path([(3, 5), (6, 4), (10, 4), (13, 5)], STEEL_D)


def _brecheisen(c, a):
    c.line(4, 14, 11, 4, STEEL_D, 2)
    c.path([(11, 4), (11, 2), (13, 1), (14, 2)], STEEL_D)


def _werkzeug(c, a):
    c.line(3, 13, 10, 6, WOOD)
    c.poly([(9, 3), (13, 7), (11, 9), (7, 5)], STEEL)
    c.line(13, 13, 6, 6, STEEL_D)
    c.put(14, 14, WOOD_D)


def _kit(c, a):
    col = a or _c('7a5030')
    c.rect(2, 5, 12, 9, col)
    c.rect(6, 3, 4, 2, None)
    c.circle(8, 4, 2, DARK, inner=1.2)
    c.line(2, 8, 13, 8, _shade(col, 0.7))
    c.rect(7, 7, 2, 3, GOLD)


def _schloss(c, a):
    c.circle(8, 6, 3.6, STEEL_D, inner=2.4)
    c.rect(4, 7, 9, 7, GOLD)
    c.put(8, 9, DARK)
    c.put(8, 10, DARK)


def _falle(c, a):
    c.circle(8, 8, 6, STEEL_D, inner=4.8)
    for x in range(3, 14, 2):
        c.put(x, 8, STEEL)
        c.put(x, 7, STEEL_L)
    c.line(8, 13, 8, 15, STEEL_D)


def _kraehenfuesse(c, a):
    for x, y in ((4, 5), (11, 4), (6, 11), (12, 11)):
        c.line(x - 2, y + 1, x, y, STEEL_D)
        c.line(x + 2, y + 1, x, y, STEEL_D)
        c.line(x, y - 2, x, y, STEEL)


def _nadeln(c, a):
    for x in (4, 7, 10):
        c.line(x, 13, x + 3, 2, STEEL)
        c.put(x + 3, 3, DARK)


def _feder(c, a):
    c.line(3, 14, 12, 3, DARK)
    c.poly([(5, 10), (11, 2), (14, 1), (12, 6), (7, 11)], a or PAPER)
    c.line(4, 13, 12, 3, PAPER_D)


def _kleinkram(c, a):
    c.circle(5, 5, 3, GOLD, inner=1.6)
    c.line(7, 7, 13, 13, GOLD)
    c.line(11, 13, 12, 12, GOLD)
    c.put(10, 12, GOLD)
    c.put(12, 10, GOLD)


DRAW = {
    'schwert': _schwert, 'kurzschwert': _kurzschwert, 'grossschwert': _grossschwert, 'dolch': _dolch,
    'rapier': _rapier, 'krummsaebel': _krummsaebel, 'sichel': _sichel, 'axt': _axt, 'grossaxt': _grossaxt,
    'keule': _keule, 'streitkolben': _streitkolben, 'hammer': _hammer, 'flegel': _flegel,
    'kampfstab': _kampfstab, 'stange': _stange, 'stangenwaffe': _stangenwaffe, 'speer': _speer,
    'dreizack': _dreizack, 'peitsche': _peitsche, 'bogen': _bogen, 'armbrust': _armbrust,
    'schleuder': _schleuder, 'blasrohr': _blasrohr, 'pfeile': _pfeile, 'bolzen': _bolzen,
    'wurfpfeil': _wurfpfeil, 'kugeln': _kugeln, 'netz': _netz, 'ruestung_leicht': _ruestung_leicht,
    'ruestung_mittel': _ruestung_mittel, 'ruestung_schwer': _ruestung_schwer, 'schild': _schild,
    'helm': _helm, 'handschuhe': _handschuhe, 'stiefel': _stiefel, 'guertel': _guertel,
    'armschienen': _armschienen, 'umhang': _umhang, 'robe': _robe, 'kleidung': _kleidung, 'ring': _ring,
    'amulett': _amulett, 'kette': _kette, 'trank': _trank, 'flasche': _flasche, 'zauberstab': _zauberstab,
    'rute': _rute, 'schriftrolle': _schriftrolle, 'buch': _buch, 'kristall': _kristall,
    'edelstein': _edelstein, 'wunder': _wunder, 'staub': _staub, 'figur': _figur,
    'heiliges_symbol': _heiliges_symbol, 'mistel': _mistel, 'horn': _horn, 'instrument': _instrument,
    'glocke': _glocke, 'spiegel': _spiegel, 'brille': _brille, 'fernrohr': _fernrohr, 'teppich': _teppich,
    'besen': _besen, 'karten': _karten, 'wuerfel': _wuerfel, 'beutel': _beutel, 'rucksack': _rucksack,
    'seil': _seil, 'fackel': _fackel, 'laterne': _laterne, 'kerze': _kerze, 'schlafsack': _schlafsack,
    'rationen': _rationen, 'wasserschlauch': _wasserschlauch, 'truhe': _truhe, 'fass': _fass,
    'schale': _schale, 'schaufel': _schaufel, 'spitzhacke': _spitzhacke, 'brecheisen': _brecheisen,
    'werkzeug': _werkzeug, 'kit': _kit, 'schloss': _schloss, 'falle': _falle,
    'kraehenfuesse': _kraehenfuesse, 'nadeln': _nadeln, 'feder': _feder, 'kleinkram': _kleinkram,
}
FALLBACK = 'beutel'
_CACHE = {}


def icon_pixels(icon, color=None, magic=False):
    """Pixel des Symbols `icon` (unbekannt → Beutel); color: Akzentfarbe als Hex, magic: Funkeln."""
    key = (icon if icon in DRAW else FALLBACK, color or None, bool(magic))
    if key not in _CACHE:
        canvas = _Canvas()
        accent = None
        if color:
            try:
                accent = _c(color)
            except (ValueError, IndexError):
                accent = None
        DRAW[key[0]](canvas, accent)
        canvas.outline()
        if magic:
            canvas.sparkle(13, 2)
            canvas.put(2, 13, _c('fff6b0'))
        _CACHE[key] = canvas.px
    return _CACHE[key]


def item_icon(item):
    """(Symbol, Farbe, magisch) für einen Katalogeintrag aus core.item_data."""
    item = item or {}
    return item.get('icon') or FALLBACK, item.get('color'), bool(item.get('magic'))
