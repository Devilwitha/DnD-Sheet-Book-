"""Hilfen für Java-Objekte, die pyjnius an Python-Callbacks übergibt."""


def is_null(obj):
    """True, wenn obj fehlt oder ein Java-null ist.

    pyjnius übergibt null-Argumente an Python-Callbacks wie onActivityResult
    nicht als None, sondern als Wrapper um null. ``obj is None`` ist dann
    False, und schon ein Methodenaufruf darauf beendet die App mit einem
    JNI-Fehler, der sich nicht abfangen lässt. Objects.equals(obj, null)
    prüft das, ohne eine Methode auf obj selbst aufzurufen.
    """
    if obj is None:
        return True
    from jnius import autoclass
    return bool(autoclass('java.util.Objects').equals(obj, None))
