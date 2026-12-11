"""Auswahl einer Klassenaktion in der Sitzung (Zweite Luft, Kampfrausch, Schlaghagel, Handauflegen …)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from core import class_features as cf
from utils.helpers import create_styled_popup

HINT = ('Aktion: ersetzt Angriff, Zauber oder Gegenstand. Bonusaktion: einmal pro Zug zusätzlich. '
        'Angriff: ersetzt einen Angriff (Packen, Stoßen). Göttlicher Schlag, Lähmschlag, Offene Hand, '
        'Rücksichtsloser Angriff und Inspiration wählst du beim Angreifen.')


def _wrap(label, minimum=24):
    label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
               texture_size=lambda w, s: setattr(w, 'height', max(dp(minimum), s[1])))
    return label


def blocked(entry, turn_state, my_turn=True, character=None):
    """Grund, warum die Aktion gerade nicht geht, oder ''."""
    if not my_turn:
        return 'Nicht am Zug'
    if character is not None and getattr(character, 'hit_points', 1) <= 0:
        return 'Bei 0 TP nicht möglich'
    state = turn_state or {}
    if entry['timing'] == cf.ACTION and (state.get('action_used') or state.get('attacks_left', 0) <= 0):
        return 'Aktion verbraucht'
    if entry['timing'] == cf.BONUS and state.get('bonus_used'):
        return 'Bonusaktion verbraucht'
    if entry['timing'] == cf.ATTACK and state.get('attacks_left', 0) <= 0:
        return 'Kein Angriff übrig'
    return ''


def open_feature_picker(character, turn_state, on_pick, title='Fähigkeit einsetzen', my_turn=True, rules=()):
    """on_pick(Eintrag aus core.class_features.actions) – mit 'key', 'option' und 'target'. ``rules``: von der
    Spielleitung eingeschaltete optionale Regeln (Entwaffnen, Überrennen, Durchschlüpfen)."""
    entries = cf.actions(character, rules)
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    grid = GridLayout(cols=1, spacing=dp(10), size_hint_y=None)
    grid.bind(minimum_height=grid.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(grid)
    box.add_widget(scroll)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    box.add_widget(close)
    popup = create_styled_popup(title=title, content=box, size_hint=(0.92, 0.88))
    close.bind(on_release=popup.dismiss)
    popup.feature_buttons = []

    summary = cf.summary_lines(character)
    if summary:
        grid.add_widget(_wrap(Label(text='[size=13sp]' + ' · '.join(summary) + '[/size]', markup=True,
                                    size_hint_y=None, halign='center', color=(0.8, 0.9, 1, 1))))

    def choose(entry, *_):
        popup.dismiss()
        if entry['key'] == 'wild_shape' and entry['option'] is None:  # erst das Tier wählen
            open_beast_picker(character, lambda index: on_pick(dict(entry, option=index)))
            return
        on_pick(entry)

    for entry in entries:
        card = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        card.bind(minimum_height=card.setter('height'))
        head = f"[b]{entry['name']}[/b] · {entry['timing']}"
        card.add_widget(_wrap(Label(text=head, markup=True, size_hint_y=None, halign='left')))
        text = entry['text'] + (f" ({entry['cost']})" if entry['cost'] else '')
        card.add_widget(_wrap(Label(text=f'[size=13sp]{text}[/size]', markup=True, size_hint_y=None,
                                    halign='left', color=(0.85, 0.87, 0.95, 1))))
        reason = blocked(entry, turn_state, my_turn, character)
        button = Button(text=reason or ('Ziel wählen' if entry['target'] else 'Einsetzen'),
                        size_hint_y=None, height=dp(44), disabled=bool(reason))
        button.bind(on_release=lambda _b, e=entry: choose(e))
        button.feature = (entry['key'], entry['option'])
        popup.feature_buttons.append(button)
        card.add_widget(button)
        grid.add_widget(card)
    grid.add_widget(_wrap(Label(text=f'[size=12sp]{HINT}[/size]', markup=True, size_hint_y=None,
                                halign='center', color=(0.7, 0.72, 0.8, 1))))
    popup.open()
    return popup


def beast_text(data):
    attacks = ', '.join(f"{a.get('name', '')} {a.get('to_hit', 0):+d} ({a.get('damage', '')})"
                        for a in data.get('attacks', []) if isinstance(a, dict))
    extra = [label for key, label in (('flies', 'fliegt'), ('swims', 'schwimmt')) if data.get(key)]
    return (f"HG {data.get('cr', '?')} · {data.get('hp', '?')} TP · RK {data.get('ac', '?')} · "
            f"{int(data.get('speed', 30) or 30) // 5} Felder" + (' · ' + ', '.join(extra) if extra else '')
            + (f' · {attacks}' if attacks else ''))


def open_beast_picker(character, on_pick):
    """Tiergestalt: Tier wählen. on_pick(Option) mit dem Index aus core.class_features.beasts()."""
    beasts = sorted(cf.wild_shape_beasts(character), key=lambda b: (-float(b[2].get('cr_value', 0) or 0), b[1]))
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
    grid.bind(minimum_height=grid.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(grid)
    box.add_widget(scroll)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    box.add_widget(close)
    popup = create_styled_popup(title='Tiergestalt wählen', content=box, size_hint=(0.92, 0.88))
    close.bind(on_release=popup.dismiss)
    popup.beast_buttons = []
    limit = cf.wild_shape_limit_text(cf.level_in(character, cf.DRUID))
    grid.add_widget(_wrap(Label(text=f'[size=13sp]Erlaubt: Tiere bis HG {limit}. Die TP des Tiers fangen Schaden '
                                     'zuerst ab; danach geht es in deiner Gestalt weiter.[/size]', markup=True,
                                size_hint_y=None, halign='center', color=(0.8, 0.9, 1, 1))))

    def choose(index, *_):
        popup.dismiss()
        on_pick(index)

    for index, name, data in beasts:
        button = Button(text=f'[b]{name}[/b]\n[size=12sp]{beast_text(data)}[/size]', markup=True,
                        size_hint_y=None, height=dp(64), halign='center')
        button.bind(width=lambda b, w: setattr(b, 'text_size', (w - dp(16), None)))
        button.bind(on_release=lambda _b, i=index: choose(i))
        button.beast = (index, name)
        popup.beast_buttons.append(button)
        grid.add_widget(button)
    popup.open()
    return popup
