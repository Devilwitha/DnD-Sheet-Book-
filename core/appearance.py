"""Aussehen von Figuren als 2D-Pixel-Sprite (32 × 32), je nach Rasse.

Ein Aussehen ist ein kleines Wörterbuch mit Auswahlwerten (Hautton, Frisur,
Haarfarbe, Bart, Augen, Kleidung, Zubehör, Merkmal). Rassentypisches kommt
automatisch dazu: spitze oder lange Ohren, Hörner, Hauer, Schnauze und Schuppen.
``render()`` setzt daraus Ebene für Ebene ein Pixelbild zusammen und zieht eine
dunkle Umrisslinie. Das Modul braucht kein Kivy; die Oberfläche macht aus den
Pixeln eine Textur (ui/avatar.py).

Gegner bekommen über ``enemy_sprite()`` eigene, aus dem Namen abgeleitete
Sprites (Goblin, Ork, Skelett, Wolf, Spinne, Mimic …).
"""
import hashlib
import random

SIZE = 32


def _c(value):
    value = value.lstrip('#')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _shade(color, factor):
    return tuple(max(0, min(255, int(v * factor))) for v in color)


def _mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


OUTLINE = _c('15101c')
WHITE = _c('f4f1ea')
GOLD = _c('e8b33c')
METAL = _c('a9b2c0')
BONE = _c('e6e0cf')
DARK = _c('1f1a24')

SKIN_HUMAN = ['f6d7c3', 'eac0a0', 'd9a47e', 'b97f57', '8d5a3b', '5e3a26']
SKIN_ELF = ['f8e2d4', 'eccab0', 'd2a07a', 'a8734f', 'c9d3e6', '7d6a8f']
SKIN_ORC = ['8fa86a', '7a9a5c', '93a184', '6f8a74', 'a3b08f', '6a7d4f']
SKIN_TIEFLING = ['c8434b', 'a0304a', '8a3f8f', '5b4aa8', 'd06a6a', 'b4b4c8']
SKIN_DRAGON = ['c9a227', 'b7b9c2', 'b06f36', '9c7a3c', 'b5562f', 'c23b2b', '3b6fc2', '3f9a4a', '3a3a44', 'e8ecf2']

HAIR_COLORS = ['1c1714', '4a3222', '7a4b2a', 'b07a3c', 'd9b45a', 'efe0a8', 'a8381f', 'd06a2a',
               'c8c8d0', 'f2f2f2', '4b6bd6', '7d4bd6', '3fae6b', 'd64b8a']
EYE_COLORS = ['3b6fc2', '3f8a4a', '6b4226', '2a2a2a', '9a7b3a', '8a8a9a', 'c23b2b', 'f5c542', '7d4bd6']
OUTFIT_COLORS = ['7a2e2e', '2e4a7a', '2e6a4a', '5a3e7a', '7a5a2e', '4a4a52', 'b08a3e', '2e6e7a', 'c9c9d1']

OPTIONS = {
    'hair_style': ['kurz', 'lang', 'zopf', 'locken', 'irokese', 'dutt', 'glatze'],
    'beard': ['keiner', 'stoppeln', 'kurz', 'lang', 'schnurrbart'],
    'outfit': ['tunika', 'leder', 'robe', 'platte', 'umhang'],
    'accessory': ['keins', 'kapuze', 'stirnreif', 'helm', 'spitzhut', 'augenklappe', 'ohrring'],
    'mark': ['keine', 'narbe', 'bemalung', 'sommersprossen', 'tattoo'],
}
PALETTES = {'hair_color': HAIR_COLORS, 'eyes': EYE_COLORS, 'outfit_color': OUTFIT_COLORS}

LABELS = {
    'skin': 'Hautton', 'hair_style': 'Frisur', 'hair_color': 'Haarfarbe', 'beard': 'Bart', 'eyes': 'Augen',
    'outfit': 'Kleidung', 'outfit_color': 'Kleidungsfarbe', 'accessory': 'Zubehör', 'mark': 'Merkmal',
    'kurz': 'Kurz', 'lang': 'Lang', 'zopf': 'Zopf', 'locken': 'Locken', 'irokese': 'Irokese', 'dutt': 'Dutt',
    'glatze': 'Glatze', 'keiner': 'Keiner', 'stoppeln': 'Stoppeln', 'schnurrbart': 'Schnurrbart',
    'tunika': 'Tunika', 'leder': 'Lederrüstung', 'robe': 'Robe', 'platte': 'Plattenrüstung', 'umhang': 'Umhang',
    'keins': 'Nichts', 'kapuze': 'Kapuze', 'stirnreif': 'Stirnreif', 'helm': 'Helm', 'spitzhut': 'Spitzhut',
    'augenklappe': 'Augenklappe', 'ohrring': 'Ohrringe', 'keine': 'Keines', 'narbe': 'Narbe',
    'bemalung': 'Kriegsbemalung', 'sommersprossen': 'Sommersprossen', 'tattoo': 'Tätowierung',
}

# Rassenprofile: Hautpalette und automatische Merkmale.
RACES = {
    'mensch': {'label': 'Mensch', 'skins': SKIN_HUMAN, 'ears': 'rund'},
    'elf': {'label': 'Elf', 'skins': SKIN_ELF, 'ears': 'lang'},
    'halbelf': {'label': 'Halbelf', 'skins': SKIN_HUMAN, 'ears': 'spitz'},
    'zwerg': {'label': 'Zwerg', 'skins': SKIN_HUMAN[:5], 'ears': 'rund', 'head': 'breit', 'beard': 'lang'},
    'halbling': {'label': 'Halbling', 'skins': SKIN_HUMAN, 'ears': 'spitz_klein', 'head': 'rund'},
    'gnom': {'label': 'Gnom', 'skins': SKIN_HUMAN, 'ears': 'spitz', 'head': 'rund', 'nose': 'gross'},
    'halbork': {'label': 'Halbork', 'skins': SKIN_ORC, 'ears': 'spitz', 'head': 'breit', 'tusks': True},
    'tiefling': {'label': 'Tiefling', 'skins': SKIN_TIEFLING, 'ears': 'spitz', 'horns': 'tiefling', 'glow': True},
    'drachenblütiger': {'label': 'Drachenblütiger', 'skins': SKIN_DRAGON, 'ears': None, 'snout': True,
                        'horns': 'crest', 'scales': True, 'no_hair': True, 'no_beard': True},
}

