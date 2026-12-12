"""Handbuch (Optionen › Handbuch): Inhalt, Bilder, PDF und Speichern/Öffnen auf PC und Android."""
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest

from core import manual
from utils import manual_pdf

KINDS = {'p', 'h', 'list', 'steps', 'img', 'pair', 'pc', 'android', 'tip', 'table'}


def texts(block):
    if block[0] in ('list', 'steps'):
        return block[1]
    if block[0] == 'table':
        return block[1] + [cell for row in block[2] for cell in row]
    return [block[-1]]


def test_chapters_are_well_formed():
    assert len(manual.CHAPTERS) >= 10
    for chapter in manual.CHAPTERS:
        assert chapter['title'] and chapter['blocks']
        for block in chapter['blocks']:
            kind = block[0]
            assert kind in KINDS, block
            if kind in ('list', 'steps'):
                assert len(block) == 2 and block[1] and all(isinstance(item, str) and item for item in block[1])
            elif kind == 'img':
                assert len(block) == 3 and block[2]
            elif kind == 'pair':
                assert len(block) == 4 and block[3]
            elif kind == 'table':
                assert len(block) == 3 and isinstance(block[1], list) and block[2], block[:2]
                assert all(isinstance(cell, str) and cell for cell in block[1])
                for row in block[2]:
                    assert isinstance(row, list) and len(row) == len(block[1]), row
                    assert all(isinstance(cell, str) and cell for cell in row), row
            else:
                assert len(block) == 2 and isinstance(block[1], str) and block[1]


def test_bold_markers_are_balanced():
    for chapter in manual.CHAPTERS:
        for block in chapter['blocks']:
            for text in texts(block):
                assert text.count('**') % 2 == 0, text


def test_every_image_exists_and_nothing_unused_is_shipped():
    folder = Path(manual.IMAGE_DIR)
    names = manual.images()
    assert len(names) == len(set(names)) >= 25
    total = 0
    for name in names + [manual.LOGO]:
        path = folder / f'{name}.jpg'
        assert path.is_file(), path
        total += path.stat().st_size
    assert total < 3 * 1024 * 1024
    assert {path.stem for path in folder.glob('*.jpg')} == set(names) | {manual.LOGO}


def test_manual_covers_pc_android_and_all_main_areas():
    names = manual.images()
    assert any(name.startswith('pc_') for name in names)
    assert any(name.startswith('phone_') for name in names)
    kinds = {block[0] for chapter in manual.CHAPTERS for block in chapter['blocks']}
    assert {'pc', 'android', 'tip'} <= kinds
    titles = ' '.join(chapter['title'] for chapter in manual.CHAPTERS)
    for word in ('Installation', 'Schnellstart', 'Bedienung', 'Grundbegriffe', 'Charakter', 'Stufenaufstieg',
                 'Spielleitung', 'Spieler', 'Karten', 'Zustände', 'Daten', 'Optionen', 'Fehlerberichte', 'Problemen'):
        assert word in titles
    everything = ' '.join(text for chapter in manual.CHAPTERS for block in chapter['blocks'] for text in texts(block))
    assert '**Handbuch**' in everything


def test_images_are_packaged_for_windows_and_android():
    assert "('assets/manual', {'.jpg'})" in Path('DnDLocal.spec').read_text(encoding='utf-8')
    exts = next(line for line in Path('buildozer.spec').read_text(encoding='utf-8').splitlines()
                if line.startswith('source.include_exts'))
    assert 'jpg' in exts.split('=')[1].split(',')


def test_condition_tables_list_every_condition_from_the_app():
    from core.conditions import CONDITIONS, EXHAUSTION_LEVELS
    chapter = next(c for c in manual.CHAPTERS if c['title'] == 'Zustände im Überblick')
    tables = [block for block in chapter['blocks'] if block[0] == 'table']
    names = {row[0] for table in tables for row in table[2]}
    assert names >= {name for name, _ in CONDITIONS.values()}
    assert set(manual.BASIC_CONDITIONS) <= set(CONDITIONS)
    assert len(manual.exhaustion_rows()) == len(EXHAUSTION_LEVELS)


