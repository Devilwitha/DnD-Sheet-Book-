"""Pixel-Sprites (32 × 32) für alle Monster des SRD 5.1 – ohne Kivy.

Jedes Monster wird aus Grundformen (Tierkopf, Vogel, Reptil, Insekt, Meerestier, Schwarm, Schleim,
Elementar, Geist, Konstrukt, Pflanze, Drache oder humanoide Figur mit Zusätzen wie Flügeln,
Hörnern oder Schlangenhaar) und eigenen Farben zusammengesetzt. Winzige und kleine Kreaturen
werden verkleinert gezeichnet. ``monster_sprite(name)`` liefert die Pixelzeilen oder None, wenn
der Name unbekannt ist.

Die Monsterauswahl folgt dem System Reference Document 5.1 (CC-BY-4.0, siehe licenses/).
"""
import math
import random

from core.appearance import (BONE, DARK, GOLD, METAL, OUTLINE, SIZE, WHITE, _Canvas, _c, _humanoid, _mix,
                             _outfit, _shade, _torso)
from core.monster_index import MONSTERS

SCALE = {'T': 0.66, 'S': 0.82}


def C(value):
    return _c(value) if isinstance(value, str) else value


def _rgba(color, alpha):
    color = C(color)
    return (color[0], color[1], color[2], alpha)


# --------------------------------------------------------------------------- Zeichenhelfer

def _put(cv, x, y, color, mirror=False):
    cv.put(int(x), int(y), color)
    if mirror:
        cv.put(SIZE - 1 - int(x), int(y), color)


def _line(cv, x0, y0, x1, y1, color, width=1, mirror=False):
    steps = int(max(abs(x1 - x0), abs(y1 - y0))) * 2 + 1
    for i in range(steps + 1):
        t = i / steps
        x, y = int(round(x0 + (x1 - x0) * t)), int(round(y0 + (y1 - y0) * t))
        for d in range(width):
            _put(cv, x + d, y, color, mirror)


def _ell(cv, cx, cy, rx, ry, color, shade=None, mirror=False, where=None, empty=False):
    for center in ((cx, 32 - cx) if mirror else (cx,)):
        for x, y, dx, _dy in cv.ellipse_pixels(center, cy, rx, ry):
            if where is not None and not where(x, y):
                continue
            if empty and cv.get(x, y) is not None:
                continue
            side = dx > 0.5 if center <= 16 else dx < -0.5
            cv.put(x, y, shade if shade is not None and side else color)


def _ring(cv, cx, cy, rx, ry, width, color, mirror=False):
    inner = {(x, y) for x, y, _a, _b in cv.ellipse_pixels(cx, cy, max(0.3, rx - width), max(0.3, ry - width))}
    for x, y, _a, _b in cv.ellipse_pixels(cx, cy, rx, ry):
        if (x, y) not in inner:
            _put(cv, x, y, color, mirror)


def _poly(cv, pts, color, mirror=False, empty=False):
    ys = [p[1] for p in pts]
    for y in range(max(0, int(min(ys))), min(SIZE - 1, int(max(ys)) + 1) + 1):
        yc = y + 0.5
        xs = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            for x in range(int(a + 0.5), int(b + 0.5)):
                if empty and cv.get(x, y) is not None:
                    continue
                _put(cv, x, y, color, mirror)


def _under(cv, painter):
    """Zeichnet hinter die vorhandenen Pixel (z. B. Flügel hinter den Körper)."""
    tmp = _Canvas()
    painter(tmp)
    for y in range(SIZE):
        for x in range(SIZE):
            if cv.px[y][x] is None and tmp.px[y][x] is not None:
                cv.px[y][x] = tmp.px[y][x]


def _paste(dst, src, factor, ox, oy, empty=False):
    n = int(round(SIZE * factor))
    for y in range(n):
        for x in range(n):
            px = src.get(int((x + 0.5) / factor), int((y + 0.5) / factor))
            if px is None or (empty and dst.get(ox + x, oy + y) is not None):
                continue
            dst.put(ox + x, oy + y, px)


