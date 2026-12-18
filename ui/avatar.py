"""Charakterbilder als Kivy-Texturen: Figurenansicht und Ausweiskarte für Charaktere.

Die Bilder kommen aus core/appearance.py (256 × 256 im gewählten Stil, Tiere und
Monster 32 × 32). Im Pixelstil wird mit ``nearest``-Filter vergrößert, damit die
Pixel scharf bleiben, in den anderen Stilen weich; große Bilder werden über Mipmaps
sauber verkleinert (Kartenfiguren). Das Bildfeld hat wie ein Spiel-Icon einen
dunklen Verlauf mit Rahmen (im Pixelstil gerastert, bei der Skizze wie Papier).

``apply_style()`` wechselt den Stil: Texturen werden neu erzeugt und alle Bilder neu
gezeichnet.

Mit ``live=True`` bewegt sich das Bild (ui/face_motion.py): Blick, Blinzeln,
Atmen, Verletzungen je nach Lebenspunkten und Mimik bei Schmerz, Heilung und
Angriff.
"""
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp
from kivy.properties import BooleanProperty, ColorProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.widget import Widget

from core import appearance, conditions
from ui import theme
from ui.face_motion import FaceMotion

_TEXTURES = {}
_BACKDROPS = {}
PAPER_BACKDROP = ((222, 220, 212), (250, 249, 245))  # Rand und Mitte des Bildfelds bei Skizze und Aquarell
NEON_BACKDROP = (12, 10, 24)  # Rand des Bildfelds im Stil „Neon“ (die Mitte leuchtet schwach in der Akzentfarbe)


try:
    from kivy.event import EventDispatcher

    class _StyleState(EventDispatcher):
        revision = NumericProperty(0)
except Exception:  # Tests mit nachgebildetem Kivy
    class _StyleState:
        revision = 0

        def bind(self, **_callbacks):
            pass


portrait_style = _StyleState()


def apply_style(style):
    """Stil der Charakterbilder wechseln (core/appearance.STYLES) und alle Bilder neu zeichnen."""
    style = appearance.set_style(style)
    _TEXTURES.clear()
    _BACKDROPS.clear()
    portrait_style.revision += 1
    return style


def _texture(key, picture_factory, style=None):
    texture = _TEXTURES.get(key)
    if texture is None:
        if len(_TEXTURES) > 160:
            _TEXTURES.clear()
        picture = picture_factory()
        size = appearance.image_size(picture)
        large = size > 64
        texture = Texture.create(size=(size, size), colorfmt='rgba', mipmap=large)
        texture.blit_buffer(appearance.to_rgba_bytes(picture), colorfmt='rgba', bufferfmt='ubyte')
        smooth = large and (style or appearance.style()) != 'pixel'
        texture.mag_filter = 'linear' if smooth else 'nearest'
        texture.min_filter = 'linear_mipmap_linear' if large else 'nearest'
        _TEXTURES[key] = texture
    return texture


def backdrop_texture():
    """Hintergrund des Bildfelds aus den Farben des Designs (dunkler Rand, hellere Mitte; im Pixelstil gerastert,
    bei Skizze und Aquarell wie Papier, bei Neon fast schwarz)."""
    style = appearance.style()
    if style in ('skizze', 'aquarell'):
        base, glow = PAPER_BACKDROP
    elif style == 'neon':
        base = NEON_BACKDROP
        glow = tuple(int(v * 255 * 0.4) for v in theme.accent()[:3])
    else:
        base = tuple(int(v * 255) for v in theme.color('SURFACE_HIGH')[:3])
        glow = tuple(int(v * 255) for v in theme.accent()[:3])
    smooth = style != 'pixel'
    key = (base, glow, smooth)
    texture = _BACKDROPS.get(key)
    if texture is None:
        try:
            from core.portrait import backdrop
        except ImportError:
            return None
        picture = backdrop(base, glow, smooth=smooth)
        texture = Texture.create(size=picture.size, colorfmt='rgba')
        texture.blit_buffer(appearance.to_rgba_bytes(picture), colorfmt='rgba', bufferfmt='ubyte')
        texture.mag_filter = texture.min_filter = 'linear' if smooth else 'nearest'
        if len(_BACKDROPS) > 8:
            _BACKDROPS.clear()
        _BACKDROPS[key] = texture
    return texture


def look_of(character):
    """Bereinigtes Aussehen eines Charakters (Standard aus der Charakter-ID, falls leer)."""
    return appearance.normalize(getattr(character, 'appearance', None) or {}, getattr(character, 'race', ''),
                                getattr(character, 'character_id', '') or getattr(character, 'name', ''))


def character_texture(look, race, style=None):
    """Charakterbild als Textur; ``style`` nur für Vorschauen, sonst der gewählte Stil."""
    look = appearance.normalize(look, race)
    style = style if style in appearance.STYLES else appearance.style()
    key = ('char', appearance.race_key(race), tuple(sorted(look.items())), style)
    return _texture(key, lambda: appearance.render(look, race, style=style), style)


