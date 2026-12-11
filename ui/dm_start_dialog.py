"""Als DM starten: Vorbereitetes laden oder neu anlegen, speichern und dann Spieler einladen."""
from datetime import datetime
import os

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.togglebutton import ToggleButton

from ui.session_archive_dialog import button, column, heading, label, nice_time, row, search_field
from utils.campaign_store import CampaignStore

NO_CAMPAIGN = 'Ohne Kampagne'
NEW_CAMPAIGN = 'Neue Kampagne …'
MAP_CHOICES = (
    ('library', 'Karte aus der Kartenwerkstatt wählen'),
    ('new', 'Neue Karte zeichnen'),
    ('none', 'Ohne Karte (später möglich)'),
)
MAP_HINTS = {
    'library': 'Nach dem Anlegen öffnet sich die Kartenwerkstatt mit deinen Karten. '
               'Die gewählte Karte wird als eigene Kopie für diesen Abend übernommen.',
    'new': 'Nach dem Anlegen öffnet sich der Karteneditor mit einer leeren Kampfkarte.',
    'none': 'Du kommst direkt zur Vorbereitung. Eine Karte kannst du dort oder im Spiel jederzeit hinzufügen.',
}
ERROR_COLOR = (1, .45, .35, 1)


def plan_caption(plan):
    details = [plan['campaign']]
    if plan.get('scheduled'):
        details.append(plan['scheduled'])
    if plan.get('has_map'):
        details.append('mit Karte')
    if plan.get('enemies'):
        details.append(f"{plan['enemies']} Gegner")
    return f"{plan['title']}\n{' · '.join(details)}"


def session_caption(session):
    return f"{session['title']}\n{session['campaign']} · zuletzt {nice_time(session['updated'])}"


def default_title(today=None):
    return 'Spielabend ' + (today or datetime.now()).strftime('%d.%m.%Y')


def campaign_choices(names, recent=None):
    """Auswahl für die Kampagne: 'Ohne Kampagne', eigene Kampagnen, 'Neue Kampagne …'.

    Vorbelegt ist die zuletzt gespielte Kampagne, sonst 'Ohne Kampagne'."""
    values = [NO_CAMPAIGN] + [n for n in names if n != NO_CAMPAIGN] + [NEW_CAMPAIGN]
    default = recent if recent in values[:-1] else NO_CAMPAIGN
    return values, default


def library_has_maps():
    from utils.helpers import get_user_saves_dir
    try:
        return any(name.endswith('.json') for name in os.listdir(get_user_saves_dir('map_library')))
    except OSError:
        return False


def when_idle(app, action, tries=60):
    """Führt action aus, sobald der Bildschirmwechsel fertig ist (ein zweiter Wechsel würde ihn abschneiden)."""
    state = {'left': tries}

    def check(dt):
        if app.sm.transition.is_active and state['left'] > 0:
            state['left'] -= 1
            Clock.schedule_once(check, .05)
            return
        action()
    Clock.schedule_once(check, 0)


def choice(text, group, down):
    obj = ToggleButton(text=text, group=group, allow_no_selection=False, state='down' if down else 'normal',
                       size_hint_y=None, height=dp(48), halign='center', valign='middle')
    obj.bind(width=lambda w, v: setattr(w, 'text_size', (v - dp(16), None)))
    obj.bind(texture_size=lambda w, s: setattr(w, 'height', max(dp(48), s[1] + dp(16))))
    return obj


def accent(widget):
    try:
        from ui import theme
        widget.background_color = theme.color('ACCENT_FILL', 1)
    except Exception:
        pass
    return widget


