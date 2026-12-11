"""Einfacher Karteneditor: Zurück ohne Speichern, Menü „Mehr …“ und neue Kampfkarten (ui/map_editor_leave.py)."""
import sys
from types import SimpleNamespace

from tests.test_map_library import editor
from utils.map_document import Atlas
from utils.map_playability import new_battle_map


def leaving(purpose='preparation'):
    obj = editor(purpose)
    obj.atlas = Atlas(new_battle_map(), name='Gruft', level='interior')
    obj.map_data = obj.atlas.map
    obj._editing = True
    obj.left = []
    obj.app.go_back_screen = lambda: obj.left.append(True)
    obj.persisted = []
    obj._persist = lambda **kwargs: obj.persisted.append(kwargs) or True
    obj.asked = []
    obj.ask_unsaved = lambda on_save, on_discard: obj.asked.append((on_save, on_discard))
    return obj


def test_back_without_changes_leaves_at_once_and_keeps_the_game_map():
    obj = leaving()
    assert obj.go_back() is True
    assert obj.left == [True] and obj.asked == [] and obj.persisted == []
    assert obj.app.edited_map_data is None, 'die Vorbereitung behält ihre Karte'
    assert obj.atlas is None and not obj._editing


def test_back_with_changes_asks_and_can_discard_everything():
    obj = leaving()
    obj.dirty = True
    obj._undo.append({'old': True})
    assert obj.go_back() is False and obj.left == [] and len(obj.asked) == 1
    _save, discard = obj.asked[0]
    discard()
    assert obj.left == [True] and obj.persisted == [] and obj.app.edited_map_data is None
    assert not obj.dirty and obj._undo == [] and obj.atlas is None


def test_back_with_changes_can_save_and_hand_the_map_over():
    obj = leaving()
    obj.dirty = True
    obj.game_issues = lambda: []
    obj.go_back()
    save, _discard = obj.asked[0]
    save()
    assert obj.persisted == [{'current_map': True}] and obj.left == [True]
    assert obj.app.edited_map_data is not None and obj.app.edited_map_data['rows'] == obj.map_data['rows']


def test_new_library_map_asks_for_a_name_when_saved():
    obj = leaving('library')
    obj.atlas = Atlas(new_battle_map(title='Neue Karte'), name='Neue Karte', level='interior')
    assert obj._needs_name()
    named = []
    obj._name_before = lambda action: named.append(action)
    assert obj.save_then(lambda: None) is False and len(named) == 1
    obj.atlas.map['editor_name_confirmed'] = True
    done = []
    assert obj.save_then(lambda: done.append(True)) is True and done == [True]


def test_new_map_and_opening_another_ask_about_unsaved_changes_first(monkeypatch):
    obj = leaving('library')
    obj._activate = lambda reset_view=True: setattr(obj, 'map_data', obj.atlas.current()['map'])
    obj.populate_spinners = lambda: None
    obj.sized = []
    obj.show_size_popup = lambda *args, **kwargs: obj.sized.append(args)
    obj.dirty = True
    obj.new_simple_map()
    assert len(obj.asked) == 1 and obj.atlas.current()['name'] == 'Gruft'
    _save, discard = obj.asked[0]
    discard()
    assert obj.atlas.current()['name'] == 'Neue Karte' and obj.atlas.current()['level'] == 'interior'
    assert not obj.dirty and obj.persisted == []
    assert obj.sized == [('Wie groß soll die neue Karte werden?',)], 'eine neue Karte fragt nach der Größe'
    session = leaving('session')
    session._activate = obj._activate
    session.populate_spinners = lambda: None
    session.show_size_popup = lambda *args, **kwargs: None
    session.new_simple_map()  # ohne Änderungen: sofort
    assert session.asked == [] and session.atlas.current()['name'] == 'Neue Kampfkarte'
    opened = []
    obj.dirty = False
    monkeypatch.setitem(sys.modules, 'ui.map_library',
                        SimpleNamespace(MapLibrary=lambda owner: SimpleNamespace(open=lambda: opened.append(owner))))
    obj.load_map_popup()
    assert opened == [obj] and obj.persisted == [], 'öffnen speichert nicht mehr heimlich'


def test_buttons_say_where_the_map_goes():
    assert leaving('session').unsaved_labels() == ('Speichern und ins Spiel übernehmen',
                                                   'Verwerfen (bisherige Karte bleibt)')
    assert leaving('preparation').unsaved_labels()[0] == 'Speichern und in die Vorbereitung übernehmen'
    assert leaving('library').unsaved_labels() == ('Speichern', 'Nicht speichern')
    obj = leaving('session')
    assert obj.begin_edit('session', new_battle_map(), new_for_game=True) and obj._handover
    assert obj.begin_edit('library', new_for_game=True) and not obj._handover


def test_more_menu_and_simple_tools():
    obj = leaving('library')
    obj.simple_active = True
    titles = [title for title, _action in obj.more_choices()]
    assert titles[0] == 'Kartengröße: 20 × 28 Felder (30 × 42 m) …'
    assert titles[1:7] == ['Neue Karte', 'Neue Weltkarte …', 'Karte öffnen …', 'Umbenennen …',
                           'Speichern unter … (als Kopie)', 'Karte für das Spiel prüfen']
    assert titles[-2:] == ['Profi-Ansicht: alle Zeichenwerkzeuge', 'Schließen']
    assert any(t.startswith('Darstellung') for t in titles) and any(t.startswith('Licht') for t in titles)
    obj.simple_active = False
    assert obj.more_choices()[-2][0] == 'Einfache Ansicht'
    obj.ids = {'player_spinner': SimpleNamespace(values=['– keine –', 'Kira'])}
    assert 'Helden' not in obj.simple_labels(), 'in der freien Bibliothek gibt es keine Helden'
    assert 'Ansicht schieben' in obj.simple_labels() and 'Mehr Werkzeuge …' not in obj.simple_labels()
    obj.purpose = 'preparation'
    assert 'Helden' in obj.simple_labels()
