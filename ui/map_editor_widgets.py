"""Widgets des Karteneditors für Gegenstandspalette und Vorlagenvorschau."""
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from ui.map_props import draw_prop, draw_mimic_hint
from utils.map_templates import CHARS, TEMPLATES, template, template_cells, template_size

ERASE = '__erase__'


class PropIcon(Widget):
    """Zeichnet einen Gegenstand (oder den Radierer) mittig in sein Rechteck."""

    def __init__(self, kind, **kwargs):
        super().__init__(**kwargs)
        self.kind = kind
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *_):
        self.canvas.clear()
        side = min(self.width, self.height)
        x = self.x + (self.width - side) / 2
        y = self.y + (self.height - side) / 2
        with self.canvas:
            Color(0.22, 0.24, 0.29, 1)
            RoundedRectangle(pos=(x, y), size=(side, side), radius=[side * 0.18])
            if self.kind == ERASE:
                Color(0.95, 0.45, 0.45, 1)
                Line(points=[x + side * 0.28, y + side * 0.28, x + side * 0.72, y + side * 0.72], width=max(1, side * 0.05))
                Line(points=[x + side * 0.28, y + side * 0.72, x + side * 0.72, y + side * 0.28], width=max(1, side * 0.05))
            else:
                draw_prop(self.kind, x + side * 0.08, y + side * 0.08, side * 0.84)


class PropButton(ButtonBehavior, BoxLayout):
    """Ein Eintrag der Gegenstandspalette (Symbol und Name)."""

    def __init__(self, kind, title, **kwargs):
        super().__init__(orientation='vertical', size_hint_y=None, height=dp(74), padding=dp(3), spacing=dp(1),
                         **kwargs)
        self.kind = kind
        self.selected = False
        self.add_widget(PropIcon(kind))
        label = Label(text=title, font_size='11sp', size_hint_y=None, height=dp(18), shorten=True,
                      shorten_from='right', halign='center', valign='middle')
        label.bind(size=lambda w, s: setattr(w, 'text_size', s))
        self.add_widget(label)
        self.bind(pos=self._frame, size=self._frame)

    def set_selected(self, value):
        self.selected = bool(value)
        self._frame()

    def _frame(self, *_):
        self.canvas.before.clear()
        if not self.selected:
            return
        with self.canvas.before:
            Color(0.08, 0.62, 0.55, 0.35)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
            Color(0.2, 0.85, 0.75, 1)
            Line(rounded_rectangle=(self.x + 1, self.y + 1, self.width - 2, self.height - 2, dp(8)), width=dp(1.3))


class TemplatePreview(Widget):
    """Verkleinerte Ansicht einer Raumvorlage (Wände, Türen, Gegenstände, Gegner)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.key, self.rotation = TEMPLATES[0]['key'], 0
        self.bind(pos=self._redraw, size=self._redraw)

    def show(self, key, rotation):
        self.key, self.rotation = key, rotation
        self._redraw()

    def _redraw(self, *_):
        self.canvas.clear()
        rows, cols = template_size(self.key, self.rotation)
        if not rows or not cols or self.width < 4 or self.height < 4:
            return
        unit = min(self.width / cols, self.height / rows)
        ox = self.x + (self.width - unit * cols) / 2
        oy = self.y + (self.height - unit * rows) / 2
        enemies = template(self.key).get('enemies') or {}
        with self.canvas:
            Color(0.1, 0.12, 0.14, 1)
            Rectangle(pos=(ox, oy), size=(unit * cols, unit * rows))
            for r, c, ch in template_cells(self.key, self.rotation):
                x, y = ox + c * unit, oy + (rows - 1 - r) * unit
                if ch == '#':
                    Color(0.2, 0.19, 0.25, 1)
                elif ch == '+':
                    Color(0.55, 0.36, 0.2, 1)
                else:
                    Color(0.36, 0.36, 0.42, 1)
                Rectangle(pos=(x + 0.5, y + 0.5), size=(unit - 1, unit - 1))
                kind = CHARS.get(ch)
                if kind:
                    draw_prop(kind, x, y, unit)
                    if ch == 'm':
                        draw_mimic_hint(x, y, unit)
                elif ch in enemies:
                    Color(0.9, 0.3, 0.32, 1)
                    Ellipse(pos=(x + unit * 0.15, y + unit * 0.15), size=(unit * 0.7, unit * 0.7))
