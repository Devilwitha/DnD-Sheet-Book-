"""Charakterbogen › Als PDF: Bogen im Hintergrund erzeugen, dann speichern und öffnen wie das Handbuch.

Windows-PC: Kopie unter Dokumente\\DnD Lokal, danach mit dem Standardprogramm öffnen.
Android: Speicherort im Systemdialog wählen, danach öffnet die PDF-App die Datei.
"""
import copy
import threading
from pathlib import Path

LABEL = 'Charakterbogen'
_busy = threading.Event()


def build(character, version='', folder=None):
    """Schreibt das PDF in den Datenordner der App (Unterordner sheets) und gibt den Pfad zurück."""
    from core.sheet_export import file_name
    from utils.paths import user_data_dir
    from utils.sheet_pdf import build_sheet
    target_dir = Path(folder) if folder else Path(user_data_dir()) / 'sheets'
    target_dir.mkdir(parents=True, exist_ok=True)
    return build_sheet(character, target_dir / file_name(character), version)


def export_sheet(character, version=''):
    """Erzeugt den Bogen einer Kopie des Helden (er ändert sich unterwegs nicht) und übergibt ihn an deliver().
    Ein zweiter Tipp, während das PDF noch entsteht, wird ignoriert."""
    from kivy.clock import Clock
    from ui.manual_export import _message, deliver
    if character is None or _busy.is_set():
        return
    snapshot = copy.deepcopy(character)
    waiting = _message(LABEL, 'Der Charakterbogen wird erstellt …')
    _busy.set()

    def work():
        try:
            path = build(snapshot, version)
        except Exception as error:
            from utils.diagnostics import record_error
            record_error('sheet_pdf', error)
            Clock.schedule_once(lambda dt: (_busy.clear(), waiting.dismiss(),
                                            _message(LABEL, 'Der Charakterbogen konnte nicht erstellt werden.')))
            return

        def done(_dt):
            _busy.clear()
            waiting.dismiss()
            try:
                deliver(path, label=LABEL)
            except Exception as error:
                from utils.diagnostics import record_error
                record_error('sheet_open', error)
                _message(LABEL, 'Der Charakterbogen konnte nicht gespeichert werden.')
        Clock.schedule_once(done)
    threading.Thread(target=work, daemon=True).start()