# Gegnerprofile (englische Namen aus enemies.json und deutsche Varianten)
ENEMIES = {
    'goblin': {'skins': ['6f9a3e'], 'ears': 'riesig', 'head': 'klein', 'eyes': 'f5c542', 'outfit': 'leder',
               'outfit_color': '7a5a2e', 'hair_style': 'glatze'},
    'orc': {'skins': ['7a9a5c'], 'ears': 'spitz', 'head': 'breit', 'tusks': True, 'eyes': 'c23b2b',
            'outfit': 'leder', 'outfit_color': '4a4a52', 'hair_style': 'irokese', 'hair_color': '1c1714'},
    'skeleton': {'kind': 'skeleton'},
    'kobold': {'skins': ['b5562f'], 'ears': None, 'head': 'klein', 'snout': True, 'horns': 'crest',
               'scales': True, 'no_hair': True, 'eyes': 'f5c542', 'outfit': 'leder', 'outfit_color': '7a5a2e'},
    'zombie': {'skins': ['8a9a7a'], 'ears': 'rund', 'eyes': 'c8c8c0', 'outfit': 'tunika', 'outfit_color': '4a4a52',
               'hair_style': 'lang', 'hair_color': '2a2620', 'torn': True},
    'bugbear': {'skins': ['8a5a2e'], 'ears': 'rund', 'head': 'breit', 'eyes': 'f5c542', 'nose': 'gross',
                'hair_style': 'locken', 'hair_color': '6b4226', 'outfit': 'leder', 'outfit_color': '4a3222'},
    'gnoll': {'skins': ['b08a4a'], 'ears': 'wolf', 'snout': True, 'spots': True, 'eyes': 'f5c542', 'no_hair': True,
              'hair_style': 'irokese', 'hair_color': '3a2a1a', 'outfit': 'leder', 'outfit_color': '5a3e2e'},
    'ogre': {'skins': ['b8a06a'], 'ears': 'rund', 'head': 'breit', 'tusks': True, 'eyes': '6b4226',
             'hair_style': 'kurz', 'hair_color': '1c1714', 'outfit': 'leder', 'outfit_color': '7a5a2e'},
    'troll': {'skins': ['5f8a5a'], 'ears': 'spitz', 'nose': 'lang', 'eyes': 'c23b2b', 'hair_style': 'lang',
              'hair_color': '2e4a2e', 'outfit': 'tunika', 'outfit_color': '4a3222', 'torn': True},
    'wolf': {'kind': 'wolf', 'fur': '8a8a92', 'eyes': 'f5c542'},
    'dire wolf': {'kind': 'wolf', 'fur': '4a4a52', 'eyes': 'c23b2b'},
    'giant spider': {'kind': 'spider'},
    'dragon wyrmling': {'kind': 'dragon', 'skins': ['c23b2b']},
    'mimic': {'kind': 'mimic'},
}
_ENEMY_ALIASES = {
    'ork': 'orc', 'skelett': 'skeleton', 'grottenschrat': 'bugbear', 'oger': 'ogre', 'spinne': 'giant spider',
    'riesenspinne': 'giant spider', 'schreckenswolf': 'dire wolf', 'drache': 'dragon wyrmling',
    'drachennestling': 'dragon wyrmling', 'spider': 'giant spider', 'dragon': 'dragon wyrmling',
}


def race_key(race):
    """'Elf (Hochelf)' -> 'elf'; unbekannte Rassen werden wie Menschen gezeichnet."""
    word = str(race or '').strip().split(' ')[0].split('(')[0].casefold()
    return word if word in RACES else 'mensch'


def race_profile(race):
    return RACES[race_key(race)]


def skin_palette(race):
    return race_profile(race)['skins']


def _seed_random(seed):
    digest = hashlib.sha256(str(seed).encode('utf-8')).digest()
    return random.Random(int.from_bytes(digest[:8], 'big'))


def default_appearance(race='', seed=''):
    """Stimmiges Zufallsaussehen, für denselben Startwert immer gleich."""
    rnd = _seed_random(f'{race_key(race)}|{seed}')
    profile = race_profile(race)
    look = {
        'skin': rnd.randrange(len(profile['skins'])),
        'hair_style': rnd.choice(['kurz', 'lang', 'zopf', 'locken', 'dutt', 'kurz', 'lang']),
        'hair_color': rnd.choice(HAIR_COLORS[:10]),
        'beard': profile.get('beard') or rnd.choice(['keiner', 'keiner', 'keiner', 'stoppeln', 'kurz']),
        'eyes': rnd.choice(EYE_COLORS[:6]),
        'outfit': rnd.choice(OPTIONS['outfit']),
        'outfit_color': rnd.choice(OUTFIT_COLORS),
        'accessory': rnd.choice(['keins', 'keins', 'keins', 'kapuze', 'stirnreif', 'ohrring']),
        'mark': rnd.choice(['keine', 'keine', 'keine', 'sommersprossen', 'narbe']),
    }
    if profile.get('glow'):
        look['eyes'] = rnd.choice(['f5c542', 'c23b2b', '7d4bd6'])
    return look


def random_appearance(race=''):
    return default_appearance(race, random.random())


def normalize(look, race='', seed=''):
    """Bereinigt gespeicherte oder empfangene Werte; Unbekanntes wird durch Standardwerte ersetzt."""
    base = default_appearance(race, seed)
    if not isinstance(look, dict):
        return base
    out = dict(base)
    skin = look.get('skin')
    if isinstance(skin, int) and not isinstance(skin, bool):
        out['skin'] = max(0, min(skin, 31))
    for key, values in OPTIONS.items():
        if look.get(key) in values:
            out[key] = look[key]
    for key, values in PALETTES.items():
        value = look.get(key)
        if isinstance(value, str) and value.lower() in values:
            out[key] = value.lower()
    return out


