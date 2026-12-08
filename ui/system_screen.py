from kivy.metrics import dp
import os
import sys

from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.screenmanager import Screen
from kivy.clock import Clock
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout

from utils.helpers import (
    apply_styles_to_widget, apply_background, create_styled_popup,
    load_settings, save_settings
)
from utils import wifi


def device_features():
    """Was auf diesem Gerät angeboten wird (sys.platform ist auch auf Android 'linux')."""
    from kivy.utils import platform
    from utils.app_update import update_kind
    linux_desktop = platform == 'linux'
    return {
        'keyboard': platform not in ('android', 'ios'),
        'update': update_kind() is not None,
        'restart_app': platform != 'android',
        'wifi': linux_desktop,
        'restart': linux_desktop,
        'shutdown': linux_desktop,
    }


class SystemActionsMixin:
    """Aktionen für Tastatur, Updates, Neustart, Herunterfahren und WLAN (Optionen und Systemseite)."""

    def go_to_screen(self, screen_name):
        self.app.change_screen(screen_name)

    def go_back(self):
        self.app.go_back_screen()

    def load_keyboard_switch(self, switch):
        """Schalter auf den gespeicherten Wert setzen, ohne die Änderung erneut zu melden."""
        self._loading_keyboard = True
        try:
            switch.active = bool(load_settings().get('keyboard_enabled', sys.platform.startswith('linux')))
        finally:
            self._loading_keyboard = False

    def open_wifi_settings(self):
        self.show_wifi_popup()

    def toggle_keyboard(self, value):
        if getattr(self, '_loading_keyboard', False) is True:
            return
        settings = load_settings()
        settings['keyboard_enabled'] = value
        save_settings(settings)
        try:
            from kivy.config import Config
            from kivy.core.window import Window
            if value:
                Config.set('kivy', 'keyboard_mode', 'dock')
                Config.set('kivy', 'keyboard_height', '600')
            else:
                Config.set('kivy', 'keyboard_mode', '')
            try:
                Window.release_all_keyboards()
            except Exception:
                pass
        except Exception:
            pass

        self.show_popup("Hinweis", "Die Änderung an der Bildschirmtastatur wurde angewendet (falls unterstützt).")

    @staticmethod
    def _wrapped_label(text):
        label = Label(text=text, halign='center', valign='middle', font_size='17sp')
        label.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(12), None)))
        return label

    def _confirm(self, title, question, on_yes, yes_text='Ja'):
        """Rückfrage mit zwei gleich großen Knöpfen; Text bricht auf schmalen Bildschirmen um."""
        content = BoxLayout(orientation='vertical', padding=dp(8), spacing=dp(12))
        content.add_widget(self._wrapped_label(question))
        btn_layout = BoxLayout(spacing=dp(10), size_hint_y=None, height=dp(52))
        no_btn = Button(text="Abbrechen", font_size='17sp',
                        on_press=lambda x: self.confirmation_popup.dismiss())
        yes_btn = Button(text=yes_text, font_size='17sp', on_press=on_yes)
        btn_layout.add_widget(no_btn)
        btn_layout.add_widget(yes_btn)
        content.add_widget(btn_layout)
        apply_styles_to_widget(content)
        self.confirmation_popup = create_styled_popup(title=title, content=content, size_hint=(0.9, None),
                                                      height=dp(240))
        self.confirmation_popup.open()
        return self.confirmation_popup

    def shutdown_system(self):
        return self._confirm("Gerät ausschalten", 'Das System wirklich herunterfahren?', self.do_shutdown,
                             'Ausschalten')

    def do_shutdown(self, instance):
        self.confirmation_popup.dismiss()
        try:
            if sys.platform == "win32":
                os.system("shutdown /s /t 1")
            elif sys.platform.startswith('linux'):
                os.system("shutdown now")
            else:
                self.show_popup("Nicht unterstützt", f"Herunterfahren wird auf '{sys.platform}' nicht unterstützt.")
        except Exception as e:
            self.show_popup("Fehler", f"Fehler beim Herunterfahren:\n{e}")

    def show_popup(self, title, message):
        popup = create_styled_popup(title=title, content=self._wrapped_label(message), size_hint=(0.9, None),
                                    height=dp(220))
        popup.open()

    def update_app(self):
        """Lädt das neueste GitHub-Release, installiert es und startet die App neu."""
        from ui.update_dialog import start_update
        if not start_update():
            self.show_popup("Update", "Für diese Installation gibt es kein automatisches Update.\n"
                                      "Bitte die neue Version von GitHub herunterladen.")

    def restart_app_popup(self):
        return self._confirm("App neu starten", 'Die App wirklich neu starten?', self.do_restart, 'Neu starten')

    def do_restart(self, instance):
        self.confirmation_popup.dismiss()
        os.execv(sys.executable, ['python'] + sys.argv)

    def restart_system(self):
        return self._confirm("Gerät neu starten", 'Das ganze System wirklich neu starten?', self.do_restart_system,
                             'Neu starten')

    def do_restart_system(self, instance):
        self.confirmation_popup.dismiss()
        try:
            if sys.platform.startswith('linux'):
                os.system("sudo reboot now")
            else:
                self.show_popup("Nicht unterstützt", f"Neustart wird auf '{sys.platform}' nicht unterstützt.")
        except Exception as e:
            self.show_popup("Fehler", f"Fehler beim Neustarten:\n{e}")

    # ------------------------------------------------------------------
    # WiFi (all nmcli work runs in background threads; UI updates are
    # scheduled onto the main thread with Clock.schedule_once)
    # ------------------------------------------------------------------
    def _to_ui(self, func, *args):
        Clock.schedule_once(lambda dt: func(*args), 0)

    def show_wifi_popup(self):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        content.add_widget(Label(text='Wifi Status'))
        self.wifi_status_label = Label(text='SSID: ...\nSignal: ...')
        content.add_widget(self.wifi_status_label)
        refresh_button = Button(text="Refresh Status", size_hint_y=None, height=dp(50), on_press=self.refresh_wifi_status)
        content.add_widget(refresh_button)
        scan_button = Button(text="Scan for networks", size_hint_y=None, height=dp(50), on_press=self.scan_for_wifi)
        content.add_widget(scan_button)
        close_button = Button(text="Schließen", size_hint_y=None, height=dp(50))
        self.wifi_popup = create_styled_popup(title="WLAN-Einstellungen", content=content, size_hint=(0.8, 0.8))
        close_button.bind(on_press=self.wifi_popup.dismiss)
        content.add_widget(close_button)
        self.wifi_popup.open()
        self.refresh_wifi_status(None)

    def refresh_wifi_status(self, instance):
        if hasattr(self, 'wifi_status_label'):
            self.wifi_status_label.text = 'SSID: ...\nSignal: ...'
        wifi.run_in_background(
            wifi.get_status,
            lambda result, error: self._to_ui(self._apply_wifi_status, result, error))

    def _apply_wifi_status(self, result, error):
        label = getattr(self, 'wifi_status_label', None)
        if label is None:
            return
        if error:
            label.text = f'SSID: -\nSignal: {error}'
            return
        ssid, signal = result
        if ssid is None:
            label.text = 'SSID: Not Connected\nSignal: 0%'
        elif signal is None:
            label.text = f'SSID: {ssid}\nSignal: N/A'
        else:
            label.text = f'SSID: {ssid}\nSignal: {signal}%'

    def scan_for_wifi(self, instance):
        if not sys.platform.startswith('linux'):
            self.show_popup("Error", "WiFi scanning is only available on Linux.")
            return
        self._scan_progress = create_styled_popup(
            title="WiFi", content=Label(text="Scanning..."), size_hint=(0.6, 0.4))
        self._scan_progress.open()
        wifi.run_in_background(
            wifi.scan,
            lambda result, error: self._to_ui(self._show_scan_results, result, error))

    def _show_scan_results(self, networks, error):
        progress = getattr(self, '_scan_progress', None)
        if progress is not None:
            progress.dismiss()
        if error:
            self.show_popup("Error", f"Could not scan for WiFi networks.\n{error}")
            return
        content = BoxLayout(orientation='vertical', spacing=10)
        scroll = ScrollView()
        grid = GridLayout(cols=1, spacing=10, size_hint_y=None)
        grid.bind(minimum_height=grid.setter('height'))
        for ssid, signal in networks:
            btn = Button(text=f"{ssid} ({signal}%)", size_hint_y=None, height=dp(48),
                         on_press=lambda x, ssid=ssid: self._prompt_for_password(ssid))
            grid.add_widget(btn)
        scroll.add_widget(grid)
        content.add_widget(scroll)
        close_button = Button(text="Schließen", size_hint_y=None, height=dp(50))
        scan_popup = create_styled_popup(title="Available Networks", content=content, size_hint=(0.8, 0.8))
        close_button.bind(on_press=scan_popup.dismiss)
        content.add_widget(close_button)
        scan_popup.open()

    def _prompt_for_password(self, ssid):
        content = BoxLayout(orientation='vertical', padding=10, spacing=10)
        content.add_widget(Label(text=f"Enter password for {ssid}"))
        password_input = TextInput(multiline=False, password=True)
        content.add_widget(password_input)
        connect_button = Button(text="Connect")
        cancel_button = Button(text="Abbrechen")
        button_layout = BoxLayout(spacing=10, size_hint_y=None, height=dp(50))
        button_layout.add_widget(connect_button)
        button_layout.add_widget(cancel_button)
        content.add_widget(button_layout)
        password_popup = create_styled_popup(title="Password", content=content, size_hint=(0.7, 0.5))

        def connect(instance):
            password = password_input.text
            password_input.text = ''
            password_popup.dismiss()
            self._connect_to_wifi(ssid, password)

        connect_button.bind(on_press=connect)
        cancel_button.bind(on_press=password_popup.dismiss)
        password_popup.open()

    def _connect_to_wifi(self, ssid, password):
        wifi.run_in_background(
            wifi.connect,
            lambda result, error: self._to_ui(self._on_wifi_connected, ssid, error),
            ssid, password)

    def _on_wifi_connected(self, ssid, error):
        if error:
            self.show_popup("Error", f"Failed to connect to {ssid}.\n{error}")
            return
        self.show_popup("Success", f"Successfully connected to {ssid}")
        self.refresh_wifi_status(None)


class SystemScreen(SystemActionsMixin, Screen):
    """Ältere Systemseite; die Optionen bieten dieselben Aktionen direkt an."""
    def __init__(self, **kwargs):
        super(SystemScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)
        self.load_keyboard_switch(self.ids.keyboard_switch)
        features = device_features()
        visibility = {
            'shutdown_button': features['shutdown'],
            'restart_button': features['restart'],
            'wifi_button': features['wifi'],
            'update_button': features['update'],
            'restart_app_button': features['restart_app'],
        }
        for btn_id, visible in visibility.items():
            button = self.ids.get(btn_id)
            if button:
                button.size_hint_y = None
                button.height = dp(56) if visible else 0
                button.opacity = 1 if visible else 0
                button.disabled = not visible
