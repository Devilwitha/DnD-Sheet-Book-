"""Windows-EXE: Module, die Bibliotheken erst zur Laufzeit nachladen, muss PyInstaller ausdrücklich mitnehmen."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_windows_build_bundles_win32timezone_for_the_file_chooser():
    # Kivys Dateiauswahl fragt pywin32, ob eine Datei versteckt ist; pywin32 lädt dafür win32timezone nach.
    # Fehlt es in der EXE, stürzt "Hintergrundbild wählen" mit ModuleNotFoundError ab.
    workflow = (ROOT / '.github' / 'workflows' / 'build-windows.yml').read_text(encoding='utf-8')
    assert '--hidden-import "win32timezone"' in workflow
    assert "'win32timezone'" in (ROOT / 'DnDLocal.spec').read_text(encoding='utf-8')
    assert 'import win32timezone' in (ROOT / 'main.py').read_text(encoding='utf-8')
