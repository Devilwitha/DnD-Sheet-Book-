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


def _stone_face(p):
    """Steinfratze mit tiefschwarzem Mund (Kugel der Vernichtung, core/traps.py)."""
    p.color(STONE_DARK)
    p.rrect(0.14, 0.1, 0.72, 0.8, 0.14)
    p.color(STONE)
    p.rrect(0.19, 0.15, 0.62, 0.7, 0.12)
    p.color(_shade(STONE, -0.35))
    p.tri([0.28, 0.66, 0.44, 0.62, 0.3, 0.74])  # Brauen
    p.tri([0.72, 0.66, 0.56, 0.62, 0.7, 0.74])
    p.circle(0.37, 0.58, 0.05)
    p.circle(0.63, 0.58, 0.05)
    p.color((0.02, 0.02, 0.03))
    p.circle(0.5, 0.33, 0.14)  # der Mund
    p.color((0.35, 0.15, 0.45), 0.6)
    p.ring(0.5, 0.33, 0.15, 0.02)


def _wheel(p, cx, cy, r):
    p.color(WOOD_DARK)
    p.circle(cx, cy, r)
    p.color(WOOD_LIGHT)
    p.ring(cx, cy, r * 0.7, 0.02)
    p.color(METAL)
    p.circle(cx, cy, r * 0.25)


def _ballista(p):
    """Balliste: Bock mit gespanntem Bogen und Bolzen (core/siege.py)."""
    p.color(WOOD_DARK)
    p.rect(0.44, 0.12, 0.12, 0.62)  # Schaft
    p.color(WOOD)
    p.rect(0.3, 0.12, 0.4, 0.1)  # Fuß
    p.line([0.12, 0.5, 0.5, 0.72, 0.88, 0.5], width=0.045)  # Bogen
    p.color(BONE, 0.9)
    p.line([0.12, 0.5, 0.5, 0.36, 0.88, 0.5], width=0.015)  # Sehne
    p.color(METAL)
    p.rect(0.48, 0.36, 0.04, 0.5)  # Bolzen
    p.tri([0.44, 0.86, 0.56, 0.86, 0.5, 0.95])


def _cannon(p):
    """Kanone: schweres Eisenrohr auf zwei Rädern."""
    p.color(_shade(METAL, -0.45))
    p.rrect(0.16, 0.42, 0.66, 0.24, 0.1)
    p.color(_shade(METAL, -0.2))
    p.rrect(0.2, 0.48, 0.58, 0.1, 0.05)
    p.color((0.05, 0.05, 0.06))
    p.circle(0.82, 0.54, 0.07)  # Mündung
    _wheel(p, 0.32, 0.3, 0.15)
    _wheel(p, 0.62, 0.3, 0.15)


def _mangonel(p):
    """Mangonel: Holzrahmen mit Wurfarm und Schale."""
    p.color(WOOD_DARK)
    p.rect(0.14, 0.14, 0.72, 0.1)
    p.rect(0.2, 0.14, 0.08, 0.42)
    p.rect(0.72, 0.14, 0.08, 0.42)
    p.color(WOOD)
    p.rect(0.18, 0.5, 0.64, 0.07)  # Querbalken
    p.line([0.5, 0.2, 0.34, 0.86], width=0.05)  # Wurfarm
    p.color(WOOD_LIGHT)
    p.circle(0.33, 0.86, 0.09)  # Schale
    p.color(STONE)
    p.circle(0.33, 0.88, 0.055)


def _trebuchet(p):
    """Tribok: hohes Gestell, langer Balken, Gegengewicht."""
    p.color(WOOD_DARK)
    p.tri([0.2, 0.1, 0.5, 0.7, 0.36, 0.1])
    p.tri([0.8, 0.1, 0.5, 0.7, 0.64, 0.1])
    p.rect(0.14, 0.08, 0.72, 0.07)
    p.color(WOOD)
    p.line([0.14, 0.9, 0.78, 0.56], width=0.045)  # Balken
    p.color(STONE_DARK)
    p.rrect(0.7, 0.34, 0.18, 0.2, 0.04)  # Gegengewicht
    p.color(BONE, 0.9)
    p.line([0.14, 0.9, 0.12, 0.72], width=0.012)  # Schlinge
    p.color(STONE)
    p.circle(0.12, 0.7, 0.05)


