"""Installiert ein heruntergeladenes APK über den Android-PackageInstaller.

Kein FileProvider nötig: Das Paket wird in eine Installationssitzung
geschrieben, Android zeigt danach selbst den Bestätigungsdialog. Das
Ergebnis kommt als neuer Intent an die laufende Activity zurück.
"""
import os

# Konstanten aus android.content.pm.PackageInstaller (als Zahl, damit ältere
# Android-Versionen ohne einzelne Felder nicht scheitern)
EXTRA_STATUS = 'android.content.pm.extra.STATUS'
EXTRA_STATUS_MESSAGE = 'android.content.pm.extra.STATUS_MESSAGE'
STATUS_PENDING_USER_ACTION = -1
STATUS_SUCCESS = 0
STATUS_FAILURE_BLOCKED = 2
STATUS_FAILURE_ABORTED = 3
STATUS_FAILURE_INVALID = 4
STATUS_FAILURE_CONFLICT = 5
STATUS_FAILURE_STORAGE = 6
STATUS_FAILURE_INCOMPATIBLE = 7
FLAG_UPDATE_CURRENT = 0x08000000
FLAG_MUTABLE = 0x02000000

_listener = None


def _host():
    from jnius import autoclass
    return autoclass('org.kivy.android.PythonActivity').mActivity


def _sdk_int():
    from jnius import autoclass
    return autoclass('android.os.Build$VERSION').SDK_INT


def can_request_installs():
    """Darf die App Pakete installieren ("Unbekannte Apps installieren")?"""
    if _sdk_int() < 26:
        return True  # vor Android 8 gilt die globale Einstellung "Unbekannte Herkunft"
    return bool(_host().getPackageManager().canRequestPackageInstalls())


def open_install_permission_settings():
    from jnius import autoclass
    Intent = autoclass('android.content.Intent')
    Uri = autoclass('android.net.Uri')
    host = _host()
    intent = Intent('android.settings.MANAGE_UNKNOWN_APP_SOURCES',
                    Uri.parse('package:' + host.getPackageName()))
    host.startActivity(intent)


def open_url(url):
    from jnius import autoclass
    Intent = autoclass('android.content.Intent')
    Uri = autoclass('android.net.Uri')
    _host().startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))


def failure_text(status, detail=None):
    if status == STATUS_FAILURE_ABORTED:
        return 'Installation abgebrochen.'
    if status == STATUS_FAILURE_CONFLICT:
        return ('Das Update ist anders signiert als die installierte App.\n'
                'Einmalig: Daten sichern, App deinstallieren und das neue APK '
                'von GitHub installieren. Danach funktionieren Updates direkt.')
    if status == STATUS_FAILURE_STORAGE:
        return 'Nicht genug freier Speicher für das Update.'
    if status == STATUS_FAILURE_INCOMPATIBLE:
        return 'Das Update passt nicht zu diesem Gerät.'
    if status == STATUS_FAILURE_INVALID:
        return 'Die Update-Datei ist beschädigt. Bitte erneut versuchen.'
    if status == STATUS_FAILURE_BLOCKED:
        return 'Android hat die Installation blockiert.'
    text = 'Installation fehlgeschlagen.'
    return f'{text}\n{detail}' if detail else text


def install_apk(path, on_status):
    """Schreibt das APK in eine Installationssitzung und startet sie.

    on_status(text, finished) wird im Kivy-Thread aufgerufen. Bei Erfolg
    beendet Android die App, um sie zu ersetzen.
    """
    from jnius import autoclass

    Intent = autoclass('android.content.Intent')
    PendingIntent = autoclass('android.app.PendingIntent')
    SessionParams = autoclass('android.content.pm.PackageInstaller$SessionParams')

    host = _host()
    installer = host.getPackageManager().getPackageInstaller()
    session_id = installer.createSession(SessionParams(SessionParams.MODE_FULL_INSTALL))
    session = installer.openSession(session_id)
    try:
        out = session.openWrite('update.apk', 0, os.path.getsize(path))
        try:
            with open(path, 'rb') as source:
                while chunk := source.read(256 * 1024):
                    out.write(bytearray(chunk))
            session.fsync(out)
        finally:
            out.close()

        action = host.getPackageName() + '.UPDATE_STATUS'
        intent = Intent(host, host.getClass())
        intent.setAction(action)
        flags = FLAG_UPDATE_CURRENT | (FLAG_MUTABLE if _sdk_int() >= 31 else 0)
        pending = PendingIntent.getActivity(host, session_id, intent, flags)
        _listen(action, on_status)
        session.commit(pending.getIntentSender())
    except Exception:
        _stop_listening()
        try:
            session.abandon()
        except Exception:
            pass
        raise
    finally:
        try:
            session.close()
        except Exception:
            pass


def _stop_listening():
    global _listener
    if _listener is not None:
        from android import activity
        activity.unbind(on_new_intent=_listener)
        _listener = None


def _listen(action, on_status):
    """Wertet die Statusmeldungen der Installationssitzung aus."""
    global _listener
    from android import activity
    from jnius import cast
    from kivy.clock import Clock
    from utils.android_jni import is_null

    _stop_listening()

    def report(text, finished):
        Clock.schedule_once(lambda dt: on_status(text, finished))

    def on_new_intent(intent):
        if is_null(intent) or intent.getAction() != action:
            return
        status = intent.getIntExtra(EXTRA_STATUS, -999)
        if status == STATUS_PENDING_USER_ACTION:
            confirm = intent.getParcelableExtra('android.intent.extra.INTENT')
            if confirm is not None:
                _host().startActivity(cast('android.content.Intent', confirm))
                report('Bitte die Installation im Android-Dialog bestätigen.', False)
            return
        _stop_listening()
        if status == STATUS_SUCCESS:
            report('Update installiert.', True)
        else:
            detail = intent.getStringExtra(EXTRA_STATUS_MESSAGE)
            report(failure_text(status, str(detail) if detail else None), True)

    _listener = on_new_intent
    activity.bind(on_new_intent=on_new_intent)