def cycle(look, key, step, race=''):
    """Nächster oder vorheriger Wert für eine Einstellung (Editor-Pfeile)."""
    look = dict(look)
    if key == 'skin':
        look['skin'] = (look.get('skin', 0) + step) % len(skin_palette(race))
        return look
    values = OPTIONS.get(key) or PALETTES.get(key)
    if not values:
        return look
    current = look.get(key)
    index = values.index(current) if current in values else 0
    look[key] = values[(index + step) % len(values)]
    return look


def value_label(look, key, race=''):
    if key == 'skin':
        return f"Ton {look.get('skin', 0) % len(skin_palette(race)) + 1}"
    value = look.get(key)
    if key in PALETTES:
        return ''
    return LABELS.get(value, str(value))


def swatch(look, key, race=''):
    """Farbe (RGB 0–255) einer Farbauswahl für die Vorschau im Editor, sonst None."""
    if key == 'skin':
        palette = skin_palette(race)
        return _c(palette[look.get('skin', 0) % len(palette)])
    if key in PALETTES:
        return _c(look.get(key) or PALETTES[key][0])
    return None


# --------------------------------------------------------------------------
# Pixel-Zeichenfläche

class _Canvas:
    def __init__(self, size=SIZE):
        self.size = size
        self.px = [[None] * size for _ in range(size)]

    def put(self, x, y, color):
        if color is not None and 0 <= x < self.size and 0 <= y < self.size:
            self.px[y][x] = color

    def get(self, x, y):
        if 0 <= x < self.size and 0 <= y < self.size:
            return self.px[y][x]
        return None

    def erase(self, x, y):
        if 0 <= x < self.size and 0 <= y < self.size:
            self.px[y][x] = None

    def rect(self, x0, y0, x1, y1, color):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put(x, y, color)

    def ellipse_pixels(self, cx, cy, rx, ry):
        for y in range(self.size):
            for x in range(self.size):
                dx, dy = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                if dx * dx + dy * dy <= 1.0:
                    yield x, y, dx, dy

    def ellipse(self, cx, cy, rx, ry, color, shade=None, where=None):
        for x, y, dx, dy in self.ellipse_pixels(cx, cy, rx, ry):
            if where is not None and not where(x, y):
                continue
            self.put(x, y, shade if shade is not None and dx > 0.5 else color)

    def mirror_put(self, x, y, color):
        self.put(x, y, color)
        self.put(SIZE - 1 - x, y, color)

    def outline(self, color=OUTLINE):
        solid = [[c is not None for c in row] for row in self.px]
        for y in range(self.size):
            for x in range(self.size):
                if solid[y][x]:
                    continue
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < self.size and 0 <= ny < self.size and solid[ny][nx]:
                        self.px[y][x] = color
                        break

    def rows(self):
        return [[(c[0], c[1], c[2], c[3] if len(c) > 3 else 255) if c is not None else None for c in row]
                for row in self.px]


# --------------------------------------------------------------------------
# Humanoide Figuren

_HEADS = {'normal': (16, 13.5, 6.5, 7.5), 'breit': (16, 13.8, 7.5, 7.2), 'rund': (16, 14, 7, 7),
          'klein': (16, 14.5, 6, 6.5)}

_EARS = {
    'rund': [(9, 13), (9, 14), (9, 15)],
    'spitz': [(9, 12), (9, 13), (9, 14), (8, 11), (8, 12), (7, 10)],
    'spitz_klein': [(9, 13), (9, 14), (8, 12), (8, 13)],
    'lang': [(9, 12), (9, 13), (9, 14), (9, 15), (8, 11), (8, 12), (8, 13), (7, 10), (7, 11), (6, 9), (6, 10), (5, 8)],
    'riesig': [(9, 12), (9, 13), (9, 14), (9, 15), (8, 12), (8, 13), (8, 14), (7, 12), (7, 13), (7, 14), (6, 11),
               (6, 12), (6, 13), (5, 11), (5, 12), (4, 10), (4, 11), (3, 10)],
    'wolf': [(10, 6), (10, 5), (9, 5), (9, 4), (9, 3), (10, 4), (11, 5), (11, 6)],
}


def _torso(cv, color, shade):
    cv.rect(10, 24, 21, 24, color)
    cv.rect(8, 25, 23, 25, color)
    cv.rect(5, 26, 26, 31, color)
    cv.erase(5, 26)
    cv.erase(26, 26)
    for y in range(25, 32):
        for x in range(22, 27):
            if cv.get(x, y) is not None:
                cv.put(x, y, shade)


def _outfit(cv, look, skin, rnd, torn=False):
    oc = _c(look['outfit_color'])
    os_, ol = _shade(oc, 0.72), _mix(oc, (255, 255, 255), 0.25)
    kind = look['outfit']
    if kind == 'platte':
        _torso(cv, METAL, _shade(METAL, 0.78))
        cv.rect(6, 26, 9, 27, _mix(METAL, (255, 255, 255), 0.35))
        cv.rect(22, 26, 25, 27, _shade(METAL, 0.9))
        cv.rect(14, 26, 17, 31, oc)
        cv.rect(14, 26, 17, 26, ol)
        cv.rect(12, 24, 19, 24, _shade(METAL, 0.85))
    else:
        _torso(cv, oc, os_)
    if kind == 'tunika':
        for x, y in ((14, 24), (15, 24), (16, 24), (17, 24), (15, 25), (16, 25)):
            cv.put(x, y, skin)
    elif kind == 'leder':
        strap = _shade(oc, 0.55)
        for i in range(7):
            cv.put(8 + i * 2, 25 + i, strap)
            cv.put(9 + i * 2, 25 + i, strap)
        cv.put(11, 27, ol)
        cv.put(19, 29, ol)
    elif kind == 'robe':
        for x, y in ((15, 24), (16, 24), (15, 25), (16, 25), (15, 26), (16, 26)):
            cv.put(x, y, skin)
        for x, y in ((13, 24), (14, 25), (14, 26), (15, 27), (16, 27), (17, 26), (17, 25), (18, 24)):
            cv.put(x, y, GOLD)
    elif kind == 'umhang':
        cv.put(10, 23, oc)
        cv.put(21, 23, oc)
        cv.rect(14, 24, 17, 24, os_)
        cv.put(15, 25, GOLD)
        cv.put(16, 25, GOLD)
    if torn:
        for _ in range(6):
            x, y = rnd.randrange(7, 25), rnd.randrange(27, 32)
            cv.put(x, y, skin)


