"""Charakterbilder in 256 × 256 Pixeln (Pillow, ohne Kivy), in sieben Stilen.

Jedes Teil (Kopf, Haare, Kleidung, Schmuck …) wird als Maske gezeichnet und mit
einer kleinen Farbrampe schattiert: fünf Töne vom tiefen Schatten bis zum
Glanzlicht. Das Licht kommt von links oben. Zum Schluss bekommt die Figur eine
dunkle Umrisslinie.

``portrait(look, profile, ...)`` erwartet ein bereinigtes Aussehen
(core/appearance.normalize) und das Rassen- oder Gegnerprofil; Mimik,
Verletzungsstufe, Blickrichtung und Bildnummer wie bei
core/appearance.render_face.

Stile (``style``, in den Optionen wählbar):
- „pixel“ (Standard): harte Farbstufen mit ins Blaue verschobenen Schatten und dunklen Kanten, danach auf
  85 × 85 große Pixel gerastert (je 3 × 3 Bildpunkte; feine dunkle Linien und helle Punkte bleiben erhalten)
  mit einem Umriss von einem Pixel, wie Pixelbilder der 16-Bit-Zeit.
- „realistisch“: fließende Übergänge statt Stufen, natürliche Farben, feiner, weicher Umriss, glatte Kanten.
- „zeichnung“: Cel-Shading wie in einem Zeichentrick: ein Grundton und ein klarer Schatten, kräftige Farben,
  größerer Kopf, große Augen mit Glanzlichtern, brauner Umriss, glatte Kanten.
- „skizze“: Bleistift auf Papier: Konturen, Schraffur je nach Helligkeit und ein Hauch der Farben.
- „buntglas“: Kirchenfenster: leuchtende Glasstücke (Licht, Grund, Schatten; Kleidung und Haare zusätzlich in
  unregelmäßige Zellen geteilt) in Bleifassung; das Gesicht ist ein Stück mit aufgemalten Zügen.
- „neon“: Leuchtreklame: die Kanten aller Teile als Leuchtröhren in deren Farbe, fast schwarze Flächen, ein Schein
  um die ganze Figur.
- „aquarell“: Lasuren mit Wasserrand, Pigmentkorn und Papierweiß, zarte Sepialinien; die Farbe liegt etwas neben
  der Vorzeichnung, franst am Rand aus und läuft nach unten ins Papier aus.
Alle Stile zeichnen dieselben Teile; der Stil ändert Farbrampe, Schattierung, Raster, Umriss, Proportionen
und die Nachbearbeitung. Während ``portrait()`` läuft, gilt der Stil für den aufrufenden Thread.
"""
import colorsys
import math
import random
import threading
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

S = 256
_AFFINE = Image.Transform.AFFINE
_BILINEAR = Image.Resampling.BILINEAR

OUTLINE = (21, 16, 28)
WHITE = (246, 243, 236)
DARK = (30, 22, 34)
BONE = (230, 224, 207)
STEEL = (128, 138, 158)
LINEN = (214, 200, 170)
LIP = (156, 50, 62)
BLOOD = (179, 18, 28)
BLOOD_DARK = (110, 10, 16)
BRUISE = (106, 58, 122)
HEAL_GLOW = (111, 224, 140)
HEAL_CORE = (234, 255, 234)
PALE = (172, 176, 166)
GREY = (150, 158, 170)
GEMS = ((214, 52, 72), (60, 120, 220), (60, 180, 110), (150, 80, 210))

STYLES = ('pixel', 'realistisch', 'zeichnung', 'skizze', 'buntglas', 'neon', 'aquarell')
_RIMS = ('pixel', 'zeichnung', 'neon')  # Stile mit dunkler Kante um jedes Teil
_CURRENT = threading.local()


def _style():
    """Stil des Bildes, das dieser Thread gerade zeichnet (außerhalb von portrait() immer „pixel“)."""
    return getattr(_CURRENT, 'style', 'pixel')


def _c(value):
    value = str(value).lstrip('#')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _mul(color, factor):
    return tuple(max(0, min(255, int(round(v * factor)))) for v in color)


def _rgba(color):
    return (int(color[0]), int(color[1]), int(color[2]), 255)


def ramp(color):
    """Fünf Töne einer Farbe: tief, Schatten, Grund, Licht, Glanz. Schatten kühler, Lichter wärmer.

    Im Stil „zeichnung“ kräftiger mit warmen Schatten, im Stil „realistisch“ mit natürlichen Schatten."""
    return _ramp(tuple(int(v) for v in color[:3]), _style())


def _vivid(color, saturation=1.18, value=1.07):
    """Kräftiger und etwas heller, gleicher Farbton."""
    h, s, v = colorsys.rgb_to_hsv(*(c / 255.0 for c in color))
    return tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, min(1.0, s * saturation), min(1.0, v * value)))


@lru_cache(maxsize=1024)
def _ramp(color, style):
    if style in ('zeichnung', 'buntglas'):
        color = _vivid(color)
        deep = _mix(_mul(color, 0.52), (90, 40, 70), 0.2)
        shadow = _mix(_mul(color, 0.74), (150, 70, 110), 0.12)
        light = _mix(color, (255, 248, 230), 0.22)
        high = _mix(color, (255, 255, 245), 0.62)
    elif style in ('realistisch', 'aquarell'):
        deep = _mix(_mul(color, 0.46), (52, 30, 40), 0.16)
        shadow = _mix(_mul(color, 0.72), (104, 62, 70), 0.1)
        light = _mix(_mul(color, 1.06), (255, 240, 222), 0.14)
        high = _mix(color, (255, 250, 240), 0.45)
    else:
        deep = _mix(_mul(color, 0.42), (40, 24, 80), 0.3)
        shadow = _mix(_mul(color, 0.7), (60, 44, 112), 0.16)
        light = _mix(_mul(color, 1.1), (255, 238, 200), 0.2)
        high = _mix(color, (255, 250, 232), 0.6)
    return (deep, shadow, color, light, high)


# --------------------------------------------------------------------------
# Masken, Kurven und Raster

_B4 = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
DITHER = 15
# Stufengrenzen als Abstand vom Lichtpunkt (1.0 = Rand der Lichtellipse): Glanz, Licht, Grund, Schatten, dann tief.
_BANDS = {
    'matte': (0.0, 0.5, 0.95, 1.3),
    'skin': (0.0, 0.46, 0.97, 1.36),
    'hair': (0.13, 0.46, 0.9, 1.26),
    'shiny': (0.22, 0.5, 0.84, 1.12),
    'soft': (0.0, 0.66, 1.12, 1.6),
}
# Pixel: im Gesicht vor allem der Grundton, Licht nur oben an der Stirn, Schatten nur am Rand (sonst teilt
# eine harte Kante das Gesicht in eine helle und eine dunkle Hälfte).
_PIXEL_BANDS = dict(_BANDS, skin=(0.0, 0.3, 1.25, 1.65))
# Zeichnung: Grundton und ein klarer Schatten, Licht nur bei Metall und Augen (Haar bekommt statt eines hellen
# Flecks einen Glanzbogen, siehe _hair_front).
_CEL_BANDS = {
    'matte': (0.0, 0.0, 1.02, 9.0),
    'skin': (0.0, 0.0, 0.88, 9.0),
    'hair': (0.0, 0.0, 0.98, 9.0),
    'shiny': (0.24, 0.24, 0.9, 9.0),
    'soft': (0.0, 0.62, 1.25, 9.0),
}
# Buntglas: Licht, Grund und Schatten als eigene Glasstücke; die Haut ein einziges Stück (Gesichter sind auf
# Kirchenfenstern aufgemalt, nicht aus Stücken zusammengesetzt).
_GLASS_BANDS = {
    'matte': (0.0, 0.56, 1.08, 9.0),
    'skin': (0.0, 0.0, 9.0, 9.0),
    'hair': (0.0, 0.5, 1.02, 9.0),
    'shiny': (0.0, 0.48, 0.96, 9.0),
    'soft': (0.0, 0.66, 1.2, 9.0),
}
# Aquarell: Lasuren mit harten Rändern (Licht, Grund, Schatten); der Wasserrand liegt auf diesen Rändern.
_WASH_BANDS = {
    'matte': (0.0, 0.56, 1.06, 9.0),
    'skin': (0.0, 0.3, 1.0, 9.0),
    'hair': (0.0, 0.5, 1.0, 9.0),
    'shiny': (0.2, 0.5, 0.95, 9.0),
    'soft': (0.0, 0.66, 1.2, 9.0),
}
# Neon: nur der Grundton; die Kante jedes Teils wird zur Leuchtröhre.
_FLAT_BANDS = dict.fromkeys(_BANDS, (0.0, 0.0, 9.0, 9.0))
_STYLE_BANDS = {'pixel': _PIXEL_BANDS, 'zeichnung': _CEL_BANDS, 'buntglas': _GLASS_BANDS, 'neon': _FLAT_BANDS,
                'aquarell': _WASH_BANDS}


@lru_cache(maxsize=1)
def _radial():
    return Image.radial_gradient('L')


@lru_cache(maxsize=1)
def _bayer():
    img = Image.new('L', (S, S))
    img.putdata([_B4[(y % 4) * 4 + x % 4] * 2 * DITHER // 15 for y in range(S) for x in range(S)])
    return img


@lru_cache(maxsize=64)
def _pattern(density):
    """Gleichmäßig halb deckende Maske (Anteil ``density``): als Clip werden Linien und Flächen zum Schleier."""
    return Image.new('L', (S, S), int(round(min(1.0, max(0.0, density)) * 200)))


def _smooth_luts(colors, kind):
    """Fließender Verlauf durch die Töne (Stil „realistisch“): jeder Ton in der Mitte seiner Stufe."""
    l0, l1, l2, l3 = (t * 181 for t in _BANDS[kind])
    deep, shadow, base, light, high = colors
    stops = ([(0.0, high)] if l0 > 0 else []) + [((l0 + l1) / 2, light), ((l1 + l2) / 2, base),
                                                 ((l2 + l3) / 2, shadow), (l3 + (l3 - l2) / 2, deep)]
    table = []
    for v in range(256):
        if v <= stops[0][0]:
            table.append(stops[0][1])
            continue
        for (a, ca), (b, cb) in zip(stops, stops[1:]):
            if v <= b:
                table.append(_mix(ca, cb, (v - a) / (b - a)))
                break
        else:
            table.append(stops[-1][1])
    return tuple([c[i] for c in table] for i in range(3))


@lru_cache(maxsize=512)
def _luts(colors, kind, style='pixel'):
    if style in ('realistisch', 'skizze'):
        return _smooth_luts(colors, kind)
    bands = _STYLE_BANDS.get(style, _BANDS)
    limits = [t * 181 for t in bands[kind]]
    deep, shadow, base, light, high = colors
    table = []
    for v in range(256):
        if v < limits[0]:
            table.append(high)
        elif v < limits[1]:
            table.append(light)
        elif v < limits[2]:
            table.append(base)
        elif v < limits[3]:
            table.append(shadow)
        else:
            table.append(deep)
    return tuple([c[i] for c in table] for i in range(3))


_BINARY = [0] * 9 + [255] * 247
_THICK = [0] * 25 + [255] * 231


def blank():
    return Image.new('L', (S, S), 0)


def spline(points, steps=6, closed=True):
    """Catmull-Rom-Kurve durch die Punkte."""
    n = len(points)
    if n < 3:
        return [tuple(p) for p in points]
    out = []
    for i in range(n if closed else n - 1):
        if closed:
            p0, p1, p2, p3 = points[(i - 1) % n], points[i], points[(i + 1) % n], points[(i + 2) % n]
        else:
            p0, p1 = points[max(i - 1, 0)], points[i]
            p2, p3 = points[i + 1], points[min(i + 2, n - 1)]
        for step in range(steps):
            t = step / steps
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[k] + (p2[k] - p0[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * t3) for k in (0, 1)))
    if not closed:
        out.append(tuple(points[-1]))
    return out


def poly(points, smooth=True, steps=6):
    mask = blank()
    pts = spline(points, steps) if smooth else points
    if len(pts) >= 3:
        ImageDraw.Draw(mask).polygon([(round(x), round(y)) for x, y in pts], fill=255)
    return mask


def ellipse(cx, cy, rx, ry):
    mask = blank()
    ImageDraw.Draw(mask).ellipse((round(cx - rx), round(cy - ry), round(cx + rx), round(cy + ry)), fill=255)
    return mask


def rect(x0, y0, x1, y1):
    mask = blank()
    ImageDraw.Draw(mask).rectangle((round(x0), round(y0), round(x1), round(y1)), fill=255)
    return mask


def lines(paths, width, smooth=True):
    mask = blank()
    draw = ImageDraw.Draw(mask)
    for path in paths:
        pts = spline(path, 5, closed=False) if smooth and len(path) > 2 else path
        draw.line([(round(x), round(y)) for x, y in pts], fill=255, width=max(1, int(round(width))))
    return mask


def union(*masks):
    out = None
    for mask in masks:
        if mask is None:
            continue
        out = mask if out is None else ImageChops.lighter(out, mask)
    return out if out is not None else blank()


def inter(a, b):
    return ImageChops.darker(a, b)


def minus(a, b):
    return ImageChops.subtract(a, b)


def shift(mask, dx, dy):
    out = blank()
    out.paste(mask, (int(round(dx)), int(round(dy))))
    return out


def tapered(points, w0, w1, steps=6):
    """Umriss eines Strichs, der von Breite w0 auf w1 ausläuft (Hörner, Zöpfe, Federn)."""
    path = spline(points, steps, closed=False)
    n = len(path)
    left, right = [], []
    for i, (x, y) in enumerate(path):
        ax, ay = path[max(i - 1, 0)]
        bx, by = path[min(i + 1, n - 1)]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        w = (w0 + (w1 - w0) * i / max(1, n - 1)) / 2.0
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    return left + right[::-1]


class Painter:
    def __init__(self):
        self.img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        self.style = _style()

    def shade(self, mask, colors, kind='matte', light=(0.3, 0.24), reach=1.16, rim=True, box=None):
        """Maske mit einer Farbrampe schattieren (Licht von links oben): harte Stufen (Pixel), Grundton und ein
        Schatten (Zeichnung) oder fließend (Realistisch, Skizze). Dunkle Kanten je Teil im Pixelstil und in der
        Zeichnung; im realistischen Stil dunkeln die Ränder jedes Teils sanft ab, damit es rund wirkt."""
        bbox = mask.getbbox()
        if not bbox:
            return
        gx0, gy0, gx1, gy1 = box or bbox
        w, h = max(2.0, gx1 - gx0), max(2.0, gy1 - gy0)
        lx, ly = gx0 + w * light[0], gy0 + h * light[1]
        rx = max(1.0, w * max(light[0], 1 - light[0]) / reach)
        ry = max(1.0, h * max(light[1], 1 - light[1]) / reach)
        x0, y0, x1, y1 = bbox
        k = 128.0
        grad = _radial().transform((x1 - x0, y1 - y0), _AFFINE,
                                   (k / rx, 0, k + (x0 - lx) * k / rx, 0, k / ry, k + (y0 - ly) * k / ry),
                                   resample=_BILINEAR, fillcolor=255)
        luts = _luts(tuple(tuple(c) for c in colors), kind, self.style)
        rgb = Image.merge('RGB', [grad.point(lut) for lut in luts])
        self.img.paste(rgb, (x0, y0), mask.crop(bbox))
        if self.style == 'realistisch':
            self.volume(mask, colors[0], bbox)
        if rim and self.style in _RIMS:
            # Im Pixelstil dunkler, damit die Linie die Rasterung übersteht (wie die Umrisse in Pixelbildern);
            # bei Neon im Farbton des Teils, denn aus der Kante wird eine Leuchtröhre in dieser Farbe.
            if self.style == 'pixel':
                self.rim(mask, _mix(colors[0], OUTLINE, 0.45))
            else:
                self.rim(mask, _mul(colors[2], 0.4) if self.style == 'neon' else colors[0])

    def volume(self, mask, color, bbox):
        """Ränder eines Teils weich abdunkeln, unten rechts stärker (Licht von links oben)."""
        x0, y0, x1, y1 = max(0, bbox[0] - 8), max(0, bbox[1] - 8), min(S, bbox[2] + 8), min(S, bbox[3] + 8)
        part = mask.crop((x0, y0, x1, y1))
        inner = ImageChops.offset(part.filter(ImageFilter.GaussianBlur(7)), -4, -4)
        edge = ImageChops.subtract(part, inner).point([int(v * 0.62) for v in range(256)])
        self.img.paste(_rgba(color), (x0, y0, x1, y1), edge)

    def rim(self, mask, color, px=1):
        bbox = mask.getbbox()
        if not bbox:
            return
        x0, y0, x1, y1 = max(0, bbox[0] - 2), max(0, bbox[1] - 2), min(S, bbox[2] + 2), min(S, bbox[3] + 2)
        part = mask.crop((x0, y0, x1, y1))
        edge = ImageChops.subtract(part, part.filter(ImageFilter.MinFilter(2 * px + 1)))
        self.img.paste(_rgba(color), (x0, y0, x1, y1), edge)

    def flat(self, mask, color):
        self.img.paste(_rgba(color), (0, 0, S, S), mask)

    def soft(self, mask, color, alpha, blur, clip=None):
        """Weicher Licht- oder Schattenfleck: unscharfe Maske, auf ``clip`` begrenzt (realistisch)."""
        blurred = mask.filter(ImageFilter.GaussianBlur(blur))
        if clip is not None:
            blurred = ImageChops.multiply(blurred, clip)
        self.blend(blurred, color, alpha)

    def blend(self, mask, color, alpha):
        self.img.paste(_rgba(color), (0, 0, S, S), mask.point([int(v * alpha) for v in range(256)]))

    def dither(self, mask, color, density):
        """Bartstoppeln, Wangenschatten, Leuchten: als zarter Farbschleier (Anteil ``density``)."""
        if density > 0:
            self.blend(mask, color, min(1.0, density * 0.8))

    def stroke(self, paths, color, width=2, clip=None, smooth=True):
        mask = lines(paths, width, smooth)
        self.flat(inter(mask, clip) if clip is not None else mask, color)

    def dots(self, points, color, size=2):
        mask = blank()
        draw = ImageDraw.Draw(mask)
        for x, y in points:
            draw.rectangle((round(x), round(y), round(x) + size - 1, round(y) + size - 1), fill=255)
        self.flat(mask, color)

    def alpha(self):
        return self.img.getchannel('A').point(_BINARY)

    def outline(self, color=OUTLINE):
        """Dunkle Umrisslinie um die Figur: in der Zeichnung braun, im realistischen Stil fein und halb deckend.
        Im Pixelstil, bei Buntglas, Neon und Aquarell entsteht der Umriss erst in der Nachbearbeitung."""
        if self.style in ('pixel', 'buntglas', 'neon', 'aquarell'):
            return
        alpha = self.alpha()
        if self.style == 'realistisch':
            wide = alpha.filter(ImageFilter.GaussianBlur(1.0)).point(_THICK)
            self.blend(ImageChops.subtract(wide, alpha), (44, 30, 34), 0.65)
            return
        if self.style == 'zeichnung':
            color = (70, 38, 44)
        wide = alpha.filter(ImageFilter.GaussianBlur(1.5)).point(_THICK)
        self.flat(ImageChops.subtract(wide, alpha), color)


# --------------------------------------------------------------------------
# Nachbearbeitung der Stile

def _smooth(img, soft=False):
    """Glatte Kanten: doppelt vergrößern, Treppenstufen mit einem Medianfilter runden, glatt verkleinern
    (vorher mit Alpha multipliziert, damit keine dunklen Säume entstehen). ``soft`` (realistisch): nur ein kleiner
    Median, damit Haarsträhnen und weiche Verläufe bleiben, dazu weich gezeichnet und leicht nachgeschärft."""
    big = img.convert('RGBa').resize((S * 2, S * 2), Image.Resampling.NEAREST)
    big = big.filter(ImageFilter.MedianFilter(3 if soft else 5))
    if soft:
        big = big.filter(ImageFilter.GaussianBlur(1.1))
    out = big.resize((S, S), Image.Resampling.LANCZOS).convert('RGBA')
    if soft:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=70, threshold=1))
    return out


