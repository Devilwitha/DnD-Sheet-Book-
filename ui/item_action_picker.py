"""Auswahl einer Gegenstandsaktion in der Sitzung (Zauberstab, Wurfgegenstand, Heilerset, Stiefel …)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from core import items
from core.item_data import ITEMS
from utils.helpers import create_styled_popup

SHAPES = {'kugel': 'Kugel', 'kegel': 'Kegel', 'linie': 'Linie', 'wuerfel': 'Würfel', 'aura': 'Aura'}


def action_summary(action):
    """Kurzbeschreibung: „8W6 Feuer · Kugel 4 Felder · GE-Rettungswurf SG 15 · Reichweite 30“."""
    parts = []
    if action.get('damage'):
        parts.append(f"{str(action['damage']).replace('d', 'W')} {action.get('type', '')}".strip())
    if action.get('heal'):
        parts.append('Heilt ' + str(action['heal']).replace('d', 'W').replace('MOD', 'Mod.'))
    kind = action.get('kind')
    if kind == 'stabilize':
        parts.append('stabilisiert eine sterbende Figur')
    if kind in ('coat', 'poison_cloud'):
        from core.afflictions import POISONS, poison_text
        if action.get('poison') in POISONS:
            parts.append(poison_text(action['poison']))
        parts.append('auf die geführte Waffe, Aktion' if kind == 'coat' else 'Aktion, auf ein Feld neben dir')
    if kind == 'self' and isinstance(action.get('timed'), dict):
        timed = action['timed']
        if timed.get('speed_mult'):
            parts.append(f"Bewegung ×{timed['speed_mult']}")
        parts.append(f"{max(1, int(timed.get('rounds', 10)) // 10)} Minuten, Bonusaktion")
    area = action.get('area') or {}
    if area.get('shape') in SHAPES:
        parts.append(f"{SHAPES[area['shape']]} {area.get('size', 1)} Felder")
    if kind == 'save':
        parts.append(f"{str(action.get('save', 'Geschicklichkeit'))[:2].upper()}-Rettungswurf SG {action.get('dc', 10)}")
    elif kind == 'attack':
        parts.append('Angriffswurf')
    elif kind == 'auto':
        parts.append('trifft automatisch')
    if kind not in ('self', 'coat', 'poison_cloud'):
        shape = area.get('shape')
        parts.append('Richtung wählen' if shape in ('kegel', 'linie') else f"Reichweite {action.get('range', 1)}")
    if action.get('consume'):
        parts.append('wird verbraucht')
    elif action.get('cost', 1) > 1:
        parts.append(f"{action['cost']} Ladungen")
    return ' · '.join(parts)


def needs_target(action):
    return action.get('kind') not in ('self', 'coat')


def open_item_action_picker(character, on_pick, title='Gegenstand einsetzen'):
    """Listet alle einsetzbaren Gegenstandsaktionen; on_pick(eintrag) mit {'index', 'name', 'action', …}."""
    actions = items.item_actions(character)
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
    grid.bind(minimum_height=grid.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(grid)
    box.add_widget(scroll)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    box.add_widget(close)
    popup = create_styled_popup(title=title, content=box, size_hint=(0.9, 0.8))
    close.bind(on_release=popup.dismiss)
    if not actions:
        label = Label(text='Kein Gegenstand mit nutzbarer Aktion.\nZauberstäbe, Wurfgegenstände (Säure, '
                           'Alchemistenfeuer) und das Heilerset erscheinen hier; eingestimmt und mit Ladungen.',
                      size_hint_y=None, height=dp(120), halign='center')
        label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)))
        grid.add_widget(label)
    from ui.item_picker import icon_widget
    for entry in actions:
        row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(8))
        inv = character.inventory[entry['index']]
        row.add_widget(icon_widget(ITEMS.get(inv.get('item')) or {}, size=dp(44)))
        charges = f" · {entry['charges']} Ladungen" if entry.get('charges') is not None else ''
        quantity = f" ×{inv.get('quantity', 1)}" if inv.get('quantity', 1) > 1 else ''
        button = Button(text=f"[b]{entry['name']}[/b]{quantity}{charges}\n[size=12sp]{action_summary(entry['action'])}"
                             f"[/size]", markup=True, halign='left', valign='middle')
        button.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(12), None)))
        button.bind(on_release=lambda _b, e=entry: (popup.dismiss(), on_pick(e)))
        row.add_widget(button)
        grid.add_widget(row)
    popup.open()
    popup.action_grid = grid
    return popup