def _hair_back(cv, look, hc, hs, head):
    style = look['hair_style']
    cx, cy, rx, ry = head
    if style == 'lang':
        cv.ellipse(cx, cy + 1, rx + 2, ry + 2.5, hc, hs, where=lambda x, y: y >= 10 and y <= 25)
    elif style == 'locken':
        cv.ellipse(cx, cy, rx + 2.2, ry + 1.5, hc, hs, where=lambda x, y: y <= 17)
        for x in (int(cx - rx) - 2, int(cx + rx) + 1):
            for y in (8, 11, 14):
                cv.erase(x, y)


def _hair_front(cv, look, hc, hs, head):
    style = look['hair_style']
    cx, cy, rx, ry = head
    top = int(cy - ry)
    if style == 'glatze':
        return
    if style == 'irokese':
        cv.rect(14, top - 4, 17, top + 3, hc)
        cv.rect(16, top - 4, 17, top + 3, hs)
        return
    cv.ellipse(cx, cy, rx + 1, ry + 1, hc, hs, where=lambda x, y: y <= top + 3)
    for y in range(top + 3, top + 7):
        cv.put(int(cx - rx), y, hc)
        cv.put(int(cx + rx) - 1, y, hs)
    if style in ('lang', 'locken'):
        for y in range(top + 3, int(cy) + 5):
            cv.put(int(cx - rx) - 1, y, hc)
            cv.put(int(cx + rx), y, hs)
    if style == 'zopf':
        for y in range(15, 28):
            cv.put(23, y, hc if y % 2 else hs)
            cv.put(24, y, hs if y % 2 else hc)
        cv.rect(23, 24, 24, 24, GOLD)
    if style == 'dutt':
        cv.ellipse(16, top - 1.5, 2.8, 2.6, hc, hs)


def _beard(cv, look, hc, hs, skin, head):
    style = look['beard']
    cx, cy, rx, ry = head
    if style == 'keiner':
        return
    mouth = {(14, 18), (15, 18), (16, 18), (17, 18)}
    jaw = [(x, y) for x, y, _dx, _dy in cv.ellipse_pixels(cx, cy, rx, ry) if y >= 16]
    if style == 'stoppeln':
        for x, y in jaw:
            if (x, y) not in mouth and y >= 17:
                cv.put(x, y, _mix(skin, hs, 0.35 if (x * 7 + y * 3) % 4 else 0.55))
        return
    if style == 'schnurrbart':
        cv.rect(13, 17, 18, 17, hc)
        cv.put(12, 18, hc)
        cv.put(19, 18, hc)
        return
    for x, y in jaw:
        if (x, y) not in mouth:
            cv.put(x, y, hs if x >= 19 else hc)
    cv.rect(14, 17, 17, 17, hc)
    if style == 'lang':
        cv.ellipse(16, 22, 5, 5.5, hc, hs, where=lambda x, y: y >= 19)
        for y in range(21, 27, 2):
            cv.put(15, y, hs)


def _face(cv, look, profile, skin, head, rnd):
    cx, cy, rx, ry = head
    eye_y = 14 if not profile.get('snout') else 13
    eye = _c(look['eyes'])
    brow = _shade(_c(look['hair_color']), 0.8) if not profile.get('no_hair') else _shade(skin, 0.55)
    if profile.get('glow'):
        for x in (12, 13, 18, 19):
            cv.put(x, eye_y, eye)
    else:
        cv.put(12, eye_y, WHITE)
        cv.put(13, eye_y, eye)
        cv.put(18, eye_y, eye)
        cv.put(19, eye_y, WHITE)
    for x in (12, 13, 18, 19):
        cv.put(x, eye_y - 2, brow)
    skin_dark = _shade(skin, 0.72)
    if profile.get('snout'):
        jaw = _shade(skin, 0.88)
        cv.ellipse(16, 18.5, 4.2, 2.6, skin, jaw, where=lambda x, y: y >= 17)
        cv.rect(13, 19, 18, 20, jaw)
        cv.put(14, 16, DARK)
        cv.put(17, 16, DARK)
        cv.rect(12, 19, 19, 19, _shade(skin, 0.5))
        cv.put(13, 20, WHITE)
        cv.put(18, 20, WHITE)
    else:
        nose = profile.get('nose')
        if nose == 'gross':
            for x, y in ((15, 15), (16, 15), (14, 16), (15, 16), (16, 16), (17, 16), (15, 17), (16, 17)):
                cv.put(x, y, skin_dark)
            cv.put(15, 15, _mix(skin, (255, 255, 255), 0.3))
        elif nose == 'lang':
            cv.rect(15, 15, 16, 19, skin_dark)
            cv.put(15, 15, skin)
        else:
            cv.put(15, 16, skin_dark)
            cv.put(16, 16, skin_dark)
        lip = _mix(skin_dark, (150, 40, 50), 0.45)
        cv.rect(14, 18, 17, 18, lip)
    if profile.get('tusks'):
        for x in (13, 18):
            cv.put(x, 18, WHITE)
            cv.put(x, 17, WHITE)
    if profile.get('scales'):
        for x, y, _dx, _dy in list(cv.ellipse_pixels(cx, cy, rx, ry)):
            if (x * 3 + y * 5) % 7 == 0 and cv.get(x, y) == skin:
                cv.put(x, y, _shade(skin, 0.82))
    if profile.get('spots'):
        for x, y in ((11, 9), (20, 10), (12, 19), (21, 16), (10, 15)):
            cv.put(x, y, _shade(skin, 0.6))
    mark = look['mark']
    if mark == 'narbe':
        for x, y in ((20, 11), (19, 12), (19, 13), (18, 15), (18, 16)):
            cv.put(x, y, _c('e59a9a'))
    elif mark == 'bemalung':
        paint = _mix(_c(look['outfit_color']), (255, 255, 255), 0.2)
        cv.rect(11, 16, 13, 16, paint)
        cv.rect(18, 16, 20, 16, paint)
    elif mark == 'sommersprossen':
        for x, y in ((12, 16), (13, 17), (11, 17), (19, 16), (18, 17), (20, 17)):
            cv.put(x, y, _shade(skin, 0.78))
    elif mark == 'tattoo':
        for x, y in ((20, 16), (21, 17), (20, 18)):
            cv.put(x, y, _c('2e4a9a'))


