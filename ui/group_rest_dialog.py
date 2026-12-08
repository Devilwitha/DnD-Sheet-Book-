"""Gruppenrast: der DM lässt alle Helden der Sitzung auf einmal rasten (lange oder kurze Rast)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from core.character_actions import apply_character_action
from utils.helpers import create_styled_popup

LONG_REST_INFO = ('Lange Rast (8 Stunden): alle Helden erhalten alle TP, ihre Zauberplätze und die Hälfte '
                  'ihrer Trefferwürfel zurück. Temporäre TP enden.')
SHORT_REST_INFO = ('Kurze Rast (1 Stunde): jeder Held gibt so viele Trefferwürfel aus, wie unten eingestellt. '
                   'Jeder Würfel heilt einen Wurf plus Konstitutionsmodifikator.')


def hero_line(hero):
    text = f'{hero.name}: {hero.hit_points} / {hero.max_hit_points} TP · {hero.hit_dice} von {hero.max_hit_dice} TW'
    temp = int(getattr(hero, 'temp_hp', 0) or 0)
    return text + (f' (+{temp} temporär)' if temp else '')


def suggested_dice(hero):
    """Vorschlag: einen Trefferwürfel, wenn dem Helden TP fehlen und er noch welche hat."""
    return 1 if hero.hit_dice > 0 and hero.hit_points < hero.max_hit_points else 0


def plan_rest(heroes, kind, dice=None):
    """Rast für alle Helden durchrechnen, ohne etwas zu übernehmen.

    Liefert (änderungen, hinweise): änderungen ist [(geänderte Kopie, Meldung)], hinweise nennt übersprungene
    Helden. dice: {character_id: Anzahl} für die kurze Rast; 0 bedeutet, dieser Held rastet nicht."""
    changes, notes = [], []
    for hero in heroes:
        if kind == 'long':
            changed, message = apply_character_action(hero, 'long_rest', {})
        else:
            count = int((dice or {}).get(hero.character_id, 0) or 0)
            if count <= 0:
                continue
            try:
                changed, message = apply_character_action(hero, 'short_rest', {'dice': count})
            except ValueError as exc:
                notes.append(f'{hero.name}: {exc}')
                continue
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


def open_group_rest(heroes, on_done):
    """heroes: alle Helden der Sitzung. on_done(art, würfel) führt die Rast aus und liefert einen Fehlertext
    (Popup bleibt offen) oder None."""
    from ui.session_archive_dialog import column, heading
    page = column()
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
            widget.text = 'rastet nicht mit' if count == 0 else f'{count} Trefferwürfel ausgeben'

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
