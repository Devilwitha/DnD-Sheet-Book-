"""Auswahl eines Kampfzaubers in der Sitzung: Zauber und Grad wählen, dann das Ziel auf der Karte antippen."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from core import spells
from utils.helpers import create_styled_popup

HINT = ('Hier stehen deine Zauber mit Wirkung auf der Karte. Andere Zauber wirkst du im Charakterbogen; '
        'ihre Wirkung beschreibt die Spielleitung.')


def level_text(level):
    return 'Zaubertrick' if level == 0 else f'Grad {level}'


def _wrap(label):
    label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
               texture_size=lambda w, s: setattr(w, 'height', max(dp(24), s[1])))
    return label


def open_spell_picker(character, on_pick, title='Zauber wirken'):
    """on_pick({'name': Zauber, 'level': Zauberplatz-Grad (0 bei Zaubertricks)})."""
    entries = spells.castable(character)
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    grid = GridLayout(cols=1, spacing=dp(10), size_hint_y=None)
    grid.bind(minimum_height=grid.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(grid)
    box.add_widget(scroll)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    box.add_widget(close)
    popup = create_styled_popup(title=title, content=box, size_hint=(0.92, 0.85))
    close.bind(on_release=popup.dismiss)
    popup.spell_buttons = []

    def choose(name, level, *_):
        popup.dismiss()
        on_pick({'name': name, 'level': level})

    if not entries:
        grid.add_widget(_wrap(Label(text='Keine Kampfzauber bekannt.\n' + HINT, size_hint_y=None, halign='center')))
    for entry in entries:
        card = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        card.bind(minimum_height=card.setter('height'))
        head = _wrap(Label(text=f"[b]{entry['name']}[/b] · {level_text(entry['level'])}", markup=True,
                           size_hint_y=None, halign='left'))
        card.add_widget(head)
        info = _wrap(Label(text=f"[size=13sp]{spells.summary(character, entry['name'])}[/size]", markup=True,
                           size_hint_y=None, halign='left', color=(0.85, 0.87, 0.95, 1)))
        card.add_widget(info)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        if entry['level'] == 0:
            options = [(0, 'Wirken')]
        else:
            slots = getattr(character, 'current_spell_slots', None) or {}
            options = [(lvl, f"Grad {lvl} ({slots.get(str(lvl), 0)} frei)") for lvl in entry['slots']]
        if not options:
            row.add_widget(Label(text='Keine Zauberplätze frei', color=(0.75, 0.6, 0.6, 1)))
        for lvl, text in options[:4]:
            button = Button(text=text)
            button.bind(on_release=lambda _b, n=entry['name'], l=lvl: choose(n, l))
            button.spell = (entry['name'], lvl)
            popup.spell_buttons.append(button)
            row.add_widget(button)
        card.add_widget(row)
        grid.add_widget(card)
    if entries:
        grid.add_widget(_wrap(Label(text=f'[size=12sp]{HINT}[/size]', markup=True, size_hint_y=None,
                                    halign='center', color=(0.7, 0.72, 0.8, 1))))
    popup.open()
    return popup