def _hanging_cauldron(p):
    """Hängender Kessel über einem Tor: Ketten, schwarzer Kessel, Glut."""
    p.color(METAL, 0.85)
    p.line([0.2, 0.92, 0.38, 0.62], width=0.015)
    p.line([0.8, 0.92, 0.62, 0.62], width=0.015)
    p.color(_shade(METAL, -0.55))
    p.ellipse(0.24, 0.2, 0.52, 0.46)
    p.color(_shade(METAL, -0.35))
    p.ellipse(0.28, 0.54, 0.44, 0.12)
    p.color(FIRE, 0.85)
    p.ellipse(0.32, 0.56, 0.36, 0.08)  # siedendes Öl
    p.color(FIRE_IN, 0.7)
    p.circle(0.44, 0.6, 0.025)


def _ram(p):
    """Rammbock: schwerer Stamm mit Eisenkopf auf Rädern."""
    p.color(WOOD)
    p.rrect(0.1, 0.44, 0.66, 0.2, 0.06)
    p.color(WOOD_DARK)
    p.rect(0.26, 0.44, 0.03, 0.2)
    p.rect(0.5, 0.44, 0.03, 0.2)
    p.color(_shade(METAL, -0.3))
    p.rrect(0.72, 0.4, 0.18, 0.28, 0.05)  # Eisenkopf
    _wheel(p, 0.26, 0.3, 0.12)
    _wheel(p, 0.58, 0.3, 0.12)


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


def _start(p):
    """Startfeld der Helden: blauer Kreis mit Fahne (nur die Spielleitung sieht es)."""
    blue = (0.30, 0.64, 1.0)
    p.color(blue, 0.18)
    p.circle(0.5, 0.5, 0.42)
    p.color(blue, 0.95)
    p.ring(0.5, 0.5, 0.4, 0.035)
    p.color(_shade(WOOD, 0.1))
    p.line([0.42, 0.24, 0.42, 0.78], 0.04)
    p.color(blue)
    p.tri([0.44, 0.78, 0.44, 0.52, 0.72, 0.65])


# -- Weitere Möbel, Werkstatt, Lager und Natur ----------------------------------------------
CLOTH = (0.72, 0.62, 0.42)
PINE = (0.16, 0.40, 0.26)
CRYSTAL = (0.56, 0.42, 0.92)


def _shelf(p):
    """Wandregal mit Flaschen, Töpfen und Bündeln."""
    p.color(WOOD_DARK)
    p.rect(0.06, 0.22, 0.88, 0.56)
    p.color(WOOD_LIGHT)
    for fy in (0.24, 0.48, 0.72):
        p.rect(0.06, fy, 0.88, 0.05)
    for fx, rgb in ((0.16, (0.35, 0.65, 0.45)), (0.3, (0.75, 0.3, 0.3)), (0.44, (0.4, 0.5, 0.85))):
        p.color(rgb)
        p.rrect(fx, 0.29, 0.09, 0.16, 0.03)
    p.color(_shade(STONE, 0.1))
    p.circle(0.68, 0.36, 0.07)
    p.color(CLOTH)
    p.rrect(0.2, 0.53, 0.2, 0.14, 0.04)
    p.color((0.9, 0.85, 0.6))
    p.rect(0.56, 0.53, 0.06, 0.15)
    p.rect(0.66, 0.53, 0.06, 0.12)
    p.color((0.75, 0.3, 0.3))
    p.rect(0.76, 0.53, 0.06, 0.14)


def _bench(p):
    p.color(WOOD)
    p.rrect(0.04, 0.36, 0.92, 0.28, 0.05)
    p.color(_shade(WOOD, 0.12))
    p.line([0.06, 0.5, 0.94, 0.5], 0.015)
    p.color(WOOD_DARK)
    for fx in (0.1, 0.84):
        p.rect(fx, 0.34, 0.06, 0.32)


