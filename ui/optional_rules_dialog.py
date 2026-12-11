"""Leitung → Optionale Regeln: Die Spielleitung schaltet Varianten aus dem Spielleiterhandbuch einzeln ein.

Die Wahl gilt für dieses DM-Gerät (Einstellungen) und wird mit dem Spielstand an die Spieler gesendet."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView

from core import optional_rules
from ui.group_rest_dialog import _big_button, _wrapped
from ui.travel_dialog import switch
from utils.helpers import create_styled_popup, load_settings, save_settings

INFO = ('Diese Regeln sind Varianten für den Kampf. Eingeschaltet gelten sie sofort für alle am Tisch; '
        'Entwaffnen, Überrennen und Durchschlüpfen erscheinen dann unter „Fähigkeit einsetzen“.')


def change_rule(current, key, active):
    """Regelliste nach einem Schalter; in den Einstellungen dieses Geräts gespeichert."""
    chosen = set(optional_rules.parse(current))
    (chosen.add if active else chosen.discard)(key)
    rules = optional_rules.parse(chosen)
    settings = load_settings()
    settings['optional_rules'] = optional_rules.to_text(rules)
    save_settings(settings)
    return rules


def open_optional_rules(current, on_change):
    """on_change(Liste der eingeschalteten Regeln) nach jeder Änderung."""
    state = {'rules': optional_rules.parse(current)}
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    page = BoxLayout(orientation='vertical', spacing=dp(6), size_hint_y=None)
    page.bind(minimum_height=page.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(page)
    box.add_widget(scroll)
    popup = create_styled_popup(title='Optionale Regeln', content=box, size_hint=(0.92, 0.9))
    popup.rule_switches = {}
    page.add_widget(_wrapped(INFO, 44, color=(0.8, 0.9, 1, 1)))

    def toggle(key):
        def apply(active):
            state['rules'] = change_rule(state['rules'], key, active)
            on_change(list(state['rules']))
        return apply

    for key in optional_rules.ORDER:
        name, text = optional_rules.RULES[key]
        button = switch(name, key in state['rules'], toggle(key))
        popup.rule_switches[key] = button
        page.add_widget(button)
        page.add_widget(_wrapped(f'[size=13sp]{text}[/size]', 36, markup=True, color=(0.85, 0.87, 0.95, 1)))
    shock = '\n'.join(f'{low}–{top}: {text}' if low != top else f'{top}: {text}' for low, top, text in _shock_rows())
    page.add_widget(_wrapped(f'[size=13sp][b]Systemschock (W10)[/b]\n{shock}[/size]', 36, markup=True,
                             color=(0.85, 0.87, 0.95, 1)))
    box.add_widget(_big_button('Fertig', lambda *_: popup.dismiss()))
    popup.open()
    return popup


def _shock_rows():
    low = 1
    for top, _key, text in optional_rules.SHOCK:
        yield low, top, text[0].upper() + text[1:]
        low = top + 1
