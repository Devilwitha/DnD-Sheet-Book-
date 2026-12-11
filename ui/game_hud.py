"""Bausteine der Spielansicht: Initiativeleiste, Figurenkarte und Lebensbalken."""
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from core import appearance
from ui import theme
from ui.avatar import AvatarView


def side_color(info):
    side = (info or {}).get('side')
    return theme.PLAYER if side == 'player' else theme.ENEMY if side == 'enemy' else theme.ALLY if side == 'ally' else theme.NEUTRAL


def avatar_kwargs(name, info):
    info = info or {}
    if info.get('side') == 'player' or info.get('race'):
        return {'look': info.get('look') or {}, 'race': str(info.get('race') or ''), 'enemy': ''}
    return {'look': None, 'race': '', 'enemy': str(info.get('enemy') or name)}


def hp_ratio(info):
    info = info or {}
    if info.get('ratio') is not None:
        return max(0.0, min(1.0, float(info['ratio'])))
    try:
        return max(0.0, min(1.0, float(info.get('hp', 0)) / float(info['max_hp'])))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


class HpBar(Widget):
    """Abgerundeter Lebensbalken mit Text (z. B. "7/13 TP")."""
    ratio = NumericProperty(1.0)
    text = StringProperty('')

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._label = Label(font_size='13sp', bold=True)
        self.add_widget(self._label)
        self.bind(pos=self._redraw, size=self._redraw, ratio=self._redraw, text=self._redraw)
        self._redraw()

    def _redraw(self, *_):
        self.canvas.before.clear()
        ratio = max(0.0, min(1.0, self.ratio))
        radius = self.height / 2.0
        with self.canvas.before:
            Color(0.05, 0.05, 0.08, 0.75)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[radius])
            if ratio > 0:
                Color(*(theme.SUCCESS if ratio > 0.5 else theme.GOLD if ratio > 0.25 else theme.DANGER))
                RoundedRectangle(pos=self.pos, size=(max(self.height, self.width * ratio), self.height),
                                 radius=[radius])
        self._label.text = self.text
        self._label.pos = self.pos
        self._label.size = self.size


class _Card(BoxLayout):
    def __init__(self, fill=None, edge=None, **kwargs):
        super().__init__(**kwargs)
        self._fill, self._edge = fill, edge
        self.bind(pos=self._redraw, size=self._redraw)
        theme.palette.bind(revision=self._redraw)

    def set_colors(self, fill=None, edge=None):
        self._fill, self._edge = fill, edge
        self._redraw()

    def _redraw(self, *_):
        self.canvas.before.clear()
        radius = min(dp(14), self.height / 2.0)
        with self.canvas.before:
            Color(*(self._fill or theme.color('SURFACE_HIGH', 0.92)))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[radius])
            if self._edge:
                Color(*self._edge)
                Line(rounded_rectangle=(self.x + 1, self.y + 1, self.width - 2, self.height - 2, radius), width=dp(1.4))


class InitiativeChip(ButtonBehavior, _Card):
    """Ein Eintrag der Initiativeleiste; Antippen wählt die Figur aus."""

    def __init__(self, name, roll, info, active=False, selected=False, **kwargs):
        fill = theme.with_alpha(theme.GOLD, 0.28) if active else theme.color('SURFACE_HIGH', 0.92)
        edge = theme.GOLD if active else theme.color('ACCENT') if selected else None
        super().__init__(fill=fill, edge=edge, size_hint=(None, 1), width=dp(158), padding=(dp(6), dp(4)),
                         spacing=dp(6), **kwargs)
        self.figure_name = name
        down = bool((info or {}).get('down'))
        avatar = AvatarView(shape='circle', ring_color=side_color(info), size_hint=(None, 1), width=dp(42),
                            **avatar_kwargs(name, info))
        avatar.opacity = 0.45 if down else 1
        self.add_widget(avatar)
        muted = theme.hex_color('MUTED')
        state = ' · K.O.' if down else ''
        label = Label(text=f'[b]{name}[/b]\n[size=12sp][color={muted}]Ini {roll}{state}[/color][/size]', markup=True,
                      halign='left', valign='middle', font_size='14sp', max_lines=2)
        label.bind(size=lambda w, s: setattr(w, 'text_size', s))
        self.add_widget(label)


