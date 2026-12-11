"""Erkunden: Außerhalb des Kampfs bewegen Helden ihre Figur frei (core/game_manager.move_object)."""
from tests.test_class_features import FixedRng, goblin, hero, session
from tests.test_objects import furniture_at


def calm(gm):
    """Kampf vorbei bzw. noch nicht begonnen: kein Zug läuft."""
    gm.initiative_order = []
    gm.current_turn_index = -1
    return gm


def test_heroes_walk_any_distance_outside_combat():
    kira, mira = hero('Kira'), hero('Mira')
    gm = calm(session((kira, (0, 0)), (mira, (7, 0)), (goblin(), (7, 11))))
    gm.turn_action_state = {'movement_left': 0}
    ok, reason = gm.move_object('Kira', (0, 11))  # 11 Felder, mehr als eine Bewegung
    assert ok, reason
    assert gm.find_object_pos('Kira') == (0, 11) and gm.turn_action_state == {'movement_left': 0}
    assert gm.move_object('Mira', (6, 5))[0]  # jeder Held, nicht nur einer am Zug
    assert gm.move_object('Goblin #1', (6, 11)) == (False, 'Cannot move out of turn.')  # Gegner zieht der DM


def test_no_way_no_walk_and_the_fallen_stay_down():
    kira = hero('Kira')
    gm = calm(session((kira, (0, 0)), (goblin(), (7, 11))))
    for pos in ((0, 2), (1, 2), (2, 2), (2, 1), (2, 0)):
        gm.map_data['tiles'][pos]['type'] = 'Wall'
    assert gm.move_object('Kira', (5, 5)) == (False, 'Kein Weg dorthin.')
    assert gm.move_object('Kira', (1, 1))[0]
    kira.hit_points = 0
    assert not gm.move_object('Kira', (0, 1))[0]


def test_no_opportunity_attacks_without_combat_but_traps_still_spring():
    kira = hero('Kira')
    gm = session((kira, (3, 3)), (goblin(), (3, 4)))
    assert gm.get_current_turn_info()['name'] == 'Kira'
    gm.move_object('Kira', (3, 0), rng=FixedRng(20))  # im Kampf: Gelegenheitsangriff beim Weggehen
    assert any(e.get('opportunity') for e in gm.last_move['events'])
    kira = hero('Kira')
    gm = calm(session((kira, (3, 3)), (goblin(), (3, 4))))
    furniture_at(gm, (3, 1), 'trap', trap='simple')
    before = kira.hit_points
    assert gm.move_object('Kira', (3, 0), rng=FixedRng(3))[0]
    assert gm.last_move['events'] == []
    assert kira.hit_points == before - 6  # einfache Falle 2W6 unterwegs, kein Angriff des Goblins
    assert gm.map_data['tiles'][(3, 1)]['furniture']['type'] == 'trap_sprung'


def test_player_device_walks_freely_outside_combat():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from ui.player_map_screen import PlayerMapScreen
    screen = object.__new__(PlayerMapScreen)
    screen.app = SimpleNamespace(character=SimpleNamespace(name='Nara', hit_points=10))
    screen.figures, screen.initiative, screen.round_number = {}, [], 0
    screen.is_my_turn, screen.action_mode, screen.map_setup = False, 'inspect', False
    screen._pending, screen._feedback = False, ''
    screen.map_data = {'rows': 2, 'cols': 3, 'tiles': {(r, c): {'type': 'Floor', 'object': None, 'furniture': None}
                                                       for r in range(2) for c in range(3)}}
    screen.map_data['tiles'][(0, 0)]['object'] = 'Nara'
    screen.map_data['tiles'][(1, 2)]['object'] = 'Goblin #1'
    screen.update_ui = MagicMock()
    screen._send = MagicMock()
    screen.update_game_state({'current_turn': None, 'turn_action_state': {}})
    assert screen.exploring and screen.action_mode == 'move'
    screen.on_tile_click(0, 2)
    screen._send.assert_called_once_with('MOVE_OBJECT', {'name': 'Nara', 'to_pos': [0, 2]})
    screen.on_tile_click(1, 2)  # eine Figur antippen zeigt sie nur, ohne Kampf kein Angriff
    assert screen._send.call_count == 1 and screen._feedback == 'Goblin #1'
    screen.update_game_state({'current_turn': 'Goblin #1', 'turn_action_state': {}})
    assert not screen.exploring and screen.action_mode == 'inspect'
    screen.update_game_state({'current_turn': None, 'turn_action_state': {}, 'map_setup': True})
    assert not screen.exploring
