"""Spieltauglichkeit von Karten: Kampfraster, Startfelder, Prüfung vor der Übergabe und Abgleich mit der Sitzung."""
import json
from pathlib import Path

import pytest

from core.character import Character
from core.enemy import Enemy
from core.game_manager import GameManager
from utils.map_document import Atlas, new_map
from utils.map_playability import (ERROR, HINT, WARNING, apply_fix, blocking_issues, check_map, new_battle_map,
                                   place_party_on_starts)
from utils.map_scale import KEY, combat_grid, field_size_m, grid_for_level, parse_scale, scale_title
from utils.map_templates import apply_template, item_blocks, item_hidden, start_tiles

ROOT = Path(__file__).resolve().parents[1]
ENEMIES = json.loads((ROOT / 'utils/data/json_data/enemies.json').read_text(encoding='utf-8'))


def known(name):
    return name in ENEMIES


def texts(issues, severity=None):
    return ' | '.join(i['text'] for i in issues if severity in (None, i['severity']))


def walled_room(md, top, left, bottom, right, door=None):
    for r in range(top, bottom + 1):
        for c in range(left, right + 1):
            if r in (top, bottom) or c in (left, right):
                md['tiles'][(r, c)]['type'] = 'Wall'
    if door:
        md['tiles'][door]['type'] = 'Door'


# -- Kampfraster --------------------------------------------------------------------
def test_interior_maps_use_five_foot_fields():
    assert combat_grid(parse_scale('30', '30', 'm')) == (20, 20)
    assert grid_for_level(parse_scale('30', '30', 'm'), 'interior') == (20, 20)
    assert grid_for_level(parse_scale('30', '30', 'm'), 'site') == (50, 50), 'Orte bleiben Zeichenflächen'
    assert combat_grid(parse_scale('3', '149', 'm')) == (99, 4), 'begrenzt auf 4..100 Felder'
    md = new_battle_map()
    assert (md['rows'], md['cols']) == (20, 28) and md['editor_title'] == 'Neue Kampfkarte'
    assert field_size_m(md) == pytest.approx(1.5)
    assert scale_title(md) == '42 × 30 m · 1 Feld = 1,5 m'


def test_start_field_is_hidden_and_passable_and_in_combat_templates():
    assert item_hidden('start') and not item_blocks('start')
    for key in ('crypt', 'goblin_lair', 'cave'):
        md = new_battle_map()
        apply_template(md, key, (10, 14))
        assert len(start_tiles(md)) == 4, key


# -- Prüfung ------------------------------------------------------------------------
def test_ready_battle_map_has_no_blocking_issues():
    md = new_battle_map()
    apply_template(md, 'goblin_lair', (10, 14))
    issues = check_map(md, 'interior', known, party=['Lyra', 'Brann', 'Nara'])
    assert blocking_issues(issues) == [], texts(issues)


def test_world_map_and_missing_floor_are_reported():
    md = new_map(10, 10, 'world')
    assert 'Welt-Karte' in texts(check_map(md, 'world', known), WARNING)
    for tile in md['tiles'].values():
        tile['type'] = 'Wall'
    issues = check_map(md, 'interior', known)
    assert [i['severity'] for i in issues] == [ERROR]


def test_scale_mismatch_has_a_quick_fix():
    md = new_map(50, 50, 'interior')
    md[KEY] = parse_scale('30', '30', 'm')  # 0,6 m pro Feld: altes Raster
    issue = next(i for i in check_map(md, 'interior', known) if i['fix'] == 'scale')
    assert issue['severity'] == WARNING and '0.6 m' in issue['text']
    assert 'Maßstab angepasst' in apply_fix(md, 'scale')
    assert field_size_m(md) == pytest.approx(1.5)
    assert not any(i['fix'] for i in check_map(md, 'interior', known))
    with pytest.raises(ValueError):
        apply_fix(md, 'unbekannt')


def test_figures_without_stats_or_on_walls_are_reported():
    md = new_battle_map()
    md['tiles'][(2, 2)]['object'] = 'Drachenkönig'
    md['tiles'][(3, 3)]['type'] = 'Wall'
    md['tiles'][(3, 3)]['object'] = 'Goblin #1'
    md['tiles'][(4, 4)]['object'] = 'Lyra'
    md['enemies'] = [{'name': 'Eigener Bandit #1'}]
    md['tiles'][(5, 5)]['object'] = 'Eigener Bandit #1'
    issues = check_map(md, 'interior', known, party=['Lyra'])
    warning = texts(issues, WARNING)
    assert '„Drachenkönig“ hat keine Spielwerte' in warning
    assert '„Goblin #1“ steht auf einer Wand' in warning
    assert 'Lyra' not in warning and 'Eigener Bandit' not in warning


def test_unreachable_enemies_and_too_few_starts():
    md = new_battle_map()
    walled_room(md, 2, 2, 8, 8)
    md['tiles'][(5, 5)]['object'] = 'Goblin #1'
    md['tiles'][(15, 20)]['furniture'] = {'type': 'start', 'is_mimic': False}
    issues = check_map(md, 'interior', known, party=['A', 'B'])
    warning = texts(issues, WARNING)
    assert '„Goblin #1“ ist von den Startfeldern aus nicht erreichbar' in warning
    assert '1 Startfelder für 2 Helden' in warning
    walled_room(md, 2, 2, 8, 8, door=(8, 5))
    assert 'nicht erreichbar' not in texts(check_map(md, 'interior', known, party=['A']))


def test_missing_starts_and_enemies_are_only_hints():
    issues = check_map(new_battle_map(), 'interior', known)
    assert {i['severity'] for i in issues} == {HINT}
    assert 'Keine Startfelder' in texts(issues) and 'Noch keine Gegner' in texts(issues)


