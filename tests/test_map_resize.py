"""Kartengröße in Feldern ändern, Weltkarte anlegen und Kartenstufen (utils/map_resize.py, ui/map_editor_leave.py)."""
from types import SimpleNamespace

import pytest

from tests.test_map_editor_leave import leaving
from utils.map_document import LEVELS, Atlas
from utils.map_playability import new_battle_map
from utils.map_resize import check_size, lost_fields, resize_map, size_text
from utils.map_scale import KEY, field_size_m


def battle(rows=20, cols=28):
    return new_battle_map(rows, cols)


def test_growing_keeps_everything_and_adds_floor():
    md = battle(10, 12)
    md['tiles'][(2, 3)].update(type='Wall')
    md['tiles'][(9, 11)]['furniture'] = 'chest'
    assert resize_map(md, 14, 20) == 0
    assert (md['rows'], md['cols']) == (14, 20) and len(md['tiles']) == 14 * 20
    assert md['tiles'][(2, 3)]['type'] == 'Wall' and md['tiles'][(9, 11)]['furniture'] == 'chest'
    assert md['tiles'][(13, 19)] == {'type': 'Floor', 'object': None, 'furniture': None, 'trigger_message': None}
    assert md[KEY] == {'width_m': 30.0, 'height_m': 21.0}
    assert field_size_m(md) == pytest.approx(1.5)


def test_shrinking_counts_and_drops_what_falls_outside():
    md = battle(20, 28)
    md['tiles'][(18, 5)].update(type='Wall')
    md['tiles'][(3, 25)]['object'] = {'name': 'Goblin'}
    md['tiles'][(4, 4)]['furniture'] = 'start'
    md['lights'] = [{'pos': [2, 2], 'bright': 2}, {'pos': [19, 27], 'bright': 2}]
    md['zones'] = [{'id': 1, 'spell': 'Nebelwolke', 'center': [5, 5], 'tiles': [[5, 5], [15, 26]]},
                   {'id': 2, 'spell': 'Nebelwolke', 'center': [18, 26], 'tiles': [[18, 26]]}]
    assert lost_fields(md, 12, 16) == 2
    assert resize_map(md, 12, 16) == 2
    assert len(md['tiles']) == 12 * 16 and md['tiles'][(4, 4)]['furniture'] == 'start'
    assert md['lights'] == [{'pos': [2, 2], 'bright': 2}]
    assert md['zones'] == [{'id': 1, 'spell': 'Nebelwolke', 'center': [5, 5], 'tiles': [[5, 5]]}]


def test_size_limits_and_text():
    assert check_size(' 12 ', '16') == (12, 16)
    for rows, cols in (('3', '10'), ('10', '101'), ('', '10'), ('zehn', '10')):
        with pytest.raises(ValueError):
            check_size(rows, cols)
    assert size_text(battle()) == '20 × 28 Felder (30 × 42 m)'
    assert size_text(battle(13, 7)) == '13 × 7 Felder (19,5 × 10,5 m)'


def sized(purpose='library'):
    obj = leaving(purpose)
    obj._txn = lambda fn: fn() is not None
    obj.activated = []
    obj._activate = lambda reset_view=True: obj.activated.append(reset_view)
    obj.questions = []
    obj._choice_popup = lambda title, choices: obj.questions.append((title, choices))
    obj.status = ''
    return obj


def test_editor_applies_a_new_size_and_confirms_losses_first():
    obj = sized()
    assert obj.apply_size('20', '28') is True and obj.activated == [], 'gleiche Größe: nichts zu tun'
    assert obj.apply_size(30, 40) is True
    assert (obj.map_data['rows'], obj.map_data['cols']) == (30, 40) and obj.activated == [True]
    assert obj.status.startswith('Neue Größe: 30 × 40 Felder')
    obj.map_data['tiles'][(25, 35)]['furniture'] = 'chest'
    assert obj.apply_size(12, 16) is True and obj.map_data['rows'] == 30, 'erst fragen'
    title, choices = obj.questions[-1]
    assert title == 'Karte verkleinern?' and choices[0][0] == 'Verkleinern: 1 belegtes Feld fällt weg'
    choices[0][1]()
    assert (obj.map_data['rows'], obj.map_data['cols']) == (12, 16)
    with pytest.raises(ValueError):
        obj.apply_size('2', '16')


def test_size_dialog_only_for_battle_maps():
    obj = sized()
    obj.atlas = Atlas(name='Nordland')
    obj.map_data = obj.atlas.map
    assert obj.show_size_popup() is None and 'Maßstab' in obj.status
    assert not any(t.startswith('Kartengröße') for t, _ in obj.more_choices())


def test_world_button_offers_a_new_world_map():
    obj = sized()
    offered, went = [], []
    obj.offer_world = lambda: offered.append(True)
    obj._navigate = went.append
    obj.open_level('interior')
    assert went == [obj.atlas.root_id] and offered == []
    for level in ('world', 'region', 'site'):
        obj.open_level(level)
    assert offered == [True, True, True], 'eine einzelne Kampfkarte hat keine Stufen darüber'
    obj._level_buttons = {level: SimpleNamespace(disabled=True) for level in LEVELS}
    obj.sync_level_controls()
    assert not any(b.disabled for b in obj._level_buttons.values()), 'Welt ist immer anklickbar'
    assert obj._level_buttons['interior'].color == (1, 1, 1, 1) and obj._level_buttons['world'].color != (1, 1, 1, 1)


def test_offer_and_create_a_world_map():
    obj = sized()
    obj.offer_world()
    title, choices = obj.questions[-1]
    assert title == '„Gruft“ hat keine Weltkarte' and choices[0][1] == obj.new_world_map
    obj.dirty = True
    obj.new_world_map()
    assert len(obj.asked) == 1 and obj.atlas.current()['name'] == 'Gruft', 'erst nach Ungespeichertem fragen'
    _save, discard = obj.asked[0]
    obj.populate_spinners = lambda: None
    details = []
    obj._map_details = lambda title, name, scale, submit: details.append((title, name, submit))
    discard()
    title, name, submit = details[0]
    assert (title, name) == ('Neue Weltkarte', 'Neue Welt')
    from utils.map_scale import suggested_scale
    submit('Nordland', suggested_scale({}, None, 'world'), 'Welt')
    root = obj.atlas.current()
    assert root['level'] == 'world' and root['name'] == 'Nordland' and obj.dirty
    assert not obj._needs_name() and obj.persisted == []
