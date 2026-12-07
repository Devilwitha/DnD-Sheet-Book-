"""Sichtlinien, Nebel und Türen: Helden sehen nicht durch Wände und geschlossene Türen, Gegner greifen nicht
hindurch an, Spieler bekommen nur, was die Helden sehen, und keine fremden Lebenspunkte."""
import itertools

import pytest
from core.character import Character
from core.enemy import Enemy
from core.game_manager import GameManager
from utils.formats import ValidationError, decode_map, encode_map
from utils.quick_encounter import build_quick_encounter
from utils.visibility import line_of_sight, party_view, visible_from

ROOM_1 = {(r, c) for r in range(0, 7) for c in range(0, 7)}  # Raum 1 samt Wänden und Türen im Probe-Abenteuer


def floor_map(rows, cols, walls=(), doors=()):
    tiles = {(r, c): {'type': 'Floor', 'object': None, 'furniture': None} for r in range(rows) for c in range(cols)}
    for pos in walls:
        tiles[pos]['type'] = 'Wall'
    for pos in doors:
        tiles[pos]['type'] = 'Door'
    return {'rows': rows, 'cols': cols, 'tiles': tiles}


def quick_game():
    gm = GameManager(lambda m: None)
    build_quick_encounter(gm)
    gm.roll_initiative_for_all(players=list(gm.offline_players))
    return gm


# -- Sichtlinie -----------------------------------------------------------------------------------
def test_walls_and_closed_doors_block_sight_open_or_occupied_doors_do_not():
    md = floor_map(3, 5, walls=[(0, 2), (2, 2)], doors=[(1, 2)])
    assert not line_of_sight(md, (1, 0), (1, 4))
    md['tiles'][(1, 2)]['open'] = True
    assert line_of_sight(md, (1, 0), (1, 4))
    md['tiles'][(1, 2)]['open'] = False
    md['tiles'][(1, 2)]['object'] = 'Held'
    assert line_of_sight(md, (1, 0), (1, 4)), 'wer in der Tür steht, hält sie offen'


def test_line_of_sight_is_symmetric_and_diagonal_wall_gaps_block():
    md = floor_map(6, 6, walls=[(1, 1), (2, 2), (3, 3), (0, 4), (4, 0)])
    cells = [p for p, t in md['tiles'].items() if t['type'] != 'Wall']
    assert all(line_of_sight(md, a, b) == line_of_sight(md, b, a) for a, b in itertools.combinations(cells, 2))
    gap = floor_map(2, 2, walls=[(0, 1), (1, 0)])
    assert not line_of_sight(gap, (0, 0), (1, 1)), 'durch zwei diagonale Wände sieht man nicht'


def test_missing_tiles_count_as_opaque_on_player_devices():
    md = floor_map(1, 5)
    del md['tiles'][(0, 2)]
    assert not line_of_sight(md, (0, 0), (0, 4))


def test_heroes_in_the_sample_adventure_see_only_room_one():
    gm = quick_game()
    view = gm.party_visible()
    assert view == ROOM_1, 'genau Raum 1 mit seinen Wänden, Ecken und beiden Türen'
    assert not any(gm.find_object_pos(e.name) in view for e in gm.enemies)
    assert all(not gm.is_aware(e) for e in gm.enemies)


def test_visible_from_without_walls_sees_everything():
    md = floor_map(4, 4)
    assert visible_from(md, (0, 0)) == set(md['tiles'])
    assert party_view(md, [None, (1, 1)]) == set(md['tiles'])


# -- Türen ----------------------------------------------------------------------------------------
def test_walking_through_a_door_opens_it_and_reveals_the_hall():
    gm = quick_game()
    name = next(n for _, n in gm.initiative_order if n == 'Lyra')
    gm.current_turn_index = [n for _, n in gm.initiative_order].index(name)
    gm.start_next_turn()
    tiles = gm.map_data['tiles']
    tiles[gm.find_object_pos(name)]['object'] = None
    tiles[(3, 5)]['object'] = name
    ok, reason = gm.move_object(name, (3, 7))
    assert ok, reason
    assert tiles[(3, 6)].get('open') is True
    view = gm.party_visible()
    assert (3, 14) in view and gm.is_aware(gm.get_character_or_enemy_by_name('Goblin #2'))
    assert {'Goblin #1', 'Goblin #2'} <= set(gm.pop_sightings())
    assert gm.pop_sightings() == []


def test_toggle_door_needs_adjacency_and_cannot_close_on_a_figure():
    gm = quick_game()
    tiles = gm.map_data['tiles']
    assert not gm.toggle_door('Lyra', (3, 6))[0], 'Lyra steht zu weit weg'
    tiles[gm.find_object_pos('Lyra')]['object'] = None
    tiles[(3, 5)]['object'] = 'Lyra'
    assert gm.toggle_door('Lyra', (3, 6)) == (True, 'Lyra öffnet die Tür.')
    tiles[gm.find_object_pos('Brann')]['object'] = None
    tiles[(3, 6)]['object'] = 'Brann'
    assert not gm.toggle_door('Lyra', (3, 6))[0], 'in der Tür steht Brann'
    tiles[(3, 6)]['object'] = None
    assert gm.toggle_door('Lyra', (3, 6)) == (True, 'Lyra schließt die Tür.')
    assert not gm.toggle_door('Lyra', (3, 5))[0], 'keine Tür auf diesem Feld'