def _horns(cv, kind, skin):
    if kind == 'tiefling':
        horn, tip = _c('3a2a2e'), _c('6a5458')
        for x, y in ((11, 7), (12, 7), (10, 6), (11, 6), (10, 5), (11, 5), (9, 4), (10, 4), (9, 3), (10, 3), (10, 2)):
            cv.mirror_put(x, y, horn)
        cv.mirror_put(10, 2, tip)
        cv.mirror_put(11, 5, _shade(horn, 1.4))
    elif kind == 'crest':
        horn = _mix(_shade(skin, 0.6), BONE, 0.45)
        for x, y in ((10, 7), (11, 7), (9, 6), (10, 6), (8, 5), (9, 5), (7, 4), (8, 4), (6, 3), (7, 3)):
            cv.mirror_put(x, y, horn)
        cv.mirror_put(6, 3, _mix(horn, BONE, 0.6))


def _accessory(cv, look, head, hood_face):
    acc = look['accessory']
    cx, cy, rx, ry = head
    top = int(cy - ry)
    oc = _c(look['outfit_color'])
    if acc == 'kapuze':
        hc, hs = _shade(oc, 0.9), _shade(oc, 0.65)
        cv.ellipse(cx, cy, rx + 2, ry + 1.8, hc, hs,
                   where=lambda x, y: (x, y) not in hood_face and y <= 23)
    elif acc == 'stirnreif':
        for x in range(int(cx - rx) + 1, int(cx + rx)):
            if cv.get(x, top + 4) is not None:
                cv.put(x, top + 4, GOLD)
        cv.put(15, top + 4, _c('d64b8a'))
        cv.put(16, top + 4, _c('d64b8a'))
    elif acc == 'helm':
        light, dark = _mix(METAL, (255, 255, 255), 0.3), _shade(METAL, 0.75)
        cv.ellipse(cx, cy, rx + 1, ry + 1, METAL, dark, where=lambda x, y: y <= top + 4)
        cv.rect(int(cx - rx), top + 4, int(cx + rx) - 1, top + 4, dark)
        cv.rect(15, top + 5, 16, top + 9, METAL)
        cv.put(13, top + 1, light)
        cv.put(12, top + 2, light)
    elif acc == 'spitzhut':
        cv.rect(7, top + 2, 24, top + 3, oc)
        cv.rect(7, top + 3, 24, top + 3, _shade(oc, 0.7))
        for i, y in enumerate(range(top + 1, top - 7, -1)):
            half = max(0, 6 - i)
            shift = 1 if i > 4 else 0
            cv.rect(16 - half + shift, y, 15 + half + shift, y, oc)
            cv.put(15 + half + shift, y, _shade(oc, 0.7))
        cv.rect(10, top + 1, 21, top + 1, GOLD)
    elif acc == 'augenklappe':
        cv.rect(12, 13, 13, 15, DARK)
        for x, y in ((14, 12), (15, 11), (16, 11), (17, 10), (18, 10), (19, 10), (20, 9), (21, 9), (11, 12), (10, 12)):
            cv.put(x, y, DARK)
    elif acc == 'ohrring':
        cv.put(8, 16, GOLD)
        cv.put(23, 16, GOLD)


def _humanoid(look, profile, rnd, kind_override=None, outline=True):
    cv = _Canvas()
    palette = profile['skins']
    skin = _c(palette[look.get('skin', 0) % len(palette)])
    skin_shade = _shade(skin, 0.84)
    hc = _c(look['hair_color'])
    hs = _shade(hc, 0.72)
    head = _HEADS[profile.get('head', 'normal')]
    cx, cy, rx, ry = head
    hair_allowed = not profile.get('no_hair') or profile.get('hair_style')
    if hair_allowed and look['accessory'] not in ('kapuze',):
        _hair_back(cv, look, hc, hs, head)
    _outfit(cv, look, skin, rnd, profile.get('torn'))
    cv.rect(13, 20, 18, 24, skin_shade)
    cv.rect(13, 20, 16, 23, skin)
    ears = profile.get('ears')
    if ears and look['accessory'] != 'kapuze':
        for x, y in _EARS[ears]:
            cv.mirror_put(x, y, skin)
            if ears != 'wolf':
                cv.put(SIZE - 1 - x, y, skin_shade)
        if ears in ('spitz', 'lang', 'riesig'):
            cv.mirror_put(9, 13, _shade(skin, 0.7))
    hood_face = {(x, y) for x, y, _dx, _dy in cv.ellipse_pixels(cx, cy + 1, rx - 0.6, ry - 0.4)}
    cv.ellipse(cx, cy, rx, ry, skin, skin_shade)
    _face(cv, look, profile, skin, head, rnd)
    if not profile.get('no_beard'):
        _beard(cv, look, hc, hs, skin, head)
    if hair_allowed and look['accessory'] not in ('kapuze', 'helm', 'spitzhut'):
        _hair_front(cv, look, hc, hs, head)
    if profile.get('horns') and look['accessory'] != 'kapuze':
        _horns(cv, profile['horns'], skin)
    _accessory(cv, look, head, hood_face)
    if profile.get('horns') == 'tiefling' and look['accessory'] == 'kapuze':
        _horns(cv, 'tiefling', skin)
    if outline:
        cv.outline()
    return cv


# --------------------------------------------------------------------------
# Tiere und Monster

