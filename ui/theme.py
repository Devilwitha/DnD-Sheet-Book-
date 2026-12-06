"""Modernes, anpassbares Erscheinungsbild: dunkle Farbflächen, runde Ecken, Akzentfarbe.

Die Regeln in ``ui/commoncontrols.kv`` rufen diese Funktionen auf. Dadurch sehen
auch Knöpfe und Felder, die im Python-Code entstehen, einheitlich aus. Eine
eigene ``background_color`` an einem Knopf bleibt als Farbe erhalten (z. B. Rot
für Löschen), wird aber auf angenehme Sättigung und Helligkeit gebracht.

Farbschema, Akzentfarbe und Eckenrundung kommen aus den Einstellungen
(``apply_settings``). Die kv-Regeln hängen an ``palette.revision``: Ein Wechsel
zeichnet alle sichtbaren Elemente sofort neu, ohne Neustart.
"""
import colorsys
import os


def _hex(value, alpha=1.0):
    value = value.lstrip('#')
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4)) + (alpha,)


PRESETS = {
    'nachtblau': {'label': 'Nachtblau', 'bg_top': '1b2142', 'bg_bottom': '0c0f20', 'surface': '1f2648',
                  'surface_high': '29315c', 'button': '333e74', 'accent': '8b7cff', 'field': '141933',
                  'field_edge': '3a4478', 'muted': 'a3a9cc'},
    'smaragd': {'label': 'Smaragd', 'bg_top': '133530', 'bg_bottom': '071517', 'surface': '173b36',
                'surface_high': '1e4a44', 'button': '245a51', 'accent': '34d399', 'field': '0c201e',
                'field_edge': '2f6a60', 'muted': 'a2cbc1'},
    'glut': {'label': 'Glut', 'bg_top': '3b1f1a', 'bg_bottom': '170c0b', 'surface': '3c2420',
             'surface_high': '4b2d28', 'button': '5c3830', 'accent': 'f59e0b', 'field': '201211',
             'field_edge': '6e463d', 'muted': 'd4b7ab'},
    'ozean': {'label': 'Ozean', 'bg_top': '0f2c48', 'bg_bottom': '06111f', 'surface': '13324f',
              'surface_high': '193f63', 'button': '1f4c76', 'accent': '22d3ee', 'field': '0a1d31',
              'field_edge': '2e5c87', 'muted': '9fc2dd'},
    'mitternacht': {'label': 'Mitternacht', 'bg_top': '1d1d24', 'bg_bottom': '0b0b0e', 'surface': '23232b',
                    'surface_high': '2d2d37', 'button': '383846', 'accent': 'f5b942', 'field': '15151b',
                    'field_edge': '48485c', 'muted': 'b6b6c6'},
}
DEFAULT_PRESET = 'nachtblau'
DEFAULT_CORNER = 12

# Feste Farben für Spielinhalte; gut lesbar auf allen Schemata.
GOLD = _hex('f5b942')
TEXT = _hex('eef0ff')
SUCCESS = _hex('3cc98a')
DANGER = _hex('ef5b6b')
INFO = _hex('4da3ff')
PLAYER = _hex('4da3ff')
ENEMY = _hex('ef5b6b')
NEUTRAL = _hex('c9a46a')
ALLY = _hex('3cc98a')

# Aktuelle Schemafarben (werden von apply() gesetzt)
BG_TOP = BG_BOTTOM = SURFACE = SURFACE_HIGH = BUTTON = ACCENT = FIELD = FIELD_EDGE = MUTED = None
ACCENT_FILL = None  # gedämpfte Akzentfarbe für Flächen mit weißer Schrift
CORNER = DEFAULT_CORNER
CURRENT = DEFAULT_PRESET

try:
    from kivy.event import EventDispatcher
    from kivy.properties import NumericProperty

    class _Palette(EventDispatcher):
        revision = NumericProperty(0)
except Exception:  # Tests mit nachgebildetem Kivy
    class _Palette:
        revision = 0

palette = _Palette()

_ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'ui')


def asset(name):
    """Pfad einer Design-Grafik aus assets/ui (auch in der gepackten App)."""
    try:
        from utils.paths import resource_path
        return resource_path(os.path.join('assets', 'ui', name))
    except Exception:
        return os.path.join(_ASSETS, name)