class DMStartDialog(Popup):
    def __init__(self, app, **kwargs):
        super().__init__(title='Spiel als DM leiten', size_hint=(.96, .96), auto_dismiss=False, **kwargs)
        self.app, self.store = app, CampaignStore()
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(6))
        self.page = column()
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.page)
        box.add_widget(scroll)
        self.status = label('', 28)
        box.add_widget(self.status)
        box.add_widget(button('Abbrechen', self.dismiss))
        self.content = box
        self.build()

    def safely(self, action):
        try:
            action()
        except Exception as exc:
            self.status.text = f'Nicht möglich: {exc}'
            self.status.color = ERROR_COLOR

    def build(self):
        page = self.page
        page.clear_widgets()
        page.add_widget(label('Lade einen vorbereiteten Spielabend oder lege einen neuen an. '
                              'Er wird gespeichert, bevor die Spieler per QR-Code beitreten.', 32))
        plans = self.store.open_plans()
        if plans:
            page.add_widget(heading('Vorbereitete Spielabende'))
            page.add_widget(label('Antippen öffnet die Lobby, die Spieler treten per QR-Code bei.', 24))
            for plan in plans:
                start = accent(button(plan_caption(plan), lambda _, pid=plan['id']: self.safely(lambda: self.start_plan(pid)), 72))
                edit = button('Bearbeiten', lambda _, pid=plan['id']: self.safely(lambda: self.edit_plan(pid)), 72)
                edit.size_hint_x = None
                edit.width = dp(116)
                page.add_widget(row(start, edit))
        sessions = self.store.resumable()
        if sessions:
            page.add_widget(heading('Weiterspielen'))
            for session in sessions:
                page.add_widget(button(session_caption(session),
                                       lambda _, sid=session['id']: self.safely(lambda: self.resume(sid)), 72))
        page.add_widget(heading('Neu anlegen'))
        new = button('Neuen Spielabend anlegen', lambda *_: self.safely(self.new_plan_form), 56)
        page.add_widget(accent(new) if not plans else new)
        page.add_widget(label('Kampagne, Name und Karte wählen. Danach in der Vorbereitung '
                              '„Mit Spielergeräten starten“.', 28))
        page.add_widget(heading('Beispielkampagnen'))
        page.add_widget(button('Beispielkampagne hinzufügen', lambda *_: self.safely(self.add_sample), 52))
        page.add_widget(label('Drei fertige Kampagnen (Stufe 1–5) mit Karten, Gegnern und Notizen. Ihre Spielabende '
                              'erscheinen danach oben unter „Vorbereitete Spielabende“.', 28))
        page.add_widget(heading('Ohne Vorbereitung'))
        page.add_widget(button('Leere Sitzung sofort eröffnen', lambda *_: self.safely(self.start_empty), 52))

    def add_sample(self):
        from ui.sample_campaigns_dialog import open_sample_campaigns

        def added(_cid, name):
            self.build()
            self.status.text = f'„{name}“ angelegt. Den ersten Spielabend oben antippen.'
            self.status.color = (1, 1, 1, 1)
        return open_sample_campaigns(self.store, added)

    # ---------- laden ----------
    def start_plan(self, pid):
        prep = self.app.sm.get_screen('dm_prep')
        prep.load_plan(pid)
        if not prep.save_preparation():
            raise ValueError(prep.ids.plan_status.text)
        self.dismiss()
        prep.host_session()

    def edit_plan(self, pid):
        self.app.sm.get_screen('dm_prep').load_plan(pid)
        self.dismiss()
        self.app.change_screen('dm_prep')

    def resume(self, sid):
        data = self.store.load_snapshot(sid)
        self.app.sm.get_screen('dm_main').start_new_dm_session()
        self.app.loaded_session_data = data
        self.dismiss()
        self.app.change_screen('dm_lobby')

    def start_empty(self):
        self.app.sm.get_screen('dm_main').start_new_dm_session()
        self.dismiss()
        self.app.change_screen('dm_lobby')

    # ---------- neu anlegen ----------
    def new_plan_form(self):
        names = [c['name'] for c in self.store.campaign_list()]
        recent = next(iter(self.store.sessions(limit=1)), {}).get('campaign')
        values, default = campaign_choices(names, recent)
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        page = column()
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(page)
        box.add_widget(scroll)

        page.add_widget(heading('Kampagne'))
        campaign = Spinner(text=default, values=values, size_hint_y=None, height=dp(52))
        page.add_widget(campaign)
        new_name = search_field('', 'Name der neuen Kampagne')

        def toggle_new_name(*_):
            if campaign.text == NEW_CAMPAIGN and new_name.parent is None:
                page.add_widget(new_name, index=page.children.index(campaign))
                new_name.focus = True
            elif campaign.text != NEW_CAMPAIGN and new_name.parent is not None:
                page.remove_widget(new_name)
        campaign.bind(text=toggle_new_name)

        page.add_widget(heading('Name des Spielabends'))
        title = search_field(default_title(), 'z. B. Die Mine von Grünhain')
        page.add_widget(title)

        page.add_widget(heading('Karte'))
        group = f'dm-start-map-{id(box)}'
        preferred = 'library' if library_has_maps() else 'none'
        toggles = {key: choice(text, group, key == preferred) for key, text in MAP_CHOICES}
        for toggle in toggles.values():
            page.add_widget(toggle)
        hint = label(MAP_HINTS[preferred], 28)
        page.add_widget(hint)

        def chosen():
            return next((key for key, t in toggles.items() if t.state == 'down'), 'none')
        for toggle in toggles.values():
            toggle.bind(state=lambda *_: setattr(hint, 'text', MAP_HINTS[chosen()]))

        error = label('', 28)
        box.add_widget(error)
        popup = Popup(title='Neuer Spielabend', content=box, size_hint=(.96, .92), auto_dismiss=False)

        def create(*_):
            try:
                pid = self.create_plan(campaign.text, new_name.text, title.text)
            except Exception as exc:
                error.text = str(exc)
                error.color = ERROR_COLOR
                return
            popup.dismiss()
            self.safely(lambda: self.open_new_plan(pid, chosen()))

        cancel = button('Abbrechen', popup.dismiss)
        box.add_widget(row(cancel, accent(button('Anlegen und speichern', create))))
        popup.open()
        return popup

    def create_plan(self, campaign, new_name, title):
        if campaign == NEW_CAMPAIGN:
            cid = self.store.create_campaign(new_name)
        else:
            cid = self.store.ensure_campaign(campaign)
        return self.store.create_plan(cid, title.strip() or default_title())

    def open_new_plan(self, pid, map_choice):
        app = self.app
        prep = app.sm.get_screen('dm_prep')
        prep.load_plan(pid)
        self.dismiss()
        app.change_screen('dm_prep')
        if map_choice not in ('library', 'new'):
            prep.ids.plan_status.text = 'Gespeichert. Wenn alles bereit ist: „Mit Spielergeräten starten“.'
            return

        def open_editor():
            if app.sm.current != 'dm_prep':
                return
            editor = app.sm.get_screen('map_editor')

            def show_library(*_):
                editor.unbind(on_enter=show_library)
                editor.load_map_popup()
            if map_choice == 'library':
                editor.bind(on_enter=show_library)
            prep.open_map_editor()
            if app.sm.current != 'map_editor':
                editor.unbind(on_enter=show_library)
        when_idle(app, open_editor)
