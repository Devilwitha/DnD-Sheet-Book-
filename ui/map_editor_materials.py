"""Karteneditor: Materialien (Texturen) für Böden und Wände der Spielfelder wählen und malen."""
from core.tile_sprites import FLOOR_STYLES, WALL_STYLES

PREFIX = 'Material: '
DEFAULT = PREFIX + 'Standard'


def style_values(tile_type):
    """Spinner-Einträge passend zum Feldtyp (Wand → Mauerarten, sonst Bodenbeläge)."""
    table = WALL_STYLES if tile_type == 'Wand' else FLOOR_STYLES
    return [DEFAULT] + [PREFIX + label for label in table.values()]


def style_key(tile_type, text):
    """Schlüssel des gewählten Materials oder None für die schlichte Standarddarstellung."""
    label = str(text or '')[len(PREFIX):] if str(text or '').startswith(PREFIX) else str(text or '')
    table = WALL_STYLES if tile_type in ('Wand', 'Wall') else FLOOR_STYLES
    return next((key for key, value in table.items() if value == label), None)


def apply_style(tile, style):
    """Setzt oder entfernt das Material eines Feldes (passend zu seinem Typ)."""
    table = WALL_STYLES if tile.get('type') == 'Wall' else FLOOR_STYLES
    if style in table:
        tile['style'] = style
    else:
        tile.pop('style', None)


class MaterialTools:
    """Mixin für den Karteneditor: Material-Spinner im Werkzeug „Spielfelder“."""

    def choose_tile_style(self, value):
        tile_type = str(getattr(self.ids.get('tile_type_spinner'), 'text', 'Boden'))
        key = style_key(tile_type, value)
        if hasattr(self, 'status'):
            self.status = (f'Material {value[len(PREFIX):]}: Felder antippen oder darüber ziehen.' if key
                           else 'Standarddarstellung ohne Material.')
        if getattr(self, 'tool', None) != 'tile':
            self.set_tool('tile')

    def sync_style_spinner(self):
        spinner = self.ids.get('tile_style_spinner') if hasattr(self.ids, 'get') else None
        if spinner is None:
            return
        tile_type = str(getattr(self.ids.get('tile_type_spinner'), 'text', 'Boden'))
        values = style_values(tile_type)
        spinner.values = values
        if spinner.text not in values:
            spinner.text = DEFAULT

    def painted_style(self, paint_tool):
        """Material für das gerade gemalte Feld (paint_tool: Floor, Wall, Door …)."""
        spinner = self.ids.get('tile_style_spinner') if hasattr(self.ids, 'get') else None
        if spinner is None:
            return None
        return style_key('Wall' if paint_tool == 'Wall' else 'Boden', spinner.text)

    # ---- Formen (Raum, Rechteck, Linie) -------------------------------------------------------
    def tile_shape(self):
        """Gewählte Form im Werkzeug „Spielfelder“ (utils.map_shapes)."""
        from utils.map_shapes import shape_key
        spinner = self.ids.get('tile_shape_spinner') if hasattr(self.ids, 'get') else None
        return shape_key(getattr(spinner, 'text', ''))

    def choose_tile_shape(self, value):
        from utils.map_shapes import HINTS, shape_key
        if getattr(self, 'tool', None) != 'tile':
            self.set_tool('tile')
        if hasattr(self, 'status'):
            self.status = HINTS[shape_key(value)]

    def shape_styles(self):
        """(Wandmaterial, Bodenmaterial) für eine Form: das Material gilt für den gewählten Feldtyp."""
        tile_type = str(getattr(self.ids.get('tile_type_spinner'), 'text', 'Boden'))
        spinner = self.ids.get('tile_style_spinner') if hasattr(self.ids, 'get') else None
        style = style_key(tile_type, getattr(spinner, 'text', ''))
        return (style, None) if tile_type == 'Wand' else (None, style)

    # ---- Darstellung der Karte ----------------------------------------------------------------
    def look_title(self):
        from utils.map_document import map_look
        data = getattr(self, 'map_data', None) or {}
        return ('Darstellung: wie im Spiel (Steinboden)' if map_look(data) == 'spiel'
                else 'Darstellung: Zeichnung (Pergament)')

    def sync_look_button(self):
        button = getattr(self, '_look_button', None)
        if button is not None and getattr(self, 'atlas', None):
            button.text = self.look_title()
        light_button = getattr(self, '_light_button', None)
        if light_button is not None and getattr(self, 'atlas', None):
            light_button.text = self.light_title()

    def light_title(self):
        from core import light
        return f'Licht: {light.AMBIENT_LABELS[light.ambient(getattr(self, "map_data", None) or {})]}'

    def cycle_light(self):
        """Grundlicht der Karte: Sonnenlicht, hell, dämmrig, dunkel (core/light.py)."""
        from core import light

        def step():
            data = self._m()
            order = list(light.AMBIENT)
            data['light'] = order[(order.index(light.ambient(data)) + 1) % len(order)]
        if self._txn(step):
            button = getattr(self, '_light_button', None)
            if button is not None:
                button.text = self.light_title()
            self.status = f"{self.light_title()}: {light.AMBIENT_HINTS[light.ambient(self._m())]}."

    def toggle_look(self):
        """Wechselt zwischen Steinboden wie in der Sitzung und gezeichnetem Pergament als Boden."""
        from utils.map_document import map_look

        def flip():
            data = self._m()
            data['look'] = 'zeichnung' if map_look(data) == 'spiel' else 'spiel'
        if self._txn(flip):
            self.sync_look_button()
            self.status = ('Wie im Spiel: Steinplatten auf jedem Bodenfeld, Gemaltes liegt darüber.'
                           if map_look(self._m()) == 'spiel'
                           else 'Zeichnung: Pergament und Gemaltes bilden den Boden; Hintergrund unter „Karte …“ färben.')