# Pixelstil: so viele Bildpunkte je Seite ergeben ein Pixel (256 // 3 = 85 Pixel; beim Vergrößern wird eine
# Reihe und eine Spalte 4 Bildpunkte breit).
BLOCK = 3


def _pixelate(img, palette, block=BLOCK):
    """Pixelkunst: Mittelwert je Block (feine Linien werden zu Zwischentönen statt zu verschwinden), leicht
    nachgeschärft und ohne Dithering auf die Palette (ein Bild im Modus „P“) gebracht. Deckend ist ein Block ab
    halber Deckung. Dazu ein dunkler Umriss von einem Pixel; zurück auf 256 × 256 vergrößert."""
    n = S // block
    small = img.convert('RGBa').resize((n, n), Image.Resampling.BOX).convert('RGBA')
    sharp = small.convert('RGB').filter(ImageFilter.UnsharpMask(radius=1, percent=80, threshold=0))
    out = sharp.quantize(palette=palette, dither=Image.Dither.NONE).convert('RGBA')
    alpha = small.getchannel('A').point([0] * 128 + [255] * 128)
    out.putalpha(alpha)
    ring = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(3)), alpha)
    out.paste(_rgba(OUTLINE), (0, 0, n, n), ring)
    return out.resize((S, S), Image.Resampling.NEAREST)


@lru_cache(maxsize=1)
def _skin_noise():
    rng = random.Random(11)
    img = Image.new('L', (S, S))
    img.putdata([rng.randint(236, 255) for _ in range(S * S)])
    return img.filter(ImageFilter.GaussianBlur(0.6)).point(lambda v: min(255, v + 6))


def _grain_skin(img):
    """Feine, unregelmäßige Struktur wie Haut und Stoff (realistisch)."""
    rgb = ImageChops.multiply(img.convert('RGB'), Image.merge('RGB', [_skin_noise()] * 3))
    out = rgb.convert('RGBA')
    out.putalpha(img.getchannel('A'))
    return out


PAPER = (246, 244, 238)
GRAPHITE = (52, 50, 56)


@lru_cache(maxsize=8)
def _hatch(spacing, direction):
    """Schraffur: parallele Linien im Abstand ``spacing``, schräg nach rechts (1) oder links (-1) oben."""
    img = Image.new('L', (S, S))
    img.putdata([255 if (x + direction * y) % spacing == 0 else 0 for y in range(S) for x in range(S)])
    return img


@lru_cache(maxsize=1)
def _grain():
    """Gleichbleibendes Rauschen für den Bleistiftstrich (gleiches Bild bei jedem Aufruf)."""
    rng = random.Random(7)
    img = Image.new('L', (S, S))
    img.putdata([rng.randint(190, 255) for _ in range(S * S)])
    return img


def _band(lum, low, high):
    """Maske der Pixel mit Helligkeit in [low, high)."""
    return lum.point([255 if low <= v < high else 0 for v in range(256)])


def _sketch(img):
    """Bleistiftskizze aus dem fertig gezeichneten Bild: Striche, wo ein Bildpunkt deutlich dunkler ist als seine
    Umgebung (so wird jede Kante und jede feine Linie ein einzelner Strich, keine Doppellinie), Schraffur je nach
    Helligkeit, Papier mit einem Hauch der ursprünglichen Farben."""
    alpha = img.getchannel('A').point(_BINARY)
    rgb = img.convert('RGB')
    lum = rgb.convert('L')
    local = lum.filter(ImageFilter.BoxBlur(2))
    edges = ImageChops.darker(ImageChops.subtract(local, lum).point([0] * 8 + [255] * 248), alpha)
    dark = _band(lum, 0, 22)
    hatch = ImageChops.lighter(
        ImageChops.darker(_band(lum, 0, 100), _hatch(6, 1)),
        ImageChops.lighter(ImageChops.darker(_band(lum, 0, 65), _hatch(3, 1)),
                           ImageChops.darker(_band(lum, 0, 40), _hatch(5, -1))))
    hatch = ImageChops.multiply(hatch, Image.new('L', (S, S), 130))
    lines_ = ImageChops.lighter(ImageChops.lighter(edges, dark), hatch)
    pencil = ImageChops.multiply(ImageChops.darker(lines_, alpha), _grain())
    paper = Image.blend(Image.new('RGB', (S, S), PAPER), rgb, 0.18)
    paper.paste(GRAPHITE, (0, 0, S, S), pencil)
    out = paper.convert('RGBA')
    out.putalpha(alpha)
    return out


_ANY = [0] + [255] * 255


def _lines(rgb, threshold):
    """Maske der Bildpunkte, die deutlich dunkler sind als ihre Umgebung (Kanten, Pupillen, feine Linien)."""
    lum = rgb.convert('L')
    return ImageChops.subtract(lum.filter(ImageFilter.BoxBlur(2)), lum).point([0] * threshold + [255] * (256 - threshold))


def _seams(index):
    """Grenzen zwischen Flächen verschiedener Nummer (Bild im Modus „L“ mit einer Nummer je Fläche)."""
    return ImageChops.subtract(index.filter(ImageFilter.MaxFilter(3)), index.filter(ImageFilter.MinFilter(3))).point(_ANY)


LEAD = (36, 34, 40)
GRISAILLE = (58, 34, 28)
SEPIA = (84, 56, 40)