def test_tables_get_a_repeating_header_and_fitting_columns():
    from reportlab.platypus import Table
    block = ('table', ['Name', 'Beschreibung'], [['Kurz', 'Ein deutlich längerer Text ' * 6], ['A', 'B']])
    table = manual_pdf._table(block, manual_pdf._styles(), 480)
    assert isinstance(table, Table) and table.repeatRows == 1
    widths = manual_pdf.column_widths(block[1], block[2], 480)
    assert abs(sum(widths) - 480) < 1 and widths[0] < widths[1]


def test_table_columns_never_break_inside_a_word():
    styles = manual_pdf._styles()
    measure = manual_pdf._measure(styles)
    for chapter in manual.CHAPTERS:
        for block in chapter['blocks']:
            if block[0] != 'table':
                continue
            widths = manual_pdf.column_widths(block[1], block[2], 480, measure)
            assert abs(sum(widths) - 480) < 1
            for col, width in enumerate(widths):
                words = [(word, True) for word in block[1][col].split()]
                words += [(word, False) for row in block[2] for word in row[col].replace('**', '').split()]
                assert all(measure(word, head) + manual_pdf.CELL_PADDING <= width for word, head in words),                     (block[1][col], width)


def test_markup_escapes_and_bolds():
    assert manual_pdf.markup('**A & B** <x>') == '<b>A &amp; B</b> &lt;x&gt;'


def test_file_name_is_safe():
    assert manual_pdf.file_name('0.25.0-local.1') == 'DnD-Lokal-Handbuch-0.25.0-local.1.pdf'
    assert manual_pdf.file_name('') == 'DnD-Lokal-Handbuch.pdf'
    assert '/' not in manual_pdf.file_name('../x y') and ' ' not in manual_pdf.file_name('../x y')


def test_pdf_has_title_contents_every_chapter_and_every_image(tmp_path):
    pypdf = pytest.importorskip('pypdf')
    from reportlab import rl_config
    ascii85 = rl_config.useA85
    target = manual_pdf.build_manual(tmp_path / 'handbuch.pdf', '9.9.9')
    assert rl_config.useA85 == ascii85
    reader = pypdf.PdfReader(str(target))
    assert 30 <= len(reader.pages) <= 70
    title = reader.pages[0].extract_text()
    assert 'Handbuch' in title and '9.9.9' in title
    contents = ' '.join(reader.pages[1].extract_text().split())
    for number, chapter in enumerate(manual.CHAPTERS, 1):
        assert f'{number} {chapter["title"]}' in contents
    pictures = set()
    for page in reader.pages:
        for ref in (page['/Resources'].get('/XObject') or {}).values():
            pictures.add(ref.idnum)
    assert len(pictures) == len(manual.images()) + 1   # jedes Bild einmal, dazu das Logo
    assert target.stat().st_size < 3 * 1024 * 1024


def test_pdf_still_builds_when_images_are_missing(tmp_path, monkeypatch):
    pypdf = pytest.importorskip('pypdf')
    monkeypatch.setattr(manual_pdf, 'image_path', lambda name: tmp_path / 'fehlt' / f'{name}.jpg')
    target = manual_pdf.build_manual(tmp_path / 'ohne.pdf')
    assert len(pypdf.PdfReader(str(target)).pages) >= 15


def test_cached_manual_is_built_once_per_version(tmp_path, monkeypatch):
    calls = []

    def build(target, version=''):
        Path(target).write_bytes(b'%PDF ' + version.encode())
        calls.append(version)
        return Path(target)

    monkeypatch.setattr(manual_pdf, 'user_data_dir', lambda: str(tmp_path))
    monkeypatch.setattr(manual_pdf, 'build_manual', build)
    first = manual_pdf.cached_manual('1.0')
    assert first.read_bytes() == b'%PDF 1.0' and first.name == manual_pdf.file_name('1.0')
    assert manual_pdf.cached_manual('1.0') == first and calls == ['1.0']
    second = manual_pdf.cached_manual('2.0')
    assert second.is_file() and not first.exists() and calls == ['1.0', '2.0']
    assert not list(first.parent.glob('*.part'))


