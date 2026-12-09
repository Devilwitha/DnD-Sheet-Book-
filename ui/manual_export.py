"""Optionen › Handbuch: Handbuch-PDF erzeugen, speichern und öffnen.

Windows-PC (und andere Desktops): Kopie unter Dokumente\\DnD Lokal, danach mit dem Standardprogramm öffnen.
Android: Speicherort im Systemdialog wählen (z. B. Downloads), danach öffnet die PDF-App die Datei.
"""
import os
import shutil
import sys
import threading
from pathlib import Path

FOLDER = 'DnD Lokal'
_busy = threading.Event()


def documents_dir():
    """Ordner „Dokumente“ des Benutzers (unter Windows auch, wenn er umgeleitet ist), sonst der Benutzerordner."""
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes
            buffer = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buffer) == 0 and buffer.value:
                return Path(buffer.value)
        except Exception:
            pass
    home = Path.home()
    for name in ('Documents', 'Dokumente'):
        if (home / name).is_dir():
            return home / name
    return home


def save_copy(source, folder=None):
    """Kopiert das PDF in den Ordner „DnD Lokal“ unter Dokumente; gibt den neuen Pfad zurück."""
    target_dir = Path(folder) if folder else documents_dir() / FOLDER
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / Path(source).name
    shutil.copyfile(source, target)
    return target


def open_file(path):
    """Datei mit dem Standardprogramm des Systems öffnen."""
    path = str(path)
    if sys.platform == 'win32':
        os.startfile(path)  # noqa: S606 - eigene, gerade geschriebene Datei
    elif sys.platform == 'darwin':
        import subprocess
        subprocess.Popen(['open', path])
    else:
        import subprocess
        subprocess.Popen(['xdg-open', path])


def _message(title, text):
    from kivy.metrics import dp
    from kivy.uix.label import Label
    from utils.helpers import create_styled_popup
    label = Label(text=text, halign='center', valign='middle', font_size='16sp')
    label.bind(size=lambda w, s: setattr(w, 'text_size', (s[0] - dp(12), None)))
    popup = create_styled_popup(title, label, size_hint=(0.9, None), height=dp(260))
    popup.open()
    return popup


def deliver(path, platform=None, notify=None, label='Handbuch'):
    """Fertiges PDF speichern und öffnen; notify(text) bekommt das Ergebnis für den Nutzer.
    ``label`` nennt in den Meldungen, was gespeichert wurde (Handbuch, Charakterbogen)."""
    if platform is None:
        from kivy.utils import platform
    notify = notify or (lambda text: _message(label, text))
    if platform == 'android':
        from utils.android_export import save_document
        save_document(str(path), notify, mime='application/pdf',
                      saved_text=f'{label} gespeichert.', open_after=True)
        return None
    target = save_copy(path)
    try:
        open_file(target)
        notify(f'{label} gespeichert und geöffnet:\n{target}')
    except Exception:
        notify(f'{label} gespeichert:\n{target}\n\nÖffne die Datei mit einem PDF-Programm.')
    return target


def open_manual(version=''):
    """Erzeugt das Handbuch im Hintergrund (beim ersten Mal ein paar Sekunden) und übergibt es an deliver().
    Ein zweiter Tipp, während es noch entsteht, wird ignoriert."""
    from kivy.clock import Clock
    if _busy.is_set():
        return
    waiting = _message('Handbuch', 'Das Handbuch wird erstellt …')
    _busy.set()

    def work():
        try:
            from utils.manual_pdf import cached_manual
            path = cached_manual(version)
        except Exception as error:
            from utils.diagnostics import record_error
            record_error('manual_pdf', error)
            Clock.schedule_once(lambda dt: (_busy.clear(), waiting.dismiss(),
                                            _message('Handbuch', 'Das Handbuch konnte nicht erstellt werden.')))
            return

        def done(_dt):
            _busy.clear()
            waiting.dismiss()
            try:
                deliver(path)
            except Exception as error:
                from utils.diagnostics import record_error
                record_error('manual_open', error)
                _message('Handbuch', 'Das Handbuch konnte nicht gespeichert werden.')
        Clock.schedule_once(done)
    threading.Thread(target=work, daemon=True).start()
