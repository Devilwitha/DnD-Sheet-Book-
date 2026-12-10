"""Auswahlfenster für Benutzen (core/objects.py): Schloss knacken, aufbrechen, zerschlagen, abschließen."""
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button

from utils.helpers import create_styled_popup


def open_object_menu(options, on_pick, title='Benutzen'):
    """options: [(Schlüssel, Text)]; on_pick(Schlüssel) nach der Wahl."""
    box = BoxLayout(orientation='vertical', spacing=dp(8), padding=dp(8))
    popup = create_styled_popup(title=title, content=box, size_hint=(0.9, None), height=dp(110 + 60 * len(options)))
    for key, text in options:
        button = Button(text=text, size_hint_y=None, height=dp(52), halign='center', valign='middle')
        button.bind(size=lambda b, *_: setattr(b, 'text_size', (b.width - dp(16), None)))
        button.bind(on_release=lambda _b, k=key: (popup.dismiss(), on_pick(k)))
        box.add_widget(button)
    cancel = Button(text='Abbrechen', size_hint_y=None, height=dp(48))
    cancel.bind(on_release=lambda _b: popup.dismiss())
    box.add_widget(cancel)
    popup.open()
    return popup
