"""Reise: der DM schickt die Gruppe über Land (Tempo, Gewaltmarsch, Nahrung, Wasser, Futtersuche)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.togglebutton import ToggleButton

from core import conditions, environment, travel, wandering
from ui.group_rest_dialog import _big_button, _wrapped
from utils.helpers import create_styled_popup

TRAVEL_INFO = ('Die Gruppe reist gemeinsam. Wer länger als 8 Stunden am Tag reist, riskiert Erschöpfung '
               '(Gewaltmarsch). Jeder braucht täglich eine Ration und genug Wasser; wer höchstens 16 Stunden '
               'reist, macht nachts eine lange Rast. Abseits der Straßen kann sich die Gruppe verirren; '
               'Begegnungen und Gegnervorschläge siehst nur du.')
PACE_LABELS = {'schnell': 'Schnell', 'normal': 'Normal', 'langsam': 'Langsam'}
LAND_LABELS = {'reichlich': 'Reichlich (SG 10)', 'karg': 'Karg (SG 15)', 'öde': 'Öde (SG 20)'}
FOOD_LABELS = {'rationen': 'Rationen essen', 'jagen': 'Jagen und sammeln', 'keins': 'Nichts essen'}
WATER_LABELS = {'genug': 'Genug Wasser', 'halb': 'Halbe Menge', 'keins': 'Kein Wasser'}


def chips(options, current, on_pick, cols=3):
    """Auswahlknöpfe in Zeilen zu cols Stück. options: [(Wert, Text)]."""
    grid = GridLayout(cols=cols, size_hint_y=None, spacing=dp(4), row_default_height=dp(46), row_force_default=True)
    grid.bind(minimum_height=grid.setter('height'))
    group = f'chips-{id(grid)}'
    for value, text in options:
        chip = ToggleButton(text=text, group=group, allow_no_selection=False, font_size='13sp',
                            state='down' if value == current else 'normal', halign='center', valign='middle')
        chip.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(6), None)))
        chip.bind(on_release=lambda _c, v=value: on_pick(v))
        grid.add_widget(chip)
    return grid


def switch(text, active, on_change):
    """Ein Schalter als Knopf: gedrückt = an."""
    obj = ToggleButton(text=text, state='down' if active else 'normal', size_hint_y=None, height=dp(46),
                       font_size='14sp', halign='center', valign='middle')
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(12), None)))
    obj.bind(state=lambda w, s: on_change(s == 'down'))
    return obj


def stepper(low, high, value, show, on_change, steps=(1,)):
    """− Wert + mit optional größeren Schritten (z. B. ±5). show(wert) liefert den Text."""
    line = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(4))
    shown = Label(text=show(value))
    state = {'value': value}

    def step(delta):
        state['value'] = max(low, min(high, state['value'] + delta))
        shown.text = show(state['value'])
        on_change(state['value'])

    for delta in sorted((-s for s in steps)):
        button = Button(text=f'−{-delta}' if -delta > 1 else '−', font_size='20sp', size_hint_x=None, width=dp(52))
        button.bind(on_release=lambda *_, d=delta: step(d))
        line.add_widget(button)
    line.add_widget(shown)
    for delta in sorted(steps):
        button = Button(text=f'+{delta}' if delta > 1 else '+', font_size='20sp', size_hint_x=None, width=dp(52))
        button.bind(on_release=lambda *_, d=delta: step(d))
        line.add_widget(button)
    return line


def hero_line(hero):
    text = f'{hero.name}: {travel.rations(hero)} Rationen'
    level = conditions.exhaustion(hero)
    if level:
        text += f' · Erschöpfung {level}'
    fasting = int(getattr(hero, 'fasting_days', 0) or 0)
    if fasting:
        text += f" · {fasting} {'Tag' if fasting == 1 else 'Tage'} ohne Essen"
    return text


def preview(opts):
    """Kurze Vorschau: Strecke und Warnungen zu den gewählten Einstellungen."""
    km = travel.day_distance(opts['pace'], opts['hours'], opts['difficult'], opts['gallop'])
    text = f"{travel.km_text(km)} am Tag · {travel.km_text(km * opts['days'])} insgesamt"
    notes = []
    if travel.PACE_NOTES[opts['pace']]:
        notes.append(travel.PACE_NOTES[opts['pace']])
    if opts['hours'] > travel.MARCH_HOURS:
        notes.append(f"Gewaltmarsch: Konstitutionswürfe ab Stunde {travel.MARCH_HOURS + 1} "
                     f"(SG bis {10 + opts['hours'] - travel.MARCH_HOURS})")
    if opts['hours'] > travel.REST_HOURS or not opts['rest']:
        notes.append('keine lange Rast in der Nacht')
    if opts['food'] == 'jagen' and not travel.can_forage(opts['pace']):
        notes.append('beim schnellen Tempo keine Futtersuche')
    tally = environment.march_hours(opts['hours'], opts['altitude'])
    if opts['altitude'] == 'hoch' and tally > travel.MARCH_HOURS:
        notes.append(f'große Höhe: die Stunden zählen doppelt ({tally} für den Gewaltmarsch)')
    if opts['climate'] == 'kalt':
        notes.append('warm gekleidet: keine Gefahr durch Kälte' if opts['warm'] else
                     f"klirrende Kälte: {opts['hours']} Konstitutionswürfe (SG 10) am Tag, Resistenz gegen Kälte "
                     'schützt')
    if opts['climate'] == 'heiss':
        notes.append('Gluthitze: mit genug Wasser keine Gefahr' if opts['water'] == 'genug' else
                     f"Gluthitze ohne genug Wasser: Konstitutionswürfe SG 5 bis {environment.heat_dc(opts['hours'])}, "
                     'Nachteil in mittelschwerer oder schwerer Rüstung')
    dc = wandering.nav_dc(opts['region'])
    if dc:
        bonus = wandering.PACE_BONUS[opts['pace']]
        notes.append(f'Orientierung: Überleben gegen SG {dc}' + (f" ({bonus:+d} für das Tempo)".replace('-', '−')
                                                               if bonus else '')
                     + (', mit Vorteil' if opts['guided'] else '') + '; wer navigiert, sucht kein Futter')
    limit = wandering.DANGER[opts['danger']]
    if limit:
        notes.append(f"Begegnungen: tagsüber und nachts je ein W20, ab {limit} kommt es dazu (nur für dich)")
    return text + (''.join(f'\n• {n}' for n in notes) if notes else '')


def open_travel(heroes, on_done):
    """heroes: alle Helden der Sitzung. on_done(optionen) führt die Reise aus und liefert einen Fehlertext
    (Fenster bleibt offen) oder None."""
    from ui.session_archive_dialog import column, heading
    opts = {'pace': 'normal', 'hours': travel.MARCH_HOURS, 'days': 1, 'difficult': False, 'gallop': False,
            'land': 'karg', 'food': 'rationen', 'water': 'genug', 'rest': True, 'climate': 'mild',
            'altitude': 'normal', 'warm': False, 'region': 'strasse', 'guided': False, 'danger': 'keine'}
    page = column()
    page.add_widget(_wrapped(TRAVEL_INFO, 60))
    for hero in heroes:
        page.add_widget(_wrapped(hero_line(hero), 26))
    shown = _wrapped('', 50)

    def pick(key):
        def apply(value):
            opts[key] = value
            shown.text = preview(opts)
        return apply

    page.add_widget(heading('Tempo'))
    page.add_widget(chips([(k, f'{PACE_LABELS[k]}\n{travel.km_text(v)}/h') for k, v in travel.PACES.items()],
                          opts['pace'], pick('pace')))
    page.add_widget(heading('Dauer'))
    page.add_widget(stepper(1, travel.MAX_HOURS, opts['hours'],
                            lambda n: f"{n} {'Stunde' if n == 1 else 'Stunden'} am Tag", pick('hours')))
    page.add_widget(stepper(1, travel.MAX_DAYS, opts['days'], lambda n: f"{n} {'Tag' if n == 1 else 'Tage'}",
                            pick('days'), steps=(1, 5)))
    page.add_widget(heading('Gelände'))
    page.add_widget(switch('Schwieriges Gelände (halbe Strecke)', opts['difficult'], pick('difficult')))
    page.add_widget(switch('Beritten: eine Stunde Galopp', opts['gallop'], pick('gallop')))
    page.add_widget(chips(list(LAND_LABELS.items()), opts['land'], pick('land')))
    page.add_widget(heading('Landschaft und Orientierung'))
    page.add_widget(chips([(key, label + (f'\nSG {dc}' if dc else '\nkein Wurf'))
                           for key, (label, dc, _names) in wandering.REGIONS.items()], opts['region'],
                          pick('region'), cols=4))
    page.add_widget(switch('Gute Karte oder freie Sicht auf Sonne und Sterne (Vorteil)', opts['guided'],
                           pick('guided')))
    page.add_widget(heading('Zufallsbegegnungen (nur für dich)'))
    page.add_widget(chips(list(wandering.DANGER_LABELS.items()), opts['danger'], pick('danger'), cols=2))
    page.add_widget(heading('Klima und Höhe'))
    page.add_widget(chips(list(environment.CLIMATE_LABELS.items()), opts['climate'], pick('climate')))
    page.add_widget(switch('Warme Winterkleidung für alle', opts['warm'], pick('warm')))
    page.add_widget(chips(list(environment.ALTITUDE_LABELS.items()), opts['altitude'], pick('altitude')))
    page.add_widget(heading('Nahrung und Wasser'))
    page.add_widget(chips(list(FOOD_LABELS.items()), opts['food'], pick('food')))
    page.add_widget(chips(list(WATER_LABELS.items()), opts['water'], pick('water')))
    page.add_widget(switch('Nachts lange Rast', opts['rest'], pick('rest')))
    page.add_widget(heading('Vorschau'))
    page.add_widget(shown)
    shown.text = preview(opts)
    error = _wrapped('', 24, color=(1, .45, .35, 1))
    popup = None

    def finish(*_):
        problem = on_done(dict(opts))
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    page.add_widget(_big_button('Reise antreten', finish, bold=True))
    page.add_widget(error)

    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    content.add_widget(cancel)
    popup = create_styled_popup(title='Reise', content=content, size_hint=(0.94, 0.94))
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    return popup