def _wardrobe(p):
    p.color(WOOD_DARK)
    p.rrect(0.1, 0.16, 0.8, 0.68, 0.04)
    p.color(WOOD)
    p.rect(0.14, 0.2, 0.35, 0.6)
    p.rect(0.51, 0.2, 0.35, 0.6)
    p.color(GOLD)
    p.circle(0.45, 0.5, 0.025)
    p.circle(0.55, 0.5, 0.025)


def _desk(p):
    p.color(WOOD)
    p.rrect(0.06, 0.24, 0.88, 0.52, 0.04)
    p.color((0.94, 0.9, 0.78))
    p.rect(0.18, 0.36, 0.26, 0.3)
    p.color((0.3, 0.26, 0.24))
    for fy in (0.42, 0.5, 0.58):
        p.line([0.22, fy, 0.4, fy], 0.008)
    p.color((0.12, 0.12, 0.16))
    p.circle(0.66, 0.6, 0.05)
    p.color((0.95, 0.95, 0.95))
    p.line([0.66, 0.6, 0.8, 0.74], 0.012)
    p.color((0.95, 0.88, 0.6))
    p.rect(0.74, 0.32, 0.06, 0.12)
    p.color(FIRE_IN)
    p.circle(0.77, 0.47, 0.025)


def _stool(p):
    p.color(WOOD)
    p.circle(0.5, 0.5, 0.2)
    p.color(_shade(WOOD, 0.12))
    p.ring(0.5, 0.5, 0.13, 0.015)


def _round_table(p):
    p.color(_shade(WOOD, 0.05))
    p.circle(0.5, 0.5, 0.38)
    p.color(_shade(WOOD, 0.16))
    p.ring(0.5, 0.5, 0.32, 0.015)
    p.color((0.85, 0.85, 0.8))
    p.circle(0.42, 0.56, 0.07)
    p.color(WOOD_DARK)
    p.circle(0.6, 0.44, 0.05)


def _candelabra(p):
    p.color(GOLD)
    p.circle(0.5, 0.5, 0.12)
    p.line([0.24, 0.5, 0.76, 0.5], 0.03)
    p.line([0.5, 0.24, 0.5, 0.76], 0.03)
    for fx, fy in ((0.24, 0.5), (0.76, 0.5), (0.5, 0.24), (0.5, 0.76), (0.5, 0.5)):
        p.color((0.96, 0.92, 0.8))
        p.circle(fx, fy, 0.05)
        p.color(FIRE_IN)
        p.circle(fx, fy, 0.025)


def _sack(p):
    for fx, fy, r in ((0.36, 0.38, 0.2), (0.64, 0.4, 0.18), (0.5, 0.62, 0.18)):
        p.color(_shade(CLOTH, -0.08))
        p.circle(fx, fy, r)
        p.color(CLOTH)
        p.circle(fx - 0.03, fy + 0.03, r * 0.72)
        p.color(_shade(CLOTH, -0.3))
        p.circle(fx, fy + r * 0.75, 0.03)


def _loot(p):
    """Beutehaufen besiegter Gegner: Münzen, Beutel und eine Klinge."""
    p.color((0, 0, 0), 0.25)
    p.ellipse(0.14, 0.18, 0.72, 0.5)
    p.color(CLOTH)
    p.circle(0.38, 0.46, 0.15)
    p.color(_shade(CLOTH, -0.3))
    p.circle(0.38, 0.6, 0.03)
    p.color(METAL)
    p.line([0.5, 0.26, 0.84, 0.6], 0.035)
    p.color(WOOD_DARK)
    p.line([0.5, 0.26, 0.44, 0.2], 0.05)
    for fx, fy in ((0.58, 0.44), (0.66, 0.36), (0.3, 0.26), (0.7, 0.24), (0.52, 0.56)):
        p.color(_shade(GOLD, -0.18))
        p.circle(fx, fy, 0.06)
        p.color(GOLD)
        p.circle(fx - 0.01, fy + 0.01, 0.045)


def _anvil(p):
    p.color(STONE_DARK)
    p.rect(0.36, 0.16, 0.28, 0.3)
    p.color((0.24, 0.24, 0.28))
    p.rrect(0.18, 0.46, 0.56, 0.2, 0.04)
    p.tri([0.74, 0.46, 0.74, 0.66, 0.9, 0.6])
    p.color(_shade(METAL, -0.1))
    p.rect(0.2, 0.6, 0.52, 0.05)


