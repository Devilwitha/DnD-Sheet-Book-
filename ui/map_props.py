"""Zeichnet Gegenstände der Spielfelder (Möbel, Deko, Natur, Fallen) für Spielkarte und Karteneditor.

draw_prop(kind, x, y, size) muss innerhalb eines Kivy-Canvas-Kontexts aufgerufen werden;
(x, y) ist die linke untere Ecke des Feldes.
"""
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle, Triangle

from utils.map_templates import item_key, item_blocks

WOOD = (0.55, 0.36, 0.20)
WOOD_DARK = (0.36, 0.22, 0.12)
WOOD_LIGHT = (0.68, 0.49, 0.29)
STONE = (0.58, 0.58, 0.63)
STONE_DARK = (0.38, 0.38, 0.44)
METAL = (0.66, 0.68, 0.74)
GOLD = (0.96, 0.76, 0.30)
FIRE = (1.0, 0.50, 0.12)
FIRE_IN = (1.0, 0.86, 0.36)
LEAF = (0.26, 0.52, 0.27)
LEAF_DARK = (0.15, 0.36, 0.18)
WATER = (0.30, 0.62, 0.92)
RED = (0.64, 0.16, 0.20)
BONE = (0.91, 0.88, 0.78)


def _shade(rgb, amount):
    return tuple(max(0.0, min(1.0, v + amount)) for v in rgb[:3])


class _Pen:
    """Zeichenhilfe in Feldanteilen (0..1) statt Pixeln."""

    def __init__(self, x, y, size):
        self.x, self.y, self.s = x, y, size

    def color(self, rgb, alpha=1.0):
        Color(rgb[0], rgb[1], rgb[2], alpha)

    def _p(self, fx, fy):
        return self.x + self.s * fx, self.y + self.s * fy

    def rect(self, fx, fy, fw, fh):
        Rectangle(pos=self._p(fx, fy), size=(self.s * fw, self.s * fh))

    def rrect(self, fx, fy, fw, fh, radius=0.08):
        RoundedRectangle(pos=self._p(fx, fy), size=(self.s * fw, self.s * fh), radius=[self.s * radius])

    def circle(self, fx, fy, fr, **kw):
        Ellipse(pos=self._p(fx - fr, fy - fr), size=(self.s * fr * 2, self.s * fr * 2), **kw)

    def ellipse(self, fx, fy, fw, fh):
        Ellipse(pos=self._p(fx, fy), size=(self.s * fw, self.s * fh))

    def ring(self, fx, fy, fr, width=0.03):
        cx, cy = self._p(fx, fy)
        Line(circle=(cx, cy, self.s * fr), width=max(1.0, self.s * width))

    def line(self, points, width=0.03, close=False):
        pts = []
        for i in range(0, len(points), 2):
            pts += self._p(points[i], points[i + 1])
        Line(points=pts, width=max(1.0, self.s * width), close=close)

    def frame(self, fx, fy, fw, fh, width=0.03):
        x, y = self._p(fx, fy)
        Line(rectangle=(x, y, self.s * fw, self.s * fh), width=max(1.0, self.s * width))

    def tri(self, points):
        pts = []
        for i in range(0, len(points), 2):
            pts += self._p(points[i], points[i + 1])
        Triangle(points=pts)

    def shadow(self, fx=0.14, fy=0.1, fw=0.76, fh=0.7):
        Color(0, 0, 0, 0.28)
        self.rrect(fx, fy, fw, fh, 0.12)


def _table(p):
    p.color(_shade(WOOD, 0.05))
    p.rrect(0.1, 0.22, 0.8, 0.56)
    p.color(_shade(WOOD, 0.16))
    p.line([0.14, 0.26, 0.86, 0.26, 0.86, 0.74, 0.14, 0.74], 0.02, close=True)


def _chair(p):
    p.color(WOOD)
    p.rrect(0.28, 0.22, 0.44, 0.4, 0.06)
    p.color(WOOD_DARK)
    p.rect(0.28, 0.62, 0.44, 0.12)


def _bed(p):
    p.color(WOOD_DARK)
    p.rrect(0.2, 0.06, 0.6, 0.88, 0.06)
    p.color((0.32, 0.45, 0.72))
    p.rect(0.25, 0.1, 0.5, 0.56)
    p.color((0.92, 0.9, 0.85))
    p.rrect(0.27, 0.7, 0.46, 0.18, 0.05)


