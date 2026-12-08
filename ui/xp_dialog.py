"""EP verteilen: die Spielleitung teilt die EP besiegter Gegner (oder einen eigenen Betrag) auf die Helden auf."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton

from core import experience
from utils.helpers import create_styled_popup


def _wrapped(text, height=36, **kwargs):
    obj = Label(text=text, size_hint_y=None, height=dp(height), halign='left', valign='middle', **kwargs)
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(6), None)),
             texture_size=lambda w, s: setattr(w, 'height', max(dp(height), s[1] + dp(8))))
    return obj


def pool_text(pool):
    if pool:
        return (f'Besiegte Gegner seit der letzten Verteilung: {experience.number(pool)} EP. '
                'Du kannst den Betrag ändern, z. B. für gelöste Rätsel oder Gespräche.')
    return 'Noch keine EP von besiegten Gegnern offen. Trage einen Betrag ein, z. B. für ein erreichtes Ziel.'


def open_xp_award(heroes, pool, on_award):
    """on_award(betrag, ausgewählte Helden) verteilt und liefert einen Fehlertext oder None."""
    from ui.session_archive_dialog import column, heading
    page = column()
    page.add_widget(_wrapped(pool_text(pool), 60))
    field = TextInput(text=str(pool) if pool else '', hint_text='EP gesamt', input_filter='int', multiline=False,
                      font_size='22sp', halign='center', size_hint_y=None, height=dp(56), padding=(dp(12), dp(14)))
    page.add_widget(field)
    page.add_widget(heading('Wer bekommt EP?'))
    toggles = []
    for hero in heroes:
        toggle = ToggleButton(text=f'{hero.name} · {experience.progress_text(hero)}', state='down',
                              size_hint_y=None, height=dp(46))
        toggle.hero = hero
        toggles.append(toggle)
        page.add_widget(toggle)
    share_label = _wrapped('', 30, bold=True)
    page.add_widget(share_label)
    error = _wrapped('', 24, color=(1, .45, .35, 1))
    page.add_widget(error)

    def chosen():
        return [t.hero for t in toggles if t.state == 'down']

    def refresh(*_):
        picked = chosen()
        try:
            total = int(field.text or 0)
        except ValueError:
            total = 0
        if picked and total > 0:
            share_label.text = f'Je Held: {experience.number(total // len(picked))} EP'
        else:
            share_label.text = 'Betrag eingeben und mindestens einen Helden wählen.'

    field.bind(text=refresh)
    for toggle in toggles:
        toggle.bind(state=refresh)
    refresh()

    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    content = BoxLayout(orientation='vertical', spacing=dp(6), padding=dp(8))
    content.add_widget(scroll)
    row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(6))
    give = Button(text='Verteilen', bold=True)
    cancel = Button(text='Abbrechen')
    row.add_widget(give)
    row.add_widget(cancel)
    content.add_widget(row)
    popup = create_styled_popup(title='EP verteilen', content=content, size_hint=(0.94, 0.85))

    def award(*_):
        try:
            total = int(field.text or 0)
        except ValueError:
            total = 0
        if total <= 0:
            error.text = 'Bitte einen Betrag über 0 eingeben.'
            return
        if total > experience.MAX_XP:
            error.text = 'Der Betrag ist zu groß.'
            return
        picked = chosen()
        if not picked:
            error.text = 'Bitte mindestens einen Helden wählen.'
            return
        problem = on_award(total, picked)
        if problem:
            error.text = str(problem)
            return
        popup.dismiss()

    give.bind(on_release=award)
    cancel.bind(on_release=lambda *_: popup.dismiss())
    popup.open()
    popup.field, popup.toggles = field, toggles
    return popup
