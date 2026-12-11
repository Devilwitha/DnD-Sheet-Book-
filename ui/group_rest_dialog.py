"""Gruppenrast: der DM lässt alle Helden der Sitzung auf einmal rasten (lange oder kurze Rast)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from core import conditions
from core.character_actions import apply_character_action
from utils.helpers import create_styled_popup

LONG_REST_INFO = ('Lange Rast (8 Stunden): alle Helden erhalten alle TP, ihre Zauberplätze und die Hälfte '
                  'ihrer Trefferwürfel zurück. Temporäre TP enden.')
SHORT_REST_INFO = ('Kurze Rast (1 Stunde): alle Helden rasten und erhalten Ki, Zweite Luft, Aktionsschub, '
                   'Paktmagie und Ähnliches zurück. Jeder gibt so viele Trefferwürfel aus, wie unten eingestellt; '
                   'jeder Würfel heilt einen Wurf plus Konstitutionsmodifikator.')
WATCH_INFO = ('Rast in der Wildnis: Ein W20 entscheidet, ob die Gruppe gestört wird. Kommt es zu einer Begegnung, '
              'schlägt die App passende Gegner aus der Gegend vor. Das Ergebnis siehst nur du.')


def hero_line(hero):
    text = f'{hero.name}: {hero.hit_points} / {conditions.max_hp_label(hero)} TP · {hero.hit_dice} von {hero.max_hit_dice} TW'
    temp = int(getattr(hero, 'temp_hp', 0) or 0)
    return text + (f' (+{temp} temporär)' if temp else '')


def suggested_dice(hero):
    """Vorschlag: einen Trefferwürfel, wenn dem Helden TP fehlen und er noch welche hat."""
    return 1 if hero.hit_dice > 0 and hero.hit_points < conditions.max_hp(hero) else 0


def plan_rest(heroes, kind, dice=None):
    """Rast für alle Helden durchrechnen, ohne etwas zu übernehmen.

    Liefert (änderungen, hinweise): änderungen ist [(geänderte Kopie, Meldung)], hinweise nennt übersprungene
    Helden. dice: {character_id: Anzahl} für die kurze Rast; 0 bedeutet Rast ohne Trefferwürfel.
    Lied der Rast: Ist ein Barde ab Stufe 2 dabei, heilt jeder, der Trefferwürfel ausgibt, zusätzlich."""
    import random
    from core import class_features
    changes, notes = [], []
    singer = max((class_features.song_die(class_features.level_in(h, class_features.BARD)) for h in heroes
                  if class_features.level_in(h, class_features.BARD) and h.hit_points > 0), default=0)
    from core.rules import death_status
    for hero in heroes:
        if death_status(hero) == 'dead':
            notes.append(f'{hero.name} ist tot und rastet nicht.')
            continue
        if kind == 'long':
            changed, message = apply_character_action(hero, 'long_rest', {})
        else:
            count = max(0, int((dice or {}).get(hero.character_id, 0) or 0))
            try:
                changed, message = apply_character_action(hero, 'short_rest', {'dice': count})
            except ValueError as exc:
                notes.append(f'{hero.name}: {exc}')
                continue
            if singer and count:
                before = changed.hit_points
                changed.hit_points = min(max(before, conditions.max_hp(changed)), before + random.randint(1, singer))
                if changed.hit_points > before:
                    message += f' Lied der Rast: +{changed.hit_points - before} TP.'
        changes.append((changed, message))
    return changes, notes


def _wrapped(text, height=44, **kwargs):
    obj = Label(text=text, size_hint_y=None, height=dp(height), halign='left', valign='middle', **kwargs)
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(8), None)),
             texture_size=lambda w, s: setattr(w, 'height', max(dp(height), s[1] + dp(8))))
    return obj


def _big_button(text, callback, bold=False):
    obj = Button(text=text, bold=bold, size_hint_y=None, height=dp(50), halign='center', valign='middle')
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(16), None)),
             texture_size=lambda w, s: setattr(w, 'height', max(dp(50), s[1] + dp(16))))
    obj.bind(on_release=callback)
    return obj


def _watch(page, heroes, heading):
    """Begegnungswurf für die Rast (nur für die Spielleitung, ändert nichts an den Helden)."""
    from core import wandering
    from ui.travel_dialog import chips
    choice = {'region': 'wald', 'danger': 'gering'}
    result = _wrapped('', 30)

    def pick(key):
        def apply(value):
            choice[key] = value
        return apply

    def roll(*_):
        result.text = wandering.rest_encounter(choice['region'], choice['danger'],
                                               [int(getattr(h, 'level', 1) or 1) for h in heroes])

    page.add_widget(heading('Wache halten (nur für dich)'))
    page.add_widget(_wrapped(WATCH_INFO, 60))
    page.add_widget(chips([(key, label) for key, (label, _dc, _names) in wandering.REGIONS.items()],
                          choice['region'], pick('region'), cols=4))
    page.add_widget(chips([(key, wandering.DANGER_LABELS[key]) for key in ('gering', 'mittel', 'hoch')],
                          choice['danger'], pick('danger')))
    page.add_widget(_big_button('Begegnung würfeln', roll))
    page.add_widget(result)


def open_group_rest(heroes, on_done):
    """heroes: alle Helden der Sitzung. on_done(art, würfel) führt die Rast aus und liefert einen Fehlertext
    (Popup bleibt offen) oder None."""
    from ui.session_archive_dialog import column, heading
    page = column()
    _watch(page, heroes, heading)
    page.add_widget(heading('Lange Rast'))
    page.add_widget(_wrapped(LONG_REST_INFO, 60))
    error = _wrapped('', 24, color=(1, .45, .35, 1))
    popup = None

    def finish(kind, dice=None):
        problem = on_done(kind, dice)
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    page.add_widget(_big_button('Lange Rast für alle', lambda *_: finish('long'), bold=True))
    page.add_widget(heading('Kurze Rast'))
    page.add_widget(_wrapped(SHORT_REST_INFO, 60))
    counts = {}
    for hero in heroes:
        counts[hero.character_id] = suggested_dice(hero)
        page.add_widget(_wrapped(hero_line(hero), 30))
        line = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        shown = Label(text='', size_hint_x=1)

        def show(cid=hero.character_id, widget=shown):
            count = counts[cid]
            widget.text = 'ohne Trefferwürfel' if count == 0 else f'{count} Trefferwürfel ausgeben'

        def step(delta, hero=hero, refresh=show):
            counts[hero.character_id] = max(0, min(hero.hit_dice, counts[hero.character_id] + delta))
            refresh()

        minus = Button(text='−', font_size='22sp', size_hint_x=None, width=dp(56))
        plus = Button(text='+', font_size='22sp', size_hint_x=None, width=dp(56))
        minus.bind(on_release=lambda *_, s=step: s(-1))
        plus.bind(on_release=lambda *_, s=step: s(1))
        plus.disabled = hero.hit_dice <= 0
        line.add_widget(minus)
        line.add_widget(shown)
        line.add_widget(plus)
        page.add_widget(line)
        show()
    page.add_widget(_big_button('Kurze Rast ausführen', lambda *_: finish('short', dict(counts)), bold=True))
    page.add_widget(error)

    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    content.add_widget(cancel)
    popup = create_styled_popup(title='Gruppenrast', content=content, size_hint=(0.94, 0.94))
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    return popup
