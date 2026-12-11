"""python-for-android-Hook (buildozer.spec: p4a.hook).

Faltbare Handys wie das Galaxy Z Fold wechseln beim Auf- und Zuklappen den Bildschirm und
oft auch die Pixeldichte. python-for-android trägt ``density`` erst ab minapi 24 in
``android:configChanges`` ein; ohne den Eintrag beendet Android die Aktivität beim Klappen
und die App startet mitten im Spiel neu. Der Hook ergänzt die fehlenden Einträge im
erzeugten Manifest, bevor Gradle die APK baut. Ältere Android-Versionen übergehen
unbekannte Werte.
"""
import re
from pathlib import Path

NEEDED = ('orientation', 'screenSize', 'smallestScreenSize', 'screenLayout', 'density')
_CONFIG = re.compile(r'android:configChanges="([^"]*)"')


def with_fold_config(manifest):
    """Gibt das Manifest zurück, in dem die erste Aktivität alle Klapp-Änderungen selbst behandelt."""
    match = _CONFIG.search(manifest)
    if not match:
        return manifest
    values = [v for v in match.group(1).split('|') if v]
    values += [v for v in NEEDED if v not in values]
    return manifest[:match.start(1)] + '|'.join(values) + manifest[match.end(1):]


def after_apk_build(toolchain):
    """p4a ruft das im dist-Ordner auf, nachdem das Manifest geschrieben wurde."""
    for name in ('src/main/AndroidManifest.xml', 'AndroidManifest.xml'):
        path = Path(name)
        if path.exists():
            text = path.read_text(encoding='utf-8')
            patched = with_fold_config(text)
            if patched != text:
                path.write_text(patched, encoding='utf-8')
                print(f'p4a_hook: configChanges für Klapp-Handys ergänzt ({name})')