def _skeleton():
    cv = _Canvas()
    bone, shade = BONE, _shade(BONE, 0.8)
    for y in range(25, 32, 2):
        cv.rect(8 if y > 25 else 10, y, 23 if y > 25 else 21, y, bone)
        cv.rect(20, y, 23 if y > 25 else 21, y, shade)
    cv.rect(15, 21, 16, 31, shade)
    cv.ellipse(16, 13, 6.5, 7, bone, shade)
    cv.rect(11, 13, 13, 15, DARK)
    cv.rect(18, 13, 20, 15, DARK)
    cv.put(15, 17, DARK)
    cv.put(16, 17, DARK)
    for x in range(13, 19):
        cv.put(x, 19, DARK if x % 2 else WHITE)
    cv.rect(12, 20, 19, 20, shade)
    cv.put(12, 14, _c('c23b2b'))
    cv.put(19, 14, _c('c23b2b'))
    cv.outline()
    return cv


def _wolf(fur_hex, eye_hex):
    cv = _Canvas()
    fur = _c(fur_hex)
    fur_dark, fur_light = _shade(fur, 0.75), _mix(fur, (255, 255, 255), 0.45)
    _torso(cv, fur, fur_dark)
    for x, y in ((9, 2), (9, 3), (10, 3), (9, 4), (10, 4), (11, 4), (9, 5), (10, 5), (11, 5), (12, 5),
                 (9, 6), (10, 6), (11, 6), (12, 6), (13, 6), (9, 7), (10, 7), (11, 7), (12, 7)):
        cv.mirror_put(x, y, fur)
    for x, y in ((10, 5), (10, 6), (11, 6)):
        cv.mirror_put(x, y, _shade(fur, 0.55))
    cv.ellipse(16, 13, 7, 6.5, fur, fur_dark)
    cv.ellipse(16, 18.5, 3.2, 3, fur_light, _shade(fur_light, 0.85))
    cv.rect(15, 15, 16, 16, DARK)
    cv.rect(14, 20, 17, 20, _shade(fur, 0.45))
    eye = _c(eye_hex)
    cv.put(12, 12, eye)
    cv.put(13, 12, DARK)
    cv.put(18, 12, DARK)
    cv.put(19, 12, eye)
    cv.ellipse(16, 23, 6, 3, fur_light, where=lambda x, y: y >= 21)
    cv.outline()
    return cv


