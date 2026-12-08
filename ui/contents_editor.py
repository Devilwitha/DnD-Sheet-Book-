"""Inhalt von Truhen, Regalen, Schränken und Beutehaufen bearbeiten (Karteneditor und Spielleitung).

Der Inhalt liegt als furniture['contents'] = {'items': [...], 'coins': {...}} auf dem Kartenfeld und ist nur
für die Spielleitung sichtbar; Spieler finden ihn beim Interagieren (core.game_abilities.take_loot).
"""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import loot
from core.item_data import ITEMS
from ui import theme
from utils.helpers import create_styled_popup
from utils.map_templates import item_key, item_label

LEVELS = [f'Stufe {n}' for n in (1, 3, 5, 8, 11, 15, 20)]


def open_contents_editor(furniture, on_change=None, level=1):
    """Popup für den Inhalt eines Möbelstücks; on_change() nach jeder Änderung (Speichern, Neuzeichnen)."""
    kind = item_key(furniture.get('type'))
    furniture['contents'] = loot.normalize_contents(furniture.get('contents'))
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    summary = Label(text='', size_hint_y=None, height=dp(30), color=theme.color('MUTED'), font_size='13sp')
    box.add_widget(summary)
    rows = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
    rows.bind(minimum_height=rows.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(rows)
    box.add_widget(scroll)

    # Ausgeschriebene Münznamen brauchen Platz: drei Münzen je Zeile.
    coins_row = GridLayout(cols=6, size_hint_y=None, row_default_height=dp(44), row_force_default=True,
                           spacing=dp(4))
    coins_row.bind(minimum_height=coins_row.setter('height'),
                   width=lambda w, v: setattr(w, 'cols', 6 if v >= dp(560) else 4))
    coin_inputs = {}
    for coin in loot.CURRENCIES:
        coin_label = Label(text=loot.COIN_LABELS[coin], size_hint_x=None, width=dp(72), halign='right', valign='middle')
        coin_label.bind(size=lambda w, s: setattr(w, 'text_size', s))
        coins_row.add_widget(coin_label)
        field = TextInput(text='', multiline=False, input_filter='int', write_tab=False, padding=(dp(10), dp(12)))
        coin_inputs[coin] = field
        coins_row.add_widget(field)
    box.add_widget(coins_row)

    actions = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
    level_spin = Spinner(text=f'Stufe {level}' if f'Stufe {level}' in LEVELS else LEVELS[0], values=LEVELS,
                         size_hint_x=0.7)
    add = Button(text='Gegenstand …')
    rnd = Button(text='Zufällige Beute')
    clear = Button(text='Leeren')
    for widget in (add, level_spin, rnd, clear):
        actions.add_widget(widget)
    box.add_widget(actions)
    done = Button(text='Fertig', size_hint_y=None, height=dp(48))
    box.add_widget(done)
    popup = create_styled_popup(title=f'Inhalt: {item_label(kind)}', content=box, size_hint=(0.92, 0.88))

    def changed():
        if on_change:
            on_change()

    def store_coins(*_):
        coins = {}
        for coin, field in coin_inputs.items():
            try:
                value = int(field.text or 0)
            except ValueError:
                value = 0
            if 0 < value <= 10 ** 7:
                coins[coin] = value
        if coins != furniture['contents'].get('coins'):
            furniture['contents']['coins'] = coins
            refresh(rebuild_coins=False)
            changed()

    def remove(index):
        entries = furniture['contents']['items']
        if 0 <= index < len(entries):
            entries.pop(index)
            refresh()
            changed()

    def refresh(rebuild_coins=True):
        contents = furniture['contents']
        rows.clear_widgets()
        from ui.item_picker import icon_widget
        for index, entry in enumerate(contents['items']):
            line = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
            line.add_widget(icon_widget(ITEMS.get(entry.get('item')) or {}, size=dp(40)))
            text = entry['name'] + (f" ×{entry['quantity']}" if entry.get('quantity', 1) > 1 else '')
            label = Label(text=text, halign='left', valign='middle')
            label.bind(size=lambda w, s: setattr(w, 'text_size', s))
            line.add_widget(label)
            button = Button(text='Entfernen', size_hint_x=None, width=dp(110))
            button.bind(on_release=lambda _b, i=index: remove(i))
            line.add_widget(button)
            rows.add_widget(line)
        if not contents['items']:
            rows.add_widget(Label(text='Noch keine Gegenstände.', size_hint_y=None, height=dp(40),
                                  color=theme.color('MUTED')))
        if rebuild_coins:
            for coin, field in coin_inputs.items():
                value = contents.get('coins', {}).get(coin, 0)
                field.text = str(value) if value else ''
        summary.text = ('Leer – Spieler finden hier nichts.' if loot.is_empty(contents)
                        else f'Inhalt: {loot.describe(contents)}')

    def add_item():
        from ui.item_picker import open_item_picker

        def picked(entry):
            furniture['contents'] = loot.merge(furniture['contents'], {'items': [entry], 'coins': {}})
            refresh()
            changed()
        open_item_picker(picked, title=f'In {item_label(kind)} legen')

    def randomize():
        lvl = int(level_spin.text.split()[-1])
        furniture['contents'] = loot.merge(furniture['contents'], loot.container_loot(kind, lvl))
        refresh()
        changed()

    def clear_all():
        furniture['contents'] = loot.empty()
        refresh()
        changed()

    for field in coin_inputs.values():
        field.bind(on_text_validate=store_coins, focus=lambda w, f: None if f else store_coins())
    add.bind(on_release=lambda *_: add_item())
    rnd.bind(on_release=lambda *_: randomize())
    clear.bind(on_release=lambda *_: clear_all())
    done.bind(on_release=lambda *_: (store_coins(), popup.dismiss()))
    refresh()
    popup.open()
    popup.contents_rows = rows
    popup.coin_inputs = coin_inputs
    return popup
