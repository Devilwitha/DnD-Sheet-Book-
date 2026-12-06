"""Android-Callbacks dürfen auf ein Java-null-Intent keine Methode aufrufen.

pyjnius übergibt null an Python-Callbacks als Wrapper, nicht als None. Ein
Methodenaufruf darauf beendet die echte App (JNI-Fehler); hier schlägt der
Test fehl.
"""
import sys
import types

import pytest


class JavaNull:
    def __getattr__(self, name):
        raise AssertionError(f'{name}() auf Java-null aufgerufen')


class FakeIntent:
    def __init__(self, **extras):
        self.extras = extras

    def getStringExtra(self, key):
        return self.extras.get(key)

    def setClassName(self, package, name):
        pass


class FakeHost:
    def getPackageName(self):
        return 'ch.bollisoft.dndlocal'

    def startActivityForResult(self, intent, request):
        pass


def fake_autoclass(name):
    if name == 'java.util.Objects':
        return types.SimpleNamespace(equals=lambda a, b: a is b or isinstance(a, JavaNull) and b is None)
    if name == 'org.kivy.android.PythonActivity':
        return types.SimpleNamespace(mActivity=FakeHost())
    if name == 'android.content.Intent':
        return FakeIntent
    raise AssertionError(name)


@pytest.fixture
def android_env(monkeypatch):
    bound = {}
    activity = types.SimpleNamespace(
        bind=lambda **kw: bound.update(kw),
        unbind=lambda **kw: [bound.pop(key, None) for key in kw],
    )
    monkeypatch.setitem(sys.modules, 'android', types.SimpleNamespace(activity=activity))
    monkeypatch.setitem(sys.modules, 'jnius', types.SimpleNamespace(autoclass=fake_autoclass))
    clock = types.SimpleNamespace(schedule_once=lambda fn, *a: fn(0))
    monkeypatch.setitem(sys.modules, 'kivy.clock', types.SimpleNamespace(Clock=clock))
    monkeypatch.setitem(sys.modules, 'kivy.utils', types.SimpleNamespace(platform='android'))
    from utils import android_qr
    monkeypatch.setattr(android_qr, '_callback', None)
    return android_qr, bound


def scan(android_env, result, intent):
    android_qr, bound = android_env
    calls = []
    android_qr.start_scan(lambda text, error: calls.append((text, error)))
    bound['on_activity_result'](android_qr.REQUEST_CODE, result, intent)
    assert 'on_activity_result' not in bound
    return calls


def test_is_null_detects_java_null(android_env):
    from utils.android_jni import is_null
    assert is_null(None)
    assert is_null(JavaNull())
    assert not is_null(FakeIntent())


def test_qr_scan_cancelled_without_intent_does_not_touch_null(android_env):
    assert scan(android_env, 0, JavaNull()) == [(None, None)]


def test_qr_scan_returns_code(android_env):
    assert scan(android_env, -1, FakeIntent(dnd_qr='{"dnd-local": 1}')) == [('{"dnd-local": 1}', None)]


def test_qr_scan_reports_error(android_env):
    assert scan(android_env, 0, FakeIntent(dnd_error='Kein Zugriff')) == [(None, 'Kein Zugriff')]