def _spider():
    cv = _Canvas()
    body, shade = _c('2c2433'), _c('1f1926')
    legs = _c('3a3044')
    for i, (dx, dy) in enumerate(((-1, -1), (-1, 0), (-1, 1), (-1, 2))):
        y0 = 15 + i * 3
        for step in range(8):
            x = 10 - step
            y = y0 + (step // 3) * dy - (2 if step < 3 else 0) + (1 if step > 5 else 0)
            cv.mirror_put(x, y, legs)
    cv.ellipse(16, 23, 8, 7, body, shade)
    cv.ellipse(16, 13, 5, 4.5, body, shade)
    red = _c('c23b2b')
    for x, y in ((15, 21), (16, 21), (15, 22), (16, 22), (14, 24), (17, 24), (15, 25), (16, 25), (15, 23), (16, 23)):
        cv.put(x, y, red)
    for x, y in ((13, 12), (15, 11), (16, 11), (18, 12), (14, 13), (17, 13)):
        cv.put(x, y, _c('ff5a4a'))
    cv.put(14, 17, BONE)
    cv.put(17, 17, BONE)
    cv.outline()
    return cv


def _dragon(skin_hex):
    profile = {'skins': [skin_hex], 'ears': None, 'snout': True, 'horns': 'crest', 'scales': True,
               'no_hair': True, 'no_beard': True, 'head': 'breit'}
    look = {'skin': 0, 'hair_style': 'glatze', 'hair_color': '1c1714', 'beard': 'keiner', 'eyes': 'f5c542',
            'outfit': 'tunika', 'outfit_color': skin_hex, 'accessory': 'keins', 'mark': 'keine'}
    cv = _humanoid(look, profile, random.Random(1))
    wing, wing_dark = _shade(_c(skin_hex), 0.7), _shade(_c(skin_hex), 0.5)
    for y in range(2, 14):
        for x in range(0, max(0, 7 - (y - 2) // 2)):
            if cv.get(x, y) is None:
                cv.put(x, y, wing if (x + y) % 3 else wing_dark)
            if cv.get(SIZE - 1 - x, y) is None:
                cv.put(SIZE - 1 - x, y, wing if (x + y) % 3 else wing_dark)
    torso_skin = _mix(_c(skin_hex), BONE, 0.35)
    for y in range(26, 32):
        cv.rect(12, y, 19, y, torso_skin if y % 2 else _shade(torso_skin, 0.85))
    cv.outline()
    return cv


def _mimic():
    cv = _Canvas()
    wood, wood_dark, band = _c('8a5a2e'), _c('6b4222'), _c('c9a227')
    cv.rect(5, 16, 26, 31, wood)
    cv.rect(5, 16, 26, 17, wood_dark)
    cv.rect(5, 6, 26, 12, wood)
    cv.rect(5, 6, 26, 6, _mix(wood, (255, 255, 255), 0.2))
    for x in (8, 23):
        cv.rect(x, 6, x + 1, 31, band)
    cv.rect(5, 13, 26, 15, _c('5a1a2a'))
    for x in range(6, 26, 2):
        cv.put(x, 13, WHITE)
        cv.put(x + 1, 15, WHITE)
    cv.rect(13, 14, 18, 18, _c('c2435a'))
    cv.rect(14, 18, 17, 20, _c('c2435a'))
    cv.put(12, 9, _c('f5c542'))
    cv.put(19, 9, _c('f5c542'))
    cv.put(15, 24, band)
    cv.put(16, 24, band)
    cv.outline()
    return cv


# --------------------------------------------------------------------------
# Öffentliche Schnittstelle

_CACHE = {}


def render(look, race=''):
    """32 × 32 Pixel, oberste Zeile zuerst; jedes Pixel (r, g, b, a) oder None (durchsichtig)."""
    profile = race_profile(race)
    look = normalize(look, race)
    key = ('char', race_key(race), tuple(sorted(look.items())))
    if key not in _CACHE:
        if len(_CACHE) > 256:
            _CACHE.clear()
        _CACHE[key] = _humanoid(look, profile, _seed_random(key)).rows()
    return _CACHE[key]


# --------------------------------------------------------------------------
# Lebendiges Gesicht: Mimik und Verletzungen je nach Lebenspunkten

MOODS = ('idle', 'blink', 'pain', 'heal', 'attack')
BLOOD = _c('b3121c')
BLOOD_DARK = _c('6e0a10')
BRUISE = _c('6a3a7a')
HEAL_GLOW = _c('6fe08c')
HEAL_CORE = _c('eaffea')
_PALE = (172, 176, 166)
_GREY = (150, 158, 170)
_SKIN_TONES = (1.0, 0.84, 0.88, 0.82, 0.78, 0.72, 0.7, 0.6, 0.55, 0.5)
# Wunden je Stufe (kommen zu denen der leichteren Stufen dazu); nur auf Haut gemalt.
_WOUNDS = (
    (),
    (('blood', 20, 15), ('blood', 21, 16)),
    (('blood', 11, 11), ('blood', 11, 12), ('blood', 11, 13), ('drip', 11, 14), ('bruise', 18, 15),
     ('bruise', 19, 15)),
    (('blood', 15, 17), ('drip', 16, 19), ('blood', 20, 17), ('blood', 21, 17), ('drip', 11, 15)),
    (('blood', 14, 10), ('blood', 15, 10), ('blood', 16, 11), ('drip', 17, 12), ('drip', 14, 19), ('drip', 14, 20),
     ('blood', 10, 16), ('blood', 22, 14)),
)
_SPARKLES = (((5, 9), (26, 15)), ((7, 18), (25, 7)))
_FACE_CACHE = {}


def health_stage(ratio):
    """Verletzungsstufe aus dem Anteil der Lebenspunkte: 0 (unverletzt) bis 4; 5 bei 0 Lebenspunkten."""
    try:
        ratio = float(ratio)
    except (TypeError, ValueError):
        return 0
    if ratio <= 0:
        return 5
    for stage, limit in enumerate((0.8, 0.6, 0.4, 0.2)):
        if ratio >= limit:
            return stage
    return 4


def render_face(look, race='', mood='idle', stage=0, glance=0, frame=0):
    """Wie render(), aber mit Mimik (MOODS), Verletzungsstufe (health_stage), Blickrichtung (-1, 0, 1)
    und Bildnummer (0/1) für kleine Bewegungen. Ohne Mimik und Verletzung gleich render()."""
    profile = race_profile(race)
    look = normalize(look, race)
    mood = mood if mood in MOODS else 'idle'
    try:
        stage, glance, frame = max(0, min(5, int(stage))), max(-1, min(1, int(glance))), int(frame) % 2
    except (TypeError, ValueError):
        stage, glance, frame = 0, 0, 0
    base = ('char', race_key(race), tuple(sorted(look.items())))
    key = base + (mood, stage, glance, frame)
    if key not in _FACE_CACHE:
        if len(_FACE_CACHE) > 512:
            _FACE_CACHE.clear()
        cv = _humanoid(look, profile, _seed_random(base), outline=False)
        _animate_face(cv, look, profile, mood, stage, glance, frame)
        cv.outline()
        _FACE_CACHE[key] = cv.rows()
    return _FACE_CACHE[key]


def _animate_face(cv, look, profile, mood, stage, glance, frame):
    palette = profile['skins']
    skin = _c(palette[look.get('skin', 0) % len(palette)])
    cx, cy, rx, ry = _HEADS[profile.get('head', 'normal')]
    snout = bool(profile.get('snout'))
    eye_y = 13 if snout else 14
    eye = _c(look['eyes'])
    brow = _shade(_c(look['hair_color']), 0.8) if not profile.get('no_hair') else _shade(skin, 0.55)
    tones = {_shade(skin, f) for f in _SKIN_TONES}
    skin_px = {(x, y) for y in range(SIZE) for x in range(SIZE) if cv.get(x, y) in tones}
    pale_to = _GREY if stage == 5 else _PALE
    pale = (0.0, 0.0, 0.0, 0.14, 0.28, 0.5)[stage]

    def pallid(color):
        return _mix(color, pale_to, pale) if pale else color

    def bare(x, y):
        """Haut an dieser Stelle im unveränderten Bild (nicht Haar, Bart, Augenklappe …)."""
        return (x, y) in skin_px

    def skin_at(x, y):
        return pallid(_shade(skin, 0.84) if (x + 0.5 - cx) / rx > 0.5 else skin)

    # Wunden und Blässe
    wounded = set()
    for level in range(1, min(stage, 4) + 1):
        for kind, x, y in _WOUNDS[level]:
            if bare(x, y):
                color = BLOOD if kind == 'blood' else BLOOD_DARK if kind == 'drip' else _mix(cv.get(x, y), BRUISE, 0.55)
                cv.put(x, y, color)
                wounded.add((x, y))
    if pale:
        for x, y in skin_px - wounded:
            cv.put(x, y, pallid(cv.get(x, y)))

    # Augen
    eyes = [pair for pair in (((12, eye_y), (13, eye_y)), ((18, eye_y), (19, eye_y)))
            if all(cv.get(x, y) in (WHITE, eye) for x, y in pair)]
    lid = _shade(pallid(skin), 0.45)
    white = _mix(WHITE, (226, 120, 120), 0.45) if stage == 4 else WHITE
    if mood in ('blink', 'pain') or stage == 5:
        for pair in eyes:
            for x, y in pair:
                cv.put(x, y, lid)
        if mood == 'pain':
            for x, y in ((11, eye_y - 1), (20, eye_y - 1)):
                if bare(x, y):
                    cv.put(x, y, _shade(pallid(skin), 0.7))
    elif not profile.get('glow'):
        for (lx, ly), (rx_, _ry) in eyes:
            pupil_right = glance > 0 or (glance == 0 and lx == 12)
            cv.put(lx, ly, white if pupil_right else eye)
            cv.put(rx_, ly, eye if pupil_right else white)

    # Augenbrauen: besorgt (Schmerz) oder zornig (Angriff)
    moved = {'pain': (12, 19), 'attack': (13, 18)}.get(mood, ()) if stage < 5 else ()
    for x in moved:
        if cv.get(x, eye_y - 2) == brow and bare(x, eye_y - 1):
            cv.put(x, eye_y - 2, skin_at(x, eye_y - 2))
            cv.put(x, eye_y - 1, brow)

    # Mund
    dark = BLOOD_DARK if stage >= 3 else DARK
    if snout:
        line = pallid(_shade(skin, 0.5))
        if mood == 'pain':
            for x in range(14, 18):
                if bare(x, 20):
                    cv.put(x, 20, dark)
        elif mood == 'attack':
            for x in range(14, 18):
                if bare(x, 20):
                    cv.put(x, 20, WHITE)
        elif mood == 'heal':
            for x in (12, 19):
                if bare(x, 18):
                    cv.put(x, 18, line)
    else:
        lip = _mix(_shade(skin, 0.72), (150, 40, 50), 0.45)
        mouth = [(x, 18) for x in range(14, 18)]
        if all(cv.get(x, y) == lip for x, y in mouth):
            if mood == 'pain':
                for x, y in mouth:
                    cv.put(x, y, dark)
                for x in (15, 16):
                    if bare(x, 19):
                        cv.put(x, 19, dark)
            elif mood == 'attack':
                for x, y in mouth:
                    cv.put(x, y, WHITE)
                for x in (13, 18):
                    if bare(x, 18):
                        cv.put(x, 18, dark)
            elif mood == 'heal':
                for x in (13, 18):
                    if bare(x, 17):
                        cv.put(x, 17, lip)
            elif stage >= 3:
                for x in (13, 18):
                    if bare(x, 19):
                        cv.put(x, 19, lip)

    if glance:
        _turn_head(cv, (cx, cy, rx, ry), glance)

    # Heilung: grüne Funken um den Kopf
    if mood == 'heal':
        for sx, sy in _SPARKLES[frame]:
            for x, y, color in ((sx, sy, HEAL_CORE), (sx - 1, sy, HEAL_GLOW), (sx + 1, sy, HEAL_GLOW),
                                (sx, sy - 1, HEAL_GLOW), (sx, sy + 1, HEAL_GLOW)):
                if cv.get(x, y) is None:
                    cv.put(x, y, color)


def _turn_head(cv, head, glance):
    """Kopf zur Seite drehen wie beim Doom-Gesicht (glance -1 links, 1 rechts): der ganze Kopf bis zum Kinn
    rückt einen Pixel in Blickrichtung, das Gesicht darin noch einen; die abgewandte Wange wird breiter."""
    cx, cy, rx, ry = head
    upper = [(x, y) for y in range(int(cy + ry) + 1) for x in range(SIZE)]
    old = {p: cv.get(*p) for p in upper}
    for x, y in upper:
        color = old.get((x - glance, y))
        if color is None:
            cv.erase(x, y)
        else:
            cv.put(x, y, color)
    inner = {(x, y) for x, y, _dx, _dy in cv.ellipse_pixels(cx + glance, cy, rx - 1, ry - 1)}
    old = {(x, y): cv.get(x, y) for x, y in inner}
    for x, y in inner:
        source = (x - glance, y)
        if source in old:
            cv.put(x, y, old[source])


def enemy_profile_key(name):
    base = str(name or '').split('#')[0].strip().casefold()
    base = _ENEMY_ALIASES.get(base, base)
    if base in ENEMIES:
        return base
    for key in ENEMIES:
        if key in base:
            return key
    for alias, key in _ENEMY_ALIASES.items():
        if alias in base:
            return key
    return None


SPRITE_ALIASES = {'treuer hund': 'mastiff', 'gegenstand': 'flying sword'}  # Treuer Hund, Gegenstände beleben


def enemy_sprite(name):
    """Sprite für einen Gegner; unbekannte Gegner werden als behelmte Krieger gezeichnet.

    Reihenfolge: eigene Profile (Goblin, Ork, …) → SRD-Monster (core/monster_sprites.py) →
    Teilübereinstimmung mit eigenen Profilen (z. B. deutsche Namen) → behelmter Krieger.
    Beschworene Kreaturen mit eigenen Werten leihen sich ein passendes Bild (SPRITE_ALIASES).
    """
    base = str(name or '').split('#')[0].strip().casefold()
    base = SPRITE_ALIASES.get(base, base)
    if base in SPRITE_ALIASES.values():
        name = base
    if base not in ENEMIES:
        monster_key = ('monster', base)
        if monster_key in _CACHE:
            return _CACHE[monster_key]
        from core.monster_sprites import monster_sprite
        rows = monster_sprite(base)
        if rows is not None:
            _CACHE[monster_key] = rows
            return rows
    key = enemy_profile_key(name)
    cache_key = ('enemy', key or str(name).split('#')[0].strip().casefold())
    if cache_key in _CACHE:
        return _CACHE[cache_key]
    data = ENEMIES.get(key) if key else None
    rnd = _seed_random(cache_key)
    if data and data.get('kind') == 'skeleton':
        cv = _skeleton()
    elif data and data.get('kind') == 'wolf':
        cv = _wolf(data['fur'], data['eyes'])
    elif data and data.get('kind') == 'spider':
        cv = _spider()
    elif data and data.get('kind') == 'dragon':
        cv = _dragon(data['skins'][0])
    elif data and data.get('kind') == 'mimic':
        cv = _mimic()
    else:
        profile = dict(data) if data else {'skins': SKIN_HUMAN, 'ears': 'rund'}
        look = default_appearance('mensch', cache_key[1])
        look.update(skin=0 if data else look['skin'], beard='keiner' if data else look['beard'],
                    mark='keine')
        for field in ('eyes', 'outfit', 'outfit_color', 'hair_style', 'hair_color'):
            if data and field in data:
                look[field] = data[field]
        if not data:
            look.update(accessory='helm', outfit='leder', outfit_color='4a4a52')
        else:
            look['accessory'] = 'keins'
        cv = _humanoid(look, profile, rnd)
    _CACHE[cache_key] = cv.rows()
    return _CACHE[cache_key]


def to_rgba_bytes(rows, flip=True):
    """Pixel als RGBA-Bytes; flip=True liefert die unterste Zeile zuerst (für Kivy-Texturen)."""
    ordered = reversed(rows) if flip else rows
    buf = bytearray()
    for row in ordered:
        for px in row:
            buf.extend(px if px is not None else (0, 0, 0, 0))
    return bytes(buf)