def _forge(p):
    p.color(STONE_DARK)
    p.rrect(0.08, 0.12, 0.84, 0.76, 0.08)
    p.color(STONE)
    p.rrect(0.14, 0.18, 0.72, 0.64, 0.06)
    p.color((0.2, 0.1, 0.06))
    p.rect(0.24, 0.3, 0.52, 0.36)
    p.color(FIRE)
    p.rect(0.28, 0.34, 0.44, 0.28)
    p.color(FIRE_IN)
    for fx in (0.36, 0.5, 0.62):
        p.circle(fx, 0.44, 0.05)


def _cart(p):
    p.color(WOOD_DARK)
    p.line([0.5, 0.86, 0.5, 0.98], 0.04)
    p.color(WOOD)
    p.rect(0.2, 0.14, 0.6, 0.7)
    p.color(WOOD_DARK)
    p.frame(0.2, 0.14, 0.6, 0.7, 0.025)
    for fy in (0.33, 0.52, 0.7):
        p.line([0.2, fy, 0.8, fy], 0.012)
    p.color((0.18, 0.14, 0.12))
    for fx in (0.12, 0.8):
        p.rect(fx, 0.3, 0.08, 0.26)


def _hay(p):
    p.color((0.78, 0.66, 0.3))
    p.rrect(0.12, 0.2, 0.76, 0.6, 0.1)
    p.color((0.9, 0.8, 0.42))
    for fy in (0.32, 0.46, 0.6, 0.72):
        p.line([0.16, fy, 0.84, fy + 0.02], 0.012)
    p.color(WOOD_DARK)
    p.line([0.38, 0.2, 0.38, 0.8], 0.02)
    p.line([0.62, 0.2, 0.62, 0.8], 0.02)


def _market_stall(p):
    p.color(WOOD)
    p.rect(0.06, 0.18, 0.88, 0.3)
    for i in range(6):
        p.color((0.85, 0.25, 0.25) if i % 2 == 0 else (0.95, 0.92, 0.85))
        p.rect(0.04 + i * 0.153, 0.5, 0.153, 0.42)
    p.color((0.4, 0.7, 0.3))
    p.circle(0.24, 0.32, 0.07)
    p.color((0.9, 0.55, 0.2))
    p.circle(0.44, 0.32, 0.07)
    p.color((0.8, 0.2, 0.25))
    p.circle(0.64, 0.32, 0.07)


def _banner(p):
    p.color(WOOD_DARK)
    p.line([0.2, 0.86, 0.8, 0.86], 0.04)
    p.color(RED)
    p.rect(0.3, 0.26, 0.4, 0.58)
    p.tri([0.3, 0.26, 0.5, 0.26, 0.3, 0.12])
    p.tri([0.5, 0.26, 0.7, 0.26, 0.7, 0.12])
    p.color(GOLD)
    p.circle(0.5, 0.58, 0.1)
    p.frame(0.33, 0.3, 0.34, 0.52, 0.015)


def _wall_torch(p):
    p.color(METAL)
    p.rect(0.42, 0.74, 0.16, 0.08)
    p.color(WOOD_DARK)
    p.line([0.5, 0.3, 0.5, 0.74], 0.05)
    _flame(p, 0.5, 0.26, 0.11)
    Color(1.0, 0.75, 0.3, 0.12)
    p.circle(0.5, 0.3, 0.46)


def _tent(p):
    p.color(_shade(CLOTH, -0.15))
    p.tri([0.06, 0.12, 0.94, 0.12, 0.5, 0.92])
    p.color(CLOTH)
    p.tri([0.5, 0.12, 0.94, 0.12, 0.5, 0.92])
    p.color((0.2, 0.15, 0.1))
    p.tri([0.42, 0.12, 0.58, 0.12, 0.5, 0.4])
    p.color(WOOD_DARK)
    p.line([0.5, 0.92, 0.5, 0.98], 0.03)