# -- Angriffe und Gegner-KI -------------------------------------------------------------------------
def archer_duel(wall=True):
    gm = GameManager(lambda m: None)
    hero = Character('Held', 'Mensch', 'Kämpfer')
    hero.initialize_character()
    gm.offline_players = [hero]
    goblin = Enemy('Goblin #1', 7, 15, [{'name': 'Kurzbogen', 'to_hit': 4, 'damage': '1d6+2', 'range': 16}],
                   speed=0)
    gm.enemies = [goblin]
    gm.map_data = floor_map(3, 7, walls=[(0, 3), (1, 3), (2, 3)] if wall else ())
    gm.map_data['tiles'][(1, 0)]['object'] = hero.name
    gm.map_data['tiles'][(1, 6)]['object'] = goblin.name
    gm.initiative_order = [(20, goblin.name), (5, hero.name)]
    gm.current_turn_index = 0
    gm.start_next_turn()
    return gm, hero, goblin


def test_enemies_cannot_shoot_through_walls_even_when_aware():
    gm, hero, goblin = archer_duel()
    gm.alert(goblin)
    assert gm.attack_targets(goblin.name) == []
    result = gm.handle_attack(goblin.name, hero.name)
    assert not result['success'] and result['reason'] == 'No line of sight.'
    events = gm.auto_turn()
    assert all(e['type'] != 'attack' for e in events)
    assert hero.hit_points == hero.max_hit_points


def test_enemy_with_line_of_sight_attacks():
    gm, hero, goblin = archer_duel(wall=False)
    events = gm.auto_turn()
    assert gm.is_aware(goblin) and any(e['type'] == 'attack' for e in events)


def test_unaware_enemy_waits_until_the_heroes_are_seen():
    gm, hero, goblin = archer_duel()
    events = gm.auto_turn()
    assert events == [{'type': 'wait', 'name': goblin.name, 'unaware': True,
                       'reason': 'Goblin #1 hat die Helden noch nicht bemerkt.'}]
    gm.map_data['tiles'][(1, 3)]['type'] = 'Door'
    gm.map_data['tiles'][(1, 3)]['open'] = True
    assert gm.is_aware(goblin), 'durch die offene Tür sehen sich Held und Goblin'


def test_area_effects_need_sight_and_walls_shield():
    gm, hero, goblin = archer_duel()
    ability = {'kind': 'auto', 'damage': '1', 'area': {'shape': 'kugel', 'size': 2}, 'range': 20}
    blocked = gm._resolve_ability(hero.name, ability, (1, 6), 'Feuerball')
    assert not blocked['success'] and blocked['reason'] == 'No line of sight.'
    outcome = gm._resolve_ability(hero.name, ability, (1, 2), 'Feuerball')
    assert outcome['success']
    assert all(c < 4 for _r, c in outcome['tiles']), 'hinter der Wand kommt nichts an'


# -- Was Spieler bekommen ---------------------------------------------------------------------------
def dm_screen(gm):
    from tests.test_live_play import screen
    hero = gm.offline_players[0]
    gm.online_players = {hero.name: hero}
    gm.offline_players = gm.offline_players[1:]
    s, addr = screen(gm, hero)
    return s, hero


def test_players_get_only_explored_tiles_and_figures_in_sight():
    gm = quick_game()
    s, hero = dm_screen(gm)
    s.broadcast_map_data()
    kind, payload = s.network_manager.broadcast_message.call_args[0]
    assert kind == 'MAP_DATA'
    sent = decode_map(payload)
    assert set(sent['tiles']) <= ROOM_1
    assert not any(t.get('object', '') and t['object'].startswith(('Goblin', 'Orc')) for t in sent['tiles'].values())
    assert {tuple(p) for p in sent['fog']['visible']} <= ROOM_1 and 'aware' not in sent['fog']
    assert sent['enemies'] == []


def test_players_get_no_hidden_enemies_in_initiative_or_turn():
    gm = quick_game()
    s, hero = dm_screen(gm)
    names = [n for _, n in gm.initiative_order]
    gm.current_turn_index = names.index('Goblin #1')
    gm.start_next_turn()
    s.broadcast_game_state()
    state = [c.args[1] for c in s.network_manager.broadcast_message.call_args_list
             if c.args[0] == 'GAME_STATE_UPDATE'][-1]
    assert all(not n.startswith(('Goblin', 'Orc')) for _, n in state['initiative'])
    assert not any(n.startswith(('Goblin', 'Orc')) for n in state['figures'])
    assert state['current_turn'] == 'Unbekannt' and state['current_turn_pos'] is None
    assert all('hp' not in info for info in state['figures'].values())


