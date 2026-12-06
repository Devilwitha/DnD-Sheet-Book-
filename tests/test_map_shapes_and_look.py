"""Karteneditor für Spielkarten: Formen (Raum, Rechteck, Linie), Darstellung und Goblinhöhle als Vorlage."""
import pytest

from utils import map_shapes as ms
from utils.formats import decode_map, encode_map
from utils.map_document import Atlas, map_look, new_map
from utils.map_templates import apply_template, start_tiles, template_size


def floor_map(rows=12, cols=20):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


def kinds(md, cells):
    return {md['tiles'][p]['type'] for p in cells}


# -- Formen -------------------------------------------------------------------------------------
def test_room_builds_walls_on_border_and_floor_inside():
    md = floor_map()
    for p in ms.rect_cells((2, 2), (6, 8)):
        md['tiles'][p]['type'] = 'Wall'
    before = {p: t['type'] for p, t in md['tiles'].items()}
    changed = ms.apply_shape(md, ms.ROOM, (6, 8), (1, 1))  # Richtung egal
    border = ms.outline_cells((1, 1), (6, 8))
    inside = [p for p in ms.rect_cells((1, 1), (6, 8)) if p not in border]
    assert kinds(md, border) == {'Wall'}
    assert kinds(md, inside) == {'Floor'}
    assert changed == sum(before[p] != t['type'] for p, t in md['tiles'].items()) == 37
    assert md['tiles'][(0, 0)]['type'] == 'Floor', 'außerhalb bleibt alles'


def test_room_keeps_doors_figures_and_furniture():
    md = floor_map()
    md['tiles'][(1, 4)]['type'] = 'Door'
    md['tiles'][(5, 1)]['object'] = 'Brann'
    md['tiles'][(3, 3)]['furniture'] = {'type': 'table', 'is_mimic': False}
    ms.apply_shape(md, ms.ROOM, (1, 1), (5, 6))
    assert md['tiles'][(1, 4)]['type'] == 'Door'
    assert md['tiles'][(5, 1)]['type'] == 'Floor' and md['tiles'][(5, 1)]['object'] == 'Brann'
    assert md['tiles'][(3, 3)]['furniture']['type'] == 'table'


def test_adjacent_rooms_share_a_wall():
    md = floor_map()
    ms.apply_shape(md, ms.ROOM, (0, 0), (6, 6))
    ms.apply_shape(md, ms.ROOM, (0, 6), (6, 12))
    assert kinds(md, [(r, 6) for r in range(7)]) == {'Wall'}
    assert md['tiles'][(3, 3)]['type'] == md['tiles'][(3, 9)]['type'] == 'Floor'


def test_fill_and_line_paint_with_material_and_protect_figures():
    md = floor_map()
    md['tiles'][(4, 4)]['object'] = 'Goblin #1'
    ms.apply_shape(md, ms.FILL, (0, 0), (11, 19), 'Wall', wall_style='ziegel')
    assert md['tiles'][(4, 4)]['type'] == 'Floor', 'Figur wird nicht eingemauert'
    assert md['tiles'][(0, 0)]['type'] == 'Wall' and md['tiles'][(0, 0)].get('style') == 'ziegel'
    ms.apply_shape(md, ms.LINE, (5, 0), (5, 19), 'Floor', floor_style='holz')
    assert kinds(md, [(5, c) for c in range(20)]) == {'Floor'}
    assert md['tiles'][(5, 10)].get('style') == 'holz'
    with pytest.raises(ValueError):
        ms.apply_shape(md, ms.FILL, (0, 0), (1, 1), 'Trigger')


def test_line_cells_are_gapless_and_shape_labels_round_trip():
    cells = ms.line_cells((0, 0), (3, 9))
    assert cells[0] == (0, 0) and cells[-1] == (3, 9)
    assert all(max(abs(a[0] - b[0]), abs(a[1] - b[1])) == 1 for a, b in zip(cells, cells[1:]))
    for key, label in ms.SHAPES.items():
        assert ms.shape_key(label) == key
    assert ms.shape_key('unbekannt') == ms.SINGLE


# -- Darstellung ----------------------------------------------------------------------------------
def test_map_look_defaults_and_new_interior_maps():
    assert map_look({'tiles': {}}) == 'spiel'
    assert map_look({'artwork': {'elements': []}}) == 'zeichnung'
    assert map_look({'artwork': {}, 'look': 'spiel'}) == 'spiel'
    assert new_map(11, 20, 'interior')['look'] == 'spiel'
    assert 'look' not in new_map(24, 32, 'world')


def test_map_without_drawing_stays_game_look_in_atlas_and_codec():
    plain = floor_map()
    atlas_map = Atlas(plain, level='interior').map
    assert atlas_map['artwork'] and map_look(atlas_map) == 'spiel'
    data = decode_map(encode_map(atlas_map))
    assert data['look'] == 'spiel'
    data['look'] = 'zeichnung'
    assert decode_map(encode_map(data))['look'] == 'zeichnung'
    broken = dict(encode_map(atlas_map), look='glitzer')
    assert 'look' not in decode_map(broken)


# -- Goblinhöhle -----------------------------------------------------------------------------------
def test_goblin_cave_template_matches_quick_play_map():
    from utils.quick_encounter import LAYOUT, TRIGGER_TEXT
    rows, cols = len(LAYOUT), len(LAYOUT[0])
    assert template_size('goblin_cave') == (rows, cols)
    md = floor_map(rows, cols)
    result = apply_template(md, 'goblin_cave', (rows // 2, cols // 2))
    assert not result['clipped']
    furniture = {'T': 'table', 'S': 'chair', 'K': 'bookcase', 'B': 'barrel', 'C': 'chest', 'M': 'chest', 'E': 'bed'}
    for r, line in enumerate(LAYOUT):
        for c, ch in enumerate(line):
            tile = md['tiles'][(r, c)]
            want = {'#': 'Wall', 'D': 'Door', '^': 'Trigger'}.get(ch, 'Floor')
            assert tile['type'] == want, (r, c, ch)
            if ch in furniture:
                assert tile['furniture']['type'] == furniture[ch]
                assert tile['furniture']['is_mimic'] == (ch == 'M')
            if ch == 'g':
                assert tile['object'].startswith('Goblin #')
            if ch == 'o':
                assert tile['object'].startswith('Orc #')
            if ch == '^':
                assert tile['trigger_message'] == TRIGGER_TEXT
    assert len(start_tiles(md)) == 3
    assert sorted(n.split(' #')[0] for n in result['enemies']) == ['Goblin', 'Goblin', 'Goblin', 'Orc']
