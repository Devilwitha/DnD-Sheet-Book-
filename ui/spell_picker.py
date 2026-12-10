"""Auswahl eines Zaubers in der Sitzung: Zauber und Grad wählen, dann das Ziel auf der Karte antippen."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import escape_markup

from core import spells
from utils.helpers import create_styled_popup

HINT = ('Zauber ohne Kartenwirkung (z. B. Federfall, Identifizieren) kosten Zauberplatz und Aktion und beginnen '
        'die Konzentration; was sie bewirken, beschreibt die Spielleitung. Rituale brauchen keinen Zauberplatz, '
        'dauern aber 10 Minuten länger (nur außerhalb des Kampfs).')
REACTION_HINT = 'Außerhalb deines Zugs: nur Reaktionszauber wie Gegenzauber oder Federfall.'


def level_text(level):
    return 'Zaubertrick' if level == 0 else f'Grad {level}'


def _wrap(label):
    label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
               texture_size=lambda w, s: setattr(w, 'height', max(dp(24), s[1])))
    return label


def _wrap_button(button):
    """Lange Beschriftung umbrechen (Fluch: „Zögern: Weisheitsrettungswurf …“)."""
    button.halign, button.valign = 'center', 'middle'
    button.bind(width=lambda b, w: setattr(b, 'text_size', (max(dp(40), w - dp(16)), None)),
                texture_size=lambda b, s: setattr(b, 'height', max(dp(48), s[1] + dp(16))))
    return button


def metamagic_options(character):
    """[(Schlüssel, Beschriftung)] der bekannten Metamagie, wenn noch Zauberpunkte da sind."""
    from core import class_features as cf
    from core.subclasses import METAMAGIC
    known = [k for k in (cf.choice(character, 'metamagic', []) or []) if k in METAMAGIC]
    if not known or cf.resource_left(character, 'sorcery') <= 0:
        return []
    return [(k, f"{METAMAGIC[k][0]} ({METAMAGIC[k][1] or 'Grad'})") for k in known]


def _metamagic_row(character, popup):
    """Knöpfe „Keine“ und je eine Metamagie; die Wahl steht in ``popup.metamagic``."""
    from core import class_features as cf
    options = metamagic_options(character)
    popup.metamagic = None
    popup.metamagic_buttons = []
    if not options:
        return None
    box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
    box.bind(minimum_height=box.setter('height'))
    box.add_widget(_wrap(Label(text=f"[b]Metamagie[/b] · {cf.resource_left(character, 'sorcery')} Zauberpunkte",
                               markup=True, size_hint_y=None, halign='left')))
    grid = GridLayout(cols=2, spacing=dp(4), size_hint_y=None, row_default_height=dp(44), row_force_default=True)
    grid.bind(minimum_height=grid.setter('height'))
    for key, text in [(None, 'Keine')] + options:
        button = ToggleButton(text=text, group='metamagic', state='down' if key is None else 'normal',
                              allow_no_selection=False)
        button.metamagic = key
        button.bind(on_release=lambda b: setattr(popup, 'metamagic', b.metamagic if b.state == 'down' else None))
        popup.metamagic_buttons.append(button)
        grid.add_widget(button)
    box.add_widget(grid)
    return box


def open_option_picker(name, variants, done):
    """Variante eines Zaubers wählen (Schutz vor Energie: Schadensart, Feuerschild: warm oder kalt).
    done(Schlüssel) nach der Wahl; Abbrechen wirkt nichts."""
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(4))
    box.add_widget(_wrap(Label(text=f'[b]{name}[/b]: Was soll der Zauber bewirken?', markup=True, size_hint_y=None,
                               halign='center')))
    popup = create_styled_popup(title=f'{name}: Auswahl', content=box, size_hint=(0.85, 0.7))
    popup.option_buttons = []

    def pick(key, *_):
        popup.dismiss()
        done(key)

    grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)  # Fluch: viele Varianten, daher scrollbar
    grid.bind(minimum_height=grid.setter('height'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(grid)
    for key, label in variants:
        button = Button(text=label, size_hint_y=None, height=dp(48))
        button.option = key
        button.bind(on_release=lambda _b, k=key: pick(k))
        _wrap_button(button)
        popup.option_buttons.append(button)
        grid.add_widget(button)
    box.add_widget(scroll)
    close = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    close.bind(on_release=popup.dismiss)
    box.add_widget(close)
    popup.open()
    return popup


def open_spell_picker(character, on_pick, title='Zauber wirken', reactions_only=False):
    """on_pick({'name': Zauber, 'level': Zauberplatz-Grad (0 bei Zaubertricks), 'metamagic': Schlüssel oder None,
    bei Zaubern mit Varianten 'option': gewählter Schlüssel, als Ritual 'ritual': True}).
    ``reactions_only``: außerhalb des eigenen Zugs nur Reaktionszauber."""
    entries = spells.castable(character, reactions_only=reactions_only)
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

    def choose(name, level, ritual=False):
        popup.dismiss()
        pick = {'name': name, 'level': level, 'metamagic': getattr(popup, 'metamagic', None)}
        if ritual:
            pick.update(ritual=True, metamagic=None)
        variants = spells.options(name)
        if variants:  # erst die Variante wählen (Schutz vor Energie, Feuerschild)
            popup.option_popup = open_option_picker(name, variants, lambda key: on_pick(dict(pick, option=key)))
        else:
            on_pick(pick)

    meta = _metamagic_row(character, popup) if entries else None
    if meta is not None:
        grid.add_widget(meta)

    if not entries:
        grid.add_widget(_wrap(Label(text=REACTION_HINT if reactions_only else 'Keine Zauber bekannt.',
                                    size_hint_y=None, halign='center')))
    for entry in entries:
        card = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        card.bind(minimum_height=card.setter('height'))
        head = _wrap(Label(text=f"[b]{entry['name']}[/b] · {level_text(entry['level'])}", markup=True,
                           size_hint_y=None, halign='left'))
        card.add_widget(head)
        info = _wrap(Label(text=f"[size=13sp]{escape_markup(spells.summary(character, entry['name']))}[/size]",
                           markup=True,
                           size_hint_y=None, halign='left', color=(0.85, 0.87, 0.95, 1)))
        card.add_widget(info)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        if entry['level'] == 0:
            options = [(0, 'Wirken')]
        else:
            slots = getattr(character, 'current_spell_slots', None) or {}
            options = [(lvl, f"Grad {lvl} ({slots.get(str(lvl), 0)} frei)") for lvl in entry['slots']]
        if not options and not entry.get('ritual'):
            row.add_widget(Label(text='Keine Zauberplätze frei', color=(0.75, 0.6, 0.6, 1)))
        for lvl, text in options[:3 if entry.get('ritual') else 4]:
            button = Button(text=text)
            button.bind(on_release=lambda _b, n=entry['name'], l=lvl: choose(n, l))
            button.spell = (entry['name'], lvl)
            popup.spell_buttons.append(button)
            row.add_widget(button)
        if entry.get('ritual'):  # ohne Zauberplatz, 10 Minuten länger
            button = Button(text='Ritual')
            button.bind(on_release=lambda _b, n=entry['name'], l=entry['level']: choose(n, l, True))
            button.spell = (entry['name'], 'ritual')
            popup.spell_buttons.append(button)
            row.add_widget(button)
        card.add_widget(row)
        grid.add_widget(card)
    if entries:
        grid.add_widget(_wrap(Label(text=f'[size=12sp]{REACTION_HINT if reactions_only else HINT}[/size]',
                                    markup=True, size_hint_y=None,
                                    halign='center', color=(0.7, 0.72, 0.8, 1))))
    popup.open()
    return popup