def _rgba(color):
    try:
        values = [float(v) for v in color]
    except (TypeError, ValueError):
        return [1.0, 1.0, 1.0, 1.0]
    if len(values) == 3:
        values.append(1.0)
    return (values + [1.0, 1.0, 1.0, 1.0])[:4]


def _is_default(rgb):
    return all(abs(v - 1.0) < 1e-3 for v in rgb)


def tame(rgb, max_saturation=0.78, max_value=0.88):
    """Grelle Farben (reines Rot, Grün …) auf eine moderne, gut lesbare Fläche bringen."""
    h, s, v = colorsys.rgb_to_hsv(*rgb[:3])
    return colorsys.hsv_to_rgb(h, min(s, max_saturation), min(v, max_value))


def lighten(rgb, amount):
    return tuple(c + (1.0 - c) * amount for c in rgb[:3])


def darken(rgb, amount):
    return tuple(c * (1.0 - amount) for c in rgb[:3])


def apply(preset=DEFAULT_PRESET, accent=None, corner=DEFAULT_CORNER):
    """Farbschema setzen. accent: eigene Akzentfarbe (RGBA) oder None für die des Schemas."""
    global BG_TOP, BG_BOTTOM, SURFACE, SURFACE_HIGH, BUTTON, ACCENT, FIELD, FIELD_EDGE, MUTED
    global ACCENT_FILL, CORNER, CURRENT
    name = preset if preset in PRESETS else DEFAULT_PRESET
    p = PRESETS[name]
    BG_TOP, BG_BOTTOM = _hex(p['bg_top']), _hex(p['bg_bottom'])
    SURFACE, SURFACE_HIGH = _hex(p['surface']), _hex(p['surface_high'])
    BUTTON, FIELD, FIELD_EDGE, MUTED = _hex(p['button']), _hex(p['field']), _hex(p['field_edge']), _hex(p['muted'])
    ACCENT = _hex(p['accent'])
    if accent is not None:
        rgba = _rgba(accent)
        ACCENT = tuple(rgba[:3]) + (1.0,)
    # Weiße Schrift muss auf Akzentflächen lesbar bleiben (Cyan, Gold, Smaragd sind hell).
    ACCENT_FILL = tuple(tame(ACCENT[:3], max_saturation=0.85, max_value=0.72)) + (1.0,)
    try:
        CORNER = max(0, min(24, int(corner)))
    except (TypeError, ValueError):
        CORNER = DEFAULT_CORNER
    CURRENT = name
    palette.revision += 1


def apply_settings(settings):
    settings = settings if isinstance(settings, dict) else {}
    accent = settings.get('custom_ui_accent_color') if settings.get('ui_accent_enabled') else None
    apply(settings.get('ui_theme', DEFAULT_PRESET), accent, settings.get('ui_corner_radius', DEFAULT_CORNER))


def preset_accent(name):
    return _hex(PRESETS.get(name, PRESETS[DEFAULT_PRESET])['accent'])


def button_fill(color, state='normal', disabled=False, _revision=None):
    r, g, b, a = _rgba(color)
    if a <= 0:
        return (0, 0, 0, 0)
    if _is_default((r, g, b)):
        rgb = ACCENT_FILL[:3] if state == 'down' else BUTTON[:3]
    else:
        rgb = tame((r, g, b))
        if state == 'down':
            rgb = lighten(rgb, 0.22)
    return tuple(rgb) + (a * (0.4 if disabled else 1.0),)


def button_edge(color, state='normal', disabled=False, _revision=None):
    """Feine helle Kante: hebt Flächen vom dunklen Hintergrund ab."""
    a = _rgba(color)[3]
    if a <= 0 or disabled:
        return (0, 0, 0, 0)
    return (1, 1, 1, (0.16 if state == 'down' else 0.08) * a)


def corner(width, height, kind='', _revision=None):
    limit = max(min(width, height) / 2.0 - 1, 0)
    try:
        from kivy.metrics import dp
        base = dp(CORNER / 2.0 if kind == 'SpinnerOption' else CORNER)
    except Exception:
        base = CORNER
    return max(0.0, min(base, limit))


