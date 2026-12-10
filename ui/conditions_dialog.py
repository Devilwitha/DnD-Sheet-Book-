"""Zustände einer Figur setzen (Spielleitung) oder nachlesen (Spieler)."""
from kivy.metrics import dp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton

from core import conditions
from utils.helpers import create_styled_popup

# (Beschriftung, Runden); 10 Runden = 1 Minute
DURATIONS = (('Bis entfernt', 0), ('1 Runde', 1), ('2 Runden', 2), ('3 Runden', 3), ('1 Minute', 10))


def summary(figure):
    """Text für Knöpfe: 'Zustände: Vergiftet (3 Runden), Liegend' oder 'Keine Zustände'."""
    labels = conditions.labels(figure)
    return 'Zustände: ' + ', '.join(labels) if labels else 'Keine Zustände'


def _rule_label(text, height=36):
    obj = Label(text=text, font_size='13sp', size_hint_y=None, height=dp(height), halign='left', valign='middle')
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(6), None)),
             texture_size=lambda w, s: setattr(w, 'height', max(dp(height), s[1] + dp(8))))
    return obj


def _row(left, right):
    """Knopf links, umbrechender Text rechts; die Zeile ist so hoch wie der Text."""
    row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
    left.size_hint = (None, None)
    left.width, left.height = dp(132), dp(44)
    holder = AnchorLayout(anchor_x='center', anchor_y='center', size_hint_x=None, width=dp(132))
    holder.add_widget(left)
    row.add_widget(holder)
    text_holder = AnchorLayout(anchor_x='left', anchor_y='center')  # Text mittig neben dem Knopf
    text_holder.add_widget(right)
    row.add_widget(text_holder)
    right.bind(height=lambda w, h: setattr(row, 'height', max(dp(48), h)))
    return row


def open_afflict_chooser(kind, on_pick):
    """Auswahl für die Spielleitung: ein Gift, eine Krankheit oder eine Art von Wahnsinn. on_pick(Schlüssel)
    liefert einen Fehlertext (Auswahl bleibt offen) oder None."""
    from core import afflictions
    from ui.session_archive_dialog import column
    if kind == 'poison':
        title = 'Gift verabreichen'
        options = [(name, f'{name}\n{afflictions.poison_text(name)}') for name in afflictions.POISONS]
    elif kind == 'disease':
        title = 'Mit Krankheit anstecken'
        options = [(key, f"{info['name']} (Konstitution SG {info['dc']})\n{info['text']}")
                   for key, info in afflictions.DISEASES.items()]
    else:
        title = 'Wahnsinn auslösen'
        options = [(afflictions.SHORT, 'Kurzzeitig\n1W10 Minuten, Wirkung aus der W100-Tabelle'),
                   (afflictions.LONG, 'Langzeitig\n1W10 × 10 Stunden, Wirkung aus der W100-Tabelle'),
                   (afflictions.INDEFINITE, 'Unbefristet\nbis zur Heilung: ein neuer Makel aus der W100-Tabelle')]
    page = column()
    error = _rule_label('', 24)
    error.color = (1, .45, .35, 1)
    popup = None

    def pick(key):
        problem = on_pick(key)
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    for key, text in options:
        button = Button(text=text, size_hint_y=None, height=dp(64), halign='left', valign='middle', font_size='13sp')
        button.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(16), None)),
                    texture_size=lambda w, s: setattr(w, 'height', max(dp(64), s[1] + dp(16))))
        button.bind(on_release=lambda _b, k=key: pick(k))
        page.add_widget(button)
    page.add_widget(error)
    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    content.add_widget(cancel)
    popup = create_styled_popup(title=title, content=content, size_hint=(0.92, 0.9))
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    popup.choices = page  # für Rundgänge
    return popup


