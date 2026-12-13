"""„Problem melden“ (Optionen): eine eigene Beschreibung an den Server für Fehlerberichte senden.

Für alles, was nicht stimmt, ohne dass die App einen Fehler bemerkt: falsche Werte, seltsames Verhalten,
Wünsche. Mitgesendet werden Version, System, Gerätemodell und die letzten technischen Logzeilen
(utils/crash_report.report_message). Das Tippen auf „Senden“ ist die Zustimmung; der Schalter
„Fehlerberichte senden“ gilt nur für automatische Berichte.
"""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput

TITLE = 'Problem melden'
HINT = 'Was hast du gemacht, was ist passiert, und was hättest du erwartet?'
NOTE = ('Die Meldung erscheint öffentlich im GitHub-Projekt der App. Bitte keine Namen, Adressen oder '
        'anderen persönlichen Angaben. Mitgesendet werden Version, System, Gerätemodell und die letzten '
        'technischen Logzeilen, keine Spieltexte.')
SENT = 'Danke! Deine Meldung ist angekommen.'
FAILED = 'Die Meldung konnte nicht gesendet werden. Bitte prüfe die Internetverbindung und versuche es später erneut.'
UNAVAILABLE = 'Noch nicht verfügbar: Der Server für Fehlerberichte ist nicht eingerichtet.'


def counter_text(text, maximum):
    return f'{len(text)} / {maximum}'


def open_problem_report():
    """Fenster mit Textfeld öffnen. Bei einem Sendefehler bleibt es offen, damit der Text nicht verloren geht."""
    from utils import crash_report
    from utils.helpers import apply_styles_to_widget, create_styled_popup
    url = crash_report.report_url()
    if not url:
        show_message(UNAVAILABLE)
        return None
    content = BoxLayout(orientation='vertical', padding=10, spacing=8)
    note = Label(text=NOTE, font_size='14sp', size_hint_y=None, halign='left', valign='top')
    note.bind(width=lambda w, width: setattr(w, 'text_size', (width, None)),
              texture_size=lambda w, size: setattr(w, 'height', size[1]))
    field = TextInput(multiline=True, hint_text=HINT, font_size='16sp')
    status = Label(text=counter_text('', crash_report.MAX_TEXT), font_size='13sp', size_hint_y=None,
                   height=dp(22), halign='right', valign='middle')
    status.bind(size=lambda w, size: setattr(w, 'text_size', size))

    def limit(widget, value):
        if len(value) > crash_report.MAX_TEXT:
            widget.text = value[:crash_report.MAX_TEXT]
            return
        status.text = counter_text(value, crash_report.MAX_TEXT)
    field.bind(text=limit)
    row = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
    send_btn = Button(text='Senden')
    close_btn = Button(text='Abbrechen')
    row.add_widget(send_btn)
    row.add_widget(close_btn)
    for widget in (note, field, status, row):
        content.add_widget(widget)
    popup = create_styled_popup(title=TITLE, content=content, size_hint=(0.92, 0.85))

    def done(answer, error):
        send_btn.disabled, send_btn.text = False, 'Senden'
        if error is not None or not answer:
            show_message(FAILED)
            return
        popup.dismiss()
        show_message(SENT)

    def send(_instance):
        text = crash_report.clean_text(field.text)
        if len(text) < crash_report.MIN_TEXT:
            status.text = 'Bitte beschreibe das Problem etwas genauer.'
            return
        send_btn.disabled, send_btn.text = True, 'Wird gesendet …'
        meta = crash_report.gather_meta()   # im Hauptthread (Android: pyjnius)
        crash_report.run_in_background(lambda: crash_report.report_message(meta, url, text), done)

    send_btn.bind(on_press=send)
    close_btn.bind(on_press=popup.dismiss)
    apply_styles_to_widget(content)
    popup.open()
    return popup


def show_message(message):
    from utils.helpers import create_styled_popup
    label = Label(text=message, halign='center', valign='middle', font_size='16sp')
    label.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(12), None)))
    create_styled_popup(TITLE, label, size_hint=(0.9, None), height=dp(240)).open()