def face_texture(look, race, mood='idle', stage=0, glance=0, frame=0):
    """Lebendiges Gesicht: Mimik, Verletzungsstufe, Blickrichtung, Bildnummer (siehe appearance.render_face)."""
    look = appearance.normalize(look, race)
    style = appearance.style()
    key = ('face', appearance.race_key(race), tuple(sorted(look.items())), mood, stage, glance, frame, style)
    return _texture(key, lambda: appearance.render_face(look, race, mood, stage, glance, frame, style), style)


def enemy_texture(name):
    base = str(name or '').split('#')[0].strip().casefold()
    style = appearance.style()
    return _texture(('enemy', base, style), lambda: appearance.enemy_image(name), style)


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
    live = BooleanProperty(False)
    TICK = 0.1

    def __init__(self, **kwargs):
        self.motion = FaceMotion()
        self._state = self.motion.frame()
        self._clock = None
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, look=self._redraw, race=self._redraw, enemy=self._redraw,
                  shape=self._redraw, ring_color=self._redraw, backdrop=self._redraw, live=self._live_changed)
        theme.palette.bind(revision=self._redraw)
        portrait_style.bind(revision=self._redraw)
        self._live_changed()

    def _live_changed(self, *_):
        if self.live and self._clock is None:
            self._clock = Clock.schedule_interval(self._tick, self.TICK)
        elif not self.live and self._clock is not None:
            self._clock.cancel()
            self._clock = None
        self._redraw()

    def _tick(self, dt):
        state = self.motion.step(min(dt, 0.5))
        if self.get_root_window() is None:
            return  # nicht sichtbar (anderer Bildschirm): weiterzählen, aber nicht zeichnen
        if state != self._state:
            self._state = state
            self._redraw()

    def show_health(self, ratio, identity='', hits=None):
        """Lebenspunkte (Anteil 0–1, None = unbekannt) zeigen; bei derselben Figur mit Schmerz oder Heilung."""
        self.motion.health(ratio, identity, hits)
        self._state = self.motion.frame()
        self._redraw()

    def react(self, kind):
        """Kurze Mimik: 'pain', 'heal' oder 'attack'."""
        if not self.live:
            return
        self.motion.react(kind)
        self._state = self.motion.frame()
        self._redraw()

    def _sprite(self):
        if self.enemy:
            return enemy_texture(self.enemy)
        if self.live:
            st = self._state
            return face_texture(self.look or {}, self.race, st['mood'], st['stage'], st['glance'], st['frame'])
        return character_texture(self.look or {}, self.race)

    def _redraw(self, *_):
        self.canvas.clear()
        side = min(self.width, self.height)
        if side <= 0:
            return
        # Mitte aus x/y/Größe rechnen: center_x/center_y sind gecacht und hinken bei Größenänderungen nach.
        cx, cy = self.x + self.width / 2.0, self.y + self.height / 2.0
        x, y = cx - side / 2.0, cy - side / 2.0
        texture = self._sprite()
        radius = side / 2.0 if self.shape == 'circle' else min(side * 0.18, dp(18))
        panel = backdrop_texture() if self.backdrop and self.shape != 'circle' else None
        with self.canvas:
            if panel is not None:
                Color(1, 1, 1, 1)
                RoundedRectangle(pos=(x, y), size=(side, side), radius=[radius], texture=panel)
                Color(*theme.accent(0.5))
                inset = max(dp(2), side * 0.025)
                Line(rounded_rectangle=(x + inset, y + inset, side - 2 * inset, side - 2 * inset,
                                        max(1.0, radius - inset)), width=max(1.0, dp(1.1)))
            elif self.backdrop:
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
            pad = side * 0.06
            inner = side - 2 * pad
            st = self._state if self.live else {}
            unit = inner / float(appearance.SIZE)
            grown = inner * st.get('zoom', 1.0)
            Color(*(st.get('tint') or (1, 1, 1)), 1)
            Rectangle(texture=texture, size=(grown, grown),
                      pos=(cx - grown / 2.0 + st.get('shake', 0) * unit, cy - grown / 2.0 + st.get('bob', 0) * unit))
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
        hp, max_hp = getattr(c, 'hit_points', 0), max(1, conditions.max_hp(c) or 1)
        self.hp_ratio = max(0.0, min(1.0, hp / float(max_hp)))
        avatar = self.ids.get('avatar') if hasattr(self.ids, 'get') else None
        if avatar is not None:
            avatar.show_health(self.hp_ratio, getattr(c, 'character_id', '') or c.name)
        self.detail = f'TP {hp}/{conditions.max_hp_label(c)}   ·   RK {getattr(c, "armor_class", 10)}'