def _bookcase(p):
    p.color(WOOD_DARK)
    p.rect(0.08, 0.24, 0.84, 0.52)
    for i, rgb in enumerate(((0.7, 0.25, 0.25), (0.25, 0.45, 0.7), (0.3, 0.6, 0.35), (0.8, 0.65, 0.3))):
        p.color(rgb)
        p.rect(0.14 + i * 0.19, 0.3, 0.13, 0.4)


def _counter(p):
    p.color(WOOD_DARK)
    p.rect(0.0, 0.26, 1.0, 0.48)
    p.color(WOOD_LIGHT)
    p.rect(0.0, 0.62, 1.0, 0.12)
    p.color((0.85, 0.85, 0.8))
    p.circle(0.66, 0.46, 0.08)
    p.color(GOLD)
    p.circle(0.66, 0.46, 0.05)


def _throne(p):
    p.color(GOLD)
    p.rrect(0.14, 0.56, 0.72, 0.36, 0.1)
    p.color(_shade(GOLD, -0.2))
    p.rrect(0.12, 0.1, 0.18, 0.56, 0.05)
    p.rrect(0.70, 0.1, 0.18, 0.56, 0.05)
    p.color((0.55, 0.12, 0.32))
    p.rrect(0.28, 0.12, 0.44, 0.5, 0.06)
    p.color((0.9, 0.25, 0.3))
    p.circle(0.5, 0.78, 0.06)


def _rug(p):
    p.color(RED, 0.92)
    p.rect(0.04, 0.04, 0.92, 0.92)
    p.color(GOLD, 0.85)
    p.frame(0.1, 0.1, 0.8, 0.8, 0.025)
    p.line([0.5, 0.24, 0.76, 0.5, 0.5, 0.76, 0.24, 0.5], 0.025, close=True)


def _chest(p):
    p.color(WOOD)
    p.rrect(0.16, 0.2, 0.68, 0.52, 0.08)
    p.color(WOOD_DARK)
    p.rect(0.16, 0.5, 0.68, 0.06)
    p.color(GOLD)
    p.rect(0.45, 0.4, 0.1, 0.14)


def _crate(p):
    p.color(WOOD_LIGHT)
    p.rect(0.18, 0.18, 0.64, 0.64)
    p.color(WOOD_DARK)
    p.frame(0.18, 0.18, 0.64, 0.64, 0.035)
    p.line([0.2, 0.2, 0.8, 0.8], 0.03)
    p.line([0.2, 0.8, 0.8, 0.2], 0.03)


def _barrel(p):
    p.color(WOOD)
    p.circle(0.5, 0.5, 0.32)
    p.color(WOOD_DARK)
    p.ring(0.5, 0.5, 0.24)
    p.color(_shade(WOOD, 0.12))
    p.circle(0.5, 0.5, 0.14)


def _sarcophagus(p):
    p.color(STONE_DARK)
    p.rrect(0.2, 0.05, 0.6, 0.9, 0.1)
    p.color(STONE)
    p.rrect(0.25, 0.1, 0.5, 0.8, 0.08)
    p.color(STONE_DARK)
    p.circle(0.5, 0.72, 0.08)
    p.line([0.5, 0.18, 0.5, 0.58], 0.03)
    p.line([0.38, 0.46, 0.62, 0.46], 0.03)


def _altar(p):
    p.color(STONE_DARK)
    p.rect(0.1, 0.2, 0.8, 0.52)
    p.color(STONE)
    p.rect(0.1, 0.6, 0.8, 0.12)
    p.color(RED)
    p.rect(0.4, 0.2, 0.2, 0.52)
    p.color(GOLD)
    for fx in (0.2, 0.8):
        p.rect(fx - 0.03, 0.72, 0.06, 0.12)
        p.color(FIRE_IN)
        p.circle(fx, 0.88, 0.04)
        p.color(GOLD)


def _statue(p):
    p.color(STONE_DARK)
    p.rect(0.2, 0.08, 0.6, 0.2)
    p.color(STONE)
    p.tri([0.3, 0.28, 0.7, 0.28, 0.5, 0.74])
    p.circle(0.5, 0.78, 0.12)
    p.color(_shade(STONE, 0.15))
    p.circle(0.46, 0.82, 0.04)