def test_cached_manual_leaves_nothing_behind_when_building_fails(tmp_path, monkeypatch):
    def broken(target, version=''):
        Path(target).write_bytes(b'halb')
        raise RuntimeError('kaputt')

    monkeypatch.setattr(manual_pdf, 'user_data_dir', lambda: str(tmp_path))
    monkeypatch.setattr(manual_pdf, 'build_manual', broken)
    with pytest.raises(RuntimeError):
        manual_pdf.cached_manual('1.0')
    assert list((tmp_path / 'manual').iterdir()) == []


@pytest.fixture
def pdf(tmp_path):
    source = tmp_path / 'cache' / 'DnD-Lokal-Handbuch-1.0.pdf'
    source.parent.mkdir()
    source.write_bytes(b'%PDF-1.4 Handbuch')
    return source


def test_pc_saves_to_documents_and_opens(pdf, tmp_path, monkeypatch):
    from ui import manual_export
    opened, messages = [], []
    monkeypatch.setattr(manual_export, 'documents_dir', lambda: tmp_path / 'Dokumente')
    monkeypatch.setattr(manual_export, 'open_file', opened.append)
    target = manual_export.deliver(pdf, platform='win', notify=messages.append)
    assert target == tmp_path / 'Dokumente' / 'DnD Lokal' / pdf.name
    assert target.read_bytes() == pdf.read_bytes()
    assert opened == [target]
    assert 'geöffnet' in messages[0] and str(target) in messages[0]


def test_pc_without_pdf_viewer_still_saves(pdf, tmp_path, monkeypatch):
    from ui import manual_export

    def no_viewer(path):
        raise OSError('keine Verknüpfung')

    messages = []
    monkeypatch.setattr(manual_export, 'documents_dir', lambda: tmp_path / 'Dokumente')
    monkeypatch.setattr(manual_export, 'open_file', no_viewer)
    target = manual_export.deliver(pdf, platform='linux', notify=messages.append)
    assert target.is_file()
    assert 'PDF-Programm' in messages[0]


class JavaNull:
    def __getattr__(self, name):
        raise AssertionError(f'{name}() auf Java-null aufgerufen')


class FakeIntent:
    ACTION_CREATE_DOCUMENT = 'create'
    ACTION_VIEW = 'view'
    CATEGORY_OPENABLE = 'openable'
    EXTRA_TITLE = 'title'
    FLAG_GRANT_READ_URI_PERMISSION = 1

    def __init__(self, action):
        self.action, self.extras, self.flags, self.data, self.type = action, {}, 0, None, None

    def addCategory(self, category):
        self.category = category

    def setType(self, mime):
        self.type = mime

    def putExtra(self, key, value):
        self.extras[key] = value

    def setDataAndType(self, data, mime):
        self.data, self.type = data, mime

    def addFlags(self, flags):
        self.flags |= flags


class FakeStream:
    def __init__(self):
        self.data, self.closed = bytearray(), False

    def write(self, chunk):
        self.data += chunk

    def flush(self):
        pass

    def close(self):
        self.closed = True


class FakeHost:
    def __init__(self, viewer=True):
        self.viewer, self.requests, self.views, self.stream = viewer, [], [], FakeStream()

    def startActivityForResult(self, intent, request):
        self.requests.append((intent, request))

    def getContentResolver(self):
        return types.SimpleNamespace(openOutputStream=lambda uri, mode: self.stream)

    def startActivity(self, intent):
        assert self.stream.closed, 'Datei wurde vor dem Öffnen nicht fertig geschrieben'
        if not self.viewer:
            raise RuntimeError('ActivityNotFoundException')
        self.views.append(intent)


