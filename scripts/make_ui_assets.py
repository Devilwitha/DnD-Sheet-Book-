"""Erzeugt die farbneutralen Design-Grafiken in assets/ui.

Aufruf aus dem Projektordner: python scripts/make_ui_assets.py
Popup- und Tab-Flächen sind hellgrau mit weißer Kante; die App färbt sie mit der
Flächenfarbe des gewählten Schemas ein (ui/theme.py, panel_tint). Gezeichnet
wird vierfach vergrößert und dann verkleinert, damit Rundungen glatt werden.
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'assets', 'ui')
SCALE = 4
PANEL_FILL = 220  # muss zu ui/theme.py (_PANEL_FILL) passen


def canvas(size):
    img = Image.new('RGBA', (size * SCALE, size * SCALE), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def save(img, size, name):
    img.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, name))


def panel(name, alpha):
    size, radius, s = 96, 22, SCALE
    img, draw = canvas(size)
    draw.rounded_rectangle((0, 0, size * s - 1, size * s - 1), radius * s,
                           fill=(PANEL_FILL, PANEL_FILL, PANEL_FILL, alpha))
    draw.rounded_rectangle((s // 2, s // 2, size * s - 1 - s // 2, size * s - 1 - s // 2), radius * s,
                           outline=(255, 255, 255, alpha), width=s)
    save(img, size, name)


def slider_track():
    size = 16
    img, draw = canvas(size)
    draw.rounded_rectangle((0, 0, size * SCALE - 1, size * SCALE - 1), 8 * SCALE, fill=(255, 255, 255, 60))
    save(img, size, 'slider_track.png')


def slider_knob():
    size, s = 64, SCALE
    img, draw = canvas(size)
    draw.ellipse((7 * s, 6 * s, 59 * s, 60 * s), fill=(0, 0, 0, 80))  # weicher Schatten
    draw.ellipse((5 * s, 4 * s, 57 * s, 56 * s), fill=(255, 255, 255, 255))
    save(img, size, 'slider_knob.png')


def clear():
    Image.new('RGBA', (8, 8), (0, 0, 0, 0)).save(os.path.join(OUT, 'clear.png'))


def main():
    os.makedirs(OUT, exist_ok=True)
    panel('popup.png', 250)
    panel('panel.png', 215)
    slider_track()
    slider_knob()
    clear()
    print('Grafiken erzeugt in', OUT)


if __name__ == '__main__':
    main()
