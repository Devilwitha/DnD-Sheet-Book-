from kivy.uix.screenmanager import Screen
from kivy.app import App
from pathlib import Path
from utils.helpers import apply_background, apply_styles_to_widget, resource_path


def export_logs():
    """Diagnose-ZIP erstellen; auf Android speichern lassen, sonst den Pfad kopieren."""
    from utils.diagnostics import export_diagnostics, record_error
    from kivy.utils import platform
    try:
        path = export_diagnostics()
        try:
            _send_report()
        except Exception as error:
            record_error('crash_report_send', error)
        if platform == 'android':
            from utils.android_export import save_document
            save_document(path, _export_done)
        else:
            from kivy.core.clipboard import Clipboard
            Clipboard.copy(path)
            _export_done('Diagnose-ZIP erstellt. Der Dateipfad wurde kopiert:\n' + path)
    except Exception as error:
        record_error('export_logs', error)
        _export_done('Diagnose konnte nicht exportiert werden.')


def _send_report():
    """Mit „Fehlerberichte senden“ (Optionen) die Logs zusätzlich an den Relay-Server schicken."""
    from utils import crash_report
    from utils.helpers import load_settings
    if not crash_report.enabled(load_settings()):
        return False
    meta, url = crash_report.gather_meta(), crash_report.report_url()

    def done(answer, error):
        if error is not None:
            _export_done('Fehlerbericht konnte nicht gesendet werden. Bitte später erneut versuchen.', 'Fehlerbericht')
        elif answer and answer.get('issue'):
            _export_done('Fehlerbericht gesendet. Danke!', 'Fehlerbericht')
        elif answer:
            _export_done('Keine Fehler in den Logs, es gab nichts zu melden.', 'Fehlerbericht')
    crash_report.run_in_background(lambda: crash_report.report_now(meta, url), done)
    return True


def _export_done(message, title='Diagnose'):
    from kivy.metrics import dp
    from kivy.uix.label import Label
    from utils.helpers import create_styled_popup
    label = Label(text=message, halign='center', valign='middle', font_size='16sp')
    label.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(12), None)))
    create_styled_popup(title, label, size_hint=(0.9, None), height=dp(260)).open()


class VersionScreen(Screen):
    """Über die App: Version, Mitwirkende und Lizenzen."""
    def __init__(self, **kwargs):
        super(VersionScreen, self).__init__(**kwargs)
        self.app = App.get_running_app()

    def on_pre_enter(self, *args):
        apply_background(self)
        apply_styles_to_widget(self)
        info = self.get_version_info()
        version, _, credits = info.partition('\n\n')
        self.ids.version_label.text = version.strip()
        credits_label = getattr(self.ids, 'credits_label', None)
        if credits_label is not None:
            credits_label.text = credits.strip()

    def get_version_info(self):
        """Read the release version and bundled project attribution."""
        try:
            version_path = Path(resource_path("version.txt"))
            info = version_path.read_text(encoding="utf-8").strip()
            credits_path = version_path.with_name("CREDITS.txt")
            if credits_path.is_file():
                info += "\n\n" + credits_path.read_text(encoding="utf-8").strip()
            return info
        except FileNotFoundError:
            return "version.txt nicht gefunden"
        except Exception as e:
            return f"Fehler: {e}"

    def go_back(self):
        self.app.go_back_screen()

    def export_logs(self):
        export_logs()