@pytest.fixture
def android(monkeypatch):
    def setup(viewer=True):
        host, bound = FakeHost(viewer), {}

        def autoclass(name):
            if name == 'java.util.Objects':
                return types.SimpleNamespace(equals=lambda a, b: isinstance(a, JavaNull) and b is None)
            if name == 'org.kivy.android.PythonActivity':
                return types.SimpleNamespace(mActivity=host)
            if name == 'android.content.Intent':
                return FakeIntent
            raise AssertionError(name)

        activity = types.SimpleNamespace(bind=lambda **kw: bound.update(kw),
                                         unbind=lambda **kw: [bound.pop(key, None) for key in kw])
        monkeypatch.setitem(sys.modules, 'android', types.SimpleNamespace(activity=activity))
        monkeypatch.setitem(sys.modules, 'jnius', types.SimpleNamespace(autoclass=autoclass))
        clock = types.SimpleNamespace(schedule_once=lambda fn, *a: fn(0))
        monkeypatch.setitem(sys.modules, 'kivy.clock', types.SimpleNamespace(Clock=clock))
        from utils import android_export
        monkeypatch.setattr(android_export, '_pending', None)
        return host, bound, android_export.REQUEST
    return setup


def picked(uri):
    return types.SimpleNamespace(getData=lambda: uri)


def test_android_asks_where_to_save_then_opens_the_pdf(pdf, android):
    from ui import manual_export
    host, bound, request = android()
    messages = []
    assert manual_export.deliver(pdf, platform='android', notify=messages.append) is None
    (intent, code), = host.requests
    assert code == request and intent.action == 'create' and intent.type == 'application/pdf'
    assert intent.extras['title'] == pdf.name
    bound['on_activity_result'](request, -1, picked('content://downloads/handbuch'))
    assert bytes(host.stream.data) == pdf.read_bytes()
    view, = host.views
    assert view.action == 'view' and view.data == 'content://downloads/handbuch'
    assert view.type == 'application/pdf' and view.flags & FakeIntent.FLAG_GRANT_READ_URI_PERMISSION
    assert messages == ['Handbuch gespeichert.']
    assert 'on_activity_result' not in bound


def test_android_without_pdf_app_keeps_the_saved_file(pdf, android):
    from ui import manual_export
    host, bound, request = android(viewer=False)
    messages = []
    manual_export.deliver(pdf, platform='android', notify=messages.append)
    bound['on_activity_result'](request, -1, picked('content://x'))
    assert bytes(host.stream.data) == pdf.read_bytes()
    assert messages[0].startswith('Handbuch gespeichert.') and 'passende App' in messages[0]


def test_android_cancel_opens_nothing(pdf, android):
    from ui import manual_export
    host, bound, request = android()
    messages = []
    manual_export.deliver(pdf, platform='android', notify=messages.append)
    bound['on_activity_result'](request, 0, JavaNull())
    assert host.views == [] and messages == ['Export abgebrochen.']


def test_diagnostics_export_still_only_saves(tmp_path, android):
    from utils.android_export import save_document
    host, bound, request = android()
    archive = tmp_path / 'diagnose.zip'
    archive.write_bytes(b'PK')
    messages = []
    save_document(str(archive), messages.append)
    assert host.requests[0][0].type == 'application/zip'
    bound['on_activity_result'](request, -1, picked('content://zip'))
    assert host.views == [] and messages == ['Diagnose-ZIP gespeichert.']


@pytest.fixture
def background(monkeypatch):
    """open_manual ohne echten Thread und ohne Kivy: alles läuft sofort nacheinander."""
    from ui import manual_export
    shown, delivered = [], []

    class Popup:
        def __init__(self, text):
            self.text, self.open = text, True

        def dismiss(self):
            self.open = False

    def message(title, text):
        shown.append(Popup(text))
        return shown[-1]

    class Thread:
        def __init__(self, target, daemon):
            self.target = target

        def start(self):
            self.target()

    monkeypatch.setattr(manual_export, '_message', message)
    monkeypatch.setattr(manual_export.threading, 'Thread', Thread)
    monkeypatch.setattr(manual_export, 'deliver', delivered.append)
    monkeypatch.setitem(sys.modules, 'kivy.clock', types.SimpleNamespace(
        Clock=types.SimpleNamespace(schedule_once=lambda fn, *a: fn(0))))
    monkeypatch.setattr(manual_export, '_busy', manual_export.threading.Event())
    return manual_export, shown, delivered