def _grave(p):
    p.color((0.32, 0.24, 0.16))
    p.rrect(0.24, 0.1, 0.52, 0.5, 0.06)
    p.color(STONE_DARK)
    p.rrect(0.28, 0.58, 0.44, 0.34, 0.16)
    p.color(STONE)
    p.rrect(0.32, 0.62, 0.36, 0.26, 0.14)
    p.color(STONE_DARK)
    p.line([0.5, 0.66, 0.5, 0.84], 0.02)
    p.line([0.43, 0.77, 0.57, 0.77], 0.02)


def _pine(p):
    Color(0, 0, 0, 0.25)
    p.circle(0.54, 0.44, 0.4)
    for r, shade in ((0.44, -0.06), (0.32, 0.0), (0.2, 0.08)):
        p.color(_shade(PINE, shade))
        p.tri([0.5 - r, 0.5 - r * 0.7, 0.5 + r, 0.5 - r * 0.7, 0.5, 0.5 + r * 1.05])
    p.color(_shade(PINE, 0.18))
    p.circle(0.5, 0.56, 0.04)


def _dead_tree(p):
    Color(0, 0, 0, 0.2)
    p.circle(0.54, 0.44, 0.3)
    p.color((0.36, 0.3, 0.26))
    p.circle(0.5, 0.5, 0.1)
    for pts in ([0.5, 0.5, 0.14, 0.8], [0.5, 0.5, 0.86, 0.76], [0.5, 0.5, 0.8, 0.18], [0.5, 0.5, 0.2, 0.2],
                [0.3, 0.68, 0.36, 0.92], [0.7, 0.66, 0.94, 0.56]):
        p.line(pts, 0.03)


def _stump(p):
    p.color(WOOD_DARK)
    p.circle(0.5, 0.48, 0.26)
    p.color(WOOD_LIGHT)
    p.circle(0.5, 0.48, 0.2)
    p.color(WOOD)
    p.ring(0.5, 0.48, 0.12, 0.012)
    p.ring(0.5, 0.48, 0.06, 0.012)
    p.color(LEAF)
    p.circle(0.74, 0.32, 0.06)


def _flowers(p):
    p.color(LEAF, 0.9)
    for fx, fy in ((0.24, 0.3), (0.5, 0.22), (0.76, 0.34), (0.34, 0.62), (0.64, 0.7), (0.5, 0.46)):
        p.circle(fx, fy, 0.07)
    for (fx, fy), rgb in zip(((0.26, 0.34), (0.52, 0.26), (0.74, 0.38), (0.36, 0.66), (0.62, 0.74), (0.5, 0.5)),
                             ((0.95, 0.85, 0.3), (0.9, 0.35, 0.45), (0.95, 0.95, 0.95), (0.7, 0.45, 0.9),
                              (0.95, 0.6, 0.25), (0.9, 0.35, 0.45))):
        p.color(rgb)
        p.circle(fx, fy, 0.045)


def _tall_grass(p):
    for i, fx in enumerate((0.14, 0.24, 0.34, 0.44, 0.54, 0.64, 0.74, 0.84)):
        p.color(_shade(LEAF, 0.12 if i % 2 else 0.0), 0.95)
        lean = 0.06 if i % 3 else -0.06
        p.line([fx, 0.14 + (i % 2) * 0.1, fx + lean, 0.78 - (i % 3) * 0.08], 0.025)
        p.line([fx + 0.03, 0.2, fx - lean, 0.62], 0.02)


def _mushrooms(p):
    for fx, fy, r, rgb in ((0.34, 0.38, 0.14, (0.8, 0.22, 0.2)), (0.64, 0.56, 0.11, (0.85, 0.6, 0.3)),
                           (0.6, 0.28, 0.08, (0.8, 0.22, 0.2))):
        p.color((0.92, 0.88, 0.78))
        p.rect(fx - r * 0.3, fy - r * 1.1, r * 0.6, r)
        p.color(rgb)
        p.circle(fx, fy, r)
        p.color((0.98, 0.96, 0.9))
        p.circle(fx - r * 0.35, fy + r * 0.25, r * 0.2)
        p.circle(fx + r * 0.3, fy - r * 0.1, r * 0.16)


