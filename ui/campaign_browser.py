"""Campaign -> preparation -> play -> recap, with touch-sized controls."""
import os

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.checkbox import CheckBox
from kivy.uix.label import Label
from kivy.uix.gridlayout import GridLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from ui.session_archive_dialog import button, label, ArchiveBrowser
from utils.campaign_store import CampaignStore


class CampaignBrowser(Popup):
    def __init__(self, app, campaign_id=None, **kwargs):
        super().__init__(title='Kampagnen & Spielabende', size_hint=(.96, .96), auto_dismiss=False, **kwargs)
        self.app, self.store = app, CampaignStore()
        self.cid = campaign_id
        self.content = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        self.body = BoxLayout(orientation='vertical', spacing=dp(8))
        self.status = label('', 48)
        self.content.add_widget(self.body)
        self.content.add_widget(self.status)
        self.content.add_widget(button('Schließen', self.dismiss))
        self.safe(lambda: self.detail(campaign_id) if campaign_id else self.overview())

    def safe(self, action):
        try:
            return action()
        except Exception as exc:
            self.status.text = f'Aktion nicht abgeschlossen: {exc}'
            self.status.color = (1, .45, .35, 1)

    def rows(self):
        grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(grid)
        self.body.add_widget(scroll)
        return grid

    def overview(self):
        self.cid = None
        self.body.clear_widgets()
        self.body.add_widget(label('1. Kampagne öffnen   »   2. Spielabend vorbereiten   »   3. Gemeinsam spielen', 64))
        self.body.add_widget(button('Neue Kampagne', lambda *_: self.create_campaign()))
        self.body.add_widget(button('Beispielkampagne hinzufügen', lambda *_: self.safe(self.add_sample)))
        rows = self.rows()
        campaigns = self.store.campaign_list()
        if not campaigns:
            rows.add_widget(label('Noch keine Kampagne. Ein Name genügt für den Anfang – oder eine '
                                  'Beispielkampagne zum Ausprobieren.', 80))
        for item in campaigns:
            rows.add_widget(button(item['name'], lambda _, cid=item['id']: self.safe(lambda: self.detail(cid)), 64))
        self.status.text = 'Vorbereitungen und Archiv bleiben lokal gespeichert.'

    def add_sample(self):
        """Fertige Beispielkampagne mit vorbereiteten Spielabenden anlegen (utils/sample_campaigns.py)."""
        from ui.sample_campaigns_dialog import open_sample_campaigns
        return open_sample_campaigns(self.store, lambda cid, _name: self.safe(lambda: self.detail(cid)))

    def create_campaign(self):
        box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
        box.add_widget(label('Name deiner eigenen Kampagne', 42))
        name = TextInput(multiline=False, size_hint_y=None, height=dp(52))
        box.add_widget(name)
        box.add_widget(label('Beschreibung (optional)', 42))
        description = TextInput()
        box.add_widget(description)
        world_row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        world = CheckBox(active=True, size_hint_x=None, width=dp(48))
        world_row.add_widget(world)
        world_label = Label(text='Danach die Weltkarte im Karteneditor anlegen (Welt, Regionen, Orte, Level)',
                            halign='left', valign='middle')
        world_label.bind(size=lambda w, s: setattr(w, 'text_size', s))
        world_row.add_widget(world_label)
        box.add_widget(world_row)
        error = label('', 48)
        box.add_widget(error)
        popup = Popup(title='Kampagne anlegen', content=box, size_hint=(.95, .85), auto_dismiss=False)
        def save(*_):
            try:
                cid = self.store.create_campaign(name.text, description.text)
                popup.dismiss()
                self.detail(cid)
                if world.active:
                    self.open_world(cid)
            except Exception as exc:
                error.text = str(exc)
        box.add_widget(button('Kampagne erstellen', save))
        box.add_widget(button('Zurück', popup.dismiss))
        popup.open()

    def detail(self, cid):
        self.cid = cid
        campaign = self.store.campaign(cid)
        self.title = campaign['name']
        self.body.clear_widgets()
        self.body.add_widget(label(campaign['description'] or 'Vorbereiten, spielen und den nächsten Abend daraus entwickeln.', 60))
        self.body.add_widget(button('Neuen Spielabend vorbereiten', lambda *_: self.safe(self.new_plan)))
        has_world = bool(self.store.world_atlas(cid))
        self.body.add_widget(button('Weltkarte & Level bearbeiten' if has_world else 'Weltkarte im Editor anlegen',
                                    lambda *_: self.safe(lambda: self.open_world(cid))))
        rows = self.rows()
        rows.add_widget(label('Vorbereitete Spielabende', 36))
        plans = [p for p in self.store.plans(cid) if not p['session_id']]
        if not plans:
            rows.add_widget(label('Noch keine Vorbereitung. Du kannst auch ohne Karte starten.', 60))
        for plan in plans:
            rows.add_widget(button(plan['title'] + (' · ' + plan['scheduled'] if plan['scheduled'] else ''),
                                   lambda _, pid=plan['id']: self.safe(lambda: self.edit_plan(pid)), 64))
        rows.add_widget(label('Gespielte / laufende Abende', 40))
        history = self.store.campaign_history(cid)
        for session in history:
            state = 'Abgeschlossen' if session['ended'] else 'Fortsetzbar'
            rows.add_widget(button(f"{session['title']} · {state}",
                                   lambda _, sid=session['id']: self.safe(lambda: self.open_session(sid)), 64))
        if not history:
            rows.add_widget(label('Das Protokoll entsteht beim Spielen automatisch.', 60))
        self.body.add_widget(button('Alle Kampagnen', lambda *_: self.safe(self.overview)))
        self.status.text = 'Karte und Gegner sind optional. Notizen bleiben für die Spielleitung privat.'

    def open_world(self, cid):
        """Öffnet die Weltkarte der Kampagne im Karteneditor; legt sie beim ersten Mal an.

        Die Welt liegt in der Kartenbibliothek. Spielabende übernehmen daraus eine eigene Kopie
        („Kartenwerkstatt“ in der Vorbereitung → „Karte laden“).
        """
        from utils.helpers import get_user_saves_dir
        from utils.map_document import Atlas, new_map
        from utils.map_scale import KEY, grid_for_scale, suggested_scale
        from utils.storage import atomic_write_json, safe_save_path
        folder = get_user_saves_dir('map_library')
        aid = self.store.world_atlas(cid)
        if not aid or not os.path.isfile(safe_save_path(folder, aid + '.json')):
            campaign = self.store.campaign(cid)
            scale = suggested_scale({}, None, 'world')
            rows, cols = grid_for_scale(scale)
            data = new_map(rows, cols, 'world')
            data[KEY] = scale
            atlas = Atlas(data, name=(campaign['name'] + ' – Welt')[:80], level='world')
            atlas.map['editor_name_confirmed'] = True
            atomic_write_json(safe_save_path(folder, atlas.id + '.json'), atlas.encode())
            self.store.set_world_atlas(cid, atlas.id)
            aid = atlas.id
        editor = self.app.sm.get_screen('map_editor')
        editor._library_last_id = aid
        if editor.begin_edit('library'):
            editor.status = ('Weltkarte der Kampagne. Unterkarten (Regionen, Orte, Level) über die Stufen oben anlegen; '
                             'Spielabende laden daraus eine eigene Kopie.')
            self.dismiss()
            self.app.change_screen('map_editor')

    def new_plan(self):
        pid = self.store.create_plan(self.cid)
        self.edit_plan(pid)

    def edit_plan(self, pid):
        self.app.sm.get_screen('dm_prep').load_plan(pid)
        self.dismiss()
        self.app.change_screen('dm_prep')

    def open_session(self, sid):
        browser = ArchiveBrowser(self.app)
        browser.detail(sid)
        self.dismiss()
        browser.open()
