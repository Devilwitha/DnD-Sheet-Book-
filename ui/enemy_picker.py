"""Gegnerauswahl mit Suche, Typfilter, Sortierung und Sprite-Vorschau.

Wird von der DM-Sitzung, der Spielvorbereitung und dem Karteneditor genutzt. Bei über
300 Monstern zeigt die Liste höchstens LIMIT Treffer; die Suche grenzt weiter ein.
"""
from kivy.clock import Clock
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from ui import theme
from ui.avatar import AvatarView
from utils.enemy_catalog import ALL_TYPES, LIMIT, SORTS, describe, search, type_options
from utils.helpers import create_styled_popup

ROW_H = dp(64)


class EnemyRow(ButtonBehavior, BoxLayout):
    """Antippbare Zeile: Sprite, Name und „HG · Typ · Größe · TP · RK“."""

    def __init__(self, name, data, **kwargs):
        super().__init__(orientation='horizontal', size_hint_y=None, height=ROW_H, spacing=dp(10),
                         padding=(dp(6), dp(4)), **kwargs)
        self.enemy_name = name
        self.add_widget(AvatarView(enemy=name, size_hint_x=None, width=ROW_H - dp(8)))
        texts = BoxLayout(orientation='vertical')
        title = Label(text=f'[b]{_escape(name)}[/b]', markup=True, halign='left', valign='bottom',
                      font_size='16sp', shorten=True, shorten_from='right')
        info = Label(text=describe(data), halign='left', valign='top', font_size='13sp',
                     color=theme.color('MUTED'), shorten=True, shorten_from='right')
        for label in (title, info):
            label.bind(size=lambda w, s: setattr(w, 'text_size', s))
            texts.add_widget(label)
        self.add_widget(texts)
        self.add_widget(Label(text='+', font_size='26sp', size_hint_x=None, width=dp(36),
                              color=theme.accent()))
        self.bind(pos=self._draw, size=self._draw, state=self._draw)

    def _draw(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*theme.accent(0.28) if self.state == 'down' else theme.color('SURFACE_HIGH', 0.75))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])


def _escape(text):
    return str(text).replace('&', '&amp;').replace('[', '&bl;').replace(']', '&br;')


def open_enemy_picker(on_pick, enemy_data=None, title='Gegner wählen', with_count=False, extra=None):
    """Öffnet die Auswahl und ruft on_pick(name, data, anzahl) für den angetippten Gegner auf.

    enemy_data: Name → Werte (Standard: alle geladenen Monster).
    with_count: zeigt eine Anzahl-Auswahl (1–8) für mehrere gleiche Gegner auf einmal.
    extra: weitere Knöpfe unten als Liste von (Text, Funktion), z. B. „Eigenen Gegner anlegen …“.
    """
    if enemy_data is None:
        from utils.data_manager import ENEMY_DATA
        enemy_data = ENEMY_DATA
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    top = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
    query = TextInput(hint_text='Suchen: Name, Typ oder „HG 3“ …', multiline=False, write_tab=False,
                      padding=(dp(12), dp(13)))
    top.add_widget(query)
    box.add_widget(top)
    filters = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
    kind = Spinner(text=ALL_TYPES, values=type_options(enemy_data))
    order = Spinner(text='Sortierung: ' + SORTS[0], values=['Sortierung: ' + s for s in SORTS])
    filters.add_widget(kind)
    filters.add_widget(order)
    count = None
    if with_count:
        count = Spinner(text='Anzahl: 1', values=[f'Anzahl: {n}' for n in range(1, 9)], size_hint_x=0.7)
        filters.add_widget(count)
    box.add_widget(filters)
    results = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
    results.bind(minimum_height=results.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(results)
    box.add_widget(scroll)
    footer = Label(text='', size_hint_y=None, height=dp(26), font_size='13sp', color=theme.color('MUTED'))
    box.add_widget(footer)
    if extra:
        buttons = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        for text, action in extra:
            button = Button(text=text)
            button.bind(on_release=lambda _b, fn=action: (popup.dismiss(), fn()))
            buttons.add_widget(button)
        box.add_widget(buttons)
    popup = create_styled_popup(title=title, content=box, size_hint=(0.92, 0.9))

    def amount():
        try:
            return max(1, min(8, int(count.text.split(':')[1]))) if count else 1
        except (ValueError, IndexError):
            return 1

    def pick(row):
        name = row.enemy_name
        popup.dismiss()
        on_pick(name, enemy_data.get(name, {}), amount())

    def refresh(*_):
        names, total = search(enemy_data, query.text, kind.text, order.text.split(': ', 1)[-1], LIMIT)
        results.clear_widgets()
        for name in names:
            row = EnemyRow(name, enemy_data.get(name, {}))
            row.bind(on_release=pick)
            results.add_widget(row)
        scroll.scroll_y = 1
        if not total:
            footer.text = 'Keine Treffer – andere Schreibweise oder Typ „Alle Typen“ versuchen.'
        elif total > len(names):
            footer.text = f'{len(names)} von {total} Treffern – Suche eingrenzen, um weitere zu sehen.'
        else:
            footer.text = f'{total} Treffer'

    pending = Clock.create_trigger(refresh, 0.18)
    query.bind(text=lambda *_: pending())
    kind.bind(text=lambda *_: refresh())
    order.bind(text=lambda *_: refresh())
    query.bind(on_text_validate=lambda *_: (pending.cancel(), refresh(),
                                            results.children and pick(results.children[-1])))
    refresh()
    popup.open()
    if platform not in ('android', 'ios'):  # auf dem Handy nicht sofort die Tastatur über die Liste legen
        Clock.schedule_once(lambda _dt: setattr(query, 'focus', True), 0.2)
    popup.enemy_query = query
    popup.enemy_results = results
    popup.enemy_kind = kind
    popup.enemy_count = count
    return popup
