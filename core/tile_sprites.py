"""Pixel-Texturen für Spielfelder: Böden und Wände (16 × 16 Pixel, mehrere Varianten je Material).

Reine Python-Daten ohne Kivy; ui/tile_textures.py macht daraus Texturen. Jede Textur ist eine Liste von
Zeilen (oberste zuerst) mit (r, g, b, a)-Tupeln. Varianten werden pro Feld über dessen Position gewählt,
damit große Flächen nicht gekachelt wirken.
"""
import random

SIZE = 16
VARIANTS = 4

FLOOR_STYLES = {
    'stein': 'Steinplatten', 'kopfstein': 'Kopfsteinpflaster', 'holz': 'Holzdielen', 'fliesen': 'Fliesen',
    'marmor': 'Marmor', 'erde': 'Erde', 'gras': 'Gras', 'sand': 'Sand', 'schnee': 'Schnee', 'hoehle': 'Höhlenboden',
    'wasser': 'Seichtes Wasser', 'moos': 'Moos', 'teppich': 'Teppichboden',
}
WALL_STYLES = {
    'stein': 'Steinmauer', 'ziegel': 'Ziegelmauer', 'holz': 'Holzwand', 'fels': 'Felswand', 'hecke': 'Hecke',
    'palisade': 'Palisade', 'eis': 'Eiswand',
}


def _c(hex_value, alpha=255):
    v = hex_value.lstrip('#')
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), alpha


def _shade(color, factor):
    return tuple(max(0, min(255, int(ch * factor))) for ch in color[:3]) + (color[3] if len(color) > 3 else 255,)


def _noise(rows, rng, base, spread=0.08):
    for y in range(SIZE):
        for x in range(SIZE):
            rows[y][x] = _shade(base, 1 + rng.uniform(-spread, spread))


def _blank(color):
    return [[color] * SIZE for _ in range(SIZE)]


def _put(rows, x, y, color):
    if 0 <= x < SIZE and 0 <= y < SIZE:
        rows[y][x] = color


# -- Böden ------------------------------------------------------------------------
def _stein(rng, v):
    base, mortar = _c('6f6c72'), _c('3e3b42')
    rows = _blank(base)
    _noise(rows, rng, base, 0.07)
    split = 7 + v % 3
    for x in range(SIZE):
        rows[split][x] = mortar
        rows[15][x] = _shade(mortar, 1.1)
    for y in range(SIZE):
        col = 7 if y < split else (3 + v * 3) % 12 + 2
        rows[y][col] = mortar
        rows[y][15] = _shade(mortar, 1.1)
    for _ in range(3):
        _put(rows, rng.randrange(16), rng.randrange(16), _shade(base, 1.18))
    return rows


def _kopfstein(rng, v):
    mortar = _c('3a3632')
    rows = _blank(mortar)
    for cy in (2, 7, 12):
        offset = 0 if cy % 2 == 0 else 2
        for cx in range(offset, 18, 5):
            tone = _shade(_c('7c7468'), rng.uniform(0.85, 1.12))
            for y in range(cy - 2, cy + 3):
                for x in range(cx - 2, cx + 3):
                    if (x - cx) ** 2 + (y - cy) ** 2 <= 5:
                        _put(rows, x, y, tone)
            _put(rows, cx - 1, cy - 1, _shade(tone, 1.2))
    return rows


def _holz(rng, v):
    rows = _blank(_c('8a5a32'))
    planks = (0, 5, 10, 16)
    for i in range(3):
        tone = _shade(_c('8a5a32'), rng.uniform(0.9, 1.1))
        for y in range(planks[i], planks[i + 1]):
            for x in range(SIZE):
                rows[y][x] = _shade(tone, 1 + 0.06 * ((x * 3 + y * 7 + v) % 5 == 0) - 0.05 * (y == planks[i]))
        joint = (v * 5 + i * 7) % 14 + 1
        for y in range(planks[i], planks[i + 1]):
            rows[y][joint] = _c('4a2e18')
        _put(rows, (joint + 2) % 16, planks[i] + 2, _c('3a2414'))
    for y in planks[1:3]:
        for x in range(SIZE):
            rows[y][x] = _c('4a2e18')
    return rows


