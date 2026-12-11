"""Verfolgungsjagd (core/chase.py): Aufstellung wählen, dann Zug um Zug laufen oder spurten."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView

from core import chase
from ui.group_rest_dialog import _big_button, _wrapped
from ui.travel_dialog import chips, stepper
from utils.helpers import create_styled_popup

CHASE_INFO = ('Die Jagd läuft neben der Karte. Wer flieht, startet mit Vorsprung. Jeder hat 3 + Konstitutions'
              'modifikator freie Spurts; jeder weitere kostet einen Konstitutionswurf SG 10 oder eine Stufe '
              'Erschöpfung. Nach jedem Zug kann ein Zwischenfall den Nächsten bremsen. Am Rundenende ist gestellt, '
              'wer höchstens 1,5 m vor einem Verfolger steht; Fliehende außer Sicht versuchen zu entkommen '
              '(Heimlichkeit gegen die beste passive Wahrnehmung).')
OUT = 'aus'
ROLE_LABELS = {chase.QUARRY: 'Flieht', chase.PURSUER: 'Verfolgt', OUT: 'Nicht dabei'}


def open_chase_setup(figures, on_start):
    """figures: [(Figur, ist_Held)]. on_start(Fliehende, Verfolger, Vorsprung in Fuß, Gelände) startet die Jagd und
    liefert einen Fehlertext oder None."""
    from ui.session_archive_dialog import column, heading
    roles = {f.name: (chase.PURSUER if hero else chase.QUARRY) for f, hero in figures}
    opts = {'distance': 30, 'terrain': 'stadt'}
    page = column()
    page.add_widget(_wrapped(CHASE_INFO, 80))
    page.add_widget(heading('Wer ist dabei?'))
    for figure, _hero in figures:
        page.add_widget(_wrapped(figure.name, 26))
        page.add_widget(chips(list(ROLE_LABELS.items()), roles[figure.name],
                              lambda value, n=figure.name: roles.__setitem__(n, value)))
    page.add_widget(heading('Vorsprung der Fliehenden'))
    page.add_widget(stepper(5, 300, opts['distance'], lambda ft: chase.meters(ft),
                            lambda v: opts.__setitem__('distance', v), steps=(5, 30)))
    page.add_widget(heading('Gelände'))
    page.add_widget(chips(list(chase.TERRAINS.items()), opts['terrain'], lambda v: opts.__setitem__('terrain', v)))
    error = _wrapped('', 24, color=(1, .45, .35, 1))
    popup = None

    def start(*_):
        by_name = {f.name: f for f, _h in figures}
        quarry = [by_name[n] for n, r in roles.items() if r == chase.QUARRY]
        pursuers = [by_name[n] for n, r in roles.items() if r == chase.PURSUER]
        problem = on_start(quarry, pursuers, opts['distance'], opts['terrain'])
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    page.add_widget(_big_button('Jagd beginnen', start, bold=True))
    page.add_widget(error)
    popup = _framed('Verfolgungsjagd', page)
    return popup


def _framed(title, page, on_close=None):
    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    close = Button(text='Schließen', size_hint_y=None, height=dp(48))
    content.add_widget(close)
    popup = create_styled_popup(title=title, content=content, size_hint=(0.94, 0.94))
    close.bind(on_release=lambda *_: (popup.dismiss(), on_close() if on_close else None))
    popup.open()
    return popup


def open_chase_run(run, on_lines, on_end):
    """Die laufende Jagd: Lage, Knöpfe für den Teilnehmer am Zug, Protokoll. on_lines(Zeilen) schreibt ins
    Sitzungsprotokoll, on_end() nach dem Ende."""
    from ui.session_archive_dialog import column, heading
    page = column()
    header = _wrapped('', 30, bold=True)
    rows = column()
    log = _wrapped('', 120)
    buttons = GridLayout(cols=2, size_hint_y=None, spacing=dp(6), row_default_height=dp(50), row_force_default=True)
    buttons.bind(minimum_height=buttons.setter('height'))
    page.add_widget(header)
    page.add_widget(rows)
    page.add_widget(buttons)
    page.add_widget(heading('Verlauf'))
    page.add_widget(log)
    state = {'ended': False}

    def refresh():
        current = run.current()
        if run.over():
            header.text = f'Runde {run.round} · Die Jagd ist vorbei.'
        else:
            header.text = f'Runde {run.round} · Am Zug: {current.name}'
        rows.clear_widgets()
        for name, text, active in run.summary():
            rows.add_widget(_wrapped(f"[b]{name}[/b]: {text}" if active else f'{name}: {text}', 26, markup=True))
        buttons.clear_widgets()
        buttons.cols = 1 if run.over() else 2
        if run.over():
            buttons.add_widget(Button(text='Fertig', on_release=lambda *_: popup.dismiss()))
            finish()
        else:
            free = current.free_left()
            buttons.add_widget(Button(text='Laufen', on_release=lambda *_: act(False)))
            buttons.add_widget(Button(text=f'Spurten ({free} frei)' if free else 'Spurten (Kon-Wurf)',
                                      on_release=lambda *_: act(True)))
            buttons.add_widget(Button(text='Aufgeben', on_release=lambda *_: act(False, True)))
            buttons.add_widget(Button(text='Jagd beenden', on_release=lambda *_: stop()))
        log.text = '\n'.join(run.log[-10:])

    def act(dash, give_up=False):
        on_lines(run.turn(dash=dash, give_up=give_up))
        refresh()

    def stop():
        on_lines(run.stop())
        refresh()

    def finish(*_):
        """Einmal abschließen: beim Ende der Jagd oder wenn das Fenster vorher zugeht."""
        if state['ended']:
            return
        if not run.over():
            on_lines(run.stop())
        state['ended'] = True
        on_end()

    popup = _framed('Verfolgungsjagd', page)
    popup.bind(on_dismiss=finish)
    refresh()
    return popup