def _log(p):
    p.color(WOOD_DARK)
    p.rrect(0.06, 0.34, 0.84, 0.32, 0.16)
    p.color(WOOD)
    p.line([0.12, 0.44, 0.82, 0.44], 0.012)
    p.line([0.16, 0.56, 0.76, 0.56], 0.012)
    p.color(WOOD_LIGHT)
    p.ellipse(0.8, 0.34, 0.14, 0.32)
    p.color(WOOD)
    p.ellipse(0.835, 0.42, 0.07, 0.16)


def _reeds(p):
    p.color(WATER, 0.35)
    p.ellipse(0.08, 0.08, 0.84, 0.5)
    for i, fx in enumerate((0.2, 0.32, 0.44, 0.56, 0.68, 0.8)):
        p.color((0.42, 0.56, 0.28))
        p.line([fx, 0.22, fx + (0.04 if i % 2 else -0.03), 0.86 - (i % 3) * 0.08], 0.022)
        p.color((0.45, 0.3, 0.18))
        p.rrect(fx - 0.025 + (0.04 if i % 2 else -0.03), 0.66 - (i % 3) * 0.08, 0.05, 0.14, 0.025)


def _stalagmite(p):
    p.color(STONE_DARK)
    p.circle(0.5, 0.36, 0.26)
    p.tri([0.26, 0.34, 0.74, 0.34, 0.5, 0.92])
    p.color(STONE)
    p.tri([0.36, 0.34, 0.6, 0.34, 0.48, 0.82])
    p.color(_shade(STONE_DARK, -0.05))
    p.circle(0.24, 0.24, 0.1)
    p.circle(0.76, 0.22, 0.08)


def _crystals(p):
    p.color(STONE_DARK)
    p.ellipse(0.18, 0.14, 0.64, 0.26)
    for x0, w, h, shade in ((0.24, 0.16, 0.5, -0.1), (0.4, 0.2, 0.7, 0.05), (0.58, 0.16, 0.46, -0.04)):
        p.color(_shade(CRYSTAL, shade))
        p.tri([x0, 0.26, x0 + w, 0.26, x0 + w / 2, 0.26 + h])
        p.color(_shade(CRYSTAL, shade + 0.25), 0.8)
        p.tri([x0 + w / 2, 0.26, x0 + w, 0.26, x0 + w / 2, 0.26 + h])
    Color(0.7, 0.55, 1.0, 0.14)
    p.circle(0.5, 0.5, 0.46)


def _fence(p):
    p.color(WOOD_DARK)
    p.rect(0.0, 0.42, 1.0, 0.06)
    p.rect(0.0, 0.62, 1.0, 0.06)
    p.color(WOOD)
    for fx in (0.08, 0.5, 0.92):
        p.rect(fx - 0.05, 0.3, 0.1, 0.5)
        p.tri([fx - 0.05, 0.8, fx + 0.05, 0.8, fx, 0.88])


def _puddle(p):
    p.color(WATER, 0.55)
    p.ellipse(0.16, 0.2, 0.68, 0.48)
    p.ellipse(0.4, 0.5, 0.36, 0.28)
    p.color((0.85, 0.95, 1.0), 0.6)
    p.line([0.3, 0.44, 0.44, 0.48], 0.012)


def _well(p):
    p.color(STONE_DARK)
    p.circle(0.5, 0.5, 0.38)
    p.color(STONE)
    p.ring(0.5, 0.5, 0.32, 0.05)
    p.color((0.05, 0.08, 0.14))
    p.circle(0.5, 0.5, 0.24)
    p.color(WOOD_DARK)
    p.line([0.1, 0.5, 0.9, 0.5], 0.035)
    p.color(WOOD)
    p.rect(0.44, 0.44, 0.12, 0.12)


def _mold(p, base, spots):
    """Schimmelfleck: unregelmäßige Flecken in zwei Tönen."""
    p.color(base, 0.55)
    for fx, fy, r in ((0.36, 0.4, 0.2), (0.6, 0.56, 0.22), (0.56, 0.3, 0.15), (0.32, 0.64, 0.13)):
        p.circle(fx, fy, r)
    p.color(spots, 0.9)
    for fx, fy, r in ((0.4, 0.42, 0.06), (0.62, 0.6, 0.07), (0.54, 0.3, 0.05), (0.3, 0.66, 0.04), (0.7, 0.46, 0.04)):
        p.circle(fx, fy, r)


