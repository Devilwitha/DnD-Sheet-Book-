from kivy.metrics import dp
import os
import sys
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import Screen
from kivy.uix.colorpicker import ColorPicker
from ui import theme
from ui.background_settings_screen import BackgroundChoiceMixin
from utils.helpers import (
    load_settings, save_settings, apply_background, apply_styles_to_widget,
    create_styled_popup
)

def _style_preview(**kwargs):
    """Antippbares Vorschaubild eines Bildstils."""
    from kivy.uix.behaviors import ButtonBehavior
    from kivy.uix.image import Image

    class StylePreview(ButtonBehavior, Image):
        pass

    return StylePreview(**kwargs)


class CustomizationSettingsScreen(BackgroundChoiceMixin, Screen):
    """
    Screen for managing UI customization settings.
    """
    def __init__(self, **kwargs):
        super(CustomizationSettingsScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()
        self._loading = False
        self._preview_queue = []

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)
        self.load_and_apply_settings()

    def load_and_apply_settings(self):
        settings = load_settings()
        self._loading = True
        try:
            self.ids.accent_switch.active = bool(settings.get('ui_accent_enabled', False))
            self.ids.corner_slider.value = settings.get('ui_corner_radius', theme.DEFAULT_CORNER)
            self.ids.corner_label.text = f"Eckenrundung: {int(self.ids.corner_slider.value)}"
        finally:
            self._loading = False
        self.build_preset_buttons(settings.get('ui_theme', theme.DEFAULT_PRESET))
        self.build_style_buttons(settings.get('portrait_style'))
        self.ids.transparency_slider.value = settings.get('button_transparency', 1.0)
        self.ids.transparency_label.text = f"Button Transparenz: {int(self.ids.transparency_slider.value * 100)}%"
        self.ids.transparency_switch.active = settings.get('transparency_enabled', True)
        self.ids.font_color_switch.active = settings.get('font_color_enabled', False)
        self.ids.popup_color_switch.active = settings.get('popup_color_enabled', False)
        self.ids.button_font_color_switch.active = settings.get('button_font_color_enabled', False)
        self.ids.button_bg_color_switch.active = settings.get('button_bg_color_enabled', False)
        self.load_background_switch()

    # ---------- Design: Farbschema, Akzentfarbe, Rundung ----------
    def build_preset_buttons(self, active):
        grid = self.ids.preset_grid
        grid.clear_widgets()
        for key, preset in theme.PRESETS.items():
            accent = theme.preset_accent(key)
            label = preset['label']
            button = Button(text=f'[b][u]{label}[/u][/b]' if key == active else label, markup=True,
                            size_hint_y=None, height=dp(56), font_size='16sp',
                            background_color=theme.tame(accent[:3], 0.85, 0.66) + (1,))
            button.bind(on_release=lambda _btn, k=key: self.select_preset(k))
            grid.add_widget(button)

    # ---------- Charakterbilder: Stil ----------
    PREVIEW_SEED = 'Vorschau'

    def build_style_buttons(self, active):
        """Je Stil ein Vorschaubild und eine Taste; die Bilder entstehen nacheinander, eins pro Bild."""
        from core import appearance
        active = active if active in appearance.STYLES else appearance.style()
        grid = self.ids.portrait_style_grid
        grid.clear_widgets()
        self._preview_queue = []
        for key in appearance.STYLES:
            label = appearance.STYLE_LABELS[key]
            cell = BoxLayout(orientation='vertical', spacing=dp(4), size_hint_y=None, height=dp(176))
            picture = _style_preview(fit_mode='contain', size_hint_y=None, height=dp(128))
            picture.bind(on_release=lambda _img, k=key: self.select_portrait_style(k))
            button = Button(text=f'[b][u]{label}[/u][/b]' if key == active else label, markup=True,
                            size_hint_y=None, height=dp(44), font_size='16sp')
            button.bind(on_release=lambda _btn, k=key: self.select_portrait_style(k))
            cell.add_widget(picture)
            cell.add_widget(button)
            grid.add_widget(cell)
            self._preview_queue.append((picture, key))
        Clock.schedule_once(self._next_preview, 0)

    def _next_preview(self, _dt=None):
        if not self._preview_queue:
            return
        picture, key = self._preview_queue.pop(0)
        from core import appearance
        from ui import avatar
        try:
            look = appearance.default_appearance('Mensch', self.PREVIEW_SEED)
            picture.texture = avatar.character_texture(look, 'Mensch', style=key)
        except Exception:  # Vorschau ist Beiwerk: ein Fehler darf die Einstellungen nicht blockieren
            pass
        if self._preview_queue:
            Clock.schedule_once(self._next_preview, 0)

    def select_portrait_style(self, key):
        from ui import avatar
        settings = load_settings()
        settings['portrait_style'] = avatar.apply_style(key)
        save_settings(settings)
        self.build_style_buttons(settings['portrait_style'])

    def _apply_design(self, settings):
        save_settings(settings)
        theme.apply_settings(settings)

    def select_preset(self, key):
        settings = load_settings()
        settings['ui_theme'] = key
        self._apply_design(settings)
        self.build_preset_buttons(key)

    def on_accent_toggle(self, value):
        if self._loading:
            return
        settings = load_settings()
        settings['ui_accent_enabled'] = bool(value)
        self._apply_design(settings)

    def on_corner_change(self, value):
        self.ids.corner_label.text = f"Eckenrundung: {int(value)}"
        if self._loading:
            return
        settings = load_settings()
        if settings.get('ui_corner_radius') == int(value):
            return
        settings['ui_corner_radius'] = int(value)
        self._apply_design(settings)

    def reset_design(self):
        settings = load_settings()
        settings.update(ui_theme=theme.DEFAULT_PRESET, ui_accent_enabled=False, ui_corner_radius=theme.DEFAULT_CORNER)
        self._apply_design(settings)
        self.load_and_apply_settings()

    def on_transparency_change(self, value):
        settings = load_settings()
        settings['button_transparency'] = value
        save_settings(settings)
        self.ids.transparency_label.text = f"Button Transparenz: {int(value * 100)}%"
        apply_styles_to_widget(self.manager)

    def on_transparency_toggle(self, value):
        settings = load_settings()
        settings['transparency_enabled'] = value
        save_settings(settings)
        apply_styles_to_widget(self.manager)

    def on_font_color_toggle(self, value):
        settings = load_settings()
        settings['font_color_enabled'] = value
        save_settings(settings)
        apply_styles_to_widget(self.manager)

    def on_popup_color_toggle(self, value):
        settings = load_settings()
        settings['popup_color_enabled'] = value
        save_settings(settings)

    def on_button_font_color_toggle(self, value):
        settings = load_settings()
        settings['button_font_color_enabled'] = value
        save_settings(settings)
        apply_styles_to_widget(self.manager)

    def on_button_bg_color_toggle(self, value):
        settings = load_settings()
        settings['button_bg_color_enabled'] = value
        save_settings(settings)
        apply_styles_to_widget(self.manager)

    def show_color_picker(self, setting_type):
        settings = load_settings()
        key = f'custom_{setting_type}_color'
        initial_color = settings.get(key, [1, 1, 1, 1])
        color_picker = ColorPicker(color=initial_color)
        content = BoxLayout(orientation='vertical', spacing=10)
        content.add_widget(color_picker)
        save_btn = Button(text="Speichern", size_hint_y=None, height=dp(48))
        content.add_widget(save_btn)
        popup = create_styled_popup(title="Farbe auswählen", content=content, size_hint=(0.8, 0.8))
        def save_color(instance):
            new_color = color_picker.color
            settings[key] = list(new_color)
            if setting_type == 'ui_accent':
                settings['ui_accent_enabled'] = True
                self._apply_design(settings)
                self._loading = True
                self.ids.accent_switch.active = True
                self._loading = False
            else:
                save_settings(settings)
            if setting_type in ['font', 'button_font', 'button_bg']:
                apply_styles_to_widget(self.manager)
            popup.dismiss()
        save_btn.bind(on_press=save_color)
        popup.open()

    def show_popup(self, title, message):
        popup = create_styled_popup(title=title, content=Label(text=message), size_hint=(0.7, 0.5))
        popup.open()

    def go_back(self):
        self.app.go_back_screen()
