"""Betrag eintippen statt viele Male +/- zu drücken (Treffer-/Lebenspunkte, Münzen)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput

from utils.helpers import create_styled_popup

QUICK = (1, 5, 10, 20)
TITLE_SPACE = 72  # Titel, Trennlinie und Rand des Popups
LIMIT = 10 ** 7


def parse_amount(text, limit=LIMIT):
    """Positive ganze Zahl aus dem Eingabefeld oder ValueError mit verständlicher Meldung."""
    text = str(text or '').strip()
    if not text:
        raise ValueError('Bitte einen Betrag eingeben.')
    try:
        value = int(text)
    except ValueError:
        raise ValueError('Bitte nur eine ganze Zahl eingeben.') from None
    if not 1 <= value <= limit:
        raise ValueError(f'Bitte eine Zahl von 1 bis {limit:,}'.replace(',', '.') + ' eingeben.')
    return value


def _wrapped(text, height=40, **kwargs):
    label = Label(text=text, size_hint_y=None, height=dp(height), halign='center', valign='middle', **kwargs)
    label.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(8), None)),
               texture_size=lambda w, s: setattr(w, 'height', max(dp(height), s[1] + dp(8))))
    return label


def ask_amount(title, info, actions, on_choose, quick=QUICK):
    """Popup mit Zahlenfeld, Schnellwahl und Aktionsknöpfen.

    actions: [(Beschriftung, Schlüssel), ...]. on_choose(schlüssel, betrag) führt die Aktion aus und liefert
    None (Popup schließt) oder einen Fehlertext (Popup bleibt offen und zeigt ihn)."""
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(10))
    box.add_widget(_wrapped(info, 40))
    field = TextInput(text='', hint_text='Betrag', input_filter='int', multiline=False, font_size='22sp',
                      halign='center', size_hint_y=None, height=dp(56), padding=(dp(12), dp(14)))
    box.add_widget(field)
    chips = GridLayout(cols=len(quick), spacing=dp(6), size_hint_y=None, height=dp(44))
    for value in quick:
        chip = Button(text=str(value))
        chip.bind(on_release=lambda _b, v=value: setattr(field, 'text', str(v)))
        chips.add_widget(chip)
    box.add_widget(chips)
    error = _wrapped('', 28, color=(1, .45, .35, 1))
    box.add_widget(error)
    row = GridLayout(cols=min(len(actions), 3), spacing=dp(6), size_hint_y=None)
    row.bind(minimum_height=row.setter('height'))
    row.row_default_height = dp(52)
    row.row_force_default = True
    rows = (len(actions) + 2) // 3
    popup = create_styled_popup(title=title, content=box, size_hint=(None, None), width=dp(520),
                                height=dp(420 + 58 * max(0, rows - 1)))

    def run(key):
        try:
            amount = parse_amount(field.text)
        except ValueError as exc:
            error.text = str(exc)
            return
        problem = on_choose(key, amount)
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    for text, key in actions:
        button = Button(text=text, bold=True)
        button.bind(on_release=lambda _b, k=key: run(k))
        row.add_widget(button)
    box.add_widget(row)
    cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    cancel.bind(on_release=lambda *_: popup.dismiss())
    box.add_widget(cancel)
    field.bind(on_text_validate=lambda *_: run(actions[0][1]))

    def fit(*_):
        # Popup so hoch wie der Inhalt plus Titelzeile, damit nichts in den Titel rutscht (lange Fehlertexte).
        try:
            from kivy.core.window import Window
            popup.width = min(Window.width * 0.92, dp(520))
            popup.height = min(box.minimum_height + dp(TITLE_SPACE), Window.height * 0.95)
        except Exception:
            pass
    box.bind(minimum_height=fit)
    fit()
    popup.bind(on_open=lambda *_: setattr(field, 'focus', True))
    popup.open()
    return popup