def _pillar(p):
    p.color(STONE_DARK)
    p.circle(0.5, 0.5, 0.36)
    p.color(STONE)
    p.circle(0.5, 0.5, 0.28)
    p.color(_shade(STONE, 0.18))
    p.circle(0.42, 0.58, 0.1)


def _flame(p, cx, cy, r):
    p.color(FIRE)
    p.circle(cx, cy, r)
    p.tri([cx - r, cy, cx + r, cy, cx, cy + r * 2.1])
    p.color(FIRE_IN)
    p.circle(cx, cy - r * 0.1, r * 0.55)


def _brazier(p):
    p.color(STONE_DARK)
    p.circle(0.5, 0.42, 0.3)
    p.color(METAL)
    p.ring(0.5, 0.42, 0.3, 0.04)
    _flame(p, 0.5, 0.42, 0.18)


def _fountain(p):
    p.color(STONE)
    p.circle(0.5, 0.5, 0.44)
    p.color(WATER)
    p.circle(0.5, 0.5, 0.34)
    p.color(STONE_DARK)
    p.circle(0.5, 0.5, 0.1)
    p.color((0.85, 0.95, 1.0), 0.8)
    p.ring(0.5, 0.5, 0.2, 0.02)


def _weapon_rack(p):
    p.color(WOOD_DARK)
    p.rect(0.08, 0.2, 0.84, 0.1)
    p.rect(0.08, 0.66, 0.84, 0.08)
    p.color(METAL)
    for fx in (0.24, 0.42, 0.6, 0.78):
        p.line([fx, 0.18, fx, 0.82], 0.035)
        p.tri([fx - 0.04, 0.82, fx + 0.04, 0.82, fx, 0.92])
    p.color(WOOD)
    p.rect(0.2, 0.36, 0.62, 0.05)


def _cauldron(p):
    p.color((0.14, 0.14, 0.16))
    p.circle(0.5, 0.48, 0.36)
    p.color(METAL)
    p.ring(0.5, 0.48, 0.36, 0.035)
    p.color((0.35, 0.8, 0.35))
    p.circle(0.5, 0.48, 0.26)
    p.color((0.65, 0.95, 0.55))
    p.circle(0.42, 0.54, 0.06)
    p.circle(0.6, 0.42, 0.04)


def _cage(p):
    p.color((0.1, 0.1, 0.12), 0.35)
    p.rect(0.12, 0.12, 0.76, 0.76)
    p.color(METAL)
    p.frame(0.12, 0.12, 0.76, 0.76, 0.035)
    for fx in (0.28, 0.44, 0.6, 0.74):
        p.line([fx, 0.12, fx, 0.88], 0.025)


def _campfire(p):
    p.color(STONE_DARK)
    for fx, fy in ((0.5, 0.14), (0.82, 0.32), (0.82, 0.66), (0.5, 0.86), (0.18, 0.66), (0.18, 0.32)):
        p.circle(fx, fy, 0.08)
    p.color(WOOD_DARK)
    p.line([0.28, 0.3, 0.72, 0.62], 0.06)
    p.line([0.28, 0.62, 0.72, 0.3], 0.06)
    _flame(p, 0.5, 0.42, 0.16)


def _tree(p):
    Color(0, 0, 0, 0.25)
    p.circle(0.54, 0.44, 0.42)
    p.color(WOOD_DARK)
    p.circle(0.5, 0.5, 0.1)
    p.color(LEAF_DARK)
    p.circle(0.5, 0.52, 0.44)
    p.color(LEAF)
    p.circle(0.46, 0.56, 0.36)
    p.color(_shade(LEAF, 0.14))
    p.circle(0.38, 0.64, 0.14)
    p.circle(0.6, 0.66, 0.08)


def _rock(p):
    p.color(STONE_DARK)
    p.ellipse(0.12, 0.14, 0.76, 0.62)
    p.color(STONE)
    p.ellipse(0.18, 0.28, 0.58, 0.44)
    p.color(_shade(STONE, 0.16))
    p.ellipse(0.28, 0.48, 0.24, 0.16)


