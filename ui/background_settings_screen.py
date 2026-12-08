from kivy.metrics import dp
import os
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from utils.helpers import (
    load_settings, save_settings, apply_background,
    create_styled_popup
)

class BackgroundChoiceMixin:
    """Hintergrundbilder an/aus und je Bereich wählen (Design-Seite)."""

    def load_background_switch(self):
        switch = self.ids.get('background_switch')
        if switch is None:
            return
        self._loading_background = True
        try:
            switch.active = bool(load_settings().get('background_enabled', True))
        finally:
            self._loading_background = False

    def on_background_toggle(self, value):
        if getattr(self, '_loading_background', False) is True:
            return
        settings = load_settings()
        settings['background_enabled'] = value
        save_settings(settings)
        for screen in self.manager.screens:
            apply_background(screen)

    def show_background_chooser(self, setting_key):
        content = BoxLayout(orientation='vertical', spacing=10)
        initial_path = os.path.abspath(".")
        filechooser = FileChooserListView(path=initial_path, filters=['*.png', '*.jpg', '*.jpeg', '*.bmp'])
        content.add_widget(filechooser)

        button_layout = BoxLayout(size_hint_y=None, height=dp(50), spacing=10)
        select_btn = Button(text="Auswählen")
        cancel_btn = Button(text="Abbrechen")
        button_layout.add_widget(select_btn)
        button_layout.add_widget(cancel_btn)
        content.add_widget(button_layout)

        popup = create_styled_popup(title="Hintergrundbild auswählen", content=content, size_hint=(0.9, 0.9))

        def select_file(instance):
            if filechooser.selection:
                selected_path = filechooser.selection[0]
                if os.path.isfile(selected_path):
                    settings = load_settings()
                    settings[setting_key] = selected_path
                    save_settings(settings)
                    popup.dismiss()
                    for screen in self.manager.screens:
                        apply_background(screen)
                else:
                    self.show_popup("Fehler", "Bitte eine Datei auswählen.")
            else:
                self.show_popup("Fehler", "Keine Datei ausgewählt.")

        select_btn.bind(on_press=select_file)
        cancel_btn.bind(on_press=popup.dismiss)
        popup.open()

    def show_popup(self, title, message):
        popup = create_styled_popup(title=title, content=Label(text=message), size_hint=(0.7, 0.5))
        popup.open()
