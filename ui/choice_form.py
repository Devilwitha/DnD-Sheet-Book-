"""Wahlen beim Aufstieg und zum Nachholen (Unterklasse, Kampfstil, Expertise …) als Knöpfe oder Auswahllisten.

Eine Wahl ist ein Spec aus core/progression.py: {'key', 'title', 'count', 'options': [(Wert, Name, Text)],
'text', 'only_if'}. Die gewählten Werte stehen in ``values`` ({Schlüssel: Wert oder Liste}).
"""
from kivy.metrics import dp
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.togglebutton import ToggleButton

SPINNER_LIMIT = 24  # mehr Optionen: Auswahllisten statt Knöpfe (z. B. Zauber aller Klassen)
GATE_TEXT = {'pact': {'tome': 'nur mit Pakt des Buchs'}}
PROMPT = 'Bitte wählen …'


def wrap(label, minimum=24):
    """Label mit Zeilenumbruch, das so hoch wird wie sein Text."""
    label.size_hint_y = None
    label.bind(width=lambda w, v: setattr(w, 'text_size', (v, None)),
               texture_size=lambda w, s: setattr(w, 'height', max(dp(minimum), s[1] + dp(4))))
    return label


class ChoiceForm:
    def __init__(self, values=None, on_change=None, warn=None, defaults=('feat',)):
        self.values = values if values is not None else {}
        self.widgets = {}  # Schlüssel: ('toggle'|'spinner', [Widgets], Anzahl)
        self.on_change = on_change  # (Schlüssel) nach jeder Änderung
        self.warn = warn  # (Titel, Text)
        self.defaults = defaults  # Wahlen, bei denen die erste Option vorbelegt ist

    def add(self, layout, spec):
        key, count = spec['key'], spec['count']
        head = spec['title'] + (f' (wähle {count})' if count > 1 else '')
        gate = spec.get('only_if')
        if gate and GATE_TEXT.get(gate[0], {}).get(gate[1]):
            head += f' – {GATE_TEXT[gate[0]][gate[1]]}'
        layout.add_widget(wrap(Label(text=f'[b]{head}[/b]', markup=True, font_size='18sp'), 36))
        if spec.get('text'):
            layout.add_widget(wrap(Label(text=spec['text'], font_size='14sp')))
        options = spec['options']
        if len(options) > SPINNER_LIMIT:
            self._add_spinners(layout, key, count, options)
        else:
            self._add_toggles(layout, key, count, options)

    def _add_spinners(self, layout, key, count, options):
        labels = {f'{label} ({desc})' if desc else label: value for value, label, desc in options}
        spinners = []
        preset = self.values.get(key)
        preset = preset if isinstance(preset, list) else ([] if preset is None else [preset])
        by_value = {value: text for text, value in labels.items()}
        for index in range(count):
            spinner = Spinner(text=by_value.get(preset[index], PROMPT) if index < len(preset) else PROMPT,
                              values=list(labels), size_hint_y=None, height=dp(46))
            spinner.option_values = labels
            spinner.bind(text=lambda s, t, k=key: self._spinner_changed(k))
            spinners.append(spinner)
            layout.add_widget(spinner)
        self.widgets[key] = ('spinner', spinners, count)

    def _add_toggles(self, layout, key, count, options):
        buttons = []
        for value, label, desc in options:
            text = f'{label}\n[size=12sp]{desc}[/size]' if desc else label
            button = ToggleButton(text=text, markup=True, halign='center', valign='middle', size_hint_y=None,
                                  height=dp(58 if desc else 46), group=f'choice-{key}' if count == 1 else None)
            button.bind(size=lambda b, s: setattr(b, 'text_size', (s[0] - dp(12), None)))
            button.choice_value = value
            buttons.append(button)
            layout.add_widget(button)
        self.widgets[key] = ('toggle', buttons, count)
        preset = self.values.get(key)
        if preset is None and count == 1 and (len(options) == 1 or key in self.defaults):
            preset = options[0][0]
        for button in buttons:
            if button.choice_value == preset or (isinstance(preset, list) and button.choice_value in preset):
                button.state = 'down'
            button.bind(state=lambda b, s, k=key: self._toggle_changed(k, b))
        if preset is not None:
            self.values[key] = preset

    def _toggle_changed(self, key, button):
        _kind, buttons, count = self.widgets.get(key, ('toggle', [], 1))
        chosen = [b.choice_value for b in buttons if b.state == 'down']
        if count > 1 and len(chosen) > count:
            button.state = 'normal'
            if self.warn:
                self.warn('Zu viele', f'Hier kannst du höchstens {count} wählen.')
            return
        self.values[key] = (chosen[0] if chosen else None) if count == 1 else chosen
        if self.on_change:
            self.on_change(key)

    def _spinner_changed(self, key):
        _kind, spinners, _count = self.widgets[key]
        values = [s.option_values[s.text] for s in spinners if s.text in s.option_values]
        self.values[key] = (values[0] if values else None) if len(spinners) == 1 else values
        if self.on_change:
            self.on_change(key)

    def missing(self, specs, gate_value, skip=('feat',)):
        """Titel der ersten Wahl, die noch nicht vollständig ist, oder ''.

        ``gate_value(Schlüssel)`` liefert den Wert, auf den sich ``only_if`` bezieht."""
        for spec in specs:
            if spec['key'] in skip or spec['count'] <= 0 or not spec['options']:
                continue
            gate = spec.get('only_if')
            if gate and gate_value(gate[0]) != gate[1]:
                continue
            value = self.values.get(spec['key'])
            have = len(value) if isinstance(value, list) else (1 if value not in (None, '') else 0)
            if have != spec['count']:
                return spec['title']
        return ''

    def chosen(self):
        """Nur die gesetzten Werte (für Character.level_up und apply_pending_choices)."""
        return {k: v for k, v in self.values.items() if v not in (None, [])}