def test_open_manual_builds_in_background_then_delivers(background, monkeypatch, tmp_path):
    manual_export, shown, delivered = background
    monkeypatch.setattr(manual_pdf, 'cached_manual', lambda version: tmp_path / f'{version}.pdf')
    manual_export.open_manual('1.2.3')
    assert delivered == [tmp_path / '1.2.3.pdf']
    assert 'wird erstellt' in shown[0].text and not shown[0].open
    assert not manual_export._busy.is_set()


def test_open_manual_ignores_a_second_tap_while_building(background, monkeypatch):
    manual_export, shown, delivered = background
    manual_export._busy.set()
    monkeypatch.setattr(manual_pdf, 'cached_manual', lambda version: pytest.fail('zweimal gebaut'))
    manual_export.open_manual('1.0')
    assert shown == [] and delivered == []


def test_open_manual_reports_a_failed_build(background, monkeypatch):
    manual_export, shown, delivered = background
    recorded = []

    def broken(version):
        raise OSError('Datenträger voll')

    monkeypatch.setattr(manual_pdf, 'cached_manual', broken)
    monkeypatch.setattr('utils.diagnostics.record_error', lambda event, error: recorded.append(event))
    manual_export.open_manual('1.0')
    assert delivered == [] and recorded == ['manual_pdf']
    assert not shown[0].open and 'nicht erstellt' in shown[-1].text
    assert not manual_export._busy.is_set()


def test_options_page_has_the_manual_button():
    kv = Path('ui/optionsscreen.kv').read_text(encoding='utf-8')
    assert 'id: manual_tile' in kv and 'root.open_manual()' in kv
    tile = kv[kv.index('id: manual_tile'):]
    assert "'Handbuch'" in tile[:400]
    assert kv.index('id: manual_tile') > kv.index('Info und Hilfe')


def test_manual_button_builds_with_the_app_version():
    from ui.options_screen import OptionsScreen
    screen = object.__new__(OptionsScreen)
    with patch('ui.options_screen.read_app_version', return_value='7.7.7'), \
            patch('ui.manual_export.open_manual') as open_manual:
        screen.open_manual()
    open_manual.assert_called_once_with('7.7.7')


def test_phone_pictures_stand_beside_their_text_and_take_their_heading():
    from reportlab.platypus import CondPageBreak, ImageAndFlowables, KeepTogether, Paragraph
    blocks = [('h', 'Schritt 1'), ('img', 'phone_creator_1', 'Bild 1'), ('p', 'Text 1'),
              ('h', 'Schritt 2'), ('img', 'phone_creator_2', 'Bild 2'), ('p', 'Text 2'),
              ('img', 'pc_main', 'Breit'), ('h', 'Ende')]
    story = manual_pdf._blocks(blocks, manual_pdf._styles(), 480, 720)
    breaks = [flowable for flowable in story if isinstance(flowable, CondPageBreak)]
    first, second, wide, end = [flowable for flowable in story if not isinstance(flowable, CondPageBreak)]
    assert len(breaks) == 1 and story[-2] is breaks[0]   # die Überschrift „Ende“ steht nie allein unten
    assert isinstance(first, ImageAndFlowables) and isinstance(second, ImageAndFlowables)
    assert [f.getPlainText() for f in first._content] == ['Schritt 1', 'Text 1']
    assert [f.getPlainText() for f in second._content] == ['Schritt 2', 'Text 2']
    assert isinstance(wide, KeepTogether) and isinstance(end, Paragraph)