def _brown_mold(p):
    _mold(p, (0.45, 0.30, 0.16), (0.70, 0.52, 0.30))
    p.color((0.75, 0.9, 1.0), 0.7)  # Reif am Rand: er entzieht Wärme
    p.ring(0.5, 0.48, 0.4, 0.012)


def _yellow_mold(p):
    _mold(p, (0.78, 0.68, 0.16), (0.96, 0.90, 0.40))
    p.color((0.96, 0.92, 0.5), 0.5)  # Sporen
    for fx, fy in ((0.22, 0.8), (0.48, 0.86), (0.78, 0.78), (0.84, 0.3)):
        p.circle(fx, fy, 0.025)


def _green_slime(p):
    p.color((0.35, 0.80, 0.25), 0.6)
    p.ellipse(0.14, 0.52, 0.72, 0.36)
    for fx, length in ((0.3, 0.28), (0.5, 0.4), (0.68, 0.22)):  # Tropfen von der Decke
        p.rect(fx - 0.03, 0.6 - length, 0.06, length)
        p.circle(fx, 0.6 - length, 0.05)
    p.color((0.75, 1.0, 0.6), 0.7)
    p.circle(0.38, 0.74, 0.04)


def _webs(p):
    p.color((0.92, 0.92, 0.96), 0.75)
    for a in ((0.06, 0.06, 0.94, 0.94), (0.06, 0.94, 0.94, 0.06), (0.5, 0.04, 0.5, 0.96), (0.04, 0.5, 0.96, 0.5)):
        p.line(list(a), 0.01)
    for r in (0.12, 0.24, 0.36):
        p.ring(0.5, 0.5, r, 0.008)


DRAW = {
    'table': _table, 'chair': _chair, 'bed': _bed, 'bookcase': _bookcase, 'counter': _counter,
    'throne': _throne, 'rug': _rug, 'chest': _chest, 'crate': _crate, 'barrel': _barrel,
    'sarcophagus': _sarcophagus, 'altar': _altar, 'statue': _statue, 'pillar': _pillar, 'brazier': _brazier,
    'fountain': _fountain, 'weapon_rack': _weapon_rack, 'cauldron': _cauldron, 'cage': _cage,
    'campfire': _campfire, 'tree': _tree, 'rock': _rock, 'bush': _bush, 'stairs': _stairs, 'lever': _lever,
    'bones': _bones, 'trap': _trap, 'trap_sprung': lambda p: _trap(p, sprung=True), 'start': _start,
    'shelf': _shelf, 'bench': _bench, 'wardrobe': _wardrobe, 'desk': _desk, 'stool': _stool,
    'round_table': _round_table, 'candelabra': _candelabra, 'sack': _sack, 'loot': _loot, 'anvil': _anvil,
    'forge': _forge, 'cart': _cart, 'hay': _hay, 'market_stall': _market_stall, 'banner': _banner,
    'wall_torch': _wall_torch, 'tent': _tent, 'grave': _grave, 'pine': _pine, 'dead_tree': _dead_tree,
    'stump': _stump, 'flowers': _flowers, 'tall_grass': _tall_grass, 'mushrooms': _mushrooms, 'log': _log,
    'reeds': _reeds, 'stalagmite': _stalagmite, 'crystals': _crystals, 'fence': _fence, 'puddle': _puddle,
    'well': _well, 'stone_face': _stone_face, 'ballista': _ballista, 'cannon': _cannon, 'mangonel': _mangonel,
    'trebuchet': _trebuchet, 'hanging_cauldron': _hanging_cauldron, 'ram': _ram,
    'brown_mold': _brown_mold, 'yellow_mold': _yellow_mold, 'green_slime': _green_slime, 'webs': _webs,
}
_NO_SHADOW = ('rug', 'stairs', 'trap', 'trap_sprung', 'start', 'bones', 'bush', 'tree', 'counter', 'pillar', 'fountain',
              'loot', 'pine', 'dead_tree', 'flowers', 'tall_grass', 'mushrooms', 'reeds', 'puddle', 'wall_torch',
              'crystals', 'fence', 'well', 'sack', 'stool', 'candelabra', 'brown_mold', 'yellow_mold', 'green_slime',
              'webs')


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