class FigureCard(_Card):
    """Werte der ausgewählten Figur: Sprite, Name, Lebenspunkte, Rüstung, Bewegung, Angriffe.

    ``compact`` (knappe Bildschirmhöhe, z. B. Außendisplay eines Klapp-Handys) blendet die
    Zeile Volk · Klasse · Stufe aus und verkleinert das Bild; die Karte braucht dann 76 dp.
    """
    compact = BooleanProperty(False)

    def __init__(self, **kwargs):
        kwargs.setdefault('padding', (dp(8), dp(6)))
        kwargs.setdefault('spacing', dp(10))
        super().__init__(**kwargs)
        self.avatar = AvatarView(size_hint=(None, 1), width=dp(76), live=True)
        self.shown_name = None
        self.add_widget(self.avatar)
        column = BoxLayout(orientation='vertical', spacing=dp(3))
        self.title = Label(font_size='17sp', bold=True, halign='left', valign='middle', shorten=True,
                           size_hint_y=None, height=dp(24))
        self.subtitle = Label(font_size='13sp', halign='left', valign='middle', shorten=True, size_hint_y=None,
                              height=dp(20), color=theme.color('MUTED'))
        self.hp = HpBar(size_hint_y=None, height=dp(20))
        self.stats = Label(font_size='13sp', halign='left', valign='middle', markup=True, size_hint_y=None,
                           height=dp(20), shorten=True, shorten_from='right')
        for widget in (self.title, self.subtitle, self.hp, self.stats):
            if isinstance(widget, Label):
                widget.bind(size=lambda w, s: setattr(w, 'text_size', s))
            column.add_widget(widget)
        self.add_widget(column)
        self.bind(compact=self._apply_compact)
        self._apply_compact()
        self.show(None, None)

    def _apply_compact(self, *_):
        self.avatar.width = dp(60) if self.compact else dp(76)
        self.subtitle.height = 0 if self.compact else dp(20)
        self.subtitle.opacity = 0 if self.compact else 1

    def show(self, name, info, turn_state=None, active=False):
        info = info or {}
        self.set_colors(edge=theme.GOLD if active else None)
        self.shown_name = str(name) if name else None
        if not name:
            self.avatar.opacity = 0
            self.title.text = 'Keine Figur gewählt'
            self.subtitle.text = 'Figur auf der Karte oder in der Initiativeleiste antippen.'
            self.hp.opacity = 0
            self.stats.text = ''
            return
        self.avatar.opacity = 0.5 if info.get('down') else 1
        for key, value in avatar_kwargs(name, info).items():
            setattr(self.avatar, key, value)
        self.avatar.ring_color = side_color(info)
        self.title.text = str(name)
        self.subtitle.text = info.get('kind') or ('Spielfigur' if info.get('side') == 'player' else 'Kartenfigur')
        ratio = hp_ratio(info)
        self.avatar.show_health(ratio, str(name), info.get('hits'))
        self.hp.opacity = 0 if ratio is None else 1
        self.hp.ratio = ratio or 0
        if info.get('max_hp'):
            self.hp.text = f"{info.get('hp', 0)}/{info['max_hp']} TP" + ('  ·  K.O.' if info.get('down') else '')
        else:
            self.hp.text = ''
        parts = []
        if info.get('ac') is not None:
            parts.append(f"RK [b]{info['ac']}[/b]")
        if active and turn_state:
            parts.append(f"Bewegung [b]{turn_state.get('movement_left', 0)}[/b]")
            bonus = turn_state.get('bonus_attacks', 0) + turn_state.get('haste_attacks', 0)
            parts.append(f"Angriffe [b]{turn_state.get('attacks_left', 0)}[/b]" + (f' +{bonus}' if bonus else ''))
        elif info.get('speed') is not None:
            parts.append(f"Tempo {info['speed']} Felder")
        states = [str(s) for s in (info.get('conditions') or []) if isinstance(s, str)]
        if states:
            parts.append('[color=f5b942][b]' + ', '.join(states).replace('[', '(').replace(']', ')') + '[/b][/color]')
        self.stats.text = '   '.join(parts)

    def react(self, name, kind):
        """Mimik im Bild ('attack', 'pain', 'heal'), wenn die Karte gerade diese Figur zeigt."""
        if name and name == self.shown_name:
            self.avatar.react(kind)


def race_label(race):
    return appearance.race_profile(race)['label'] if race else ''
