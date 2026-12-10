"""Freizeit: zwischen den Abenteuern verbringt ein Held Tage in der Stadt (Lebensstil, Herstellen, Beruf,
Genesen, Forschen, Ausbilden). Das Fenster bleibt offen, damit der DM einen Helden nach dem anderen einträgt."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import downtime
from ui.group_rest_dialog import _big_button, _wrapped
from ui.travel_dialog import chips, stepper
from utils.helpers import create_styled_popup

DOWNTIME_INFO = ('Jeder Tag in der Stadt ist eine lange Rast und kostet den Lebensstil. Wer herstellt oder '
                 'einen Beruf ausübt, lebt günstiger. Herstellen und Ausbilden lassen sich über mehrere '
                 'Freizeiten verteilen; der Fortschritt bleibt am Helden.')
ACTIVITY_NOTES = {
    'rest': 'Nur ausruhen: Erschöpfung sinkt, die Tage ohne Essen beginnen von vorn.',
    'craft': (f'Rohstoffe kosten den halben Marktpreis, jeder Tag bringt {downtime.money_text(downtime.CRAFT_PER_DAY)} '
              'Fortschritt. Bescheiden lebt man dabei umsonst, wohlhabend zum halben Preis. Die Übung im '
              'passenden Werkzeug prüft die Spielleitung.'),
    'profession': 'Bescheiden lebt man umsonst, mit Übung in Auftreten auch wohlhabend.',
    'recuperate': (f'Mindestens {downtime.RECUPERATE_DAYS} Tage, dann Konstitutionsrettungswurf gegen SG '
                   f'{downtime.RECUPERATE_DC}: Eine Vergiftung endet.'),
    'research': f'Kostet {downtime.money_text(downtime.RESEARCH_COST)} je Tag; was herauskommt, sagt die Spielleitung.',
    'train': (f'Eine Sprache oder ein Werkzeug lernen: {downtime.TRAIN_DAYS} Tage zu je '
              f'{downtime.money_text(downtime.TRAIN_COST)}.'),
}
OK_COLOR, ERROR_COLOR = (.55, .9, .55, 1), (1, .45, .35, 1)


def hero_text(hero):
    """Geld und laufende Vorhaben eines Helden."""
    lines = [f'{hero.name}: {downtime.money_text(downtime.purse(hero.currency))} im Geldbeutel']
    projects = getattr(hero, 'projects', None) or {}
    craft, train = projects.get('craft'), projects.get('train')
    if craft:
        lines.append(f"Stellt her: {craft['item']} ({downtime.money_text(craft['done'])} von "
                     f"{downtime.money_text(craft['price'])})")
    if train:
        lines.append(f"Lernt: {train['name']} ({train['kind']}, {train['days']} von {downtime.TRAIN_DAYS} Tagen)")
    return '\n'.join(lines)


def daily_text(hero, opts):
    """Was die gewählte Freizeit kostet (je Tag und einmalig)."""
    activity, lifestyle = opts['activity'], opts['lifestyle']
    living = downtime.lifestyle_cost(lifestyle, activity, hero)
    parts = [f"Lebensstil {lifestyle}: {downtime.money_text(living) if living else 'umsonst'} je Tag"]
    if activity == 'craft' and opts.get('item'):
        price = downtime.craftable(opts['item'])
        project = (getattr(hero, 'projects', None) or {}).get('craft')
        done = project['done'] if project and project.get('item') == opts['item'] else 0
        if not done:
            parts.append(f'Rohstoffe einmalig {downtime.money_text(price // 2)}')
        left = -(-(price - done) // downtime.CRAFT_PER_DAY)
        parts.append(f"fertig nach {left} {'Tag' if left == 1 else 'Tagen'}")
    elif activity == 'train':
        parts.append(f'Ausbildung {downtime.money_text(downtime.TRAIN_COST)} je Tag')
    elif activity == 'research':
        parts.append(f'Forschung {downtime.money_text(downtime.RESEARCH_COST)} je Tag')
    return ' · '.join(parts)


def open_downtime(get_heroes, on_done):
    """get_heroes() liefert die aktuellen Helden der Sitzung. on_done(name, optionen) führt die Freizeit aus und
    liefert (erfolgreich, Meldung)."""
    from ui.item_picker import open_item_picker
    from ui.session_archive_dialog import column, heading
    heroes = get_heroes()
    opts = {'activity': 'rest', 'lifestyle': 'bescheiden', 'days': 7, 'item': None, 'kind': 'Sprache', 'target': ''}
    state = {'hero': heroes[0].name}
    page = column()
    page.add_widget(_wrapped(DOWNTIME_INFO, 60))
    info = _wrapped('', 44)
    note = _wrapped('', 44)
    costs = _wrapped('', 30)
    status = _wrapped('', 24)
    craft_box = column()
    train_box = column()
    extra = column()  # zeigt die Felder zum Herstellen oder Ausbilden

    def hero():
        return next((h for h in get_heroes() if h.name == state['hero']), None)

    def refresh(*_):
        current = hero()
        info.text = hero_text(current) if current else f"{state['hero']} ist nicht mehr in der Sitzung."
        note.text = ACTIVITY_NOTES[opts['activity']]
        costs.text = daily_text(current, opts) if current else ''
        item_button.text = (f"Gegenstand: {opts['item']} ({downtime.money_text(downtime.craftable(opts['item']))})"
                            if opts['item'] else 'Gegenstand wählen …')
        wanted = {'craft': craft_box, 'train': train_box}.get(opts['activity'])
        if wanted not in extra.children:
            extra.clear_widgets()
            if wanted is not None:
                extra.add_widget(wanted)

    def pick(key):
        def apply(value):
            if key == 'hero':
                state['hero'] = value
                take_projects()
            else:
                opts[key] = value
            refresh()
        return apply

    def take_projects():
        """Laufende Vorhaben des Helden vorschlagen."""
        projects = getattr(hero(), 'projects', None) or {}
        if projects.get('craft'):
            opts['item'] = projects['craft']['item']
        if projects.get('train'):
            opts['kind'], opts['target'] = projects['train']['kind'], projects['train']['name']
            target.text = opts['target']
            for chip in kind_chips.children:
                chip.state = 'down' if chip.text == opts['kind'] else 'normal'

    page.add_widget(heading('Held'))
    page.add_widget(chips([(h.name, h.name) for h in heroes], state['hero'], pick('hero')))
    page.add_widget(info)
    page.add_widget(heading('Beschäftigung'))
    page.add_widget(chips(list(downtime.ACTIVITIES.items()), opts['activity'], pick('activity')))
    page.add_widget(note)

    item_button = Button(text='', size_hint_y=None, height=dp(48))

    def choose_item(*_):
        def chosen(entry):
            name = entry.get('item') or entry.get('name')
            if downtime.craftable(name) is None:
                status.color = ERROR_COLOR
                status.text = f'{name} lässt sich nicht herstellen (magisch oder ohne Preis).'
                return
            opts['item'] = name
            status.text = ''
            refresh()
        open_item_picker(chosen, title='Was wird hergestellt?', with_count=False)

    item_button.bind(on_release=choose_item)
    craft_box.add_widget(item_button)
    kind_chips = chips([(k, k) for k in downtime.TRAIN_KINDS], opts['kind'], pick('kind'), cols=2)
    train_box.add_widget(kind_chips)
    target = TextInput(hint_text='Welche Sprache oder welches Werkzeug?', multiline=False, write_tab=False,
                       size_hint_y=None, height=dp(48), padding=(dp(12), dp(13)))
    target.bind(text=lambda _w, text: opts.update(target=text))
    train_box.add_widget(target)
    page.add_widget(extra)
    page.add_widget(heading('Dauer'))
    page.add_widget(stepper(1, downtime.MAX_DAYS, opts['days'], lambda n: f"{n} {'Tag' if n == 1 else 'Tage'}",
                            pick('days'), steps=(1, 7)))
    page.add_widget(heading('Lebensstil'))
    page.add_widget(chips([(k, f'{k.capitalize()}\n{downtime.money_text(v)}') for k, v in downtime.LIFESTYLES.items()],
                          opts['lifestyle'], pick('lifestyle'), cols=4))
    page.add_widget(costs)

    def finish(*_):
        options = {k: opts[k] for k in ('activity', 'lifestyle', 'days')}
        if opts['activity'] == 'craft':
            options['item'] = opts['item']
        if opts['activity'] == 'train':
            options['kind'], options['target'] = opts['kind'], opts['target']
        ok, message = on_done(state['hero'], options)
        status.color = OK_COLOR if ok else ERROR_COLOR
        status.text = str(message)
        refresh()

    page.add_widget(_big_button('Freizeit verbringen', finish, bold=True))
    page.add_widget(status)
    take_projects()
    refresh()

    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    close = Button(text='Fertig', size_hint_y=None, height=dp(48))
    content.add_widget(close)
    popup = create_styled_popup(title='Freizeit', content=content, size_hint=(0.94, 0.94))
    close.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    return popup
