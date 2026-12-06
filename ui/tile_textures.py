"""Kivy-Texturen für Boden- und Wandmaterialien (Pixel aus core/tile_sprites.py) und Gegenstandssymbole."""
from kivy.graphics import Color, Rectangle
from kivy.graphics.texture import Texture

from core.tile_sprites import FLOOR_STYLES, WALL_STYLES, tile_pixels, variant_for

_TEXTURES = {}


def _texture(rows):
    size = len(rows)
    buf = bytearray()
    for row in reversed(rows):  # Kivy: unterste Zeile zuerst
        for px in row:
            buf.extend(px if px is not None else (0, 0, 0, 0))
    tex = Texture.create(size=(size, size), colorfmt='rgba')
    tex.blit_buffer(bytes(buf), colorfmt='rgba', bufferfmt='ubyte')
    tex.mag_filter = 'nearest'
    tex.min_filter = 'nearest'
    return tex


def tile_texture(kind, style, variant):
    key = (kind, style, variant)
    if key not in _TEXTURES:
        _TEXTURES[key] = _texture(tile_pixels(kind, style, variant))
    return _TEXTURES[key]


def tile_style(tile):
    """Material eines Feldes oder None (dann bleibt die bisherige, schlichte Darstellung)."""
    style = tile.get('style') if isinstance(tile, dict) else None
    if not isinstance(style, str):
        return None
    kind = 'wall' if tile.get('type') == 'Wall' else 'floor'
    return style if style in (WALL_STYLES if kind == 'wall' else FLOOR_STYLES) else None


def draw_tile_style(tile, row, col, x, y, size, alpha=1.0):
    """Zeichnet die Materialtextur des Feldes; liefert False, wenn das Feld kein Material hat."""
    style = tile_style(tile)
    if style is None:
        return False
    kind = 'wall' if tile.get('type') == 'Wall' else 'floor'
    Color(1, 1, 1, alpha)
    Rectangle(texture=tile_texture(kind, style, variant_for(row, col)), pos=(x, y), size=(size, size))
    return True


def icon_texture(icon, color=None, magic=False):
    """Gegenstandssymbol (core/item_sprites.py) als Textur."""
    from core.item_sprites import icon_pixels
    key = ('icon', icon, color, magic)
    if key not in _TEXTURES:
        _TEXTURES[key] = _texture(icon_pixels(icon, color, magic))
    return _TEXTURES[key]
