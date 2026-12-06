"""Pixel-Sprites als Kivy-Texturen: Figurenansicht und Ausweiskarte für Charaktere.

Die Pixel kommen aus core/appearance.py. Texturen werden mit ``nearest``-Filter
vergrößert, damit die Sprites in jeder Größe scharf bleiben.
"""
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from core import appearance
from ui import theme

_TEXTURES = {}


def _texture(key, rows_factory):
    texture = _TEXTURES.get(key)
    if texture is None:
        if len(_TEXTURES) > 256:
            _TEXTURES.clear()
        rows = rows_factory()
        texture = Texture.create(size=(appearance.SIZE, appearance.SIZE), colorfmt='rgba')
        texture.blit_buffer(appearance.to_rgba_bytes(rows), colorfmt='rgba', bufferfmt='ubyte')
        texture.mag_filter = 'nearest'
        texture.min_filter = 'nearest'
        _TEXTURES[key] = texture
    return texture


def look_of(character):
    """Bereinigtes Aussehen eines Charakters (Standard aus der Charakter-ID, falls leer)."""
    return appearance.normalize(getattr(character, 'appearance', None) or {}, getattr(character, 'race', ''),
                                getattr(character, 'character_id', '') or getattr(character, 'name', ''))


def character_texture(look, race):
    look = appearance.normalize(look, race)
    key = ('char', appearance.race_key(race), tuple(sorted(look.items())))
    return _texture(key, lambda: appearance.render(look, race))


def enemy_texture(name):
    base = str(name or '').split('#')[0].strip().casefold()
    return _texture(('enemy', base), lambda: appearance.enemy_sprite(name))


def texture_for(figure):
    """Textur für eine Spielfigur: Charakter mit Aussehen oder Gegner nach Namen."""
    if figure is None:
        return None
    if hasattr(figure, 'race') and hasattr(figure, 'char_class'):
        return character_texture(look_of(figure), figure.race)
    return enemy_texture(getattr(figure, 'name', figure))


class AvatarView(Widget):
    """Zeigt ein Sprite auf runder oder abgerundet-eckiger Fläche mit farbigem Ring."""
    look = ObjectProperty(None, allownone=True)
    race = StringProperty('')
    enemy = StringProperty('')
    shape = StringProperty('rounded')  # 'rounded' oder 'circle'
    ring_color = ColorProperty([0, 0, 0, 0])
    backdrop = BooleanProperty(True)
    revision = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, look=self._redraw, race=self._redraw, enemy=self._redraw,
                  shape=self._redraw, ring_color=self._redraw, backdrop=self._redraw)
        theme.palette.bind(revision=self._redraw)
        self._redraw()

    def _redraw(self, *_):
        self.canvas.clear()
        side = min(self.width, self.height)
        if side <= 0:
            return
        # Mitte aus x/y/Größe rechnen: center_x/center_y sind gecacht und hinken bei Größenänderungen nach.
        cx, cy = self.x + self.width / 2.0, self.y + self.height / 2.0
        x, y = cx - side / 2.0, cy - side / 2.0
        texture = enemy_texture(self.enemy) if self.enemy else character_texture(self.look or {}, self.race)
        radius = side / 2.0 if self.shape == 'circle' else min(side * 0.18, dp(18))
        with self.canvas:
            if self.backdrop:
                Color(*theme.color('SURFACE_HIGH'))
                if self.shape == 'circle':
                    Ellipse(pos=(x, y), size=(side, side))
                else:
                    RoundedRectangle(pos=(x, y), size=(side, side), radius=[radius])
                Color(*theme.accent(0.12))
                if self.shape == 'circle':
                    Ellipse(pos=(x + side * 0.1, y + side * 0.1), size=(side * 0.8, side * 0.8))
                else:
                    RoundedRectangle(pos=(x + side * 0.06, y + side * 0.06), size=(side * 0.88, side * 0.88),
                                     radius=[radius * 0.8])
            Color(1, 1, 1, 1)
            pad = side * 0.06
            Rectangle(texture=texture, pos=(x + pad, y + pad), size=(side - 2 * pad, side - 2 * pad))
            if self.ring_color[3] > 0:
                Color(*self.ring_color)
                if self.shape == 'circle':
                    Line(circle=(cx, cy, side / 2.0 - dp(1)), width=dp(2))
                else:
                    Line(rounded_rectangle=(x + 1, y + 1, side - 2, side - 2, radius), width=dp(2))


class CharacterIdCard(BoxLayout):
    """Ausweis: Sprite, Name, Volk, Klasse, Stufe und Lebenspunkte auf einer Karte."""
    character = ObjectProperty(None, allownone=True)
    title = StringProperty('')
    subtitle = StringProperty('')
    detail = StringProperty('')
    hp_ratio = NumericProperty(1.0)
    look = ObjectProperty(None, allownone=True)
    race = StringProperty('')
    editable = BooleanProperty(False)
    __events__ = ('on_edit',)

    def on_edit(self):
        """Wird ausgelöst, wenn auf der Karte "Aussehen" gewählt wird."""

    def refresh(self, character=None):
        if character is not None:
            self.character = character
        c = self.character
        if c is None:
            return
        self.look = look_of(c)
        self.race = c.race or ''
        self.title = c.name
        race = appearance.race_profile(c.race)['label'] if c.race else ''
        self.subtitle = ' · '.join(part for part in (race or c.race, c.char_class, f'Stufe {c.level}') if part)
        hp, max_hp = getattr(c, 'hit_points', 0), max(1, getattr(c, 'max_hit_points', 0) or 1)
        self.hp_ratio = max(0.0, min(1.0, hp / float(max_hp)))
        self.detail = f'TP {hp}/{getattr(c, "max_hit_points", 0)}   ·   RK {getattr(c, "armor_class", 10)}'
