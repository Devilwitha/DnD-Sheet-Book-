"""Update-Dialog der Android-App: GitHub-Release prüfen, laden, installieren."""
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView

from utils import app_update
from utils.helpers import apply_styles_to_widget, create_styled_popup
from utils.paths import get_user_saves_dir

APK_NAME = 'update.apk'


def _mb(size):
    return f'{size / (1024 * 1024):.1f} MB'


def _label(text, **kwargs):
    label = Label(text=text, halign='center', valign='middle', **kwargs)
    label.bind(size=lambda inst, size: setattr(inst, 'text_size', (size[0], None)))
    return label


def _record(event, error):
    try:
        from utils.diagnostics import record_error
        record_error(event, error)
    except Exception:
        pass


class AndroidUpdateDialog:
    """Führt durch Prüfen, Herunterladen und Installieren eines Updates."""

    def __init__(self):
        self.popup = None
        self.busy = False
        self.info = None
        self.cancel_event = None
        self.progress_bar = None
        self.status_label = None
        self._progress = (0, 0)
        self._progress_scheduled = False

    # -- Anzeige ---------------------------------------------------------
    def _open(self, title, content, closable=True):
        if self.popup is not None:
            self.popup.dismiss()
        apply_styles_to_widget(content)
        self.popup = create_styled_popup(title=title, content=content, size_hint=(0.9, 0.6),
                                         auto_dismiss=closable)
        self.popup.open()

    def _close(self, *_args):
        if self.popup is not None:
            self.popup.dismiss()
            self.popup = None

    def _buttons(self, *specs):
        row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(10))
        for text, callback in specs:
            row.add_widget(Button(text=text, font_size='18sp', on_release=callback))
        return row

    def _message(self, text, extra_buttons=()):
        self.busy = False
        content = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        content.add_widget(_label(text))
        content.add_widget(self._buttons(*extra_buttons, ('Schließen', self._close)))
        self._open('Update', content)

    # -- Ablauf ----------------------------------------------------------
    def start(self):
        if self.busy:
            return
        self.busy = True
        content = BoxLayout(orientation='vertical', padding=dp(10))
        content.add_widget(_label('Suche nach Updates …'))
        self._open('Update', content, closable=False)
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self):
        info, error = None, None
        try:
            info = app_update.check_for_update()
        except app_update.UpdateError as e:
            error = str(e)
        except Exception as e:
            _record('update_check', e)
            error = 'Unerwarteter Fehler bei der Update-Prüfung.'
        Clock.schedule_once(lambda dt: self._on_checked(info, error))

    def _on_checked(self, info, error):
        if error:
            self._message(error)
            return
        if info is None:
            self._message(f'Die App ist aktuell.\nVersion {app_update.current_version()}')
            return
        self.info = info
        size = f'\nGröße: {_mb(info["size"])}' if info['size'] else ''
        content = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        content.add_widget(_label(
            f'Version {info["version"]} ist verfügbar.\n'
            f'Installiert: {app_update.current_version()}{size}',
            size_hint_y=None, height=dp(90)))
        if info['notes']:
            notes = Label(text=info['notes'][:2000], size_hint_y=None, halign='left', valign='top')
            notes.bind(width=lambda inst, w: setattr(inst, 'text_size', (w, None)),
                       texture_size=lambda inst, ts: setattr(inst, 'height', ts[1]))
            scroll = ScrollView()
            scroll.add_widget(notes)
            content.add_widget(scroll)
        content.add_widget(self._buttons(('Installieren', self._begin_download), ('Später', self._finish)))
        self._open('Update verfügbar', content, closable=False)

    def _finish(self, *_args):
        self.busy = False
        self._close()

    def _begin_download(self, *_args):
        from utils import android_install
        try:
            allowed = android_install.can_request_installs()
        except Exception as e:
            _record('update_permission', e)
            allowed = True  # Android fragt bei der Installation selbst nach
        if not allowed:
            self._message(
                'Android muss einmalig erlauben, dass diese App Updates installiert.\n\n'
                'Tippe auf "Einstellungen", aktiviere "Dieser Quelle vertrauen", '
                'kehre zurück und tippe erneut auf "Nach Updates suchen".',
                extra_buttons=[('Einstellungen', self._open_permission_settings)])
            return

        content = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        self.status_label = _label('Lade Update …')
        self.progress_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(30))
        content.add_widget(self.status_label)
        content.add_widget(self.progress_bar)
        content.add_widget(self._buttons(('Abbrechen', self._cancel_download)))
        self._open('Update wird geladen', content, closable=False)

        self.cancel_event = threading.Event()
        threading.Thread(target=self._download_worker, args=(self.info, self.cancel_event),
                         daemon=True).start()

    def _open_permission_settings(self, *_args):
        self._close()
        try:
            from utils import android_install
            android_install.open_install_permission_settings()
        except Exception as e:
            _record('update_settings', e)
            self._message('Die Einstellungen konnten nicht geöffnet werden.')

    def _cancel_download(self, *_args):
        if self.cancel_event is not None:
            self.cancel_event.set()

    def _download_worker(self, info, cancel_event):
        target = os.path.join(get_user_saves_dir('temp'), APK_NAME)
        try:
            app_update.download(info['url'], target, info['size'],
                                progress=self._on_progress, cancel_event=cancel_event)
        except app_update.UpdateCancelled:
            Clock.schedule_once(lambda dt: self._finish())
            return
        except app_update.UpdateError as e:
            message = str(e)
            Clock.schedule_once(lambda dt: self._message(message))
            return
        except Exception as e:
            _record('update_download', e)
            Clock.schedule_once(lambda dt: self._message('Download fehlgeschlagen.'))
            return
        Clock.schedule_once(lambda dt: self._install(target))

    def _on_progress(self, loaded, total):
        # Aus dem Download-Thread: nur den letzten Stand an die Oberfläche geben
        self._progress = (loaded, total)
        if not self._progress_scheduled:
            self._progress_scheduled = True
            Clock.schedule_once(self._show_progress, 0.1)

    def _show_progress(self, _dt):
        self._progress_scheduled = False
        loaded, total = self._progress
        if self.status_label is None or self.progress_bar is None:
            return
        if total:
            self.progress_bar.value = min(100, loaded * 100 / total)
            self.status_label.text = f'Lade Update … {_mb(loaded)} von {_mb(total)}'
        else:
            self.status_label.text = f'Lade Update … {_mb(loaded)}'

    def _install(self, path):
        from utils import android_install
        if self.status_label is not None:
            self.status_label.text = 'Installation wird vorbereitet …'
        try:
            android_install.install_apk(path, self._on_install_status)
        except Exception as e:
            _record('update_install', e)
            page = (self.info or {}).get('page')
            buttons = [('Download-Seite', lambda *_: self._open_page(page))] if page else []
            self._message('Die Installation konnte nicht gestartet werden.\n'
                          'Das Update kann auch über die Download-Seite installiert werden.',
                          extra_buttons=buttons)
        finally:
            try:
                os.remove(path)  # die Installationssitzung hat bereits eine eigene Kopie
            except OSError:
                pass

    def _open_page(self, url):
        self._close()
        try:
            from utils import android_install
            android_install.open_url(url)
        except Exception as e:
            _record('update_open_page', e)

    def _on_install_status(self, text, finished):
        if finished:
            self._message(text)
        else:
            # Android zeigt jetzt den eigenen Dialog; bei Erfolg wird die App ersetzt.
            self.busy = False
            self._close()


_dialog = None


def start_android_update():
    global _dialog
    if _dialog is None:
        _dialog = AndroidUpdateDialog()
    _dialog.start()
