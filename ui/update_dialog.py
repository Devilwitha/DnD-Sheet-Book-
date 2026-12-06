"""Update-Dialog: GitHub-Release prüfen, laden, installieren und neu starten.

Android ersetzt die App über den PackageInstaller. Das Windows-Paket und
Quellinstallationen (Linux/Raspberry Pi) aktualisieren sich über
utils/self_update.py und starten danach neu.
"""
import os
import threading

from kivy.app import App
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

DOWNLOAD_NAMES = {'android': 'update.apk', 'windows': 'update-windows.zip', 'source': 'update-source.tar.gz'}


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


class UpdateDialog:
    """Führt durch Prüfen, Herunterladen, Installieren und Neustarten."""

    def __init__(self, kind):
        self.kind = kind
        self.popup = None
        self.busy = False
        self.info = None
        self.cancel_event = None
        self.progress_bar = None
        self.status_label = None
        self._progress = (0, 0)
        self._progress_scheduled = False
        self._downloading = False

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
            info = app_update.check_for_update(asset_suffix=app_update.ASSET_SUFFIXES[self.kind])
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
        if self.kind == 'android' and not self._android_may_install():
            return
        if self.kind == 'source':
            from utils import self_update
            if self_update.is_git_checkout():
                # git holt den Release-Stand selbst; kein Archiv nötig
                self._show_installing()
                threading.Thread(target=self._source_worker, args=(self.info, None), daemon=True).start()
                return

        content = BoxLayout(orientation='vertical', padding=dp(10), spacing=dp(10))
        self.status_label = _label('Lade Update …')
        content.add_widget(self.status_label)
        try:
            # Ein Fehler im Design des Balkens darf das Update nie verhindern: Das Update ist
            # der Weg, genau solche Fehler zu beheben. Ohne Balken zeigt der Text den Fortschritt.
            self.progress_bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(30))
            content.add_widget(self.progress_bar)
        except Exception as e:
            _record('update_progress_bar', e)
            self.progress_bar = None
        content.add_widget(self._buttons(('Abbrechen', self._cancel_download)))
        self._open('Update wird geladen', content, closable=False)

        self.cancel_event = threading.Event()
        self._downloading = True
        threading.Thread(target=self._download_worker, args=(self.info, self.cancel_event),
                         daemon=True).start()

    def _android_may_install(self):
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
        return allowed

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
        try:
            target = os.path.join(get_user_saves_dir('temp'), DOWNLOAD_NAMES[self.kind])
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
        finally:
            # Späte Fortschrittsmeldungen dürfen die folgenden Hinweise nicht überschreiben
            self._downloading = False
        if self.kind == 'android':
            Clock.schedule_once(lambda dt: self._install(target))
        elif self.kind == 'windows':
            Clock.schedule_once(lambda dt: self._show_installing())
            self._windows_worker(target)
        else:
            Clock.schedule_once(lambda dt: self._show_installing())
            self._source_worker(info, target)

    def _on_progress(self, loaded, total):
        # Aus dem Download-Thread: nur den letzten Stand an die Oberfläche geben
        self._progress = (loaded, total)
        if not self._progress_scheduled:
            self._progress_scheduled = True
            Clock.schedule_once(self._show_progress, 0.1)

    def _show_progress(self, _dt):
        self._progress_scheduled = False
        loaded, total = self._progress
        if self.status_label is None or not self._downloading:
            return
        if total:
            if self.progress_bar is not None:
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

    # -- Windows-Paket und Quellinstallation ------------------------------
    def _show_installing(self, text='Update wird installiert …'):
        content = BoxLayout(orientation='vertical', padding=dp(10))
        self.status_label = _label(text)
        self.progress_bar = None
        content.add_widget(self.status_label)
        self._open('Update', content, closable=False)

    def _fail(self, error, event):
        if isinstance(error, app_update.UpdateError):
            message = str(error)
        else:
            _record(event, error)
            message = 'Das Update konnte nicht installiert werden.'
        page = (self.info or {}).get('page')
        buttons = [('Download-Seite', lambda *_: self._open_page(page))] if page else []
        Clock.schedule_once(lambda dt: self._message(message, extra_buttons=buttons))

    def _windows_worker(self, zip_path):
        from utils import self_update
        try:
            script = self_update.prepare_windows_update(zip_path)
        except Exception as e:
            self._fail(e, 'update_windows')
            return
        finally:
            try:
                os.remove(zip_path)
            except OSError:
                pass
        Clock.schedule_once(lambda dt: self._windows_restart(script))

    def _windows_restart(self, script):
        from utils import self_update
        try:
            self_update.launch_windows_update(script)
        except Exception as e:
            self._fail(e, 'update_windows_launch')
            return
        self._show_installing('Update wird installiert.\nDie App startet gleich neu …')
        Clock.schedule_once(lambda dt: _quit_app(), 1.5)

    def _source_worker(self, info, archive):
        from utils import self_update
        try:
            if archive is None:
                self_update.update_git_checkout(info['tag'])
            else:
                self_update.extract_source_archive(archive)
            Clock.schedule_once(lambda dt: self._set_status('Python-Pakete werden aktualisiert …'))
            hint = self_update.install_requirements()
        except Exception as e:
            self._fail(e, 'update_source')
            return
        finally:
            if archive is not None:
                try:
                    os.remove(archive)
                except OSError:
                    pass
        Clock.schedule_once(lambda dt: self._source_restart(info, hint))

    def _set_status(self, text):
        if self.status_label is not None:
            self.status_label.text = text

    def _source_restart(self, info, hint):
        text = f'Version {info["version"]} ist installiert.\nDie App startet neu …'
        if hint:
            text += f'\n\n{hint}'
        self._show_installing(text)
        Clock.schedule_once(lambda dt: _restart_app(), 4 if hint else 1.5)


def _quit_app():
    """Beendet die App, damit das Windows-Skript die Dateien ersetzen kann."""
    app = App.get_running_app()
    try:
        if app is not None:
            app.stop()
    finally:
        Clock.schedule_once(lambda dt: os._exit(0), 1.0)


def _restart_app():
    from utils import self_update
    app = App.get_running_app()
    try:
        if app is not None:
            app.on_stop()  # Einstellungen und Sitzungen sichern wie beim Beenden
    except Exception as e:
        _record('update_restart_stop', e)
    self_update.restart_app()


_dialogs = {}


def start_update():
    """Startet die Update-Suche für die laufende Installationsart."""
    kind = app_update.update_kind()
    if kind is None:
        return False
    if kind not in _dialogs:
        _dialogs[kind] = UpdateDialog(kind)
    _dialogs[kind].start()
    return True


def start_android_update():
    start_update()