def open_conditions_editor(figure, on_apply, title=None, on_afflict=None):
    """Auswahlfenster. on_apply(neue Liste) liefert einen Fehlertext (Fenster bleibt offen) oder None.
    on_afflict(Art, Schlüssel): Spielleitung verabreicht ein Gift, steckt an oder löst Wahnsinn aus; liefert einen
    Fehlertext oder None (dann schließt das Fenster)."""
    from ui.session_archive_dialog import column, heading
    page = column()
    stored = {e['key']: e for e in conditions.entries(figure)}
    active = set(stored)
    toggles = {}
    popup = None
    if on_afflict is not None:
        page.add_widget(heading('Gift, Krankheit, Wahnsinn'))
        page.add_widget(_rule_label('Die App würfelt den Rettungswurf und setzt die Wirkung nach den Grundregeln.'))
        line = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))

        def chooser(kind):
            def picked(key):
                problem = on_afflict(kind, key)
                if not problem and popup is not None:
                    popup.dismiss()
                return problem
            open_afflict_chooser(kind, picked)

        for kind, text in (('poison', 'Gift …'), ('disease', 'Krankheit …'), ('madness', 'Wahnsinn …')):
            button = Button(text=text, bold=True)
            button.bind(on_release=lambda _b, k=kind: chooser(k))
            line.add_widget(button)
        page.add_widget(line)
    page.add_widget(heading('Zustände'))
    for key, (name, rule) in conditions.CONDITIONS.items():
        if key in conditions.AFFLICTIONS and key not in active:
            continue  # Gift, Krankheit und Wahnsinn setzt die Regel; hier lassen sie sich nur beenden
        label = conditions.entry_label(stored[key]) if key in stored else name
        toggle = ToggleButton(text=label, state='down' if key in active else 'normal', bold=True,
                              halign='center', valign='middle', font_size='13sp' if len(label) > 14 else '15sp')
        toggle.bind(size=lambda w, v: setattr(w, 'text_size', (v[0] - dp(6), None)))
        toggles[key] = toggle
        page.add_widget(_row(toggle, _rule_label(conditions.entry_rule(stored[key]) if key in stored else rule)))

    page.add_widget(heading(conditions.EXHAUSTION_NAME))
    level = {'value': conditions.exhaustion(figure)}
    level_text = _rule_label('')

    def show_level():
        value = level['value']
        level_text.text = 'Keine Erschöpfung' if not value else \
            f'Stufe {value}: ' + '; '.join(conditions.EXHAUSTION_LEVELS[n] for n in range(1, value + 1))

    def step(delta):
        level['value'] = max(0, min(6, level['value'] + delta))
        show_level()

    line = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
    minus = Button(text='−', font_size='22sp', size_hint_x=None, width=dp(56))
    plus = Button(text='+', font_size='22sp', size_hint_x=None, width=dp(56))
    minus.bind(on_release=lambda *_: step(-1))
    plus.bind(on_release=lambda *_: step(1))
    line.add_widget(minus)
    line.add_widget(level_text)
    line.add_widget(plus)
    level_text.bind(height=lambda w, h: setattr(line, 'height', max(dp(48), h)))
    page.add_widget(line)
    show_level()

    page.add_widget(heading('Dauer neu gesetzter Zustände'))
    page.add_widget(_rule_label('Zustände mit Dauer enden von selbst am Ende des Zugs der Figur.'))
    chips = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
    group = f'condition-duration-{id(page)}'
    duration = {'rounds': 0}
    for text, rounds in DURATIONS:
        chip = ToggleButton(text=text, group=group, allow_no_selection=False, font_size='13sp',
                            state='down' if rounds == 0 else 'normal')
        chip.bind(on_release=lambda _c, r=rounds: duration.update(rounds=r))
        chip.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(6), None)))
        chip.halign = 'center'
        chips.add_widget(chip)
    page.add_widget(chips)
    error = _rule_label('', 24)
    error.color = (1, .45, .35, 1)
    page.add_widget(error)

    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    buttons = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(6))
    apply_button = Button(text='Übernehmen', bold=True)
    cancel = Button(text='Abbrechen')
    buttons.add_widget(apply_button)
    buttons.add_widget(cancel)
    content.add_widget(buttons)
    popup = create_styled_popup(title=title or f'Zustände: {figure.name}', content=content, size_hint=(0.94, 0.94))

    def apply(*_):
        selected = {key for key, toggle in toggles.items() if toggle.state == 'down'}
        entries = conditions.apply_selection(conditions.entries(figure), selected, duration['rounds'], level['value'])
        problem = on_apply(entries)
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    apply_button.bind(on_release=apply)
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    popup.toggles = toggles  # für Tests und Rundgänge
    return popup


def show_conditions_info(figure):
    """Nur lesen: welche Zustände wirken und was sie bedeuten."""
    from ui.session_archive_dialog import column, heading
    page = column()
    shown = [e for e in conditions.entries(figure) if e['key'] != conditions.EXHAUSTION]
    if conditions.has(figure, 'unconscious') and not any(e['key'] == 'unconscious' for e in shown):
        shown.append({'key': 'unconscious', 'rounds': 0})  # Held bei 0 TP
    keys = [e['key'] for e in shown]
    for entry in shown:
        page.add_widget(heading(conditions.entry_label(entry)))
        page.add_widget(_rule_label(conditions.entry_rule(entry)))
    level = conditions.exhaustion(figure)
    if level:
        page.add_widget(heading(f'{conditions.EXHAUSTION_NAME} {level}'))
        page.add_widget(_rule_label('; '.join(conditions.EXHAUSTION_LEVELS[n] for n in range(1, level + 1))))
    if not keys and not level:
        page.add_widget(_rule_label('Keine Zustände. Die Spielleitung setzt sie, z. B. Vergiftet oder Liegend.'))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    close = Button(text='Schließen', size_hint_y=None, height=dp(48))
    content.add_widget(close)
    popup = create_styled_popup(title=f'Zustände: {figure.name}', content=content, size_hint=(0.9, 0.7))
    close.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    return popup
