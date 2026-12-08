"""User-selected document export through Android SAF, without storage permission."""
from pathlib import Path

_pending = None
REQUEST = 5403


def save_document(path, completed, mime='application/zip', saved_text='Diagnose-ZIP gespeichert.',
                  open_after=False):
    """Speicherort im Systemdialog wählen lassen und die Datei dorthin kopieren.

    open_after=True öffnet die gespeicherte Datei danach mit einer passenden App (z. B. PDF-Betrachter)."""
    global _pending
    if _pending is not None:
        completed('Es ist bereits ein Export geöffnet.')
        return
    from android import activity
    from jnius import autoclass
    from kivy.clock import Clock
    from utils.android_jni import is_null
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    Intent = autoclass('android.content.Intent')
    current = PythonActivity.mActivity

    def result(request, code, data):
        global _pending
        if request != REQUEST:
            return
        activity.unbind(on_activity_result=result)
        _pending = None
        message = 'Export abgebrochen.'
        if code == -1 and not is_null(data):
            stream = None
            try:
                stream = current.getContentResolver().openOutputStream(data.getData(), 'w')
                with open(path, 'rb') as source:
                    while chunk := source.read(64 * 1024):
                        stream.write(bytearray(chunk))
                stream.flush()
                stream.close()   # erst fertig schreiben, dann der anzeigenden App übergeben
                stream = None
                message = view_document(current, data.getData(), mime, saved_text) if open_after else saved_text
            except Exception as error:
                from utils.diagnostics import record_error
                record_error('android_export', error)
                message = 'Die gewählte Datei konnte nicht geschrieben werden.'
            finally:
                if stream is not None:
                    stream.close()
        Clock.schedule_once(lambda dt: completed(message))

    intent = Intent(Intent.ACTION_CREATE_DOCUMENT)
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    intent.setType(mime)
    intent.putExtra(Intent.EXTRA_TITLE, Path(path).name)
    activity.bind(on_activity_result=result)
    _pending = result
    try:
        current.startActivityForResult(intent, REQUEST)
    except Exception:
        _pending = None
        activity.unbind(on_activity_result=result)
        raise


def view_document(host, uri, mime, saved_text):
    """Gespeichertes Dokument anzeigen; die Lese-Freigabe für die gewählte Datei geht an die öffnende App."""
    from jnius import autoclass
    Intent = autoclass('android.content.Intent')
    try:
        view = Intent(Intent.ACTION_VIEW)
        view.setDataAndType(uri, mime)
        view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        host.startActivity(view)
        return saved_text
    except Exception as error:
        from utils.diagnostics import record_error
        record_error('android_view', error)
        return saved_text + ' Zum Öffnen fehlt eine passende App; die Datei liegt am gewählten Ort.'