@lru_cache(maxsize=1)
def _glass_cells(cell=34):
    """Unregelmäßige Glasstücke (Voronoi-Zellen um verschobene Gitterpunkte, immer dieselben): ihre Grenzen als
    Maske und je Stück eine etwas andere Helligkeit. In halber Auflösung berechnet, dann vergrößert."""
    rng = random.Random(5)
    half, c = S // 2, cell / 2.0
    n = int(half // c) + 2
    seeds = {(gx, gy): ((gx + rng.uniform(0.15, 0.85)) * c, (gy + rng.uniform(0.15, 0.85)) * c)
             for gy in range(-1, n + 1) for gx in range(-1, n + 1)}
    number = {key: i for i, key in enumerate(seeds)}
    shade = {key: rng.randint(206, 255) for key in seeds}
    labels, tints = [], []
    for y in range(half):
        gy = int(y // c)
        for x in range(half):
            gx = int(x // c)
            best, found = 1e9, None
            for key in ((gx - 1, gy - 1), (gx, gy - 1), (gx + 1, gy - 1), (gx - 1, gy), (gx, gy), (gx + 1, gy),
                        (gx - 1, gy + 1), (gx, gy + 1), (gx + 1, gy + 1)):
                sx, sy = seeds[key]
                d = (sx - x) ** 2 + (sy - y) ** 2
                if d < best:
                    best, found = d, key
            labels.append(number[found] % 251)
            tints.append(shade[found])
    index, tint = Image.new('L', (half, half)), Image.new('L', (half, half))
    index.putdata(labels)
    tint.putdata(tints)
    border = _seams(index).resize((S, S), _BILINEAR).filter(ImageFilter.GaussianBlur(0.8)).point(
        [0] * 70 + [255] * 186)
    return border, tint.resize((S, S), Image.Resampling.NEAREST)


def _glass(img, skin):
    """Kirchenfenster: kräftige, durchscheinende Glasstücke in Bleifassung. Flächen verschiedener Farbe werden zu
    Stücken, große Flächen (Kleidung, Haare) zusätzlich in unregelmäßige Zellen geteilt. Das Gesicht ist wie auf
    echten Fenstern ein einziges Stück: Augen, Brauen und Mund sind dunkel aufgemalt."""
    alpha = img.getchannel('A').point(_BINARY)
    rgb = img.convert('RGB')
    face = skin.filter(ImageFilter.MinFilter(5))
    simple = rgb.filter(ImageFilter.MedianFilter(7))
    found = simple.quantize(colors=20, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    seams = ImageChops.subtract(_seams(Image.frombytes('L', found.size, found.tobytes())), face)
    border, tint = _glass_cells()
    wide = alpha.filter(ImageFilter.MinFilter(15)).filter(ImageFilter.MaxFilter(15))  # ohne schmale Teile
    pieces = ImageChops.subtract(wide, skin.filter(ImageFilter.MaxFilter(5)))
    seams = ImageChops.lighter(seams, ImageChops.darker(border, pieces))
    frame = ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(5)), alpha.filter(ImageFilter.MinFilter(3)))
    lead = ImageChops.lighter(ImageChops.darker(seams, alpha), frame)
    lead = lead.filter(ImageFilter.GaussianBlur(0.7)).point([max(0, min(255, (v - 100) * 3)) for v in range(256)])
    coarse, _fine = _granulation()
    mottle = ImageChops.multiply(tint, coarse.point([214 + v * 41 // 255 for v in range(256)]))
    glass = ImageEnhance.Brightness(ImageEnhance.Color(rgb).enhance(1.5)).enhance(1.12)
    glass = ImageChops.multiply(glass, Image.merge('RGB', [mottle] * 3))
    pillow = lead.filter(ImageFilter.GaussianBlur(4)).point([255 - v * 9 // 20 for v in range(256)])
    glass = ImageChops.multiply(glass, Image.merge('RGB', [pillow] * 3))
    paint = ImageChops.darker(_lines(rgb, 12), alpha).filter(ImageFilter.GaussianBlur(0.5))
    glass.paste(GRISAILLE, (0, 0, S, S), paint)
    glass.paste(LEAD, (0, 0, S, S), lead)
    shine = ImageChops.subtract(lead, shift(lead, 1, 1)).point([v * 2 // 5 for v in range(256)])
    glass.paste((150, 150, 160), (0, 0, S, S), shine)  # Glanz an der Oberkante des Bleis
    out = glass.convert('RGBA')
    out.putalpha(ImageChops.lighter(alpha, frame))
    return out


NEON_DARK = (12, 10, 26)


def _neon(img):
    """Leuchtreklame: jede Kante und jede feine Linie leuchtet in der kräftigen Farbe ihres Teils, die Flächen
    bleiben fast schwarz mit einem Hauch Farbe, ringsum ein farbiger Schein."""
    alpha = img.getchannel('A').point(_BINARY)
    rgb = img.convert('RGB')
    tubes = ImageChops.lighter(ImageChops.darker(_lines(rgb, 10), alpha),
                               ImageChops.subtract(alpha.filter(ImageFilter.MaxFilter(3)), alpha))
    hue, sat, _value = rgb.filter(ImageFilter.MaxFilter(3)).convert('HSV').split()  # Farbe neben der Kante
    sat = sat.point([min(255, v * 3 // 2 + 40) for v in range(256)])
    color = Image.merge('HSV', (hue, sat, Image.new('L', (S, S), 255))).convert('RGB')
    tube = Image.new('RGB', (S, S))
    tube.paste(color, (0, 0, S, S), tubes)
    glow = ImageChops.add(tube.filter(ImageFilter.GaussianBlur(2)), tube.filter(ImageFilter.GaussianBlur(7)))
    body = Image.new('RGB', (S, S))
    body.paste(Image.blend(Image.new('RGB', (S, S), NEON_DARK), rgb, 0.14), (0, 0, S, S), alpha)
    lit = ImageChops.screen(ImageChops.add(body, glow), tube)
    hot = tubes.filter(ImageFilter.GaussianBlur(0.6)).point([0] * 150 + [150] * 106)
    lit.paste((255, 255, 255), (0, 0, S, S), hot)
    strength = ImageChops.lighter(ImageChops.lighter(*glow.split()[:2]), glow.getchannel('B'))
    alpha = ImageChops.lighter(alpha, strength.point([min(255, v * 3 // 2) for v in range(256)]))
    return Image.merge('RGBa', (*lit.split(), alpha)).convert('RGBA')


@lru_cache(maxsize=1)
def _granulation():
    """Papierkorn und Pigmentflecken (immer dieselben): grob (Wolken) und fein (Korn)."""
    rng = random.Random(23)
    coarse = Image.new('L', (24, 24))
    coarse.putdata([rng.randint(0, 255) for _ in range(24 * 24)])
    fine = Image.new('L', (S, S))
    fine.putdata([rng.randint(0, 255) for _ in range(S * S)])
    return coarse.resize((S, S), Image.Resampling.BICUBIC), fine.filter(ImageFilter.GaussianBlur(0.7))


def _watercolor(img):
    """Aquarell: helle, durchscheinende Lasuren (Licht, Grund und Schatten als eigene Schichten), die etwas neben
    der Vorzeichnung liegen, mit dunklerem Wasserrand, wolkigem Pigment und Papierkorn; Glanzlichter bleiben
    Papier. Zarte Sepialinien für Gesicht und Kanten; der Rand der Figur franst aus, nach unten läuft die Farbe
    ins Papier aus."""
    alpha = img.getchannel('A').point(_BINARY)
    rgb = img.convert('RGB')
    coarse, fine = _granulation()
    base = img.convert('RGBa').filter(ImageFilter.GaussianBlur(3)).convert('RGB')
    base.paste(rgb, (0, 0, S, S), alpha)
    wash = Image.new('RGB', (S, S), PAPER)
    wash.paste(base.filter(ImageFilter.MedianFilter(3)), (2, 1))  # Farbe etwas neben der Vorzeichnung
    found = wash.quantize(colors=24, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pools = _seams(Image.frombytes('L', found.size, found.tobytes())).filter(ImageFilter.GaussianBlur(1.5))
    wash = Image.blend(ImageEnhance.Color(wash).enhance(1.3), Image.new('RGB', (S, S), PAPER), 0.2)
    lift = wash.convert('L').point([0] * 226 + [min(255, (v - 226) * 8) for v in range(226, 256)])
    wash.paste(PAPER, (0, 0, S, S), lift.filter(ImageFilter.GaussianBlur(1)))  # Glanzlichter: Papier
    pigment = ImageChops.multiply(coarse.point([214 + v * 41 // 255 for v in range(256)]),
                                  fine.point([232 + v * 23 // 255 for v in range(256)]))
    pigment = ImageChops.multiply(pigment, pools.point([255 - min(44, v // 3) for v in range(256)]))
    wash = ImageChops.multiply(wash, Image.merge('RGB', [pigment] * 3))
    ragged = ImageChops.subtract(shift(alpha, 2, 1).filter(ImageFilter.GaussianBlur(2.5)),
                                 coarse.point([v * 2 // 5 for v in range(256)]))
    ragged = ragged.point([max(0, min(255, (v - 56) * 8)) for v in range(256)])
    wave = coarse.crop((0, 120, S, 121)).resize((S, S))  # je Spalte gleich: welliger Pinselrand unten
    fade = ImageChops.subtract(Image.linear_gradient('L').resize((S, S)).point(
        [255 if v < 206 else max(0, 255 - (v - 206) * 9) for v in range(256)]), wave.point([v * 2 // 5 for v in range(256)]))
    paint = ImageChops.multiply(ragged, fade.point([min(255, v * 2) for v in range(256)]))
    rim = ImageChops.subtract(paint, paint.filter(ImageFilter.MinFilter(3))).filter(ImageFilter.GaussianBlur(0.8))
    wash = ImageChops.multiply(wash, Image.merge('RGB', [rim.point([255 - v // 4 for v in range(256)])] * 3))
    ink = ImageChops.darker(_lines(rgb, 34), alpha).filter(ImageFilter.GaussianBlur(0.35))
    ink = ImageChops.multiply(ink, fine.point([120 + v * 135 // 255 for v in range(256)]))
    ink = ImageChops.darker(ink, fade.filter(ImageFilter.GaussianBlur(4)))
    out = Image.new('RGB', (S, S), PAPER)
    out.paste(wash, (0, 0, S, S), paint)
    out.paste(SEPIA, (0, 0, S, S), ink.point([v * 3 // 4 for v in range(256)]))
    out = out.convert('RGBA')
    out.putalpha(ImageChops.lighter(paint, ink))
    return out


def _blush(p, geo, pal, head, strength):
    """Rosige Wangen (Zeichnung deutlich, realistisch leicht)."""
    color = _mix(pal.base, (232, 96, 108), 0.55)
    for side in (-1, 1):
        x, y = geo.F(side * 0.56, 0.5)
        p.blend(inter(ellipse(x, y, 0.2 * geo.rx, 0.1 * geo.ry), head), color, strength)


# --------------------------------------------------------------------------
# Kopfmaße

_HEAD_SIZES = {'normal': (44, 58, 104), 'breit': (50, 56, 106), 'rund': (47, 54, 108), 'klein': (40, 48, 116)}
# Wangen, Kieferwinkel (Höhe, Breite), Kinn (Höhe, Breite) in Kopfradien
_FACES = {
    'oval': (1.0, 0.78, 0.72, 1.2, 0.28),
    'rund': (1.05, 0.72, 0.9, 1.12, 0.44),
    'kantig': (1.0, 0.88, 0.94, 1.18, 0.52),
    'schmal': (0.93, 0.76, 0.68, 1.22, 0.24),
    'herz': (1.06, 0.64, 0.66, 1.22, 0.16),
}
_EYES = {  # Breite (Kopfbreite), Höhe (Kopfhöhe), äußere Ecke höher, Rundung oben, Unterlid
    'rund': (0.42, 0.21, 0.0, 0.85, 0.9),
    'mandel': (0.47, 0.18, 2.0, 1.2, 0.75),
    'schmal': (0.45, 0.12, 1.5, 1.1, 0.7),
    'gross': (0.49, 0.26, 0.0, 0.8, 0.95),
    'leuchtend': (0.47, 0.17, 2.0, 1.2, 0.75),
}
# Zeichnung: größerer, runderer Kopf und große, runde Augen.
_CEL_HEAD_SIZES = {'normal': (53, 62, 102), 'breit': (58, 60, 104), 'rund': (56, 59, 105), 'klein': (48, 54, 112)}
_CEL_EYES = {name: (w * 1.12, h * 1.55, lift * 0.5, upk * 0.85, min(1.0, lowk * 1.1))
             for name, (w, h, lift, upk, lowk) in _EYES.items()}


_PIXEL_EYES = {name: (w * 1.1, h * 1.3, lift, upk, lowk) for name, (w, h, lift, upk, lowk) in _EYES.items()}


# Realistisch: etwas größere Augen, damit Augenweiß und Iris bei dieser Bildgröße zu sehen sind.
_REAL_EYES = {name: (w * 1.08, h * 1.4, lift, upk, lowk) for name, (w, h, lift, upk, lowk) in _EYES.items()}


def _eye_table():
    return {'zeichnung': _CEL_EYES, 'pixel': _PIXEL_EYES, 'realistisch': _REAL_EYES}.get(_style(), _EYES)


class Geo:
    """Wo Kopf und Gesicht liegen. H() für den Kopf, F() für das Gesicht (bei Blickwendung weiter verschoben)."""

    def __init__(self, profile, look, glance=0):
        cel = _style() == 'zeichnung'
        sizes = _CEL_HEAD_SIZES if cel else _HEAD_SIZES
        rx, ry, cy = sizes.get(profile.get('head', 'normal'), sizes['normal'])
        self.rx, self.ry, self.cy = float(rx), float(ry), float(cy)
        snout = bool(profile.get('snout'))
        self.glance = glance
        self.cx = 128.0 + glance * 4
        self.fx = self.cx + glance * 5
        face = _FACES.get(look.get('face'), _FACES['oval'])
        if profile.get('face') in _FACES:
            face = _FACES[profile['face']]
        self.cheek, self.jaw_v, self.jaw_w, self.chin_v, self.chin_w = face
        self.kantig = face is _FACES['kantig']
        self.top = self.cy - self.ry
        if snout:
            self.chin_v = 1.34
        self.chin = self.cy + self.chin_v * self.ry
        self.eye_v = 0.04 if snout else 0.14
        self.eye_y = self.cy + self.eye_v * self.ry
        self.eye_u = 0.52 if snout else 0.45
        self.brow_v = self.eye_v - 0.22
        self.brow_y = self.cy + self.brow_v * self.ry
        self.nose_y = self.cy + 0.58 * self.ry
        self.mouth_y = self.cy + 0.86 * self.ry
        self.sw = {'breit': 1.08, 'klein': 0.92}.get(profile.get('head'), 1.0)
        self.snout = snout
        if cel and not snout:  # kürzeres, runderes Kinn; Augen tiefer und näher zusammen
            self.chin_v, self.chin_w, self.jaw_v = min(self.chin_v, 1.1), max(self.chin_w, 0.4), min(self.jaw_v, 0.8)
            self.chin = self.cy + self.chin_v * self.ry
            self.eye_v, self.eye_u = 0.24, 0.43
            self.eye_y = self.cy + self.eye_v * self.ry
            self.brow_v = self.eye_v - 0.3
            self.brow_y = self.cy + self.brow_v * self.ry
            self.nose_y = self.cy + 0.62 * self.ry
            self.mouth_y = self.cy + 0.84 * self.ry

    def H(self, u, v):
        return (self.cx + u * self.rx, self.cy + v * self.ry)

    def F(self, u, v):
        return (self.fx + u * self.rx, self.cy + v * self.ry)

    def hs(self, pts):
        return [self.H(u, v) for u, v in pts]

    def fs(self, pts):
        return [self.F(u, v) for u, v in pts]

    def mirror(self, pts):
        return [(-u, v) for u, v in pts]

    def head_points(self):
        c, jv, jw, chv, chw = self.cheek, self.jaw_v, self.jaw_w, self.chin_v, self.chin_w
        right = [(0.0, -1.0), (0.55, -0.86), (0.88, -0.5), (c, -0.02), (c * 0.98, 0.32)]
        if self.snout:
            chv = 1.34
            right = [(0.0, -1.0), (0.58, -0.88), (0.92, -0.52), (1.04, -0.08), (0.98, 0.3), (0.78, 0.62),
                     (0.58, 0.98), (0.46, 1.22), (0.26, chv)]
        elif self.kantig:
            right += [(jw, jv - 0.12), (jw * 0.97, jv + 0.02), (chw + 0.08, chv - 0.03), (chw, chv)]
        elif not self.snout:
            right += [(jw, jv), (chw, chv)]
        pts = right + [(-u, v) for u, v in reversed(right[1:])]
        out = []
        for u, v in pts:
            x, y = self.H(u, v)
            if v > 0:
                x += self.glance * 3 * min(1.0, v / chv)
            out.append((x, y))
        return out


class Pal:
    def __init__(self, look, profile, stage):
        skins = profile['skins']
        base = _c(skins[look.get('skin', 0) % len(skins)])
        pale = (0.0, 0.0, 0.0, 0.16, 0.3, 0.5)[stage]
        if pale:
            base = _mix(base, GREY if stage == 5 else PALE, pale)
        self.base = base
        self.skin = ramp(base)
        self.hair = ramp(_c(look.get('hair_color', '4a3222')))
        self.eye = ramp(_c(look.get('eyes', '3b6fc2')))
        self.cloth = ramp(_c(look.get('outfit_color', '7a2e2e')))
        self.metal = ramp(_c(look.get('metal') or 'e8b33c'))
        self.steel = ramp(STEEL)
        self.lip = ramp(_mix(_mul(base, 0.84), LIP, 0.4))
        self.lash = _mix(self.hair[0], DARK, 0.6)
        if profile.get('no_hair') and not profile.get('hair_style'):
            self.lash = _mix(self.skin[0], DARK, 0.4)
        if profile.get('no_hair') and not profile.get('hair_style'):
            self.brow = ramp(_mul(base, 0.62))
        else:
            self.brow = ramp(_mul(_c(look.get('hair_color', '4a3222')), 0.9))


# --------------------------------------------------------------------------
# Kleidung

def _shoulders(geo):
    pts = [(-110, 256), (-106, 232), (-92, 212), (-62, 199), (-30, 191), (0, 190), (30, 191), (62, 199),
           (92, 212), (106, 232), (110, 256)]
    return [(128 + x * geo.sw, y) for x, y in pts]


def _collar_opening(geo, look):
    kind = look.get('outfit')
    if kind in ('tunika', 'abenteurer'):
        return poly([(108, 186), (128, 214), (148, 186)], smooth=False)
    if kind == 'robe':
        return poly([(104, 186), (128, 224), (152, 186)], smooth=False)
    if kind == 'leder':
        return ellipse(128, 188, 22, 11)
    if kind == 'umhang':
        return poly([(112, 186), (128, 204), (144, 186)], smooth=False)
    return None


def _torso(p, geo, look, pal, profile, body):
    kind = look.get('outfit')
    cloth = pal.cloth
    if kind == 'platte':
        p.shade(body, pal.steel, 'shiny', light=(0.26, 0.08), reach=1.08)
    elif kind == 'kettenhemd':
        p.shade(body, pal.steel, 'matte', light=(0.26, 0.08), reach=1.08)
    elif kind == 'leder':
        p.shade(body, ramp(_mix(cloth[2], (122, 82, 48), 0.35)), 'matte', light=(0.28, 0.06), reach=1.05)
    else:
        p.shade(body, cloth, 'matte', light=(0.28, 0.06), reach=1.05)
    sw = geo.sw
    X = lambda x: 128 + x * sw  # noqa: E731
    if kind in ('tunika', 'abenteurer'):
        folds = [[(X(-40), 222), (X(-34), 240), (X(-36), 256)], [(X(36), 220), (X(30), 238), (X(34), 256)],
                 [(X(-76), 214), (X(-70), 236), (X(-74), 256)], [(X(74), 216), (X(80), 238), (X(76), 256)]]
        p.stroke(folds, cloth[1], 2, clip=body)
        p.stroke([[(x - 2, y) for x, y in fold] for fold in folds[:3]], cloth[3], 1, clip=body)
        swirl = []
        for side in (-1, 1):
            for dy in (0, 14):
                x0 = X(side * 28)
                swirl.append([(x0, 220 + dy), (x0 + side * 6, 216 + dy), (x0 + side * 10, 222 + dy),
                              (x0 + side * 5, 226 + dy), (x0 + side * 2, 222 + dy)])
        p.stroke(swirl, cloth[3], 1, clip=body)
        if kind == 'abenteurer':
            leather = ramp((116, 72, 42))
            for side in (-1, 1):
                strap = poly([(X(side * 40), 191), (X(side * 58), 195), (X(side * 60), 256), (X(side * 42), 256)],
                             smooth=False)
                strap = inter(strap, body)
                p.shade(strap, leather, 'matte', light=(0.3, 0.1))
                p.stroke([[(X(side * 45), 198), (X(side * 47), 256)], [(X(side * 55), 199), (X(side * 57), 256)]],
                         leather[3], 1, clip=inter(strap, _pattern(0.5)), smooth=False)
                bx, by = X(side * 50), 232
                ring = minus(rect(bx - 9, by - 8, bx + 9, by + 8), rect(bx - 5, by - 4, bx + 5, by + 4))
                p.shade(ring, pal.metal, 'shiny', light=(0.3, 0.2))
                p.flat(rect(bx - 1, by - 4, bx + 1, by + 4), pal.metal[1])
    elif kind == 'leder':
        dark = ramp(_mix(cloth[1], (70, 44, 26), 0.4))
        for s in (-1, 1):
            pad = poly([(X(s * 44), 198), (X(s * 70), 192), (X(s * 102), 204), (X(s * 116), 226), (X(s * 104), 236),
                        (X(s * 78), 226), (X(s * 52), 218)])
            p.shade(inter(pad, body), dark, 'matte', light=(0.3, 0.1))
            p.stroke([[(X(s * 54), 212), (X(s * 78), 220), (X(s * 102), 230)]], dark[3], 1, clip=pad)
        strap = poly([(X(-70), 198), (X(-56), 194), (X(62), 256), (X(40), 256)], smooth=False)
        p.shade(inter(strap, body), dark, 'matte')
        buckle = rect(X(8) - 7, 228, X(8) + 7, 241)
        p.shade(buckle, pal.metal, 'shiny')
        p.flat(rect(X(8) - 3, 232, X(8) + 3, 237), dark[0])
    elif kind == 'robe':
        p.stroke([[(X(-24), 200), (X(-30), 232), (X(-28), 256)], [(X(26), 200), (X(32), 230), (X(30), 256)]],
                 cloth[1], 2, clip=body)
    elif kind == 'platte':
        for s in (-1, 1):
            for i, (top, out) in enumerate(((196, 116), (210, 120))):
                plate = poly([(X(s * 40), top + 2), (X(s * 74), top - 6), (X(s * 106), top + 6), (X(s * out), top + 26),
                              (X(s * 96), top + 34), (X(s * 70), top + 24), (X(s * 44), top + 18)])
                p.shade(inter(plate, body), pal.steel, 'shiny', light=(0.35 if s < 0 else 0.25, 0.2))
            p.dots([(X(s * 62), 204), (X(s * 92), 212)], pal.steel[4], 2)
        tabard = poly([(X(-20), 214), (X(20), 214), (X(22), 256), (X(-22), 256)], smooth=False)
        p.shade(tabard, cloth, 'matte', light=(0.3, 0.1))
        p.stroke([[(X(-20), 214), (X(20), 214)]], pal.metal[2], 3)
        p.stroke([[(X(0), 196), (X(0), 212)]], pal.steel[4], 2)
    elif kind == 'umhang':
        shirt = poly([(X(-22), 192), (X(22), 192), (X(26), 256), (X(-26), 256)], smooth=False)
        p.shade(shirt, ramp(LINEN), 'matte', light=(0.3, 0.1))
        for s in (-1, 1):
            p.stroke([[(X(s * 24), 194), (X(s * 30), 226), (X(s * 28), 256)]], cloth[0], 2)
            fold = [[(X(s * 64), 200), (X(s * 74), 230), (X(s * 70), 256)]]
            p.stroke(fold, cloth[1], 2, clip=body)
    elif kind == 'kettenhemd':
        _chain(p, body, pal.steel)
        band = poly([(X(-60), 196), (X(60), 196), (X(56), 204), (X(-56), 204)], smooth=False)
        p.shade(inter(band, body), cloth, 'matte')
        surcoat = poly([(X(-30), 214), (X(30), 214), (X(34), 256), (X(-34), 256)], smooth=False)
        p.shade(surcoat, cloth, 'matte', light=(0.3, 0.1))
        p.stroke([[(X(-30), 214), (X(30), 214)]], pal.metal[2], 2)
    elif kind == 'wams':
        quilt = []
        for i in range(-12, 14):
            x = 128 + i * 14
            quilt.append([(x, 186), (x + 70, 256)])
            quilt.append([(x, 186), (x - 70, 256)])
        p.stroke(quilt, cloth[1], 1, clip=body, smooth=False)
        p.stroke([[(128, 196), (128, 256)]], cloth[0], 2)
        p.dots([(127, y) for y in range(204, 256, 12)], pal.metal[3], 3)
    elif kind == 'pelz':
        fur = ramp((150, 112, 76))
        pts = []
        for i in range(0, 25):
            x = -120 + i * 10
            y = 222 + (8 if i % 2 else 0) + int(10 * (abs(x) / 120.0) ** 2)
            pts.append((X(x), y))
        mantle = inter(poly([(0, 176)] + pts + [(256, 176)], smooth=False), body)
        p.shade(mantle, fur, 'matte', light=(0.3, 0.1))
        tufts = [[(x, y - 10), (x + 3, y - 2)] for x, y in pts[1:-1]] + \
                [[(x + 5, y - 22), (x + 8, y - 14)] for x, y in pts[1:-1]]
        p.stroke(tufts, fur[3], 2, clip=mantle, smooth=False)
        p.stroke([[(x - 3, y - 16), (x, y - 8)] for x, y in pts[1:-1]], fur[1], 2, clip=mantle, smooth=False)
        clasp = ellipse(128, 206, 7, 7)
        p.shade(clasp, ramp(BONE), 'shiny')
    elif kind == 'priester':
        for s in (-1, 1):
            stole = poly([(X(s * 12), 190), (X(s * 28), 190), (X(s * 30), 256), (X(s * 14), 256)], smooth=False)
            p.shade(stole, pal.metal, 'shiny', light=(0.3, 0.1))
            cx = X(s * 21)
            p.stroke([[(cx, 220), (cx, 236)], [(cx - 5, 226), (cx + 5, 226)]], pal.metal[0], 2, smooth=False)
    if profile.get('torn'):
        for x, y, w, h in ((80, 226, 18, 14), (162, 238, 22, 12), (118, 246, 14, 10)):
            hole = poly([(x, y), (x + w * 0.4, y - h * 0.4), (x + w, y), (x + w * 0.7, y + h * 0.5),
                         (x + w * 0.3, y + h * 0.4)], smooth=False)
            p.shade(inter(hole, body), pal.skin, 'skin')
        p.img.paste((0, 0, 0, 0), (0, 0, S, S), poly([(0, 250), (36, 254), (66, 247), (106, 256), (148, 248),
                                                       (188, 255), (226, 247), (256, 252), (256, 257), (0, 257)],
                                                      smooth=False))


def _chain(p, mask, colors):
    deep, shadow, base, light, high = colors
    rings = blank()
    holes = blank()
    draw_r, draw_h = ImageDraw.Draw(rings), ImageDraw.Draw(holes)
    for y in range(0, S, 5):
        off = 3 if (y // 5) % 2 else 0
        for x in range(-6 + off, S, 6):
            draw_r.point([(x, y), (x + 1, y)], fill=255)
            draw_h.point([(x + 1, y + 2), (x + 2, y + 2)], fill=255)
    p.flat(inter(rings, mask), light)
    p.flat(inter(holes, mask), deep)


def _outfit_front(p, geo, look, pal, neck):
    """Kragen und Halsteile, die über dem Hals liegen."""
    kind = look.get('outfit')
    cloth = pal.cloth
    cx = 128
    if kind in ('tunika', 'abenteurer'):
        p.stroke([[(106, 185), (128, 215), (150, 185)]], cloth[3], 4, smooth=False)
        p.stroke([[(110, 187), (128, 211), (146, 187)]], cloth[0], 1, smooth=False)
        lace = (78, 50, 32)
        half = lambda y: (214 - y) * 20.0 / 28.0  # noqa: E731
        cross = []
        for y in (191, 198, 205):
            cross += [[(cx - half(y), y), (cx + half(y + 6), y + 6)], [(cx + half(y), y), (cx - half(y + 6), y + 6)]]
        p.stroke(cross, lace, 2, smooth=False)
        p.stroke([[(cx, 211), (cx - 6, 208), (cx - 5, 214), (cx, 211), (cx + 6, 208), (cx + 5, 214), (cx, 211)],
                  [(cx - 1, 212), (cx - 4, 220)], [(cx + 1, 212), (cx + 4, 220)]], lace, 1, smooth=False)
    elif kind == 'robe':
        p.stroke([[(100, 184), (128, 226), (156, 184)]], pal.metal[2], 6, smooth=False)
        p.stroke([[(103, 186), (128, 222)]], pal.metal[4], 1, smooth=False)
        p.stroke([[(97, 186), (128, 230), (159, 186)]], pal.metal[0], 1, smooth=False)
    elif kind == 'leder':
        p.stroke([[(104, 184), (116, 196), (140, 196), (152, 184)]], cloth[0], 3)
    elif kind == 'platte':
        top = max(178, int(geo.chin) + 3)
        for i, w in enumerate((26, 36, 48)):
            y = top + i * 8
            lame = poly(tapered([(cx - w, y), (cx - w * 0.5, y + 6), (cx, y + 8), (cx + w * 0.5, y + 6),
                                 (cx + w, y)], 10, 10, 4), smooth=False)
            p.shade(lame, pal.steel, 'shiny', light=(0.32, 0.05), reach=1.0)
            p.dots([(cx - w + 4, y), (cx + w - 6, y)], pal.steel[4], 2)
    elif kind == 'umhang':
        for s in (-1, 1):
            collar = poly([(cx + s * 18, 196), (cx + s * 30, 168), (cx + s * 44, 172), (cx + s * 52, 200),
                           (cx + s * 30, 204)])
            p.shade(collar, cloth, 'matte', light=(0.3, 0.2))
        brooch = ellipse(cx, 198, 8, 8)
        p.shade(brooch, pal.metal, 'shiny')
        p.shade(ellipse(cx, 198, 3.5, 3.5), ramp(GEMS[0]), 'shiny', rim=False)
    elif kind == 'kettenhemd':
        top = max(176, int(geo.chin) + 2)
        coif = poly([(cx - 30, top), (cx + 30, top), (cx + 50, top + 22), (cx, top + 30), (cx - 50, top + 22)])
        p.shade(coif, pal.steel, 'matte', light=(0.3, 0.2))
        _chain(p, coif, pal.steel)
    elif kind == 'wams':
        band = poly([(cx - 28, 178), (cx + 28, 178), (cx + 34, 196), (cx - 34, 196)])
        p.shade(band, cloth, 'matte')
    elif kind == 'pelz':
        band = poly([(cx - 26, 182), (cx + 26, 182), (cx + 30, 198), (cx - 30, 198)])
        p.shade(band, pal.cloth, 'matte')
    elif kind == 'priester':
        band = poly([(cx - 24, 176), (cx + 24, 176), (cx + 28, 194), (cx - 28, 194)])
        p.shade(band, ramp((40, 36, 48)), 'matte')
        p.shade(rect(cx - 6, 182, cx + 6, 190), ramp(WHITE), 'soft')


# --------------------------------------------------------------------------
# Kopf und Gesicht

_EAR_SHAPES = {
    'rund': [(0.9, 0.0), (1.08, -0.04), (1.18, 0.12), (1.16, 0.36), (1.06, 0.52), (0.92, 0.56)],
    'spitz': [(0.9, 0.02), (1.14, -0.14), (1.46, -0.52), (1.32, -0.08), (1.22, 0.3), (1.08, 0.5), (0.92, 0.54)],
    'spitz_klein': [(0.9, 0.04), (1.1, -0.06), (1.25, -0.25), (1.2, 0.08), (1.14, 0.36), (1.02, 0.5),
                    (0.92, 0.52)],
    'lang': [(0.9, 0.04), (1.16, -0.1), (1.52, -0.55), (1.86, -0.98), (1.52, -0.3), (1.27, 0.18), (1.1, 0.46),
             (0.92, 0.52)],
    'riesig': [(0.86, -0.06), (1.3, -0.18), (1.9, -0.32), (2.32, -0.36), (2.02, 0.02), (1.6, 0.3), (1.2, 0.5),
               (0.9, 0.5)],
}


def _ears(p, geo, profile, pal):
    kind = profile.get('ears')
    s = pal.skin
    masks = []
    if kind == 'wolf':
        for side in (-1, 1):
            pts = geo.hs([(side * 0.3, -0.84), (side * 0.78, -1.58), (side * 0.98, -0.62)])
            ear = poly(pts, smooth=False)
            p.shade(ear, s, 'skin', light=(0.4, 0.2))
            inner = geo.hs([(side * 0.46, -0.86), (side * 0.78, -1.36), (side * 0.86, -0.74)])
            p.flat(poly(inner, smooth=False), s[0])
            masks.append(ear)
        return union(*masks)
    shape = _EAR_SHAPES.get(kind)
    if not shape:
        return None
    lobe_v = max(v for _u, v in shape)
    for side in (-1, 1):
        pts = geo.hs([(side * u * geo.cheek, v) for u, v in shape])
        ear = poly(pts)
        p.shade(ear, s, 'skin', light=(0.3 if side < 0 else 0.6, 0.3), reach=1.0)
        cu = sum(u for u, _v in shape) / len(shape)
        cv = sum(v for _u, v in shape) / len(shape)
        inner = geo.hs([(side * (cu + (u - cu) * 0.55) * geo.cheek + side * 0.03, cv + (v - cv) * 0.6)
                        for u, v in shape])
        p.flat(minus(poly(inner), shift(poly(inner), -side * 2, 2)), s[1])
        p.stroke([inner[1:-1]], s[0], 1)
        masks.append(ear)
    geo.lobes = [geo.H(side * (shape[-2][0] + 0.02) * geo.cheek, lobe_v - 0.02) for side in (-1, 1)]
    return union(*masks)


def _skin(p, geo, look, profile, pal, hide_ears, hair_mask=None):
    s = pal.skin
    nw = geo.rx * (0.5 if profile.get('head') == 'breit' else 0.42)
    top = geo.cy + 0.5 * geo.ry
    neck = poly([(geo.cx - nw, top), (geo.cx + nw, top), (128 + nw * 1.08, 192), (128 + nw * 1.6, 208),
                 (128 - nw * 1.6, 208), (128 - nw * 1.08, 192)], smooth=False)
    opening = _collar_opening(geo, look)
    neck = union(neck, opening)
    p.shade(neck, s, 'skin', light=(0.3, 0.0), reach=1.55)
    if opening is not None:
        p.shade(opening, s, 'skin', light=(0.3, 0.0), reach=1.3, rim=False)
    for side in (-1, 1):
        p.stroke([[(geo.cx + side * nw * 0.75, geo.chin - 4), (128 + side * nw * 0.2, 200)]], s[1], 1,
                 clip=inter(neck, _pattern(0.6)), smooth=False)
    head = poly(geo.head_points())
    cast = minus(inter(shift(head, 3, 9), neck), head)
    p.flat(cast, s[1])
    p.dither(minus(inter(shift(head, 3, 14), neck), union(head, cast)), s[1], 0.5)
    geo.lobes = []
    ears = None
    if not hide_ears and profile.get('ears'):
        ears = _ears(p, geo, profile, pal)
    elif not hide_ears and profile.get('snout'):  # Drachenblütige: Ohrschmuck an der Ohröffnung hinter dem Kiefer
        geo.lobes = [geo.H(side * 0.86, 0.1) for side in (-1, 1)]
    p.shade(head, s, 'skin', light=(0.34, 0.24), reach=1.1)
    _modelling(p, geo, pal, head, profile)
    if hair_mask is not None:
        p.flat(minus(inter(shift(hair_mask, 2, 5), head), hair_mask), s[1])
    if profile.get('scales'):
        _scales(p, geo, head, s)
    if profile.get('spots'):
        for u, v, r in ((-0.6, -0.5, 0.12), (0.5, -0.7, 0.1), (0.7, 0.2, 0.1), (-0.75, 0.3, 0.08), (0.2, -0.85, 0.07)):
            x, y = geo.H(u, v)
            p.dither(inter(ellipse(x, y, r * geo.rx, r * geo.ry), head), s[0], 0.7)
    if profile.get('fur'):
        tufts = []
        for side in (-1, 1):
            for i in range(6):
                v = -0.1 + i * 0.18
                u = side * (geo.cheek * 0.98 - 0.15 * (i / 5.0) ** 2)
                tufts.append(geo.hs([(u - side * 0.06, v - 0.06), (u + side * 0.12, v + 0.02),
                                     (u - side * 0.04, v + 0.1)]))
        fur = union(*[poly(t, smooth=False) for t in tufts])
        p.shade(fur, s, 'skin', light=(0.3, 0.2))
        head = union(head, fur)
    return union(neck, head, ears), head


def _modelling(p, geo, pal, head, profile):
    """Schattierung wie gemalt: Augenhöhlen, Wangenknochen, Wangenschatten, Falten, Kieferkante, Kinn."""
    s = pal.skin
    for side in (-1, 1):
        ex, ey = geo.F(side * geo.eye_u, geo.eye_v)
        socket = inter(ellipse(ex - side, ey - 0.05 * geo.ry, 0.3 * geo.rx, 0.15 * geo.ry), head)
        p.dither(socket, s[1], 0.25)
        p.flat(inter(socket, ellipse(ex - side * 0.27 * geo.rx, ey - 0.02 * geo.ry, 0.11 * geo.rx, 0.13 * geo.ry)),
               s[1])
    if not profile.get('snout'):
        hollow = inter(poly(geo.fs([(0.6, 0.44), (0.9, 0.34), (0.88, 0.66), (0.66, 0.66)])), head)
        p.flat(minus(hollow, shift(hollow, 0, -3)), s[1])
        p.dither(hollow, s[1], 0.5)
        p.flat(inter(poly(geo.fs([(-0.74, 0.36), (-0.44, 0.36), (-0.5, 0.42), (-0.74, 0.42)]), smooth=False), head),
               s[3])
        p.stroke([geo.fs([(0.25, 0.62), (0.33, 0.73), (0.33, 0.83)])], s[1], 1)
        p.stroke([geo.fs([(-0.25, 0.62), (-0.33, 0.73), (-0.33, 0.83)])], s[1], 1, clip=_pattern(0.5))
        x, y = geo.F(-0.05, geo.chin_v - 0.15)
        p.dither(inter(ellipse(x, y, 0.15 * geo.rx, 0.05 * geo.ry), head), s[3], 0.6)
    jaw = inter(minus(head, shift(head, 0, -5)), rect(0, geo.mouth_y + 2, S, S))
    p.dither(jaw, s[1], 0.5)
    p.flat(inter(minus(head, shift(head, 0, -2)), rect(0, geo.mouth_y + 4, S, S)), s[1])


def _scales(p, geo, head, s):
    """Schuppen als Bögen. Im Pixelstil und in der Skizze größer und nur am Rand des Kopfs angedeutet: feine,
    gleichmäßige Bögen würden dort zu Streifen."""
    coarse = p.style in ('pixel', 'skizze')
    dy, dx, w, h = (9, 12, 11, 7) if coarse else (6, 8, 7, 5)
    marks = blank()
    draw = ImageDraw.Draw(marks)
    for row, y in enumerate(range(int(geo.top), int(geo.chin) + dy, dy)):
        off = dx // 2 if row % 2 else 0
        for x in range(int(geo.cx - geo.rx * 1.2) + off, int(geo.cx + geo.rx * 1.2), dx):
            draw.arc((x, y, x + w, y + h), 30, 150, fill=255, width=2 if p.style == 'pixel' else 1)
    area = minus(head, ellipse(*geo.F(0, geo.eye_v), 0.8 * geo.rx, 0.2 * geo.ry))
    if coarse:
        area = minus(area, ellipse(*geo.H(0, 0.05), 0.62 * geo.rx, 0.8 * geo.ry))
    p.flat(inter(marks, area), _mix(s[1], s[2], 0.35))


def _eye_curves(geo, side, shape):
    eyes = _eye_table()
    w, h, lift, upk, lowk = eyes.get(shape, eyes['rund'])
    ex, ey = geo.F(side * geo.eye_u, geo.eye_v)
    w, h = w * geo.rx, h * geo.ry
    upper, lower = [], []
    for i in range(9):
        t = i / 8.0
        x = ex + side * (t - 0.5) * w
        bump = math.sin(math.pi * t)
        upper.append((x, ey - (h / 2.0) * bump ** upk - lift * t))
        lower.append((x, ey + (h / 2.0) * bump * lowk - lift * t * 0.5))
    return (ex, ey, w, h), upper, lower


def _eye(p, geo, look, profile, pal, side, mood, stage):
    (ex, ey, w, h), upper, lower = _eye_curves(geo, side, look.get('eye_shape'))
    lash = pal.lash
    s = pal.skin
    crease = [(x, y - 3) for x, y in upper[1:-1]]
    closed = mood == 'blink' or stage == 5
    if closed:
        sag = [(x, y + (ly - y) * 0.7) for (x, y), (_lx, ly) in zip(upper, lower)]
        p.flat(poly(upper + sag[::-1], smooth=False), s[1])
        p.stroke([sag], lash, 2)
        p.stroke([crease], s[1], 1)
        return
    if mood == 'pain':
        inner = ex - side * w / 2 + side * 3
        outer = ex + side * w / 2
        p.stroke([[(inner, ey), (outer, ey - h * 0.7)], [(inner, ey), (outer, ey + h * 0.5)]], lash, 2, smooth=False)
        p.stroke([[(ex - side * w * 0.2, ey - h * 1.4), (ex + side * w * 0.3, ey - h * 1.1)]], s[1], 1, smooth=False)
        return
    mask = poly(upper + lower[::-1], smooth=False)
    if mood == 'attack':
        mask = minus(mask, rect(ex - w, ey - h, ex + w, ey - h * 0.15))
    elif mood == 'heal':
        mask = minus(mask, ellipse(ex, ey + h * 0.95, w * 0.7, h * 0.62))
    if profile.get('glow') or look.get('eye_shape') == 'leuchtend':
        p.dither(minus(ellipse(ex, ey, w * 0.62, h * 1.1), mask), pal.eye[3], 0.25)
        p.shade(mask, pal.eye, 'soft', light=(0.5, 0.3), reach=1.0, rim=False)
        cx, cy = ex + geo.glance * 2, ey
        p.flat(inter(ellipse(cx, cy, max(2, w * 0.18), max(1.5, h * 0.3)), mask), pal.eye[4])
        if profile.get('slit'):
            p.flat(inter(rect(cx - 1, cy - h, cx + 1, cy + h), mask), DARK)
    else:
        white = _mix(WHITE, (226, 120, 120), 0.45) if stage == 4 else WHITE
        p.flat(mask, white)
        p.flat(minus(mask, shift(mask, 0, 2)), _mix(white, (120, 110, 140), 0.4))
        r = max(4.0, min(w * 0.3, h * 0.78))
        cx, cy = ex + geo.glance * 3, ey + 1
        iris = inter(ellipse(cx, cy, r, r), mask)
        p.shade(iris, pal.eye, 'soft', light=(0.5, 0.95), reach=1.0, rim=False, box=(cx - r, cy - r, cx + r, cy + r))
        p.flat(inter(minus(ellipse(cx, cy, r, r), ellipse(cx, cy, r - 1.3, r - 1.3)), mask), pal.eye[0])
        if profile.get('slit'):
            p.flat(inter(rect(cx - 1, cy - r, cx + 1, cy + r), mask), DARK)
        else:
            p.flat(inter(ellipse(cx, cy, r * 0.45, r * 0.45), mask), DARK)
        p.flat(inter(rect(cx - r * 0.55, cy - r * 0.55, cx - r * 0.55 + 1, cy - r * 0.55 + 1), mask), WHITE)
        p.flat(inter(rect(cx + r * 0.35, cy + r * 0.3, cx + r * 0.35, cy + r * 0.3), mask), pal.eye[4])
        if p.style == 'zeichnung':  # großes und kleines Glanzlicht
            p.flat(inter(ellipse(cx - r * 0.38, cy - r * 0.4, r * 0.3, r * 0.3), mask), WHITE)
            p.flat(inter(ellipse(cx + r * 0.38, cy + r * 0.38, r * 0.13, r * 0.13), mask), WHITE)
        elif p.style == 'realistisch':
            p.blend(inter(ellipse(cx - r * 0.35, cy - r * 0.38, r * 0.2, r * 0.2), mask), WHITE, 0.85)
    top = upper if mood != 'attack' else [(x, max(y, ey - h * 0.15)) for x, y in upper]
    if mood == 'heal':
        bottom = [(x, min(y, ey + h * 0.95 - math.sqrt(max(0.0, 1 - ((x - ex) / (w * 0.7)) ** 2)) * h * 0.62))
                  for x, y in lower]
        p.stroke([bottom], s[1], 1)
    else:
        p.stroke([lower[1:-1]], s[1], 1)
    p.stroke([crease], s[1], 1)
    p.stroke([top], lash, 2)
    p.stroke([top[len(top) // 2:]], lash, 3)
    ox, oy = top[-1]
    p.stroke([[(ox - side * 2, oy), (ox + side * 3, oy - 2)]], lash, 2, smooth=False)


def _brows(p, geo, look, pal, mood, stage):
    style = look.get('brows', 'normal')
    width, arch, th0, th1 = {'normal': (0.56, 2.5, 5.0, 2.5), 'buschig': (0.6, 2.0, 7.0, 4.5),
                             'schmal': (0.52, 3.0, 3.0, 1.5), 'gewoelbt': (0.52, 6.0, 4.0, 2.0)}.get(
        style, (0.56, 2.5, 5.0, 2.5))
    lift = {'pain': -7.0, 'attack': 6.0}.get(mood, 0.0) if stage < 5 else 0.0
    for side in (-1, 1):
        bx, by = geo.F(side * geo.eye_u, geo.brow_v)
        bw = width * geo.rx
        pts = []
        for i in range(6):
            t = i / 5.0
            x = bx + side * (t - 0.42) * bw
            y = by - arch * math.sin(math.pi * t) + lift * (1 - t) * (1 - t) - (2.5 * t if mood == 'attack' else 0)
            pts.append((x, y))
        brow = poly(tapered(pts, th0, th1, 3), smooth=False)
        if p.style == 'realistisch':
            _hairy_brow(p, brow, pts, side, pal.brow)
            continue
        p.shade(brow, pal.brow, 'hair', light=(0.3, 0.1), reach=1.0)
        if style == 'buschig':
            p.dither(minus(shift(brow, 0, -2), brow), pal.brow[1], 0.5)


def _hairy_brow(p, brow, pts, side, colors):
    """Augenbraue aus feinen Härchen (realistisch): weicher, halb durchscheinender Grund und schräge Striche,
    die nach außen flacher werden."""
    p.soft(brow, colors[1], 0.6, 0.8)
    hairs = []
    for i in range(len(pts) - 1):
        (x0, y0), (x1, y1) = pts[i], pts[i + 1]
        lean = 3.0 + 2.0 * i / (len(pts) - 1)
        for k in range(3):
            t = (k + 0.5) / 3
            x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            hairs.append([(x - side * 1.0, y + 2.2), (x + side * lean, y - 1.8)])
    p.blend(inter(lines(hairs, 1, smooth=False), brow.filter(ImageFilter.MaxFilter(3))), colors[0], 0.75)


def _soft_face(p, geo, pal, head, profile, features=False, mood='idle', stage=0):
    """Weiche Licht- und Schattenflecken wie gemalt (realistisch): Augenhöhlen, Brauenbogen, Wangenknochen und
    Wangen, Stirn, Nasenflanke und -rücken, unter Nase und Unterlippe, Kinn. Mit ``features`` nach Nase und Mund:
    Glanz auf Nasenspitze und Unterlippe. Licht von links oben, die rechte Seite bleibt dunkler."""
    s = pal.skin
    snout = profile.get('snout')

    def spot(u, v, ru, rv, color, alpha, blur):
        x, y = geo.F(u, v)
        p.soft(ellipse(x, y, ru * geo.rx, rv * geo.ry), color, alpha, blur, head)

    if features:
        if not snout:
            spot(-0.03, 0.57, 0.04, 0.03, s[4], 0.5, 1.5)
            if mood not in ('pain', 'attack', 'heal') and stage < 5:
                spot(-0.02, (geo.mouth_y - geo.cy) / geo.ry + 0.055, 0.06, 0.02, s[4], 0.32, 1.5)
        return
    for side in (-1, 1):
        far = side > 0
        spot(side * geo.eye_u, geo.eye_v - 0.05, 0.3, 0.17, s[0], 0.42 if far else 0.32, 4)
        spot(side * geo.eye_u * 0.9, geo.brow_v - 0.14, 0.28, 0.08, s[4], 0.12 if far else 0.26, 3)
        spot(side * 0.5, 0.42, 0.2, 0.1, s[4], 0.1 if far else 0.24, 5)
        spot(side * 0.64, 0.66, 0.16, 0.16, s[0], 0.22 if far else 0.1, 6)
    spot(-0.15, -0.48, 0.32, 0.2, s[4], 0.22, 7)
    if snout:
        spot(-0.1, 0.7, 0.18, 0.3, s[4], 0.2, 5)
        return
    spot(0.11, 0.42, 0.06, 0.2, s[0], 0.36, 2.5)
    spot(-0.03, 0.34, 0.035, 0.18, s[4], 0.3, 2)
    spot(0.03, 0.69, 0.14, 0.045, s[0], 0.38, 2)
    spot(0.02, 1.0, 0.14, 0.04, s[0], 0.3, 2)
    spot(-0.04, geo.chin_v - 0.16, 0.13, 0.07, s[4], 0.22, 3)


def _nose(p, geo, look, profile, pal):
    s = pal.skin
    style = look.get('nose', 'gerade')
    if profile.get('nose') in ('lang',):
        style = profile['nose']
    if style == 'gross':
        style = 'knolle'
    x, y = geo.fx, geo.nose_y
    top = geo.eye_y + 4
    if style == 'lang':
        nose = poly(tapered([(x, top - 2), (x + 3, y), (x + 9, geo.mouth_y + 6)], 12, 3), smooth=False)
        p.shade(nose, s, 'skin', light=(0.2, 0.2), reach=1.0)
        p.dots([(x + 1, y + 2), (x + 6, y + 6)], s[0], 2)
        return
    tw, ns, bridge = {'klein': (10, 3, False), 'gerade': (13, 4, True), 'breit': (20, 7, True),
                      'haken': (14, 4, True), 'stups': (12, 4, False), 'knolle': (21, 6, False)}.get(style,
                                                                                                     (13, 4, True))
    if style == 'stups':
        y -= 3
    if style == 'knolle':
        blob = ellipse(x, y - 3, tw / 2.0, 8)
        p.shade(blob, s, 'skin', light=(0.3, 0.25), reach=1.0)
        p.flat(ellipse(x - ns, y + 5, 2.5, 2), s[0])
        p.flat(ellipse(x + ns, y + 5, 2.5, 2), s[0])
        return
    plane = poly([(x + 1, geo.brow_y + 8), (x + 3, geo.brow_y + 8), (x + tw / 2.0 + 1, y - 1), (x + 2, y - 3)],
                 smooth=False)
    p.dither(plane, s[1], 0.5)
    if bridge:
        if style == 'haken':
            path = [(x + 2, top), (x + 6, (top + y) / 2 - 2), (x + 4, y - 4), (x + tw / 2 - 1, y + 1)]
        else:
            path = [(x + 2, top), (x + 3, (top + y) / 2), (x + tw / 2 - 2, y - 2)]
        p.stroke([path], s[1], 3)
        p.stroke([[(x - 3, top + 6), (x - 3, y - 8)]], s[3], 1, smooth=False)
    tip_y = y + (3 if style == 'haken' else 0)
    under = minus(ellipse(x + 1, tip_y + 2, tw / 2.0, 4), ellipse(x, tip_y - 1, tw / 2.0 - 1, 4))
    p.flat(under, s[1])
    nostril = (3.0, 2.0) if style == 'stups' else (2.0, 1.4)
    p.flat(ellipse(x - ns, tip_y + 2, *nostril), _mix(s[0], s[1], 0.5))
    p.flat(ellipse(x + ns, tip_y + 2, *nostril), s[0])
    if style == 'breit':
        p.stroke([[(x - tw / 2, tip_y - 3), (x - tw / 2 - 1, tip_y + 1), (x - tw / 2 + 2, tip_y + 3)],
                  [(x + tw / 2, tip_y - 3), (x + tw / 2 + 1, tip_y + 1), (x + tw / 2 - 2, tip_y + 3)]], s[1], 2)
    p.flat(rect(x - 3, tip_y - 5, x - 1, tip_y - 4), s[4] if style == 'stups' else s[3])


def _mouth(p, geo, look, profile, pal, mood, stage):
    s, lip = pal.skin, pal.lip
    x, y = geo.fx, geo.mouth_y
    style = look.get('mouth', 'neutral')
    line = lip[0]
    if stage == 5:
        p.flat(ellipse(x, y + 2, 6, 4), DARK)
        p.stroke([[(x - 7, y), (x, y - 1), (x + 7, y)]], line, 1)
        return
    if mood == 'pain':
        mouth = poly([(x - 14, y), (x - 6, y - 4), (x + 6, y - 4), (x + 14, y), (x + 8, y + 6), (x - 8, y + 6)])
        p.flat(mouth, DARK)
        p.flat(inter(mouth, rect(x - 16, y - 6, x + 16, y - 2)), WHITE)
        p.flat(inter(mouth, rect(x - 16, y + 4, x + 16, y + 8)), _mix(WHITE, s[1], 0.3))
        p.rim(mouth, line, 1)
        _teeth(p, geo, profile, x, y)
        return
    if mood == 'attack':
        mouth = poly([(x - 15, y + 1), (x - 8, y - 4), (x + 8, y - 4), (x + 15, y + 1), (x + 9, y + 7),
                      (x - 9, y + 7)])
        p.flat(mouth, WHITE)
        p.flat(inter(mouth, rect(x - 16, y + 1, x + 16, y + 2)), DARK)
        p.stroke([[(x + i, y - 5), (x + i, y + 8)] for i in (-9, -4, 1, 6)], _mix(WHITE, DARK, 0.5), 1,
                 clip=mouth, smooth=False)
        p.rim(mouth, line, 1)
        p.stroke([[(x - 18, y + 4), (x - 15, y + 1)], [(x + 18, y + 4), (x + 15, y + 1)]], s[1], 1, smooth=False)
        _teeth(p, geo, profile, x, y)
        return
    if mood == 'heal':
        mouth = poly([(x - 14, y - 2), (x, y - 1), (x + 14, y - 2), (x + 8, y + 6), (x, y + 8), (x - 8, y + 6)])
        p.flat(mouth, DARK)
        p.flat(inter(mouth, rect(x - 16, y - 4, x + 16, y + 1)), WHITE)
        p.flat(inter(mouth, ellipse(x, y + 8, 7, 4)), (200, 90, 100))
        p.rim(mouth, line, 1)
        p.stroke([[(x - 17, y - 4), (x - 15, y - 1)], [(x + 17, y - 4), (x + 15, y - 1)]], s[1], 1, smooth=False)
        _teeth(p, geo, profile, x, y)
        return
    if stage >= 3:
        path = [(x - 11, y + 3), (x - 5, y), (x + 5, y), (x + 11, y + 3)]
        p.stroke([path], line, 2)
        p.flat(rect(x - 4, y + 4, x + 4, y + 5), s[3])
        _teeth(p, geo, profile, x, y)
        return
    if style == 'laecheln':
        path = [(x - 12, y - 3), (x - 6, y + 1), (x + 6, y + 1), (x + 12, y - 3)]
        p.dots([(x - 14, y - 2), (x + 13, y - 2)], s[1], 2)
    elif style == 'ernst':
        path = [(x - 11, y + 2), (x - 9, y + 1), (x + 9, y + 1), (x + 11, y + 2)]
        p.stroke([[(x - 5, y + 6), (x + 5, y + 6)]], s[1], 1, smooth=False)
    elif style == 'grinsen':
        path = [(x - 10, y + 1), (x + 2, y + 1), (x + 9, y - 1), (x + 13, y - 5)]
        p.dots([(x + 14, y - 3)], s[1], 2)
    elif style == 'voll':
        upper = poly([(x - 12, y), (x - 5, y - 4), (x, y - 2.5), (x + 5, y - 4), (x + 12, y), (x, y + 1)])
        lower = poly([(x - 11, y + 1), (x, y + 1.5), (x + 11, y + 1), (x + 6, y + 7), (x - 6, y + 7)])
        p.shade(union(upper, lower), lip, 'soft', light=(0.35, 0.3), reach=1.0, rim=False)
        p.flat(rect(x - 4, y + 3, x - 1, y + 4), lip[4])
        path = [(x - 12, y), (x - 5, y + 1), (x + 5, y + 1), (x + 12, y)]
    else:
        path = [(x - 11, y), (x - 4, y + 1), (x + 4, y + 1), (x + 11, y)]
    if style != 'voll':
        p.flat(minus(ellipse(x, y + 4, 8, 3), ellipse(x, y + 2, 9, 2)), _mix(s[2], lip[2], 0.45))
        p.flat(rect(x - 4, y + 5, x + 1, y + 5), s[3])
    p.stroke([path], line, 2)
    _teeth(p, geo, profile, x, y)


def _teeth(p, geo, profile, x, y):
    if profile.get('tusks'):
        for side in (-1, 1):
            tusk = poly(tapered([(x + side * 10, y + 5), (x + side * 11, y - 2), (x + side * 13, y - 10)], 6, 1.5),
                        smooth=False)
            p.shade(tusk, ramp(BONE), 'shiny', light=(0.3, 0.3))
    if profile.get('fangs'):
        for side in (-1, 1):
            fang = poly([(x + side * 4, y), (x + side * 8, y), (x + side * 6, y + 6)], smooth=False)
            p.flat(fang, WHITE)
            p.rim(fang, (150, 140, 130), 1)


def _snout(p, geo, look, profile, pal, mood, stage, head):
    """Schnauze von vorn (Drachenblütige, Kobolde, Gnolle): langer Nasenrücken, Maul an den Seiten."""
    s = pal.skin
    hyena = profile.get('ears') == 'wolf'
    ridge = inter(poly(geo.fs([(-0.2, -0.36), (0.2, -0.36), (0.26, 0.5), (0.3, 1.04), (0, 1.2), (-0.3, 1.04),
                               (-0.26, 0.5)])), head)
    p.dither(ridge, s[3], 0.45)
    line = [(0.7, 0.46), (0.56, 0.86), (0.44, 1.14), (0.22, 1.26), (0.0, 1.28)]
    path = geo.fs([(-u, v) for u, v in line] + line[::-1][1:])
    upper = poly(geo.fs([(-1.2, -1.3), (1.2, -1.3), (1.2, 0.44)] + line + [(-u, v) for u, v in line[::-1]][1:] +
                        [(-1.2, 0.44)]))
    jaw = minus(head, upper)
    p.shade(jaw, ramp(_mix(s[2], BONE, 0.35)), 'skin', light=(0.35, 0.1))
    open_mouth = mood in ('pain', 'attack', 'heal') or stage == 5
    if open_mouth:
        drop = 4 if mood == 'heal' else 7
        gap = minus(inter(poly(path + [(x, y + drop) for x, y in path[::-1]]), head), blank())
        p.flat(gap, DARK)
    p.stroke([path], s[0], 2)
    teeth = blank()
    draw = ImageDraw.Draw(teeth)
    for i in range(1, len(path) - 1):
        (ax, ay), (bx, by) = path[i - 1], path[i + 1]
        x, y = path[i]
        draw.polygon([(x - 2, y + 1), (x + 2, y + 1), (x, y + 5)], fill=255)
        if open_mouth:
            draw.polygon([(x - 2, y + 7), (x + 2, y + 7), (x, y + 3)], fill=255)
    p.flat(inter(teeth, head), WHITE)
    if mood == 'heal':
        for side in (-1, 1):
            p.stroke([geo.fs([(side * 0.78, 0.38), (side * 0.7, 0.46)])], s[0], 2)
    if hyena:
        nose = ellipse(*geo.F(0, 1.08), 0.22 * geo.rx, 0.1 * geo.ry)
        p.shade(nose, ramp((50, 40, 44)), 'shiny', light=(0.35, 0.25))
    else:
        for side in (-1, 1):
            nx, ny = geo.F(side * 0.14, 1.1)
            p.stroke([[(nx - side * 2, ny - 3), (nx + side * 2, ny + 2)]], s[0], 2, smooth=False)
    for side in (-1, 1):
        brow = poly(tapered(geo.fs([(side * 0.22, -0.2), (side * 0.52, -0.26), (side * 0.84, -0.14)]), 7, 3),
                    smooth=False)
        p.shade(brow, s, 'skin', light=(0.3, 0.1), reach=1.0)


_MARK_COLORS = {'tattoo': (46, 74, 154), 'runen': (110, 220, 255)}


def _marks(p, geo, look, pal, head):
    mark = look.get('mark', 'keine')
    s = pal.skin
    if mark == 'narbe':
        a, b = geo.F(0.36, -0.28), geo.F(0.58, 0.42)
        p.stroke([[a, b]], _mix(s[2], (230, 150, 150), 0.6), 3, clip=head, smooth=False)
        p.stroke([[(a[0] + 1, a[1]), (b[0] + 1, b[1])]], s[1], 1, clip=head, smooth=False)
        for t in (0.25, 0.5, 0.75):
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            p.stroke([[(x - 4, y + 1), (x + 4, y - 1)]], s[1], 1, clip=head, smooth=False)
    elif mark == 'bemalung':
        paint = ramp(_mix(pal.eye[2], (255, 255, 255), 0.1))
        for side in (-1, 1):
            for dv in (0.3, 0.44):
                chevron = poly(geo.fs([(side * 0.3, dv), (side * 0.56, dv - 0.08), (side * 0.82, dv - 0.02),
                                       (side * 0.8, dv + 0.06), (side * 0.56, dv + 0.0), (side * 0.32, dv + 0.08)]),
                               smooth=False)
                part = inter(chevron, head)
                p.flat(part, paint[2])
                p.flat(minus(part, shift(part, 0, -2)), paint[1])
    elif mark == 'sommersprossen':
        pts = [(-0.18, 0.34), (-0.3, 0.4), (-0.42, 0.34), (-0.26, 0.48), (-0.5, 0.46), (-0.38, 0.56), (-0.1, 0.3),
               (0.1, 0.3), (0.2, 0.36), (0.32, 0.42), (0.44, 0.36), (0.28, 0.5), (0.52, 0.48), (0.4, 0.58)]
        p.dots(geo.fs(pts), s[1], 2)
    elif mark == 'tattoo':
        col = _MARK_COLORS['tattoo']
        paths = [geo.fs([(0.62, -0.2), (0.74, 0.0), (0.66, 0.2), (0.78, 0.42)]),
                 geo.fs([(0.56, 0.02), (0.66, 0.1)]), geo.fs([(0.6, 0.3), (0.7, 0.36)])]
        p.stroke(paths, col, 3, clip=head)
    elif mark == 'muttermal':
        x, y = geo.F(0.3, 0.76)
        p.flat(ellipse(x, y, 2, 2), _mix(s[0], DARK, 0.4))
    elif mark == 'kriegsnarbe':
        a, b = geo.F(-0.6, -0.6), geo.F(0.62, 0.62)
        scar = _mix(s[2], (226, 140, 140), 0.65)
        p.stroke([[a, b]], s[0], 6, clip=head, smooth=False)
        p.stroke([[a, b]], scar, 4, clip=head, smooth=False)
        p.stroke([[(a[0], a[1] - 1), (b[0], b[1] - 1)]], _mix(scar, WHITE, 0.4), 1, clip=head, smooth=False)
    elif mark == 'runen':
        col = _MARK_COLORS['runen']
        glyphs = []
        for u, v in ((0.0, -0.55), (-0.62, 0.36), (0.62, 0.36)):
            x, y = geo.F(u, v)
            glyphs += [[(x, y - 6), (x, y + 6)], [(x - 4, y - 3), (x + 4, y + 1)], [(x - 4, y + 3), (x, y)]]
        glow = lines(glyphs, 4, smooth=False)
        p.blend(inter(glow, head), col, 0.45)
        p.stroke(glyphs, col, 2, clip=head, smooth=False)
    elif mark == 'wangenroete':
        for side in (-1, 1):
            x, y = geo.F(side * 0.55, 0.45)
            p.dither(inter(ellipse(x, y, 0.2 * geo.rx, 0.1 * geo.ry), head), (226, 110, 120), 0.45)
    elif mark == 'brandnarbe':
        burn = inter(poly(geo.fs([(-0.95, -0.2), (-0.5, -0.32), (-0.3, 0.05), (-0.38, 0.5), (-0.7, 0.72),
                                  (-1.0, 0.5)])), head)
        p.blend(burn, (200, 110, 110), 0.5)
        p.dither(burn, _mix(s[3], (240, 190, 180), 0.5), 0.3)
        p.dither(inter(burn, shift(_pattern(0.25), 1, 2)), s[0], 1.0)


_WOUNDS = (
    (),
    (('cut', (0.5, 0.52), (0.68, 0.38)), ('cut', (0.54, 0.6), (0.7, 0.48))),
    (('gash', (-0.46, -0.46), (-0.18, -0.34)), ('drip', (-0.3, -0.38), (-0.32, 0.02)),
     ('bruise', (0.45, 0.16), 0.24)),
    (('drip', (0.18, 0.92), (0.2, 1.14)), ('drip', (0.08, 0.66), (0.08, 0.8)),
     ('cut', (-0.72, 0.3), (-0.48, 0.56)), ('cut', (-0.66, 0.24), (-0.42, 0.5)), ('cut', (-0.6, 0.18), (-0.36, 0.44))),
    (('gash', (0.1, -0.86), (0.44, -0.62)), ('drip', (0.28, -0.72), (0.3, -0.1)), ('drip', (0.36, -0.7), (0.4, -0.3)),
     ('drip', (-0.42, -0.36), (-0.46, 0.5)), ('splat', (0.7, 0.2), 0.12), ('splat', (-0.6, 0.86), 0.09)),
)


def _wounds(p, geo, stage, skin_mask):
    for level in range(1, min(stage, 4) + 1):
        for wound in _WOUNDS[level]:
            kind = wound[0]
            if kind == 'bruise':
                x, y = geo.F(*wound[1])
                area = inter(ellipse(x, y, wound[2] * geo.rx, wound[2] * geo.ry * 0.8), skin_mask)
                p.blend(area, BRUISE, 0.42)
                continue
            if kind == 'splat':
                x, y = geo.F(*wound[1])
                r = wound[2] * geo.rx
                blob = poly([(x - r, y), (x - r * 0.3, y - r * 0.8), (x + r * 0.6, y - r), (x + r, y + r * 0.2),
                             (x + r * 0.2, y + r), (x - r * 0.7, y + r * 0.7)])
                p.flat(inter(blob, skin_mask), BLOOD)
                p.flat(inter(rect(x - r * 0.4, y - r * 0.4, x - r * 0.4 + 2, y - r * 0.4 + 1), skin_mask),
                       (240, 120, 120))
                continue
            a, b = geo.F(*wound[1]), geo.F(*wound[2])
            if kind == 'cut':
                p.stroke([[a, b]], BLOOD, 2, clip=skin_mask, smooth=False)
            elif kind == 'gash':
                p.stroke([[a, b]], BLOOD_DARK, 5, clip=skin_mask, smooth=False)
                p.stroke([[a, b]], BLOOD, 3, clip=skin_mask, smooth=False)
            elif kind == 'drip':
                drop = poly(tapered([a, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), b], 2, 4, 3), smooth=False)
                p.flat(inter(drop, skin_mask), BLOOD)
                p.flat(inter(rect(b[0] - 1, b[1] + 1, b[0] + 1, b[1] + 2), skin_mask), BLOOD_DARK)


# --------------------------------------------------------------------------
# Haare

def _cap(e=0.0, side_v=0.05):
    return [(-1.06 - e, side_v), (-1.12 - e, -0.32), (-0.92 - e, -0.8 - e * 0.5), (-0.5 - e * 0.4, -1.1 - e),
            (0.0, -1.18 - e), (0.5 + e * 0.4, -1.1 - e), (0.92 + e, -0.8 - e * 0.5), (1.12 + e, -0.32),
            (1.06 + e, side_v)]


_HAIRLINE = {
    'kurz': [(0.97, 0.06), (0.92, -0.28), (0.66, -0.5), (0.34, -0.6), (0.08, -0.54), (-0.18, -0.62), (-0.52, -0.58),
             (-0.88, -0.34), (-0.97, 0.06)],
    'hoch': [(0.97, 0.06), (0.94, -0.3), (0.66, -0.62), (0.3, -0.72), (0.0, -0.74), (-0.3, -0.72), (-0.66, -0.62),
             (-0.94, -0.3), (-0.97, 0.06)],
    'scheitel': [(1.0, 0.12), (0.94, -0.12), (0.62, -0.26), (0.22, -0.36), (-0.12, -0.5), (-0.36, -0.72),
                 (-0.46, -0.82), (-0.62, -0.62), (-0.88, -0.36), (-0.98, 0.06)],
}


def _wave(side, v0, v1, base, amp, steps=8, phase=0.0):
    pts = []
    for i in range(steps + 1):
        v = v0 + (v1 - v0) * i / steps
        pts.append((side * (base + amp * math.sin(v * 5.0 + phase)), v))
    return pts


def _spikes(count, r_in, r_out, v0=-0.05, a0=192, a1=348):
    pts = []
    for i in range(count):
        a = math.radians(a0 + (a1 - a0) * i / (count - 1))
        r = r_out if i % 2 else r_in
        pts.append((r * math.cos(a), v0 + r * 1.02 * math.sin(a)))
    return pts


def _hair_spec(style):
    """Teile einer Frisur in Kopfkoordinaten: back (hinter dem Kopf), front, braids, curls, dreads, flow."""
    if style == 'kurz':
        return {'front': [_cap(0.03) + _HAIRLINE['kurz']], 'flow': (0.0, -1.0)}
    if style == 'lang':
        return {'back': [[(-1.08, -0.6), (-1.24, 0.3), (-1.32, 1.1), (-1.34, 1.75), (-1.0, 1.95), (0, 2.0),
                          (1.0, 1.95), (1.34, 1.75), (1.32, 1.1), (1.24, 0.3), (1.08, -0.6), (0.6, -1.12),
                          (0, -1.2), (-0.6, -1.12)]],
                'front': [[(-1.16, -0.3), (-0.92, -0.84), (-0.46, -1.13), (0, -1.2), (0.46, -1.13), (0.92, -0.84),
                           (1.16, -0.3), (1.22, 0.5), (1.26, 1.25), (1.16, 1.8), (1.0, 1.5), (0.94, 0.7),
                           (0.9, 0.0), (0.72, -0.4), (0.36, -0.62), (0.03, -0.74), (-0.03, -0.74), (-0.36, -0.62),
                           (-0.72, -0.4), (-0.9, 0.0), (-0.94, 0.7), (-1.0, 1.5), (-1.16, 1.8), (-1.26, 1.25),
                           (-1.22, 0.5)]],
                'flow': (0.0, -0.95)}
    if style == 'zopf':
        return {'front': [_cap(0.03) + _HAIRLINE['kurz']], 'flow': (0.0, -1.0),
                'braids': [[(0.94, 0.0), (1.06, 0.55), (1.14, 1.1), (1.12, 1.6), (1.06, 2.1)]]}
    if style == 'locken':
        return {'curls': True}
    if style == 'irokese':
        return {'crest': [(-0.2, -0.62), (-0.24, -1.05), (-0.36, -1.34), (-0.14, -1.28), (-0.18, -1.62),
                          (0.02, -1.46), (0.04, -1.84), (0.16, -1.5), (0.32, -1.68), (0.26, -1.26), (0.4, -1.12),
                          (0.22, -1.0), (0.2, -0.62)]}
    if style == 'dutt':
        return {'front': [_cap(0.0) + _HAIRLINE['hoch']], 'bun': (0.0, -1.22, 0.42, 0.32), 'flow': (0.0, -1.3),
                'sleek': True}
    if style == 'glatze':
        return {}
    if style == 'seitenscheitel':
        return {'front': [_cap(0.06) + _HAIRLINE['scheitel']], 'flow': (-0.44, -1.0), 'part': True}
    if style == 'pony':
        return {'back': [[(-1.12, -0.5), (-1.2, 0.4), (-1.16, 1.0), (-0.9, 1.06), (0.9, 1.06), (1.16, 1.0),
                          (1.2, 0.4), (1.12, -0.5), (0.6, -1.12), (0, -1.2), (-0.6, -1.12)]],
                'front': [[(-1.18, 0.98), (-1.2, 0.3), (-1.16, -0.32), (-0.94, -0.84), (-0.5, -1.13), (0, -1.2),
                           (0.5, -1.13), (0.94, -0.84), (1.16, -0.32), (1.2, 0.3), (1.18, 0.98), (1.0, 1.0),
                           (0.92, 0.4), (0.88, -0.16), (0.5, -0.2), (0, -0.2), (-0.5, -0.2), (-0.88, -0.16),
                           (-0.92, 0.4), (-1.0, 1.0)]],
                'fringe': True}
    if style == 'stachelig':
        inner = [(0.98, 0.05), (0.86, -0.3), (0.7, -0.16), (0.56, -0.48), (0.36, -0.28), (0.2, -0.58), (0.0, -0.34),
                 (-0.18, -0.6), (-0.36, -0.3), (-0.56, -0.5), (-0.72, -0.18), (-0.88, -0.32), (-0.98, 0.05)]
        return {'front_sharp': [[(-1.06, 0.05)] + _spikes(13, 1.12, 1.5) + [(1.06, 0.05)] + inner],
                'flow': (0.0, -0.9)}
    if style == 'wuschel':
        outer = []
        for i in range(15):
            a = math.radians(186 + 168 * i / 14)
            r = 1.16 + 0.13 * ((i * 37) % 5) / 4.0
            outer.append((r * math.cos(a), 0.0 + r * math.sin(a)))
        inner = [(0.98, 0.3), (0.9, -0.2), (0.76, -0.12), (0.64, -0.44), (0.46, -0.3), (0.3, -0.58), (0.12, -0.38),
                 (-0.04, -0.62), (-0.22, -0.4), (-0.4, -0.6), (-0.56, -0.36), (-0.72, -0.5), (-0.86, -0.18),
                 (-0.98, 0.3)]
        return {'front': [[(-1.1, 0.36)] + outer + [(1.1, 0.36)] + inner], 'flow': (0.0, -1.0)}
    if style == 'wellig':
        back = _wave(-1, -0.4, 2.0, 1.28, 0.08) + [(0, 2.1)] + _wave(1, 2.0, -0.4, 1.28, 0.08) + \
            [(0.6, -1.12), (0, -1.2), (-0.6, -1.12)]
        front = [(-0.92, -0.84), (-0.46, -1.13), (0, -1.2), (0.46, -1.13), (0.92, -0.84)] + \
            _wave(1, -0.3, 1.7, 1.22, 0.07) + _wave(1, 1.5, -0.1, 0.94, 0.05, 6, 1.0) + \
            [(0.72, -0.42), (0.34, -0.62), (0.0, -0.72), (-0.34, -0.62), (-0.72, -0.42)] + \
            _wave(-1, -0.1, 1.5, 0.94, 0.05, 6, 1.0) + _wave(-1, 1.7, -0.3, 1.22, 0.07)
        return {'back': [back], 'front': [front], 'flow': (0.0, -0.95)}
    if style == 'zoepfe':
        return {'front': [[(-1.12, 0.2), (-1.14, -0.32), (-0.92, -0.84), (-0.46, -1.13), (0, -1.2), (0.46, -1.13),
                           (0.92, -0.84), (1.14, -0.32), (1.12, 0.2), (0.94, 0.1), (0.86, -0.3), (0.5, -0.58),
                           (0.04, -0.7), (-0.04, -0.7), (-0.5, -0.58), (-0.86, -0.3), (-0.94, 0.1)]],
                'flow': (0.0, -0.95),
                'braids': [[(-1.0, 0.1), (-1.1, 0.6), (-1.16, 1.1), (-1.14, 1.6), (-1.1, 2.0)],
                           [(1.0, 0.1), (1.1, 0.6), (1.16, 1.1), (1.14, 1.6), (1.1, 2.0)]]}
    if style == 'pferdeschwanz':
        return {'back': [[(0.4, -1.04), (0.9, -1.1), (1.26, -0.8), (1.44, -0.2), (1.46, 0.5), (1.36, 1.2),
                          (1.2, 1.7), (1.12, 1.2), (1.12, 0.4), (1.0, -0.3), (0.7, -0.74)]],
                'front': [_cap(0.0) + _HAIRLINE['hoch']], 'flow': (0.5, -1.15), 'tie': (0.66, -1.0),
                'sleek': True}
    if style == 'rastas':
        back, front = [], []
        for i in range(9):
            u = -1.1 + i * 0.275
            back.append([(u * 0.9, -0.7), (u * 1.12, 0.4), (u * 1.2, 1.2 + 0.1 * (i % 3)), (u * 1.22, 1.75)])
        for side in (-1, 1):
            front += [[(side * 0.72, -0.62), (side * 0.96, 0.1), (side * 1.06, 0.8), (side * 1.1, 1.4)],
                      [(side * 0.92, -0.44), (side * 1.14, 0.2), (side * 1.24, 0.9), (side * 1.3, 1.6)],
                      [(side * 1.06, -0.2), (side * 1.3, 0.4), (side * 1.4, 1.0), (side * 1.42, 1.5)]]
        return {'front': [_cap(0.06) + _HAIRLINE['kurz']], 'dreads_back': back, 'dreads': front}
    if style == 'kahlrand':
        side = [(0.86, -0.5), (1.08, -0.46), (1.16, -0.1), (1.12, 0.2), (1.0, 0.36), (0.94, 0.1), (0.9, -0.2)]
        return {'front': [side, [(-u, v) for u, v in side]], 'shine': False}
    if style == 'stoppelkopf':
        return {'stubble': [_cap(-0.02) + _HAIRLINE['kurz']]}
    return {'front': [_cap(0.03) + _HAIRLINE['kurz']], 'flow': (0.0, -1.0)}


def _hair_front_mask(geo, look, covered):
    """Umriss der vorderen Haare (für den Schatten auf der Stirn) oder None."""
    style = look.get('hair_style')
    if covered and style in _TALL:
        style = 'kurz'
    spec = _hair_spec(style)
    masks = [poly(geo.hs(pts)) for pts in spec.get('front', [])]
    masks += [poly(geo.hs(pts), smooth=False) for pts in spec.get('front_sharp', [])]
    return union(*masks) if masks else None


_TALL = ('irokese', 'dutt', 'stachelig', 'locken', 'wuschel', 'pferdeschwanz')


def _trace(px, start, field, step=2.5, limit=160):
    x, y = start
    path = [(x, y)]
    dx = dy = 0.0
    for _ in range(limit):
        dx, dy = field(x, y)
        x, y = x + dx * step, y + dy * step
        ix, iy = int(x), int(y)
        if not (0 <= ix < S and 0 <= iy < S) or not px[ix, iy]:
            return path, (dx, dy), True
        path.append((x, y))
    return path, (dx, dy), False


def _strands(p, geo, mask, pal, origin, mode='flow', tufts=True):
    """Strähnen entlang der Wuchsrichtung: dunkle Trennlinien, helle Lichtsträhnen, abstehende Spitzen."""
    bbox = mask.getbbox()
    if not bbox:
        return
    px = mask.load()
    ox, oy = geo.H(origin[0], origin[1] - 0.45)
    level = geo.eye_y - 0.25 * geo.ry

    def field(x, y):
        if mode == 'down':
            return 0.0, 1.0
        dx, dy = x - ox, y - oy
        d = math.hypot(dx, dy) or 1.0
        dx, dy = dx / d, dy / d
        w = min(1.0, max(0.0, (y - level) / (0.5 * geo.ry)))
        dx, dy = dx * (1 - w), dy * (1 - w) + w
        n = math.hypot(dx, dy) or 1.0
        return dx / n, dy / n

    seeds = []
    if mode == 'down':
        x = bbox[0] + 3
        step = 0
        while x < bbox[2] - 2:
            for y in range(bbox[1], bbox[3]):
                if px[int(x), y]:
                    seeds.append((x + 0.5, y + 1.0))
                    break
            x += (5, 7, 4, 6)[step % 4]
            step += 1
    else:
        seen = set()
        for ring, count, off in ((0.5 * geo.ry, 15, 0.0), (0.8 * geo.ry, 21, 0.5), (1.1 * geo.ry, 27, 0.25),
                                 (1.4 * geo.ry, 31, 0.75)):
            for i in range(count):
                a = math.radians(4 + 172 * (i + off) / count)
                x, y = ox + math.cos(a) * ring, oy + math.sin(a) * ring
                cell = (int(x) // 4, int(y) // 4)
                if 0 <= x < S and 0 <= y < S and px[int(x), int(y)] and cell not in seen:
                    seen.add(cell)
                    seeds.append((x, y))
    dark, light, tips = [], [], []
    for i, seed in enumerate(seeds):
        path, (dx, dy), exited = _trace(px, seed, field)
        if len(path) < 4:
            continue
        dark.append(path)
        if i % 2 == 0 and path[0][0] <= ox + 0.3 * geo.rx:
            light.append([(x - 2, y) for x, y in path[1:max(3, len(path) * 2 // 3)]])
        if exited and tufts and i % 3 != 1:
            tips.append((path[-1], (dx, dy)))
    if p.style == 'zeichnung':  # Zeichentrick: wenige, weiche Linien statt vieler dunkler Strähnen
        light, dark = light[::2], dark[::3]
    p.stroke(light, pal.hair[3], 1, clip=mask, smooth=False)
    p.stroke(dark, pal.hair[1] if p.style == 'zeichnung' else pal.hair[0], 1, clip=mask, smooth=False)
    if tips:
        tuft = union(*[poly(tapered([(x - dx * 4, y - dy * 4), (x + dx * 3, y + dy * 3),
                                     (x + dx * 8 + dy * 1.5, y + dy * 8 - dx * 1.5)], 6, 1, 3), smooth=False)
                       for (x, y), (dx, dy) in tips])
        p.shade(tuft, pal.hair, 'hair', light=(0.3, 0.2), reach=1.0)


def _shine(p, geo, mask, pal, r=0.82):
    x, y = geo.H(-0.06, -0.12)
    box = (x - r * geo.rx * 1.06, y - r * geo.ry * 1.04, x + r * geo.rx * 1.06, y + r * geo.ry * 1.04)
    band = blank()
    ImageDraw.Draw(band).arc(box, 200, 262, fill=255, width=6)
    p.dither(inter(shift(band, 0, -2), mask), pal.hair[3], 0.5)
    p.flat(inter(band, mask), pal.hair[3])
    thin = blank()
    ImageDraw.Draw(thin).arc(box, 212, 250, fill=255, width=2)
    p.flat(inter(thin, mask), pal.hair[4])


def _braid(p, geo, path, colors, metal):
    pts = spline(geo.hs(path), 6, closed=False)
    total = 0.0
    seg = []
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        total += math.hypot(bx - ax, by - ay)
        seg.append(total)
    count = max(3, int(total / 11))
    width = 0.3 * geo.rx
    for i in range(count):
        target = total * (i + 0.5) / count
        j = next((k for k, d in enumerate(seg) if d >= target), len(seg) - 1)
        x, y = pts[j + 1]
        off = 3 if i % 2 else -3
        w = width * (1 - 0.35 * i / count)
        piece = ellipse(x + off, y, w / 2, 7.5)
        p.shade(piece, colors, 'hair', light=(0.3, 0.2), reach=1.0)
    x, y = pts[-1]
    tie = rect(x - width * 0.3, y - 3, x + width * 0.3, y + 2)
    p.shade(tie, metal, 'shiny')
    tuft = poly([(x - width * 0.35, y + 2), (x + width * 0.35, y + 2), (x + width * 0.45, y + 16), (x, y + 12),
                 (x - width * 0.45, y + 16)], smooth=False)
    p.shade(tuft, colors, 'hair', light=(0.3, 0.2))


def _dread(p, geo, path, colors):
    pts = geo.hs(path)
    mask = poly(tapered(pts, 9, 7), smooth=False)
    p.shade(mask, colors, 'hair', light=(0.3, 0.3), reach=1.0)
    full = spline(pts, 6, closed=False)
    marks = []
    for i in range(2, len(full) - 1, 2):
        (ax, ay), (bx, by) = full[i - 1], full[i + 1]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * 5, dx / length * 5
        x, y = full[i]
        marks.append([(x - nx, y - ny), (x + nx, y + ny)])
    p.stroke(marks, colors[0], 1, clip=mask, smooth=False)


def _curls(p, geo, pal, front):
    circles = []
    if not front:
        for a in range(150, 400, 20):
            r = math.radians(a)
            u, v = 1.12 * math.cos(r), -0.05 + 1.08 * math.sin(r)
            if v < 0.95:
                circles.append((u, v, 0.3))
        for side in (-1, 1):
            for v in (0.2, 0.5, 0.8):
                circles.append((side * 1.14, v, 0.26))
    else:
        for a in range(196, 350, 19):
            r = math.radians(a)
            circles.append((1.02 * math.cos(r), -0.06 + 1.06 * math.sin(r), 0.26))
        for i in range(7):
            u = -0.75 + i * 0.25
            circles.append((u, -0.6 + 0.12 * u * u, 0.19))
        for side in (-1, 1):
            circles += [(side * 1.0, -0.22, 0.22), (side * 1.06, 0.1, 0.2)]
    masks = []
    for i, (u, v, r) in enumerate(circles):
        r *= 0.85 + 0.3 * ((i * 53) % 7) / 6.0
        x, y = geo.H(u, v)
        rr = r * geo.rx
        m = ellipse(x, y, rr, rr * 0.92)
        p.shade(m, pal.hair, 'hair', light=(0.32, 0.28), reach=1.0)
        start = (i * 67) % 360
        curl = blank()
        ImageDraw.Draw(curl).arc((x - rr * 0.55, y - rr * 0.5, x + rr * 0.55, y + rr * 0.5), start, start + 220,
                                 fill=255, width=2)
        p.flat(inter(curl, m), pal.hair[1])
        p.flat(inter(rect(x - rr * 0.5, y - rr * 0.5, x - rr * 0.5 + 1, y - rr * 0.5 + 1), m), pal.hair[4])
        masks.append(m)
    return union(*masks)


def _hair_back(p, geo, look, pal):
    spec = _hair_spec(look.get('hair_style'))
    masks = []
    for pts in spec.get('back', []):
        m = poly(geo.hs(pts))
        p.shade(m, pal.hair, 'hair', light=(0.3, 0.2), reach=1.05)
        if spec.get('flow'):
            _strands(p, geo, m, pal, spec['flow'], tufts=False)
        masks.append(m)
    for path in spec.get('dreads_back', []):
        _dread(p, geo, path, pal.hair)
    if spec.get('curls'):
        _curls(p, geo, pal, front=False)


def _hair_front(p, geo, look, pal, covered, head):
    style = look.get('hair_style')
    if covered and style in _TALL:
        style = 'kurz'
    if style in ('glatze', 'kahlrand') and not covered:
        x, y = geo.H(-0.1, -0.3)
        box = (x - 0.62 * geo.rx, y - 0.62 * geo.ry, x + 0.62 * geo.rx, y + 0.62 * geo.ry)
        band = blank()
        ImageDraw.Draw(band).arc(box, 206, 250, fill=255, width=5)
        p.dither(inter(band, head), pal.skin[4], 0.6)
    spec = _hair_spec(style)
    if spec.get('bun'):
        u, v, ru, rv = spec['bun']
        x, y = geo.H(u, v)
        bun = ellipse(x, y, ru * geo.rx, rv * geo.ry)
        p.shade(bun, pal.hair, 'hair', light=(0.3, 0.25), reach=1.0)
        p.stroke([[(x - ru * geo.rx * 0.7, y - 2), (x, y + 4), (x + ru * geo.rx * 0.7, y - 2)]], pal.hair[1], 2,
                 clip=bun)
        band = inter(rect(x - ru * geo.rx, y + rv * geo.ry * 0.45, x + ru * geo.rx, y + rv * geo.ry * 0.85), bun)
        p.shade(band, pal.metal, 'shiny')
    if spec.get('crest'):
        crest = poly(geo.hs(spec['crest']), smooth=False)
        scalp = inter(poly(geo.hs(_cap(-0.02) + _HAIRLINE['kurz'])), head)
        p.dither(minus(scalp, crest), pal.hair[1], 0.35)
        p.shade(crest, pal.hair, 'hair', light=(0.3, 0.2), reach=1.0)
        p.stroke([geo.hs([(0.0, -0.66), (0.02, -1.2), (0.04, -1.7)])], pal.hair[0], 1, clip=crest)
        return crest
    if spec.get('stubble'):
        mask = inter(poly(geo.hs(spec['stubble'][0])), head)
        p.dither(mask, pal.hair[1], 0.5)
        p.dither(mask, pal.hair[0], 0.18)
        return None
    if spec.get('curls'):
        return _curls(p, geo, pal, front=True)
    masks = []
    for key, smooth in (('front', True), ('front_sharp', False)):
        for pts in spec.get(key, []):
            m = poly(geo.hs(pts), smooth=smooth)
            p.shade(m, pal.hair, 'hair', light=(0.3, 0.2), reach=1.05)
            sleek = spec.get('sleek') or spec.get('fringe')
            if (sleek or p.style == 'zeichnung') and spec.get('shine', True):  # Zeichnung: Glanzbogen
                _shine(p, geo, m, pal)
            if spec.get('fringe'):
                _strands(p, geo, m, pal, (0.0, -1.0), mode='down', tufts=True)
            elif spec.get('flow'):
                _strands(p, geo, m, pal, spec['flow'], tufts=not spec.get('sleek'))
            masks.append(m)
    if spec.get('part'):
        p.stroke([geo.hs([(-0.46, -0.82), (-0.42, -1.0), (-0.38, -1.16)])], pal.hair[0], 2)
    if spec.get('tie'):
        x, y = geo.H(*spec['tie'])
        tie = ellipse(x, y, 5, 6)
        p.shade(tie, pal.metal, 'shiny')
    for path in spec.get('braids', []):
        _braid(p, geo, path, pal.hair, pal.metal)
    for path in spec.get('dreads', []):
        _dread(p, geo, path, pal.hair)
    return union(*masks) if masks else None


# --------------------------------------------------------------------------
# Bärte

_MUSTACHE = [(-0.44, 0.9), (-0.34, 0.76), (-0.12, 0.71), (0.0, 0.73), (0.12, 0.71), (0.34, 0.76), (0.44, 0.9),
             (0.3, 0.84), (0.0, 0.82), (-0.3, 0.84)]
_BEARDS = {
    'kurz': [(-0.99, 0.22), (-0.97, 0.6), (-0.78, 0.98), (-0.44, 1.26), (0, 1.36), (0.44, 1.26), (0.78, 0.98),
             (0.97, 0.6), (0.99, 0.22), (0.9, 0.46), (0.62, 0.6), (0.3, 0.66), (-0.3, 0.66), (-0.62, 0.6),
             (-0.9, 0.46)],
    'vollbart': [(-1.02, 0.1), (-1.04, 0.6), (-0.86, 1.12), (-0.5, 1.46), (0, 1.58), (0.5, 1.46), (0.86, 1.12),
                 (1.04, 0.6), (1.02, 0.1), (0.9, 0.4), (0.6, 0.56), (0.3, 0.64), (-0.3, 0.64), (-0.6, 0.56),
                 (-0.9, 0.4)],
    'lang': [(-1.02, 0.1), (-1.04, 0.62), (-0.9, 1.15), (-0.72, 1.6), (-0.46, 2.05), (-0.2, 2.32), (0, 2.38),
             (0.2, 2.32), (0.46, 2.05), (0.72, 1.6), (0.9, 1.15), (1.04, 0.62), (1.02, 0.1), (0.9, 0.4), (0.6, 0.56),
             (0.3, 0.64), (-0.3, 0.64), (-0.6, 0.56), (-0.9, 0.4)],
    'gabel': [(-1.02, 0.1), (-1.04, 0.62), (-0.9, 1.15), (-0.72, 1.6), (-0.58, 2.0), (-0.42, 2.3), (-0.24, 2.04),
              (0, 1.76), (0.24, 2.04), (0.42, 2.3), (0.58, 2.0), (0.72, 1.6), (0.9, 1.15), (1.04, 0.62), (1.02, 0.1),
              (0.9, 0.4), (0.6, 0.56), (0.3, 0.64), (-0.3, 0.64), (-0.6, 0.56), (-0.9, 0.4)],
    'kinnbart': [(-0.34, 0.96), (-0.36, 1.12), (-0.22, 1.34), (0, 1.42), (0.22, 1.34), (0.36, 1.12), (0.34, 0.96),
                 (0.12, 1.02), (-0.12, 1.02)],
}
_BEARDS['geflochten'] = _BEARDS['vollbart']
_BEARDS['stoppeln'] = _BEARDS['kurz']
_CHOPS = [(0.94, -0.04), (1.01, 0.0), (1.03, 0.5), (0.88, 0.95), (0.62, 1.02), (0.44, 0.92), (0.46, 0.8),
          (0.7, 0.68), (0.9, 0.4)]


def _beard(p, geo, look, pal, head):
    style = look.get('beard', 'keiner')
    if style in ('keiner', None):
        return
    mouth_hole = ellipse(*geo.F(0, 0.87), 0.27 * geo.rx, 0.075 * geo.ry)
    if style == 'stoppeln':
        area = minus(inter(poly(geo.fs(_BEARDS['kurz'])), head), mouth_hole)
        stubble = _mix(pal.skin[1], pal.hair[0], 0.55)
        p.dither(area, stubble, 0.42)
        p.dither(area, pal.hair[0], 0.1)
        p.dither(inter(poly(geo.fs(_MUSTACHE)), head), stubble, 0.6)
        return
    masks = []
    if style in _BEARDS:
        masks.append(minus(poly(geo.fs(_BEARDS[style])), mouth_hole))
    if style == 'koteletten':
        masks += [poly(geo.fs(_CHOPS)), poly(geo.fs(geo.mirror(_CHOPS)))]
    if style == 'kinnbart':
        for side in (-1, 1):
            masks.append(poly(geo.fs([(side * 0.36, 0.84), (side * 0.46, 0.88), (side * 0.38, 1.04),
                                      (side * 0.3, 1.0)]), smooth=False))
    body = union(*masks) if masks else None
    if body is not None:
        p.shade(body, pal.hair, 'hair', light=(0.32, 0.12), reach=1.05)
        ox, oy = geo.F(0, 0.4)
        bbox = body.getbbox()
        if bbox:
            paths = []
            for i in range(9):
                x = bbox[0] + (bbox[2] - bbox[0]) * (i + 0.5) / 9
                paths.append([(x, oy + 30), ((x + ox) / 2 + (x - ox) * 0.3, (oy + bbox[3]) / 2 + 10),
                              (x + (x - ox) * 0.15, bbox[3])])
            p.stroke(paths, pal.hair[1], 2, clip=body)
            p.stroke(paths[1::3], pal.hair[0], 1, clip=body)
    if style == 'geflochten':
        _braid(p, geo, [((geo.fx - geo.cx) / geo.rx, 1.4), ((geo.fx - geo.cx) / geo.rx, 1.9),
                        ((geo.fx - geo.cx) / geo.rx, 2.36)], pal.hair, pal.metal)
    if style == 'zwirbel':
        for side in (-1, 1):
            path = geo.fs([(side * 0.06, 0.76), (side * 0.3, 0.8), (side * 0.52, 0.78), (side * 0.64, 0.64),
                           (side * 0.58, 0.54), (side * 0.5, 0.6)])
            m = poly(tapered(path, 9, 2), smooth=False)
            p.shade(m, pal.hair, 'hair', light=(0.3, 0.3), reach=1.0)
        return
    mustache = poly(geo.fs(_MUSTACHE))
    if style == 'schnurrbart':
        mustache = poly(geo.fs([(u * 1.1, v + (0.02 if v > 0.8 else 0)) for u, v in _MUSTACHE]))
    p.shade(mustache, pal.hair, 'hair', light=(0.3, 0.2), reach=1.0)
    x, y = geo.F(0, 0.76)
    p.stroke([[(x - 12, y + 2), (x - 4, y + 4)], [(x + 4, y + 4), (x + 12, y + 2)]], pal.hair[1], 1)


# --------------------------------------------------------------------------
# Hörner, Kopfschmuck, Schmuck

_HORNS = {
    'geschwungen': ([(0.34, -0.82), (0.46, -1.2), (0.72, -1.46), (1.0, -1.56)], 19, 2),
    'gerade': ([(0.36, -0.84), (0.44, -1.2), (0.52, -1.5), (0.58, -1.76)], 17, 2),
    'widder': ([(0.56, -0.82), (0.9, -1.0), (1.24, -0.86), (1.4, -0.4), (1.26, 0.04), (1.06, -0.12)], 20, 5),
    'klein': ([(0.34, -0.84), (0.4, -1.0), (0.46, -1.12)], 11, 3),
}


def _horns(p, geo, look, profile, pal):
    kind = profile.get('horns')
    if kind == 'crest':
        bone = ramp(_mix(_mul(pal.base, 0.66), BONE, 0.45))
        for side in (-1, 1):
            for path in ([(0.32, -0.88), (0.5, -1.18), (0.72, -1.44)], [(0.64, -0.68), (0.9, -0.95), (1.16, -1.18)],
                         [(0.86, -0.38), (1.12, -0.58), (1.38, -0.74)]):
                spike = poly(tapered(geo.hs([(side * u, v) for u, v in path]), 13, 2), smooth=False)
                p.shade(spike, bone, 'shiny', light=(0.3, 0.3), reach=1.0)
        return
    if kind != 'tiefling':
        return
    path, w0, w1 = _HORNS.get(look.get('horns'), _HORNS['geschwungen'])
    horn_colors = ramp((70, 52, 60))
    for side in (-1, 1):
        pts = geo.hs([(side * u, v) for u, v in path])
        horn = poly(tapered(pts, w0, w1, 8), smooth=False)
        p.shade(horn, horn_colors, 'shiny', light=(0.35 if side < 0 else 0.6, 0.25), reach=1.0)
        full = spline(pts, 8, closed=False)
        ridges = []
        for i in range(3, len(full) - 2, 4):
            (ax, ay), (bx, by) = full[i - 1], full[i + 1]
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length * 9, dx / length * 9
            x, y = full[i]
            ridges.append([(x - nx, y - ny), (x + nx * 0.4, y + ny * 0.4 + 1), (x + nx, y + ny)])
        p.stroke(ridges, horn_colors[0], 1, clip=horn)
        p.stroke([[(x + 1, y + 1) for x, y in ridge] for ridge in ridges], horn_colors[3], 1, clip=horn)


def _hood_back(p, geo, pal):
    pts = geo.hs([(-1.3, 1.0), (-1.4, 0.0), (-1.18, -0.86), (-0.62, -1.34), (0, -1.44), (0.62, -1.34), (1.18, -0.86),
                  (1.4, 0.0), (1.3, 1.0), (0.8, 1.4), (-0.8, 1.4)])
    hood = poly(pts)
    dark = ramp(_mul(pal.cloth[1], 0.8))
    p.shade(hood, dark, 'soft', light=(0.5, 0.3))


def _hood_front(p, geo, pal):
    cloth = pal.cloth
    outer = poly(geo.hs([(-1.3, 1.0), (-1.4, 0.0), (-1.18, -0.86), (-0.62, -1.34), (0, -1.44), (0.62, -1.34),
                         (1.18, -0.86), (1.4, 0.0), (1.3, 1.0), (0.8, 1.32), (-0.8, 1.32)]))
    face = ellipse(geo.fx, geo.cy + 0.22 * geo.ry, 1.0 * geo.rx, 1.12 * geo.ry)
    rim = minus(outer, face)
    cowl = poly([(128 - 92 * geo.sw, 214), (128 - 70, 170), *geo.hs([(-1.1, 1.0), (-0.6, 1.3), (0, 1.36),
                                                                        (0.6, 1.3), (1.1, 1.0)]),
                 (128 + 70, 170), (128 + 92 * geo.sw, 214), (128 + 40, 222), (128, 216), (128 - 40, 222)])
    p.shade(cowl, cloth, 'matte', light=(0.3, 0.1))
    p.shade(rim, cloth, 'matte', light=(0.3, 0.15), reach=1.1)
    fold = geo.hs([(-0.4, -1.3), (-0.1, -1.0)])
    p.stroke([fold, geo.hs([(0.5, -1.25), (0.62, -1.0)])], cloth[1], 2, clip=rim)
    p.stroke([[(x, y) for x, y in spline(geo.hs([(-0.98, 0.9), (-1.0, 0.2), (-0.78, -0.6), (0, -0.92),
                                                (0.78, -0.6), (1.0, 0.2), (0.98, 0.9)]), 5, closed=False)]],
             cloth[3], 2, clip=rim)


def _helm_dome(geo):
    return poly(geo.hs([(-1.1, -0.05), (-1.16, -0.46), (-0.92, -0.92), (-0.5, -1.17), (0, -1.24), (0.5, -1.17),
                        (0.92, -0.92), (1.16, -0.46), (1.1, -0.05), (0.92, -0.18), (0.4, -0.26), (0, -0.28),
                        (-0.4, -0.26), (-0.92, -0.18)]))


def _accessory(p, geo, look, pal, head):
    acc = look.get('accessory', 'keins')
    steel, metal, cloth = pal.steel, pal.metal, pal.cloth
    if acc == 'kapuze':
        _hood_front(p, geo, pal)
    elif acc == 'stirnreif':
        path = geo.hs([(-1.02, -0.3), (-0.6, -0.44), (0, -0.5), (0.6, -0.44), (1.02, -0.3)])
        band = lines([path], 5)
        p.shade(band, metal, 'shiny', light=(0.3, 0.2))
        x, y = geo.H(0, -0.5)
        gem = poly([(x, y - 7), (x + 5, y), (x, y + 7), (x - 5, y)], smooth=False)
        p.shade(gem, pal.eye if look.get('eyes') else ramp(GEMS[1]), 'shiny', light=(0.3, 0.25))
        p.rim(gem, metal[0], 1)
    elif acc in ('helm', 'hoernerhelm'):
        dome = _helm_dome(geo)
        if acc == 'hoernerhelm':
            for side in (-1, 1):
                horn = poly(tapered(geo.hs([(side * 0.86, -0.7), (side * 1.3, -0.96), (side * 1.62, -1.3),
                                            (side * 1.7, -1.7)]), 18, 3, 8), smooth=False)
                p.shade(horn, ramp(BONE), 'shiny', light=(0.3, 0.3), reach=1.0)
                p.stroke([geo.hs([(side * 1.1, -0.98), (side * 1.18, -0.82)]),
                          geo.hs([(side * 1.38, -1.18), (side * 1.48, -1.04)])], ramp(BONE)[1], 2)
        p.shade(dome, steel, 'shiny', light=(0.3, 0.2), reach=1.05)
        for side in (-1, 1):
            guard = poly(geo.hs([(side * 1.1, -0.1), (side * 1.12, 0.4), (side * 0.98, 0.66), (side * 0.84, 0.5),
                                 (side * 0.88, -0.12)]))
            p.shade(guard, steel, 'shiny', light=(0.4 if side < 0 else 0.6, 0.2))
        band = lines([geo.hs([(-1.1, -0.14), (-0.5, -0.27), (0, -0.29), (0.5, -0.27), (1.1, -0.14)])], 6)
        p.shade(band, ramp(_mul(steel[2], 0.8)), 'shiny')
        p.dots(geo.hs([(-0.8, -0.24), (-0.4, -0.29), (0.4, -0.29), (0.8, -0.24)]), steel[4], 2)
        nasal = poly(geo.fs([(-0.07, -0.3), (0.07, -0.3), (0.06, 0.42), (0, 0.48), (-0.06, 0.42)]), smooth=False)
        p.shade(nasal, steel, 'shiny', light=(0.3, 0.1))
        p.stroke([geo.hs([(0, -1.22), (0, -0.34)])], steel[4], 2)
    elif acc == 'spitzhut':
        brim = ellipse(*geo.H(0, -0.62), 1.62 * geo.rx, 0.28 * geo.ry)
        cone = poly(geo.hs([(-0.84, -0.66), (-0.62, -1.1), (-0.36, -1.5), (-0.04, -1.8), (0.4, -1.84), (0.86, -1.68),
                            (0.5, -1.6), (0.3, -1.3), (0.52, -0.9), (0.84, -0.66)]))
        p.shade(brim, cloth, 'matte', light=(0.3, 0.3), reach=1.0)
        p.shade(cone, cloth, 'matte', light=(0.3, 0.2), reach=1.05)
        band = inter(rect(0, geo.H(0, -0.92)[1], S, geo.H(0, -0.76)[1]), cone)
        p.shade(band, metal, 'shiny')
        x, y = geo.H(0.86, -1.68)
        p.shade(ellipse(x, y, 4, 4), metal, 'shiny')
    elif acc == 'augenklappe':
        x, y = geo.F(-geo.eye_u, geo.eye_v)
        p.stroke([[geo.F(-1.0, 0.06), (x, y - 4)], [(x, y - 4), geo.F(0.3, -0.46), geo.F(1.04, -0.66)]], DARK, 3,
                 smooth=False)
        patch = poly([(x - 0.24 * geo.rx, y - 0.16 * geo.ry), (x + 0.22 * geo.rx, y - 0.18 * geo.ry),
                      (x + 0.2 * geo.rx, y + 0.12 * geo.ry), (x, y + 0.2 * geo.ry),
                      (x - 0.22 * geo.rx, y + 0.12 * geo.ry)])
        p.shade(patch, ramp((54, 44, 50)), 'shiny', light=(0.3, 0.25))
    elif acc == 'krone':
        y_band = -0.72
        band = poly(geo.hs([(-0.98, y_band + 0.14), (0.98, y_band + 0.14), (0.98, y_band - 0.08),
                            (-0.98, y_band - 0.08)]), smooth=False)
        points = []
        for i in range(5):
            u = -0.8 + i * 0.4
            points.append(poly(geo.hs([(u - 0.17, y_band - 0.06), (u, y_band - 0.48 - (0.08 if i == 2 else 0)),
                                       (u + 0.17, y_band - 0.06)]), smooth=False))
        crown = union(band, *points)
        p.shade(crown, metal, 'shiny', light=(0.3, 0.3), reach=1.05)
        for i in range(5):
            x, y = geo.H(-0.8 + i * 0.4, y_band - 0.5 - (0.08 if i == 2 else 0))
            p.shade(ellipse(x, y, 3, 3), metal, 'shiny', rim=False)
            gx, gy = geo.H(-0.8 + i * 0.4, y_band + 0.03)
            p.shade(ellipse(gx, gy, 4, 3.5), ramp(GEMS[i % 4]), 'shiny')
    elif acc == 'kopftuch':
        scarf = ramp(_mix(cloth[2], (255, 255, 255), 0.18))
        top = poly(geo.hs([(-1.1, -0.18), (-1.16, -0.5), (-0.92, -0.94), (-0.5, -1.18), (0, -1.24), (0.5, -1.18),
                           (0.92, -0.94), (1.16, -0.5), (1.12, -0.18), (0.6, -0.38), (0, -0.44), (-0.6, -0.38)]))
        p.shade(top, scarf, 'matte', light=(0.3, 0.2))
        p.stroke([geo.hs([(-1.04, -0.32), (-0.5, -0.5), (0, -0.56), (0.5, -0.5), (1.06, -0.32)])], scarf[3], 2,
                 clip=top)
        knot = ellipse(*geo.H(1.14, -0.3), 0.16 * geo.rx, 0.14 * geo.ry)
        tails = union(poly(tapered(geo.hs([(1.14, -0.24), (1.3, 0.1), (1.36, 0.5)]), 12, 6), smooth=False),
                      poly(tapered(geo.hs([(1.1, -0.2), (1.12, 0.2), (1.14, 0.6)]), 10, 5), smooth=False))
        p.shade(tails, scarf, 'matte', light=(0.3, 0.2))
        p.shade(knot, scarf, 'matte', light=(0.3, 0.3))
        p.dots(geo.hs([(-0.6, -0.8), (-0.1, -0.95), (0.4, -0.86), (-0.3, -0.6), (0.7, -0.6)]), scarf[1], 3)
    elif acc == 'federhut':
        hat = ramp(_mix(cloth[2], (40, 30, 40), 0.35))
        brim = poly(geo.hs([(-1.5, -0.48), (-0.9, -0.74), (0, -0.82), (0.9, -0.86), (1.56, -0.7), (1.2, -0.52),
                            (0, -0.5), (-1.1, -0.38)]))
        crown = poly(geo.hs([(-0.84, -0.62), (-0.86, -0.98), (-0.5, -1.32), (0.2, -1.38), (0.78, -1.16),
                             (0.86, -0.7)]))
        feather = poly(tapered(geo.hs([(0.5, -1.0), (0.9, -1.4), (1.4, -1.66), (1.9, -1.62)]), 14, 2, 8),
                       smooth=False)
        p.shade(feather, ramp((214, 52, 60)), 'matte', light=(0.3, 0.3), reach=1.0)
        p.stroke([geo.hs([(0.52, -1.0), (0.9, -1.38), (1.4, -1.62), (1.86, -1.6)])], WHITE, 1)
        p.shade(crown, hat, 'matte', light=(0.3, 0.2))
        band = inter(rect(0, geo.H(0, -0.82)[1], S, geo.H(0, -0.68)[1]), crown)
        p.shade(band, metal, 'shiny')
        p.shade(brim, hat, 'matte', light=(0.3, 0.3), reach=1.0)
    elif acc == 'blumenkranz':
        leaves = []
        flowers = []
        for i in range(9):
            u = -1.0 + i * 0.25
            v = -0.62 - 0.16 * (1 - u * u)
            leaves.append(geo.H(u + 0.12, v + 0.02))
            flowers.append(geo.H(u, v))
        for x, y in leaves:
            leaf = poly([(x - 7, y), (x, y - 4), (x + 7, y), (x, y + 4)])
            p.shade(leaf, ramp((80, 160, 70)), 'matte', light=(0.3, 0.3), reach=1.0)
        colors = ((240, 130, 170), (250, 246, 236), (250, 210, 80), (150, 180, 250))
        for i, (x, y) in enumerate(flowers):
            petals = union(*[ellipse(x + 5 * math.cos(a), y + 5 * math.sin(a), 3.6, 3.6)
                             for a in (k * 2 * math.pi / 5 - math.pi / 2 for k in range(5))])
            p.shade(petals, ramp(colors[i % 4]), 'matte', light=(0.3, 0.3), reach=1.0)
            p.flat(ellipse(x, y, 2.2, 2.2), (232, 180, 40))
    elif acc == 'kettenhaube':
        outer = poly(geo.hs([(-1.16, -0.4), (-0.94, -0.92), (-0.5, -1.18), (0, -1.24), (0.5, -1.18), (0.94, -0.92),
                             (1.16, -0.4), (1.2, 0.6), (1.12, 1.34), (0.6, 1.62), (0, 1.66), (-0.6, 1.62),
                             (-1.12, 1.34), (-1.2, 0.6)]))
        face = ellipse(geo.fx, geo.cy + 0.3 * geo.ry, 0.82 * geo.rx, 0.98 * geo.ry)
        coif = minus(outer, face)
        p.shade(coif, steel, 'shiny', light=(0.3, 0.2), reach=1.1)
        _chain(p, coif, steel)
        p.rim(face, steel[0], 2)
    elif acc == 'brille':
        for side in (-1, 1):
            x, y = geo.F(side * geo.eye_u, geo.eye_v + 0.02)
            r = 0.27 * geo.rx
            ring = minus(ellipse(x, y, r + 2, r + 2), ellipse(x, y, r - 1, r - 1))
            lens = ellipse(x, y, r - 1, r - 1)
            p.blend(lens, (210, 230, 255), 0.18)
            p.stroke([[(x - r * 0.5, y - r * 0.1), (x - r * 0.1, y - r * 0.5)]], WHITE, 2, clip=lens, smooth=False)
            p.shade(ring, metal, 'shiny', rim=False)
            p.stroke([[(x + side * (r + 1), y - 2), geo.F(side * 1.0, geo.eye_v - 0.04)]], metal[1], 2, smooth=False)
        a, b = geo.F(-geo.eye_u + 0.27, geo.eye_v), geo.F(geo.eye_u - 0.27, geo.eye_v)
        p.stroke([[a, (geo.fx, geo.eye_y - 3), b]], metal[2], 2)


def _ear_jewelry(p, geo, look, pal):
    kind = look.get('jewelry', 'keins')
    if kind in ('keins', 'nasenring', 'piercings') or not getattr(geo, 'lobes', None):
        return
    metal = pal.metal
    for side, (x, y) in zip((-1, 1), geo.lobes):
        if kind == 'ohrringe':
            p.stroke([[(x, y), (x, y + 6)]], metal[2], 2, smooth=False)
            gem = poly([(x, y + 5), (x + 4, y + 10), (x, y + 16), (x - 4, y + 10)], smooth=False)
            p.shade(gem, ramp(GEMS[0]), 'shiny', light=(0.3, 0.25))
            p.rim(gem, metal[0], 1)
        elif kind == 'kreolen':
            ring = minus(ellipse(x, y + 8, 7, 8), ellipse(x, y + 8, 5, 6))
            p.shade(ring, metal, 'shiny', rim=False)
        elif kind == 'ohrstecker':
            for i in range(3):
                p.shade(ellipse(x + side * (3 + i * 2), y - 6 - i * 8, 2.5, 2.5), metal, 'shiny', rim=False)


def _face_jewelry(p, geo, look, pal):
    kind = look.get('jewelry', 'keins')
    metal = pal.metal
    if kind == 'nasenring':
        x, y = geo.fx + 4, geo.nose_y + 3
        ring = minus(ellipse(x, y + 3, 4, 4), ellipse(x, y + 3, 2, 2))
        p.flat(inter(ring, rect(0, y + 1, S, S)), metal[3])
        p.flat(inter(ring, rect(x, y + 3, S, S)), metal[1])
    elif kind == 'piercings':
        bx, by = geo.F(geo.eye_u + 0.2, geo.eye_v - 0.32)
        p.shade(ellipse(bx, by - 2, 2, 2), metal, 'shiny', rim=False)
        p.shade(ellipse(bx + 1, by + 5, 2, 2), metal, 'shiny', rim=False)
        x, y = geo.fx - 7, geo.mouth_y + 4
        ring = minus(ellipse(x, y + 2, 4, 4), ellipse(x, y + 2, 2, 2))
        p.flat(inter(ring, rect(0, y + 1, S, S)), metal[3])


def _necklace(p, geo, look, pal):
    kind = look.get('necklace', 'keine')
    if kind in ('keine', None):
        return
    metal = pal.metal
    nw = geo.rx * 0.46
    top = max(178, int(geo.chin) + 4)
    path = [(128 - nw, top), (128 - nw * 0.8, top + 18), (128, top + 30), (128 + nw * 0.8, top + 18),
            (128 + nw, top)]
    curve = spline(path, 8, closed=False)
    if kind == 'halskette':
        p.dots(curve[::2], metal[3], 2)
        p.dots(curve[1::2], metal[1], 2)
    elif kind == 'amulett':
        p.stroke([path], metal[1], 2)
        x, y = 128, top + 40
        disc = ellipse(x, y, 9, 10)
        p.shade(disc, metal, 'shiny', light=(0.3, 0.25))
        p.shade(ellipse(x, y, 4, 4.5), ramp(GEMS[3]), 'shiny')
    elif kind == 'perlenkette':
        for x, y in curve[::3]:
            pearl = ellipse(x, y, 3.2, 3.2)
            p.shade(pearl, ramp((238, 232, 224)), 'shiny', light=(0.3, 0.3), reach=1.0)
    elif kind == 'zahnkette':
        p.stroke([path], (96, 70, 46), 2)
        for x, y in curve[4:-3:4]:
            tooth = poly([(x - 3, y), (x + 3, y), (x, y + 10)], smooth=False)
            p.shade(tooth, ramp(BONE), 'shiny', light=(0.3, 0.2))
    elif kind == 'halsband':
        y = top - 2
        band = poly([(128 - nw * 0.92, y), (128 + nw * 0.92, y), (128 + nw * 0.95, y + 7), (128 - nw * 0.95, y + 7)],
                    smooth=False)
        p.shade(band, ramp((52, 40, 56)), 'shiny')
        p.shade(ellipse(128, y + 6, 3.5, 4), ramp(GEMS[0]), 'shiny')
    elif kind == 'torques':
        y = max(top + 6, 186)
        ring = poly(tapered([(128 - nw * 1.25, y - 4), (128 - nw * 0.8, y + 6), (128, y + 10),
                             (128 + nw * 0.8, y + 6), (128 + nw * 1.25, y - 4)], 9, 9, 6), smooth=False)
        p.shade(ring, metal, 'shiny', light=(0.35, 0.05), reach=1.0)
        p.stroke([[(128 - nw * 1.1, y - 4), (128 - nw * 0.6, y + 3), (128, y + 6)]], metal[4], 1)


def _sparkles(p, frame):
    spots = (((44, 72), (214, 118), (58, 160)), ((54, 104), (206, 62), (198, 164)))[frame % 2]
    for x, y in spots:
        glow = union(rect(x - 1, y - 8, x + 1, y + 8), rect(x - 8, y - 1, x + 8, y + 1))
        p.flat(glow, HEAL_GLOW)
        p.dots([(x - 4, y - 4), (x + 3, y - 4), (x - 4, y + 3), (x + 3, y + 3)], HEAL_GLOW, 2)
        p.flat(rect(x - 2, y - 2, x + 2, y + 2), HEAL_CORE)


# --------------------------------------------------------------------------
# Zusammensetzen

COVERING = ('kapuze', 'helm', 'hoernerhelm', 'spitzhut', 'kopftuch', 'federhut', 'kettenhaube')


def portrait(look, profile, mood='idle', stage=0, glance=0, frame=0, style='pixel', finish=True):
    """Charakterbild 256 × 256 (RGBA) aus bereinigtem Aussehen und Rassen-/Gegnerprofil im Stil ``style``
    (STYLES; Unbekanntes zeichnet im Pixelstil). ``finish=False`` liefert die Zeichnung vor dem Rastern
    (Pixel) oder Glätten (Realistisch, Zeichnung), etwa um Mimik und Wunden genau zu prüfen; Skizze, Buntglas,
    Neon und Aquarell bearbeitet schon das Zeichnen selbst."""
    before = _style()
    _CURRENT.style = style if style in STYLES else 'pixel'
    try:
        img = _draw(look, profile, mood, stage, glance, frame)
        return _finish(img, look, profile) if finish else img
    finally:
        _CURRENT.style = before


def _finish(img, look, profile):
    style = _style()
    if style == 'pixel':
        return _pixelate(img, _stable_palette(look, profile))
    if style == 'realistisch':
        return _smooth(_grain_skin(img), soft=True)
    if style == 'zeichnung':
        return _smooth(img)
    return img  # Skizze, Buntglas, Neon und Aquarell bearbeitet schon _draw() (vor den Funken)


_PALETTES = {}


def _stable_palette(look, profile, colors=40):
    """Palette des Pixelstils je Figur: aus dem ruhigen Bild, dazu Blässe, Blut, Funken und Augenweiß. Dieselbe
    für jede Mimik und Verletzung, damit Kleidung und Haare beim Blinzeln oder Bluten nicht die Farbe wechseln."""
    key = (tuple(sorted(look.items())), repr(sorted(profile.items())), colors)
    palette = _PALETTES.get(key)
    if palette is None:
        calm = _draw(look, profile, 'idle', 0, 0, 0).convert('RGB')
        found = calm.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        rgb = found.getpalette()[:3 * colors]
        extra = [c for stage in (3, 4, 5) for c in Pal(look, profile, stage).skin]
        extra += [OUTLINE, DARK, WHITE, BLOOD, BLOOD_DARK, (240, 120, 120), _mix(WHITE, (226, 120, 120), 0.45),
                  HEAL_GLOW, HEAL_CORE, (200, 90, 100)]
        rgb += [v for c in extra for v in c]
        rgb += rgb[:3] * (256 - len(rgb) // 3)  # Rest mit der ersten Farbe füllen, nicht mit Schwarz
        palette = Image.new('P', (1, 1))
        palette.putpalette(rgb)
        if len(_PALETTES) > 64:
            _PALETTES.clear()
        _PALETTES[key] = palette
    return palette


def _draw(look, profile, mood, stage, glance, frame):
    geo = Geo(profile, look, glance)
    pal = Pal(look, profile, stage)
    p = Painter()
    acc = look.get('accessory', 'keins')
    hair_ok = not profile.get('no_hair') or bool(profile.get('hair_style'))
    hooded = acc in ('kapuze', 'kettenhaube')
    if acc == 'kapuze':
        _hood_back(p, geo, pal)
    if hair_ok and not hooded:
        _hair_back(p, geo, look, pal)
    body = poly(_shoulders(geo))
    _torso(p, geo, look, pal, profile, body)
    hair_mask = _hair_front_mask(geo, look, acc in COVERING) if hair_ok and not hooded else None
    skin, head = _skin(p, geo, look, profile, pal, hide_ears=hooded, hair_mask=hair_mask)
    _outfit_front(p, geo, look, pal, skin)
    if p.style in ('zeichnung', 'realistisch') and not profile.get('snout'):
        _blush(p, geo, pal, head, 0.24 if p.style == 'zeichnung' else 0.1)
    if p.style == 'realistisch':
        _soft_face(p, geo, pal, head, profile)
    if profile.get('snout'):
        _snout(p, geo, look, profile, pal, mood, stage, head)
    for side in (-1, 1):
        _eye(p, geo, look, profile, pal, side, mood, stage)
    if not profile.get('snout'):
        _brows(p, geo, look, pal, mood, stage)
    if not profile.get('snout'):
        _nose(p, geo, look, profile, pal)
        _mouth(p, geo, look, profile, pal, mood, stage)
    if p.style == 'realistisch':
        _soft_face(p, geo, pal, head, profile, True, mood, stage)
    _marks(p, geo, look, pal, head)
    _wounds(p, geo, stage, skin)
    _necklace(p, geo, look, pal)
    if not profile.get('no_beard'):
        _beard(p, geo, look, pal, head)
    _face_jewelry(p, geo, look, pal)
    if hair_ok and not hooded:
        _hair_front(p, geo, look, pal, acc in COVERING, head)
    if not hooded:  # nach den Haaren: Ohrringe schauen auch unter langem Haar hervor
        _ear_jewelry(p, geo, look, pal)
    if profile.get('horns') and acc not in ('helm', 'hoernerhelm', 'kettenhaube'):
        _horns(p, geo, look, profile, pal)
    _accessory(p, geo, look, pal, head)
    if profile.get('horns') == 'tiefling' and acc == 'kapuze':
        _horns(p, geo, look, profile, pal)
    p.outline()
    if mood == 'heal' and p.style == 'neon':  # die Funken leuchten mit
        _sparkles(p, frame)
    if p.style == 'skizze':
        p.img = _sketch(p.img)
    elif p.style == 'buntglas':
        p.img = _glass(p.img, skin)
    elif p.style == 'neon':
        p.img = _neon(p.img)
    elif p.style == 'aquarell':
        p.img = _watercolor(p.img)
    if mood == 'heal' and p.style != 'neon':  # nach Skizze, Glas und Aquarell: Die grünen Funken bleiben klar
        _sparkles(p, frame)
    return p.img


@lru_cache(maxsize=16)
def backdrop(base, glow, size=96, smooth=False):
    """Hintergrund für das Bildfeld: dunkler Rand, hellere Mitte, in Stufen gerastert wie ein 16-Bit-Menü.

    Mit ``smooth`` (alle Stile außer Pixel) ein fließender Verlauf ohne Raster."""
    base, glow = tuple(base[:3]), tuple(glow[:3])
    center = _mix(_mix(base, glow, 0.28), (255, 255, 255), 0.04)
    edge = _mul(base, 0.62)
    tones = tuple(_mix(center, edge, t) for t in (0.0, 0.25, 0.5, 0.75, 1.0))
    k = 128.0
    r = size * 0.62
    grad = _radial().transform((size, size), _AFFINE, (k / r, 0, k - size * 0.5 * k / r, 0, k / r,
                                                      k - size * 0.42 * k / r), resample=_BILINEAR, fillcolor=255)
    if not smooth:
        grad = ImageChops.add(grad, _bayer().crop((0, 0, size, size)), 1.0, -DITHER)
    luts = _luts((tones[4], tones[3], tones[2], tones[1], tones[0]), 'soft', 'realistisch' if smooth else 'pixel')
    return Image.merge('RGB', [grad.point(lut) for lut in luts]).convert('RGBA')