def _bush(p):
    for (fx, fy, fr), rgb in zip(((0.34, 0.4, 0.2), (0.62, 0.38, 0.2), (0.48, 0.6, 0.22), (0.5, 0.42, 0.16)),
                                 (LEAF_DARK, LEAF_DARK, LEAF, _shade(LEAF, 0.1))):
        p.color(rgb, 0.92)
        p.circle(fx, fy, fr)


def _stairs(p):
    for i in range(5):
        p.color(_shade(STONE, -0.05 - i * 0.07))
        p.rect(0.08, 0.08 + i * 0.168, 0.84, 0.168)
    p.color(STONE_DARK)
    p.frame(0.08, 0.08, 0.84, 0.84, 0.025)


def _lever(p):
    p.color(STONE_DARK)
    p.rrect(0.3, 0.16, 0.4, 0.22, 0.05)
    p.color(METAL)
    p.line([0.5, 0.3, 0.72, 0.78], 0.045)
    p.color((0.85, 0.2, 0.2))
    p.circle(0.72, 0.8, 0.08)


def _bones(p):
    p.color(BONE)
    p.line([0.22, 0.26, 0.6, 0.46], 0.045)
    p.line([0.3, 0.52, 0.66, 0.24], 0.045)
    p.circle(0.66, 0.66, 0.13)
    p.color((0.15, 0.13, 0.12))
    p.circle(0.62, 0.68, 0.03)
    p.circle(0.71, 0.68, 0.03)


def _trap(p, sprung=False):
    metal = _shade(METAL, -0.25) if sprung else METAL
    if not sprung:
        p.color((0.9, 0.2, 0.25), 0.22)
        p.rect(0.06, 0.06, 0.88, 0.88)
        p.color((0.95, 0.3, 0.3), 0.9)
        p.frame(0.06, 0.06, 0.88, 0.88, 0.02)
    p.color(metal)
    p.ring(0.5, 0.5, 0.26 if not sprung else 0.18, 0.035)
    spikes = 6
    for i in range(spikes):
        fx = 0.3 + i * 0.4 / (spikes - 1)
        if sprung:
            p.tri([fx - 0.03, 0.5, fx + 0.03, 0.5, fx, 0.58])
        else:
            p.tri([fx - 0.03, 0.62, fx + 0.03, 0.62, fx, 0.72])
            p.tri([fx - 0.03, 0.38, fx + 0.03, 0.38, fx, 0.28])


def _default(p):
    p.color(WOOD)
    p.rrect(0.2, 0.2, 0.6, 0.6, 0.1)


DRAW = {
    'table': _table, 'chair': _chair, 'bed': _bed, 'bookcase': _bookcase, 'counter': _counter,
    'throne': _throne, 'rug': _rug, 'chest': _chest, 'crate': _crate, 'barrel': _barrel,
    'sarcophagus': _sarcophagus, 'altar': _altar, 'statue': _statue, 'pillar': _pillar, 'brazier': _brazier,
    'fountain': _fountain, 'weapon_rack': _weapon_rack, 'cauldron': _cauldron, 'cage': _cage,
    'campfire': _campfire, 'tree': _tree, 'rock': _rock, 'bush': _bush, 'stairs': _stairs, 'lever': _lever,
    'bones': _bones, 'trap': _trap, 'trap_sprung': lambda p: _trap(p, sprung=True),
}
_NO_SHADOW = ('rug', 'stairs', 'trap', 'trap_sprung', 'bones', 'bush', 'tree', 'counter', 'pillar', 'fountain')


def draw_prop(kind, x, y, size):
    """Zeichnet einen Gegenstand in das Feld mit linker unterer Ecke (x, y) und Kantenlänge size."""
    key = item_key(kind)
    pen = _Pen(x, y, size)
    if key not in _NO_SHADOW and item_blocks(key):
        pen.shadow()
    DRAW.get(key, _default)(pen)


def draw_mimic_hint(x, y, size):
    """Rote Markierung für Mimics (nur in der Ansicht der Spielleitung)."""
    Color(0.95, 0.25, 0.3, 0.95)
    Line(rounded_rectangle=(x + size * 0.06, y + size * 0.06, size * 0.88, size * 0.88, size * 0.14),
         width=max(1.0, size * 0.035))
