"""2D-Spielkarte: Felder, Möbel, Figuren als Pixel-Sprites, Effekte, Zoom und Verschieben.

Die Karte zeichnet in zwei Ebenen:
* ``canvas``: statischer Teil (Boden, Wände, Türen, Möbel, Bewegungsbereich). Er wird in
  Kartenkoordinaten gezeichnet und nur bei neuen Daten oder neuer Größe neu aufgebaut;
  Zoom und Verschieben ändern lediglich Translate/Scale.
* ``canvas.after``: Figuren, Lebensbalken, Markierungen und Effekte. Diese Ebene wird
  bei Animationen bis zu 30-mal pro Sekunde neu gezeichnet.
"""
import math
import time

from kivy.clock import Clock
from kivy.core.text import Label as CoreLabel
from kivy.graphics import (Color, Ellipse, Line, PopMatrix, PushMatrix, Rectangle, RoundedRectangle, Rotate,
                           Scale, StencilPop, StencilPush, StencilUnUse, StencilUse, Translate)
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.widget import Widget

from ui import theme, tile_render

MIN_ZOOM, MAX_ZOOM = 1.0, 4.0
FPS = 1 / 30.0


def _clamp(value, low, high):
    return max(low, min(high, value))


class MapGridWidget(Widget):
    """Spielkarte mit Ereignis ``on_tile_click(touch, row, col)``."""
    zoom = NumericProperty(1.0)

    def __init__(self, **kwargs):
        self.map_data = None
        self.highlighted_tiles = []
        self.current_turn_pos = None
        self.selected_pos = None
        self.target_tiles = []
        self.look_tiles = []
        self.figures = {}
        self.highlight_style = 'move'
        self.fog = None
        self.pan = [0.0, 0.0]
        self.tile_size = 32
        self._base = 32.0
        self._objects = []
        self._stacks = {}  # Feld -> (Reiter, Reittier): Gespann auf einem Feld (core/game_mounts.py)
        self._textures = {}
        self._label_cache = {}
        self._anims = {}
        self._effects = []
        self._clock = None
        self._touches = {}
        self._pinch = None
        self._translate = None
        self._scale = None
        super().__init__(**kwargs)
        self.register_event_type('on_tile_click')
        self.bind(zoom=lambda *_: self._apply_view())
        theme.palette.bind(revision=lambda *_: self.draw_map())

    def on_tile_click(self, touch, row, col):
        """Wird beim Antippen eines Feldes ausgelöst."""

    # ------------------------------------------------------------------ daten
    def set_data(self, map_data, highlighted_tiles, current_turn_pos, selected_pos=None, *, figures=None,
                 target_tiles=None, highlight_style='move', fog=None, look_tiles=None):
        """fog: {'mode': 'player'|'dm', 'visible': Felder, 'explored': Felder, 'dim': Felder, 'dark': Felder}.
        Spieler: Unerkundetes bleibt schwarz, Erkundetes außer Sicht wird abgedunkelt, fremde Figuren außer Sicht
        fehlen. Spielleitung: Felder außerhalb der Heldensicht sind nur leicht abgedunkelt. dim: sichtbar, aber nur
        schwach (schwaches Licht, Dunkelsicht), etwas dunkler; dark: magische Dunkelheit, mist: Nebelwolke (beides nur
        Spielleitung). Figuren mit 'away' (verbannt, Ätherebene) erscheinen verblasst.
        look_tiles: Felder mit grünem Kreis (Ansehen und Benutzen: Truhe, Tür, Hebel …)."""
        if map_data is not self.map_data:
            self._textures = {}
        self.map_data = map_data
        self.highlighted_tiles = list(highlighted_tiles or [])
        self.current_turn_pos = tuple(current_turn_pos) if current_turn_pos is not None else None
        self.selected_pos = tuple(selected_pos) if selected_pos is not None else None
        self.target_tiles = [tuple(p) for p in (target_tiles or [])]
        self.look_tiles = [tuple(p) for p in (look_tiles or [])]
        self.highlight_style = highlight_style
        if figures is not None:
            self.figures = figures
            self._textures = {}
        self.fog = fog if isinstance(fog, dict) and isinstance(fog.get('visible'), (set, frozenset)) else None
        tiles = ((map_data or {}).get('tiles') or {}).items()
        self._stacks = {pos: (tile['object'], tile['mount']) for pos, tile in tiles
                        if isinstance(tile, dict) and tile.get('object') and tile.get('mount')}
        self._objects = []
        for pos, tile in tiles:
            if isinstance(tile, dict) and tile.get('object'):
                if tile.get('mount') and pos in self._stacks:
                    self._objects.append((pos, tile['mount']))  # Reittier zuerst, der Reiter obendrauf
                self._objects.append((pos, tile['object']))
        if self.fog is not None and self.fog.get('mode') == 'player':
            seen = self.fog['visible']
            self._objects = [(pos, name) for pos, name in self._objects
                             if pos in seen or self.figure_info(name).get('side') == 'player']
        self.draw_map()

    def figure_info(self, name):
        info = self.figures.get(name) if isinstance(self.figures, dict) else None
        if isinstance(info, dict):
            return info
        return {'side': 'enemy' if '#' in str(name) else 'neutral'}

    def _texture_for(self, name, info):
        from ui import avatar
        key = (name, avatar.appearance.style())  # nach einem Stilwechsel neue Bilder
        texture = self._textures.get(key)
        if texture is None:
            try:
                if info.get('race') or info.get('side') == 'player':
                    texture = avatar.character_texture(info.get('look') or {}, str(info.get('race') or ''))
                else:
                    texture = avatar.enemy_texture(info.get('enemy') or name)
            except Exception:
                texture = False
            self._textures[key] = texture
        return texture or None

    # ------------------------------------------------------------ geometrie
    def _dims(self):
        md = self.map_data or {}
        return int(md.get('rows') or 0), int(md.get('cols') or 0)

    def _view(self):
        """(Feldgröße, linke Kante, untere Kante) der Karte auf dem Bildschirm."""
        rows, cols = self._dims()
        ts = self._base * self.zoom
        mw, mh = cols * ts, rows * ts
        max_x, max_y = max(0.0, (mw - self.width) / 2.0), max(0.0, (mh - self.height) / 2.0)
        self.pan[0] = _clamp(self.pan[0], -max_x, max_x)
        self.pan[1] = _clamp(self.pan[1], -max_y, max_y)
        return ts, self.x + (self.width - mw) / 2.0 + self.pan[0], self.y + (self.height - mh) / 2.0 + self.pan[1]

    def tile_rect(self, row, col):
        rows, _ = self._dims()
        ts, ox, oy = self._view()
        return ox + col * ts, oy + (rows - 1 - row) * ts, ts

    def tile_center(self, pos):
        x, y, ts = self.tile_rect(*pos)
        return x + ts / 2.0, y + ts / 2.0

    def tile_at(self, x, y):
        rows, cols = self._dims()
        if not self.map_data or rows <= 0 or cols <= 0 or not self.collide_point(x, y):
            return None
        ts, ox, oy = self._view()
        if ts <= 0:
            return None
        col = math.floor((x - ox) / ts)
        row = rows - 1 - math.floor((y - oy) / ts)
        return (row, col) if 0 <= row < rows and 0 <= col < cols else None

    # ------------------------------------------------------------- ansicht
    def zoom_by(self, factor, center=None):
        rows, cols = self._dims()
        if not rows or not cols:
            return
        cx, cy = center or self.center
        ts, ox, oy = self._view()
        mx, my = (cx - ox) / ts, (cy - oy) / ts
        new_zoom = _clamp(self.zoom * factor, MIN_ZOOM, MAX_ZOOM)
        new_ts = self._base * new_zoom
        self.pan[0] = cx - mx * new_ts - self.x - (self.width - cols * new_ts) / 2.0
        self.pan[1] = cy - my * new_ts - self.y - (self.height - rows * new_ts) / 2.0
        self.zoom = new_zoom
        self._apply_view()

    def reset_view(self):
        self.pan = [0.0, 0.0]
        self.zoom = 1.0
        self._apply_view()

    def focus_tile(self, pos):
        """Schiebt die Karte (bei Zoom) so, dass das Feld in der Mitte liegt."""
        if pos is None or self.zoom <= 1.01:
            return
        cx, cy = self.tile_center(pos)
        self.pan[0] += self.center_x - cx
        self.pan[1] += self.center_y - cy
        self._apply_view()

    def _apply_view(self):
        ts, ox, oy = self._view()
        self.tile_size = ts
        if self._translate is not None:
            self._translate.xy = (ox, oy)
            self._scale.x = self._scale.y = self.zoom
        self._draw_dynamic()

    # ------------------------------------------------------------ eingabe
    def on_touch_down(self, touch):
        if self.disabled or not self.collide_point(*touch.pos):
            return False
        if getattr(touch, 'is_mouse_scrolling', False):
            button = getattr(touch, 'button', '')
            if button in ('scrolldown', 'scrollright'):
                self.zoom_by(1.15, touch.pos)
            elif button in ('scrollup', 'scrollleft'):
                self.zoom_by(1 / 1.15, touch.pos)
            return True
        touch.grab(self)
        self._touches[touch.uid] = touch
        if len(self._touches) == 2:
            a, b = list(self._touches.values())
            self._pinch = (math.dist(a.pos, b.pos) or 1.0, self.zoom)
            for t in (a, b):
                t.ud[self] = (None, t.pos, t.pos)
        else:
            touch.ud[self] = (self.tile_at(*touch.pos), touch.pos, touch.pos)
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self or self not in touch.ud:
            return super().on_touch_move(touch)
        tile, start, last = touch.ud[self]
        if self._pinch and len(self._touches) == 2:
            a, b = list(self._touches.values())
            distance, start_zoom = self._pinch
            target = _clamp(start_zoom * math.dist(a.pos, b.pos) / distance, MIN_ZOOM, MAX_ZOOM)
            mid = ((a.x + b.x) / 2.0, (a.y + b.y) / 2.0)
            self.zoom_by(target / self.zoom, mid)
            touch.ud[self] = (None, start, touch.pos)
            return True
        if tile is not None and math.dist(start, touch.pos) > dp(12):
            tile = None
        if tile is None and self.zoom > 1.01:
            self.pan[0] += touch.x - last[0]
            self.pan[1] += touch.y - last[1]
            self._apply_view()
        touch.ud[self] = (tile, start, touch.pos)
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        self._touches.pop(touch.uid, None)
        if len(self._touches) < 2:
            self._pinch = None
        tile, _, _ = touch.ud.pop(self, (None, None, None))
        if not self.disabled and tile is not None and self.tile_at(*touch.pos) == tile:
            self.dispatch('on_tile_click', touch, *tile)
        return True

    # ------------------------------------------------------------ effekte
    def animate_move(self, name, path, step=0.13):
        path = [tuple(p) for p in (path or []) if p is not None]
        if len(path) >= 2:
            self._anims[name] = (path, time.monotonic(), step * (len(path) - 1))
            self._ensure_clock()
        return step * max(0, len(path) - 1)

    def float_text(self, pos, text, color=None, delay=0.0, big=False):
        if pos is None:
            return
        self._effects.append({'kind': 'text', 'pos': tuple(pos), 'text': str(text), 'color': color or theme.TEXT,
                              't0': time.monotonic() + delay, 'dur': 1.3, 'big': big})
        self._ensure_clock()

    def burst(self, pos, color=None, delay=0.0):
        if pos is None:
            return
        self._effects.append({'kind': 'burst', 'pos': tuple(pos), 'color': color or theme.DANGER,
                              't0': time.monotonic() + delay, 'dur': 0.45})
        self._ensure_clock()

    def _ensure_clock(self):
        if self._clock is None:
            self._clock = Clock.schedule_interval(self._tick, FPS)

    def _tick(self, _dt):
        now = time.monotonic()
        self._anims = {k: v for k, v in self._anims.items() if now - v[1] <= v[2]}
        self._effects = [e for e in self._effects if now - e['t0'] <= e['dur']]
        if (not self._anims and not self._effects and self.current_turn_pos is None and not self.target_tiles
                and not self.look_tiles):
            self._clock.cancel()
            self._clock = None
        if self.get_root_window() is not None:
            self._draw_dynamic(now)

    # ---------------------------------------------------------- zeichnen
    def draw_map(self):
        self.canvas.clear()
        rows, cols = self._dims()
        if not self.map_data or rows <= 0 or cols <= 0 or self.width <= 0 or self.height <= 0:
            self._translate = self._scale = None
            self.canvas.after.clear()
            return
        self._base = max(1.0, min(self.width / cols, self.height / rows))
        bs = self._base
        tiles = self.map_data.get('tiles') or {}
        artwork = self.map_data.get('artwork')
        ts, ox, oy = self._view()
        self.tile_size = ts
        with self.canvas:
            Color(*theme.color('SURFACE', 0.55))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            StencilPush()
            Rectangle(pos=self.pos, size=self.size)
            StencilUse()
            PushMatrix()
            self._translate = Translate(ox, oy)
            self._scale = Scale(self.zoom, self.zoom, 1)
            from utils.map_document import map_look
            stone = map_look(self.map_data) == 'spiel'
            region = self.map_data.get('region_context')
            if artwork and not stone:
                from ui.map_canvas import draw_artwork
                draw_artwork(artwork, 0, rows * bs, bs, rows, cols, self._label_cache, region)
            else:
                tile_render.draw_background(0, 0, cols * bs, rows * bs)

            def painted():
                # Spieldarstellung: gemalte Elemente liegen über dem Steinboden, unter Wänden und Möbeln.
                if artwork and stone:
                    from ui.map_canvas import draw_artwork
                    draw_artwork(artwork, 0, rows * bs, bs, rows, cols, self._label_cache, background=False)
            tile_render.draw_tiles(tiles, rows, cols, lambda r, c: (c * bs, (rows - 1 - r) * bs), bs, stone,
                                   bool(artwork) and not stone, between=painted)
            if artwork and artwork.get('grid'):
                Color(0, 0, 0, 0.22)
                for r in range(rows + 1):
                    Line(points=[0, r * bs, cols * bs, r * bs], width=1)
                for c in range(cols + 1):
                    Line(points=[c * bs, 0, c * bs, rows * bs], width=1)
            self._draw_zones(rows, cols, bs)
            self._draw_fog(rows, cols, bs)
            self._draw_highlights(rows, bs)
            PopMatrix()
            StencilUnUse()
            Rectangle(pos=self.pos, size=self.size)
            StencilPop()
        self._draw_dynamic()
        if self.current_turn_pos is not None or self.target_tiles or self.look_tiles:
            self._ensure_clock()

    def _draw_zones(self, rows, cols, bs):
        """Zauberflächen (Wolken, Geisterwächter, Mondstrahl): farbiger Schleier mit Rand; unter dem Nebel."""
        from core import zones
        found = zones.map_zones(self.map_data)
        if not found:
            return
        for zone in found:
            cells = {c for c in zones.zone_tiles(self.map_data, zone) if 0 <= c[0] < rows and 0 <= c[1] < cols}
            if not cells:
                continue
            r, g, b, a = zones.color(zone)
            Color(r, g, b, a)
            for row, col in cells:
                Rectangle(pos=(col * bs, (rows - 1 - row) * bs), size=(bs, bs))
            Color(r, g, b, min(1.0, a + 0.45))
            width = max(1.0, bs * 0.03)
            for row, col in cells:  # Umriss: nur Kanten zu Feldern außerhalb der Fläche
                x, y = col * bs, (rows - 1 - row) * bs
                if (row - 1, col) not in cells:
                    Line(points=[x, y + bs, x + bs, y + bs], width=width)
                if (row + 1, col) not in cells:
                    Line(points=[x, y, x + bs, y], width=width)
                if (row, col - 1) not in cells:
                    Line(points=[x, y, x, y + bs], width=width)
                if (row, col + 1) not in cells:
                    Line(points=[x + bs, y, x + bs, y + bs], width=width)

    def _draw_fog(self, rows, cols, bs):
        """Dunkelheit über Feldern außerhalb der Heldensicht, zeilenweise zu Streifen zusammengefasst."""
        fog = self.fog
        if not fog:
            return
        visible = fog['visible']
        player = fog.get('mode') == 'player'
        explored = fog.get('explored') or set()
        faint = fog.get('dim') or set()
        dark = fog.get('dark') or set()
        dim = 0.55 if player else 0.28
        for r in range(rows):
            y = (rows - 1 - r) * bs
            start, alpha = 0, None
            for c in range(cols + 1):
                if c == cols:
                    a = None
                elif (r, c) in visible:
                    a = (0.3 if player else 0.14) if (r, c) in faint else None
                elif player and (r, c) not in explored:
                    a = 1.0
                else:
                    a = dim
                if a != alpha:
                    if alpha is not None:
                        Color(0.02, 0.02, 0.04, alpha)
                        Rectangle(pos=(start * bs, y), size=((c - start) * bs, bs))
                    start, alpha = c, a
        if dark and not player:  # magische Dunkelheit: violetter Schleier, nur bei der Spielleitung
            Color(0.18, 0.05, 0.28, 0.45)
            for r, c in dark:
                if 0 <= r < rows and 0 <= c < cols:
                    Rectangle(pos=(c * bs, (rows - 1 - r) * bs), size=(bs, bs))
        mist = fog.get('mist') or set()
        if mist and not player:  # Nebelwolke: grauer Schleier, nur bei der Spielleitung
            Color(0.62, 0.66, 0.72, 0.42)
            for r, c in mist:
                if 0 <= r < rows and 0 <= c < cols:
                    Rectangle(pos=(c * bs, (rows - 1 - r) * bs), size=(bs, bs))

    def _draw_highlights(self, rows, bs):
        soft = self.highlight_style == 'soft'
        accent = theme.color('ACCENT')
        for pos in self.highlighted_tiles:
            try:
                r, c = pos
            except (TypeError, ValueError):
                continue
            x, y = c * bs, (rows - 1 - r) * bs
            Color(*accent[:3], 0.12 if soft else 0.26)
            RoundedRectangle(pos=(x + bs * 0.07, y + bs * 0.07), size=(bs * 0.86, bs * 0.86), radius=[bs * 0.16])
            if not soft:
                Color(*accent[:3], 0.6)
                Line(rounded_rectangle=(x + bs * 0.08, y + bs * 0.08, bs * 0.84, bs * 0.84, bs * 0.15),
                     width=max(1.0, bs * 0.025))
        if self.current_turn_pos is not None:
            r, c = self.current_turn_pos
            x, y = c * bs, (rows - 1 - r) * bs
            Color(*theme.with_alpha(theme.GOLD, 0.22))
            RoundedRectangle(pos=(x + bs * 0.04, y + bs * 0.04), size=(bs * 0.92, bs * 0.92), radius=[bs * 0.18])

    def _label(self, text, size, color=(1, 1, 1, 1), bold=True, outline=True):
        key = (text, round(size), tuple(round(v, 2) for v in color), bold)
        texture = self._label_cache.get(key)
        if texture is None:
            if len(self._label_cache) > 512:
                self._label_cache.clear()
            kwargs = {'text': text, 'font_size': size, 'color': color, 'bold': bold}
            if outline:
                kwargs.update(outline_width=max(1, int(size / 9)), outline_color=(0.05, 0.05, 0.08))
            label = CoreLabel(**kwargs)
            label.refresh()
            texture = self._label_cache[key] = label.texture
        return texture

    def _draw_dynamic(self, now=None):
        after = self.canvas.after
        after.clear()
        rows, cols = self._dims()
        if not self.map_data or rows <= 0 or cols <= 0:
            return
        now = now or time.monotonic()
        ts, _, _ = self._view()
        pulse = 0.5 + 0.5 * math.sin(now * 4.2)
        with after:
            StencilPush()
            Rectangle(pos=self.pos, size=self.size)
            StencilUse()
            selected_drawn = False
            for pos, name in self._objects:
                cx, cy = self._figure_center(name, pos, now)
                info = self.figure_info(name)
                active = pos == self.current_turn_pos
                selected = pos == self.selected_pos
                stack = self._stacks.get(pos)
                size = ts
                if stack:  # Gespann: Reittier groß und leicht versetzt, Reiter kleiner obendrauf
                    if name == stack[1]:
                        cx, cy, size, active, selected = cx - ts * 0.15, cy - ts * 0.13, ts * 0.86, False, False
                    else:
                        cx, cy, size = cx + ts * 0.18, cy + ts * 0.18, ts * 0.62
                selected_drawn = selected_drawn or selected
                self._draw_token(name, info, cx, cy, size, active, selected, pos in self.target_tiles, pulse)
            if self.selected_pos is not None and not selected_drawn:
                x, y, _ = self.tile_rect(*self.selected_pos)
                Color(*theme.color('ACCENT'))
                Line(rounded_rectangle=(x + 2, y + 2, ts - 4, ts - 4, ts * 0.15), width=dp(2))
            for pos in self.look_tiles:
                self._draw_look_ring(pos, ts, pulse)
            for pos, name in self._objects:
                if pos in (self.current_turn_pos, self.selected_pos) and ts >= dp(26):
                    stack = self._stacks.get(pos)
                    if stack and name == stack[1]:
                        continue  # beim Gespann steht nur der Name des Reiters dran
                    cx, cy = self._figure_center(name, pos, now)
                    label = f'{name} auf {stack[1]}' if stack else name
                    self._draw_name(label, cx, cy + ts * 0.56 + (ts * 0.16 if stack else 0), ts)
            for effect in self._effects:
                self._draw_effect(effect, now, ts)
            StencilUnUse()
            Rectangle(pos=self.pos, size=self.size)
            StencilPop()

    def _draw_look_ring(self, pos, ts, pulse):
        """Grüner Kreis um etwas, das man ansehen oder benutzen kann (wie der rote Zielkreis beim Angriff)."""
        try:
            cx, cy = self.tile_center(pos)
        except (TypeError, ValueError):
            return
        radius = ts * (0.42 + 0.04 * pulse)
        Color(*theme.with_alpha(theme.SUCCESS, 0.12 + 0.1 * pulse))
        Ellipse(pos=(cx - radius, cy - radius), size=(2 * radius, 2 * radius))
        Color(*theme.with_alpha(theme.SUCCESS, 0.65 + 0.35 * pulse))
        Line(circle=(cx, cy, radius), width=max(1.6, ts * 0.055))

    def _figure_center(self, name, pos, now):
        anim = self._anims.get(name)
        stack = self._stacks.get(pos)
        if anim is None and stack:  # Reiter und Reittier laufen gemeinsam
            anim = self._anims.get(stack[0] if name == stack[1] else stack[1])
        if anim:
            path, t0, duration = anim
            progress = _clamp((now - t0) / duration, 0, 1) if duration > 0 else 1
            exact = progress * (len(path) - 1)
            i = min(int(exact), len(path) - 2)
            frac = exact - i
            ax, ay = self.tile_center(path[i])
            bx, by = self.tile_center(path[i + 1])
            hop = math.sin(frac * math.pi) * self.tile_size * 0.08
            return ax + (bx - ax) * frac, ay + (by - ay) * frac + hop
        return self.tile_center(pos)

    def _draw_token(self, name, info, cx, cy, ts, active, selected, targeted, pulse):
        side = info.get('side')
        down = bool(info.get('down'))
        base_y = cy - ts * 0.06
        tile_render.token_shadow(cx, cy, ts)
        if active:
            grow = ts * (0.46 + 0.05 * pulse)
            Color(*theme.with_alpha(theme.GOLD, 0.35 + 0.4 * pulse))
            Line(circle=(cx, base_y, grow), width=max(1.2, ts * 0.04))
        base_y, d = tile_render.token_disc(cx, cy, ts, side)
        texture = self._texture_for(name, info)
        if texture is not None:
            if down:
                s = ts * 0.9
                Color(0.6, 0.6, 0.66, 0.85)
                PushMatrix()
                Rotate(angle=90, origin=(cx, base_y))
                Rectangle(texture=texture, pos=(cx - s / 2, base_y - s / 2), size=(s, s))
                PopMatrix()
            else:
                tile_render.token_sprite(texture, cx, base_y, d, ts)
        away = info.get('away')
        if away:  # verbannt oder auf der Ätherebene: verblasst, mit Kurztext
            Color(0.06, 0.06, 0.1, 0.62)
            Ellipse(pos=(cx - d / 2, base_y - d / 2), size=(d, d))
            if ts >= 22:
                texture = self._label(str(away), max(sp(8), ts * 0.17), theme.GOLD)
                Color(1, 1, 1, 1)
                Rectangle(texture=texture, pos=(cx - texture.width / 2, base_y - texture.height / 2),
                          size=texture.size)
        if selected:
            Color(*theme.color('ACCENT'))
            Line(circle=(cx, base_y, d / 2 + max(1.5, ts * 0.04)), width=max(1.4, ts * 0.035))
        if targeted:
            Color(*theme.with_alpha(theme.ENEMY, 0.45 + 0.5 * pulse))
            radius = d / 2 + ts * (0.06 + 0.03 * pulse)
            Line(circle=(cx, base_y, radius), width=max(1.4, ts * 0.04))
            for angle in (0, 90, 180, 270):
                a = math.radians(angle)
                Line(points=[cx + math.cos(a) * radius * 0.8, base_y + math.sin(a) * radius * 0.8,
                             cx + math.cos(a) * radius * 1.18, base_y + math.sin(a) * radius * 1.18],
                     width=max(1.2, ts * 0.03))
        ratio = info.get('ratio')
        if ratio is None and info.get('max_hp'):
            try:
                ratio = float(info.get('hp', 0)) / float(info['max_hp'])
            except (TypeError, ValueError, ZeroDivisionError):
                ratio = None
        if ratio is not None and ts >= 16:
            ratio = _clamp(ratio, 0, 1)
            width, height = ts * 0.72, max(3.0, ts * 0.075)
            x, y = cx - width / 2, cy - ts * 0.5 + max(1.0, ts * 0.02)
            Color(0.05, 0.05, 0.08, 0.85)
            RoundedRectangle(pos=(x - 1, y - 1), size=(width + 2, height + 2), radius=[height / 2])
            Color(*(theme.SUCCESS if ratio > 0.5 else theme.GOLD if ratio > 0.25 else theme.DANGER))
            if ratio > 0:
                RoundedRectangle(pos=(x, y), size=(max(height, width * ratio), height), radius=[height / 2])
        if down and ts >= 22:
            texture = self._label('K.O.', max(sp(9), ts * 0.2), theme.DANGER)
            Color(1, 1, 1, 1)
            Rectangle(texture=texture, pos=(cx - texture.width / 2, base_y + d * 0.1), size=texture.size)
        states = info.get('conditions') or []
        if states and not down and ts >= 12:
            # Zustände (Vergiftet, Liegend …): goldener Punkt oben rechts am Token, ab mittlerer Größe mit Anzahl
            r = max(dp(4), ts * 0.15)
            bx, by = cx + d * 0.36, base_y + d * 0.36
            Color(0.05, 0.05, 0.08, 0.9)
            Ellipse(pos=(bx - r - 1, by - r - 1), size=(2 * r + 2, 2 * r + 2))
            Color(*theme.GOLD)
            Ellipse(pos=(bx - r, by - r), size=(2 * r, 2 * r))
            if r >= dp(6):
                texture = self._label(str(len(states)), max(sp(8), r * 1.3), (0.08, 0.08, 0.1, 1), bold=True,
                                      outline=False)
                Color(1, 1, 1, 1)
                Rectangle(texture=texture, pos=(bx - texture.width / 2, by - texture.height / 2), size=texture.size)

    def _draw_name(self, name, cx, y, ts):
        texture = self._label(str(name)[:24], _clamp(ts * 0.22, sp(10), sp(15)), (1, 1, 1, 1), bold=True,
                              outline=False)
        w, h = texture.width + dp(12), texture.height + dp(4)
        Color(0.06, 0.07, 0.11, 0.82)
        RoundedRectangle(pos=(cx - w / 2, y), size=(w, h), radius=[h / 2])
        Color(1, 1, 1, 1)
        Rectangle(texture=texture, pos=(cx - texture.width / 2, y + dp(2)), size=texture.size)

    def _draw_effect(self, effect, now, ts):
        progress = (now - effect['t0']) / effect['dur']
        if progress < 0:
            return
        cx, cy = self.tile_center(effect['pos'])
        color = effect['color']
        if effect['kind'] == 'burst':
            Color(*color[:3], max(0.0, 0.8 * (1 - progress)))
            Line(circle=(cx, cy, ts * (0.3 + 0.5 * progress)), width=max(1.5, ts * 0.06 * (1 - progress) + 1))
            Color(*color[:3], max(0.0, 0.35 * (1 - progress)))
            r = ts * (0.25 + 0.2 * progress)
            Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
            return
        size = _clamp(ts * (0.42 if effect.get('big') else 0.32), sp(13), sp(30))
        texture = self._label(effect['text'], size, color[:3] + (1,))
        rise = ts * (0.25 + 0.75 * progress)
        alpha = 1.0 if progress < 0.6 else max(0.0, 1 - (progress - 0.6) / 0.4)
        Color(1, 1, 1, alpha)
        Rectangle(texture=texture, pos=(cx - texture.width / 2, cy + rise), size=texture.size)

    def on_size(self, *args):
        self.draw_map()

    def on_pos(self, *args):
        # Tab- und Bildschirmwechsel verschieben das Widget ohne Größenänderung.
        self.draw_map()