def _scaled(src, factor, anchor='bottom'):
    dst = _Canvas()
    n = int(round(SIZE * factor))
    oy = SIZE - n if anchor == 'bottom' else (SIZE - n) // 2
    _paste(dst, src, factor, (SIZE - n) // 2, oy)
    for attr in ('outline_color',):
        if hasattr(src, attr):
            setattr(dst, attr, getattr(src, attr))
    return dst


def _recolor(cv, fn):
    for y in range(SIZE):
        for x in range(SIZE):
            px = cv.px[y][x]
            if px is not None:
                cv.px[y][x] = fn(px)


def _alpha(cv, alpha):
    _recolor(cv, lambda p: (p[0], p[1], p[2], int((p[3] if len(p) > 3 else 255) * alpha / 255)))


def _speckle(cv, color, seed, count, area=(4, 4, 27, 30), only=None):
    rnd = random.Random(seed)
    for _ in range(count * 4):
        x, y = rnd.randint(area[0], area[2]), rnd.randint(area[1], area[3])
        current = cv.get(x, y)
        if current is not None and (only is None or current == only):
            cv.put(x, y, color)
            count -= 1
            if count <= 0:
                return


def _eyes(cv, y, color, left=12, right=19, pupil=True, glow=False):
    color = C(color)
    if glow:
        for x in (left, left + 1, right - 1, right):
            cv.put(x, y, color)
        return
    cv.put(left, y, color)
    cv.put(right, y, color)
    if pupil:
        cv.put(left + 1, y, DARK)
        cv.put(right - 1, y, DARK)


# --------------------------------------------------------------------------- Flügel und Zusätze

def _wings(cv, kind, color, size=1.0, empty=True):
    color = C(color)
    dark = _shade(color, 0.72)
    light = _mix(color, (255, 255, 255), 0.25)

    def sc(pts):
        return [(10 + (x - 10) * size, 23 + (y - 23) * size) for x, y in pts]
    if kind == 'feather':
        _poly(cv, sc([(11, 24), (5, 9), (0, 5), (0, 22), (4, 27)]), color, mirror=True, empty=empty)
        for a, b in (((10, 23), (1, 8)), ((9, 24), (1, 14)), ((8, 25), (1, 20))):
            (x0, y0), (x1, y1) = sc([a, b])
            _line(cv, x0, y0, x1, y1, light if a[1] % 2 else dark, mirror=True)
    elif kind == 'bat':
        _poly(cv, sc([(11, 22), (4, 5), (0, 9), (0, 21), (2, 19), (4, 23), (6, 21), (8, 25)]), color,
              mirror=True, empty=empty)
        for b in ((4, 5), (0, 12), (1, 19)):
            (x0, y0), (x1, y1) = sc([(10, 22), b])
            _line(cv, x0, y0, x1, y1, dark, mirror=True)
    elif kind == 'insect':
        for cx, cy, rx, ry in ((6.5, 13, 5, 6.5), (7, 22, 4, 4)):
            _ell(cv, 16 - (16 - cx) * size, cy, rx * size, ry * size, _rgba(color, 150), mirror=True, empty=empty)
    elif kind == 'stub':
        _poly(cv, [(11, 23), (7, 15), (5, 16), (6, 24)], color, mirror=True, empty=empty)


def _horns(cv, kind, color, top=6):
    color = C(color)
    tip = _mix(color, (255, 255, 255), 0.35)
    if kind == 'devil':
        _line(cv, 11, top + 1, 10, top - 2, color, 2, mirror=True)
        _line(cv, 10, top - 2, 8, top - 4, color, 2, mirror=True)
        _put(cv, 8, top - 5, tip, mirror=True)
    elif kind == 'big':
        _line(cv, 10, top + 1, 5, top - 1, color, 2, mirror=True)
        _line(cv, 5, top - 1, 3, top - 5, color, 2, mirror=True)
        _put(cv, 3, top - 6, tip, mirror=True)
    elif kind == 'small':
        _line(cv, 11, top, 10, top - 2, color, 1, mirror=True)
    elif kind == 'goat':
        _line(cv, 11, top + 1, 9, top - 3, color, 2, mirror=True)
        _line(cv, 9, top - 3, 7, top - 4, color, 1, mirror=True)
    elif kind == 'ram':
        _ring(cv, 8.5, top + 5, 3.2, 3.4, 1.4, color, mirror=True)
    elif kind == 'bull':
        _line(cv, 10, top + 2, 5, top + 1, color, 2, mirror=True)
        _line(cv, 5, top + 1, 3, top - 3, color, 2, mirror=True)
        _put(cv, 3, top - 4, tip, mirror=True)
    elif kind == 'viking':
        _line(cv, 9, top + 3, 6, top - 1, color, 2, mirror=True)
        _put(cv, 5, top - 2, tip, mirror=True)
    elif kind == 'antlers':
        _line(cv, 12, top, 7, top - 6, color, 1, mirror=True)
        _line(cv, 10, top - 3, 11, top - 7, color, 1, mirror=True)
        _line(cv, 8, top - 5, 4, top - 6, color, 1, mirror=True)
    elif kind == 'big_antlers':
        _line(cv, 12, top, 4, top - 6, color, 2, mirror=True)
        _line(cv, 9, top - 3, 9, top - 8, color, 1, mirror=True)
        _line(cv, 6, top - 5, 3, top - 9, color, 1, mirror=True)
        _line(cv, 5, top - 5, 0, top - 4, color, 1, mirror=True)
    elif kind == 'unicorn':
        for i, y in enumerate(range(top - 7, top + 1)):
            cv.put(15, y, color if i % 2 else tip)
            if y > top - 4:
                cv.put(16, y, tip if i % 2 else color)


def _halo(cv, color='f5d76e', y=3):
    _ring(cv, 16, y, 5.5, 1.9, 1.0, C(color))


def _crown(cv, color=GOLD, top=6, gem='c23b2b'):
    color = C(color)
    cv.rect(11, top + 1, 20, top + 2, color)
    for x in (11, 13, 16, 18, 20):
        cv.put(x, top, color)
    cv.put(15, top + 1, C(gem))
    cv.put(16, top + 1, C(gem))


# --------------------------------------------------------------------------- Tiere (Kopf und Schultern)

_POINTY_EAR = ((9, 2), (9, 3), (10, 3), (9, 4), (10, 4), (11, 4), (9, 5), (10, 5), (11, 5), (12, 5),
               (9, 6), (10, 6), (11, 6), (12, 6), (13, 6), (9, 7), (10, 7), (11, 7), (12, 7))


def _beast_head(cv, fur, light, eyes, ears, snout, cy=13.0, glow=False, brow=False):
    fd = _shade(fur, 0.75)
    dy = int(round(cy - 13))
    if ears in ('pointy', 'tufted'):
        for x, y in _POINTY_EAR:
            _put(cv, x, y + dy, fur, mirror=True)
        for x, y in ((10, 5), (10, 6), (11, 6)):
            _put(cv, x, y + dy, _shade(fur, 0.55), mirror=True)
        if ears == 'tufted':
            _put(cv, 9, 1 + dy, DARK, mirror=True)
            _put(cv, 9, 2 + dy, DARK, mirror=True)
    elif ears == 'round':
        _ell(cv, 10, cy - 5.5, 2.5, 2.5, fur, fd, mirror=True)
        _ell(cv, 10, cy - 5.5, 1.2, 1.2, light, mirror=True)
    elif ears == 'long':
        _ell(cv, 11.5, cy - 7, 1.7, 4, fur, fd, mirror=True)
        _ell(cv, 11.5, cy - 7, 0.7, 2.6, _shade(fur, 0.6), mirror=True)
    elif ears == 'floppy':
        _ell(cv, 9, cy + 0.5, 2.2, 4, fd, mirror=True)
    elif ears == 'elephant':
        _ell(cv, 6.5, cy + 1.5, 5, 6.5, fd, _shade(fur, 0.62), mirror=True)
    elif ears == 'small':
        _ell(cv, 10.5, cy - 5, 1.5, 1.5, fur, fd, mirror=True)
    elif ears == 'bat':
        _poly(cv, [(9, cy - 3), (7, cy - 11), (13, cy - 5)], fur, mirror=True)
        _poly(cv, [(9.5, cy - 4), (8, cy - 9), (12, cy - 5)], _mix(fur, (230, 140, 150), 0.4), mirror=True)
    shapes = {'horse': (5.3, 7.8), 'ape': (6.6, 7), 'rat': (6, 5.6), 'short': (6.8, 6.1), 'bear': (7.3, 6.8),
              'pig': (7.3, 6.4), 'beak': (7.2, 6.8)}
    rx, ry = shapes.get(snout, (7, 6.5))
    hy = cy + (1 if snout == 'horse' else 0)
    _ell(cv, 16, hy, rx, ry, fur, fd)
    ey = int(cy - (2 if snout == 'horse' else 1))
    nose_pink = C('d98a9a')
    if snout == 'long':
        _ell(cv, 16, cy + 5.5, 3.3, 3, light, _shade(light, 0.85))
        cv.rect(15, int(cy) + 2, 16, int(cy) + 3, DARK)
        cv.rect(14, int(cy) + 7, 17, int(cy) + 7, _shade(fur, 0.45))
    elif snout == 'short':
        _ell(cv, 16, cy + 4, 3.3, 2.4, light)
        cv.put(15, int(cy) + 2, nose_pink)
        cv.put(16, int(cy) + 2, nose_pink)
        cv.put(15, int(cy) + 4, DARK)
        cv.put(16, int(cy) + 4, DARK)
        _line(cv, 12, cy + 4, 9, cy + 3, _mix(light, (255, 255, 255), 0.4), mirror=True)
        _line(cv, 12, cy + 5, 9, cy + 6, _mix(light, (255, 255, 255), 0.4), mirror=True)
    elif snout == 'pig':
        _ell(cv, 16, cy + 4, 3.4, 2.4, _mix(fur, nose_pink, 0.5))
        cv.put(15, int(cy) + 4, DARK)
        cv.put(17, int(cy) + 4, DARK)
    elif snout == 'horse':
        _ell(cv, 16, cy + 6.3, 4.3, 3, light, _shade(light, 0.85))
        cv.put(14, int(cy) + 6, DARK)
        cv.put(17, int(cy) + 6, DARK)
    elif snout == 'bear':
        _ell(cv, 16, cy + 4, 3.6, 2.8, light)
        cv.rect(15, int(cy) + 2, 16, int(cy) + 3, DARK)
        cv.rect(15, int(cy) + 5, 16, int(cy) + 5, _shade(fur, 0.45))
    elif snout == 'ape':
        _ell(cv, 16, cy + 1.5, 5, 5, light, _shade(light, 0.88))
        cv.rect(12, ey - 1, 19, ey - 1, _shade(fur, 0.6))
        cv.put(15, int(cy) + 2, DARK)
        cv.put(16, int(cy) + 2, DARK)
        cv.rect(14, int(cy) + 4, 17, int(cy) + 4, _shade(light, 0.6))
    elif snout == 'rat':
        _ell(cv, 16, cy + 4.5, 2.6, 3, light)
        cv.rect(15, int(cy) + 6, 16, int(cy) + 7, nose_pink)
        _line(cv, 13, cy + 5, 9, cy + 4, _mix(light, (255, 255, 255), 0.4), mirror=True)
    elif snout == 'beak':
        _ell(cv, 16, cy, 5.6, 5, light)
        _poly(cv, [(14.5, cy + 1), (17.5, cy + 1), (16.5, cy + 6)], C('d8c070'))
        cv.put(16, int(cy) + 5, DARK)
    if brow:
        cv.rect(11, ey - 1, 20, ey - 1, _shade(fur, 0.5))
    _eyes(cv, ey, eyes, glow=glow)


def beast(fur, light=None, eyes='f5c542', ears='pointy', snout='long', horns=None, horn='e6e0cf', tusks=None,
          trunk=False, mane=None, forelock=None, stripes=None, spots=None, fangs=False, body='fur', wings=None,
          wing_color=None, glow=False, brow=False, extra=None):
    cv = _Canvas()
    fur, horn = C(fur), C(horn)
    fd = _shade(fur, 0.75)
    light = C(light) if light else _mix(fur, (255, 255, 255), 0.45)
    if wings:
        _wings(cv, wings, C(wing_color) if wing_color else fd, empty=False)
    if mane:
        m = C(mane)
        _ell(cv, 16, 13.5, 10, 9.5, m, _shade(m, 0.8))
        for x, y in ((6, 6), (25, 6), (4, 13), (27, 13), (6, 21), (25, 21), (16, 3)):
            cv.put(x, y, _shade(m, 0.7))
    if body == 'fur':
        _torso(cv, fur, fd)
        _ell(cv, 16, 28, 5, 4, light, where=lambda x, y: y >= 24)
    elif body == 'barding':
        _torso(cv, METAL, _shade(METAL, 0.78))
        cv.rect(13, 24, 18, 31, C('7a2e2e'))
        cv.rect(13, 24, 18, 24, GOLD)
    elif isinstance(body, tuple):
        _outfit(cv, {'outfit': body[0], 'outfit_color': body[1]}, fur, random.Random(3), torn=len(body) > 2)
    if body != 'none':
        cv.rect(13, 19, 18, 24, fd)
    _beast_head(cv, fur, light, eyes, ears, snout, glow=glow, brow=brow)
    if forelock:
        _ell(cv, 16, 6.5, 2.4, 2.2, C(forelock))
    if horns:
        _horns(cv, horns, horn, top=7 if horns not in ('rhino',) else 7)
        if horns == 'rhino':
            _poly(cv, [(14.5, 16), (17.5, 16), (16, 10)], horn)
    if tusks == 'boar':
        for x in (13, 18):
            cv.put(x, 18, WHITE)
            cv.put(x, 17, WHITE)
            cv.put(x + (-1 if x < 16 else 1), 16, WHITE)
    elif tusks == 'long':
        _line(cv, 13, 19, 11, 24, C('f0e8d0'), 2, mirror=True)
        _line(cv, 11, 24, 12, 26, C('f0e8d0'), 1, mirror=True)
    if trunk:
        for y in range(16, 28):
            cv.rect(15, y, 16, y, fur if y % 3 else fd)
        cv.put(17, 27, fur)
        cv.put(17, 26, fd)
    if stripes:
        s = C(stripes)
        for x, y in ((15, 7), (15, 8), (17, 7), (17, 8), (16, 9), (10, 13), (11, 13), (10, 15), (21, 13), (20, 13),
                     (21, 15), (8, 27), (8, 28), (11, 29), (11, 30), (23, 27), (23, 28), (20, 29), (20, 30)):
            if cv.get(x, y) is not None:
                cv.put(x, y, s)
    if spots:
        s = C(spots)
        for x, y in ((11, 9), (20, 10), (10, 15), (21, 16), (9, 27), (13, 29), (22, 28), (18, 30), (24, 30),
                     (7, 30), (19, 9)):
            if cv.get(x, y) is not None:
                cv.put(x, y, s)
    if fangs:
        for x in (14, 17):
            for y in (19, 20, 21, 22):
                cv.put(x, y, WHITE)
    if extra:
        extra(cv)
    return cv


def _wolf_like(fur, eyes='f5c542', light=None, **kw):
    return beast(fur, light=light, eyes=eyes, ears='pointy', snout='long', **kw)


def _fire_mouth(cv):
    for (x, y), c in zip(((14, 21), (15, 22), (16, 22), (17, 21), (15, 23), (16, 24), (14, 23), (17, 23)),
                         ('ff7a1a', 'f5c542', 'f5c542', 'ff7a1a', 'ff7a1a', 'f5c542', 'c23b2b', 'c23b2b')):
        cv.put(x, y, C(c))


def _frost_mouth(cv):
    for x, y in ((14, 21), (15, 22), (16, 22), (17, 21), (15, 23), (16, 24)):
        cv.put(x, y, C('d8f0ff'))


def _sparkles(color):
    def paint(cv):
        for x, y in ((4, 6), (27, 9), (5, 20), (26, 22), (3, 13)):
            cv.put(x, y, C(color))
            cv.put(x + 1, y, _mix(C(color), (255, 255, 255), 0.5))
    return paint


# --------------------------------------------------------------------------- Vögel und Fledermäuse

def bird(color, belly=None, beak='hook', beak_color='e8b33c', eyes='f5c542', crest=None, owl=False, bald=None,
         comb=None, wing_color=None, tail=None, body=None, head=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    belly = C(belly) if belly else _mix(col, (255, 255, 255), 0.4)
    _wings(cv, 'feather', C(wing_color) if wing_color else dark, size=1.08, empty=False)
    if body:
        b = C(body)
        _torso(cv, b, _shade(b, 0.75))
        _ell(cv, 16, 28, 5, 4, _mix(b, (255, 255, 255), 0.35), where=lambda x, y: y >= 24)
    else:
        _ell(cv, 16, 25, 7.5, 7, col, dark)
        _ell(cv, 16, 27, 4.5, 5, belly)
    if tail:
        t = C(tail)
        _line(cv, 22, 29, 27, 27, t, 2)
        _line(cv, 27, 27, 29, 23, t, 2)
        cv.put(29, 22, _shade(t, 0.7))
    hcol = C(head) if head else col
    if bald:
        _ring(cv, 16, 18.5, 5.5, 2.2, 1.2, WHITE)
        hcol = C(bald)
    _ell(cv, 16, 12, 6, 6, hcol, _shade(hcol, 0.78))
    if owl:
        _ell(cv, 16, 12.5, 5, 4.5, belly)
        for x in (11, 21):
            cv.put(x, 6, col)
            cv.put(x - (1 if x < 16 else -1), 5, col)
        for cx in (13, 19):
            _ell(cv, cx, 11.5, 1.6, 1.6, C(eyes))
            cv.put(cx, 11, DARK)
        _poly(cv, [(15, 13), (17, 13), (16, 16)], C(beak_color))
        return cv
    _eyes(cv, 11, eyes, left=12, right=19)
    bc = C(beak_color)
    if beak == 'hook':
        _poly(cv, [(14.5, 13), (17.5, 13), (16.5, 18)], bc)
        cv.put(16, 17, _shade(bc, 0.6))
    elif beak == 'long':
        _poly(cv, [(15, 13), (17, 13), (16, 21)], bc)
    elif beak == 'short':
        _poly(cv, [(14.5, 13), (17.5, 13), (16, 16)], bc)
    elif beak == 'axe':
        _poly(cv, [(12.5, 12), (19.5, 12), (18, 20), (15, 21)], bc)
        cv.rect(13, 15, 18, 15, _shade(bc, 0.6))
    if crest:
        cc = C(crest)
        for x, y in ((15, 5), (16, 4), (17, 5), (16, 5), (14, 6), (18, 6), (16, 3)):
            cv.put(x, y, cc)
    if comb:
        cm = C(comb)
        for x, y in ((14, 5), (15, 4), (16, 5), (17, 4), (18, 5), (15, 5), (17, 5)):
            cv.put(x, y, cm)
        cv.rect(15, 17, 16, 19, cm)
    return cv


def bat(color, eyes='c23b2b', face=None):
    cv = _Canvas()
    col = C(color)
    _wings(cv, 'bat', _shade(col, 0.85), size=1.12, empty=False)
    _ell(cv, 16, 24, 5, 6, col, _shade(col, 0.75))
    _beast_head(cv, col, C(face) if face else _mix(col, (230, 170, 160), 0.3), eyes, 'bat', 'rat', cy=13)
    cv.put(14, 19, WHITE)
    cv.put(17, 19, WHITE)
    return cv


# --------------------------------------------------------------------------- Reptilien

def lizard(color, belly=None, eyes='f5c542', spikes=None, horns=None, frill=None, legs=4, crest=None, wide=8.0):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.75)
    belly = C(belly) if belly else _mix(col, (255, 230, 180), 0.4)
    if frill:
        _ell(cv, 16, 12, 13, 10, C(frill), _shade(C(frill), 0.8), where=lambda x, y: y <= 16)
    _torso(cv, col, dark)
    for i in range(min(legs, 8) // 2):
        _ell(cv, 4 + i * 2, 27 - i * 3, 2.5, 1.6, dark, mirror=True)
    _ell(cv, 16, 29, 5, 3.5, belly, where=lambda x, y: y >= 26)
    _ell(cv, 16, 14, wide, 5.6, col, dark)
    for cx in (9, 23):
        _ell(cv, cx, 11, 2.2, 2.2, col, dark)
    cv.put(9, 11, C(eyes))
    cv.put(22, 11, C(eyes))
    cv.put(10, 11, DARK)
    cv.put(23, 11, DARK)
    cv.put(14, 16, DARK)
    cv.put(17, 16, DARK)
    cv.rect(10, 18, 21, 18, _shade(col, 0.5))
    if spikes:
        s = C(spikes)
        for x, y in ((16, 7), (16, 6), (13, 8), (19, 8), (10, 9), (22, 9)):
            cv.put(x, y, s)
    if crest:
        for y in range(4, 9):
            cv.put(16, y, C(crest))
            cv.put(15, y + 1, C(crest))
    if horns:
        _horns(cv, horns, C('e6e0cf'), top=8)
    _speckle(cv, _shade(col, 0.85), 'scales' + str(color), 10, (8, 9, 24, 30), only=col)
    return cv


def croc(color, belly=None, eyes='f5c542', big=False):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _torso(cv, col, dark)
    for x in range(8, 24, 3):
        cv.put(x, 26, _shade(col, 0.6))
    _ell(cv, 16, 16, 7.5 if not big else 8.5, 8, col, dark)
    for cx in (11, 21):
        _ell(cv, cx, 9, 2.3, 2, col, dark)
    cv.put(11, 9, C(eyes))
    cv.put(20, 9, C(eyes))
    cv.rect(10, 19, 21, 19, _shade(col, 0.45))
    for x in range(10, 22, 2):
        cv.put(x, 20, WHITE)
        cv.put(x + 1, 18, WHITE)
    cv.put(14, 13, DARK)
    cv.put(17, 13, DARK)
    if big:
        for x, y in ((12, 6), (16, 5), (20, 6)):
            cv.put(x, y, dark)
    return cv


def snake(color, belly=None, eyes='f5c542', pattern=None, hood=False, wings=None, head=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    belly = C(belly) if belly else _mix(col, (255, 240, 190), 0.45)
    if wings:
        _wings(cv, 'feather', C(wings), size=0.95, empty=False)
    _ell(cv, 16, 27, 12, 4.5, col, dark)
    _ell(cv, 16, 23.5, 8.5, 3.5, _shade(col, 0.9), dark)
    cv.rect(14, 12, 18, 23, col)
    cv.rect(15, 14, 17, 23, belly)
    if pattern:
        p = C(pattern)
        for x, y in ((8, 27), (12, 28), (20, 28), (24, 27), (11, 23), (21, 23), (14, 17), (18, 20), (5, 26),
                     (27, 26)):
            if cv.get(x, y) is not None:
                cv.put(x, y, p)
    if hood:
        _ell(cv, 16, 13, 7.5, 6, _shade(col, 0.85), dark)
    if head is not None:
        head(cv)
        return cv
    _ell(cv, 16, 10, 5.3, 4.2, col, dark)
    cv.put(13, 9, C(eyes))
    cv.put(19, 9, C(eyes))
    cv.put(14, 12, DARK)
    cv.put(17, 12, DARK)
    red = C('d83a4a')
    cv.put(16, 14, red)
    cv.put(16, 15, red)
    cv.put(15, 16, red)
    cv.put(17, 16, red)
    return cv


def frog(color, belly=None, eyes='f5c542', spots=None, spikes=None, horns=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    belly = C(belly) if belly else _mix(col, (255, 245, 200), 0.5)
    for cx in (6, 26):
        _ell(cv, cx, 28, 3.5, 2.2, dark)
    _ell(cv, 16, 21, 11, 9, col, dark)
    _ell(cv, 16, 25, 6.5, 4.5, belly)
    for cx in (10.5, 21.5):
        _ell(cv, cx, 12.5, 3, 3, col, dark)
        _ell(cv, cx, 12.5, 1.6, 1.6, C(eyes))
        cv.put(int(cx), 12, DARK)
    cv.rect(8, 20, 23, 20, _shade(col, 0.45))
    if spots:
        _speckle(cv, C(spots), 'frog' + str(color), 9, (6, 14, 26, 28), only=col)
    if spikes:
        for x, y in ((8, 14), (24, 14), (6, 17), (26, 17), (16, 11), (13, 12), (19, 12)):
            cv.put(x, y, C(spikes))
    if horns:
        _horns(cv, horns, C('3a2a2e'), top=10)
    return cv


def trex(color, eyes='f5c542'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _torso(cv, col, dark)
    for cx in (9, 23):
        cv.rect(cx - 1, 24, cx, 26, dark)
    _ell(cv, 16, 11, 8.5, 7, col, dark)
    cv.rect(9, 15, 22, 21, _shade(col, 0.4))
    _ell(cv, 16, 21, 7, 3, col, dark, where=lambda x, y: y >= 20)
    for x in range(9, 23, 2):
        cv.put(x, 15, WHITE)
        cv.put(x + 1, 20, WHITE)
    _eyes(cv, 9, eyes, 11, 20)
    cv.rect(10, 7, 21, 7, dark)
    return cv


def triceratops(color, frill='b06f36'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    fr = C(frill)
    _ell(cv, 16, 13, 14, 11, fr, _shade(fr, 0.8), where=lambda x, y: y <= 20)
    for x in (4, 8, 12, 16, 20, 24, 28):
        cv.put(x, 3 if x in (12, 16, 20) else 5, _shade(fr, 0.6))
    _torso(cv, col, dark)
    _ell(cv, 16, 16, 7, 7.5, col, dark)
    horn = C('efe6cf')
    _line(cv, 12, 11, 10, 3, horn, 2)
    _line(cv, 19, 11, 21, 3, horn, 2)
    _poly(cv, [(15, 18), (17, 18), (16, 13)], horn)
    _poly(cv, [(14, 20), (18, 20), (16, 24)], _shade(col, 0.55))
    _eyes(cv, 14, 'f5c542', 12, 19)
    return cv


def plesiosaur(color, belly=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    water = C('3a6ea8')
    cv.rect(0, 27, 31, 31, _rgba(water, 160))
    _ell(cv, 16, 28, 10, 3.5, col, dark)
    for cx in (5, 27):
        _ell(cv, cx, 28, 4, 1.5, dark)
    cv.rect(14, 10, 18, 27, col)
    cv.rect(15, 12, 17, 27, C(belly) if belly else _mix(col, (255, 255, 255), 0.4))
    _ell(cv, 16, 8, 4.5, 3.5, col, dark)
    _eyes(cv, 7, 'f5c542', 13, 18)
    cv.rect(13, 10, 18, 10, _shade(col, 0.5))
    return cv


def turtle_dragon(shell='4a6a3a', skin='3f8a6a'):
    cv = _Canvas()
    sh, sk = C(shell), C(skin)
    _ell(cv, 16, 24, 15, 9, sh, _shade(sh, 0.8))
    for cx, cy in ((9, 22), (16, 20), (23, 22), (12, 27), (20, 27)):
        _ring(cv, cx, cy, 3, 2.2, 1, _shade(sh, 0.6))
    for x in range(2, 30, 3):
        cv.put(x, 17, _shade(sh, 0.6))
    _ell(cv, 16, 11, 6.5, 5.5, sk, _shade(sk, 0.75))
    _ell(cv, 16, 15, 4, 2.6, _shade(sk, 0.9))
    _horns(cv, 'small', C('e6e0cf'), top=7)
    for x in (9, 23):
        cv.put(x, 9, C('7ac0b0'))
        cv.put(x, 10, C('7ac0b0'))
    _eyes(cv, 10, 'f5c542', 12, 19)
    for x in range(13, 19, 2):
        cv.put(x, 17, WHITE)
    return cv


# --------------------------------------------------------------------------- Insekten und Spinnentiere

def spider(body, mark=None, eyes='ff5a4a', legs=None, hairy=False, extra=None):
    cv = _Canvas()
    b = C(body)
    shade = _shade(b, 0.75)
    lg = C(legs) if legs else _mix(b, (255, 255, 255), 0.12)
    for i in range(4):
        y0 = 15 + i * 3
        _line(cv, 11, y0, 6, y0 - 4 + i, lg, mirror=True)
        _line(cv, 6, y0 - 4 + i, 1, y0 + 3 + i, lg, mirror=True)
    _ell(cv, 16, 23, 8, 7, b, shade)
    _ell(cv, 16, 13, 5, 4.5, b, shade)
    if mark:
        m = C(mark)
        for x, y in ((15, 21), (16, 21), (15, 22), (16, 22), (14, 24), (17, 24), (15, 25), (16, 25), (15, 23),
                     (16, 23)):
            cv.put(x, y, m)
    for x, y in ((13, 12), (15, 11), (16, 11), (18, 12), (14, 13), (17, 13)):
        cv.put(x, y, C(eyes))
    cv.put(14, 17, BONE)
    cv.put(17, 17, BONE)
    if hairy:
        _speckle(cv, _mix(b, (255, 255, 255), 0.3), 'hair' + str(body), 14, (8, 16, 24, 30), only=b)
    if extra:
        extra(cv)
    return cv


def scorpion(color, eyes='c23b2b'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _line(cv, 16, 22, 16, 6, col, 2)
    _line(cv, 16, 6, 21, 3, col, 2)
    _poly(cv, [(21, 2), (25, 4), (21, 6)], C('e6e0cf'))
    for i in range(3):
        _line(cv, 11, 22 + i * 2, 4, 26 + i * 2, dark, mirror=True)
    _line(cv, 12, 18, 7, 13, col, 2, mirror=True)
    _ell(cv, 6, 11, 3, 2.4, col, dark, mirror=True)
    cv.put(6, 9, DARK)
    cv.put(25, 9, DARK)
    _ell(cv, 16, 23, 6.5, 6, col, dark)
    for y in (20, 23, 26):
        cv.rect(11, y, 21, y, dark)
    _eyes(cv, 18, eyes, 14, 17, pupil=False)
    return cv


def beetle(color, glow=None, horn=False, stripe=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    for i in range(3):
        _line(cv, 9, 18 + i * 4, 3, 16 + i * 6, dark, mirror=True)
    _ell(cv, 16, 21, 9, 9.5, col, dark)
    cv.rect(16, 13, 16, 30, _shade(col, 0.55))
    _ell(cv, 13, 18, 2, 3, _mix(col, (255, 255, 255), 0.35))
    _ell(cv, 16, 9.5, 5, 3.5, dark, _shade(col, 0.55))
    _line(cv, 14, 7, 11, 2, dark, mirror=True)
    if glow:
        g = C(glow)
        _ell(cv, 13, 9, 1.4, 1.2, g)
        _ell(cv, 19, 9, 1.4, 1.2, g)
        _ell(cv, 16, 27, 2.5, 1.8, g)
    else:
        _eyes(cv, 9, 'f5c542', 13, 18, pupil=False)
    if horn:
        _line(cv, 16, 7, 16, 1, dark, 2)
    if stripe:
        for y in (17, 21, 25):
            cv.rect(8, y, 24, y, C(stripe))
    return cv


def wasp(color='e8b33c', stripe='1f1a24'):
    cv = _Canvas()
    col, st = C(color), C(stripe)
    _wings(cv, 'insect', (220, 235, 255), size=1.1, empty=False)
    _ell(cv, 16, 25, 5.5, 6.5, col, _shade(col, 0.8))
    for y in (22, 25, 28):
        cv.rect(10, y, 22, y, st)
    cv.put(16, 31, st)
    _ell(cv, 16, 15, 4.5, 3.5, st)
    _ell(cv, 16, 9, 4.5, 3.8, col, _shade(col, 0.8))
    for cx in (13, 19):
        _ell(cv, cx, 8.5, 1.6, 2, C('2a2a2a'))
    _line(cv, 14, 5, 11, 1, st, mirror=True)
    cv.rect(15, 12, 16, 13, st)
    return cv


def centipede(color, legs=None, glow=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    lg = C(legs) if legs else dark
    for i, y in enumerate(range(12, 31, 3)):
        w = 5 - (i % 2)
        _ell(cv, 16 + (1 if i % 2 else -1), y, w, 2, col, dark)
        _line(cv, 16 - w - 1, y, 16 - w - 4, y + 1, lg, mirror=True)
    _ell(cv, 16, 8, 4.5, 3.5, dark, _shade(col, 0.55))
    _line(cv, 14, 6, 10, 1, lg, mirror=True)
    _line(cv, 13, 11, 11, 13, C('e6e0cf'), mirror=True)
    _eyes(cv, 7, 'c23b2b', 14, 17, pupil=False)
    if glow:
        for y in range(13, 31, 3):
            cv.put(16, y, C(glow))
    return cv


def ankheg(color='7a6a3a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    for i in range(3):
        _line(cv, 9, 22 + i * 3, 2, 18 + i * 5, dark, mirror=True)
    _ell(cv, 16, 24, 9, 7, col, dark)
    for y in (21, 24, 27):
        cv.rect(8, y, 24, y, dark)
    _ell(cv, 16, 12, 6, 5.5, col, dark)
    _line(cv, 12, 16, 9, 20, C('e6e0cf'), 2, mirror=True)
    _line(cv, 9, 20, 11, 21, C('e6e0cf'), 1, mirror=True)
    _line(cv, 13, 8, 8, 2, dark, mirror=True)
    _eyes(cv, 11, '2a2a2a', 12, 19, pupil=False)
    return cv


def stirge(color='a0302a'):
    cv = _Canvas()
    col = C(color)
    _wings(cv, 'bat', _shade(col, 0.8), size=0.9, empty=False)
    _ell(cv, 16, 21, 5, 5.5, col, _shade(col, 0.75))
    _ell(cv, 16, 12, 4, 3.5, col, _shade(col, 0.75))
    _line(cv, 16, 15, 16, 22, C('e6e0cf'))
    _eyes(cv, 11, 'f5c542', 14, 17, pupil=False)
    for i in range(3):
        _line(cv, 12, 24 + i, 9, 28 + i, _shade(col, 0.6), mirror=True)
    return cv


def chuul(color='7a6a3a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    _torso(cv, col, dark)
    for y in (26, 29):
        cv.rect(6, y, 25, y, dark)
    _line(cv, 9, 22, 5, 14, col, 2, mirror=True)
    _ell(cv, 5, 11, 3.5, 3.5, col, dark, mirror=True)
    cv.rect(4, 10, 6, 12, DARK)
    cv.rect(25, 10, 27, 12, DARK)
    _ell(cv, 16, 15, 6, 5.5, col, dark)
    tent = C('b88a9a')
    for x in (13, 15, 17, 19):
        _line(cv, x, 18, x + (1 if x > 16 else -1), 23, tent)
    _eyes(cv, 13, 'f5c542', 13, 18, pupil=False)
    return cv


def rust_monster(color='b06f36'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _torso(cv, col, dark)
    for y in range(25, 32, 2):
        cv.rect(6, y, 25, y, dark)
    _ell(cv, 16, 14, 6.5, 5.5, col, dark)
    for side in (-1, 1):
        _line(cv, 16 + side * 2, 9, 16 + side * 7, 1, C('d8b070'))
        for t in range(2, 8, 2):
            cv.put(16 + side * (2 + t * 5 // 8) + side, 9 - t, C('f0d090'))
    _eyes(cv, 13, '2a2a2a', 12, 19, pupil=False)
    cv.rect(14, 17, 17, 18, _shade(col, 0.5))
    return cv


# --------------------------------------------------------------------------- Meerestiere

def shark(color, belly=None, eyes='2a2a2a', stripes=None, big=False):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.75)
    belly = C(belly) if belly else _mix(col, (255, 255, 255), 0.6)
    _poly(cv, [(13, 5), (16, 0), (19, 7)], dark)
    _poly(cv, [(6, 22), (0, 27), (9, 26)], dark, mirror=True)
    _ell(cv, 16, 17, 10 if big else 9, 9, col, dark)
    _ell(cv, 16, 22, 7.5, 5, belly, where=lambda x, y: y >= 19)
    cv.rect(9, 21, 22, 23, _shade(col, 0.35))
    for x in range(9, 23):
        cv.put(x, 21 if x % 2 else 23, WHITE)
    _eyes(cv, 14, eyes, 9, 22, pupil=False)
    for x in (10, 21):
        for y in (17, 18, 19):
            cv.put(x + (-1 if x < 16 else 1) * (y - 17), y, dark)
    if stripes:
        for x in (12, 16, 20):
            cv.put(x, 10, C(stripes))
            cv.put(x, 11, C(stripes))
    return cv


def fish(color, belly=None, eyes='f5c542', teeth=True):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _poly(cv, [(3, 11), (8, 16), (3, 21)], dark, mirror=True)
    _ell(cv, 16, 16, 9, 8, col, dark)
    _ell(cv, 16, 19, 6, 4, C(belly) if belly else _mix(col, (255, 220, 200), 0.5), where=lambda x, y: y >= 17)
    _eyes(cv, 13, eyes, 11, 20)
    cv.rect(11, 19, 20, 21, DARK)
    if teeth:
        for x in range(11, 21, 2):
            cv.put(x, 19, WHITE)
            cv.put(x + 1, 21, WHITE)
    _poly(cv, [(14, 8), (16, 4), (18, 8)], dark)
    return cv


def orca():
    cv = shark('1f1d24', belly='f4f1ea', eyes='f4f1ea', big=True)
    for x, y in ((11, 12), (12, 12), (20, 12), (21, 12)):
        cv.put(x, y, WHITE)
    return cv


def octopus(color, eyes='f5c542', spots=None, big=False):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    for i, (x0, x1) in enumerate(((11, 2), (13, 8), (15, 14), (17, 18), (19, 24), (21, 29))):
        _line(cv, x0, 16, (x0 + x1) / 2 + (2 if i % 2 else -2), 24, col if i % 2 else dark, 2)
        _line(cv, (x0 + x1) / 2 + (2 if i % 2 else -2), 24, x1, 29, col if i % 2 else dark, 2)
        cv.put(x1 + (1 if x1 > 16 else -1), 28, _mix(col, (255, 255, 255), 0.3))
    _ell(cv, 16, 11 if not big else 12, 8 if not big else 10, 8 if not big else 9, col, dark)
    for cx in (12, 20):
        _ell(cv, cx, 14, 2, 1.6, C(eyes))
        cv.put(cx, 14, DARK)
    if spots:
        _speckle(cv, C(spots), 'oct' + str(color), 8, (8, 4, 24, 12), only=col)
    return cv


def crab(color, eyes='2a2a2a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    for i in range(3):
        _line(cv, 9, 23 + i * 2, 2, 26 + i * 3, dark, mirror=True)
    _line(cv, 10, 19, 6, 12, col, 2, mirror=True)
    _ell(cv, 5.5, 9, 3.6, 3.2, col, dark, mirror=True)
    cv.rect(4, 6, 6, 8, (0, 0, 0, 0))
    cv.rect(25, 6, 27, 8, (0, 0, 0, 0))
    _ell(cv, 16, 21, 9.5, 6.5, col, dark)
    for cx in (13, 19):
        _line(cv, cx, 15, cx, 12, col)
        cv.put(cx, 11, C(eyes))
    cv.rect(13, 22, 18, 22, _shade(col, 0.55))
    _recolor(cv, lambda p: None if len(p) > 3 and p[3] == 0 else p)
    return cv


def seahorse(color, belly=None):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _ell(cv, 15, 20, 5.5, 7, col, dark)
    _ell(cv, 14, 21, 3, 5, C(belly) if belly else _mix(col, (255, 255, 255), 0.4))
    for i, (x, y) in enumerate(((17, 27), (19, 28), (20, 30), (18, 31), (16, 30))):
        _ell(cv, x, y, 1.8, 1.4, col if i % 2 else dark)
    _ell(cv, 15, 9, 4.5, 4, col, dark)
    cv.rect(8, 9, 11, 10, col)
    cv.put(7, 9, dark)
    cv.put(14, 8, DARK)
    for y in (5, 7, 12, 15, 18):
        cv.put(19, y, dark)
        cv.put(20, y, col)
    return cv


# --------------------------------------------------------------------------- Schwärme

def _icon(kind, color):
    col = C(color)
    dark = _shade(col, 0.7)
    s = _Canvas()
    if kind == 'bat':
        _poly(s, [(15, 15), (4, 9), (8, 18)], col, mirror=True)
        _ell(s, 16, 15, 3, 4, dark)
        s.put(15, 13, C('c23b2b'))
        s.put(16, 13, C('c23b2b'))
    elif kind == 'beetle':
        _ell(s, 16, 16, 6, 7, col, dark)
        s.rect(16, 9, 16, 23, _shade(col, 0.5))
        _ell(s, 16, 8, 3, 2, dark)
    elif kind == 'centipede':
        for i, y in enumerate(range(6, 27, 4)):
            _ell(s, 16 + (2 if i % 2 else -2), y, 3, 2, col, dark)
            _line(s, 11, y, 8, y + 2, dark, mirror=True)
    elif kind == 'insect':
        _ell(s, 16, 16, 4, 5, col, dark)
        _ell(s, 11, 12, 4, 3, (220, 235, 255, 170), mirror=True)
    elif kind == 'snake':
        for i, x in enumerate(range(6, 26, 2)):
            _ell(s, x, 16 + (3 if (i // 2) % 2 else -3), 2.2, 2.2, col)
        _ell(s, 26, 14, 3, 2.5, dark)
    elif kind == 'quipper':
        _poly(s, [(4, 10), (10, 16), (4, 22)], dark)
        _ell(s, 17, 16, 8, 6, col, dark)
        s.rect(20, 17, 25, 18, WHITE)
        s.put(20, 14, DARK)
    elif kind == 'rat':
        _ell(s, 15, 17, 8, 5, col, dark)
        _ell(s, 23, 14, 4, 3.5, col, dark)
        s.put(24, 13, C('c23b2b'))
        _line(s, 7, 18, 2, 22, C('d98a9a'))
        _ell(s, 21, 10, 1.6, 1.6, dark)
    elif kind == 'raven':
        _poly(s, [(16, 14), (3, 8), (7, 19)], col, mirror=True)
        _ell(s, 16, 16, 4, 5, col, dark)
        _poly(s, [(15, 18), (17, 18), (16, 22)], C('3a3a44'))
        s.put(14, 15, C('f5c542'))
    elif kind == 'spider':
        for i in range(4):
            _line(s, 12, 13 + i * 3, 4, 10 + i * 5, dark, mirror=True)
        _ell(s, 16, 18, 5, 5, col, dark)
        _ell(s, 16, 11, 3, 3, col)
        s.put(15, 10, C('ff5a4a'))
        s.put(17, 10, C('ff5a4a'))
    elif kind == 'wasp':
        _ell(s, 11, 11, 4, 3, (220, 235, 255, 170), mirror=True)
        _ell(s, 16, 18, 4, 6, col)
        for y in (15, 18, 21):
            s.rect(12, y, 20, y, C('1f1a24'))
        _ell(s, 16, 10, 3, 2.5, C('1f1a24'))
    s.outline()
    return s


def swarm(kind, color, count=6):
    cv = _Canvas()
    spots = ((0, 0), (15, -1), (7, 8), (19, 10), (-1, 17), (12, 17), (21, 20))[:count + 1]
    icon = _icon(kind, color)
    for i, (x, y) in enumerate(spots):
        _paste(cv, icon, 0.44 if i % 3 else 0.38, x, y, empty=True)
    cv.no_outline = True
    return cv


# --------------------------------------------------------------------------- Schleime und Formlose

def ooze(color, kind='puddle', eyes=None, inside=None, alpha=255):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    light = _mix(col, (255, 255, 255), 0.45)
    if kind == 'puddle':
        _ell(cv, 16, 24, 14, 7, col, dark)
        _ell(cv, 16, 18, 9, 7, col, dark)
        _ell(cv, 11, 15, 2.5, 1.5, light)
        for x, y in ((5, 31), (27, 31), (9, 30), (23, 30)):
            cv.put(x, y, dark)
    elif kind == 'cube':
        cv.rect(4, 6, 27, 31, _rgba(col, 150))
        cv.rect(4, 6, 27, 7, _rgba(light, 200))
        cv.rect(4, 6, 5, 31, _rgba(light, 180))
        for x, y, c in ((10, 14, BONE), (11, 15, BONE), (12, 16, BONE), (20, 22, METAL), (21, 22, METAL),
                        (21, 23, METAL), (14, 26, GOLD), (15, 26, GOLD), (17, 12, BONE), (18, 11, BONE)):
            cv.put(x, y, c)
        cv.outline_color = _rgba(_shade(col, 0.5), 220)
    elif kind == 'jelly':
        _ell(cv, 16, 22, 13, 9, _rgba(col, 210), _rgba(dark, 210))
        _ell(cv, 16, 15, 7, 6, _rgba(col, 210), _rgba(dark, 210))
        for x, y in ((11, 18), (19, 20), (14, 24), (22, 25)):
            _ell(cv, x, y, 1.5, 1.5, _rgba(light, 230))
    elif kind == 'mouther':
        _ell(cv, 16, 22, 14, 9, col, dark)
        _ell(cv, 16, 14, 9, 7, col, dark)
        rnd = random.Random(7)
        for _ in range(9):
            x, y = rnd.randint(7, 24), rnd.randint(10, 28)
            _ell(cv, x, y, 1.6, 1.4, WHITE)
            cv.put(x, y, C('2a8a4a'))
        for x, y in ((10, 24), (20, 16), (15, 28)):
            cv.rect(x, y, x + 3, y, C('5a1a2a'))
            cv.put(x + 1, y - 1, WHITE)
    elif kind == 'lemure':
        _ell(cv, 16, 27, 12, 5, col, dark)
        _ell(cv, 16, 19, 7.5, 9, col, dark)
        _ell(cv, 16, 12, 5.5, 5, col, dark)
        cv.rect(12, 12, 13, 13, DARK)
        cv.rect(18, 12, 19, 13, DARK)
        cv.rect(14, 16, 17, 17, _shade(col, 0.45))
        for x, y in ((8, 28), (24, 27), (11, 31), (21, 31)):
            cv.put(x, y, light)
    elif kind == 'mist':
        for cx, cy, r in ((10, 22, 7), (20, 20, 8), (15, 13, 7), (22, 27, 6), (8, 28, 5)):
            _ell(cv, cx, cy, r, r * 0.8, _rgba(col, alpha), empty=True)
        cv.outline_color = _rgba(_shade(col, 0.5), 140)
    elif kind == 'otyugh':
        _ell(cv, 16, 24, 12, 8, col, dark)
        for side in (-1, 1):
            _line(cv, 16 + side * 8, 18, 16 + side * 13, 6, col, 2)
            _ell(cv, 16 + side * 13, 5, 2.2, 2, dark)
        _line(cv, 16, 16, 16, 5, col, 2)
        _ell(cv, 16, 4, 2.2, 2, dark)
        for x in (14, 18):
            cv.put(x, 6, C('f5c542'))
        cv.rect(9, 23, 22, 27, C('3a1a1a'))
        for x in range(9, 23, 2):
            cv.put(x, 23, WHITE)
            cv.put(x + 1, 27, WHITE)
    if eyes:
        _eyes(cv, 16, eyes, 12, 19, pupil=False, glow=True)
    if alpha < 255 and kind != 'mist':
        _alpha(cv, alpha)
    return cv


# --------------------------------------------------------------------------- Elementare

def flame(colors=('c23b2b', 'ff7a1a', 'f5c542', 'fff1a8'), eyes='1f1a24', face=True, alpha=255):
    cv = _Canvas()
    rnd = random.Random(11)
    shapes = ((16, 2, 10.5), (16, 7, 8.5), (16, 12, 6.5), (16, 17, 4.5))
    for (cx, top, half), color in zip(shapes, colors):
        pts = [(cx - half, 31), (cx - half * 0.9, 22)]
        for i in range(5):
            x = cx - half + (i + 0.5) * half * 2 / 5
            pts.append((x, top + rnd.randint(0, 6) + abs(x - cx) * 0.6))
        pts += [(cx + half * 0.9, 22), (cx + half, 31)]
        _poly(cv, pts, _rgba(color, alpha))
    if face:
        cv.rect(12, 16, 13, 17, C(eyes))
        cv.rect(18, 16, 19, 17, C(eyes))
        cv.rect(14, 21, 17, 22, C(eyes))
    return cv


def water_elemental(color='3a7ec8'):
    cv = _Canvas()
    col = C(color)
    light = _mix(col, (255, 255, 255), 0.5)
    _ell(cv, 16, 26, 14, 6, _rgba(col, 220))
    _ell(cv, 16, 16, 8, 12, _rgba(col, 220), _rgba(_shade(col, 0.8), 220))
    _ell(cv, 16, 7, 6, 5, _rgba(col, 220))
    for x, y in ((9, 6), (10, 5), (11, 5), (21, 7), (22, 6), (6, 22), (25, 21), (12, 13), (19, 18)):
        cv.put(x, y, light)
    cv.rect(12, 10, 13, 11, WHITE)
    cv.rect(18, 10, 19, 11, WHITE)
    cv.rect(14, 15, 17, 15, light)
    return cv


def air_elemental(color='c8d8e8'):
    cv = _Canvas()
    col = C(color)
    for i, y in enumerate(range(2, 31, 3)):
        half = 13 - i * 1.1
        shift = (i % 3 - 1) * 1.5
        _ring(cv, 16 + shift, y + 1, half, 1.8, 1.0, _rgba(col if i % 2 else _shade(col, 0.82), 200))
    cv.rect(12, 7, 13, 8, C('3a5a8a'))
    cv.rect(18, 7, 19, 8, C('3a5a8a'))
    cv.outline_color = _rgba(_shade(col, 0.5), 150)
    return cv


def earth_elemental(color='8a6a4a', crystal='7ac0d0'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    _ell(cv, 16, 26, 13, 7, col, dark)
    for cx in (5, 27):
        _ell(cv, cx, 20, 4, 5, col, dark)
    _ell(cv, 16, 13, 8, 8, col, dark)
    for x, y in ((9, 9), (22, 11), (12, 25), (20, 27), (16, 20)):
        cv.rect(x, y, x + 1, y, dark)
    for x, y in ((10, 4), (11, 3), (21, 5), (22, 4), (25, 16), (6, 17)):
        cv.put(x, y, C(crystal))
    cv.rect(12, 12, 13, 13, C('f5c542'))
    cv.rect(18, 12, 19, 13, C('f5c542'))
    cv.rect(13, 17, 18, 17, DARK)
    return cv


def xorn(color='8a7a6a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.7)
    for cx in (4, 28):
        _line(cv, cx, 20, cx, 26, col, 2)
        _ell(cv, cx, 28, 2.5, 2, dark)
    _ell(cv, 16, 19, 11, 12, col, dark)
    _ell(cv, 16, 9, 6, 3, C('3a1a1a'))
    for x in range(11, 22, 2):
        cv.put(x, 8, WHITE)
        cv.put(x + 1, 10, WHITE)
    for cx in (9, 16, 23):
        _ell(cv, cx, 16, 1.6, 1.6, C('f5c542'))
        cv.put(cx, 16, DARK)
    _speckle(cv, dark, 'xorn', 14, (7, 12, 25, 30), only=col)
    return cv


def magmin():
    cv = _Canvas()
    rock, glow = C('3a2a2a'), C('ff7a1a')
    _ell(cv, 16, 23, 8, 8, rock, _shade(rock, 0.8))
    _ell(cv, 16, 12, 6, 6, rock, _shade(rock, 0.8))
    for x, y in ((12, 20), (13, 21), (14, 22), (19, 24), (20, 25), (16, 28), (11, 26), (21, 19)):
        cv.put(x, y, glow)
    fire = flame(face=False)
    _paste(cv, _scaled(fire, 0.55), 1.0, 0, -14, empty=True)
    cv.rect(13, 11, 14, 12, C('f5c542'))
    cv.rect(18, 11, 19, 12, C('f5c542'))
    return cv


# --------------------------------------------------------------------------- Geister

def spirit(color='a8c8f0', alpha=150, hood=False, eyes='f4f1ea', face=True, claws=False):
    cv = _Canvas()
    col = C(color)
    body = _rgba(col, alpha)
    pts = [(6, 31), (5, 20), (8, 10), (16, 4), (24, 10), (27, 20), (26, 31), (23, 27), (20, 31), (16, 27),
           (12, 31), (9, 27)]
    _poly(cv, pts, body)
    if hood:
        _poly(cv, [(8, 15), (10, 6), (16, 2), (22, 6), (24, 15), (21, 18), (16, 9), (11, 18)],
              _rgba(_shade(col, 0.6), min(255, alpha + 60)))
        _ell(cv, 16, 14, 4.5, 5, _rgba((10, 8, 14), 230))
    if face:
        e = C(eyes)
        _eyes(cv, 13, e, 13, 18, pupil=False, glow=True)
        if not hood:
            cv.rect(14, 17, 17, 18, _rgba(_shade(col, 0.35), 220))
    if claws:
        for x in (4, 27):
            for y in (19, 20, 21):
                cv.put(x + (1 if x < 16 else -1) * (y - 19), y, _rgba(BONE, 220))
    cv.outline_color = _rgba(_shade(col, 0.4), min(255, alpha + 50))
    return cv


def wisp(color='9ad8ff'):
    cv = _Canvas()
    col = C(color)
    for r, a in ((9, 60), (7, 110), (5, 190), (3, 255)):
        _ell(cv, 16, 15, r, r, _rgba(_mix(col, (255, 255, 255), 0.6 if r == 3 else 0), a))
    cv.outline_color = _rgba(col, 60)
    return cv


# --------------------------------------------------------------------------- Konstrukte

def golem(body, dark=None, eyes='f5c542', marks=None, plates=False, stitches=False, rune=None, head='block'):
    cv = _Canvas()
    b = C(body)
    d = C(dark) if dark else _shade(b, 0.72)
    cv.rect(3, 22, 28, 31, b)
    cv.rect(3, 22, 7, 31, d)
    cv.rect(24, 22, 28, 31, d)
    cv.rect(9, 20, 22, 23, d)
    if head == 'block':
        cv.rect(10, 6, 21, 19, b)
        cv.rect(19, 6, 21, 19, d)
        cv.rect(10, 6, 21, 7, _mix(b, (255, 255, 255), 0.2))
    else:
        _ell(cv, 16, 12, 6.5, 7, b, d)
    cv.rect(12, 11, 14, 12, C(eyes))
    cv.rect(17, 11, 19, 12, C(eyes))
    cv.rect(13, 16, 18, 16, _shade(b, 0.45))
    if plates:
        for y in (24, 27, 30):
            cv.rect(8, y, 23, y, _shade(b, 0.6))
        for x, y in ((8, 23), (23, 23), (11, 8), (20, 8)):
            cv.put(x, y, _mix(b, (255, 255, 255), 0.5))
    if marks:
        m = C(marks)
        for x, y in ((12, 26), (13, 27), (14, 26), (18, 28), (19, 27), (11, 14), (20, 9)):
            cv.put(x, y, m)
    if stitches:
        s = C('3a1a1a')
        for x in range(10, 22):
            cv.put(x, 9, s if x % 2 else _shade(b, 0.8))
        for y in range(22, 31):
            cv.put(16, y, s if y % 2 else _shade(b, 0.8))
        cv.rect(8, 18, 9, 19, METAL)
        cv.rect(22, 18, 23, 19, METAL)
    if rune:
        r = C(rune)
        for x, y in ((15, 25), (16, 25), (14, 26), (17, 26), (15, 27), (16, 27)):
            cv.put(x, y, r)
    return cv


def animated_armor(color='8a92a0'):
    cv = _Canvas()
    m = C(color)
    _torso(cv, m, _shade(m, 0.75))
    for y in (26, 29):
        cv.rect(6, y, 25, y, _shade(m, 0.6))
    _ell(cv, 16, 13, 6.5, 7.5, m, _shade(m, 0.75))
    cv.rect(10, 12, 21, 14, C('0e0c12'))
    cv.rect(15, 15, 16, 19, _shade(m, 0.6))
    _ell(cv, 16, 5.5, 2, 1.5, C('7a2e2e'))
    cv.put(13, 13, C('3a5a9a'))
    cv.put(18, 13, C('3a5a9a'))
    return cv


def flying_sword():
    cv = _Canvas()
    blade, edge = METAL, _mix(METAL, (255, 255, 255), 0.5)
    _line(cv, 22, 3, 9, 22, blade, 3)
    _line(cv, 23, 3, 10, 22, edge)
    _line(cv, 5, 19, 13, 27, GOLD, 2)
    _line(cv, 8, 24, 5, 28, C('6b4226'), 2)
    cv.put(4, 29, GOLD)
    for x, y in ((26, 6), (24, 12), (18, 4), (12, 11)):
        cv.put(x, y, _rgba((180, 220, 255), 160))
    return cv


def rug(color='8a2e3a'):
    cv = _Canvas()
    col = C(color)
    for y in range(6, 28):
        shift = int(round(1.5 * ((y // 4) % 2)))
        cv.rect(4 + shift, y, 27 + shift, y, col if y % 6 else _shade(col, 0.8))
    for x in range(5, 29, 2):
        cv.put(x, 4, GOLD)
        cv.put(x, 5, GOLD)
        cv.put(x, 28, GOLD)
        cv.put(x, 29, GOLD)
    _ring(cv, 16, 17, 6, 5, 1, GOLD)
    cv.rect(15, 16, 17, 18, C('2e4a7a'))
    return cv


def shield_guardian():
    cv = golem('8a7a5a', dark='5a4a3a', eyes='7ad0ff', plates=True, rune='7ad0ff')
    cv.rect(13, 3, 18, 5, C('5a4a3a'))
    return cv


# --------------------------------------------------------------------------- Pflanzen

def tree(bark='6b4a2e', leaves='3f7a3a', face=True, beard=None, eyes='f5c542', small=False):
    cv = _Canvas()
    b, lv = C(bark), C(leaves)
    if small:
        for cx, cy, r in ((10, 18, 7), (22, 18, 7), (16, 12, 8), (16, 22, 9)):
            _ell(cv, cx, cy, r, r * 0.9, lv, _shade(lv, 0.78))
        _speckle(cv, _mix(lv, (255, 255, 255), 0.25), 'shrub', 10, only=lv)
        if face:
            cv.put(13, 16, C(eyes))
            cv.put(19, 16, C(eyes))
        return cv
    for cx, cy, r in ((8, 10, 7), (24, 10, 7), (16, 6, 8), (16, 13, 7)):
        _ell(cv, cx, cy, r, r * 0.85, lv, _shade(lv, 0.78))
    cv.rect(10, 12, 21, 31, b)
    cv.rect(19, 12, 21, 31, _shade(b, 0.75))
    _line(cv, 10, 20, 3, 14, b, 2)
    _line(cv, 21, 20, 28, 14, b, 2)
    for y in range(14, 31, 3):
        cv.put(12 + (y % 5), y, _shade(b, 0.6))
    if face:
        cv.rect(12, 17, 13, 18, C(eyes))
        cv.rect(18, 17, 19, 18, C(eyes))
        cv.rect(13, 22, 18, 23, _shade(b, 0.4))
    if beard:
        for x in range(12, 20):
            for y in range(24, 28 + (x % 3)):
                cv.put(x, y, C(beard))
    _speckle(cv, _mix(lv, (255, 255, 255), 0.25), 'tree' + str(leaves), 12, (0, 0, 31, 16), only=lv)
    return cv


def mound(color='3a5a2e'):
    cv = _Canvas()
    col = C(color)
    _ell(cv, 16, 22, 14, 10, col, _shade(col, 0.75))
    _ell(cv, 16, 13, 9, 8, col, _shade(col, 0.75))
    for i in range(14):
        x = 4 + i * 2
        _line(cv, x, 12 + (i % 4) * 3, x + (1 if i % 2 else -1), 30, _shade(col, 0.6 if i % 2 else 1.25))
    cv.rect(12, 13, 13, 14, C('d8f070'))
    cv.rect(18, 13, 19, 14, C('d8f070'))
    return cv


def mushroom(cap, stalk='e6dcc8', spots=None, tendrils=None, mouth=False):
    cv = _Canvas()
    c, s = C(cap), C(stalk)
    cv.rect(12, 16, 19, 31, s)
    cv.rect(17, 16, 19, 31, _shade(s, 0.8))
    _ell(cv, 16, 12, 13, 9, c, _shade(c, 0.78), where=lambda x, y: y <= 16)
    cv.rect(4, 16, 27, 16, _shade(c, 0.6))
    if spots:
        for x, y in ((9, 9), (16, 6), (22, 10), (12, 13), (20, 14)):
            _ell(cv, x, y, 1.5, 1.2, C(spots))
    if tendrils:
        t = C(tendrils)
        for x0 in (11, 20):
            _line(cv, x0, 22, x0 + (-6 if x0 < 16 else 6), 28, t)
            _line(cv, x0 + (-6 if x0 < 16 else 6), 28, x0 + (-8 if x0 < 16 else 8), 24, t)
    if mouth:
        _ell(cv, 16, 23, 2.5, 3, C('3a1a2a'))
    return cv


# --------------------------------------------------------------------------- Drachen

DRAGON_COLORS = {
    'black': ('34343e', '9ad04a'), 'blue': ('3b6fc2', 'f5c542'), 'green': ('3f9a4a', 'f5c542'),
    'red': ('c23b2b', 'f5c542'), 'white': ('dde4ee', '5a9ae8'), 'brass': ('c9a227', 'c23b2b'),
    'bronze': ('9c7a3c', '3fae6b'), 'copper': ('b06f36', '7ad0ff'), 'gold': ('e8c040', 'c23b2b'),
    'silver': ('b7b9c2', '3b6fc2'), 'pseudo': ('a8582e', 'f5c542'), 'wyvern': ('6a6a3a', 'c23b2b'),
}
AGES = {'wyrmling': 0, 'young': 1, 'adult': 2, 'ancient': 3}


def dragon(color, age='adult', tail=False):
    base, eye = DRAGON_COLORS[color]
    level = AGES[age]
    skin = C(base)
    if level == 3:
        skin = _shade(skin, 0.82)
    dark = _shade(skin, 0.72)
    belly = _mix(skin, (255, 235, 190), 0.45)
    horn = _mix(_shade(skin, 0.55), BONE, 0.55)
    cv = _Canvas()
    _wings(cv, 'bat', _shade(skin, 0.8), size=(0.75, 0.9, 1.05, 1.15)[level], empty=False)
    if tail:
        _line(cv, 24, 30, 29, 22, skin, 2)
        _line(cv, 29, 22, 26, 15, skin, 2)
        _poly(cv, [(25, 16), (29, 12), (27, 18)], C('e6e0cf'))
    _torso(cv, skin, dark)
    for y in range(25, 32):
        cv.rect(12, y, 19, y, belly if y % 2 else _shade(belly, 0.86))
    rx, ry = (6.4, 5.8) if level == 0 else (7.2, 6.2)
    hy = 12.5
    # Hörner und Kämme hinter dem Kopf
    if color == 'red':
        _line(cv, 11, 8, 6, 2 - level, horn, 2, mirror=True)
        _line(cv, 10, 10, 6, 8, horn, 1, mirror=True)
    elif color == 'black':
        _line(cv, 11, 7, 8, 2, horn, 2, mirror=True)
        _line(cv, 8, 2, 7, 5 + (level > 1), horn, 2, mirror=True)
    elif color == 'blue':
        for i in range(2 + level):
            _poly(cv, [(10, 7 + i * 2), (4 - i, 6 + i * 3), (10, 10 + i * 2)], _shade(skin, 0.85 - i * 0.05),
                  mirror=True)
    elif color == 'green':
        for i in range(2 + level):
            _poly(cv, [(15, 7 - i * 2), (16, 1 + i * 2 - level), (17, 7 - i * 2)], horn)
        _poly(cv, [(10, 8), (4, 9), (9, 13)], _shade(skin, 0.85), mirror=True)
    elif color == 'white':
        for i, (x, y) in enumerate(((10, 3), (13, 1), (8, 6), (6, 9))[:2 + level]):
            _poly(cv, [(13, 9), (x, y), (15, 8)], horn, mirror=True)
    elif color == 'brass':
        _ell(cv, 16, 7, 9 + level, 2.6 + level * 0.4, _shade(skin, 0.9), dark)
    elif color == 'bronze':
        for i in range(2 + level):
            _poly(cv, [(10, 9 + i), (3 - i // 2, 6 + i * 3), (10, 12 + i)], _mix(skin, C('3fae6b'), 0.25),
                  mirror=True)
        _line(cv, 12, 8, 10, 4, horn, 1, mirror=True)
    elif color == 'copper':
        for i in range(3 + level):
            _put(cv, 11 - i, 8 - i, horn if i % 2 else _shade(horn, 0.7), mirror=True)
            _put(cv, 10 - i, 8 - i, horn if i % 2 else _shade(horn, 0.7), mirror=True)
    elif color == 'gold':
        _line(cv, 12, 8, 10, 3, horn, 1, mirror=True)
        _poly(cv, [(10, 9), (5, 12 + level), (10, 14)], _shade(skin, 0.85), mirror=True)
    elif color == 'silver':
        _ell(cv, 16, 8, 8 + level, 6 + level * 0.5, _shade(skin, 0.88), dark, where=lambda x, y: y <= 9)
        for x in range(9 - level, 24 + level, 2):
            if cv.get(x, 6) is not None:
                cv.put(x, 6, _shade(skin, 0.7))
    elif color in ('pseudo', 'wyvern'):
        _line(cv, 12, 8, 10, 4, horn, 1, mirror=True)
    _ell(cv, 16, hy, rx, ry, skin, dark)
    _ell(cv, 16, 17, 4.6 if level else 3.8, 3.2 if level else 2.6, _shade(skin, 0.92), dark)
    cv.put(14, 16, DARK)
    cv.put(17, 16, DARK)
    for x in range(13, 19, 2):
        cv.put(x, 19, WHITE)
    ec = C(eye)
    if level == 0:
        for x in (11, 12, 19, 20):
            cv.put(x, 11, ec)
            cv.put(x, 12, ec)
        cv.put(12, 12, DARK)
        cv.put(19, 12, DARK)
    else:
        _eyes(cv, 11, ec, 11, 20, pupil=level < 3, glow=level == 3)
        cv.rect(10, 9, 13, 9, _shade(skin, 0.5))
        cv.rect(18, 9, 21, 9, _shade(skin, 0.5))
    if color == 'blue':
        _poly(cv, [(14.5, 15), (17.5, 15), (16, 9 - level)], horn)
    if color == 'gold':
        _line(cv, 13, 18, 11, 23 + level, C('f5e08a'), 1, mirror=True)
    if color == 'black':
        _line(cv, 12, 17, 11, 20, horn, 1, mirror=True)
    if level >= 2:
        for x, y in ((9, 15), (22, 15), (10, 16), (21, 16)):
            cv.put(x, y, horn)
    if level == 3:
        for x, y in ((13, 8), (12, 9), (19, 14), (20, 15)):
            cv.put(x, y, _shade(skin, 0.55))
        _speckle(cv, _shade(skin, 0.68), 'ancient' + color, 10, (6, 22, 26, 31), only=skin)
    return cv


# --------------------------------------------------------------------------- Humanoide mit Zusätzen

def _overlay(cv, item):
    name, *args = item if isinstance(item, tuple) else (item,)
    if name == 'wings':
        kind, color = args[0], args[1]
        size = args[2] if len(args) > 2 else 1.0
        _under(cv, lambda t: _wings(t, kind, C(color), size, empty=False))
    elif name == 'horns':
        _horns(cv, args[0], C(args[1]) if len(args) > 1 else C('3a2a2e'), top=args[2] if len(args) > 2 else 6)
    elif name == 'halo':
        _halo(cv, *args)
    elif name == 'crown':
        _crown(cv, *(C(a) if i == 0 else a for i, a in enumerate(args)))
    elif name == 'glow':
        _eyes(cv, args[1] if len(args) > 1 else 14, args[0], glow=True)
    elif name == 'no_eyes':
        skin = cv.get(15, 12)
        for x in range(11, 21):
            cv.put(x, 14, skin)
            cv.put(x, 12, skin)
    elif name == 'fangs':
        cv.put(14, 19, WHITE)
        cv.put(17, 19, WHITE)
    elif name == 'tusks':
        for x in (13, 18):
            cv.put(x, 18, WHITE)
            cv.put(x, 17, WHITE)
    elif name == 'snake_hair':
        green, dark = C(args[0] if args else '5a9a3a'), _shade(C(args[0] if args else '5a9a3a'), 0.7)
        for x0, y0, x1, y1 in ((10, 9, 5, 4), (13, 7, 11, 1), (16, 6, 16, 0), (19, 7, 21, 1), (22, 9, 27, 4),
                               (9, 13, 4, 12), (23, 13, 28, 12)):
            _line(cv, x0, y0, x1, y1, green, 2)
            cv.put(x1, y1, dark)
            cv.put(x1 + 1, y1, C('c23b2b'))
    elif name == 'flame_hair':
        fire = flame(face=False)
        _paste(cv, _scaled(fire, 0.55), 1.0, 0, -19, empty=True)
        if len(args) and args[0] == 'beard':
            for (x, y), c in zip(((12, 19), (13, 20), (14, 21), (15, 22), (16, 22), (17, 21), (18, 20), (19, 19),
                                  (13, 19), (14, 20), (15, 21), (16, 21), (17, 20), (18, 19), (15, 23), (16, 20)),
                                 ('c23b2b', 'ff7a1a', 'ff7a1a', 'f5c542', 'f5c542', 'ff7a1a', 'ff7a1a', 'c23b2b',
                                  'ff7a1a', 'f5c542', 'fff1a8', 'fff1a8', 'f5c542', 'ff7a1a', 'ff7a1a', 'f5c542')):
                cv.put(x, y, C(c))
    elif name == 'fins':
        fin = C(args[0] if args else '3fae6b')
        _poly(cv, [(9, 10), (4, 9), (6, 13), (9, 16)], fin, mirror=True)
    elif name == 'tail_snake':
        col = C(args[0])
        for y in range(25, 32):
            for x in range(SIZE):
                cv.px[y][x] = None
        _ell(cv, 16, 29, 13, 3.5, col, _shade(col, 0.75))
        _ell(cv, 16, 25.5, 7, 2.5, _shade(col, 0.9), _shade(col, 0.7))
        cv.rect(13, 22, 18, 25, col)
    elif name == 'spider_legs':
        lg = C(args[0])
        _under(cv, lambda t: [(_line(t, 9, 25 + i * 2, 3, 20 + i * 3, lg, mirror=True),
                               _line(t, 3, 20 + i * 3, 0, 27 + i * 2, lg, mirror=True)) for i in range(3)])
    elif name == 'beard_tentacles':
        t = C(args[0])
        for x in (14, 16, 18):
            _line(cv, x, 19, x + (1 if x > 16 else -1 if x < 16 else 0), 24, t)
    elif name == 'spikes':
        s = C(args[0])
        for x, y in ((10, 7), (13, 5), (16, 4), (19, 5), (22, 7), (6, 24), (25, 24), (9, 23), (22, 23)):
            cv.put(x, y, s)
            cv.put(x, y - 1, _mix(s, (255, 255, 255), 0.4))
    elif name == 'chains':
        m = C(args[0] if args else METAL)
        for i in range(10):
            cv.put(7 + i * 2, 25 + i // 2 * 1, m)
            cv.put(24 - i * 2, 25 + i // 2 * 1, m)
    elif name == 'bandages':
        band = C(args[0] if args else 'd8cfb0')
        _recolor(cv, lambda p: p)
        for y in range(5, 32):
            for x in range(SIZE):
                px = cv.px[y][x]
                if px is not None and px not in (DARK, OUTLINE):
                    cv.px[y][x] = band if (y + x // 6) % 3 else _shade(band, 0.78)
    elif name == 'leaves':
        lv = C(args[0] if args else '3fae6b')
        for x, y in ((9, 7), (11, 5), (14, 4), (17, 4), (20, 5), (22, 7), (8, 10), (23, 10)):
            _ell(cv, x, y, 1.6, 1.3, lv)
    elif name == 'warts':
        for x, y in ((11, 16), (20, 12), (17, 17)):
            cv.put(x, y, _shade(cv.get(x, y) or (120, 120, 120), 0.7))
    elif name == 'cape':
        col = C(args[0])
        _under(cv, lambda t: _poly(t, [(9, 24), (7, 10), (10, 15), (13, 22)], col, mirror=True))
    elif name == 'mask':
        col = C(args[0])
        cv.rect(11, 16, 20, 19, col)
    elif name == 'domino':
        col = C(args[0])
        cv.rect(11, 13, 20, 14, col)
        cv.put(12, 14, C('f4f1ea'))
        cv.put(19, 14, C('f4f1ea'))
    elif name == 'feather':
        col = C(args[0])
        _line(cv, 21, 7, 25, 1, col, 2)
    elif name == 'holy':
        col = C(args[0] if args else GOLD)
        for x, y in ((15, 27), (16, 27), (15, 26), (16, 26), (14, 27), (17, 27), (15, 28), (16, 28)):
            cv.put(x, y, col)
    elif name == 'crest':
        col = C(args[0])
        for y in range(2, 7):
            cv.rect(15, y, 16, y, col)
        cv.rect(14, 4, 17, 6, col)
    elif name == 'nemes':
        a, b = C(args[0]), C(args[1])
        for y in range(6, 24):
            for x in (8, 9, 22, 23):
                cv.put(x, y, a if y % 3 else b)
        cv.rect(10, 6, 21, 7, a)
    elif name == 'mane':
        col = C(args[0])
        _under(cv, lambda t: _ell(t, 16, 14, 11, 10, col, _shade(col, 0.8)))
    elif name == 'horse_body':
        col = C(args[0])
        _under(cv, lambda t: (_ell(t, 3, 27, 5, 5, col, _shade(col, 0.8)), _ell(t, 29, 27, 5, 5, col, _shade(col, 0.8))))
    elif name == 'arms':
        col = C(args[0])
        for y0 in (20, 23):
            _line(cv, 6, y0 + 4, 1, y0, col, 2, mirror=True)
    elif name == 'mandibles':
        col = C(args[0] if args else 'e6e0cf')
        _line(cv, 13, 18, 12, 22, col, 1, mirror=True)
    elif name == 'whirl':
        col = C(args[0])
        for y in range(24, 32):
            for x in range(SIZE):
                cv.px[y][x] = None
        for i, y in enumerate(range(24, 32)):
            half = 9 - i
            _ring(cv, 16 + (i % 2), y, max(1.2, half), 1.2, 1.0, _rgba(col, 210))
    elif name == 'topknot':
        col = C(args[0])
        _ell(cv, 16, 3.5, 2, 2, col)
        cv.rect(15, 5, 16, 6, col)
    elif name == 'earrings':
        cv.put(8, 16, GOLD)
        cv.put(23, 16, GOLD)
    elif name == 'tongue':
        cv.rect(15, 19, 16, 22, C('c2435a'))
    elif name == 'claws':
        for x, y in ((4, 28), (5, 29), (26, 28), (27, 29), (3, 30), (28, 30)):
            cv.put(x, y, BONE)
    elif name == 'sparkle':
        _sparkles(args[0])(cv)
    elif name == 'scales':
        col = C(args[0])
        for y in range(6, 32):
            for x in range(SIZE):
                if cv.px[y][x] is not None and (x * 3 + y * 5) % 7 == 0 and cv.px[y][x] not in (DARK, WHITE):
                    cv.px[y][x] = col
    elif name == 'stone':
        _recolor(cv, lambda p: _mix(p, C(args[0]), 0.75))
    elif name == 'tint':
        _recolor(cv, lambda p: _mix(p, C(args[0]), args[1]))
    elif name == 'heads2':
        single = _Canvas()
        single.px = [row[:] for row in cv.px]
        for y in range(0, 22):
            for x in range(SIZE):
                cv.px[y][x] = None
        head = _Canvas()
        for y in range(0, 22):
            head.px[y] = single.px[y][:]
        _paste(cv, head, 0.72, -4, 6, empty=True)
        _paste(cv, head, 0.72, 12, 5, empty=True)
    elif name == 'bones_body':
        for y in range(24, 32, 2):
            cv.rect(8, y, 23, y, BONE)
    elif name == 'fire_aura':
        _under(cv, lambda t: _paste(t, flame(face=False, alpha=200), 1.0, 0, 0))


def npc(skin='eac0a0', hair='kurz', hair_color='4a3222', beard='keiner', eyes='3b6fc2', outfit='tunika',
        oc='7a5a2e', acc='keins', mark='keine', ears='rund', head='normal', over=(), **profile):
    prof = {'skins': [skin], 'ears': ears, 'head': head}
    prof.update(profile)
    look = {'skin': 0, 'hair_style': hair, 'hair_color': hair_color, 'beard': beard, 'eyes': eyes,
            'outfit': outfit, 'outfit_color': oc, 'accessory': acc, 'mark': mark}
    cv = _humanoid(look, prof, random.Random(1), outline=False)
    for item in over:
        _overlay(cv, item)
    return cv


def beastman(fur, snout='long', ears='pointy', outfit='leder', oc='4a3222', torn=False, light=None, eyes='f5c542',
             horns=None, horn='e6e0cf', tusks=None, stripes=None, mane=None, over=(), **kw):
    cv = beast(fur, light=light, eyes=eyes, ears=ears, snout=snout, horns=horns, horn=horn, tusks=tusks,
               stripes=stripes, mane=mane, body=(outfit, oc) + (('torn',) if torn else ()), **kw)
    for item in over:
        _overlay(cv, item)
    return cv


def skull_creature(kind='humanoid', robe=None, crown=False, eyes='c23b2b', horns=None):
    from core.appearance import _skeleton
    cv = _skeleton()
    cv.px = [[None if p == OUTLINE else p for p in row] for row in cv.px]
    if robe:
        r = C(robe)
        _torso(cv, r, _shade(r, 0.72))
        cv.rect(13, 24, 18, 31, _shade(r, 0.6))
        for x in (12, 19):
            for y in range(24, 31):
                cv.put(x, y, GOLD)
    if kind == 'bull':
        cv.rect(14, 18, 17, 21, BONE)
        _horns(cv, 'bull', C('d8cfb0'), top=7)
    elif kind == 'horse':
        for y in range(4, 22):
            for x in range(SIZE):
                cv.px[y][x] = None
        _ell(cv, 16, 12, 5, 8.5, BONE, _shade(BONE, 0.8))
        cv.rect(12, 9, 14, 11, DARK)
        cv.rect(18, 9, 20, 11, DARK)
        cv.put(14, 18, DARK)
        cv.put(17, 18, DARK)
        for x in range(12, 21, 2):
            cv.put(x, 20, DARK)
        _beast_like_barding(cv)
    e = C(eyes)
    if kind != 'horse':
        cv.put(12, 14, e)
        cv.put(19, 14, e)
    if crown:
        _crown(cv, GOLD, top=5, gem='3fae6b')
    if horns:
        _horns(cv, horns, C('3a2a2e'), top=7)
    return cv


def _beast_like_barding(cv):
    for y in range(24, 32):
        cv.rect(6, y, 25, y, C('5a4a3a') if y % 2 else C('3a2e26'))


# --------------------------------------------------------------------------- Besondere Kreaturen

def worm(color='7a3a8a', mouth='3a0e1a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    for y in range(18, 32, 3):
        _ell(cv, 16, y, 13, 2, dark)
    _ell(cv, 16, 14, 14, 13, col, dark)
    _ell(cv, 16, 14, 9, 8.5, C(mouth))
    for i in range(16):
        a = i * math.pi / 8
        cv.put(int(16 + 8 * math.cos(a)), int(14 + 7.5 * math.sin(a)), WHITE)
        cv.put(int(16 + 5.5 * math.cos(a + 0.2)), int(14 + 5 * math.sin(a + 0.2)), _shade(WHITE, 0.85))
    return cv


def bulette(color='5a6a8a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _poly(cv, [(12, 6), (16, 0), (20, 6)], dark)
    _torso(cv, col, dark)
    _ell(cv, 16, 14, 11, 9, col, dark)
    for x in range(6, 27, 4):
        _poly(cv, [(x, 9), (x + 2, 5), (x + 4, 9)], _shade(col, 0.85))
    cv.rect(7, 17, 24, 22, C('3a1a1a'))
    for x in range(7, 25, 2):
        cv.put(x, 17, WHITE)
        cv.put(x + 1, 22, WHITE)
    _eyes(cv, 12, 'f5c542', 10, 21)
    return cv


def roper(color='7a6a5a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _poly(cv, [(6, 31), (10, 10), (16, 2), (22, 10), (26, 31)], col)
    _poly(cv, [(18, 31), (21, 12), (22, 10), (26, 31)], dark)
    for side in (-1, 1):
        for y0 in (16, 20):
            _line(cv, 16 + side * 5, y0, 16 + side * 14, y0 - 6, C('a89a8a'))
            _line(cv, 16 + side * 14, y0 - 6, 16 + side * 15, y0 + 2, C('a89a8a'))
    _ell(cv, 16, 13, 2.5, 2, C('f5c542'))
    cv.put(16, 13, DARK)
    cv.rect(12, 21, 20, 23, C('3a1a1a'))
    for x in range(12, 21, 2):
        cv.put(x, 21, WHITE)
    return cv


def manta(color='2a2430', eyes='c23b2b', tail=True):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _poly(cv, [(16, 6), (30, 12), (28, 20), (20, 18), (16, 24), (12, 18), (4, 20), (2, 12)], col)
    _poly(cv, [(16, 10), (24, 14), (16, 19), (8, 14)], dark)
    cv.put(13, 13, C(eyes))
    cv.put(18, 13, C(eyes))
    if tail:
        _line(cv, 16, 24, 16, 30, dark, 1)
        cv.put(15, 31, BONE)
        cv.put(17, 31, BONE)
    return cv


def darkmantle(color='3a3040'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _ell(cv, 16, 10, 8, 7, col, dark)
    for i, x in enumerate(range(8, 25, 3)):
        _line(cv, x, 14, x + (i % 2) * 2 - 1, 29, col if i % 2 else dark, 2)
    _poly(cv, [(8, 14), (16, 22), (24, 14)], _rgba(dark, 220))
    _ell(cv, 16, 10, 2, 1.6, C('f5c542'))
    cv.put(16, 10, DARK)
    return cv


def aboleth(color='5a6a8a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _poly(cv, [(3, 8), (9, 14), (3, 20)], dark, mirror=True)
    _ell(cv, 16, 15, 10, 11, col, dark)
    for cy in (7, 11, 15):
        _ell(cv, 16, cy, 2.2, 1.5, C('d8402a'))
        cv.put(16, cy, DARK)
    for x in (11, 14, 18, 21):
        _line(cv, x, 22, x + (x - 16) // 3, 31, C('8a9ab0'), 1)
    _speckle(cv, C('9ad0a0'), 'slime', 9, (7, 5, 25, 25), only=col)
    return cv


def grick(color='6a7a6a'):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    for y in range(18, 32, 2):
        _ell(cv, 16, y, 7 - (y - 18) * 0.15, 1.8, col if y % 4 else dark)
    for side in (-1, 1):
        for dx, top in ((3, 3), (7, 6)):
            _line(cv, 16 + side * 2, 13, 16 + side * dx * 1.6, top, col, 2)
    _ell(cv, 16, 13, 4.5, 4, col, dark)
    _poly(cv, [(14, 13), (18, 13), (16, 17)], C('3a3a3a'))
    return cv


def hydra(color='3f7a3a', heads=5):
    cv = _Canvas()
    col = C(color)
    dark = _shade(col, 0.72)
    _torso(cv, col, dark)
    _ell(cv, 16, 28, 5, 4, _mix(col, (255, 240, 190), 0.4), where=lambda x, y: y >= 24)
    positions = ((4, 9), (10, 5), (16, 3), (22, 5), (28, 9))[:heads]
    for hx, hy in positions:
        _line(cv, 16, 24, hx, hy + 3, col, 2)
    for hx, hy in positions:
        _ell(cv, hx, hy, 3, 2.6, col, dark)
        cv.put(hx - 1, hy - 1, C('f5c542'))
        cv.put(hx + 1, hy - 1, C('f5c542'))
        cv.put(hx, hy + 1, _shade(col, 0.45))
    return cv


def chimera():
    cv = beast('c8943a', ears='round', snout='short', mane='8a5a2a', eyes='f5c542')
    goat = beast('a89a8a', ears='long', snout='horse', horns='goat', horn='5a4a3a', body='none')
    drag = dragon('red', 'young')
    head = _Canvas()
    for y in range(0, 21):
        head.px[y] = drag.px[y][:]
    _paste(cv, goat, 0.45, -2, 2, empty=False)
    _paste(cv, head, 0.45, 18, 2, empty=False)
    _overlay(cv, ('wings', 'bat', '7a2a2a', 1.0))
    return cv


def couatl():
    return snake('3fae6b', belly='f5d76e', pattern='d64b8a', wings='e8b33c', eyes='7ad0ff')


def naga(color, belly, hair, hair_color, skin, eyes):
    def head(cv):
        tmp = npc(skin=skin, hair=hair, hair_color=hair_color, eyes=eyes, outfit='tunika', oc=color)
        for y in range(0, 22):
            for x in range(SIZE):
                px = tmp.px[y][x]
                if px is not None:
                    cv.put(x, y - 4, px)
    return snake(color, belly=belly, eyes=eyes, pattern=_shade(C(color), 0.6), head=head)


def doppelganger():
    return npc(skin='a8a8b0', hair='glatze', eyes='f4f1ea', outfit='tunika', oc='8a8a92', over=(('glow', 'f4f1ea'),))


def ettin():
    cv = npc(skin='b08a6a', hair='kurz', hair_color='4a3222', beard='stoppeln', eyes='6b4226', outfit='leder',
             oc='6b4226', head='breit', nose='gross', tusks=True, torn=True)
    _overlay(cv, 'heads2')
    return cv


def bone_devil():
    cv = skull_creature(robe=None, eyes='f5c542', horns='small')
    _overlay(cv, ('wings', 'bat', 'b8a888', 1.05))
    _line(cv, 24, 30, 29, 20, BONE, 2)
    _poly(cv, [(27, 21), (31, 16), (29, 23)], C('c23b2b'))
    return cv


def lich():
    cv = skull_creature(robe='4a2e6a', crown=True, eyes='7ad0ff')
    _eyes(cv, 14, '7ad0ff', glow=True)
    return cv


def vampire_mist():
    return ooze('a83a4a', kind='mist', alpha=150)


# --------------------------------------------------------------------------- Zuordnung der Namen

_DRAGON_AGES = ('wyrmling', 'young', 'adult', 'ancient')


def _rules(key):
    words = key.replace(',', ' ').split()
    if 'dragon' in words and key not in ('dragon turtle', 'pseudodragon', 'half-red dragon veteran'):
        color = next((w for w in words if w in DRAGON_COLORS), None)
        age = next((w for w in words if w in AGES), 'adult')
        if color:
            return dragon, {'color': color, 'age': age}
    if key.startswith('swarm of '):
        what = key[9:]
        table = {'bats': ('bat', '4a3a3a'), 'beetles': ('beetle', '3a5a3a'), 'centipedes': ('centipede', '8a4a2a'),
                 'insects': ('insect', '7a6a3a'), 'poisonous snakes': ('snake', '5a8a3a'),
                 'quippers': ('quipper', '6a8ab0'), 'rats': ('rat', '6a5a50'), 'ravens': ('raven', '2a2630'),
                 'spiders': ('spider', '3a3040'), 'wasps': ('wasp', 'e8b33c')}
        if what in table:
            kind, color = table[what]
            return swarm, {'kind': kind, 'color': color}
    return None


S = {
    # --- Aberrationen
    'aboleth': (aboleth, {}),
    'chuul': (chuul, {}),
    'cloaker': (manta, {'color': '2a2430'}),
    'gibbering mouther': (ooze, {'color': 'b08a7a', 'kind': 'mouther'}),
    'otyugh': (ooze, {'color': '7a7a4a', 'kind': 'otyugh'}),
    # --- Tiere
    'ape': (beast, {'fur': '5a4636', 'light': 'a58a6e', 'ears': 'round', 'snout': 'ape', 'eyes': '6b4226'}),
    'axe beak': (bird, {'color': '8a6a4a', 'beak': 'axe', 'beak_color': 'd8c070', 'eyes': 'c23b2b'}),
    'baboon': (beast, {'fur': '9a8a5a', 'light': 'd89a8a', 'ears': 'small', 'snout': 'ape', 'eyes': '6b4226'}),
    'badger': (beast, {'fur': '3a3a40', 'light': 'e6e0cf', 'ears': 'small', 'snout': 'rat', 'stripes': 'f4f1ea'}),
    'bat': (bat, {'color': '4a3a3a'}),
    'black bear': (beast, {'fur': '2a2628', 'light': '8a6a4a', 'ears': 'round', 'snout': 'bear', 'eyes': '6b4226'}),
    'blood hawk': (bird, {'color': '8a2a2a', 'belly': 'd8a090', 'eyes': 'f5c542'}),
    'boar': (beast, {'fur': '6a4a3a', 'ears': 'small', 'snout': 'pig', 'tusks': 'boar', 'eyes': '2a2a2a'}),
    'brown bear': (beast, {'fur': '6b4226', 'ears': 'round', 'snout': 'bear', 'eyes': '2a2a2a'}),
    'camel': (beast, {'fur': 'c8a06a', 'ears': 'small', 'snout': 'horse', 'forelock': 'a07a4a', 'eyes': '2a2a2a'}),
    'cat': (beast, {'fur': 'd08a3a', 'ears': 'pointy', 'snout': 'short', 'eyes': '3fae6b'}),
    'constrictor snake': (snake, {'color': '6a7a3a', 'pattern': '3a3a20'}),
    'crab': (crab, {'color': 'c8543a'}),
    'crocodile': (croc, {'color': '4a6a3a'}),
    'deer': (beast, {'fur': 'a8743a', 'ears': 'long', 'snout': 'horse', 'horns': 'antlers', 'horn': '8a6a4a',
                     'eyes': '2a2a2a', 'spots': 'e6d0a0'}),
    'dire wolf': None,
    'draft horse': (beast, {'fur': '6a4a2a', 'ears': 'long', 'snout': 'horse', 'forelock': 'e6e0cf', 'eyes': '2a2a2a'}),
    'eagle': (bird, {'color': '5a3a22', 'head': 'f4f1ea', 'belly': '7a5a3a'}),
    'elephant': (beast, {'fur': '8a8a92', 'ears': 'elephant', 'snout': 'none', 'trunk': True, 'tusks': 'long',
                         'eyes': '2a2a2a'}),
    'elk': (beast, {'fur': '8a5a3a', 'ears': 'long', 'snout': 'horse', 'horns': 'antlers', 'horn': 'c8b08a',
                    'eyes': '2a2a2a', 'forelock': '4a3222'}),
    'flying snake': (snake, {'color': '3fae6b', 'wings': '7ad0ff', 'belly': 'f5d76e'}),
    'frog': (frog, {'color': '4a9a3a', 'spots': '2e6a2e'}),
    'giant ape': (beast, {'fur': '3a2a22', 'light': '8a6a5a', 'ears': 'round', 'snout': 'ape', 'eyes': 'c23b2b',
                          'brow': True}),
    'giant badger': (beast, {'fur': '2a2a30', 'light': 'f4f1ea', 'ears': 'small', 'snout': 'rat',
                             'stripes': 'f4f1ea', 'eyes': 'c23b2b'}),
    'giant bat': (bat, {'color': '3a2a2e', 'eyes': 'f5c542'}),
    'giant boar': (beast, {'fur': '4a3226', 'ears': 'small', 'snout': 'pig', 'tusks': 'boar', 'eyes': 'c23b2b',
                           'brow': True}),
    'giant centipede': (centipede, {'color': '8a4a2a', 'legs': 'd8a070'}),
    'giant constrictor snake': (snake, {'color': '4a5a2a', 'pattern': 'c8b06a', 'eyes': 'c23b2b'}),
    'giant crab': (crab, {'color': '9a3a2a'}),
    'giant crocodile': (croc, {'color': '3a4a2a', 'eyes': 'c23b2b', 'big': True}),
    'giant eagle': (bird, {'color': '6a4a2a', 'head': 'f4f1ea', 'belly': '8a6a3a', 'crest': 'e8b33c',
                           'eyes': 'c23b2b'}),
    'giant elk': (beast, {'fur': '6a4a2a', 'ears': 'long', 'snout': 'horse', 'horns': 'big_antlers',
                          'horn': 'e6d8b0', 'eyes': '2a2a2a', 'forelock': '3a2a1a'}),
    'giant fire beetle': (beetle, {'color': '7a3a1a', 'glow': 'ff9a2a'}),
    'giant frog': (frog, {'color': '6a8a2a', 'spots': '3a5a1a', 'eyes': 'c23b2b'}),
    'giant goat': (beast, {'fur': 'b8aa98', 'ears': 'long', 'snout': 'horse', 'horns': 'ram', 'horn': '6a5a4a',
                           'eyes': 'f5c542'}),
    'giant hyena': (beast, {'fur': '8a7a4a', 'ears': 'round', 'snout': 'long', 'spots': '3a2a1a', 'eyes': 'c23b2b',
                            'brow': True, 'forelock': '3a2a1a'}),
    'giant lizard': (lizard, {'color': '5a7a3a', 'spikes': '8a6a3a'}),
    'giant octopus': (octopus, {'color': 'b8545a', 'big': True, 'spots': 'e8a0a0'}),
    'giant owl': (bird, {'color': '8a7a6a', 'owl': True, 'eyes': 'f5c542', 'belly': 'e6dcc8'}),
    'giant poisonous snake': (snake, {'color': '5a8a3a', 'pattern': 'e8b33c', 'eyes': 'c23b2b', 'hood': True}),
    'giant rat': (beast, {'fur': '5a4a40', 'ears': 'round', 'snout': 'rat', 'eyes': 'c23b2b'}),
    'giant rat (diseased)': (beast, {'fur': '5a5a3a', 'ears': 'round', 'snout': 'rat', 'eyes': 'c23b2b',
                                     'spots': '9ab040'}),
    'giant scorpion': (scorpion, {'color': '3a2a22'}),
    'giant sea horse': (seahorse, {'color': '3a8a9a'}),
    'giant shark': (shark, {'color': '5a6a7a', 'big': True, 'stripes': '3a4a5a'}),
    'giant spider': None,
    'giant toad': (frog, {'color': '7a6a3a', 'spots': '5a4a2a', 'spikes': 'b8a070'}),
    'giant vulture': (bird, {'color': '3a3230', 'bald': 'b86a5a', 'beak': 'hook', 'beak_color': 'c8b08a',
                             'eyes': 'c23b2b'}),
    'giant wasp': (wasp, {}),
    'giant weasel': (beast, {'fur': '9a6a3a', 'light': 'f4f1ea', 'ears': 'small', 'snout': 'rat', 'eyes': '2a2a2a'}),
    'giant wolf spider': (spider, {'body': '6a5a4a', 'mark': 'c8a070', 'hairy': True}),
    'goat': (beast, {'fur': 'd8d0c0', 'ears': 'long', 'snout': 'horse', 'horns': 'goat', 'horn': '6a5a4a',
                     'eyes': 'f5c542'}),
    'hawk': (bird, {'color': '8a5a3a', 'belly': 'e6d0b0'}),
    'hunter shark': (shark, {'color': '6a7a8a'}),
    'hyena': (beast, {'fur': 'a8945a', 'ears': 'round', 'snout': 'long', 'spots': '4a3a2a', 'eyes': 'f5c542'}),
    'jackal': (beast, {'fur': 'b88a4a', 'ears': 'pointy', 'snout': 'long', 'eyes': 'f5c542', 'light': 'e6d8b8'}),
    'killer whale': (orca, {}),
    'lion': (beast, {'fur': 'c8943a', 'ears': 'round', 'snout': 'short', 'mane': '8a5a2a', 'eyes': 'f5c542'}),
    'lizard': (lizard, {'color': '6a9a4a'}),
    'mammoth': (beast, {'fur': '6a4a32', 'ears': 'small', 'snout': 'none', 'trunk': True, 'tusks': 'long',
                        'eyes': '2a2a2a', 'forelock': '4a3222'}),
    'mastiff': (beast, {'fur': 'b0844a', 'light': 'd8b88a', 'ears': 'floppy', 'snout': 'bear', 'eyes': '6b4226'}),
    'mule': (beast, {'fur': '7a6a5a', 'ears': 'long', 'snout': 'horse', 'eyes': '2a2a2a', 'light': 'c8bca8'}),
    'octopus': (octopus, {'color': 'c8706a'}),
    'owl': (bird, {'color': 'a8906a', 'owl': True, 'belly': 'f4ecd8'}),
    'panther': (beast, {'fur': '2a2630', 'ears': 'pointy', 'snout': 'short', 'eyes': 'f5c542', 'light': '4a4450'}),
    'plesiosaurus': (plesiosaur, {'color': '4a6a7a'}),
    'poisonous snake': (snake, {'color': '6a9a3a', 'pattern': 'e8b33c'}),
    'polar bear': (beast, {'fur': 'eeeae0', 'light': 'f8f6f0', 'ears': 'round', 'snout': 'bear', 'eyes': '2a2a2a'}),
    'pony': (beast, {'fur': 'b88a5a', 'ears': 'long', 'snout': 'horse', 'forelock': 'f0e0b0', 'eyes': '2a2a2a'}),
    'quipper': (fish, {'color': '6a8ab0', 'belly': 'd86a5a'}),
    'rat': (beast, {'fur': '6a5a50', 'ears': 'round', 'snout': 'rat', 'eyes': '2a2a2a'}),
    'raven': (bird, {'color': '2a2630', 'beak_color': '3a3a44', 'belly': '3a3644', 'eyes': 'c8c8d0'}),
    'reef shark': (shark, {'color': '7a8a9a', 'stripes': '4a5a6a'}),
    'rhinoceros': (beast, {'fur': '8a8478', 'ears': 'small', 'snout': 'bear', 'horns': 'rhino', 'eyes': '2a2a2a',
                           'light': 'a8a090'}),
    'riding horse': (beast, {'fur': '8a5a2e', 'ears': 'long', 'snout': 'horse', 'forelock': '2a1a10',
                             'eyes': '2a2a2a'}),
    'saber-toothed tiger': (beast, {'fur': 'c88a3a', 'ears': 'round', 'snout': 'short', 'stripes': '4a2a1a',
                                    'fangs': True, 'eyes': 'f5c542', 'light': 'f0d8b0'}),
    'scorpion': (scorpion, {'color': '8a6a3a'}),
    'sea horse': (seahorse, {'color': 'e8a03a'}),
    'spider': (spider, {'body': '3a3040', 'eyes': 'c23b2b'}),
    'stirge': (stirge, {}),
    'tiger': (beast, {'fur': 'e0863a', 'ears': 'round', 'snout': 'short', 'stripes': '2a1a10', 'eyes': 'f5c542',
                      'light': 'f8ecd8'}),
    'triceratops': (triceratops, {'color': '6a7a4a'}),
    'tyrannosaurus rex': (trex, {'color': '5a6a3a'}),
    'vulture': (bird, {'color': '5a4a40', 'bald': 'd8a090', 'beak_color': 'c8b08a'}),
    'warhorse': (beast, {'fur': '3a2a22', 'ears': 'long', 'snout': 'horse', 'forelock': '1a1210', 'eyes': '2a2a2a',
                         'body': 'barding'}),
    'weasel': (beast, {'fur': 'a87a4a', 'light': 'f4f1ea', 'ears': 'small', 'snout': 'rat', 'eyes': '2a2a2a'}),
    'wolf': None,
    # --- Himmlische
    'couatl': (couatl, {}),
    'deva': (npc, {'skin': 'c8ccd8', 'hair': 'lang', 'hair_color': 'f2f2f2', 'eyes': 'f5c542', 'outfit': 'robe',
                   'oc': 'e6e6ee', 'over': (('wings', 'feather', 'f4f1ea'), ('halo',))}),
    'pegasus': (beast, {'fur': 'f4f1ea', 'ears': 'long', 'snout': 'horse', 'forelock': 'c8d8e8', 'eyes': '3b6fc2',
                        'wings': 'feather', 'wing_color': 'e6e6ee'}),
    'planetar': (npc, {'skin': '3fae6b', 'hair': 'glatze', 'eyes': 'f4f1ea', 'outfit': 'platte', 'oc': 'e8b33c',
                       'over': (('wings', 'feather', 'f4f1ea', 1.1), ('halo', 'f5d76e'))}),
    'solar': (npc, {'skin': 'e8c060', 'hair': 'lang', 'hair_color': 'fff4c8', 'eyes': 'fff4c8', 'outfit': 'platte',
                    'oc': 'f5d76e', 'over': (('wings', 'feather', 'fff4c8', 1.15), ('halo', 'fff1a8'),
                                             ('glow', 'fff4c8'))}),
    'unicorn': (beast, {'fur': 'f8f6f0', 'ears': 'long', 'snout': 'horse', 'forelock': 'c8d0e8', 'horns': 'unicorn',
                        'horn': 'e8c040', 'eyes': '7d4bd6'}),
    # --- Konstrukte
    'animated armor': (animated_armor, {}),
    'clay golem': (golem, {'body': 'a0724a', 'eyes': '2a1a10', 'marks': '6b4226'}),
    'flesh golem': (golem, {'body': 'c8a090', 'eyes': 'f5f542', 'stitches': True, 'head': 'round'}),
    'flying sword': (flying_sword, {}),
    'homunculus': (npc, {'skin': '8a9a7a', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': '5a6a4a',
                         'ears': 'spitz', 'over': (('wings', 'bat', '6a7a5a', 0.9), ('fangs',))}),
    'iron golem': (golem, {'body': '5a5a64', 'eyes': 'ff7a1a', 'plates': True}),
    'rug of smothering': (rug, {}),
    'shield guardian': (shield_guardian, {}),
    'stone golem': (golem, {'body': '9a9aa0', 'eyes': '7ad0ff', 'marks': '6a6a74', 'rune': '7ad0ff'}),
    # --- Elementare
    'air elemental': (air_elemental, {}),
    'azer': (npc, {'skin': 'c88a4a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte', 'oc': 'b06f36',
                   'head': 'breit', 'over': (('flame_hair', 'beard'),)}),
    'djinni': (npc, {'skin': '4b7bd6', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'umhang', 'oc': '2e6e7a',
                     'over': (('topknot', '1c1714'), 'earrings', ('whirl', 'a8c8f0'))}),
    'dust mephit': (npc, {'skin': 'b8a07a', 'hair': 'glatze', 'eyes': '2a2a2a', 'outfit': 'tunika', 'oc': '9a8a6a',
                          'ears': 'spitz', 'over': (('wings', 'bat', 'a8906a', 0.9), ('horns', 'small', '6a5a4a'))}),
    'earth elemental': (earth_elemental, {}),
    'efreeti': (npc, {'skin': 'c23b2b', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'umhang', 'oc': '7a2e2e',
                      'over': (('flame_hair',), ('horns', 'small', '3a2a2e'), 'earrings', ('whirl', '6a4a4a'))}),
    'fire elemental': (flame, {}),
    'gargoyle': (npc, {'skin': '8a8a92', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': '6a6a72',
                       'ears': 'spitz', 'over': (('wings', 'bat', '6a6a72'), ('horns', 'devil', '4a4a52'), 'fangs',
                                                 ('stone', '8a8a92'))}),
    'ice mephit': (npc, {'skin': 'b8e0f8', 'hair': 'glatze', 'eyes': '3b6fc2', 'outfit': 'tunika', 'oc': '8ac0e0',
                         'ears': 'spitz', 'over': (('wings', 'insect', 'd8f0ff', 0.9), ('spikes', 'f4f8ff'))}),
    'invisible stalker': (spirit, {'color': 'd8e8f0', 'alpha': 70, 'eyes': 'a8c8f0'}),
    'magma mephit': (npc, {'skin': '5a2a1a', 'hair': 'glatze', 'eyes': 'ff9a2a', 'outfit': 'tunika', 'oc': '3a1a10',
                           'ears': 'spitz', 'over': (('wings', 'bat', 'c8541a', 0.9), ('glow', 'ff9a2a'),
                                                     ('horns', 'small', 'ff7a1a'))}),
    'magmin': (magmin, {}),
    'salamander': (npc, {'skin': 'd8542a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte', 'oc': '8a2a1a',
                         'snout': True, 'scales': True, 'no_hair': True,
                         'over': (('tail_snake', 'c8441a'), ('spikes', 'ff9a2a'))}),
    'steam mephit': (npc, {'skin': 'e6e8ee', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': 'c8ccd8',
                           'ears': 'spitz', 'over': (('wings', 'bat', 'f4f6fa', 0.9), ('tint', 'ffffff', 0.25))}),
    'water elemental': (water_elemental, {}),
    'xorn': (xorn, {}),
    # --- Feenwesen
    'blink dog': (beast, {'fur': 'c8a85a', 'ears': 'pointy', 'snout': 'long', 'eyes': '3b6fc2',
                          'extra': _sparkles('7ad0ff')}),
    'dryad': (npc, {'skin': 'a8c890', 'hair': 'lang', 'hair_color': '3f8a3a', 'eyes': '3fae6b', 'outfit': 'tunika',
                    'oc': '4a7a3a', 'ears': 'spitz', 'over': (('leaves', '6ac04a'),)}),
    'green hag': (npc, {'skin': '6a8a4a', 'hair': 'lang', 'hair_color': '2a3a2a', 'eyes': 'f5c542', 'outfit': 'umhang',
                        'oc': '2e4a2e', 'nose': 'lang', 'ears': 'spitz', 'over': ('warts',)}),
    'satyr': (npc, {'skin': 'd8a47e', 'hair': 'locken', 'hair_color': '6b4226', 'beard': 'kurz', 'eyes': '9a7b3a',
                    'outfit': 'tunika', 'oc': '6b4226', 'ears': 'spitz', 'over': (('horns', 'goat', '5a4a3a'),)}),
    'sea hag': (npc, {'skin': '7a9a9a', 'hair': 'lang', 'hair_color': 'a8b0a0', 'eyes': 'c8c8c0', 'outfit': 'tunika',
                      'oc': '3a5a5a', 'nose': 'lang', 'torn': True, 'over': (('fins', '4a7a7a'), 'warts')}),
    'sprite': (npc, {'skin': 'c8e0f0', 'hair': 'kurz', 'hair_color': '4b6bd6', 'eyes': '3fae6b', 'outfit': 'tunika',
                     'oc': '3fae6b', 'ears': 'lang', 'over': (('wings', 'insect', 'c8f0ff', 1.1),)}),
    # --- Unholde
    'balor': (npc, {'skin': '8a2a22', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte', 'oc': '3a1a1a',
                    'head': 'breit', 'over': (('fire_aura',), ('wings', 'bat', '4a1a1a', 1.15),
                                              ('horns', 'big', '2a1a1a'), 'fangs', ('glow', 'f5c542'))}),
    'barbed devil': (npc, {'skin': 'c8434b', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'tunika', 'oc': '8a2a30',
                           'over': (('spikes', 'f4e0c8'), ('glow', 'f5c542'))}),
    'bearded devil': (npc, {'skin': '8a3f4a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'leder', 'oc': '4a2a2a',
                            'over': (('beard_tentacles', '5a2a3a'), ('horns', 'small', '3a2a2e'))}),
    'bone devil': (bone_devil, {}),
    'chain devil': (npc, {'skin': '8a7a7a', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': '5a4a4a',
                          'over': (('chains', 'a9b2c0'), ('glow', 'c23b2b'))}),
    'dretch': (ooze, {'color': '9a8a6a', 'kind': 'lemure', 'eyes': 'c23b2b'}),
    'erinyes': (npc, {'skin': 'd8c8d0', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': 'c23b2b', 'outfit': 'platte',
                      'oc': '3a2a3a', 'over': (('wings', 'feather', '2a2228', 1.1),)}),
    'glabrezu': (beastman, {'fur': '9a4a3a', 'snout': 'long', 'ears': 'pointy', 'outfit': 'tunika', 'oc': '5a2a2a',
                            'eyes': 'c23b2b', 'horns': 'devil', 'horn': '3a2a2e',
                            'over': (('arms', '9a4a3a'), ('mandibles',))}),
    'hell hound': (beast, {'fur': '3a2020', 'ears': 'pointy', 'snout': 'long', 'eyes': 'f5c542',
                           'extra': _fire_mouth, 'glow': True}),
    'hezrou': (frog, {'color': '6a7a4a', 'spikes': 'd8c8a0', 'horns': 'devil', 'eyes': 'c23b2b'}),
    'horned devil': (npc, {'skin': '7a2a2a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte', 'oc': '3a1a1a',
                           'over': (('wings', 'bat', '5a1a1a'), ('horns', 'big', '2a1a1a'), ('glow', 'f5c542'))}),
    'ice devil': (npc, {'skin': 'b8d8f0', 'hair': 'glatze', 'eyes': '3b6fc2', 'outfit': 'platte', 'oc': '6a8ab0',
                        'over': (('spikes', 'f4f8ff'), ('mandibles', 'e6f0ff'), ('glow', '7ad0ff'))}),
    'imp': (npc, {'skin': 'c8434b', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'tunika', 'oc': '8a2a30',
                  'ears': 'spitz', 'over': (('wings', 'bat', '8a2a30', 0.9), ('horns', 'devil', '3a2a2e'))}),
    'lemure': (ooze, {'color': 'c8848a', 'kind': 'lemure'}),
    'marilith': (npc, {'skin': '4a8a5a', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': 'f5c542', 'outfit': 'platte',
                       'oc': 'b08a3e', 'over': (('tail_snake', '3a7a4a'), ('arms', '4a8a5a'), ('crown', GOLD))}),
    'nalfeshnee': (beastman, {'fur': '6a4a3a', 'snout': 'pig', 'ears': 'small', 'outfit': 'tunika', 'oc': '4a2a2a',
                              'tusks': 'boar', 'eyes': 'c23b2b', 'wings': 'stub', 'wing_color': 'a8a8a8'}),
    'night hag': (npc, {'skin': '3a3a5a', 'hair': 'lang', 'hair_color': 'e6e6ee', 'eyes': 'c23b2b', 'outfit': 'umhang',
                        'oc': '2a2238', 'nose': 'lang', 'over': (('horns', 'small', '1f1a24'), ('glow', 'c23b2b'))}),
    'nightmare': (beast, {'fur': '1f1a24', 'ears': 'long', 'snout': 'horse', 'eyes': 'ff7a1a', 'glow': True,
                          'extra': lambda cv: _paste(cv, _scaled(flame(face=False), 0.45), 1.0, 9, -9, empty=False)}),
    'pit fiend': (npc, {'skin': 'b02a2a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte', 'oc': '2a1a1a',
                        'head': 'breit', 'over': (('wings', 'bat', '6a1a1a', 1.15), ('horns', 'bull', '2a1a1a'),
                                                  'fangs', ('glow', 'f5c542'), ('crown', '6a5a5a'))}),
    'quasit': (npc, {'skin': '5a8a4a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'tunika', 'oc': '3a5a2a',
                     'ears': 'spitz', 'over': (('horns', 'small', '2a3a1a'), 'fangs')}),
    'rakshasa': (beastman, {'fur': 'e0863a', 'snout': 'short', 'ears': 'round', 'outfit': 'robe', 'oc': '7a2e2e',
                            'stripes': '2a1a10', 'eyes': 'f5c542'}),
    'succubus/incubus': (npc, {'skin': 'e8b0b0', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': '7d4bd6',
                               'outfit': 'umhang', 'oc': '5a1a3a', 'ears': 'spitz',
                               'over': (('wings', 'bat', '5a1a3a'), ('horns', 'devil', '2a1a1a'))}),
    'vrock': (bird, {'color': '5a6a5a', 'bald': '8a9a7a', 'body': '4a5a4a', 'eyes': 'c23b2b', 'beak_color': '3a3a3a',
                     'wing_color': '3a4a3a'}),
    # --- Riesen
    'cloud giant': (npc, {'skin': 'dce4ec', 'hair': 'lang', 'hair_color': 'f2f2f2', 'beard': 'kurz',
                          'eyes': '3b6fc2', 'outfit': 'robe', 'oc': '8fb0d0', 'head': 'breit'}),
    'ettin': (ettin, {}),
    'fire giant': (npc, {'skin': '3a3a40', 'hair': 'glatze', 'eyes': 'ff9a2a', 'outfit': 'platte', 'oc': 'a8381f',
                         'head': 'breit', 'over': (('flame_hair', 'beard'),)}),
    'frost giant': (npc, {'skin': 'a8c8e0', 'hair': 'lang', 'hair_color': 'f2f2f2', 'beard': 'lang', 'eyes': '3b6fc2',
                          'outfit': 'leder', 'oc': '8a8a92', 'acc': 'helm', 'head': 'breit'}),
    'hill giant': (npc, {'skin': 'c8a07a', 'hair': 'kurz', 'hair_color': '4a3222', 'beard': 'stoppeln',
                         'eyes': '6b4226', 'outfit': 'leder', 'oc': '7a5a2e', 'head': 'breit', 'nose': 'gross',
                         'torn': True}),
    'oni': (npc, {'skin': '4b6bd6', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': 'f5c542', 'outfit': 'umhang',
                  'oc': '5a3e7a', 'head': 'breit', 'over': (('horns', 'small', 'e6e0cf'), 'tusks')}),
    'stone giant': (npc, {'skin': '9a9aa0', 'hair': 'glatze', 'eyes': '3a3a3a', 'outfit': 'tunika', 'oc': '6a6a72',
                          'mark': 'tattoo', 'head': 'breit'}),
    'storm giant': (npc, {'skin': '8a96d8', 'hair': 'lang', 'hair_color': 'e8ecf2', 'beard': 'lang',
                          'eyes': 'f5f542', 'outfit': 'robe', 'oc': '2e6e7a', 'head': 'breit',
                          'over': (('glow', 'f5f542'),)}),
    # --- Humanoide
    'acolyte': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': '7a4b2a', 'outfit': 'robe', 'oc': 'c9c9d1',
                      'over': (('holy', GOLD),)}),
    'archmage': (npc, {'skin': 'f6d7c3', 'hair': 'lang', 'hair_color': 'f2f2f2', 'beard': 'lang', 'eyes': '7d4bd6',
                       'outfit': 'robe', 'oc': '5a3e7a', 'acc': 'spitzhut'}),
    'assassin': (npc, {'skin': 'd9a47e', 'hair': 'kurz', 'hair_color': '1c1714', 'eyes': '6b4226', 'outfit': 'leder',
                       'oc': '2a2a30', 'acc': 'kapuze', 'over': (('mask', '1f1a24'),)}),
    'bandit': (npc, {'skin': 'd9a47e', 'hair': 'kurz', 'hair_color': '4a3222', 'beard': 'stoppeln', 'eyes': '6b4226',
                     'outfit': 'leder', 'oc': '7a5a2e', 'over': (('mask', '7a2e2e'),)}),
    'bandit captain': (npc, {'skin': 'eac0a0', 'hair': 'lang', 'hair_color': '1c1714', 'beard': 'schnurrbart',
                             'eyes': '6b4226', 'outfit': 'umhang', 'oc': '7a2e2e', 'acc': 'augenklappe'}),
    'berserker': (npc, {'skin': 'eac0a0', 'hair': 'lang', 'hair_color': 'a8381f', 'beard': 'lang', 'eyes': '3b6fc2',
                        'outfit': 'tunika', 'oc': '6b4226', 'mark': 'bemalung', 'acc': 'helm',
                        'over': (('horns', 'viking', 'e6e0cf'),)}),
    'commoner': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': '7a4b2a', 'eyes': '6b4226', 'outfit': 'tunika',
                       'oc': '8a6a3a', 'mark': 'sommersprossen'}),
    'cult fanatic': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'eyes': 'c23b2b', 'outfit': 'robe', 'oc': '7a2e2e',
                           'acc': 'kapuze', 'over': (('glow', 'c23b2b'),)}),
    'cultist': (npc, {'skin': 'd9a47e', 'hair': 'kurz', 'eyes': '2a2a2a', 'outfit': 'robe', 'oc': '3a2a3a',
                      'acc': 'kapuze'}),
    'deep gnome (svirfneblin)': (npc, {'skin': 'a0a0a8', 'hair': 'glatze', 'eyes': '8a8a9a', 'outfit': 'leder',
                                       'oc': '4a4a52', 'ears': 'spitz', 'head': 'rund', 'nose': 'gross'}),
    'drow': (npc, {'skin': '5b4a6e', 'hair': 'lang', 'hair_color': 'f2f2f2', 'eyes': 'c23b2b', 'outfit': 'leder',
                   'oc': '2a2a30', 'ears': 'lang'}),
    'druid': (npc, {'skin': 'd9a47e', 'hair': 'lang', 'hair_color': '7a4b2a', 'beard': 'kurz', 'eyes': '3f8a4a',
                    'outfit': 'robe', 'oc': '2e6a4a', 'over': (('horns', 'antlers', '8a6a4a', 7),)}),
    'duergar': (npc, {'skin': '8a8a92', 'hair': 'glatze', 'beard': 'lang', 'hair_color': 'c8c8d0', 'eyes': 'c23b2b',
                      'outfit': 'platte', 'oc': '4a4a52', 'head': 'breit'}),
    'gladiator': (npc, {'skin': 'b97f57', 'hair': 'kurz', 'eyes': '6b4226', 'outfit': 'leder', 'oc': 'b08a3e',
                        'acc': 'helm', 'over': (('crest', 'c23b2b'),)}),
    'grimlock': (npc, {'skin': 'a8a8a0', 'hair': 'glatze', 'outfit': 'tunika', 'oc': '5a5a52', 'torn': True,
                       'over': ('no_eyes', 'fangs')}),
    'guard': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'eyes': '3b6fc2', 'outfit': 'leder', 'oc': '2e4a7a',
                    'acc': 'helm'}),
    'half-red dragon veteran': (npc, {'skin': 'c8543a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'platte',
                                      'oc': '7a2e2e', 'scales': True, 'horns': 'crest',
                                      'over': (('glow', 'f5c542'),)}),
    'hobgoblin': (npc, {'skin': 'c8643a', 'hair': 'dutt', 'hair_color': '1c1714', 'eyes': 'f5c542', 'outfit': 'platte',
                        'oc': '7a2e2e', 'ears': 'spitz'}),
    'knight': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'eyes': '3b6fc2', 'outfit': 'platte', 'oc': '2e4a7a',
                     'acc': 'helm', 'over': (('crest', '2e4a7a'),)}),
    'lizardfolk': (npc, {'skin': '5f8a4a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'leder', 'oc': '6b4226',
                         'snout': True, 'scales': True, 'no_hair': True, 'no_beard': True, 'ears': None,
                         'horns': 'crest'}),
    'mage': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': '4a3222', 'beard': 'kurz', 'eyes': '3b6fc2',
                   'outfit': 'robe', 'oc': '2e4a7a', 'acc': 'spitzhut'}),
    'merfolk': (npc, {'skin': 'a8d0d0', 'hair': 'lang', 'hair_color': '3fae6b', 'eyes': '3b6fc2', 'outfit': 'tunika',
                      'oc': '2e6e7a', 'over': (('fins', '3fae6b'), ('tail_snake', '3a9a8a'))}),
    'noble': (npc, {'skin': 'f6d7c3', 'hair': 'lang', 'hair_color': 'd9b45a', 'eyes': '3b6fc2', 'outfit': 'umhang',
                    'oc': '5a3e7a', 'acc': 'stirnreif'}),
    'priest': (npc, {'skin': 'd9a47e', 'hair': 'kurz', 'hair_color': 'c8c8d0', 'eyes': '6b4226', 'outfit': 'robe',
                     'oc': 'e6e0cf', 'over': (('holy', GOLD), ('halo', 'f5d76e'))}),
    'sahuagin': (npc, {'skin': '3f7a6a', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'leder', 'oc': '2e4a3a',
                       'snout': True, 'scales': True, 'no_hair': True, 'no_beard': True, 'ears': None,
                       'over': (('fins', '2e6a5a'),)}),
    'scout': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'eyes': '3f8a4a', 'outfit': 'leder', 'oc': '2e6a4a',
                    'acc': 'kapuze'}),
    'spy': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': '1c1714', 'eyes': '8a8a9a', 'outfit': 'umhang',
                  'oc': '4a4a52', 'over': (('domino', '1f1a24'),)}),
    'thug': (npc, {'skin': 'd9a47e', 'hair': 'glatze', 'beard': 'stoppeln', 'eyes': '6b4226', 'outfit': 'leder',
                   'oc': '4a3222', 'mark': 'narbe', 'head': 'breit'}),
    'tribal warrior': (npc, {'skin': 'b97f57', 'hair': 'zopf', 'hair_color': '1c1714', 'eyes': '6b4226',
                             'outfit': 'leder', 'oc': '7a5a2e', 'mark': 'bemalung', 'over': (('feather', 'c23b2b'),)}),
    'veteran': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': 'c8c8d0', 'beard': 'kurz', 'eyes': '3b6fc2',
                      'outfit': 'platte', 'oc': '4a4a52', 'mark': 'narbe'}),
    # --- Gestaltwandler (Lykanthropen)
    'werebear, human form': (npc, {'skin': 'd9a47e', 'hair': 'locken', 'hair_color': '6b4226', 'beard': 'lang',
                                   'eyes': '6b4226', 'outfit': 'tunika', 'oc': '6b4a2a', 'head': 'breit'}),
    'werebear, hybrid form': (beastman, {'fur': '6b4226', 'snout': 'bear', 'ears': 'round', 'outfit': 'tunika',
                                         'oc': '6b4a2a', 'torn': True, 'eyes': 'f5c542'}),
    'werebear, bear form': (beast, {'fur': '5a3a22', 'ears': 'round', 'snout': 'bear', 'eyes': 'f5c542',
                                    'brow': True}),
    'wereboar, human form': (npc, {'skin': 'd9a47e', 'hair': 'kurz', 'hair_color': '1c1714', 'beard': 'stoppeln',
                                   'eyes': '6b4226', 'outfit': 'leder', 'oc': '4a3222', 'head': 'breit',
                                   'nose': 'gross'}),
    'wereboar, hybrid form': (beastman, {'fur': '5a4030', 'snout': 'pig', 'ears': 'small', 'outfit': 'leder',
                                         'oc': '4a3222', 'tusks': 'boar', 'eyes': 'c23b2b', 'torn': True}),
    'wereboar, boar form': (beast, {'fur': '3a2a22', 'ears': 'small', 'snout': 'pig', 'tusks': 'boar',
                                    'eyes': 'f5c542', 'spots': '6a5040'}),
    'wererat, human form': (npc, {'skin': 'e0c8b0', 'hair': 'lang', 'hair_color': '6a6460', 'eyes': 'c23b2b',
                                  'outfit': 'tunika', 'oc': '5a5048', 'torn': True, 'nose': 'lang'}),
    'wererat, hybrid form': (beastman, {'fur': '6a5a50', 'snout': 'rat', 'ears': 'round', 'outfit': 'tunika',
                                        'oc': '5a5048', 'torn': True, 'eyes': 'c23b2b'}),
    'wererat, rat form': (beast, {'fur': '4a4038', 'ears': 'round', 'snout': 'rat', 'eyes': 'f5c542',
                                  'spots': '2a2420'}),
    'weretiger, human form': (npc, {'skin': 'd9a47e', 'hair': 'lang', 'hair_color': 'd06a2a', 'eyes': 'f5c542',
                                    'outfit': 'tunika', 'oc': 'b06f36'}),
    'weretiger, hybrid form': (beastman, {'fur': 'd8803a', 'snout': 'short', 'ears': 'round', 'outfit': 'tunika',
                                          'oc': '6b4226', 'stripes': '2a1a10', 'eyes': 'f5c542', 'torn': True}),
    'weretiger, tiger form': (beast, {'fur': 'c8702a', 'ears': 'round', 'snout': 'short', 'stripes': '1a1008',
                                      'eyes': '3fae6b', 'light': 'f0e0c8'}),
    'werewolf, human form': (npc, {'skin': 'eac0a0', 'hair': 'kurz', 'hair_color': '6a6460', 'beard': 'stoppeln',
                                   'eyes': 'f5c542', 'outfit': 'umhang', 'oc': '4a3a2a'}),
    'werewolf, hybrid form': (beastman, {'fur': '5a4a3e', 'snout': 'long', 'ears': 'pointy', 'outfit': 'tunika',
                                         'oc': '4a3a2a', 'torn': True, 'eyes': 'f5c542'}),
    'werewolf, wolf form': (beast, {'fur': '6b5a48', 'ears': 'pointy', 'snout': 'long', 'eyes': 'f5c542',
                                    'brow': True}),
    # --- Monstrositäten
    'androsphinx': (npc, {'skin': 'c8945a', 'hair': 'locken', 'hair_color': 'b07a3c', 'beard': 'lang',
                          'eyes': 'f5c542', 'outfit': 'tunika', 'oc': 'c8943a', 'head': 'breit',
                          'over': (('mane', 'a8703a'), ('wings', 'feather', 'c8a060', 1.1))}),
    'ankheg': (ankheg, {}),
    'basilisk': (lizard, {'color': '5a6a4a', 'eyes': '3fae6b', 'spikes': 'b8a070', 'legs': 8, 'wide': 8.5}),
    'behir': (lizard, {'color': '3a5ab0', 'eyes': 'f5f542', 'horns': 'devil', 'legs': 8, 'crest': '7ad0ff'}),
    'bulette': (bulette, {}),
    'centaur': (npc, {'skin': 'd9a47e', 'hair': 'lang', 'hair_color': '4a3222', 'beard': 'kurz', 'eyes': '6b4226',
                      'outfit': 'leder', 'oc': '2e6a4a', 'over': (('horse_body', '8a5a2e'),)}),
    'chimera': (chimera, {}),
    'cockatrice': (bird, {'color': 'd8c8a0', 'beak': 'short', 'comb': 'c23b2b', 'tail': '6a8a4a', 'eyes': 'c23b2b'}),
    'darkmantle': (darkmantle, {}),
    'death dog': (beast, {'fur': '3a3a3e', 'ears': 'pointy', 'snout': 'long', 'eyes': 'c23b2b',
                          'extra': lambda cv: _overlay(cv, 'heads2')}),
    'doppelganger': (doppelganger, {}),
    'drider': (npc, {'skin': '5b4a6e', 'hair': 'lang', 'hair_color': 'f2f2f2', 'eyes': 'c23b2b', 'outfit': 'leder',
                     'oc': '1f1a24', 'ears': 'lang', 'over': (('spider_legs', '2a2430'),)}),
    'ettercap': (npc, {'skin': '5a4a6a', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': '3a3040',
                       'over': (('mandibles', 'e6e0cf'), ('glow', 'c23b2b', 12), ('glow', 'c23b2b'),
                                ('arms', '4a3a5a'))}),
    'gorgon': (beast, {'fur': '8a96a8', 'ears': 'small', 'snout': 'bear', 'horns': 'bull', 'horn': 'c8ccd8',
                       'eyes': '3fae6b', 'glow': True, 'light': 'b8c0cc'}),
    'grick': (grick, {}),
    'griffon': (bird, {'color': 'f4f1ea', 'body': 'b88a4a', 'wing_color': '8a6a3a', 'eyes': 'f5c542',
                       'belly': 'e6d8b8'}),
    'guardian naga': (naga, {'color': '6a9a3a', 'belly': 'e8c060', 'hair': 'lang', 'hair_color': 'd9b45a',
                             'skin': 'd8c890', 'eyes': 'f5c542'}),
    'gynosphinx': (npc, {'skin': 'b97f57', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': '3fae6b',
                         'outfit': 'tunika', 'oc': 'c8943a', 'over': (('nemes', '2e4a7a', 'e8b33c'),
                                                                     ('wings', 'feather', 'c8a060', 1.1))}),
    'harpy': (npc, {'skin': 'b8b0a0', 'hair': 'lang', 'hair_color': '4a3222', 'eyes': 'c23b2b', 'outfit': 'tunika',
                    'oc': '6b4a2a', 'torn': True, 'over': (('wings', 'feather', '6b4a2a'), 'claws')}),
    'hippogriff': (bird, {'color': 'b8905a', 'body': '8a6a4a', 'wing_color': '7a5a3a', 'belly': 'e6d8b8',
                          'eyes': 'f5c542', 'beak_color': 'd8c070'}),
    'hydra': (hydra, {}),
    'kraken': (octopus, {'color': '2e5a5a', 'eyes': 'f5c542', 'big': True, 'spots': '7ac0b0'}),
    'lamia': (npc, {'skin': 'e0b890', 'hair': 'lang', 'hair_color': '1c1714', 'eyes': 'f5c542', 'outfit': 'umhang',
                    'oc': 'b08a3e', 'over': (('horse_body', 'c8943a'), 'earrings', ('crown', GOLD))}),
    'manticore': (npc, {'skin': 'c8945a', 'hair': 'locken', 'hair_color': '6b3a1a', 'beard': 'kurz', 'eyes': 'c23b2b',
                        'outfit': 'tunika', 'oc': 'b07a3c', 'head': 'breit',
                        'over': (('mane', '7a4a22'), ('wings', 'bat', '7a3a2a'), ('spikes', 'e6e0cf'), 'fangs')}),
    'medusa': (npc, {'skin': 'b8c8a0', 'hair': 'glatze', 'eyes': '3fae6b', 'outfit': 'robe', 'oc': '2e6a4a',
                     'over': (('snake_hair', '5a9a3a'), ('glow', '3fae6b'))}),
    'merrow': (npc, {'skin': '4a8a6a', 'hair': 'lang', 'hair_color': '2e4a3a', 'eyes': 'c23b2b', 'outfit': 'leder',
                     'oc': '3a5a4a', 'head': 'breit', 'tusks': True, 'torn': True, 'over': (('fins', '2e6a5a'),)}),
    'mimic': None,
    'minotaur': (beastman, {'fur': '6b4226', 'snout': 'bear', 'ears': 'small', 'outfit': 'leder', 'oc': '4a3222',
                            'horns': 'bull', 'horn': 'e6e0cf', 'eyes': 'c23b2b', 'brow': True,
                            'over': (('holy', GOLD),)}),
    'owlbear': (beast, {'fur': '7a5a3a', 'ears': 'pointy', 'snout': 'beak', 'eyes': 'f5c542', 'light': 'e6d8c0'}),
    'phase spider': (spider, {'body': '3a4a8a', 'mark': '7ad0ff', 'eyes': '7ad0ff', 'extra': _sparkles('b8e8ff')}),
    'purple worm': (worm, {}),
    'remorhaz': (centipede, {'color': 'c8d8e8', 'legs': '8a9ab0', 'glow': 'ff7a1a'}),
    'roc': (bird, {'color': '8a5a2a', 'head': 'd8b070', 'belly': 'c8a060', 'crest': 'c23b2b', 'eyes': 'c23b2b',
                   'beak_color': 'e8c040'}),
    'roper': (roper, {}),
    'rust monster': (rust_monster, {}),
    'spirit naga': (naga, {'color': '2a2630', 'belly': '6a5a7a', 'hair': 'lang', 'hair_color': '1c1714',
                           'skin': 'c8b8b0', 'eyes': 'c23b2b'}),
    'tarrasque': (lizard, {'color': '4a5a3a', 'eyes': 'c23b2b', 'horns': 'big', 'spikes': 'e6e0cf', 'frill': '6a5a3a',
                           'wide': 9}),
    'winter wolf': (beast, {'fur': 'e6eef6', 'light': 'f8fbff', 'ears': 'pointy', 'snout': 'long', 'eyes': '5a9ae8',
                            'extra': _frost_mouth}),
    'worg': (beast, {'fur': '3a3028', 'ears': 'pointy', 'snout': 'long', 'eyes': 'f5c542', 'brow': True,
                     'fangs': True}),
    # --- Schleime
    'black pudding': (ooze, {'color': '1f1a24'}),
    'gelatinous cube': (ooze, {'color': '7ad0b0', 'kind': 'cube'}),
    'gray ooze': (ooze, {'color': '8a8a92'}),
    'ochre jelly': (ooze, {'color': 'c8943a', 'kind': 'jelly'}),
    # --- Pflanzen
    'awakened shrub': (tree, {'leaves': '5a8a3a', 'small': True}),
    'awakened tree': (tree, {'bark': '7a5a3a', 'leaves': '4a8a3a'}),
    'shambling mound': (mound, {}),
    'shrieker': (mushroom, {'cap': '9a5a8a', 'spots': 'e6dcc8', 'mouth': True}),
    'treant': (tree, {'bark': '5a4028', 'leaves': '2e6a2e', 'beard': '6a8a4a'}),
    'violet fungus': (mushroom, {'cap': '7d4bd6', 'stalk': 'b8a0d8', 'tendrils': '9a6ae0'}),
    # --- Untote
    'ghast': (npc, {'skin': '7a8a6a', 'hair': 'glatze', 'eyes': 'f5c542', 'outfit': 'tunika', 'oc': '4a4a3a',
                    'torn': True, 'over': (('glow', 'f5c542'), 'fangs', 'claws')}),
    'ghost': (spirit, {'color': 'a8c8f0', 'alpha': 150}),
    'ghoul': (npc, {'skin': '9a9a8a', 'hair': 'glatze', 'eyes': 'c23b2b', 'outfit': 'tunika', 'oc': '5a5a4a',
                    'torn': True, 'over': ('tongue', 'claws')}),
    'lich': (lich, {}),
    'minotaur skeleton': (skull_creature, {'kind': 'bull'}),
    'mummy': (npc, {'skin': 'd8cfb0', 'hair': 'glatze', 'outfit': 'tunika', 'oc': 'c8bfa0',
                    'over': (('bandages', 'd8cfb0'), ('glow', '7ad04a'))}),
    'mummy lord': (npc, {'skin': 'd8cfb0', 'hair': 'glatze', 'outfit': 'tunika', 'oc': 'c8bfa0',
                         'over': (('bandages', 'c8b890'), ('nemes', '2e4a7a', 'e8b33c'), ('glow', '7ad0ff'))}),
    'ogre zombie': (npc, {'skin': '8a9a7a', 'hair': 'kurz', 'hair_color': '2a2620', 'eyes': 'c8c8c0',
                          'outfit': 'leder', 'oc': '4a4a3a', 'head': 'breit', 'tusks': True, 'torn': True}),
    'shadow': (spirit, {'color': '14121a', 'alpha': 200, 'eyes': 'f4f1ea'}),
    'specter': (spirit, {'color': '6a5a8a', 'alpha': 140, 'hood': True, 'eyes': 'f4f1ea'}),
    'vampire spawn': (npc, {'skin': 'e8e0e0', 'hair': 'kurz', 'hair_color': '1c1714', 'eyes': 'c23b2b',
                            'outfit': 'tunika', 'oc': '3a2a2e', 'torn': True, 'over': ('fangs',)}),
    'vampire, bat form': (bat, {'color': '2a2026', 'eyes': 'c23b2b', 'face': '6a4a50'}),
    'vampire, mist form': (vampire_mist, {}),
    'vampire, vampire form': (npc, {'skin': 'f0e8e8', 'hair': 'kurz', 'hair_color': '1c1714', 'eyes': 'c23b2b',
                                    'outfit': 'umhang', 'oc': '5a1a2a', 'over': (('cape', '1f1a24'), 'fangs',
                                                                                 ('glow', 'c23b2b'))}),
    'warhorse skeleton': (skull_creature, {'kind': 'horse'}),
    'wight': (npc, {'skin': '8a8a92', 'hair': 'lang', 'hair_color': 'e6e6ee', 'eyes': '7ad0ff', 'outfit': 'platte',
                    'oc': '3a3a44', 'over': (('glow', '7ad0ff'),)}),
    "will-o'-wisp": (wisp, {}),
    'wraith': (spirit, {'color': '1f1a24', 'alpha': 190, 'hood': True, 'eyes': 'c23b2b', 'claws': True}),
    # --- Drachenartige ohne Farbe/Alter
    'dragon turtle': (turtle_dragon, {}),
    'pseudodragon': (dragon, {'color': 'pseudo', 'age': 'wyrmling'}),
    'wyvern': (dragon, {'color': 'wyvern', 'age': 'young', 'tail': True}),
}


def spec_for(key):
    """(Zeichenfunktion, Parameter) für einen Monsternamen (klein geschrieben) oder None."""
    key = str(key or '').split('#')[0].strip().casefold()
    if key in S:
        return S[key]
    return _rules(key)


def monster_canvas(name):
    key = str(name or '').split('#')[0].strip().casefold()
    spec = spec_for(key)
    if not spec:
        return None
    fn, params = spec
    cv = fn(**params)
    size = MONSTERS.get(key, (None, 'M', False))[1]
    factor = SCALE.get(size)
    if factor and not getattr(cv, 'no_outline', False):
        cv = _scaled(cv, factor, anchor='bottom' if fn not in (bird, bat, wisp) else 'center')
    if not getattr(cv, 'no_outline', False):
        cv.outline(getattr(cv, 'outline_color', OUTLINE))
    return cv


def known(name):
    return spec_for(name) is not None


def monster_sprite(name):
    """32 × 32 Pixelzeilen (oben zuerst, RGBA oder None) oder None für unbekannte Namen."""
    cv = monster_canvas(name)
    return cv.rows() if cv is not None else None