def _fliesen(rng, v):
    light, dark = _c('b9b2a4'), _c('6d665e')
    rows = _blank(light)
    for y in range(SIZE):
        for x in range(SIZE):
            tone = light if ((x // 8) + (y // 8)) % 2 == 0 else dark
            rows[y][x] = _shade(tone, 1 + rng.uniform(-0.03, 0.03))
            if x % 8 == 7 or y % 8 == 7:
                rows[y][x] = _shade(tone, 0.8)
    return rows


def _marmor(rng, v):
    base = _c('dcd8d0')
    rows = _blank(base)
    _noise(rows, rng, base, 0.03)
    x = rng.randrange(16)
    for y in range(SIZE):
        x = max(0, min(15, x + rng.choice((-1, 0, 1))))
        _put(rows, x, y, _c('9a96a2'))
    for i in range(SIZE):
        rows[15][i] = _c('b0aca4')
        rows[i][15] = _c('b0aca4')
    return rows


def _erde(rng, v):
    base = _c('6b4b2e')
    rows = _blank(base)
    _noise(rows, rng, base, 0.12)
    for _ in range(4 + v):
        _put(rows, rng.randrange(16), rng.randrange(16), _c('8a7a66'))
    return rows


def _gras(rng, v):
    base = _c('4f8a3a')
    rows = _blank(base)
    _noise(rows, rng, base, 0.1)
    for _ in range(14):
        x, y = rng.randrange(16), rng.randrange(1, 16)
        _put(rows, x, y, _c('6fae4e'))
        _put(rows, x, y - 1, _c('86c460'))
    if v == 3:
        for fx, fy, col in ((4, 5, 'f2e05a'), (11, 11, 'f0f0f0'), (13, 3, 'd86ad0')):
            _put(rows, fx, fy, _c(col))
    return rows


def _sand(rng, v):
    base = _c('d8c08a')
    rows = _blank(base)
    _noise(rows, rng, base, 0.05)
    for y in (3 + v, 9 + v % 3):
        for x in range(SIZE):
            if (x + y) % 5:
                _put(rows, x, y, _shade(base, 0.9))
    return rows


def _schnee(rng, v):
    base = _c('e6eef6')
    rows = _blank(base)
    _noise(rows, rng, base, 0.03)
    for _ in range(6):
        _put(rows, rng.randrange(16), rng.randrange(16), _c('c4d4e6'))
    return rows


def _hoehle(rng, v):
    base = _c('4a443e')
    rows = _blank(base)
    _noise(rows, rng, base, 0.14)
    for _ in range(3):
        x, y = rng.randrange(2, 14), rng.randrange(2, 14)
        for dx in (-1, 0, 1):
            _put(rows, x + dx, y, _c('2e2a26'))
    return rows


def _wasser(rng, v):
    base = _c('3a74b0')
    rows = _blank(base)
    _noise(rows, rng, base, 0.05)
    for y in (3, 8, 13):
        start = (v * 3 + y) % 8
        for x in range(start, min(16, start + 5)):
            _put(rows, x, y, _c('8ec4ee'))
    return rows


def _moos(rng, v):
    base = _c('3e6a34')
    rows = _blank(base)
    _noise(rows, rng, base, 0.16)
    for _ in range(8):
        _put(rows, rng.randrange(16), rng.randrange(16), _c('5a8a3e'))
    return rows


def _teppich(rng, v):
    base = _c('7a2630')
    rows = _blank(base)
    _noise(rows, rng, base, 0.04)
    for y in range(SIZE):
        for x in range(SIZE):
            if (x + y) % 8 == 0 or (x - y) % 8 == 0:
                rows[y][x] = _c('a8843a')
    return rows


# -- Wände -------------------------------------------------------------------------
def _wall_stein(rng, v):
    mortar = _c('2a272e')
    rows = _blank(mortar)
    for row in range(4):
        top = row * 4
        offset = 0 if row % 2 == 0 else 4
        for bx in range(-offset, 16, 8):
            tone = _shade(_c('5e5a64'), rng.uniform(0.85, 1.12))
            for y in range(top, top + 3):
                for x in range(bx, bx + 7):
                    _put(rows, x, y, tone)
            for x in range(bx, bx + 7):
                _put(rows, x, top, _shade(tone, 1.18))
    return rows


def _wall_ziegel(rng, v):
    mortar = _c('5a4a44')
    rows = _blank(mortar)
    for row in range(5):
        top = row * 3 + 1
        offset = 0 if row % 2 == 0 else 3
        for bx in range(-offset, 16, 6):
            tone = _shade(_c('9a4a36'), rng.uniform(0.85, 1.12))
            for y in range(top, top + 2):
                for x in range(bx, bx + 5):
                    _put(rows, x, y, tone)
    return rows


def _wall_holz(rng, v):
    rows = _blank(_c('5a3a20'))
    for lx in range(0, 16, 4):
        tone = _shade(_c('7a5030'), rng.uniform(0.88, 1.1))
        for y in range(SIZE):
            for x in range(lx, lx + 3):
                rows[y][x] = _shade(tone, 1.12 if x == lx else 1.0)
        rows[(v * 4 + lx) % 16][lx + 1] = _c('3a2414')
    return rows


def _wall_fels(rng, v):
    base = _c('5a544c')
    rows = _blank(base)
    _noise(rows, rng, base, 0.18)
    for _ in range(4):
        x, y = rng.randrange(16), rng.randrange(16)
        for i in range(4):
            _put(rows, x + i, y + (i % 2), _c('34302a'))
    return rows


def _wall_hecke(rng, v):
    base = _c('2a5a2a')
    rows = _blank(base)
    _noise(rows, rng, base, 0.2)
    for _ in range(18):
        _put(rows, rng.randrange(16), rng.randrange(16), _c('3e7a36'))
    return rows


def _wall_palisade(rng, v):
    rows = [[None] * SIZE for _ in range(SIZE)]
    for lx in range(0, 16, 4):
        tone = _shade(_c('6a4428'), rng.uniform(0.9, 1.1))
        for y in range(1, SIZE):
            for x in range(lx, lx + 3):
                rows[y][x] = tone
        rows[0][lx + 1] = tone
        rows[6][lx + 1] = _c('3a2414')
    for x in range(SIZE):
        rows[5][x] = _c('8a8a8a')
    for y in range(SIZE):
        for x in range(SIZE):
            if rows[y][x] is None:
                rows[y][x] = _c('3a2a1a')
    return rows


def _wall_eis(rng, v):
    base = _c('9ac8e8')
    rows = _blank(base)
    _noise(rows, rng, base, 0.06)
    for i in range(6):
        _put(rows, (v * 3 + i * 2) % 16, i * 2 + 2, _c('e8f6ff'))
    return rows


FLOOR_DRAW = {'stein': _stein, 'kopfstein': _kopfstein, 'holz': _holz, 'fliesen': _fliesen, 'marmor': _marmor,
              'erde': _erde, 'gras': _gras, 'sand': _sand, 'schnee': _schnee, 'hoehle': _hoehle, 'wasser': _wasser,
              'moos': _moos, 'teppich': _teppich}
WALL_DRAW = {'stein': _wall_stein, 'ziegel': _wall_ziegel, 'holz': _wall_holz, 'fels': _wall_fels,
             'hecke': _wall_hecke, 'palisade': _wall_palisade, 'eis': _wall_eis}
_CACHE = {}


def tile_pixels(kind, style, variant=0):
    """Pixel einer Boden- (kind='floor') oder Wandtextur (kind='wall'); unbekannte Stile → Standard."""
    table = WALL_DRAW if kind == 'wall' else FLOOR_DRAW
    style = style if style in table else 'stein'
    variant = int(variant) % VARIANTS
    key = (kind, style, variant)
    if key not in _CACHE:
        rng = random.Random(f'{kind}:{style}:{variant}')
        _CACHE[key] = table[style](rng, variant)
    return _CACHE[key]


def variant_for(row, col):
    return ((row * 73856093) ^ (col * 19349663)) % VARIANTS


def style_label(kind, style):
    return (WALL_STYLES if kind == 'wall' else FLOOR_STYLES).get(style, 'Standard')