def card_radius(_revision=None):
    try:
        from kivy.metrics import dp
        return dp(max(CORNER, 4) + 4)
    except Exception:
        return max(CORNER, 4) + 4


def edge(x, y, width, height, radius):
    """Argumente für Line.rounded_rectangle (halbes Pixel nach innen, nie zu klein)."""
    w, h = max(width - 1, 3), max(height - 1, 3)
    return (x + 0.5, y + 0.5, w, h, max(1.0, min(radius, min(w, h) / 2.0 - 0.5)))


def field_fill(color, focus=False, disabled=False, _revision=None):
    r, g, b, a = _rgba(color)
    if a <= 0:
        return (0, 0, 0, 0)
    rgb = FIELD[:3] if _is_default((r, g, b)) else (r, g, b)
    if focus:
        rgb = lighten(rgb, 0.04)
    return tuple(rgb) + (a * (0.55 if disabled else 1.0),)


def field_edge(color, focus=False, disabled=False, _revision=None):
    a = _rgba(color)[3]
    if a <= 0:
        return (0, 0, 0, 0)
    if focus:
        return ACCENT
    return FIELD_EDGE[:3] + ((0.5 if disabled else 1.0) * a,)


def switch_track(active, disabled=False, _revision=None):
    rgb = ACCENT_FILL[:3] if active else FIELD_EDGE[:3]
    return tuple(rgb) + (0.45 if disabled else 1.0,)


def check_fill(active, disabled=False, _revision=None):
    rgb = ACCENT_FILL[:3] if active else FIELD[:3]
    return tuple(rgb) + (0.45 if disabled else 1.0,)


def check_edge(active, disabled=False, _revision=None):
    rgb = ACCENT[:3] if active else MUTED[:3]
    return tuple(rgb) + ((0.35 if disabled else 0.9) if not active else (0.45 if disabled else 1.0),)


def accent(alpha=1.0, _revision=None):
    return tuple(ACCENT[:3]) + (alpha,)


def color(name, alpha=None, _revision=None):
    """Aktuelle Schemafarbe für kv-Regeln, z. B. theme.color('SURFACE', .9, theme.palette.revision)."""
    value = globals().get(name) or TEXT
    return tuple(value[:3]) + ((value[3] if len(value) > 3 else 1.0) if alpha is None else alpha,)


def hex_color(name, _revision=None):
    """Schemafarbe als Hex für Kivy-Markup, z. B. [color=...]."""
    r, g, b = color(name)[:3]
    return '%02x%02x%02x' % (int(r * 255), int(g * 255), int(b * 255))


def tile_text(title, subtitle='', _revision=None):
    """Zweizeilige Kachelbeschriftung: fette Zeile und gedämpfte Unterzeile."""
    if not subtitle:
        return '[b]%s[/b]' % title
    return '[b]%s[/b]\n[size=14sp][color=%s]%s[/color][/size]' % (title, hex_color('MUTED'), subtitle)


# Die Popup- und Tab-Grafiken sind hellgrau (Füllung 0.86, Kante weiß). Eingefärbt
# mit dieser Tönung ergibt die Füllung genau die Flächenfarbe, die Kante etwas heller.
_PANEL_FILL = 220 / 255.0


def panel_tint(alpha=1.0, _revision=None):
    return tuple(min(1.0, c / _PANEL_FILL) for c in SURFACE[:3]) + (alpha,)


def with_alpha(value, alpha):
    return tuple(_rgba(value)[:3]) + (alpha,)


def gradient_texture(top=None, bottom=None, steps=64):
    """Senkrechter Farbverlauf als Textur für den Fensterhintergrund."""
    from kivy.graphics.texture import Texture
    top, bottom = top or BG_TOP, bottom or BG_BOTTOM
    texture = Texture.create(size=(1, steps), colorfmt='rgba')
    buf = bytearray()
    for i in range(steps):
        t = i / float(steps - 1)  # Zeile 0 ist unten
        buf.extend(int(255 * (bottom[k] + (top[k] - bottom[k]) * t)) for k in range(3))
        buf.append(255)
    texture.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
    texture.wrap = 'clamp_to_edge'
    return texture


apply()