def test_dm_still_sees_everything():
    gm = quick_game()
    s, hero = dm_screen(gm)
    infos = s.figure_infos()
    assert all(isinstance(infos[e.name].get('hp'), int) for e in gm.enemies)
    assert isinstance(infos[hero.name]['hp'], int)


def test_dm_interaction_opens_a_door():
    gm = quick_game()
    s, hero = dm_screen(gm)
    tiles = gm.map_data['tiles']
    tiles[gm.find_object_pos(hero.name)]['object'] = None
    tiles[(5, 2)]['object'] = hero.name
    ok, message = s.handle_interaction(hero.name, (6, 2), dm_override=True)
    assert ok and tiles[(6, 2)]['open'] is True and 'öffnet' in message


# -- Speicherformat -----------------------------------------------------------------------------------
def test_codec_keeps_door_state_and_fog():
    md = floor_map(2, 3, doors=[(0, 1)])
    md['tiles'][(0, 1)]['open'] = True
    md['tiles'][(0, 0)]['open'] = True  # kein Türfeld: fällt weg
    md['fog'] = {'explored': [[0, 0], [0, 1]], 'aware': ['Goblin #1']}
    back = decode_map(encode_map(md))
    assert back['tiles'][(0, 1)]['open'] is True and 'open' not in back['tiles'][(0, 0)]
    assert back['fog'] == {'explored': [[0, 0], [0, 1]], 'aware': ['Goblin #1']}
    with pytest.raises(ValidationError):
        decode_map(dict(md, fog={'explored': [[5, 5]]}))


# -- Spielergerät --------------------------------------------------------------------------------------
def test_player_screen_targets_need_sight_and_own_hp_comes_from_own_character():
    from types import SimpleNamespace
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.app = SimpleNamespace(character=SimpleNamespace(name='Held', hit_points=7, max_hit_points=12,
                                                           armor_class=15, equipped_weapon='Langbogen'))
    md = floor_map(1, 5, walls=[(0, 2)])
    md['tiles'][(0, 0)]['object'] = 'Held'
    md['tiles'][(0, 4)]['object'] = 'Goblin #1'
    screen.map_data = md
    screen.is_my_turn = True
    screen.turn_action_state = {'attacks_left': 1}
    screen.figures = {'Goblin #1': {'side': 'enemy'}}
    assert screen.attack_targets((0, 0)) == []
    md['tiles'][(0, 2)]['type'] = 'Floor'
    assert screen.attack_targets((0, 0)) == [(0, 4)]
    merged = screen._merge_me({'Held': {'side': 'player', 'hits': 2}})
    assert merged['Held'] == {'side': 'player', 'hits': 2, 'hp': 7, 'max_hp': 12, 'ac': 15}


# -- Jeder Spieler steuert nur seinen eigenen Helden ------------------------------------------------------
def test_players_can_only_control_their_own_hero():
    gm = quick_game()
    s, hero = dm_screen(gm)
    addr = next(iter(s.network_manager.clients))
    names = [n for _, n in gm.initiative_order]
    gm.current_turn_index = names.index(hero.name)
    gm.start_next_turn()
    other = gm.offline_players[0].name
    before = gm.find_object_pos(other)

    def errors():
        return [c.args[2] for c in s.network_manager.send_message.call_args_list if c.args[1] == 'ERROR']

    s._handle_network_item((addr, {'type': 'MOVE_OBJECT', 'payload': {'name': other, 'to_pos': [1, 1]}}))
    assert gm.find_object_pos(other) == before and 'eigenen Charakter' in str(errors()[-1])
    gm.current_turn_index = names.index(other)
    gm.start_next_turn()
    s.end_turn = lambda: pytest.fail('fremder Zug darf nicht beendet werden')
    s._handle_network_item((addr, {'type': 'END_TURN', 'payload': {}}))
    assert gm.get_current_turn_info()['name'] == other and 'nicht am Zug' in str(errors()[-1])
    s._handle_network_item((addr, {'type': 'MOVE_OBJECT', 'payload': {'to_pos': [1, 1]}}))
    assert gm.find_object_pos(hero.name) != (1, 1), 'auch der eigene Held zieht nur im eigenen Zug'


def test_attack_reply_to_players_hides_remaining_hp():
    from utils.map_actions import attack_result_text
    result = {'success': True, 'hit': True, 'damage': 3, 'target_hp': 4}
    assert '4 LP' in attack_result_text('Kira', 'Goblin #1', result)
    assert 'LP' not in attack_result_text('Kira', 'Goblin #1', result, show_hp=False)


def test_library_maps_do_not_store_session_fog():
    from utils.map_document import Atlas
    atlas = Atlas(name='Test')
    atlas.map['fog'] = {'explored': [[0, 0]], 'aware': ['Goblin #1']}
    saved = atlas.encode()
    assert all('fog' not in m['map'] for m in saved['maps'])
