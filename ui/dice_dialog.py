"""Freier Würfeldialog für Charakterbogen und Spielleitung (Regeln in core/rules.py)."""
from functools import partial

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton

from core import rules
from utils.helpers import apply_styles_to_widget, create_styled_popup


def parse_roll(count_text, bonus_text):
    """(Anzahl, Bonus) aus den Eingabefeldern oder ValueError."""
    try:
        count = int(count_text or 1)
        bonus = int(bonus_text or 0)
    except ValueError:
        raise ValueError('Anzahl 1 bis 100, Bonus -1000 bis 1000.') from None
    if not 1 <= count <= 100 or abs(bonus) > 1000:
        raise ValueError('Anzahl 1 bis 100, Bonus -1000 bis 1000.')
    return count, bonus


def open_dice_roller(history, get_mode, set_mode, on_roll=None, title='Würfeln', share_label=None,
                     shared_note='(geteilt)'):
    """Würfelart, Anzahl, Bonus, Vorteil/Nachteil und Verlauf.

    history: deque der letzten Würfe (neueste zuerst). on_roll(ergebnis, geteilt) nach jedem Wurf;
    share_label zeigt einen Schalter (z. B. „Den Spielern zeigen“), dessen Stand als geteilt übergeben wird;
    shared_note steht dann unter dem Ergebnis."""
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    selected = {'sides': 20}
    dice_buttons, mode_buttons = {}, {}

    def refresh():
        for sides, btn in dice_buttons.items():
            btn.text = f'[b][u]W{sides}[/u][/b]' if sides == selected['sides'] else f'W{sides}'
        for mode, btn in mode_buttons.items():
            label = rules.MODE_LABELS[mode]
            btn.text = f'[b][u]{label}[/u][/b]' if mode == get_mode() else label

    def choose_die(sides, *_):
        selected['sides'] = sides
        refresh()

    def choose_mode(mode, *_):
        set_mode(mode)
        refresh()

    dice_grid = GridLayout(cols=4, size_hint_y=None, height=dp(96), spacing=dp(4))
    for sides in rules.DICE_SIDES:
        btn = Button(markup=True)
        btn.bind(on_press=partial(choose_die, sides))
        dice_buttons[sides] = btn
        dice_grid.add_widget(btn)
    content.add_widget(dice_grid)

    numbers = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
    count_input = TextInput(text='1', input_filter='int', multiline=False, padding=(dp(10), dp(12)))
    bonus_input = TextInput(text='0', input_filter='int', multiline=False, padding=(dp(10), dp(12)))
    numbers.add_widget(Label(text='Anzahl'))
    numbers.add_widget(count_input)
    numbers.add_widget(Label(text='Bonus'))
    numbers.add_widget(bonus_input)
    content.add_widget(numbers)

    modes = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
    for mode in (rules.NORMAL, rules.ADVANTAGE, rules.DISADVANTAGE):
        btn = Button(markup=True)
        btn.bind(on_press=partial(choose_mode, mode))
        mode_buttons[mode] = btn
        modes.add_widget(btn)
    content.add_widget(modes)

    share = None
    if share_label:
        share = ToggleButton(text=share_label, size_hint_y=None, height=dp(44))
        content.add_widget(share)

    result_label = Label(text='Vorteil/Nachteil gilt für einen einzelnen W20.', size_hint_y=None,
                         height=dp(64), halign='center', valign='middle')
    result_label.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)))
    content.add_widget(result_label)

    roll_btn = Button(text='Würfeln', size_hint_y=None, height=dp(48))
    content.add_widget(roll_btn)

    history_label = Label(text='', size_hint_y=None, halign='left', valign='top')
    history_label.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
                       texture_size=lambda inst, ts: setattr(inst, 'height', ts[1]))
    scroll = ScrollView()
    scroll.add_widget(history_label)
    content.add_widget(Label(text='Letzte Würfe', size_hint_y=None, height=dp(26)))
    content.add_widget(scroll)

    def show_history():
        history_label.text = '\n'.join(history) or '–'

    def do_roll(*_):
        try:
            count, bonus = parse_roll(count_input.text, bonus_input.text)
        except ValueError as exc:
            result_label.text = str(exc)
            return
        result = rules.roll_dice(count, selected['sides'], bonus, get_mode())
        shared = bool(share is not None and share.state == 'down')
        result_label.text = result['text'] + ('\n' + shared_note if shared else '')
        history.appendleft(f"{result['label']}: {result['total']}")
        show_history()
        if on_roll is not None:
            try:
                on_roll(result, shared)
            except Exception:
                pass

    roll_btn.bind(on_press=do_roll)
    refresh()
    show_history()
    apply_styles_to_widget(content)
    popup = create_styled_popup(title=title, content=content, size_hint=(0.9, 0.95))
    popup.open()
    return popup