# -- Startfelder in der Sitzung -------------------------------------------------------
def test_place_party_fills_free_starts_in_order():
    md = new_battle_map()
    for pos in ((5, 5), (5, 6), (5, 7)):
        md['tiles'][pos]['furniture'] = {'type': 'start', 'is_mimic': False}
    md['tiles'][(5, 6)]['object'] = 'Goblin #1'
    placed = place_party_on_starts(md, ['Lyra', 'Brann', 'Nara'], lambda n: n == 'Brann')
    assert placed == [('Lyra', (5, 5)), ('Nara', (5, 7))]
    assert place_party_on_starts(md, ['Kael'], lambda n: False) == []


def party_game():
    gm = GameManager(lambda m: None)
    heroes = []
    for name in ('Lyra', 'Brann'):
        hero = Character(name, 'Mensch', 'Kämpfer')
        hero.initialize_character()
        heroes.append(hero)
    gm.offline_players = heroes
    gm.map_data = new_battle_map()
    for pos in ((10, 2), (10, 3)):
        gm.map_data['tiles'][pos]['furniture'] = {'type': 'start', 'is_mimic': False}
    return gm, heroes


def test_game_manager_places_party_on_starts():
    gm, heroes = party_game()
    assert gm.place_party_on_starts() == [('Lyra', (10, 2)), ('Brann', (10, 3))]
    assert gm.place_party_on_starts() == []


def test_remove_enemy_keeps_turn_order_consistent():
    gm, heroes = party_game()
    gm.place_party_on_starts()
    goblins = [Enemy(f'Goblin #{i}', 7, 15, [{'name': 'Scimitar', 'to_hit': 4, 'damage': '1d6+2'}]) for i in (1, 2)]
    gm.enemies = list(goblins)
    gm.map_data['tiles'][(2, 2)]['object'] = 'Goblin #1'
    gm.map_data['tiles'][(2, 3)]['object'] = 'Goblin #2'
    gm.initiative_order = [(20, 'Goblin #1'), (15, 'Lyra'), (10, 'Goblin #2'), (5, 'Brann')]
    gm.current_turn_index = 2
    gm.round_number = 1
    gm.start_next_turn()
    assert gm.remove_enemy('Goblin #1')
    assert gm.get_current_turn_info()['name'] == 'Goblin #2', 'Zug bleibt beim selben Gegner'
    assert gm.remove_enemy('Goblin #2')
    assert gm.get_current_turn_info()['name'] == 'Brann', 'der Nächste ist dran'
    assert gm.find_object_pos('Goblin #2') is None and gm.enemies == []
    assert not gm.remove_enemy('Goblin #2')


def test_dm_drops_enemies_deleted_in_editor_and_places_party():
    from tests.test_live_play import screen
    gm, heroes = party_game()
    gm.enemies = [Enemy('Goblin #1', 7, 15, []), Enemy('Orc #1', 15, 13, [])]
    s, _addr = screen(gm, heroes[0])
    before = {'Goblin #1', 'Orc #1', 'Lyra'}
    gm.map_data['tiles'][(4, 4)]['object'] = 'Orc #1'  # Goblin wurde im Editor gelöscht
    assert s.drop_removed_enemies(before) == ['Goblin #1']
    assert [e.name for e in gm.enemies] == ['Orc #1']
    assert [name for name, _pos in s.place_party_on_starts()] == ['Lyra', 'Brann']


def test_new_map_from_session_is_a_fresh_battle_map():
    from tests.test_live_play import game, screen
    gm, player = game()
    s, _addr = screen(gm, player)
    captured = {}
    s._editor_callback = lambda instance, map_data=None: captured.setdefault('map', map_data)
    s.create_new_map()
    assert captured['map'] is not gm.map_data
    assert captured['map']['editor_title'] == 'Neue Kampfkarte' and field_size_m(captured['map']) == 1.5


# -- Editor ---------------------------------------------------------------------------
def test_editor_offers_rooms_and_items_only_on_battle_maps():
    from ui.map_editor_gamecheck import GameCheckTools

    class Base:
        def set_tool(self, tool, *args):
            self.tool = tool

    class Editor(GameCheckTools, Base):
        pass

    ed = Editor()
    ed.tool, ed.status = 'select', ''
    ed.atlas = Atlas(new_map(10, 10, 'world'), name='Welt', level='world')
    ed.set_tool('template')
    assert ed.tool == 'select' and 'Innenräume' in ed.status
    ed.set_tool('brush')
    assert ed.tool == 'brush'
    ed.atlas = Atlas(new_battle_map(), name='Kampf', level='interior')
    ed.set_tool('items')
    assert ed.tool == 'items'


def test_editor_checks_map_before_handing_it_to_the_session():
    from tests.test_map_library import editor
    obj = editor('preparation')
    obj._persist = lambda **kwargs: True
    obj.atlas = Atlas(new_map(10, 10, 'world'), name='Welt', level='world')
    obj.map_data = obj.atlas.map
    shown = []
    obj.show_game_check = lambda issues, proceed=None: shown.append((issues, proceed))
    assert obj.save_and_leave() is False and len(shown) == 1  # „Zurück“ › „Speichern“
    assert obj.app.edited_map_data == {'old': True}, 'ohne Bestätigung keine Übergabe'
    issues, proceed = shown[0]
    assert any('Welt-Karte' in i['text'] for i in issues)
    proceed()
    assert obj.app.edited_map_data is not None, 'nach „Trotzdem übernehmen“ geht die Karte ans Spiel'
