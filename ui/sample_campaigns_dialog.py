"""Beispielkampagne auswählen und als eigene Kampagne anlegen (Inhalte: utils/sample_campaigns.py)."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from ui.session_archive_dialog import button, column, heading, label
from utils import sample_campaigns
from utils.sample_content import MAP_BY_KEY

INFO = ('Fertig vorbereitete Spielabende mit Karte, Gegnern, Vorlesetext, Aufgaben und wichtigen Personen. '
        'Die Kampagne wird als eigene Kopie angelegt; du kannst alles anpassen. Die Helden bringen die Spieler mit.')


def campaign_summary(campaign):
    evenings = len(campaign['plans'])
    maps = ', '.join(MAP_BY_KEY[plan['map']]['name'] for plan in campaign['plans'])
    return (f"{sample_campaigns.level_text(campaign)} · {evenings} Spielabende\n{campaign['description']}\n"
            f'Karten: {maps}')


def open_sample_campaigns(store, on_added):
    """Auswahl der Beispielkampagnen. on_added(kampagnen_id, name) nach dem Anlegen."""
    page = column()
    page.add_widget(label(INFO, 60))
    status = label('', 30)
    popup = None

    def add(key):
        try:
            cid, name = sample_campaigns.install(store, key)
        except Exception as exc:  # Speicherfehler anzeigen, Fenster bleibt offen
            status.text = f'Nicht angelegt: {exc}'
            status.color = (1, .45, .35, 1)
            return
        popup.dismiss()
        on_added(cid, name)

    for campaign in sample_campaigns.SAMPLE_CAMPAIGNS:
        page.add_widget(heading(campaign['name']))
        page.add_widget(label(campaign_summary(campaign), 90))
        page.add_widget(button(f"„{campaign['name']}“ hinzufügen", lambda *_, k=campaign['key']: add(k), 52))
    scroll = ScrollView(do_scroll_x=False, bar_width=dp(6))
    scroll.add_widget(page)
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
    box.add_widget(scroll)
    box.add_widget(status)
    box.add_widget(button('Abbrechen', lambda *_: popup.dismiss()))
    popup = Popup(title='Beispielkampagnen', content=box, size_hint=(.96, .94), auto_dismiss=False)
    popup.open()
    return popup
