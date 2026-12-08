"""Aussehen-Editor: Sprite einer Figur je nach Rasse zusammenstellen."""
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from core import appearance
from ui import theme
from ui.avatar import AvatarView

FIELDS = ['skin', 'hair_style', 'hair_color', 'beard', 'eyes', 'outfit', 'outfit_color', 'accessory', 'mark']


def visible_fields(race):
    profile = appearance.race_profile(race)
    fields = list(FIELDS)
    if profile.get('no_hair'):
        fields = [f for f in fields if f not in ('hair_style', 'hair_color')]
    if profile.get('no_beard'):
        fields = [f for f in fields if f != 'beard']
    return fields


def _label(text='', **kwargs):
    label = Label(text=text, **kwargs)
    label.bind(size=lambda w, size: setattr(w, 'text_size', size))
    return label


class _Swatch(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.rgb = None
        self.bind(pos=self.redraw, size=self.redraw)

    def set_color(self, rgb):
        self.rgb = rgb
        self.redraw()

    def redraw(self, *_):
        self.canvas.clear()
        if not self.rgb:
            return
        side = min(self.width, self.height) - dp(8)
        with self.canvas:
            Color(*(v / 255.0 for v in self.rgb), 1)
            RoundedRectangle(pos=(self.center_x - side / 2, self.center_y - side / 2), size=(side, side),
                             radius=[dp(8)])


class AvatarEditor(BoxLayout):
    """Inhalt des Editor-Popups. on_done(look) erhält das fertige Aussehen."""

    def __init__(self, look, race, on_done, on_cancel, **kwargs):
        super().__init__(orientation='vertical', spacing=dp(10), **kwargs)
        self.race = race or ''
        self.look = appearance.normalize(look, self.race)
        self._on_done, self._on_cancel = on_done, on_cancel
        self._values = {}

        body = BoxLayout(spacing=dp(14))
        preview = BoxLayout(orientation='vertical', spacing=dp(8), size_hint_x=0.42)
        self.preview = AvatarView(look=self.look, race=self.race, ring_color=theme.accent())
        preview.add_widget(self.preview)
        side = BoxLayout(orientation='vertical', spacing=dp(4), size_hint_y=None, height=dp(108))
        tokens = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(10))
        tokens.add_widget(Widget())
        self.token = AvatarView(look=self.look, race=self.race, shape='circle', ring_color=theme.PLAYER,
                                size_hint=(None, None), size=(dp(56), dp(56)))
        tokens.add_widget(self.token)
        tokens.add_widget(_label('Spielfigur auf der Karte', font_size='13sp', color=theme.color('MUTED'),
                                 halign='left', valign='middle', size_hint_x=None, width=dp(150)))
        tokens.add_widget(Widget())
        side.add_widget(tokens)
        race_label = appearance.race_profile(self.race)['label']
        side.add_widget(_label(f'Rassenmerkmale ({race_label}) kommen automatisch dazu.', font_size='13sp',
                               color=theme.color('MUTED'), size_hint_y=None, height=dp(40), halign='center',
                               valign='middle'))
        preview.add_widget(side)
        body.add_widget(preview)
        self._body, self._preview_box, self._side = body, preview, side
        self.bind(width=self._arrange)

        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=(0, 0, dp(6), 0))
        grid.bind(minimum_height=grid.setter('height'))
        for field in visible_fields(self.race):
            grid.add_widget(self._row(field))
        scroll.add_widget(grid)
        body.add_widget(scroll)
        self.add_widget(body)

        buttons = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(10))
        buttons.add_widget(Button(text='Zufällig', on_release=lambda *_: self.randomize()))
        buttons.add_widget(Button(text='Abbrechen', on_release=lambda *_: self._on_cancel()))
        buttons.add_widget(Button(text='Übernehmen', bold=True, background_color=theme.color('ACCENT_FILL'),
                                  on_release=lambda *_: self._on_done(dict(self.look))))
        self.add_widget(buttons)
        self.refresh()

    def _arrange(self, *_):
        """Schmal (Handy hochkant): Vorschau oben quer über die Breite, darunter die Auswahl in voller Breite."""
        narrow = self.width < dp(560)
        body, box, side = self._body, self._preview_box, self._side
        if narrow:
            body.orientation = 'vertical'
            box.orientation = 'horizontal'
            box.size_hint = (1, None)
            box.height = dp(150)
            self.preview.size_hint = (None, 1)
            self.preview.width = dp(150)
            side.size_hint_y = 1
        else:
            body.orientation = 'horizontal'
            box.orientation = 'vertical'
            box.size_hint = (0.42, 1)
            self.preview.size_hint = (1, 1)
            side.size_hint_y = None
            side.height = dp(108)

    def _row(self, field):
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        row.add_widget(_label(appearance.LABELS[field], size_hint_x=None, width=dp(118), halign='left',
                              valign='middle', shorten=True))
        row.add_widget(Button(text='<', size_hint_x=None, width=dp(48),
                              on_release=lambda *_: self.step(field, -1)))
        holder = BoxLayout()
        swatch = _Swatch()
        value = Label(halign='center', valign='middle')
        holder.add_widget(swatch if field == 'skin' or field in appearance.PALETTES else value)
        row.add_widget(holder)
        row.add_widget(Button(text='>', size_hint_x=None, width=dp(48),
                              on_release=lambda *_: self.step(field, 1)))
        self._values[field] = (value, swatch)
        return row

    def step(self, field, direction):
        self.look = appearance.cycle(self.look, field, direction, self.race)
        self.refresh()

    def randomize(self):
        self.look = appearance.random_appearance(self.race)
        self.refresh()

    def refresh(self):
        self.preview.look = dict(self.look)
        self.token.look = dict(self.look)
        for field, (value, swatch) in self._values.items():
            value.text = appearance.value_label(self.look, field, self.race)
            swatch.set_color(appearance.swatch(self.look, field, self.race))


def open_avatar_editor(look, race, on_done, title='Aussehen gestalten'):
    """Öffnet den Editor als Popup; on_done(look) wird nach "Übernehmen" aufgerufen."""
    from utils.helpers import create_styled_popup
    holder = {}

    def done(result):
        holder['popup'].dismiss()
        on_done(result)

    editor = AvatarEditor(look, race, done, lambda: holder['popup'].dismiss())
    popup = create_styled_popup(title=title, content=editor, size_hint=(0.92, 0.88))
    holder['popup'] = popup
    popup.open()
    return popup
